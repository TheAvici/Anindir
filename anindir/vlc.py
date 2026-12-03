"""iPhone'daki VLC'nin "Wi-Fi ile Paylaşım" sunucusuna bağlanma ve dosya gönderme.

VLC iOS kaynak kodundan (Sources/WiFi Sharing/VLCHTTPConnection.m, VLCHTTPUploaderController.m):
- Yükleme: POST /upload.json (multipart/form-data, dosya adı Content-Disposition'da), cevap "OK".
- Ana sayfa (/) telefondaki TÜM kütüphaneyi listeleyerek üretilir; "VLC" yazısı yalnızca listenin altındaki
  imzada geçer, sayfa başlığı yerelleştirilmiştir ("Wi-Fi ile Paylaşım"). Başta her zaman "upload.json" bulunur.
- Uygulama şifresi açıksa korunan yollar 401 + "WWW-Authenticate: VLCAuth" döner. Giriş:
  GET /public/auth.html?code=ŞİFRE -> {"result": "ok" | "ko" | "ban", "remainingAttempts": ...}; VLC IP'yi hatırlar,
  5 yanlış denemeden sonra bu bilgisayarı engeller. /public/* yolları hiç şifre istemez.
- Sunucu 80 numaralı portu alamazsa rastgele bir port seçer ve adresi "http://IP:PORT" olarak gösterir.
"""

import errno
import html
import http.client
import ipaddress
import json
import logging
import re
import socket
import time
import uuid
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from .hatalar import AnindirHatasi, BaglantiHatasi, IptalEdildi

gunluk = logging.getLogger(__name__)

PARCA = 1024 * 1024
OKUNACAK = 64 * 1024                       # ana sayfadan okunacak en fazla bayt
VLC_ISARETLERI = ("upload.json", "fileupload", "videolan", "vlc")
ONBELLEK_SURE = 120                        # başarılı kontrol bu kadar süre geçerli (sn)
_son_basari = {}                           # (host, port) -> monotonic zaman


def onbellegi_temizle():
    _son_basari.clear()


# ======================================================================== adres ve ağ

def baglanti_bilgisi(adres):
    """'192.168.1.23', 'http://192.168.1.23:8888/', 'iPhone.local' -> (host, port)."""
    adres = re.sub(r"\s+", "", str(adres or ""))
    if re.fullmatch(r"(https?://)?\d{1,3}(,\d{1,3}){3}(:\d+)?/?", adres):  # Türkçe klavyede virgüllü yazım
        adres = adres.replace(",", ".")
    u = urlparse(adres if "://" in adres else "http://" + adres)
    try:
        port = u.port or 80
    except ValueError:
        port = None
    if not u.hostname or not port or not 0 < port < 65536:
        raise AnindirHatasi("iPhone adresi geçersiz. VLC'de Ağ → Wi-Fi ile Paylaşım altında görünen adresi "
                            "aynen yaz (ör. 192.168.1.23 ya da 192.168.1.23:8888).")
    return u.hostname, port


