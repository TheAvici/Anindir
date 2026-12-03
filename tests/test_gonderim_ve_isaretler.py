"""2.1: intro/ending bölüm işaretleri, ses parçası adı, telefonu bekleyen gönderim sırası, durdurma,
telefonda bölüm adıyla görünme, silinenleri hatırlama ve yarım indirmelerin temizliği."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from anindir import ayarlar, bolum, ffmpeg, kutuphane, motor, vlc
from anindir.anizium import Anizium
from anindir.motor import Motor
from conftest import bekle
from sahte_sunucular import SahteVLC

PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CFG = {"ses": "original", "kalite": 1080, "altyazilar": ["tr"], "altyazi_boyut": "normal", "altyazi_kutu": False}


def _probe(ffmpeg_yolu, dosya, *ek):
    probe = str(Path(ffmpeg_yolu).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe"))
    c = subprocess.run([probe, "-v", "error", *ek, "-of", "json", str(dosya)], capture_output=True, text=True,
                       encoding="utf-8", check=True, creationflags=PENCERESIZ)
    return json.loads(c.stdout)


@pytest.fixture(scope="module")
def uzun_video(tmp_path_factory, ffmpeg_yolu):
    """İşaretlerin sığacağı 40 sn'lik küçük video."""
    yol = tmp_path_factory.mktemp("uzun") / "uzun.mp4"
    subprocess.run([ffmpeg_yolu, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=96x54:rate=5",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000", "-t", "40",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(yol)], check=True, creationflags=PENCERESIZ)
    return yol.read_bytes()


# ------------------------------------------------------------------ bölüm işaretleri

MONSTER = {"opening": {"start": "00:01:19", "end": "00:02:44"}, "next_episode": "00:22:35",
           "next_episode_end": None, "finish": None}


def test_isaretler_anizium_kurali():
    # finish yoksa next_episode "sonraki bölüm" noktası sayılır, ayrı ending yok (Anizium oynatıcısı gibi)
    assert bolum.bolum_isaretleri(MONSTER, 1442.4) == [
        (0, "Giriş"), (79, "Açılış (Opening)"), (164, "Hikâye"), (1355, "Kapanış (Ending)")]
    # finish varsa: ending aralığı (bitişi yoksa +90 sn) ve sonraki bölüm ayrı
    ic = {"opening": {"start": "00:00:00", "end": "00:01:30"}, "next_episode": "00:21:00", "finish": "00:23:00"}
    assert bolum.bolum_isaretleri(ic, 1440) == [
        (0, "Açılış (Opening)"), (90, "Hikâye"), (1260, "Kapanış (Ending)"), (1350, "Kapanış sonrası"),
        (1380, "Sonraki bölüm")]


@pytest.mark.parametrize("icerik,sure", [
    ({}, 1440), (MONSTER, None), (MONSTER, 5), ({"opening": {"start": "x", "end": None}}, 1440),
    ({"opening": {"start": "00:05:00", "end": "00:04:00"}}, 1440),  # ters aralık
    ({"opening": {"start": "00:50:00", "end": "00:51:30"}}, 1440),  # videodan sonra
    ("bozuk", 1440),
])
def test_isaretler_bozuk_ya_da_yetersizse_bos(icerik, sure):
    assert bolum.bolum_isaretleri(icerik, sure) == []


def test_bolum_dosyasi_ozel_karakterler(tmp_path):
    yol = ffmpeg.bolum_dosyasi_yaz([(0, "Giriş"), (5.5, "A=b; #c\\d")], 20, tmp_path / "b.txt")
    metin = yol.read_text(encoding="utf-8")
    assert metin.startswith(";FFMETADATA1\n") and "START=5500\nEND=20000\ntitle=A\\=b\\; \\#c\\\\d" in metin


