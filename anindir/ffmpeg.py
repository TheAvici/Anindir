"""ffmpeg'i bulur ve videoyu altyazılarla yeniden kodlamadan (-c copy) tek MKV'de birleştirir."""

import glob
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import ayarlar
from .hatalar import AnindirHatasi

gunluk = logging.getLogger(__name__)

DIL_KODLARI = {"tr": "tur", "en": "eng", "de": "ger", "ar": "ara", "ja": "jpn", "fr": "fre",
               "es": "spa", "it": "ita", "ru": "rus", "pt": "por"}
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SURE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
SES_DILLERI = {"japonca": "jpn", "türkçe": "tur", "türkçe dublaj": "tur", "ingilizce": "eng", "korece": "kor",
               "çince": "chi", "almanca": "ger", "fransızca": "fre", "ispanyolca": "spa"}
_ALTYAZI_PARCASI = re.compile(r"Stream #0:\d+(?:\[[^\]]*\])?(?:\(([^)]*)\))?: Subtitle: (\w+)(.*)$")


def ffmpeg_bul():
    """Sıra: Anindir'in yanındaki ffmpeg.exe > PATH > winget kurulumu."""
    yerel = os.environ.get("LOCALAPPDATA", "")
    adaylar = [str(ayarlar.KLASOR / "ffmpeg.exe"), shutil.which("ffmpeg"),
               os.path.join(yerel, "Microsoft", "WinGet", "Links", "ffmpeg.exe")]
    adaylar += sorted(glob.glob(os.path.join(yerel, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe")))
    for aday in adaylar:
        if aday and os.path.isfile(aday):
            return aday
    raise AnindirHatasi("ffmpeg bulunamadı. Kurmak için komut isteminde: winget install Gyan.FFmpeg "
                        "(ya da ffmpeg.exe'yi Anindir'in yanına koy).")


def _ffmeta(metin):
    """FFMETADATA değerinde özel karakterler (= ; # \\ satır sonu) kaçırılır."""
    return re.sub(r"([=;#\\\n])", r"\\\1", str(metin))


def bolum_dosyasi_yaz(isaretler, sure, yol):
    """isaretler: [(baslangic_sn, ad), ...] -> FFMETADATA bölüm (chapter) dosyası. Her bölüm bir sonrakinin
    başında, sonuncusu videonun sonunda biter."""
    satirlar = [";FFMETADATA1"]
    for i, (bas, ad) in enumerate(isaretler):
        son = isaretler[i + 1][0] if i + 1 < len(isaretler) else sure
        satirlar += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(bas * 1000)}", f"END={int(son * 1000)}",
                     f"title={_ffmeta(ad)}"]
    Path(yol).write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    return yol


def sure_oku(ffmpeg, girdi):
    """Videonun süresi (sn); okunamazsa None."""
    try:
        sonuc = _calistir([ffmpeg, "-hide_banner", "-nostdin", "-i", str(girdi)], 120, "Video süresini okuma")
    except AnindirHatasi:
        return None
    m = _SURE.search(sonuc.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def birlestir(ffmpeg, video_girdi, altyazilar, cikti, baslik="", ses=None, bolumler=None):
    """video_girdi: ffmpeg'e verilecek girdi argümanları (ör. ["-i", "video.mp4"]).
    altyazilar: [(dil_kodu, gorunen_ad, ass_yolu), ...]; ilki varsayılan açık parça olur.
    ses: ses parçasının adı (ör. "Japonca"); VLC "Parça 1" yerine bunu gösterir.
    bolumler: FFMETADATA bölüm dosyası (intro/ending işaretleri)."""
    komut = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *video_girdi]
    for _, _, yol in altyazilar:
        komut += ["-i", str(yol)]
    if bolumler:
        komut += ["-f", "ffmetadata", "-i", str(bolumler)]
    komut += ["-map", "0:v", "-map", "0:a?"]
    for i in range(len(altyazilar)):
        komut += ["-map", f"{i + 1}:0"]
    if bolumler:
        komut += ["-map_chapters", str(len(altyazilar) + 1)]
    komut += ["-c", "copy"]
    if ses:
        komut += ["-metadata:s:a:0", f"title={ses}"]
        if str(ses).strip().lower() in SES_DILLERI:
            komut += ["-metadata:s:a:0", f"language={SES_DILLERI[str(ses).strip().lower()]}"]
    for i, (dil, isim, _) in enumerate(altyazilar):
        komut += [f"-metadata:s:s:{i}", f"language={DIL_KODLARI.get(dil, dil)}",
                  f"-metadata:s:s:{i}", f"title={isim}",
                  f"-disposition:s:{i}", "default" if i == 0 else "0"]
    if baslik:
        komut += ["-metadata", f"title={baslik}"]
    komut += [str(cikti)]
    sonuc = _calistir(komut, 1800, "Video birleştirme")
    _sonucu_denetle(sonuc, cikti, "Video ve altyazı birleştirilemedi")


def _calistir(komut, sure, is_adi):
    try:
        return subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              creationflags=PENCERESIZ, timeout=sure)
    except subprocess.TimeoutExpired:
        raise AnindirHatasi(f"{is_adi} çok uzun sürdü ve durduruldu.")
    except OSError as e:
        raise AnindirHatasi(f"ffmpeg çalıştırılamadı: {e}")


