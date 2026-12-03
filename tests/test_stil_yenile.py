"""Eski bölümlerin altyazısını yeniden indirmeden yeni görünüme çevirme (ffmpeg + motor + arayüz API'si)."""

import hashlib
import json
import os
import subprocess
import threading
from pathlib import Path

import pytest

from anindir import altyazi, ayarlar, ffmpeg
from anindir.hatalar import AnindirHatasi
from anindir.motor import Motor
from anindir.sunucu import Sunucu
from conftest import bekle, ffprobe
from test_yardimci_ayarlar_altyazi import ESKI_ASS

PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _eski_bolum(ffmpeg_yolu, ornek_videolar, hedef, altyazilar=("tr", "en")):
    """2.0'ın yazdığı gibi bir MKV: büyük kutulu Arial altyazı, tr varsayılan, en ikinci parça."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    video = hedef.parent / "kaynak.mp4"
    video.write_bytes(ornek_videolar["480"])
    parcalar = []
    for dil in altyazilar:
        yol = hedef.parent / f"{dil}.ass"
        yol.write_text(ESKI_ASS.replace("Merhaba", f"Merhaba-{dil}"), encoding="utf-8-sig")
        parcalar.append((dil, {"tr": "Türkçe", "en": "English"}[dil], yol))
    ffmpeg.birlestir(ffmpeg_yolu, ["-i", str(video)], parcalar, hedef, "Test Anime S01E01")
    for p in [video] + [y for _, _, y in parcalar]:
        p.unlink()
    os.utime(hedef, (1_700_000_000, 1_700_000_000))
    return hedef


def _goruntu_ozeti(ffmpeg_yolu, dosya):
    """Görüntü ve ses paketlerinin özeti: yeniden kodlanmadıysa aynı kalır."""
    c = subprocess.run([ffmpeg_yolu, "-v", "error", "-i", str(dosya), "-map", "0:v", "-map", "0:a", "-c", "copy",
                        "-f", "framemd5", "-"], capture_output=True, check=True, creationflags=PENCERESIZ)
    satirlar = [l for l in c.stdout.decode().splitlines() if l and not l.startswith("#")]
    return hashlib.sha1("\n".join(l.split(",")[-1] for l in satirlar).encode()).hexdigest(), len(satirlar)


def _altyazi(ffmpeg_yolu, dosya, sira):
    c = subprocess.run([ffmpeg_yolu, "-v", "error", "-i", str(dosya), "-map", f"0:s:{sira}", "-f", "ass", "-"],
                       capture_output=True, check=True, creationflags=PENCERESIZ)
    return c.stdout.decode("utf-8-sig")


# ------------------------------------------------------------------ ffmpeg

def test_altyazi_parcalari(ffmpeg_yolu, ornek_videolar, tmp_path):
    mkv = _eski_bolum(ffmpeg_yolu, ornek_videolar, tmp_path / "a.mkv")
    assert ffmpeg.altyazi_parcalari(ffmpeg_yolu, mkv) == [
        {"dil": "tur", "kodek": "ass", "varsayilan": True}, {"dil": "eng", "kodek": "ass", "varsayilan": False}]


def test_altyazilar_yeni_gorunume_cevrilir(ffmpeg_yolu, ornek_videolar, tmp_path):
    mkv = _eski_bolum(ffmpeg_yolu, ornek_videolar, tmp_path / "Test Anime" / "Test Anime - S01E01.mkv")
    once = _goruntu_ozeti(ffmpeg_yolu, mkv)
    sayi = ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: altyazi.yeniden_stillendir(m))
    assert sayi == 2
    # görüntü/ses yeniden kodlanmadı, dosya tarihi (kütüphane sıralaması) değişmedi
    assert _goruntu_ozeti(ffmpeg_yolu, mkv) == once and once[1] > 10
    assert int(os.path.getmtime(mkv)) == 1_700_000_000
    # parça sırası, dil, ad, varsayılan parça ve dosya başlığı korundu
    bilgi = ffprobe(ffmpeg_yolu, mkv)
    assert [s["codec_type"] for s in bilgi["streams"]] == ["video", "audio", "subtitle", "subtitle"]
    tr, en = bilgi["streams"][2], bilgi["streams"][3]
    assert (tr["tags"]["language"], tr["tags"]["title"], tr["disposition"]["default"]) == ("tur", "Türkçe", 1)
    assert (en["tags"]["language"], en["tags"]["title"], en["disposition"]["default"]) == ("eng", "English", 0)
    probe = str(Path(ffmpeg_yolu).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe"))
    baslik = subprocess.run([probe, "-v", "error", "-show_entries",
                             "format_tags=title", "-of", "json", str(mkv)], capture_output=True, text=True,
                            encoding="utf-8", creationflags=PENCERESIZ).stdout
    assert json.loads(baslik)["format"]["tags"]["title"] == "Test Anime S01E01"
    # her parça kendi metniyle, yeni stille
    yeni_tr, yeni_en = _altyazi(ffmpeg_yolu, mkv, 0), _altyazi(ffmpeg_yolu, mkv, 1)
    assert "Verdana" in yeni_tr and "Arial" not in yeni_tr and "DefaultHale" in yeni_tr
    assert altyazi.ass_olaylari(yeni_tr)[0][3].startswith(r"{\i1}Merhaba-tr,")
    assert altyazi.ass_olaylari(yeni_en)[0][3].startswith(r"{\i1}Merhaba-en,")
    assert not [p for p in mkv.parent.iterdir() if p.name.startswith(".")]  # geçici klasör kalmadı


def test_ikinci_kez_cevirmek_satirlari_cogaltmaz(ffmpeg_yolu, ornek_videolar, tmp_path):
    mkv = _eski_bolum(ffmpeg_yolu, ornek_videolar, tmp_path / "a.mkv", ("tr",))
    ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: altyazi.yeniden_stillendir(m, "buyuk", True, True))
    ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: altyazi.yeniden_stillendir(m))
    metin = _altyazi(ffmpeg_yolu, mkv, 0)
    assert len(altyazi.ass_olaylari(metin)) == 2 and metin.count("Dialogue:") == 4 and ",Verdana,45," in metin


def test_altyazisiz_dosyaya_dokunulmaz(ffmpeg_yolu, ornek_videolar, tmp_path):
    mkv = tmp_path / "a.mkv"
    mkv.write_bytes(ornek_videolar["480"])  # içinde altyazı yok
    once = mkv.read_bytes()
    assert ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: "x") == 0
    assert mkv.read_bytes() == once


def test_okunamayan_altyazi_dokunulmaz(ffmpeg_yolu, ornek_videolar, tmp_path):
    mkv = _eski_bolum(ffmpeg_yolu, ornek_videolar, tmp_path / "a.mkv", ("tr",))
    once = mkv.read_bytes()
    assert ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: None) == 0
    assert mkv.read_bytes() == once


def test_bozuk_dosya_anlasilir_hata(ffmpeg_yolu, tmp_path):
    mkv = tmp_path / "a.mkv"
    mkv.write_bytes(b"bu bir video degil" * 100)
    with pytest.raises(AnindirHatasi, match="okunamadı"):
        ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: m)
    assert mkv.read_bytes() == b"bu bir video degil" * 100


def test_birlestirme_basarisizsa_eski_dosya_kalir(ffmpeg_yolu, ornek_videolar, tmp_path, monkeypatch):
    mkv = _eski_bolum(ffmpeg_yolu, ornek_videolar, tmp_path / "a.mkv", ("tr",))
    once = mkv.read_bytes()
    gercek = ffmpeg._calistir

    def bozuk(komut, sure, is_adi):
        if is_adi == "Altyazı güncelleme":
            komut = komut[:-1] + [str(tmp_path / "yok" / "x.mkv")]  # yazılamayan çıktı
        return gercek(komut, sure, is_adi)

    monkeypatch.setattr(ffmpeg, "_calistir", bozuk)
    with pytest.raises(AnindirHatasi, match="güncellenemedi"):
        ffmpeg.altyazilari_yenile(ffmpeg_yolu, mkv, lambda m: altyazi.yeniden_stillendir(m))
    assert mkv.read_bytes() == once
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]


# ------------------------------------------------------------------ motor

def _kutuphane_bolumu(m):
    return m.kutuphane_tara()["animeler"][0]["bolumler"][0]


def test_motor_eski_bolumu_gunceller(veri, ffmpeg_yolu, ornek_videolar):
    m = Motor()
    hedef = ayarlar.cikti_klasoru(m.cfg) / "Test Anime" / "Test Anime - S01E01.mkv"
    mkv = str(_eski_bolum(ffmpeg_yolu, ornek_videolar, hedef))
    m.kutuphane.kayit_guncelle({mkv: {"gonderildi": 123.0, "anime_id": "1001"}})
    b = _kutuphane_bolumu(m)
    assert b["stil_guncel"] is False and b["gonderildi"] == 123.0  # 2.0'dan kalan: kayıtta stil yok

    assert m.stil_yenile([mkv, mkv, "C:/Windows/notepad.exe"]) == 1  # aynı dosya iki kez, klasör dışı yok sayılır
    assert m.aktif_mi() or m.durum()["yenilemeler"][mkv]["durum"] == "tamam"
    bekle(lambda: m.durum()["yenilemeler"][mkv]["durum"] == "tamam", sure=60)
    b = _kutuphane_bolumu(m)
    assert b["stil_guncel"] is True
    # telefondaki kopya eski görünümde: "gönderilmedi" sayılır, eski gönderim hatırlanır
    assert b["gonderildi"] is None and b["eski_gonderim"] == 123.0 and b["anime_id"] == "1001"
    assert "Verdana" in _altyazi(ffmpeg_yolu, mkv, 0)

    # görünüm ayarı değişince bölüm yine "eski" sayılır, yeni ayarla güncellenir
    m.ayar_guncelle({"altyazi_boyut": "buyuk", "altyazi_kalin": True})
    assert _kutuphane_bolumu(m)["stil_guncel"] is False
    m.stil_yenile([mkv])
    bekle(lambda: m.durum()["yenilemeler"][mkv]["durum"] == "tamam", sure=60)
    assert _kutuphane_bolumu(m)["stil_guncel"] is True
    assert ",Verdana,52," in _altyazi(ffmpeg_yolu, mkv, 0)
    assert _kutuphane_bolumu(m)["eski_gonderim"] == 123.0
    m.kapat(bekle=1)


def test_motor_hata_kullaniciya(veri, ornek_videolar):
    m = Motor()
    hedef = ayarlar.cikti_klasoru(m.cfg) / "X" / "X - S01E01.mkv"
    hedef.parent.mkdir(parents=True)
    hedef.write_bytes(b"bozuk" * 50)
    m.stil_yenile([str(hedef)])
    bekle(lambda: m.durum()["yenilemeler"][str(hedef.resolve())]["durum"] == "hata", sure=30)
    assert "okunamadı" in m.durum()["yenilemeler"][str(hedef.resolve())]["mesaj"]
    assert _kutuphane_bolumu(m)["stil_guncel"] is False
    m.kapat(bekle=1)


def test_gonderilen_ve_guncellenen_birbirini_beklemez(veri):
    m = Motor(arka_plan=False)
    m.cfg["iphone_adres"] = "192.168.1.5"
    hedef = ayarlar.cikti_klasoru(m.cfg) / "X" / "X - S01E01.mkv"
    hedef.parent.mkdir(parents=True)
    hedef.write_bytes(b"x")
    yol = str(hedef.resolve())
    m.gonderimler[yol] = {"durum": "gonderiliyor", "yuzde": 3, "mesaj": ""}
    assert m.stil_yenile([yol]) == 0  # gönderilirken dosya değiştirilmez
    m.gonderimler.clear()
    assert m.stil_yenile([yol]) == 1
    assert m.gonder([yol]) == 0  # güncellenirken gönderilmez
    assert m.sil([yol])["silinen"] == 0  # güncellenirken silinmez


def test_yeni_indirilen_bolum_guncel_sayilir(veri, sahte_anizium, ffmpeg_yolu):
    m = Motor()
    m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": [1], "ses": "original",
            "kalite": 480, "altyazilar": ["tr"]})
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]), sure=60)
    assert _kutuphane_bolumu(m)["stil_guncel"] is True
    m.kapat(bekle=1)


def test_zaten_varsa_stil_isaretlenmez(veri, sahte_anizium, ffmpeg_yolu, ornek_videolar):
    """Atlanan (önceden indirilmiş) bölümün altyazısı hangi görünümde bilinmez; güncel sayılmamalı."""
    m = Motor()
    _eski_bolum(ffmpeg_yolu, ornek_videolar, ayarlar.cikti_klasoru(m.cfg) / "Test Anime" / "Test Anime - S01E01.mkv")
    m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": [1], "ses": "original",
            "kalite": 480, "altyazilar": ["tr"]})
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]), sure=60)
    assert _kutuphane_bolumu(m)["stil_guncel"] is False
    m.kapat(bekle=1)


def test_api_stil_yenile(veri):
    import http.client
    s = Sunucu(("127.0.0.1", 0), Motor(arka_plan=False))
    threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=10)
        c.request("POST", "/api/stil-yenile", body=json.dumps({"dosyalar": ["C:/yok.mkv"]}),
                  headers={"Host": f"127.0.0.1:{s.server_port}", "X-Anindir": "1", "Content-Type": "application/json"})
        r = c.getresponse()
        assert r.status == 200 and json.loads(r.read()) == {"eklenen": 0}
        c.request("GET", "/api/durum", headers={"Host": f"127.0.0.1:{s.server_port}"})
        assert json.loads(c.getresponse().read())["yenilemeler"] == {}
    finally:
        s.shutdown()
        s.server_close()
