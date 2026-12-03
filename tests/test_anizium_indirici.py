import threading

import pytest
import requests

from anindir import anizium, indirici
from anindir.anizium import Anizium
from anindir.hatalar import AnindirHatasi, BaglantiHatasi, IptalEdildi
from sahte_sunucular import TOKEN


# ------------------------------------------------------------------ Anizium istemcisi

def test_kaynak_basarili_ve_basliklar(sahte_anizium):
    api = Anizium("555")
    veri = api.kaynak("1001", 1, 2)
    assert veri["content"]["name"] == "Test Anime"
    assert [g["group"] for g in veri["groups"]] == ["original", "tr-dub"]
    istek = [i for i in sahte_anizium.istekler if i["yol"] == "/api/anime/source"][-1]
    assert istek["basliklar"]["Cf-Control"] == TOKEN
    assert istek["basliklar"]["user"] == "555"
    assert istek["q"]["season"] == "1" and istek["q"]["episode"] == "2"
    embed = [i for i in sahte_anizium.istekler if i["yol"] == "/embed"][0]
    assert embed["basliklar"]["Referer"].startswith(sahte_anizium.adres)


def test_embed_bir_kez_alinir(sahte_anizium):
    api = Anizium("555")
    api.kaynak("1001", 1, 1)
    api.kaynak("1001", 1, 2)
    assert sahte_anizium.sayac["embed"] == 1


def test_token_reddedilince_bir_kez_yenilenir(sahte_anizium):
    sahte_anizium.senaryo["source_403_ilk"] = True
    veri = Anizium("555").kaynak("1001", 1, 1)
    assert veri["success"] and sahte_anizium.sayac["embed"] == 2


def test_kullanici_numarasi_yoksa():
    with pytest.raises(AnindirHatasi, match="Kullanıcı numarası"):
        Anizium("")


@pytest.mark.parametrize("senaryo,hata,mesaj", [
    ({"embed_bozuk": True}, AnindirHatasi, "beklenen biçimde değil"),
    ({"embed_http": 403}, AnindirHatasi, "reddetti"),
    ({"embed_http": 503}, BaglantiHatasi, "hata veriyor"),
    ({"source_http": 404}, AnindirHatasi, "bulunamadı"),
    ({"source_http": 429}, BaglantiHatasi, "çok fazla istek"),
    ({"source_http": 500}, BaglantiHatasi, "hata veriyor"),
    ({"source_json_bozuk": True}, AnindirHatasi, "okunamadı"),
    ({"source_basarisiz": "Bu içerik için üyelik gerekli."}, AnindirHatasi, "üyelik gerekli"),
    ({"source_grupsuz": True}, AnindirHatasi, "oynatılabilir video yok"),
])
def test_kaynak_hatalari(sahte_anizium, senaryo, hata, mesaj):
    sahte_anizium.senaryo.update(senaryo)
    with pytest.raises(hata, match=mesaj):
        Anizium("555").kaynak("1001", 1, 1)


def test_anime_yoksa_sunucunun_mesaji(sahte_anizium):
    with pytest.raises(AnindirHatasi, match="Anime bulunamadı"):
        Anizium("555").kaynak("9999", 1, 1)


def test_baglanti_yoksa(monkeypatch):
    monkeypatch.setattr(anizium, "EMBED_HOST", "http://127.0.0.1:9")  # kapalı port
    oturum = requests.Session()
    with pytest.raises(BaglantiHatasi, match="bağlanılamadı"):
        Anizium("555", oturum=oturum).kaynak("1001", 1, 1)


def test_altyazi(sahte_anizium):
    api = Anizium("555")
    veri = api.kaynak("1001", 1, 1)
    satirlar = api.altyazi(veri["subtitles"][0]["link"])
    assert satirlar[0]["text"] == "Merhaba <i>dünya</i>"
    assert sahte_anizium.istekler[-1]["q"]["type"] == "json"


@pytest.mark.parametrize("senaryo,mesaj", [({"altyazi_bozuk": True}, "okunamadı"), ({"altyazi_http": 404}, "bulunamadı")])
def test_altyazi_hatalari(sahte_anizium, senaryo, mesaj):
    api = Anizium("555")
    link = api.kaynak("1001", 1, 1)["subtitles"][0]["link"]
    sahte_anizium.senaryo.update(senaryo)
    with pytest.raises(AnindirHatasi, match=mesaj):
        api.altyazi(link)


# ------------------------------------------------------------------ indirici

def _url(s, kalite="480"):
    return f"{s.adres}/video/1/1/{kalite}.original.mp4"


def _indir(s, hedef, **kw):
    olaylar = []
    indirici.dosya_indir(anizium.oturum_olustur(), _url(s, kw.pop("kalite", "480")), hedef,
                         bildir=lambda o, **v: olaylar.append((o, v)), **kw)
    return olaylar


def test_tam_indirme(sahte_anizium, tmp_path):
    hedef = tmp_path / "v.mp4"
    olaylar = _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video
    assert olaylar[-1][1].get("bitti") and not (tmp_path / "v.mp4.part").exists()


