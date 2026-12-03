"""Anizium istemcisi: oynatıcının (x.anizium.co/embed) kullandığı API'yi aynı şekilde çağırır.

Oynatıcı sayfası, ayarlarını (API adresi ve token) sayfadaki bir anahtarla XOR'lanmış olarak taşır;
oynatıcının kendi JavaScript'i gibi çözülür. Video kaynakları düz MP4'tür (DRM yok).
Testler ve geliştirme için adresler ortam değişkenleriyle değiştirilebilir.
"""

import json
import logging
import os
import re

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .hatalar import AnindirHatasi, BaglantiHatasi

gunluk = logging.getLogger(__name__)

EMBED_HOST = os.environ.get("ANINDIR_EMBED_HOST", "https://x.anizium.co").rstrip("/")
SITE = os.environ.get("ANINDIR_SITE", "https://anizium.co").rstrip("/")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36"
ZAMAN_ASIMI = 30
TEKRAR_BEKLEME = 1  # yeniden denemeler arası bekleme katsayısı (1, 2, 4 sn)


def oturum_olustur():
    """Bağlantı hatası ve 5xx cevaplarında GET/HEAD isteklerini kendisi birkaç kez tekrar deneyen oturum."""
    oturum = requests.Session()
    tekrar = Retry(total=3, connect=3, read=2, status=3, backoff_factor=TEKRAR_BEKLEME,
                   status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset({"GET", "HEAD"}),
                   raise_on_status=False, respect_retry_after_header=True)
    adaptor = HTTPAdapter(max_retries=tekrar, pool_maxsize=16)
    oturum.mount("http://", adaptor)
    oturum.mount("https://", adaptor)
    oturum.headers["User-Agent"] = UA
    return oturum