def _sonucu_denetle(sonuc, cikti, mesaj):
    if sonuc.returncode != 0 or not Path(cikti).exists() or Path(cikti).stat().st_size == 0:
        gunluk.error("ffmpeg hatası (%s): %s", sonuc.returncode, sonuc.stderr[-2000:])
        hata = (sonuc.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1]
        if "No space left" in sonuc.stderr:
            raise AnindirHatasi("Diskte yer kalmadı. Yer açıp tekrar dene.")
        raise AnindirHatasi(f"{mesaj}: {hata[:300]}")


def altyazi_parcalari(ffmpeg, mkv):
    """Dosyadaki altyazı parçaları, sırasıyla: [{"dil": "tur", "kodek": "ass", "varsayilan": True}, ...]."""
    sonuc = _calistir([ffmpeg, "-hide_banner", "-nostdin", "-i", str(mkv)], 120, "Dosyayı okuma")
    parcalar = []
    for satir in sonuc.stderr.splitlines():
        m = _ALTYAZI_PARCASI.search(satir.strip())
        if m:
            parcalar.append({"dil": m.group(1) or "", "kodek": m.group(2).lower(), "varsayilan": "(default)" in m.group(3)})
    if not parcalar and "Invalid data" in sonuc.stderr:
        raise AnindirHatasi("Dosya okunamadı, bozuk olabilir.")
    return parcalar


def altyazilari_yenile(ffmpeg, mkv, donustur):
    """MKV'deki ASS altyazıları donustur(eski_ass_metni) -> yeni metin (ya da None: dokunma) ile değiştirir.
    Görüntü ve ses yeniden kodlanmaz; dil, ad, varsayılan parça ve bölümler korunur, dosya tarihi değişmez.
    Değiştirilen altyazı parçası sayısını döndürür."""
    mkv = Path(mkv)
    parcalar = altyazi_parcalari(ffmpeg, mkv)
    ass_sira = [i for i, p in enumerate(parcalar) if p["kodek"] in ("ass", "ssa")]
    if not ass_sira:
        return 0
    gecici = mkv.parent / f".stil-{mkv.stem[:60]}"  # nokta ile başlıyor: kütüphanede görünmez
    shutil.rmtree(gecici, ignore_errors=True)
    gecici.mkdir()
    try:
        komut = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(mkv)]
        for i in ass_sira:
            komut += ["-map", f"0:s:{i}", "-c", "copy", str(gecici / f"eski{i}.ass")]
        sonuc = _calistir(komut, 300, "Altyazıyı okuma")
        _sonucu_denetle(sonuc, gecici / f"eski{ass_sira[0]}.ass", "Altyazı okunamadı")

        girdiler = {}
        for i in ass_sira:
            yeni = donustur((gecici / f"eski{i}.ass").read_text(encoding="utf-8-sig", errors="replace"))
            if yeni:
                yol = gecici / f"yeni{i}.ass"
                yol.write_text(yeni, encoding="utf-8-sig")
                girdiler[i] = (len(girdiler) + 1, yol)
        if not girdiler:
            return 0

        cikti = gecici / "cikti.mkv"
        komut = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(mkv)]
        for _, yol in girdiler.values():
            komut += ["-i", str(yol)]
        komut += ["-map", "0", "-map", "-0:s"]
        for i in range(len(parcalar)):
            komut += ["-map", f"{girdiler[i][0]}:0" if i in girdiler else f"0:s:{i}"]
        komut += ["-c", "copy", "-map_metadata", "0", "-map_chapters", "0"]
        for i, p in enumerate(parcalar):
            komut += [f"-map_metadata:s:s:{i}", f"0:s:s:{i}"]
            if i in girdiler:
                komut += [f"-disposition:s:{i}", "default" if p["varsayilan"] else "0"]
        komut.append(str(cikti))
        sonuc = _calistir(komut, 1800, "Altyazı güncelleme")
        _sonucu_denetle(sonuc, cikti, "Altyazı güncellenemedi")

        eski = mkv.stat()
        if cikti.stat().st_size < eski.st_size * 0.9:  # görüntü/ses eksik kalmış olmasın
            gunluk.error("yeni dosya beklenenden küçük: %s < %s", cikti.stat().st_size, eski.st_size)
            raise AnindirHatasi("Altyazı güncellenemedi: yeni dosya eksik çıktı, eskisine dokunulmadı.")
        try:
            os.replace(cikti, mkv)
        except PermissionError:
            raise AnindirHatasi("Dosya başka bir programda (ör. VLC) açık. Kapatıp tekrar dene.")
        os.utime(mkv, ns=(eski.st_atime_ns, eski.st_mtime_ns))
        return len(girdiler)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
