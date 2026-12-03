import http.client
import json
import os
import threading

import pytest

from anindir import ayarlar, cli, kutuphane
from anindir.hatalar import AnindirHatasi
from anindir.motor import Motor
from anindir.sunucu import Sunucu
from conftest import bekle

LINK = "https://anizium.co/watch/1001?season=1&episode=2&u=555"


def _motor(**kw):
    return Motor(**kw)


def _is(m, anahtar):
    return next(i for i in m.durum()["isler"] if i["anahtar"] == anahtar)


def _ekle(m, bolumler, **kw):
    return m.ekle({"anime_id": "1001", "ad": "Test Anime", "sezon": 1, "bolumler": bolumler, "ses": "original",
                   "kalite": 480, "altyazilar": ["tr"], "adlar": {str(b): f"Ad {b}" for b in bolumler}, **kw})


# ------------------------------------------------------------------ bilgi

def test_bilgi_bolum_adlariyla(veri, sahte_anizium):
    m = _motor(arka_plan=False)
    b = m.bilgi(LINK)
    assert b["ad"] == "Test Anime" and b["secili_sezon"] == 1 and b["secili_bolum"] == 2
    assert [s["numara"] for s in b["sezonlar"]] == [1, 2]
    assert [x["ad"] for x in b["sezonlar"][0]["bolumler"]] == ["Başlangıç", "Çöküş", "İnfaz Gecesi"]
    assert b["kaliteler"] == [1080, 720, 480]
    assert b["varsayilan"]["altyazilar"] == ["tr"] and b["varsayilan"]["ses"] == "original"
    assert not b["film"]


def test_bilgi_kullanici_numarasini_ogrenir(veri, sahte_anizium):
    m = _motor(arka_plan=False)
    m.bilgi("https://anizium.co/watch/1001?season=1&episode=1&u=777")
    assert m.cfg["kullanici_id"] == "777" and ayarlar.oku()["kullanici_id"] == "777"


def test_bilgi_film(veri, sahte_anizium):
    b = _motor(arka_plan=False).bilgi("https://anizium.co/watch/2002")
    assert b["film"] and b["sezonlar"] == []


def test_bilgi_kullanici_yoksa(veri, sahte_anizium):
    m = _motor(arka_plan=False)
    m.cfg["kullanici_id"] = ""
    with pytest.raises(AnindirHatasi, match="Kullanıcı numarası"):
        m.bilgi("https://anizium.co/watch/1001?season=1&episode=1")


# ------------------------------------------------------------------ kuyruk

def test_indirme_akisi_ve_kutuphane(veri, sahte_anizium, ffmpeg_yolu):
    m = _motor()
    assert _ekle(m, [1, 2, 3]) == 3
    assert _ekle(m, [1, 2]) == 0  # aynı bölümler zaten sırada
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]), sure=60)
    t = m.kutuphane_tara()
    a = t["animeler"][0]
    assert a["anime"] == "Test Anime" and [b["bolum"] for b in a["bolumler"]] == [1, 2, 3]
    assert [b["bolum_adi"] for b in a["bolumler"]] == ["Ad 1", "Ad 2", "Ad 3"] and a["anime_id"] == "1001"
    # bilgi artık indirilenleri işaretler
    assert all(x["indirildi"] for x in m.bilgi(LINK)["sezonlar"][0]["bolumler"])


def test_eszamanli_siniri(veri, sahte_anizium, ffmpeg_yolu, monkeypatch):
    sahte_anizium.senaryo["video_yavas"] = 0.002
    m = _motor()
    m.ayar_guncelle({"eszamanli": 1})
    _ekle(m, [1, 2, 3])
    en_fazla = 0
    for _ in range(60):
        en_fazla = max(en_fazla, sum(1 for i in m.durum()["isler"] if i["durum"] in ("indiriliyor", "birlestiriliyor")))
        if all(i["durum"] == "tamam" for i in m.durum()["isler"]):
            break
        threading.Event().wait(0.1)
    bekle(lambda: all(i["durum"] == "tamam" for i in m.durum()["isler"]), sure=60)
    assert en_fazla == 1


