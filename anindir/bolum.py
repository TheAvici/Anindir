"""Bir bölümü uçtan uca indirir: bilgi → altyazılar → video → MKV."""

import hashlib
import logging
import shutil
from pathlib import Path
from urllib.parse import urlparse

from . import altyazi, anizium, ffmpeg, indirici
from .hatalar import AnindirHatasi
from .yardimci import dosya_adi_temizle

gunluk = logging.getLogger(__name__)


def _sessiz(*_a, **_k):
    pass


def cikti_yolu(cikti, anime_adi, sezon, bolum):
    """Dizi: <cikti>/<Ad>/<Ad> - S01E05.mkv · Film: <cikti>/<Ad>.mkv"""
    ad = dosya_adi_temizle(anime_adi)
    if sezon is None:
        return Path(cikti) / f"{ad}.mkv"
    return Path(cikti) / ad / f"{ad} - S{int(sezon):02d}E{int(bolum):02d}.mkv"


def gecici_klasor(cikti, anime_adi, sezon, bolum):
    """Yarım indirmenin tutulduğu gizli klasör (sabit adlı: yarıda kalırsa sonra kaldığı yerden devam eder)."""
    dosya = cikti_yolu(cikti, anime_adi, sezon, bolum)
    return dosya.parent / (".indiriliyor-" + (f"S{int(sezon):02d}E{int(bolum):02d}" if sezon is not None else dosya.stem))


def _saniye(deger):
    """Anizium zamanı ("00:01:19", "01:19", 79) -> saniye; okunamazsa None."""
    if isinstance(deger, (int, float)) and not isinstance(deger, bool):
        return float(deger)
    try:
        parca = [float(x) for x in str(deger).strip().split(":")]
    except ValueError:
        return None
    if not 1 <= len(parca) <= 3 or any(p < 0 for p in parca):
        return None
    sonuc = 0.0
    for p in parca:
        sonuc = sonuc * 60 + p
    return sonuc


def bolum_isaretleri(icerik, sure):
    """Anizium'un 'İntroyu atla / Endingi atla / Sonraki bölüm' zamanlarından MKV bölümleri (chapter):
    [(baslangic_sn, ad), ...]. Oynatıcısındaki kuralın aynısı: 'finish' yoksa 'next_episode' finish sayılır
    ve ayrı bir ending gösterilmez. İşe yarar en az iki bölüm çıkmazsa boş liste."""
    if not isinstance(icerik, dict) or not sure or sure < 10:
        return []
    acilis = icerik.get("opening") if isinstance(icerik.get("opening"), dict) else {}
    a_bas, a_son = _saniye(acilis.get("start")), _saniye(acilis.get("end"))
    ending, ending_son = _saniye(icerik.get("next_episode")), _saniye(icerik.get("next_episode_end"))
    bitis = _saniye(icerik.get("finish"))
    if not bitis and ending:
        bitis, ending = ending, None
    noktalar = [(0.0, "Giriş")]
    if a_bas is not None and a_son and a_son > a_bas:
        noktalar += [(a_bas, "Açılış (Opening)"), (a_son, "Hikâye")]
    if ending:
        noktalar.append((ending, "Kapanış (Ending)"))
        e_son = ending_son if ending_son and ending_son > ending else ending + 90
        if not bitis or e_son < bitis:
            noktalar.append((e_son, "Kapanış sonrası"))
        if bitis and bitis > ending:
            noktalar.append((bitis, "Sonraki bölüm"))
    elif bitis:
        noktalar.append((bitis, "Kapanış (Ending)"))  # Anizium'da "sonraki bölüm" düğmesi kapanışta çıkar
    sonuc = []
    for bas, ad in sorted(noktalar, key=lambda n: n[0]):
        if bas >= sure - 1:
            continue  # videonun sonundaki ya da sonrasındaki işaretler
        if sonuc and bas - sonuc[-1][0] < 1:
            sonuc[-1] = (sonuc[-1][0], ad)  # neredeyse aynı anda iki işaret (ör. açılış 0:00'da): sonrakinin adı
            continue
        sonuc.append((bas, ad))
    return sonuc if len(sonuc) >= 2 else []


def ses_grubu_sec(gruplar, tercih):
    tercih = str(tercih or "").lower()
    for g in gruplar:
        if tercih and tercih in (str(g.get("group", "")).lower(), str(g.get("name", "")).lower()):
            return g
    return gruplar[0]


def kalite_sec(ogeler, ust_sinir):
    """Üst sınırı aşmayan en yüksek kalite; hiçbiri uymuyorsa en düşüğü."""
    ogeler = sorted((o for o in ogeler if o.get("link")), key=lambda x: x.get("quality") or 0, reverse=True)
    if not ogeler:
        raise AnindirHatasi("Bu bölümde indirilebilir kalite yok.")
    if ust_sinir:
        uygun = [o for o in ogeler if (o.get("quality") or 0) <= int(ust_sinir)]
        return uygun[0] if uygun else ogeler[-1]
    return ogeler[0]


