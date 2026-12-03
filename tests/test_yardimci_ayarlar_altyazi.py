import json

import pytest

from anindir import altyazi, ayarlar
from anindir.hatalar import AnindirHatasi
from anindir.yardimci import boyut_yaz, bolum_araligi_coz, dosya_adi_temizle, link_coz, sure_yaz


# ------------------------------------------------------------------ dosya adları

@pytest.mark.parametrize("girdi,beklenen", [
    ("Monster", "Monster"),
    ("Foo .", "Foo"),
    ("Foo . .", "Foo"),
    ("  a   b  ", "a b"),
    ('Re:Zero <Başlangıç> "2"?', "ReZero Başlangıç 2"),
    ("Nul", "Nul_"),
    ("con.txt", "con.txt_"),
    ("", "isimsiz"),
    ("...", "isimsiz"),
])
def test_dosya_adi_temizle(girdi, beklenen):
    assert dosya_adi_temizle(girdi) == beklenen


def test_uzun_adlar_kisalir_ve_cakismaz():
    a = dosya_adi_temizle("The Misfit of Demon King Academy: History's Strongest Demon King Reincarnates and Goes to School")
    b = dosya_adi_temizle("The Misfit of Demon King Academy: History's Strongest Demon King Reincarnates Season 2")
    assert len(a) <= 60 and len(b) <= 60 and a != b


def test_boyut_ve_sure():
    assert boyut_yaz(0) == "0 B"
    assert boyut_yaz(1536) == "1.5 KB"
    assert boyut_yaz(157_415_544) == "150.1 MB"
    assert sure_yaz(42) == "42 sn"
    assert sure_yaz(180) == "3 dk"
    assert sure_yaz(4320) == "1 sa 12 dk"


# ------------------------------------------------------------------ bölüm aralığı

def test_bolum_araligi():
    assert bolum_araligi_coz("1-3, 8, 12-10") == {1, 2, 3, 8, 10, 11, 12}
    assert bolum_araligi_coz("") == set()


@pytest.mark.parametrize("hatali", ["a-b", "1-", "5;6", "1-999999"])
def test_bolum_araligi_hatali(hatali):
    with pytest.raises(AnindirHatasi):
        bolum_araligi_coz(hatali)


# ------------------------------------------------------------------ link çözme

def test_link_watch():
    l = link_coz("https://anizium.co/watch/641671244?season=1&episode=63&u=12345678")
    assert l == {"id": "641671244", "sezon": 1, "bolum": 63, "u": "12345678", "plan": None}


def test_link_semasiz_ve_anime_sayfasi():
    assert link_coz("anizium.co/watch/12?season=2")["sezon"] == 2
    assert link_coz("https://anizium.co/anime/77")["id"] == "77"
    assert link_coz("https://x.anizium.co/embed?id=9&season=1&episode=2&plan=standart")["plan"] == "standart"


@pytest.mark.parametrize("hatali", ["", "   ", "https://youtube.com/watch?v=1", "https://anizium.co/", "https://anizium.co/watch/1?season=x"])
def test_link_hatali(hatali):
    with pytest.raises(AnindirHatasi):
        link_coz(hatali)


def test_link_gecersiz_kullanici_numarasi_yok_sayilir():
    assert link_coz("https://anizium.co/watch/1?u=abc")["u"] is None


# ------------------------------------------------------------------ ayarlar

def test_ayarlar_yoksa_olusur(tmp_path):
    yol = tmp_path / "config.json"
    cfg = ayarlar.oku(yol)
    assert yol.exists() and cfg["kalite"] == 1080 and cfg["gorunum"] == "adli"


def test_ayarlar_bom_kabul(tmp_path):
    yol = tmp_path / "config.json"
    yol.write_text(json.dumps({"kalite": 720}), encoding="utf-8-sig")
    assert ayarlar.oku(yol)["kalite"] == 720


@pytest.mark.parametrize("icerik", ["{bozuk", "[1,2]", "\x00\x01"])
def test_ayarlar_bozuksa_yedeklenir(tmp_path, icerik):
    yol = tmp_path / "config.json"
    yol.write_text(icerik, encoding="utf-8")
    cfg = ayarlar.oku(yol)
    assert cfg["kalite"] == 1080
    assert list(tmp_path.glob("config.bozuk-*.json"))
    assert json.loads(yol.read_text(encoding="utf-8"))["kalite"] == 1080