def test_hata_mesaji_ve_tekrar(veri, sahte_anizium, ffmpeg_yolu):
    sahte_anizium.senaryo["video_http"] = 403
    m = _motor()
    _ekle(m, [1])
    bekle(lambda: _is(m, "1001-1-1")["durum"] == "hata")
    assert "reddetti" in _is(m, "1001-1-1")["mesaj"]
    sahte_anizium.senaryo.clear()
    assert m.tumunu_devam(sadece_hatalar=True) == 1
    bekle(lambda: _is(m, "1001-1-1")["durum"] == "tamam", sure=30)


def test_duraklat_devam_ve_kopya_korumasi(veri, sahte_anizium, ffmpeg_yolu, monkeypatch):
    from anindir import indirici
    monkeypatch.setattr(indirici, "PARCA", 1024)
    sahte_anizium.senaryo["video_yavas"] = 0.01
    m = _motor()
    _ekle(m, [1])
    bekle(lambda: _is(m, "1001-1-1")["indirilen"] > 0)
    is_id = _is(m, "1001-1-1")["id"]
    assert m.tumunu_duraklat() == 1
    bekle(lambda: _is(m, "1001-1-1")["durum"] == "iptal")
    _ekle(m, [1])  # aynı bölüm yeniden eklenebilir (eski iş duraklatılmış)
    with pytest.raises(AnindirHatasi, match="zaten"):
        m.tekrar(is_id)  # ama eskisi aynı anda devam ettirilemez
    m.kaldir(is_id)
    assert all(i["id"] != is_id for i in m.durum()["isler"])
    sahte_anizium.senaryo.clear()
    bekle(lambda: _is(m, "1001-1-1")["durum"] == "tamam", sure=30)


def test_kuyruk_kalici(veri, sahte_anizium, ffmpeg_yolu):
    m = _motor(arka_plan=False)
    _ekle(m, [1, 2])
    with m.kilit:
        ilk = next(iter(m.isler.values()))
        ilk["durum"] = "indiriliyor"  # uygulama inerken kapanmış gibi
        m._kuyrugu_kaydet()
    yeni = _motor(arka_plan=False)
    durumlar = sorted(i["durum"] for i in yeni.durum()["isler"])
    assert durumlar == ["bekliyor", "bekliyor"]
    assert any("kaldığı yerden" in i["mesaj"] for i in yeni.durum()["isler"])


def test_duzgun_kapanis_yarim_dosyayi_korur_ve_sonra_devam_eder(veri, sahte_anizium, ffmpeg_yolu):
    sahte_anizium.senaryo["video_yavas"] = 0.15  # ~27 KB/s: kapanış indirme bitmeden gelsin
    m = _motor()
    _ekle(m, [1])
    bekle(lambda: _is(m, "1001-1-1")["indirilen"] > 4000)
    m.kapat()
    assert _is(m, "1001-1-1")["durum"] == "bekliyor"
    parca = list((veri / "indir").rglob("*.part"))
    assert parca and parca[0].stat().st_size > 4000  # tamponda kalmadı, diske yazıldı
    kayitli = json.loads((veri / "kuyruk.json").read_text(encoding="utf-8"))
    assert kayitli[0]["durum"] == "bekliyor"
    # yeniden açılış: kaldığı yerden devam
    sahte_anizium.senaryo.clear()
    yeni = _motor()
    bekle(lambda: _is(yeni, "1001-1-1")["durum"] == "tamam", sure=30)
    araliklar = [i["basliklar"].get("Range") for i in sahte_anizium.istekler if i["yol"].startswith("/video/")]
    assert any(a and a != "bytes=0-" for a in araliklar)


@pytest.mark.parametrize("icerik", ["{bozuk", "[1, {\"id\": 5}]", "\"metin\""])
def test_kuyruk_dosyasi_bozuksa(veri, icerik):
    (veri / "kuyruk.json").write_text(icerik, encoding="utf-8")
    assert _motor(arka_plan=False).durum()["isler"] == []


