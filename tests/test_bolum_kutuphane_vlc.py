import os
import threading

import pytest

from anindir import bolum, kutuphane, vlc
from anindir.anizium import Anizium
from anindir.hatalar import AnindirHatasi, BaglantiHatasi, IptalEdildi
from anindir.kutuphane import Kutuphane
from conftest import ffprobe

CFG = {"ses": "original", "kalite": 1080, "altyazilar": ["tr", "en"], "altyazi_boyut": "normal", "altyazi_kutu": False}


def _olaylar():
    liste = []
    return liste, (lambda o, **v: liste.append((o, v)))


# ------------------------------------------------------------------ seçim yardımcıları

def test_kalite_sec():
    ogeler = [{"quality": 480, "link": "a"}, {"quality": 1080, "link": "b"}, {"quality": 2160, "link": "c"}]
    assert bolum.kalite_sec(ogeler, 1080)["link"] == "b"
    assert bolum.kalite_sec(ogeler, 720)["link"] == "a"
    assert bolum.kalite_sec(ogeler, None)["link"] == "c"
    assert bolum.kalite_sec(ogeler, 360)["link"] == "a"  # hiçbiri uymazsa en düşüğü
    with pytest.raises(AnindirHatasi):
        bolum.kalite_sec([{"quality": 480}], 1080)


def test_ses_grubu_sec():
    gruplar = [{"group": "original", "name": "Japonca"}, {"group": "tr-dub", "name": "Türkçe Dublaj"}]
    assert bolum.ses_grubu_sec(gruplar, "tr-dub")["group"] == "tr-dub"
    assert bolum.ses_grubu_sec(gruplar, "türkçe dublaj")["group"] == "tr-dub"
    assert bolum.ses_grubu_sec(gruplar, "yok")["group"] == "original"


def test_cikti_yolu(tmp_path):
    assert bolum.cikti_yolu(tmp_path, "Monster", 1, 5) == tmp_path / "Monster" / "Monster - S01E05.mkv"
    assert bolum.cikti_yolu(tmp_path, "Bir Film", None, None) == tmp_path / "Bir Film.mkv"


# ------------------------------------------------------------------ bölüm indirme (gerçek ffmpeg)

def test_bolum_indir_uctan_uca(sahte_anizium, ffmpeg_yolu, tmp_path):
    olaylar, bildir = _olaylar()
    dosya = bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 2, tmp_path, bildir=bildir)
    assert dosya == tmp_path / "Test Anime" / "Test Anime - S01E02.mkv"
    bilgi = ffprobe(ffmpeg_yolu, dosya)
    turler = [s["codec_type"] for s in bilgi["streams"]]
    assert turler == ["video", "audio", "subtitle", "subtitle"]
    tr, en = bilgi["streams"][2], bilgi["streams"][3]
    assert tr["tags"]["language"] == "tur" and tr["disposition"]["default"] == 1
    assert en["tags"]["language"] == "eng" and en["disposition"]["default"] == 0
    assert float(bilgi["format"]["duration"]) > 2.5
    assert [o for o, _ in olaylar][0] == "basladi" and olaylar[-1][0] == "tamam"
    assert not list((tmp_path / "Test Anime").glob(".indiriliyor-*"))  # geçici klasör temizlendi
    assert sahte_anizium.istekler[-1]["yol"].endswith("1080.original.mp4") or any(
        i["yol"].endswith("1080.original.mp4") for i in sahte_anizium.istekler)


def test_varsa_atlanir(sahte_anizium, ffmpeg_yolu, tmp_path):
    dosya = bolum.cikti_yolu(tmp_path, "Test Anime", 1, 1)
    dosya.parent.mkdir(parents=True)
    dosya.write_bytes(b"var")
    olaylar, bildir = _olaylar()
    assert bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 1, tmp_path, bildir=bildir) == dosya
    assert olaylar[0][0] == "atlandi" and "video" not in sahte_anizium.sayac


def test_dublaj_ve_istenmeyen_dil(sahte_anizium, ffmpeg_yolu, tmp_path):
    olaylar, bildir = _olaylar()
    cfg = {**CFG, "ses": "tr-dub", "altyazilar": ["tr", "de"]}
    dosya = bolum.bolum_indir(Anizium("555"), cfg, ffmpeg_yolu, "1001", 1, 1, tmp_path, bildir=bildir)
    assert any(o == "uyari" and "'de'" in v["mesaj"] for o, v in olaylar)
    assert [s["codec_type"] for s in ffprobe(ffmpeg_yolu, dosya)["streams"]].count("subtitle") == 1
    assert any(i["yol"].endswith("720.dub.mp4") for i in sahte_anizium.istekler)