def test_indirilen_bolumde_isaretler_ve_ses_adi(sahte_anizium, ffmpeg_yolu, tmp_path, uzun_video):
    sahte_anizium.videolar["1080"] = uzun_video
    sahte_anizium.senaryo["icerik_ek"] = {"opening": {"start": "00:00:05", "end": "00:00:12"},
                                          "next_episode": "00:00:30", "next_episode_end": None, "finish": None}
    dosya = bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 1, tmp_path)
    bolumler = _probe(ffmpeg_yolu, dosya, "-show_chapters")["chapters"]
    assert [(round(float(c["start_time"])), c["tags"]["title"]) for c in bolumler] == [
        (0, "Giriş"), (5, "Açılış (Opening)"), (12, "Hikâye"), (30, "Kapanış (Ending)")]
    assert abs(float(bolumler[-1]["end_time"]) - 40) < 1
    ses = _probe(ffmpeg_yolu, dosya, "-show_entries", "stream=codec_type:stream_tags=title,language")["streams"][1]
    assert ses["codec_type"] == "audio" and ses["tags"] == {"title": "Japonca", "language": "jpn"}


def test_isaret_yoksa_bolum_eklenmez(sahte_anizium, ffmpeg_yolu, tmp_path):
    dosya = bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 2, tmp_path)
    assert _probe(ffmpeg_yolu, dosya, "-show_chapters")["chapters"] == []
    assert not list(dosya.parent.glob(".indiriliyor-*"))


def test_sure_oku(ffmpeg_yolu, tmp_path, uzun_video):
    (tmp_path / "v.mp4").write_bytes(uzun_video)
    assert abs(ffmpeg.sure_oku(ffmpeg_yolu, tmp_path / "v.mp4") - 40) < 1
    (tmp_path / "bozuk.mp4").write_bytes(b"x" * 100)
    assert ffmpeg.sure_oku(ffmpeg_yolu, tmp_path / "bozuk.mp4") is None


# ------------------------------------------------------------------ iPhone'a gönderim

def _indirilmis(veri, n=2, ad="Test Anime", baslangic=1):
    klasor = ayarlar.cikti_klasoru(ayarlar.oku()) / ad
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = []
    for i in range(baslangic, baslangic + n):
        p = klasor / f"{ad} - S01E{i:02d}.mkv"
        p.write_bytes(os.urandom(100_000))
        yollar.append(str(p.resolve()))
    return yollar


@pytest.fixture
def hizli(monkeypatch):
    monkeypatch.setattr(motor, "TEKRAR_BEKLEME", 0.05)
    monkeypatch.setattr(motor, "TELEFON_YOKLAMA", 0.1)
    monkeypatch.setattr(motor, "TELEFON_BEKLEME", 30)


def test_telefon_adinda_bolum_adi_ve_hane(veri, sahte_vlc):
    m = Motor()
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    a, b = _indirilmis(veri, 2)
    c = _indirilmis(veri, 1, baslangic=100)[0]
    m.kutuphane.kayit_guncelle({a: {"bolum_adi": 'Başlangıç: "ilk" gün', "hane": 2},
                                c: {"bolum_adi": "Yüzüncü", "hane": 3}, b: {"hane": 3}})
    assert m.vlc_adi(a) == "Test Anime - S01E01 - Başlangıç ilk gün.mkv"
    assert m.vlc_adi(b) == "Test Anime - S01E002.mkv"  # 100+ bölümlü sezon: VLC'de E002 < E100
    assert m.vlc_adi(c) == "Test Anime - S01E100 - Yüzüncü.mkv"
    assert m.vlc_adi(str(Path(a).with_name("Film.mkv"))) == "Film.mkv"
    m.gonder([a, b, c])
    bekle(lambda: all(g["durum"] == "gonderildi" for g in m.durum()["gonderimler"].values()))
    assert set(sahte_vlc.alinan) == {"Test Anime - S01E01 - Başlangıç ilk gün.mkv", "Test Anime - S01E002.mkv",
                                     "Test Anime - S01E100 - Yüzüncü.mkv"}
    m.kapat(bekle=1)