@pytest.mark.parametrize("istek", [
    {}, {"anime_id": "abc"}, {"anime_id": "1001", "sezon": "x", "bolumler": [1]},
    {"anime_id": "1001", "sezon": 1, "bolumler": ["bir"]}, {"anime_id": "1001", "sezon": 1, "bolumler": []},
])
def test_ekle_gecersiz(veri, istek):
    with pytest.raises(AnindirHatasi):
        _motor(arka_plan=False).ekle(istek)


# ------------------------------------------------------------------ iPhone'a gönderim

def _indirilmis(veri, n=2):
    klasor = veri / "indir" / "Test Anime"
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = []
    for i in range(1, n + 1):
        p = klasor / f"Test Anime - S01E{i:02d}.mkv"
        p.write_bytes(os.urandom(200_000))
        yollar.append(str(p))
    return yollar


def test_gonderim(veri, sahte_vlc):
    m = _motor()
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yollar = _indirilmis(veri)
    assert m.gonder(yollar + [str(veri / "disari.mkv")]) == 2
    assert m.gonder(yollar) == 0  # sürenler tekrar eklenmez
    bekle(lambda: all(g["durum"] == "gonderildi" for g in m.durum()["gonderimler"].values()))
    assert set(sahte_vlc.alinan) == {"Test Anime - S01E01.mkv", "Test Anime - S01E02.mkv"}
    assert all(b["gonderildi"] for b in m.kutuphane_tara()["animeler"][0]["bolumler"])


def test_gonderim_kopunca_bir_kez_tekrar(veri, sahte_vlc, monkeypatch):
    sahte_vlc.senaryo["vlc_kopar"] = 1
    m = _motor()
    m.gonderim_iptal.wait = lambda _t=None: False  # 5 sn bekleme yerine hemen tekrar dene
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yol = _indirilmis(veri, 1)[0]
    m.gonder([yol])
    bekle(lambda: m.durum()["gonderimler"][yol]["durum"] == "gonderildi")


def test_gonderim_hatasi_kullaniciya(veri, sahte_vlc):
    sahte_vlc.senaryo["vlc_http"] = 500
    m = _motor()
    m.gonderim_iptal.wait = lambda _t=None: False
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yol = _indirilmis(veri, 1)[0]
    m.gonder([yol])
    bekle(lambda: m.durum()["gonderimler"][yol]["durum"] == "hata")
    assert "kabul etmedi" in m.durum()["gonderimler"][yol]["mesaj"]


def test_gonderim_adres_yoksa(veri):
    with pytest.raises(AnindirHatasi, match="iPhone'u bağla"):
        _motor(arka_plan=False).gonder(["x"])


def test_gonderimi_durdur(veri, sahte_vlc):
    m = _motor(arka_plan=False)  # gönderici çalışmıyor: hepsi sırada kalır
    m.ayar_guncelle({"iphone_adres": sahte_vlc.adres})
    yollar = _indirilmis(veri, 3)
    m.gonder(yollar)
    m.gonderimi_durdur()
    assert m.durum()["gonderimler"] == {}


def test_silme_gonderilmekte_olani_atlar(veri, monkeypatch):
    monkeypatch.setattr(kutuphane, "geri_donusume_gonder", lambda yollar: [os.remove(p) for p in yollar])
    m = _motor(arka_plan=False)
    yollar = _indirilmis(veri, 2)
    m.gonderimler[str(os.path.realpath(yollar[0]))] = {"durum": "gonderiliyor", "yuzde": 5, "mesaj": ""}
    sonuc = m.sil(yollar)
    assert sonuc["silinen"] == 1 and os.path.exists(yollar[0]) and not os.path.exists(yollar[1])


# ------------------------------------------------------------------ HTTP sunucusu

