"""iPhone (VLC Wi-Fi paylaşımı) bağlantısının her durumu: gerçek VLC davranışını taklit eden sahte sunucuyla."""

import errno
import os
import socket
import threading
import time

import pytest

from anindir import vlc
from anindir.hatalar import AnindirHatasi, BaglantiHatasi


def _dosya(tmp_path, ad="Anime - S01E01.mkv", boyut=300_000):
    p = tmp_path / ad
    p.write_bytes(os.urandom(boyut))
    return p


def _bos_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ------------------------------------------------------------------ asıl hata: büyük kütüphane

@pytest.mark.parametrize("dosya_sayisi", [0, 3, 60, 2000])
def test_kutuphane_buyuse_de_baglanir(sahte_vlc, dosya_sayisi):
    """VLC'nin sayfasında 'VLC' yazısı dosya listesinin altında; liste uzayınca kontrol yanılmamalı."""
    sahte_vlc.senaryo["dosya_sayisi"] = dosya_sayisi
    assert vlc.test(sahte_vlc.adres)


def test_dosyalar_gittikce_gonderim_surer(sahte_vlc, tmp_path):
    """Gerçek olay: 4 bölüm gitti, 5.'de 'VLC bulunamadı' dendi."""
    sahte_vlc.senaryo["dosya_sayisi"] = 40
    for i in range(1, 7):
        vlc.onbellegi_temizle()  # her seferinde ön kontrol yapılsın
        vlc.gonder(sahte_vlc.adres, "", _dosya(tmp_path, f"Monster - S01E{i:02d}.mkv", 50_000))
    assert len(sahte_vlc.alinan) == 6


def test_on_kontrol_her_dosyada_tekrarlanmaz(sahte_vlc, tmp_path):
    for i in range(3):
        vlc.gonder(sahte_vlc.adres, "", _dosya(tmp_path, f"a{i}.mkv", 10_000))
    assert [i["yol"] for i in sahte_vlc.istekler].count("/") == 1


def test_yonlendirme_izlenir(sahte_vlc):
    sahte_vlc.senaryo["kok_yonlendir"] = True
    assert vlc.test(sahte_vlc.adres)


# ------------------------------------------------------------------ VLC olmayan cihazlar

def test_modem_sayfasi(sahte_vlc):
    sahte_vlc.senaryo["vlc_degil"] = True
    with pytest.raises(AnindirHatasi, match="yok gibi görünüyor"):
        vlc.test(sahte_vlc.adres)


def test_baska_sunucu_hata_kodu(sahte_vlc):
    sahte_vlc.senaryo["kok_http"] = 500
    with pytest.raises(AnindirHatasi, match="VLC değil gibi.*HTTP 500"):
        vlc.test(sahte_vlc.adres)


# ------------------------------------------------------------------ şifre

def test_sifre_gerekli(sahte_vlc):
    sahte_vlc.senaryo["sifre"] = "1234"
    with pytest.raises(AnindirHatasi, match="şifre istiyor"):
        vlc.test(sahte_vlc.adres)


def test_yanlis_sifre_kalan_hak(sahte_vlc):
    sahte_vlc.senaryo["sifre"] = "1234"
    with pytest.raises(AnindirHatasi, match="şifresi yanlış. 4 deneme hakkın kaldı"):
        vlc.test(sahte_vlc.adres, "0000")
    with pytest.raises(AnindirHatasi, match="3 deneme hakkın kaldı"):
        vlc.test(sahte_vlc.adres, "1111")


def test_cok_yanlis_sifre_engellenir(sahte_vlc):
    sahte_vlc.senaryo["sifre"] = "1234"
    for kod in ("1", "2", "3", "4"):
        with pytest.raises(AnindirHatasi, match="yanlış"):
            vlc.test(sahte_vlc.adres, kod)
    with pytest.raises(AnindirHatasi, match="engelledi"):
        vlc.test(sahte_vlc.adres, "1234")