def yerel_adres(host):
    """Bu bilgisayarın telefona giderken kullandığı ağ adresi (paket göndermeden, yönlendirme tablosundan)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((host, 9))
            return s.getsockname()[0]
        finally:
            s.close()
    except OSError:
        return None


def yerel_adresler():
    """Bu bilgisayarın bütün IPv4 adresleri (Wi-Fi, Ethernet, Mobil Erişim Noktası…)."""
    try:
        return {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        return set()


def ag_ipucu(host, yerel=None, adresler=None):
    """Telefona bu bilgisayarın ağından ulaşılamıyorsa nedenini söyleyen cümle (sorun yoksa boş)."""
    try:
        if ipaddress.ip_address(host).version != 4:
            return ""
    except ValueError:
        return ""
    ag = host.rsplit(".", 1)[0]
    yerel = yerel or yerel_adres(host)
    if yerel and yerel.rsplit(".", 1)[0] == ag:
        return ""
    adresler = yerel_adresler() if adresler is None else adresler
    ayni_agda = sorted(a for a in adresler if a.rsplit(".", 1)[0] == ag)
    if ayni_agda:
        # Bilgisayarın telefonla aynı ağda bir adresi var (ör. Windows Mobil Erişim Noktası 192.168.137.1) ama
        # Windows o yolu kullanmıyor: o ağa şu an bağlı bir cihaz yok demek.
        ne = "Mobil Erişim Noktası" if ayni_agda[0].startswith("192.168.137.") else f"{ag}.x ağı"
        return (f" Bilgisayarın {ne} açık ({ayni_agda[0]}) ama telefon şu an ona bağlı görünmüyor: telefonun Wi-Fi "
                "ayarlarından bilgisayarın ağına bağlan, sonra VLC'deki adresi yeniden kontrol et (bağlanınca adres değişebilir).")
    if yerel and not yerel.startswith("127."):
        return (f" Bu bilgisayarın adresi {yerel}, telefonunki {host}: farklı ağlarda görünüyorsunuz. "
                "Telefonu ve bilgisayarı aynı Wi-Fi'a bağla.")
    return ""


def _baglanti_hatasi(e, host, port, bas="iPhone'a bağlanılamadı"):
    """Ağ hatasını, ne yapılacağını söyleyen bir mesaja çevirir."""
    kod = getattr(e, "winerror", None) or getattr(e, "errno", None)
    if isinstance(e, socket.gaierror):
        neden = (f"'{host}' adı bulunamadı. 'iPhone.local' gibi adlar her bilgisayarda çalışmaz; "
                 "VLC'de görünen IP adresini yaz (ör. 192.168.1.23).")
    elif isinstance(e, ConnectionRefusedError) or kod in (10061, errno.ECONNREFUSED):
        neden = "telefona ulaşıldı ama bağlantıyı reddetti: VLC'de Wi-Fi ile Paylaşım kapalı ya da port farklı."
        neden += (" VLC'deki adresin sonunda ':8888' gibi bir numara varsa onu da yaz." if port == 80 else
                  " Paylaşım her açıldığında port değişebilir; VLC'deki adresi yeniden kontrol et.")
    elif isinstance(e, TimeoutError) or kod in (10060, errno.ETIMEDOUT):
        neden = ("telefon cevap vermedi. Telefonun ekranı açık ve VLC açık olmalı; telefon ile bilgisayar aynı "
                 "Wi-Fi'da olmalı (misafir ağları ve VPN cihazların birbirini görmesini engelleyebilir). "
                 "Telefonun adresi değişmiş olabilir: VLC'de görünen adresi kontrol et.")
        neden += ag_ipucu(host)
    elif kod in (10051, 10065, errno.ENETUNREACH, errno.EHOSTUNREACH):
        neden = "bu bilgisayardan telefona ulaşılamıyor." + (ag_ipucu(host) or " Telefon ve bilgisayar aynı Wi-Fi'da mı?")
    elif isinstance(e, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, http.client.RemoteDisconnected)):
        neden = "bağlantı yarıda kesildi. VLC açık ve telefon ekranı açık kalsın, tekrar dene."
    else:
        neden = f"{e.__class__.__name__}: {e}"
    gunluk.info("%s (%s:%s): %r", bas, host, port, e)
    return BaglantiHatasi(f"{bas}: {neden}")


def _iste(host, port, yol, zaman_asimi, okunacak=OKUNACAK):
    """Küçük bir GET: (durum, başlıklar, gövdenin ilk 'okunacak' baytı)."""
    c = http.client.HTTPConnection(host, port, timeout=zaman_asimi)
    try:
        c.request("GET", yol, headers={"User-Agent": "Anindir", "Accept": "*/*", "Connection": "close"})
        r = c.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read(okunacak)
    finally:
        c.close()


# ======================================================================== şifre ve bağlantı kontrolü

def giris(host, port, sifre, zaman_asimi=10):
    """VLC'de şifre açıksa bu bilgisayarı yetkilendirir; yanlış şifreyi ve engellenmeyi açıkça söyler."""
    if not sifre:
        return
    _, _, govde = _iste(host, port, "/public/auth.html?code=" + quote(str(sifre), safe=""), zaman_asimi)
    try:
        sonuc = json.loads(govde.decode("utf-8", "replace"))
    except ValueError:
        return  # eski VLC sürümleri farklı cevap verebilir; asıl istekte anlaşılır
    durum = str(sonuc.get("result", "")).lower() if isinstance(sonuc, dict) else ""
    if durum == "ban":
        raise AnindirHatasi("VLC, çok fazla yanlış şifre denendiği için bu bilgisayarı engelledi. iPhone'da VLC'yi "
                            "tamamen kapatıp (uygulama değiştiricide yukarı kaydır) yeniden aç, sonra doğru şifreyle bağlan.")
    if durum == "ko":
        kalan = str(sonuc.get("remainingAttempts") or "").strip()
        raise AnindirHatasi("VLC şifresi yanlış." + (f" {kalan} deneme hakkın kaldı." if kalan else ""))


