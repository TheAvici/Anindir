"""Anizium'un JSON altyazısını, Anizium oynatıcısındaki görünüme benzeyen bir ASS dosyasına çevirir.

Anizium mobil varsayılanı: Verdana, normal kalınlık, beyaz, yumuşak siyah hale, kutu yok, alttan ~%6.
Gölgeli stilde her satır iki katmanla yazılır: altta geniş ve bulanık yarı saydam hale, üstte ince kenarlı yazı.
"""

import html
import re
from pathlib import Path

from .hatalar import AnindirHatasi

# Boyutlar 1280x720 tuvale göre; oynatıcı videoya göre ölçekler. "normal" = Anizium'un telefondaki boyutu.
ALTYAZI_BOYUTLARI = {"normal": 45, "buyuk": 52, "cok_buyuk": 60}
YAZI_TIPI = "Verdana"
STIL_SURUMU = 2          # kütüphane kaydında: hangi bölüm hangi stil sürümüyle yazıldı
HALE = r"{\blur6}"       # alt katman: kenarı genişletilmiş, bulanık hale
KENAR = r"{\blur2.5}"    # üst katman: yazının ince, hafif bulanık kenarı
_ON_EK = re.compile(r"^\{\\blur[\d.]+\}")


def _stil_satiri(ad, punto, birincil, kenar_rengi, kalin, kenarlik, kalinlik, hiza, dikey):
    return (f"Style: {ad},{YAZI_TIPI},{punto},{birincil},&H000000FF,{kenar_rengi},&H00000000,"
            f"{-1 if kalin else 0},0,0,0,100,100,0.9,0,{kenarlik},{kalinlik:g},0,{hiza},96,96,{dikey},1")


def ass_basligi(boyut="normal", kutu=False, kalin=False):
    """kutu=False: Anizium gibi gölgeli (Default/Ust + hale stilleri DefaultHale/UstHale).
    kutu=True: her satırın arkasında yarı saydam siyah kutu (BorderStyle 3)."""
    punto = ALTYAZI_BOYUTLARI.get(boyut, ALTYAZI_BOYUTLARI["normal"])
    oran = punto / ALTYAZI_BOYUTLARI["normal"]
    stiller = []
    for ad, hiza, dikey in (("Default", 2, 46), ("Ust", 8, 40)):
        if kutu:
            stiller.append(_stil_satiri(ad, punto, "&H00FFFFFF", "&H40000000", kalin, 3, round(14 * oran, 1), hiza, dikey + 6))
        else:
            stiller.append(_stil_satiri(ad, punto, "&H00FFFFFF", "&H00000000", kalin, 1, round(2.2 * oran, 1), hiza, dikey))
            stiller.append(_stil_satiri(ad + "Hale", punto, "&HFF000000", "&H80000000", kalin, 1, round(6 * oran, 1), hiza, dikey))
    return ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\nWrapStyle: 0\n"
            "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
            "MarginV, Encoding\n" + "\n".join(stiller) +
            "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def ass_zamani(t):
    """"00:01:02.345" / "01:02,3" -> "0:01:02.34". Okunamazsa ValueError."""
    s, _, ms = str(t).strip().replace(",", ".").partition(".")
    parca = [int(x) for x in s.split(":")]
    if not 1 <= len(parca) <= 3 or any(p < 0 for p in parca):
        raise ValueError(f"zaman okunamadı: {t!r}")
    while len(parca) < 3:
        parca.insert(0, 0)
    sa, dk, sn = parca
    cs = int((ms + "000")[:3] or 0) // 10
    return f"{sa}:{dk:02d}:{sn:02d}.{cs:02d}"


def ass_metni(metin):
    """HTML biçimini ASS'e çevirir; metindeki { } \\ komut sanılmasın diye değiştirilir."""
    metin = html.unescape(str(metin or "")).replace("\xa0", " ")
    metin = metin.replace("{", "(").replace("}", ")").replace("\\", "／")
    metin = re.sub(r"<\s*br\s*/?\s*>", "\n", metin, flags=re.I)
    metin = re.sub(r"<\s*i\s*>", r"{\\i1}", metin, flags=re.I)
    metin = re.sub(r"<\s*/\s*i\s*>", r"{\\i0}", metin, flags=re.I)
    metin = re.sub(r"<\s*b\s*>", r"{\\b1}", metin, flags=re.I)
    metin = re.sub(r"<\s*/\s*b\s*>", r"{\\b0}", metin, flags=re.I)
    metin = re.sub(r"<[^>]+>", "", metin)
    return metin.strip().replace("\r", "").replace("\n", r"\N")