def test_dogru_sifreyle_gonderim(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["sifre"] = "1234"
    assert vlc.test(sahte_vlc.adres, "1234")
    dosya = _dosya(tmp_path)
    vlc.gonder(sahte_vlc.adres, "1234", dosya)
    assert sahte_vlc.alinan[dosya.name] == dosya.read_bytes()


def test_vlc_yeniden_acilinca_yetki_tazelenir(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["sifre"] = "1234"
    vlc.gonder(sahte_vlc.adres, "1234", _dosya(tmp_path, "a.mkv"))
    sahte_vlc.yetkili.clear()  # VLC kapanıp açıldı: bu bilgisayarın yetkisi gitti
    vlc.gonder(sahte_vlc.adres, "1234", _dosya(tmp_path, "b.mkv"))
    assert set(sahte_vlc.alinan) == {"a.mkv", "b.mkv"}


def test_sifre_cevabi_json_degilse_yok_sayilir(monkeypatch):
    monkeypatch.setattr(vlc, "_iste", lambda *a, **k: (200, {}, b"<html>eski surum</html>"))
    vlc.giris("h", 80, "1234")  # hata vermemeli


# ------------------------------------------------------------------ ağ hataları

def test_port_kapali_reddedildi():
    port = _bos_port()
    with pytest.raises(BaglantiHatasi, match="reddetti.*port değişebilir"):
        vlc.test(f"127.0.0.1:{port}", zaman_asimi=3)


def test_port_80_icin_port_ipucu():
    hata = vlc._baglanti_hatasi(ConnectionRefusedError(), "192.168.1.5", 80)
    assert ":8888" in str(hata)


def test_telefon_cevap_vermiyor_iki_kez_denenir():
    """TCP bağlantısı kurulur ama cevap gelmez (uyuyan telefon / Wi-Fi güç tasarrufu)."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)  # accept etmiyor: bağlantı kurulur, cevap gelmez
    try:
        bas = time.monotonic()
        with pytest.raises(BaglantiHatasi, match="cevap vermedi"):
            vlc.test(f"127.0.0.1:{s.getsockname()[1]}", zaman_asimi=0.5)
        assert time.monotonic() - bas >= 0.9  # iki deneme
    finally:
        s.close()


def test_telefon_gec_uyanirsa_ikinci_denemede_baglanir(sahte_vlc, monkeypatch):
    gercek = vlc._iste
    sayac = {"n": 0}

    def ilk_seferde_zaman_asimi(*a, **k):
        sayac["n"] += 1
        if sayac["n"] == 1:
            raise TimeoutError("timed out")
        return gercek(*a, **k)

    monkeypatch.setattr(vlc, "_iste", ilk_seferde_zaman_asimi)
    assert vlc.test(sahte_vlc.adres)


def test_ad_cozulemedi():
    with pytest.raises(BaglantiHatasi, match="adı bulunamadı.*IP adresini"):
        vlc.test("telefon-yok.invalid", zaman_asimi=3)


@pytest.mark.parametrize("hata,beklenen", [
    (OSError(errno.ENETUNREACH, "ağ yok"), "ulaşılamıyor"),
    (OSError(errno.EHOSTUNREACH, "cihaz yok"), "ulaşılamıyor"),
    (ConnectionResetError(), "yarıda kesildi"),
    (ConnectionAbortedError(), "yarıda kesildi"),
])
def test_ag_hata_mesajlari(hata, beklenen):
    assert beklenen in str(vlc._baglanti_hatasi(hata, "192.168.1.5", 80))


def test_farkli_ag_ipucu():
    assert "farklı ağlarda" in vlc.ag_ipucu("192.168.1.85", yerel="10.71.92.16", adresler={"10.71.92.16"})
    assert vlc.ag_ipucu("192.168.137.85", yerel="192.168.137.1", adresler={"192.168.137.1"}) == ""
    assert vlc.ag_ipucu("iPhone.local", yerel="192.168.1.20", adresler=set()) == ""
    assert vlc.ag_ipucu("192.168.1.5", yerel="127.0.0.1", adresler=set()) == ""


def test_erisim_noktasi_acik_ama_telefon_bagli_degil():
    """Gerçek durum: bilgisayar okul Wi-Fi'ında (10.71.x) + Mobil Erişim Noktası (192.168.137.1) yayınlıyor;
    telefon erişim noktasına bağlı değilken Windows trafiği okul ağına yönlendiriyor."""
    ipucu = vlc.ag_ipucu("192.168.137.85", yerel="10.71.92.16", adresler={"10.71.92.16", "192.168.137.1"})
    assert "Mobil Erişim Noktası açık (192.168.137.1)" in ipucu and "bağlı görünmüyor" in ipucu
    assert "farklı ağlarda" not in ipucu
    ev = vlc.ag_ipucu("192.168.1.85", yerel="10.0.0.5", adresler={"10.0.0.5", "192.168.1.10"})
    assert "192.168.1.x ağı açık (192.168.1.10)" in ev


def test_gonderim_sirasinda_kopma(sahte_vlc, tmp_path):
    sahte_vlc.senaryo["vlc_kopar"] = 1
    with pytest.raises(BaglantiHatasi, match="gönderim yarıda kesildi"):
        vlc.gonder(sahte_vlc.adres, "", _dosya(tmp_path, boyut=3_000_000))
    # kopma sonrası ön kontrol yeniden yapılır ve gönderim çalışır
    vlc.gonder(sahte_vlc.adres, "", _dosya(tmp_path, "b.mkv"))
    assert "b.mkv" in sahte_vlc.alinan


# ------------------------------------------------------------------ adres yazımı

@pytest.mark.parametrize("girdi,beklenen", [
    ("192.168.1.5", ("192.168.1.5", 80)),
    (" http://192.168.1.5:8888/ ", ("192.168.1.5", 8888)),
    ("192,168,1,5", ("192.168.1.5", 80)),
    ("http://192,168,137,85:8080", ("192.168.137.85", 8080)),
    ("192.168.1.5 ", ("192.168.1.5", 80)),
    ("iPhone.local", ("iphone.local", 80)),
    ("https://192.168.1.5", ("192.168.1.5", 80)),
])
def test_adres_cozme(girdi, beklenen):
    assert vlc.baglanti_bilgisi(girdi) == beklenen


@pytest.mark.parametrize("girdi", ["", "   ", "http://", "1.2.3.4:99999", "1.2.3.4:abc"])
def test_adres_gecersiz(girdi):
    with pytest.raises(AnindirHatasi, match="geçersiz"):
        vlc.baglanti_bilgisi(girdi)


def test_rastgele_porttaki_vlc(sahte_vlc):
    """VLC 80'i alamazsa rastgele port seçer; adres portla yazılınca bağlanılır."""
    assert sahte_vlc.adres.rsplit(":", 1)[1] != "80"
    assert vlc.test(sahte_vlc.adres.replace("http://", ""))


def test_eszamanli_kontroller_karismaz(sahte_vlc):
    hatalar = []

    def dene():
        try:
            vlc.test(sahte_vlc.adres)
        except Exception as e:  # noqa: BLE001
            hatalar.append(e)

    t = [threading.Thread(target=dene) for _ in range(8)]
    [x.start() for x in t]
    [x.join() for x in t]
    assert not hatalar