def test_altyazisiz_bolum(sahte_anizium, ffmpeg_yolu, tmp_path):
    sahte_anizium.senaryo["altyazisiz"] = True
    olaylar, bildir = _olaylar()
    dosya = bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 1, tmp_path, bildir=bildir)
    assert "subtitle" not in [s["codec_type"] for s in ffprobe(ffmpeg_yolu, dosya)["streams"]]
    assert any(o == "uyari" and "altyazı eklenmeyecek" in v["mesaj"] for o, v in olaylar)


@pytest.mark.parametrize("senaryo", [{"altyazi_bos": True}, {"altyazi_http": 500}, {"altyazi_bozuk": True}])
def test_altyazi_alinamazsa_hata(sahte_anizium, ffmpeg_yolu, tmp_path, senaryo):
    sahte_anizium.senaryo.update(senaryo)
    with pytest.raises(AnindirHatasi, match="Türkçe altyazısı alınamadı"):
        bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 1, tmp_path)


def test_film(sahte_anizium, ffmpeg_yolu, tmp_path):
    dosya = bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "2002", None, None, tmp_path)
    assert dosya == tmp_path / "Test Film.mkv" and dosya.stat().st_size > 0


def test_kalite_degisince_yarim_dosyalar_karismaz(sahte_anizium, ffmpeg_yolu, tmp_path, ornek_videolar):
    """1080p yarıda kalıp 480p seçilirse 480p baştan iner; iki dosya birbirine eklenmez."""
    gecici = tmp_path / "Test Anime" / ".indiriliyor-S01E01"
    gecici.mkdir(parents=True)
    api = Anizium("555")
    link1080 = next(o["link"] for o in api.kaynak("1001", 1, 1)["groups"][0]["items"] if o["quality"] == 1080)
    import hashlib
    from urllib.parse import urlparse
    ad = f"video-{hashlib.sha1(urlparse(link1080).path.encode()).hexdigest()[:10]}.mp4.part"
    (gecici / ad).write_bytes(ornek_videolar["1080"][:2000])
    dosya = bolum.bolum_indir(api, {**CFG, "kalite": 480}, ffmpeg_yolu, "1001", 1, 1, tmp_path)
    assert float(ffprobe(ffmpeg_yolu, dosya)["format"]["duration"]) > 2.5


def test_iptal(sahte_anizium, ffmpeg_yolu, tmp_path):
    iptal = threading.Event()
    iptal.set()
    with pytest.raises(IptalEdildi):
        bolum.bolum_indir(Anizium("555"), CFG, ffmpeg_yolu, "1001", 1, 1, tmp_path, iptal=iptal)


def test_ffmpeg_hatasi_anlasilir(sahte_anizium, tmp_path):
    with pytest.raises(AnindirHatasi, match="ffmpeg çalıştırılamadı|birleştirilemedi"):
        bolum.bolum_indir(Anizium("555"), CFG, str(tmp_path / "yok.exe"), "1001", 1, 1, tmp_path)


# ------------------------------------------------------------------ kütüphane

def _kutuphane(tmp_path):
    k = Kutuphane(lambda: tmp_path)
    (tmp_path / "Anime A").mkdir()
    for n in (2, 1, 10):
        (tmp_path / "Anime A" / f"Anime A - S01E{n:02d}.mkv").write_bytes(b"x" * n)
    (tmp_path / "Anime A" / ".indiriliyor-S01E11").mkdir()
    (tmp_path / "Anime A" / ".indiriliyor-S01E11" / "cikti.mkv").write_bytes(b"y")
    (tmp_path / "Anime A" / "not.txt").write_text("x")
    (tmp_path / "Bir Film.mkv").write_bytes(b"f")
    return k


def test_kutuphane_tarama(tmp_path):
    t = _kutuphane(tmp_path).tara()
    adlar = {a["anime"]: [b["bolum"] for b in a["bolumler"]] for a in t["animeler"]}
    assert adlar == {"Anime A": [1, 2, 10], "Filmler": [None]}
    a = next(x for x in t["animeler"] if x["anime"] == "Anime A")
    assert a["boyut"] == 13 and t["disk"]["bos"] > 0