@pytest.mark.parametrize("anahtar,deger,beklenen", [
    ("altyazi_boyut", ["x"], "normal"),
    ("altyazi_boyut", "buyuk", "buyuk"),
    ("eszamanli", {"a": 1}, 1),
    ("eszamanli", 9, 4),
    ("eszamanli", "3", 3),
    ("altyazilar", "tr", ["tr"]),
    ("altyazilar", ["tr", 5, None], ["tr", "5"]),
    ("kalite", "yok", None),
    ("altyazi_kutu", "evet", True),
    ("altyazi_kutu", "false", False),
    ("altyazi_kalin", 1, True),
    ("altyazi_kalin", None, False),
    ("kullanici_id", " 12345678 ", "12345678"),
    ("kullanici_id", "abc", ""),
    ("gorunum", "garip", "adli"),
    ("bilinmeyen", {"x": 1}, {"x": 1}),
])
def test_ayar_cevir(anahtar, deger, beklenen):
    assert ayarlar.cevir(anahtar, deger) == beklenen


def test_elle_bozulmus_degerler_okunurken_duzelir(tmp_path):
    yol = tmp_path / "config.json"
    yol.write_text(json.dumps({"eszamanli": "iki", "altyazi_boyut": [1], "kalite": {}}), encoding="utf-8")
    cfg = ayarlar.oku(yol)
    assert cfg["eszamanli"] == 1 and cfg["altyazi_boyut"] == "normal" and cfg["kalite"] is None


# ------------------------------------------------------------------ altyazı

@pytest.mark.parametrize("girdi,beklenen", [
    ("00:00:11.572", "0:00:11.57"),
    ("00:00:11,572", "0:00:11.57"),
    ("01:02.3", "0:01:02.30"),
    ("1:02:03", "1:02:03.00"),
])
def test_ass_zamani(girdi, beklenen):
    assert altyazi.ass_zamani(girdi) == beklenen


@pytest.mark.parametrize("hatali", ["", "abc", "1:2:3:4", None])
def test_ass_zamani_hatali(hatali):
    with pytest.raises(ValueError):
        altyazi.ass_zamani(hatali)


def test_ass_metni():
    assert altyazi.ass_metni("<i>Köpek</i>\nkaçtı") == r"{\i1}Köpek{\i0}\Nkaçtı"
    assert altyazi.ass_metni("a<br>b") == r"a\Nb"
    assert altyazi.ass_metni("{gizli} &amp; x\xa0y") == "(gizli) & x y"
    assert "\\N" not in altyazi.ass_metni("yol\\Nadı")  # metindeki ters bölü komut sanılmasın
    assert altyazi.ass_metni("<font color=red>kırmızı</font>") == "kırmızı"


def test_ass_yaz_bozuk_satirlari_atlar(tmp_path):
    yol = tmp_path / "a.ass"
    sayi = altyazi.ass_yaz([
        {"start": "00:00:01.000", "end": "00:00:02.000", "text": "iyi"},
        {"start": "bozuk", "end": "00:00:02.000", "text": "atlanır"},
        {"end": "00:00:02.000", "text": "başı yok"},
        {"start": "00:00:03.000", "end": "00:00:04.000", "text": "   "},
        "satır değil",
        {"start": "00:00:05.000", "end": "00:00:06.000", "text": "üst", "position": "margin_top"},
    ], yol)
    metin = yol.read_text(encoding="utf-8-sig")
    assert sayi == 2
    # gölgeli stil: her satır iki katman (altta hale, üstte yazı)
    assert r"Dialogue: 0,0:00:01.00,0:00:02.00,DefaultHale,,0,0,0,,{\blur6}iyi" in metin
    assert r"Dialogue: 1,0:00:01.00,0:00:02.00,Default,,0,0,0,,{\blur2.5}iyi" in metin
    assert r"UstHale,,0,0,0,,{\blur6}üst" in metin and r",Ust,,0,0,0,,{\blur2.5}üst" in metin
    assert metin.count("Dialogue:") == 4


@pytest.mark.parametrize("veri", [[], [{"start": "x"}], {"satirlar": []}, None])
def test_ass_yaz_bos_ya_da_bicimsiz(tmp_path, veri):
    with pytest.raises(AnindirHatasi):
        altyazi.ass_yaz(veri, tmp_path / "a.ass")


def _stil(baslik, ad):
    satir = next(l for l in baslik.splitlines() if l.startswith(f"Style: {ad},"))
    alanlar = ("Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
               "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding")
    return dict(zip(alanlar.split(","), satir[7:].split(",")))