def test(adres, sifre="", zaman_asimi=10):
    """Adreste VLC'nin Wi-Fi paylaşımı cevap veriyor mu? Sorun varsa ne yapılacağını söyler."""
    host, port = baglanti_bilgisi(adres)
    for deneme in (1, 2):
        try:
            giris(host, port, sifre, zaman_asimi)
            durum, basliklar, govde = _iste(host, port, "/", zaman_asimi)
            if durum in (301, 302, 303, 307, 308):  # VLC bilinmeyen yolu ana sayfaya yönlendirir
                durum, basliklar, govde = _iste(host, port, "/index.html", zaman_asimi)
            break
        except TimeoutError as e:
            if deneme == 1:  # telefonun Wi-Fi'ı uykudan uyanırken ilk bağlantı gecikebilir
                gunluk.info("VLC kontrolü zaman aşımı, bir kez daha deneniyor (%s:%s)", host, port)
                continue
            raise _baglanti_hatasi(e, host, port)
        except (OSError, http.client.HTTPException) as e:
            raise _baglanti_hatasi(e, host, port)
    if durum == 401:
        _son_basari.pop((host, port), None)
        if sifre:
            raise AnindirHatasi("VLC şifreyi kabul etmedi. VLC'deki uygulama şifresini kontrol et.")
        raise AnindirHatasi("VLC şifre istiyor (VLC'de uygulama şifresi açık). Bağlanırken 'VLC şifre istiyor mu?' "
                            "kısmına bu şifreyi yaz.")
    if durum != 200:
        raise AnindirHatasi(f"Bu adresteki cihaz cevap verdi ama VLC değil gibi görünüyor (HTTP {durum}). "
                            "VLC'de Ağ → Wi-Fi ile Paylaşım altında görünen adresi aynen yaz.")
    metin = govde.decode("utf-8", "replace").lower()
    if not any(isaret in metin for isaret in VLC_ISARETLERI):
        raise AnindirHatasi("Bu adreste VLC'nin Wi-Fi paylaşımı yok gibi görünüyor (modem ya da başka bir cihaz olabilir). "
                            "VLC'de Ağ → Wi-Fi ile Paylaşım altında görünen adresi aynen yaz.")
    _son_basari[(host, port)] = time.monotonic()
    return True


# ======================================================================== telefondakiler

_BOLUM_ADI = re.compile(r"^(.*?) - S(\d+)E(\d+)(?!\d)")
_INDIRME_LINKI = re.compile(r'href="/?download/([^"]+)"')


def bolum_anahtari(dosya_adi):
    """'Monster - S01E63 - Ad-1.mkv' / 'Monster - S01E063.mkv' -> ('monster', 1, 63). Bölüm değilse None.
    Telefonda aynı bölümün eski adla ya da VLC'nin eklediği '-1' ile duran kopyası da aynı anahtarı verir."""
    m = _BOLUM_ADI.match(Path(str(dosya_adi)).name)
    return (m.group(1).strip().casefold(), int(m.group(2)), int(m.group(3))) if m else None


def telefondakiler(adres, sifre="", zaman_asimi=20):
    """VLC'nin kütüphanesindeki video dosyalarının adları (VLC'nin kendi web sayfasındaki indirme linklerinden).
    Okunamazsa None: bu bilgi yalnızca kopya göndermemek için, gönderimi engellememeli."""
    try:
        host, port = baglanti_bilgisi(adres)
        giris(host, port, sifre, zaman_asimi)
        durum, _, govde = _iste(host, port, "/", zaman_asimi, okunacak=32 * 1024 * 1024)
    except (AnindirHatasi, OSError, http.client.HTTPException) as e:
        gunluk.info("telefondaki dosyalar okunamadı: %r", e)
        return None
    if durum != 200:
        return None
    metin = govde.decode("utf-8", "replace")
    return {Path(unquote(html.unescape(m))).name for m in _INDIRME_LINKI.findall(metin)}