def hls_kontrol(oturum, url):
    """HLS kaynağında şifreleme/DRM varsa durdurur (Anindir korumalı içeriği indirmez)."""
    metin = oturum.get(url, headers={"Referer": anizium.EMBED_HOST + "/"}, timeout=30).text
    for satir in metin.splitlines():
        if satir.startswith(("#EXT-X-KEY", "#EXT-X-SESSION-KEY")) and "METHOD=NONE" not in satir:
            raise AnindirHatasi("Bu bölüm şifreli (DRM) bir akış kullanıyor; indirilemez.")


def bolum_indir(api, cfg, ffmpeg_yolu, anime_id, sezon, bolum, cikti, bildir=_sessiz, iptal=None, ffmpeg_bul=None):
    """Bölümü indirip MKV yapar ve dosya yolunu döndürür.
    cfg: ses, kalite, altyazilar, altyazi_boyut, altyazi_kutu, altyazi_kalin.
    bildir(olay, **veri): basladi / video / uyari / birlestiriliyor / atlandi / tamam."""
    veri = api.kaynak(anime_id, sezon, bolum)
    icerik = veri.get("content") or {}
    anime_adi = str(icerik.get("name") or f"anime-{anime_id}")
    dosya = cikti_yolu(cikti, anime_adi, sezon, bolum)
    etiket = anime_adi + (f" S{int(sezon):02d}E{int(bolum):02d}" if sezon is not None else "")

    if dosya.exists():
        bildir("atlandi", etiket=etiket, dosya=str(dosya))
        return dosya
    dosya.parent.mkdir(parents=True, exist_ok=True)

    grup = ses_grubu_sec(veri["groups"], cfg.get("ses"))
    oge = kalite_sec(grup["items"], cfg.get("kalite"))
    tur = str(oge.get("type") or grup.get("type") or "mp4").lower()
    bildir("basladi", etiket=etiket, ses=grup.get("name"), kalite=oge.get("quality"))

    # Sabit adlı (kısa) geçici klasör: yarıda kalırsa sonraki çalıştırmada video kaldığı yerden devam eder.
    gecici = gecici_klasor(cikti, anime_adi, sezon, bolum)
    gecici.mkdir(exist_ok=True)

    # altyazılar: seçilen dil yoksa uyarı; varsa ama indirilemezse hata (Japonca bölüm altyazısız işe yaramaz)
    altyazilar = []
    mevcut = {s.get("group"): s for s in veri.get("subtitles") or [] if isinstance(s, dict) and s.get("link")}
    for dil in cfg.get("altyazilar") or []:
        s = mevcut.get(dil)
        if not s:
            bildir("uyari", mesaj=f"'{dil}' altyazısı bu bölümde yok.")
            continue
        yol = gecici / f"{dil}.ass"
        try:
            altyazi.ass_yaz(api.altyazi(s["link"]), yol, cfg.get("altyazi_boyut", "normal"),
                            bool(cfg.get("altyazi_kutu")), bool(cfg.get("altyazi_kalin")))
        except AnindirHatasi as e:
            raise AnindirHatasi(f"{s.get('name') or dil} altyazısı alınamadı: {e}")
        altyazilar.append((dil, s.get("name") or dil, yol))
    if not altyazilar:
        bildir("uyari", mesaj="altyazı eklenmeyecek.")

    # video
    if tur in ("hls", "m3u8") or ".m3u8" in oge["link"]:
        hls_kontrol(api.oturum, oge["link"])
        video_girdi = ["-headers", f"Referer: {anizium.EMBED_HOST}/\r\nUser-Agent: {anizium.UA}\r\n", "-i", oge["link"]]
        bildir("uyari", mesaj="HLS akışı ffmpeg ile alınıyor…")
    else:
        # Yarım dosya kaynağa (kalite/ses) bağlı; sunucu adı (.site/.sbs) değişebilir, yol aynı kaldıkça aynı dosyadır.
        video = gecici / f"video-{hashlib.sha1(urlparse(oge['link']).path.encode()).hexdigest()[:10]}.mp4"
        indirici.dosya_indir(api.oturum, oge["link"], video, bildir=bildir, iptal=iptal, referer=anizium.EMBED_HOST + "/")
        video_girdi = ["-i", str(video)]

    bildir("birlestiriliyor")
    # intro/ending işaretleri: VLC'de ••• → Bölümler'den tek dokunuşla introyu atlamak için
    bolumler = None
    if video_girdi[0] == "-i":
        sure = ffmpeg.sure_oku(ffmpeg_yolu, video_girdi[1])
        isaretler = bolum_isaretleri(icerik, sure)
        if isaretler:
            bolumler = ffmpeg.bolum_dosyasi_yaz(isaretler, sure, gecici / "bolumler.txt")
    gecici_cikti = gecici / "cikti.mkv"
    ffmpeg.birlestir(ffmpeg_yolu, video_girdi, altyazilar, gecici_cikti, etiket, ses=grup.get("name"), bolumler=bolumler)
    gecici_cikti.replace(dosya)
    shutil.rmtree(gecici, ignore_errors=True)
    bildir("tamam", etiket=etiket, dosya=str(dosya))
    return dosya