def xor_coz(hex_metin, anahtar):
    kb = [ord(c) for c in anahtar]
    veri = bytes(int(hex_metin[i:i + 2], 16) ^ kb[(i // 2) % len(kb)] for i in range(0, len(hex_metin), 2))
    return veri.decode("utf-8")


def _istek(oturum, url, **kw):
    """Ağ hatalarını anlaşılır mesaja çeviren GET."""
    try:
        return oturum.get(url, timeout=kw.pop("timeout", ZAMAN_ASIMI), **kw)
    except requests.Timeout:
        raise BaglantiHatasi("Anizium cevap vermedi (zaman aşımı). İnternet bağlantını kontrol edip tekrar dene.")
    except requests.ConnectionError:
        raise BaglantiHatasi("Anizium'a bağlanılamadı. İnternet bağlantını kontrol edip tekrar dene.")
    except requests.RequestException as e:
        raise BaglantiHatasi(f"Anizium isteği başarısız: {e}")


def _http_hatasi(r, ne):
    if r.status_code in (401, 403):
        return AnindirHatasi(f"Anizium {ne} isteğini reddetti (HTTP {r.status_code}). Üyeliğinin aktif olduğundan emin ol.")
    if r.status_code == 404:
        return AnindirHatasi(f"Anizium'da {ne} bulunamadı (HTTP 404). Link doğru mu?")
    if r.status_code == 429:
        return BaglantiHatasi("Anizium çok fazla istek aldığını söylüyor. Birkaç dakika sonra tekrar dene.")
    if r.status_code >= 500:
        return BaglantiHatasi(f"Anizium şu an hata veriyor (HTTP {r.status_code}). Biraz sonra tekrar dene.")
    return AnindirHatasi(f"Anizium {ne} isteği başarısız (HTTP {r.status_code}).")


class Anizium:
    def __init__(self, kullanici_id, plan="standart", oturum=None):
        if not str(kullanici_id or "").isdigit():
            raise AnindirHatasi("Kullanıcı numarası yok. Anizium'daki bölüm linkini (sonunda &u=... olan) yapıştır.")
        self.kullanici_id = str(kullanici_id)
        self.plan = plan or "standart"
        self.oturum = oturum or oturum_olustur()
        self._token = None
        self._api_host = None

    # ---------------------------------------------------------------- oynatıcı ayarları

    def _embed_ayarlari(self, anime_id, yenile=False):
        if self._token and not yenile:
            return
        r = _istek(self.oturum, f"{EMBED_HOST}/embed", params={
            "u": self.kullanici_id, "site": "main", "lang": "tr", "id": anime_id,
            "plan": self.plan, "server": 1, "skin": "art",
        }, headers={"Referer": SITE + "/"})
        if r.status_code != 200:
            raise _http_hatasi(r, "oynatıcı sayfası")
        anahtar = re.search(r'rel="icon"[^>]*\be="([^"]+)"', r.text)
        veri = re.search(r'_\s*=\s*"([0-9a-fA-F]+)"', r.text)
        if not anahtar or not veri:
            gunluk.error("embed sayfası beklenmedik: %s", r.text[:300])
            raise AnindirHatasi("Anizium oynatıcı sayfası beklenen biçimde değil. Site değişmiş olabilir; Anindir'in güncellenmesi gerekiyor.")
        try:
            ayar = json.loads(xor_coz(veri.group(1), anahtar.group(1)))
            self._token = ayar["TOKEN"]
            self._api_host = (ayar.get("API_HOST") or "https://api.anizium.co").rstrip("/")
        except (ValueError, KeyError, UnicodeDecodeError) as e:
            gunluk.error("embed ayarları çözülemedi: %s", e)
            raise AnindirHatasi("Anizium oynatıcı ayarları çözülemedi. Site değişmiş olabilir; Anindir'in güncellenmesi gerekiyor.")

    # ---------------------------------------------------------------- bölüm kaynağı

    def kaynak(self, anime_id, sezon=None, bolum=None):
        """Bölümün video grupları (ses/kalite), altyazıları ve sezon/bölüm listesi."""
        self._embed_ayarlari(anime_id)
        try:
            return self._kaynak_getir(anime_id, sezon, bolum)
        except AnindirHatasi as e:
            if "reddetti" not in str(e):
                raise
            # token süresi dolmuş olabilir: bir kez yenile
            self._embed_ayarlari(anime_id, yenile=True)
            return self._kaynak_getir(anime_id, sezon, bolum)

    def _kaynak_getir(self, anime_id, sezon, bolum):
        params = {"id": anime_id, "site": "main", "plan": self.plan, "server": 1}
        if sezon is not None:
            params.update(season=sezon, episode=bolum if bolum is not None else 1)
        r = _istek(self.oturum, f"{self._api_host}/anime/source", params=params, headers={
            "Cf-Control": self._token, "language": "tr", "user": self.kullanici_id,
            "Origin": EMBED_HOST, "Referer": EMBED_HOST + "/",
        })
        if r.status_code != 200:
            raise _http_hatasi(r, "bölüm bilgisi")
        try:
            veri = r.json()
        except ValueError:
            raise AnindirHatasi("Anizium'un cevabı okunamadı. Biraz sonra tekrar dene.")
        if not isinstance(veri, dict):
            raise AnindirHatasi("Anizium'un cevabı beklenen biçimde değil.")
        if not veri.get("success"):
            raise AnindirHatasi(veri.get("msg") or "Anizium bu bölümü vermedi. Üyeliğini ve linki kontrol et.")
        gruplar = [g for g in veri.get("groups") or [] if isinstance(g, dict) and g.get("items")]
        if not gruplar:
            raise AnindirHatasi("Bu bölüm için oynatılabilir video yok.")
        veri["groups"] = gruplar
        return veri

    # ---------------------------------------------------------------- altyazı

    def altyazi(self, link):
        """Altyazı satırları (JSON): [{start, end, text, position}, ...]"""
        r = _istek(self.oturum, link + ("&" if "?" in link else "?") + "type=json",
                   headers={"Referer": EMBED_HOST + "/"})
        if r.status_code != 200:
            raise _http_hatasi(r, "altyazı")
        r.encoding = "utf-8"
        try:
            return json.loads(r.text)
        except ValueError:
            raise AnindirHatasi("Altyazı dosyası okunamadı.")