@pytest.fixture
def sunucu(veri):
    s = Sunucu(("127.0.0.1", 0), Motor(arka_plan=False))
    t = threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    yield s
    s.shutdown()
    s.server_close()


def _istek(s, yontem, yol, govde=None, basliklar=None, host=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=10)
    b = {"Host": host or f"127.0.0.1:{s.server_port}", **(basliklar or {})}
    if govde is not None:
        b.setdefault("Content-Type", "application/json")
        govde = govde if isinstance(govde, (bytes, str)) else json.dumps(govde)
    c.request(yontem, yol, body=govde, headers=b)
    r = c.getresponse()
    veri = r.read()
    c.close()
    return r.status, r.getheader("Content-Type"), veri


def test_statik_dosyalar(sunucu):
    for yol, tur in [("/", "text/html"), ("/stil.css", "text/css"), ("/uygulama.js", "javascript"), ("/simge.svg", "svg")]:
        kod, ct, govde = _istek(sunucu, "GET", yol)
        assert kod == 200 and tur in ct and govde, yol


def test_guvenlik(sunucu):
    assert _istek(sunucu, "GET", "/api/durum", host="kotu.site:80")[0] == 403
    assert _istek(sunucu, "POST", "/api/kapat", govde={})[0] == 403  # X-Anindir yok
    h = {"X-Anindir": "1"}
    assert _istek(sunucu, "POST", "/api/ayarlar", govde="{bozuk", basliklar=h)[0] == 400
    assert _istek(sunucu, "POST", "/api/ayarlar", govde=[1, 2], basliklar=h)[0] == 400
    assert _istek(sunucu, "POST", "/api/yok", govde={}, basliklar=h)[0] == 404
    assert _istek(sunucu, "GET", "/../config.json")[0] == 404


def test_api_hatasi_json_doner(sunucu):
    kod, _, govde = _istek(sunucu, "POST", "/api/indir", govde={"bolumler": [1]}, basliklar={"X-Anindir": "1"})
    assert kod == 400 and "bölüm linki" in json.loads(govde)["hata"]


def test_surum_ve_ayar(sunucu):
    kod, _, govde = _istek(sunucu, "GET", "/api/surum")
    assert kod == 200 and json.loads(govde)["surum"]
    kod, _, govde = _istek(sunucu, "POST", "/api/ayarlar", govde={"eszamanli": 3, "gorunum": "kompakt"},
                           basliklar={"X-Anindir": "1"})
    assert json.loads(govde)["eszamanli"] == 3 and ayarlar.oku()["gorunum"] == "kompakt"


def test_port_tek_kopya(sunucu):
    with pytest.raises(OSError):
        Sunucu(("127.0.0.1", sunucu.server_port))


# ------------------------------------------------------------------ komut satırı

def test_cli_indirir_ve_hatali_linki_atlar(veri, sahte_anizium, ffmpeg_yolu, capsys):
    kod = cli.main(["https://youtube.com/x", "https://anizium.co/watch/1001?season=1&episode=1&u=555"])
    cikti = capsys.readouterr().out
    assert kod == 1 and "[hata] https://youtube.com/x" in cikti and "[tamam]" in cikti
    assert (veri / "indir" / "Test Anime" / "Test Anime - S01E01.mkv").exists()


def test_cli_sezon_ve_aralik(veri, sahte_anizium, ffmpeg_yolu, capsys):
    assert cli.main(["https://anizium.co/watch/1001?season=1&u=555", "--bolumler", "2-3", "--kalite", "480"]) == 0
    assert "2 bölüm indirilecek" in capsys.readouterr().out
    assert sorted(p.name for p in (veri / "indir" / "Test Anime").glob("*.mkv")) == [
        "Test Anime - S01E02.mkv", "Test Anime - S01E03.mkv"]


def test_cli_hatali_aralik(veri, capsys):
    assert cli.main(["https://anizium.co/watch/1001?season=1", "--bolumler", "a-b"]) == 1
    assert "aralığı okunamadı" in capsys.readouterr().out