def test_altyazi_stilleri_anizium_gibi():
    """Varsayılan: Anizium'un telefondaki görünümü (Verdana, normal kalınlık, beyaz, kutusuz, yumuşak hale)."""
    b = altyazi.ass_basligi("normal", False)
    d, h = _stil(b, "Default"), _stil(b, "DefaultHale")
    assert d["Fontname"] == "Verdana" and d["Fontsize"] == "45" and d["Bold"] == "0"
    assert d["PrimaryColour"] == "&H00FFFFFF" and d["BorderStyle"] == "1" and d["Shadow"] == "0"
    assert float(d["Outline"]) < 3 and d["Alignment"] == "2"
    assert h["PrimaryColour"] == "&HFF000000"  # hale katmanında yazı görünmez, sadece bulanık kenar
    assert float(h["Outline"]) > float(d["Outline"]) and h["OutlineColour"] == "&H80000000"
    assert _stil(b, "Ust")["Alignment"] == "8" and _stil(b, "UstHale")["Alignment"] == "8"
    assert altyazi.ass_basligi("olmayan") == b


def test_altyazi_stilleri_kutulu_kalin_buyuk():
    k = altyazi.ass_basligi("cok_buyuk", True, True)
    d = _stil(k, "Default")
    assert d["BorderStyle"] == "3" and d["Bold"] == "-1" and d["Fontsize"] == "60"
    assert d["OutlineColour"] == "&H40000000"  # kutu rengi: %75 opak siyah
    assert "Hale" not in k
    # büyüdükçe kenar da orantılı kalınlaşır
    assert float(_stil(altyazi.ass_basligi("buyuk"), "Default")["Outline"]) > float(_stil(altyazi.ass_basligi(), "Default")["Outline"])


def test_kutulu_tek_katman(tmp_path):
    yol = tmp_path / "k.ass"
    altyazi.ass_yaz([{"start": "00:00:01.000", "end": "00:00:02.000", "text": "a"}], yol, kutu=True)
    olaylar = [l for l in yol.read_text(encoding="utf-8-sig").splitlines() if l.startswith("Dialogue:")]
    assert olaylar == ["Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,a"]


ESKI_ASS = r"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,54,&H00FFFFFF,&H000000FF,&H60000000,&H00000000,-1,0,0,0,100,100,0.4,0,3,7,0,2,96,96,44,1
Style: Ust,Arial,54,&H00FFFFFF,&H000000FF,&H60000000,&H00000000,-1,0,0,0,100,100,0.4,0,3,7,0,8,96,96,36,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:02.50,Default,,0,0,0,,{\i1}Merhaba,{\i0} dünya\Nikinci satır
Dialogue: 0,0:00:03.00,0:00:04.00,Ust,,0,0,0,,Tabela
Comment: 0,0:00:05.00,0:00:06.00,Default,,0,0,0,,yorum
"""


def test_eski_ass_yeni_stille_yazilir():
    """2.0'ın büyük, kutulu Arial altyazısı Anizium görünümüne çevrilir; metin, zaman, konum ve virgüller korunur."""
    yeni = altyazi.yeniden_stillendir(ESKI_ASS)
    assert "Arial" not in yeni and ",Verdana,45," in yeni
    assert altyazi.ass_olaylari(yeni) == [
        ("0:00:01.00", "0:00:02.50", "Default", r"{\i1}Merhaba,{\i0} dünya\Nikinci satır"),
        ("0:00:03.00", "0:00:04.00", "Ust", "Tabela"),
    ]
    assert yeni.count("Dialogue:") == 4 and "yorum" not in yeni


def test_yeniden_stillendirme_tekrarlanabilir():
    """Aynı dosya birkaç kez (farklı ayarlarla) güncellenince satırlar çoğalmaz, ön ekler birikmez."""
    bir = altyazi.yeniden_stillendir(ESKI_ASS, "buyuk", True, True)
    iki = altyazi.yeniden_stillendir(bir)
    uc = altyazi.yeniden_stillendir(iki)
    assert iki == uc == altyazi.yeniden_stillendir(ESKI_ASS)
    assert r"{\blur6}{\blur" not in uc


def test_bos_ass_dokunulmaz():
    assert altyazi.yeniden_stillendir("[Script Info]\n[Events]\n") is None
    assert altyazi.ass_olaylari("çöp") == []


def test_stil_imzasi():
    assert altyazi.stil_imzasi() == altyazi.stil_imzasi("normal", False, False) == f"{altyazi.STIL_SURUMU}-normal-golge"
    assert altyazi.stil_imzasi("buyuk", True, True).endswith("buyuk-kutu-kalin")
    assert altyazi.stil_imzasi("garip") == altyazi.stil_imzasi()