def test_kutuphane_kayit(tmp_path):
    k = _kutuphane(tmp_path)
    yol = str(tmp_path / "Anime A" / "Anime A - S01E01.mkv")
    k.kayit_guncelle({yol: {"bolum_adi": "İlk", "anime_id": "7"}})
    k.kayit_guncelle({yol: {"bolum_adi": "Değişmemeli"}}, sadece_eksikse=True)
    k.kayit_guncelle({str(tmp_path.parent / "disari.mkv"): {"bolum_adi": "x"}})  # klasör dışı yok sayılır
    b = next(b for a in k.tara()["animeler"] for b in a["bolumler"] if b["yol"] == yol)
    assert b["bolum_adi"] == "İlk" and b["anime_id"] == "7"
    assert next(a for a in k.tara()["animeler"] if a["anime"] == "Anime A")["anime_id"] == "7"
    assert len(k.kayit_oku()) == 1


def test_kayit_bozuksa_bos(tmp_path):
    k = _kutuphane(tmp_path)
    (tmp_path / kutuphane.KAYIT_DOSYASI).write_text("{bozuk", encoding="utf-8")
    assert k.kayit_oku() == {} and k.tara()["animeler"]


def test_icindeki_mkv(tmp_path):
    k = _kutuphane(tmp_path)
    dis = tmp_path.parent / "dis.mkv"
    dis.write_bytes(b"x")
    assert k.icindeki_mkv(tmp_path / "Bir Film.mkv")
    assert k.icindeki_mkv(dis) is None
    assert k.icindeki_mkv(tmp_path / "Anime A" / ".." / ".." / "dis.mkv") is None
    assert k.icindeki_mkv(tmp_path / "Anime A" / "not.txt") is None
    assert k.icindeki_mkv(tmp_path / "Anime A" / "yok.mkv") is None
    assert k.icindeki_mkv(None) is None


def test_silme(tmp_path, monkeypatch):
    silinen = []
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", lambda yollar: [silinen.append(p) or os.remove(p) for p in yollar])
    k = _kutuphane(tmp_path)
    yollar = [str(tmp_path / "Anime A" / f"Anime A - S01E{n:02d}.mkv") for n in (1, 2, 10)]
    k.kayit_guncelle({yollar[0]: {"bolum_adi": "x", "anime_id": "7", "gonderildi": 5.0, "stil": "eski"}})
    sayi, bayt = k.sil(yollar + [str(tmp_path.parent / "dis.mkv"), "C:/Windows/notepad.exe"])
    assert (sayi, bayt) == (3, 13) and len(silinen) == 3
    assert (tmp_path / "Anime A").exists()  # içinde başka dosyalar var, klasör kalır
    t = k.tara()
    assert [a["anime"] for a in t["animeler"]] == ["Filmler"]
    # silinenler unutulmaz: "kaldığın yerden devam" ve "indirilmeyenler" için geçmişte kalır
    kayit = k.kayit_oku()
    assert set(kayit) == {f"Anime A/Anime A - S01E{n:02d}.mkv" for n in (1, 2, 10)}
    assert kayit["Anime A/Anime A - S01E01.mkv"]["gonderildi"] == 5.0 and "stil" not in kayit["Anime A/Anime A - S01E01.mkv"]
    assert all(v["silindi"] for v in kayit.values())
    assert t["gecmis"] == [{"anime": "Anime A", "anime_id": "7", "son": t["gecmis"][0]["son"], "bolumler": [
        {"sezon": 1, "bolum": 1, "bolum_adi": "x"}, {"sezon": 1, "bolum": 2, "bolum_adi": ""},
        {"sezon": 1, "bolum": 10, "bolum_adi": ""}]}]
    assert k.silinmis_mi(yollar[0]) and not k.silinmis_mi(str(tmp_path / "Bir Film.mkv"))


def test_yarim_indirmeler(tmp_path, monkeypatch):
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", lambda yollar: [__import__("shutil").rmtree(p) for p in yollar])
    k = _kutuphane(tmp_path)
    yarim = k.tara()["yarim"]
    assert [(y["anime"], y["ad"], y["boyut"]) for y in yarim] == [("Anime A", "S01E11", 1)]
    # yalnızca indirme klasöründeki .indiriliyor-* klasörleri silinebilir
    assert k.yarimlari_sil([str(tmp_path / "Anime A"), str(tmp_path.parent), "C:/Windows"]) == 0
    assert k.yarimlari_sil([yarim[0]["yol"]]) == 1
    assert k.tara()["yarim"] == [] and (tmp_path / "Anime A" / "Anime A - S01E01.mkv").exists()


def test_silme_basarisizsa_anlasilir(tmp_path, monkeypatch):
    def hata(_):
        raise OSError("kilitli")
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", hata)
    k = _kutuphane(tmp_path)
    with pytest.raises(AnindirHatasi, match="silinemedi"):
        k.sil([str(tmp_path / "Bir Film.mkv")])