def test_durdur_tekrar_beklemesinde_sessizce_durur(veri, sahte_vlc, monkeypatch):
    monkeypatch.setattr(motor, "TEKRAR_BEKLEME", 3)
    sahte_vlc.senaryo["vlc_kopar"] = 5
    m = Motor()
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yol = _indirilmis(veri, 1)[0]
    m.gonder([yol])
    bekle(lambda: "tekrar deneniyor" in m.durum()["gonderimler"].get(yol, {}).get("mesaj", ""))
    m.gonderimi_durdur()
    bekle(lambda: yol not in m.durum()["gonderimler"], sure=3)  # hata göstermeden kalkar
    time.sleep(3.5)
    assert sahte_vlc.sayac.get("kopma") == 1  # durdurduktan sonra yeni yükleme denenmedi
    m.kapat(bekle=1)


def test_durdurulan_gonderim_yeni_istekle_canlanmaz(veri, sahte_vlc):
    m = Motor(arka_plan=False)
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    a, b = _indirilmis(veri, 2)
    m.gonder([a])
    eski, eski_iptal = m.gonderim_kuyrugu.get_nowait()
    m.gonderimi_durdur()
    m.gonder([b])
    assert eski_iptal.is_set() and not m.gonderim_iptal.is_set()
    with pytest.raises(Exception):
        vlc.gonder(sahte_vlc.adres, "", eski, iptal=eski_iptal)  # ön kontrolden önce durur
    assert not sahte_vlc.alinan


def test_telefon_uyuyunca_sira_bekler_ve_devam_eder(veri, hizli):
    vlc_ = SahteVLC()
    port = int(vlc_.adres.rsplit(":", 1)[1])
    vlc_.kapat()  # telefon uykuda: bağlantı reddediliyor
    vlc.onbellegi_temizle()
    m = Motor()
    m.ayar_guncelle({"iphone_adres": f"127.0.0.1:{port}"})
    yollar = _indirilmis(veri, 3)
    m.gonder(yollar)
    bekle(lambda: m.durum()["gonderimler"][yollar[0]].get("telefon_bekleniyor"), sure=10)
    g = m.durum()["gonderimler"]
    assert "Bekleniyor" in g[yollar[0]]["mesaj"] and g[yollar[1]]["durum"] == g[yollar[2]]["durum"] == "bekliyor"
    assert m.aktif_mi()
    yeni = SahteVLC(port=port)  # telefon uyandı
    try:
        bekle(lambda: all(x["durum"] == "gonderildi" for x in m.durum()["gonderimler"].values()), sure=20)
        assert len(yeni.alinan) == 3
    finally:
        m.kapat(bekle=1)
        yeni.kapat()
        vlc.onbellegi_temizle()


def test_telefon_hic_gelmezse_tek_sebeple_biter(veri, hizli, monkeypatch):
    monkeypatch.setattr(motor, "TELEFON_BEKLEME", 0.6)
    vlc.onbellegi_temizle()
    m = Motor()
    m.ayar_guncelle({"iphone_adres": "127.0.0.1:9"})  # kimse dinlemiyor
    yollar = _indirilmis(veri, 3)
    basla = time.monotonic()
    m.gonder(yollar)
    bekle(lambda: all(x["durum"] == "hata" for x in m.durum()["gonderimler"].values()), sure=20)
    assert time.monotonic() - basla < 15  # dosya başına ayrı ayrı beklemedi
    g = m.durum()["gonderimler"]
    assert "ulaşılamadı" in g[yollar[0]]["mesaj"]
    assert g[yollar[1]]["mesaj"] == g[yollar[2]]["mesaj"] == "Gönderilmedi: iPhone'a ulaşılamadı."
    assert not m.aktif_mi()
    m.kapat(bekle=1)


def test_telefon_beklerken_durdurulabilir(veri, hizli):
    vlc.onbellegi_temizle()
    m = Motor()
    m.ayar_guncelle({"iphone_adres": "127.0.0.1:9"})
    yollar = _indirilmis(veri, 2)
    m.gonder(yollar)
    bekle(lambda: m.durum()["gonderimler"].get(yollar[0], {}).get("telefon_bekleniyor"), sure=10)
    m.gonderimi_durdur()
    bekle(lambda: m.durum()["gonderimler"] == {}, sure=5)
    m.kapat(bekle=1)


