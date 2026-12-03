"""Kaldığı yerden devam eden, bağlantı koparsa kendiliğinden tekrar deneyen dosya indirici."""

import logging
import re
import shutil
import time
from pathlib import Path

import requests
import urllib3

from .hatalar import AnindirHatasi, BaglantiHatasi, IptalEdildi
from .yardimci import boyut_yaz

gunluk = logging.getLogger(__name__)

PARCA = 256 * 1024          # küçük parça: iptal hızlı tepki versin
DISK_PAYI = 64 * 1024 ** 2  # diskte bırakılacak en az boş yer
DENEME = 5                  # bağlantı koparsa kaç kez kaldığı yerden devam edilsin
BEKLEMELER = (2, 4, 8, 15, 30)


class _EksikIndi(Exception):
    pass


def _sessiz(*_a, **_k):
    pass


def dosya_indir(oturum, url, hedef, bildir=_sessiz, iptal=None, referer=None, deneme=DENEME):
    """url'yi hedef'e indirir. Yarım dosya hedef+'.part' olarak kalır ve sonraki çağrıda devam eder.
    bildir("video", indirilen=, toplam=, hiz=) ilerleme; bildir("uyari", mesaj=) bilgi verir.
    iptal: set edilince IptalEdildi fırlatan threading.Event."""
    hedef = Path(hedef)
    if hedef.exists():
        bildir("uyari", mesaj="video daha önce indirilmiş, tekrar kullanılıyor.")
        return
    for i in range(1, deneme + 1):
        try:
            return _indir(oturum, url, hedef, bildir, iptal, referer)
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError, _EksikIndi) as e:
            if i == deneme:
                raise BaglantiHatasi("Video indirilirken bağlantı tekrar tekrar koptu. Tekrar dene; kaldığı yerden devam eder.") from e
            bekle = BEKLEMELER[min(i - 1, len(BEKLEMELER) - 1)]
            gunluk.warning("indirme koptu (%s), %s sn sonra devam (%d/%d): %s", type(e).__name__, bekle, i, deneme, hedef.name)
            bildir("uyari", mesaj=f"Bağlantı koptu, {bekle} sn sonra kaldığı yerden devam ediliyor ({i}/{deneme - 1})…")
            if iptal is not None and iptal.wait(bekle):
                raise IptalEdildi("Durduruldu.")
            if iptal is None:
                time.sleep(bekle)


def _parcalar(r):
    """Gelen veriyi geldiği anda verir (parça dolmasını beklemez): yavaş bağlantıda da ilerleme
    görünür ve duraklatma hemen tepki verir. Ağ seviyesindeki kopmalar kaldığı yerden devam ettirilir."""
    oku = getattr(r.raw, "read1", None)
    if oku is None:
        yield from r.iter_content(chunk_size=PARCA)
        return
    while True:
        try:
            parca = oku(PARCA)
        except (urllib3.exceptions.HTTPError, OSError) as e:
            raise _EksikIndi(str(e)) from e
        if not parca:
            return
        yield parca


def _disk_kontrol(klasor, gereken):
    try:
        bos = shutil.disk_usage(klasor).free
    except OSError:
        return
    if gereken + DISK_PAYI > bos:
        raise AnindirHatasi(f"Diskte yer yok: {boyut_yaz(gereken)} gerekli, {boyut_yaz(bos)} boş. Yer açıp tekrar dene.")


def _indir(oturum, url, hedef, bildir, iptal, referer):
    part = Path(str(hedef) + ".part")
    mevcut = part.stat().st_size if part.exists() else 0
    basliklar = {"Referer": referer} if referer else {}
    if mevcut:
        basliklar["Range"] = f"bytes={mevcut}-"
    with oturum.get(url, headers=basliklar, stream=True, timeout=(15, 60)) as r:
        aralik = r.headers.get("Content-Range", "").strip()
        if mevcut and r.status_code == 416:
            # .part tamamlanmış olabilir: sunucu "bytes */TOPLAM" der, boyut tutmalı
            m = re.fullmatch(r"bytes \*/(\d+)", aralik)
            if m and int(m.group(1)) == mevcut:
                part.replace(hedef)
                return
            part.unlink(missing_ok=True)  # başka bir dosyanın yarımı; baştan (artık Range yok, döngü olmaz)
            return _indir(oturum, url, hedef, bildir, iptal, referer)
        if r.status_code in (401, 403):
            raise AnindirHatasi(f"Video sunucusu erişimi reddetti (HTTP {r.status_code}). Üyeliğinin aktif olduğundan emin ol.")
        if r.status_code in (404, 410):
            raise AnindirHatasi(f"Video sunucuda bulunamadı (HTTP {r.status_code}).")
        if r.status_code >= 500:
            raise requests.ConnectionError(f"sunucu hatası HTTP {r.status_code}")
        if r.status_code not in (200, 206):
            raise AnindirHatasi(f"Video indirilemedi (HTTP {r.status_code}).")

        toplam = None
        if mevcut and r.status_code == 206:
            m = re.fullmatch(r"bytes (\d+)-\d+/(\d+|\*)", aralik)
            if not m or int(m.group(1)) != mevcut:
                r.close()
                part.unlink(missing_ok=True)  # sunucu başka yerden devam ediyor; baştan
                return _indir(oturum, url, hedef, bildir, iptal, referer)
            toplam = int(m.group(2)) if m.group(2).isdigit() else None
        elif mevcut:
            mevcut = 0  # sunucu devam etmeyi desteklemedi, baştan
        if toplam is None and r.headers.get("Content-Length", "").isdigit():
            toplam = int(r.headers["Content-Length"]) + mevcut
        toplam = toplam or 0  # 0: sunucu boyut bildirmedi, eksiklik kontrolü yapılamaz
        if toplam:
            _disk_kontrol(hedef.parent, toplam - mevcut)

        indirilen = mevcut
        bas = time.monotonic()
        son_bildirim = 0.0
        bildir("video", indirilen=indirilen, toplam=toplam, hiz=0)
        # Tamponsuz: uygulama çökse/kapansa bile inen kısım diskte kalır, sonra oradan devam edilir.
        with open(part, "ab" if mevcut else "wb", buffering=0) as f:
            for parca in _parcalar(r):
                if iptal is not None and iptal.is_set():
                    raise IptalEdildi("Durduruldu.")
                f.write(parca)
                indirilen += len(parca)
                simdi = time.monotonic()
                if simdi - son_bildirim > 0.5:
                    son_bildirim = simdi
                    bildir("video", indirilen=indirilen, toplam=toplam, hiz=(indirilen - mevcut) / max(simdi - bas, 0.001))
    if toplam and indirilen != toplam:
        raise _EksikIndi(f"{indirilen}/{toplam}")  # bağlantı erken kapandı: kaldığı yerden devam edilir
    bildir("video", indirilen=indirilen, toplam=toplam, hiz=0, bitti=True)
    part.replace(hedef)