@pytest.mark.skipif(os.name != "nt" or not os.environ.get("ANINDIR_GERCEK_TESTLER"),
                    reason="gerçek Geri Dönüşüm Kutusu'na dosya atar; ANINDIR_GERCEK_TESTLER=1 ile çalışır")
def test_geri_donusum_kutusu_gercek(tmp_path):
    dosya = tmp_path / "anindir-test-silinecek.mkv"
    dosya.write_bytes(b"test")
    kutuphane.geri_donusume_gonder([dosya])
    assert not dosya.exists()


# ------------------------------------------------------------------ VLC

def test_vlc_test_ve_gonder(sahte_vlc, tmp_path):
    assert vlc.test(sahte_vlc.adres)
    assert vlc.test(sahte_vlc.adres.replace("http://", ""))
    dosya = tmp_path / "Anime - S01E01.mkv"
    dosya.write_bytes(os.urandom(3_000_000))
    ilerleme = []
    vlc.gonder(sahte_vlc.adres, "", dosya, lambda g, t: ilerleme.append((g, t)))
    assert sahte_vlc.alinan[dosya.name] == dosya.read_bytes()
    assert ilerleme[-1] == (3_000_000, 3_000_000)


def test_vlc_turkce_dosya_adi(sahte_vlc, tmp_path):
    dosya = tmp_path / "Çöküş Gecesi - S01E02.mkv"
    dosya.write_bytes(b"abc")
    vlc.gonder(sahte_vlc.adres, "", dosya)
    assert sahte_vlc.alinan[dosya.name] == b"abc"


def test_vlc_sifre(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["sifre"] = "1234"
    with pytest.raises(AnindirHatasi, match="şifre"):
        vlc.test(sahte_vlc.adres)
    dosya = tmp_path / "a.mkv"
    dosya.write_bytes(b"abc")
    with pytest.raises(AnindirHatasi, match="şifre"):
        vlc.gonder(sahte_vlc.adres, "yanlis", dosya)
    assert vlc.test(sahte_vlc.adres, "1234")
    vlc.gonder(sahte_vlc.adres, "1234", dosya)
    assert sahte_vlc.alinan["a.mkv"] == b"abc"


def test_vlc_degilse(sahte_vlc):
    sahte_vlc.senaryo["vlc_degil"] = True
    with pytest.raises(AnindirHatasi, match="yok gibi görünüyor"):
        vlc.test(sahte_vlc.adres)


def test_vlc_ulasilamiyor():
    with pytest.raises(BaglantiHatasi, match="bağlanılamadı"):
        vlc.test("127.0.0.1:9", zaman_asimi=5)


@pytest.mark.parametrize("adres", ["", "http://", "192.168.1.5:abc"])
def test_vlc_adres_gecersiz(adres):
    with pytest.raises(AnindirHatasi, match="geçersiz"):
        vlc.baglanti_bilgisi(adres)


@pytest.mark.parametrize("kod,mesaj", [(500, "kabul etmedi"), (413, "çok büyük")])
def test_vlc_hata_kodlari(sahte_vlc, tmp_path, kod, mesaj):
    sahte_vlc.senaryo["vlc_http"] = kod
    dosya = tmp_path / "a.mkv"
    dosya.write_bytes(b"abc")
    with pytest.raises(AnindirHatasi, match=mesaj):
        vlc.gonder(sahte_vlc.adres, "", dosya)


def test_vlc_erken_red_baglanti_hatasi_olarak_doner(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["vlc_erken_red"] = 500
    dosya = tmp_path / "a.mkv"
    dosya.write_bytes(os.urandom(2_000_000))
    with pytest.raises(AnindirHatasi):
        vlc.gonder(sahte_vlc.adres, "", dosya)


def test_vlc_yarida_kopma(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["vlc_kopar"] = 1
    dosya = tmp_path / "a.mkv"
    dosya.write_bytes(os.urandom(5_000_000))
    with pytest.raises(BaglantiHatasi, match="yarıda kesildi"):
        vlc.gonder(sahte_vlc.adres, "", dosya)


def test_vlc_dosya_yok(sahte_vlc, tmp_path):
    with pytest.raises(AnindirHatasi, match="Dosya bulunamadı"):
        vlc.gonder(sahte_vlc.adres, "", tmp_path / "yok.mkv")


def test_vlc_gonderim_iptal(sahte_vlc, tmp_path):
    dosya = tmp_path / "a.mkv"
    dosya.write_bytes(os.urandom(3_000_000))
    iptal = threading.Event()
    iptal.set()
    with pytest.raises(IptalEdildi):
        vlc.gonder(sahte_vlc.adres, "", dosya, iptal=iptal)