def test_yeniden_gonderilince_eski_gonderim_temizlenir(veri, sahte_vlc):
    m = Motor()
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yol = _indirilmis(veri, 1)[0]
    m.kutuphane.kayit_guncelle({yol: {"eski_gonderim": 5.0}})
    m.gonder([yol])
    bekle(lambda: m.durum()["gonderimler"][yol]["durum"] == "gonderildi")
    b = m.kutuphane_tara()["animeler"][0]["bolumler"][0]
    assert b["gonderildi"] and b["eski_gonderim"] is None
    m.kapat(bekle=1)


# ------------------------------------------------------------------ silinenler ve yarım indirmeler

LINK = "https://anizium.co/watch/1001?season=1&episode=1&u=555"


def test_silinen_bolumler_indirilmis_sayilir(veri, sahte_anizium, monkeypatch):
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", lambda yollar: [os.remove(p) for p in yollar])
    m = Motor(arka_plan=False)
    yollar = _indirilmis(veri, 2)
    m.kutuphane.kayit_guncelle({yollar[0]: {"anime_id": "1001", "gonderildi": 1.0}})
    m.sil([yollar[0]])
    b = m.bilgi(LINK)
    assert b["sezonlar"][0]["hane"] == 2
    durumlar = [(x["numara"], x["indirildi"], x["silindi"]) for x in b["sezonlar"][0]["bolumler"]]
    assert durumlar == [(1, False, True), (2, True, False), (3, False, False)]
    t = m.kutuphane_tara()
    assert t["gecmis"][0]["anime"] == "Test Anime" and [x["bolum"] for x in t["gecmis"][0]["bolumler"]] == [1]


def test_yeniden_indirilince_silindi_kalkar(veri, sahte_anizium, ffmpeg_yolu, monkeypatch):
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", lambda yollar: [os.remove(p) for p in yollar])
    m = Motor()
    m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": [1], "altyazilar": ["tr"], "hane": 3})
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]), sure=60)
    yol = m.kutuphane_tara()["animeler"][0]["bolumler"][0]["yol"]
    assert m.vlc_adi(yol).startswith("Test Anime - S01E001")
    m.sil([yol])
    assert m.bilgi(LINK)["sezonlar"][0]["bolumler"][0]["silindi"]
    m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": [1], "altyazilar": ["tr"]})
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]) and Path(yol).exists(), sure=60)
    bilgi = m.bilgi(LINK)["sezonlar"][0]["bolumler"][0]
    assert bilgi["indirildi"] and not bilgi["silindi"] and m.kutuphane_tara()["gecmis"] == []
    m.kapat(bekle=1)


def test_listeden_kaldirilan_yarim_indirme_silinir(veri, sahte_anizium, ffmpeg_yolu, monkeypatch):
    silinen = []
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder",
                        lambda yollar: [silinen.append(str(p)) or __import__("shutil").rmtree(p) for p in yollar])
    sahte_anizium.senaryo["video_yavas"] = 0.01
    m = Motor()
    m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": [1, 2], "altyazilar": ["tr"]})
    isler = {i["bolum"]: i["id"] for i in m.durum()["isler"]}
    bekle(lambda: any(i["indirilen"] > 0 for i in m.durum()["isler"]), sure=20)
    m.tumunu_duraklat()
    bekle(lambda: all(i["durum"] == "iptal" for i in m.durum()["isler"]), sure=20)
    cikti = ayarlar.cikti_klasoru(m.cfg)
    klasorler = {b: bolum.gecici_klasor(cikti, "Test Anime", 1, b) for b in (1, 2)}
    # duraklatılan işlerin yarım dosyaları "temizle"de silinmez, kütüphane listesinde de görünmez
    assert m.kutuphane_tara()["yarim"] == []
    assert m.yarimlari_temizle() == {"bosalan": 0}
    m.kaldir(isler[1])
    assert str(klasorler[1]) in [str(Path(s)) for s in silinen] and not klasorler[1].exists()
    # kuyruktan kaldırılmadan kalan sahipsiz yarım klasör "temizle" ile gider
    m.isler.clear()
    assert klasorler[2].exists() and [y["ad"] for y in m.kutuphane_tara()["yarim"]] == ["S01E02"]
    assert m.yarimlari_temizle()["bosalan"] > 0
    assert not klasorler[2].exists() and m.kutuphane_tara()["yarim"] == []
    m.kapat(bekle=1)


