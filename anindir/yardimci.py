"""Küçük yardımcılar: dosya adları, boyut/süre yazımı, link ve bölüm aralığı çözme."""

import hashlib
import re
from urllib.parse import parse_qs, urlparse

from .hatalar import AnindirHatasi

WINDOWS_AYRILMIS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def dosya_adi_temizle(ad, en_fazla=60):
    """Windows'ta geçerli, kısa bir klasör/dosya adı. Ad yolda iki kez geçtiği için uzun başlıklar
    260 karakter sınırını aşmasın diye kısaltılır; kısaltılan iki farklı başlık çakışmasın diye
    sonuna tam adın kısa özeti eklenir."""
    ad = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(ad or ""))).strip(" .")
    if len(ad) > en_fazla:
        ad = ad[:en_fazla - 7].strip(" .") + " " + hashlib.sha1(ad.encode("utf-8")).hexdigest()[:6]
    if ad.split(".")[0].upper() in WINDOWS_AYRILMIS:
        ad += "_"
    return ad or "isimsiz"


def boyut_yaz(bayt):
    bayt = float(bayt or 0)
    for birim in ("B", "KB", "MB", "GB", "TB"):
        if bayt < 1024 or birim == "TB":
            return f"{int(bayt)} B" if birim == "B" else f"{bayt:.1f} {birim}"
        bayt /= 1024


def sure_yaz(saniye):
    """Kalan süre: '45 sn', '3 dk', '1 sa 12 dk'."""
    saniye = int(max(0, saniye or 0))
    if saniye < 60:
        return f"{saniye} sn"
    dakika = round(saniye / 60)
    if dakika < 60:
        return f"{dakika} dk"
    return f"{dakika // 60} sa {dakika % 60} dk"


def bolum_araligi_coz(metin):
    """'1-5, 8, 12-10' -> {1,2,3,4,5,8,10,11,12}. Geçersiz parça varsa hata verir."""
    secilen = set()
    for parca in str(metin or "").split(","):
        parca = parca.strip()
        if not parca:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-\s*(\d+))?", parca)
        if not m:
            raise AnindirHatasi(f"Bölüm aralığı okunamadı: '{parca}' (örnek: 1-5,8)")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if abs(b - a) > 5000:
            raise AnindirHatasi(f"Bölüm aralığı çok büyük: '{parca}'")
        secilen.update(range(min(a, b), max(a, b) + 1))
    return secilen


def link_coz(link):
    """anizium.co/watch/<id>?season=..&episode=..&u=.., anizium.co/anime/<id> ya da
    x.anizium.co/embed?id=.. linkinden anime numarası, sezon, bölüm ve kullanıcı numarasını çıkarır."""
    metin = str(link or "").strip()
    if not metin:
        raise AnindirHatasi("Bir Anizium bölüm linki yapıştır.")
    u = urlparse(metin if "://" in metin else "https://" + metin)
    if u.hostname and "anizium" not in u.hostname and not u.hostname.startswith(("127.", "localhost")):
        raise AnindirHatasi("Bu bir Anizium linki değil. Anizium'da bölümü açıp adres çubuğundaki linki kopyala.")
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    m = re.search(r"/(?:watch|anime)/(\d+)", u.path)
    anime_id = m.group(1) if m else q.get("id")
    if not anime_id or not str(anime_id).isdigit():
        raise AnindirHatasi("Linkte anime numarası bulunamadı. Anizium'da bölümü açıp adres çubuğundaki linki kopyala.")
    try:
        sezon = int(q["season"]) if q.get("season") else None
        bolum = int(q["episode"]) if q.get("episode") else None
    except ValueError:
        raise AnindirHatasi("Linkteki sezon/bölüm numarası okunamadı.")
    kullanici = q.get("u") if (q.get("u") or "").isdigit() else None
    return {"id": anime_id, "sezon": sezon, "bolum": bolum, "u": kullanici, "plan": q.get("plan")}