# ======================================================================== gönderme

def gonder(adres, sifre, dosya, ilerleme=None, iptal=None, zaman_asimi=120, ad=None):
    """Dosyayı VLC'ye yükler (VLC'nin kendi web sayfasıyla aynı istek). ilerleme(gonderilen, toplam).
    ad: telefonda görünecek dosya adı (verilmezse diskteki ad)."""
    host, port = baglanti_bilgisi(adres)
    dosya = Path(dosya)
    if not dosya.is_file():
        raise AnindirHatasi("Dosya bulunamadı, silinmiş ya da taşınmış olabilir.")
    sinir = "----anindir" + uuid.uuid4().hex
    ad = " ".join((ad or dosya.name).replace('"', "'").split())  # tırnak ve satır sonu başlığı bozmasın
    bas = (f"--{sinir}\r\nContent-Disposition: form-data; name=\"files[]\"; filename=\"{ad}\"\r\n"
           f"Content-Type: video/x-matroska\r\n\r\n").encode("utf-8")
    son = f"\r\n--{sinir}--\r\n".encode("utf-8")
    boyut = dosya.stat().st_size

    if iptal is not None and iptal.is_set():
        raise IptalEdildi("Gönderim durduruldu.")
    # Ön kontrol: şifre/bağlantı sorunu varsa büyük dosyayı boşuna göndermeden söyle. VLC'nin ana sayfası
    # telefondaki tüm kütüphaneyi listelediği için her dosyadan önce değil, birkaç dakikada bir yapılır.
    if time.monotonic() - _son_basari.get((host, port), float("-inf")) > ONBELLEK_SURE:
        test(adres, sifre)
    else:
        try:
            giris(host, port, sifre)  # VLC yeniden açıldıysa bu bilgisayarın yetkisi gitmiş olabilir
        except (OSError, http.client.HTTPException) as e:
            raise _baglanti_hatasi(e, host, port)
    if iptal is not None and iptal.is_set():  # ön kontrol sürerken durdurulduysa yüklemeye hiç başlama
        raise IptalEdildi("Gönderim durduruldu.")

    try:
        c = http.client.HTTPConnection(host, port, timeout=zaman_asimi)
        try:
            c.putrequest("POST", "/upload.json")
            c.putheader("Content-Type", f"multipart/form-data; boundary={sinir}")
            c.putheader("Content-Length", str(len(bas) + boyut + len(son)))
            c.endheaders()
            try:
                c.send(bas)
                gonderilen, son_bildirim = 0, 0.0
                with open(dosya, "rb") as f:
                    while parca := f.read(PARCA):
                        if iptal is not None and iptal.is_set():
                            raise IptalEdildi("Gönderim durduruldu.")
                        c.send(parca)
                        gonderilen += len(parca)
                        if ilerleme and time.monotonic() - son_bildirim > 0.4:
                            son_bildirim = time.monotonic()
                            ilerleme(gonderilen, boyut)
                c.send(son)
            except OSError as e:
                # VLC isteği erken reddetmiş olabilir (şifre, yer yok…): cevabı okuyabiliyorsak gerçek sebebi göster
                gunluk.info("gönderim sırasında bağlantı kapandı: %s", e)
            r = c.getresponse()
            r.read()
        finally:
            c.close()
    except IptalEdildi:
        raise
    except (OSError, http.client.HTTPException) as e:
        _son_basari.pop((host, port), None)
        raise _baglanti_hatasi(e, host, port, "iPhone'a gönderim yarıda kesildi")
    if r.status == 401:
        _son_basari.pop((host, port), None)
        raise AnindirHatasi("VLC şifre istiyor. iPhone bağlantısında 'VLC şifre istiyor mu?' kısmına VLC şifreni yaz.")
    if r.status == 413:
        raise AnindirHatasi("VLC dosyayı çok büyük buldu (HTTP 413).")
    if r.status >= 400:
        raise AnindirHatasi(f"VLC dosyayı kabul etmedi (HTTP {r.status}). Telefonda yer kalmamış olabilir.")
    _son_basari[(host, port)] = time.monotonic()
    if ilerleme:
        ilerleme(boyut, boyut)