# ------------------------------------------------------------------ telefonda zaten olanlar

def test_telefondakiler_gercek_vlc_sayfasindan(sahte_vlc):
    sahte_vlc.senaryo["telefonda"] = ["Monster - S01E63 - Alakasız Cinayetler.mkv", "Monster - S01E63-1.mkv",
                                      'Tırnak "ve" & işaret.mkv']
    adlar = vlc.telefondakiler(sahte_vlc.adres)
    assert adlar == {"Monster - S01E63 - Alakasız Cinayetler.mkv", "Monster - S01E63-1.mkv", 'Tırnak "ve" & işaret.mkv'}
    assert vlc.telefondakiler("127.0.0.1:9") is None  # okunamazsa gönderimi engellemez


@pytest.mark.parametrize("ad,anahtar", [
    ("Monster - S01E63 - Alakasız Cinayetler.mkv", ("monster", 1, 63)),
    ("Monster - S01E063.mkv", ("monster", 1, 63)),
    ("MONSTER - S01E63-1.mkv", ("monster", 1, 63)),
    ("Monster - S01E630.mkv", ("monster", 1, 630)),
    ("Bir Film.mkv", None),
])
def test_bolum_anahtari(ad, anahtar):
    assert vlc.bolum_anahtari(ad) == anahtar


def test_telefonda_olan_ikinci_kez_gonderilmez(veri, sahte_vlc):
    # telefonda E01 eski adla, E02 VLC'nin "-1" kopyasıyla duruyor; E03 yok
    sahte_vlc.senaryo["telefonda"] = ["Test Anime - S01E01.mkv", "Test Anime - S01E02 - Eski ad-1.mkv"]
    m = Motor()
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    e1, e2, e3 = _indirilmis(veri, 3)
    m.kutuphane.kayit_guncelle({e2: {"eski_gonderim": 9.0}})  # altyazısı güncellenmiş, telefondaki eski
    m.gonder([e1, e2, e3])
    bekle(lambda: all(g["durum"] not in ("bekliyor", "gonderiliyor") for g in m.durum()["gonderimler"].values()))
    g = m.durum()["gonderimler"]
    assert g[e1]["durum"] == g[e2]["durum"] == "telefonda" and g[e3]["durum"] == "gonderildi"
    assert "eski görünümde" in g[e2]["mesaj"] and "Zaten iPhone'da" in g[e1]["mesaj"]
    assert list(sahte_vlc.alinan) == ["Test Anime - S01E03.mkv"]
    kayit = {b["bolum"]: b for b in m.kutuphane_tara()["animeler"][0]["bolumler"]}
    assert kayit[1]["gonderildi"] and not kayit[2]["gonderildi"] and kayit[3]["gonderildi"]
    # kullanıcı VLC'de eskisini silip tekrar gönderince gider (yeni gönderim telefonu yeniden okur)
    sahte_vlc.senaryo["telefonda"] = []
    m.gonder([e2])
    bekle(lambda: m.durum()["gonderimler"][e2]["durum"] == "gonderildi")
    m.kapat(bekle=1)


def test_vlc_adi_ios_sinirini_asmaz(veri):
    m = Motor(arka_plan=False)
    yol = _indirilmis(veri, 1, ad="Ç" * 60)[0]
    m.kutuphane.kayit_guncelle({yol: {"bolum_adi": "Ğ" * 80}})
    ad = m.vlc_adi(yol)
    assert len(ad.encode("utf-8")) <= 200 and ad.endswith(".mkv") and " - S01E01" in ad