def test_yarim_dosyadan_devam(sahte_anizium, tmp_path):
    hedef = tmp_path / "v.mp4"
    (tmp_path / "v.mp4.part").write_bytes(sahte_anizium.video[:1000])
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video
    assert sahte_anizium.istekler[-1]["basliklar"]["Range"] == "bytes=1000-"


def test_tamamlanmis_part_416(sahte_anizium, tmp_path):
    hedef = tmp_path / "v.mp4"
    (tmp_path / "v.mp4.part").write_bytes(sahte_anizium.video)
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video


def test_baska_dosyanin_buyuk_yarimi_baştan_indirilir(sahte_anizium, tmp_path):
    hedef = tmp_path / "v.mp4"
    (tmp_path / "v.mp4.part").write_bytes(b"x" * (len(sahte_anizium.video) + 500))
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video


def test_sunucu_range_desteklemiyorsa_bastan(sahte_anizium, tmp_path):
    sahte_anizium.senaryo["video_range_yok"] = True
    hedef = tmp_path / "v.mp4"
    (tmp_path / "v.mp4.part").write_bytes(b"cop" * 100)
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video


def test_baglanti_kopunca_kendiliginden_devam(sahte_anizium, tmp_path):
    sahte_anizium.senaryo["video_kopar"] = (2, 5000)  # ilk iki istek 5000 baytta kopar
    hedef = tmp_path / "v.mp4"
    olaylar = _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video
    assert any(o == "uyari" and "Bağlantı koptu" in v["mesaj"] for o, v in olaylar)


def test_surekli_kopuyorsa_vazgecer_ve_yarim_kalir(sahte_anizium, tmp_path):
    sahte_anizium.senaryo["video_kopar"] = (99, 3000)
    hedef = tmp_path / "v.mp4"
    with pytest.raises(BaglantiHatasi, match="kaldığı yerden"):
        _indir(sahte_anizium, hedef, deneme=3)
    assert (tmp_path / "v.mp4.part").exists() and not hedef.exists()


@pytest.mark.parametrize("kod,mesaj", [(403, "reddetti"), (404, "bulunamadı"), (410, "bulunamadı"), (418, "indirilemedi")])
def test_kalici_http_hatalari_tekrar_denenmez(sahte_anizium, tmp_path, kod, mesaj):
    sahte_anizium.senaryo["video_http"] = kod
    with pytest.raises(AnindirHatasi, match=mesaj):
        _indir(sahte_anizium, tmp_path / "v.mp4")
    assert sahte_anizium.sayac["video"] == 1


def test_gecici_500_sonra_basarili(sahte_anizium, tmp_path):
    sahte_anizium.senaryo["video_500_ilk"] = True
    hedef = tmp_path / "v.mp4"
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video


def test_boyut_bildirilmezse_de_iner(sahte_anizium, tmp_path):
    sahte_anizium.senaryo["video_uzunluksuz"] = True
    hedef = tmp_path / "v.mp4"
    _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == sahte_anizium.video


def test_iptal_yarim_dosyayi_birakir(sahte_anizium, tmp_path, monkeypatch):
    monkeypatch.setattr(indirici, "PARCA", 1024)
    sahte_anizium.senaryo["video_yavas"] = 0.01
    iptal = threading.Event()
    hedef = tmp_path / "v.mp4"

    def bildir(olay, **v):
        if olay == "video":  # indirme başlar başlamaz durdur
            iptal.set()

    with pytest.raises(IptalEdildi):
        indirici.dosya_indir(anizium.oturum_olustur(), _url(sahte_anizium), hedef, bildir=bildir, iptal=iptal)
    assert (tmp_path / "v.mp4.part").exists() and not hedef.exists()


def test_yavas_baglantida_ilerleme_ve_duraklatma_hemen(sahte_anizium, tmp_path):
    """Parça dolmasını beklemeden ilerleme bildirilmeli; duraklatma bir saniyeden kısa sürede tepki vermeli."""
    import time
    sahte_anizium.senaryo["video_yavas"] = 0.05  # ~80 KB/s
    iptal = threading.Event()
    ilk = {}

    def bildir(olay, **v):
        if olay == "video" and v["indirilen"] > 0 and "zaman" not in ilk:
            ilk["zaman"] = time.monotonic()
            iptal.set()

    bas = time.monotonic()
    with pytest.raises(IptalEdildi):
        indirici.dosya_indir(anizium.oturum_olustur(), _url(sahte_anizium), tmp_path / "v.mp4", bildir=bildir, iptal=iptal)
    assert ilk["zaman"] - bas < 1.5
    assert time.monotonic() - ilk["zaman"] < 1.0


def test_disk_doluysa_net_mesaj(sahte_anizium, tmp_path, monkeypatch):
    class Dolu:
        free = 10
    monkeypatch.setattr(indirici.shutil, "disk_usage", lambda _p: Dolu)
    with pytest.raises(AnindirHatasi, match="Diskte yer yok"):
        _indir(sahte_anizium, tmp_path / "v.mp4")


def test_hedef_varsa_indirmez(sahte_anizium, tmp_path):
    hedef = tmp_path / "v.mp4"
    hedef.write_bytes(b"hazir")
    olaylar = _indir(sahte_anizium, hedef)
    assert hedef.read_bytes() == b"hazir" and "video" not in sahte_anizium.sayac
    assert olaylar[0][0] == "uyari"