def ass_olustur(olaylar, boyut="normal", kutu=False, kalin=False):
    """olaylar: [(bas, son, "Default"|"Ust", ass_metni), ...] -> ASS dosyasının metni."""
    satirlar = []
    for bas, son, stil, metin in olaylar:
        if kutu:
            satirlar.append(f"Dialogue: 0,{bas},{son},{stil},,0,0,0,,{metin}")
        else:
            satirlar.append(f"Dialogue: 0,{bas},{son},{stil}Hale,,0,0,0,,{HALE}{metin}")
            satirlar.append(f"Dialogue: 1,{bas},{son},{stil},,0,0,0,,{KENAR}{metin}")
    return ass_basligi(boyut, kutu, kalin) + "\n".join(satirlar) + "\n"


def ass_olaylari(metin):
    """Anindir'in (her sürümünün) yazdığı ASS'ten olayları geri okur: [(bas, son, stil, metin), ...].
    Hale katmanları ve Anindir'in eklediği ön ekler atılır; böylece eski bölümler yeni stille yeniden yazılabilir."""
    olaylar, gorulen = [], set()
    alanlar = None
    for satir in metin.splitlines():
        if satir.startswith("Format:") and alanlar is None and "Text" in satir and "Start" in satir:
            alanlar = [a.strip().lower() for a in satir[7:].split(",")]
        if not satir.startswith("Dialogue:"):
            continue
        sira = alanlar or ["layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text"]
        parcalar = satir[9:].split(",", len(sira) - 1)
        if len(parcalar) < len(sira):
            continue
        d = dict(zip(sira, (p.strip() if a != "text" else p for a, p in zip(sira, parcalar))))
        stil = d.get("style", "Default")
        if stil.endswith("Hale"):
            continue
        metin_ = _ON_EK.sub("", d.get("text", "")).strip()
        if not metin_:
            continue
        olay = (d.get("start"), d.get("end"), "Ust" if stil.startswith("Ust") else "Default", metin_)
        if olay not in gorulen:
            gorulen.add(olay)
            olaylar.append(olay)
    return olaylar


def stil_imzasi(boyut="normal", kutu=False, kalin=False):
    """Kütüphane kaydına yazılır: bölümün altyazısı şimdiki ayarlarla mı yazılmış?"""
    boyut = boyut if boyut in ALTYAZI_BOYUTLARI else "normal"
    return f"{STIL_SURUMU}-{boyut}-{'kutu' if kutu else 'golge'}{'-kalin' if kalin else ''}"


def yeniden_stillendir(eski_metin, boyut="normal", kutu=False, kalin=False):
    """Anindir'in yazdığı bir ASS'i yeni stille yeniden yazar; okunacak satır yoksa None."""
    olaylar = ass_olaylari(eski_metin)
    return ass_olustur(olaylar, boyut, kutu, kalin) if olaylar else None


def ass_yaz(satirlar, yol, boyut="normal", kutu=False, kalin=False):
    """JSON satırlarını ASS dosyasına yazar; ekranın üstünde çıkması gereken satırları üstte tutar.
    Bozuk satırlar atlanır; hiç geçerli satır yoksa hata verir. Yazılan satır sayısını döndürür."""
    if not isinstance(satirlar, list):
        raise AnindirHatasi("Altyazı beklenen biçimde gelmedi.")
    olaylar = []
    for s in satirlar:
        if not isinstance(s, dict):
            continue
        try:
            bas, son = ass_zamani(s["start"]), ass_zamani(s["end"])
        except (KeyError, ValueError):
            continue
        metin = ass_metni(s.get("text"))
        if not metin:
            continue
        olaylar.append((bas, son, "Ust" if s.get("position") == "margin_top" else "Default", metin))
    if not olaylar:
        raise AnindirHatasi("Altyazı boş geldi.")
    Path(yol).write_text(ass_olustur(olaylar, boyut, kutu, kalin), encoding="utf-8-sig")
    return len(olaylar)
