"""Testler için Anizium ve iPhone'daki VLC'nin sahte sürümleri.

SahteAnizium: oynatıcı sayfası (XOR'lu ayarlar), /api/anime/source, Range destekli video, altyazı JSON.
SahteVLC:     GET / (VLC sayfası), POST /upload.json (multipart), şifre (/public/auth.html?code=).
Her ikisinde de `senaryo` sözlüğüyle hata durumları açılır/kapatılır."""

import html
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

ANAHTAR = "testanahtari42"
TOKEN = "tok-123"


def xor_hex(metin, anahtar=ANAHTAR):
    kb = [ord(c) for c in anahtar]
    return "".join(f"{b ^ kb[i % len(kb)]:02x}" for i, b in enumerate(metin.encode("utf-8")))


class _Sunucu(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # bilerek koparılan bağlantılar test çıktısını kirletmesin


class _Temel:
    def __init__(self, istekci, port=0):
        self.senaryo = {}
        self.istekler = []
        self.sayac = {}
        self._srv = _Sunucu(("127.0.0.1", port), istekci)
        self._srv.sahip = self
        self._t = threading.Thread(target=self._srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self._t.start()

    @property
    def adres(self):
        return f"http://127.0.0.1:{self._srv.server_port}"

    def say(self, ad):
        self.sayac[ad] = self.sayac.get(ad, 0) + 1
        return self.sayac[ad]

    def kapat(self):
        self._srv.shutdown()
        self._srv.server_close()


# ======================================================================== Anizium

KATALOG = {
    "1001": {
        "ad": "Test Anime",
        "sezonlar": {1: ["Başlangıç", "Çöküş", "İnfaz Gecesi"], 2: ["Yeni Sezon"]},
    },
    "2002": {"ad": "Test Film", "sezonlar": {}},
}


class _AniziumIstekci(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    @property
    def s(self):
        return self.server.sahip

    def _yanit(self, kod, govde=b"", tur="text/plain", basliklar=None):
        if isinstance(govde, str):
            govde = govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        for k, v in (basliklar or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, veri, kod=200):
        self._yanit(kod, json.dumps(veri, ensure_ascii=False), "application/json; charset=utf-8")

    def do_HEAD(self):
        self.do_GET(sadece_baslik=True)

    def do_GET(self, sadece_baslik=False):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        sen = self.s.senaryo
        self.s.istekler.append({"yol": u.path, "q": q, "basliklar": dict(self.headers)})

        if u.path == "/_senaryo":  # elle deneme için: /_senaryo?video_yavas=0.05&video_http=0 (0 = kapat)
            for k, v in q.items():
                deger = float(v) if "." in v else int(v) if v.lstrip("-").isdigit() else v
                if deger in (0, "0", ""):
                    sen.pop(k, None)
                else:
                    sen[k] = deger
            return self._json(sen)

        if u.path == "/embed":
            self.s.say("embed")
            if sen.get("embed_http"):
                return self._yanit(sen["embed_http"], "hata")
            if sen.get("embed_bozuk"):
                return self._yanit(200, "<html>Video açılamaz</html>", "text/html")
            ayar = {"RUN_FUNCTION": "run_embed", "TOKEN": TOKEN, "API_HOST": self.s.adres + "/api"}
            html = (f'<html><head><link rel="icon" href="x.png" e="{ANAHTAR}"></head>'
                    f'<body><script>_ = "{xor_hex(json.dumps(ayar))}";</script></body></html>')
            return self._yanit(200, html, "text/html")

        if u.path == "/api/anime/source":
            n = self.s.say("source")
            if sen.get("source_403_ilk") and n == 1:
                return self._json({"success": False, "msg": "token"}, 403)
            if self.headers.get("Cf-Control") != TOKEN:
                return self._json({"success": False, "msg": "token geçersiz"}, 403)
            if sen.get("source_http"):
                return self._yanit(sen["source_http"], "hata")
            if sen.get("source_json_bozuk"):
                return self._yanit(200, "{bozuk", "application/json")
            if sen.get("source_basarisiz"):
                return self._json({"success": False, "msg": sen["source_basarisiz"]})
            anime = KATALOG.get(q.get("id"))
            if not anime:
                return self._json({"success": False, "msg": "Anime bulunamadı."})
            sezon, bolum = q.get("season"), q.get("episode")
            yol = f"{sezon or 0}/{bolum or 0}"
            gruplar = [] if sen.get("source_grupsuz") else [
                {"group": "original", "name": "Japonca", "type": "mp4", "items": [
                    {"quality": 480, "link": f"{self.s.adres}/video/{yol}/480.original.mp4", "type": "mp4"},
                    {"quality": 1080, "link": f"{self.s.adres}/video/{yol}/1080.original.mp4", "type": "mp4"}]},
                {"group": "tr-dub", "name": "Türkçe Dublaj", "type": "mp4", "items": [
                    {"quality": 720, "link": f"{self.s.adres}/video/{yol}/720.dub.mp4", "type": "mp4"}]},
            ]
            altyazilar = [] if sen.get("altyazisiz") else [
                {"group": "tr", "name": "Türkçe", "link": f"{self.s.adres}/sub/{yol}/tr.vtt?id=1"},
                {"group": "en", "name": "İngilizce", "link": f"{self.s.adres}/sub/{yol}/en.vtt?id=1"},
            ]
            sezonlar = [{"number": n, "episodes": [{"number": i + 1, "name": ad} for i, ad in enumerate(adlar)]}
                        for n, adlar in anime["sezonlar"].items()]
            return self._json({"success": True, "content": {"name": anime["ad"], "type": "series" if sezonlar else "movie",
                                                            "season": sezon, "episode": bolum,
                                                            **(sen.get("icerik_ek") or {})},  # ör. opening/next_episode
                               "subtitles": altyazilar, "groups": gruplar, "seasons": sezonlar})

        if u.path.startswith("/sub/"):
            self.s.say("sub")
            if sen.get("altyazi_http"):
                return self._yanit(sen["altyazi_http"], "yok")
            if sen.get("altyazi_bozuk"):
                return self._yanit(200, "<html>", "text/plain")
            if sen.get("altyazi_bos"):
                return self._json([])
            dil = u.path.rsplit("/", 1)[-1].split(".")[0]
            metin = "Merhaba <i>dünya</i>" if dil == "tr" else "Hello world"
            return self._json([
                {"row": 1, "start": "00:00:00.500", "end": "00:00:02.000", "text": metin, "position": "normal"},
                {"row": 2, "start": "00:00:02.100", "end": "00:00:02.900", "text": "Üstteki yazı", "position": "margin_top"},
            ])

        if u.path.startswith("/video/"):
            return self._video(u.path, sadece_baslik)

        self._yanit(404, "yok")

    def _video(self, yol, sadece_baslik):
        sen = self.s.senaryo
        n = self.s.say("video")
        if sen.get("video_http"):
            return self._yanit(sen["video_http"], "hata")
        if sen.get("video_500_ilk") and n == 1:
            return self._yanit(500, "hata")
        veri = self.s.videolar.get(yol.rsplit("/", 1)[-1].split(".")[0], self.s.video)
        aralik = self.headers.get("Range")
        bas = 0
        if aralik and not sen.get("video_range_yok"):
            bas = int(re.match(r"bytes=(\d+)-", aralik).group(1))
            if bas >= len(veri):
                return self._yanit(416, b"", basliklar={"Content-Range": f"bytes */{len(veri)}"})
            kod, ek = 206, {"Content-Range": f"bytes {bas}-{len(veri) - 1}/{len(veri)}"}
        else:
            kod, ek = 200, {}
        parca = veri[bas:]
        self.send_response(kod)
        self.send_header("Content-Type", "video/mp4")
        if not sen.get("video_uzunluksuz"):
            self.send_header("Content-Length", str(len(parca)))
        else:
            self.close_connection = True
        self.send_header("Accept-Ranges", "bytes")
        for k, v in ek.items():
            self.send_header(k, v)
        self.end_headers()
        if sadece_baslik:
            return
        kopar = sen.get("video_kopar")  # (kaç kez, kaç bayttan sonra)
        if kopar and self.s.say("kopma") <= kopar[0]:
            self.wfile.write(parca[:kopar[1]])
            self.wfile.flush()
            self.close_connection = True
            self.connection.shutdown(2)
            return
        yavas = sen.get("video_yavas")
        if yavas:
            import time
            for i in range(0, len(parca), 4096):
                self.wfile.write(parca[i:i + 4096])
                time.sleep(yavas)
            return
        self.wfile.write(parca)


class SahteAnizium(_Temel):
    def __init__(self, video=b"", videolar=None, port=0):
        self.video = video
        self.videolar = videolar or {}
        super().__init__(_AniziumIstekci, port)


# ======================================================================== VLC

# Gerçek VLC iOS sayfasının iskeleti (Resources/web/iOS/index.html): başlıkta "vlc" geçmez (yerelleştirilmiş
# "Wi-Fi ile Paylaşım"), "VLC media player" yalnızca dosya listesinin ALTINDAKİ imzada geçer.
VLC_SAYFA_BAS = """<!doctype html>
<html lang="tr"><head><meta charset="UTF-8"/><title>Wi-Fi ile Paylaşım</title>
<link rel="stylesheet" href="/public/common.css"/><link rel="stylesheet" href="/style.css"/>
<script type="text/javascript" src="jquery.fileupload.js"></script><script type="text/javascript" src="main.js"></script>
</head><body><div id="header"><div class="nav"><a class="btn linkBtn" href="https://www.videolan.org" target="_blank"></a>
Wi-Fi ile Paylaşım<div class="btn uploadBtn"><input id="fileupload" type="file" name="files[]" data-url="upload.json" multiple/>+</div>
</div></div><div class="main"><ul class="downloadables">
"""
VLC_SAYFA_SON = """</ul><div id="footer"><p>VLC media player for iOS, iPadOS, tvOS, visionOS and Apple TV</p></div></div></body></html>"""
VLC_GIRIS_HAKKI = 5


class _VLCIstekci(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    @property
    def s(self):
        return self.server.sahip

    def _yanit(self, kod, govde=b"", tur="text/html", basliklar=None):
        if isinstance(govde, str):
            govde = govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        for k, v in (basliklar or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(govde)

    def _yetkili(self):
        return not self.s.senaryo.get("sifre") or self.client_address[0] in self.s.yetkili

    def _yetki_iste(self):
        # VLC: handleAuthenticationFailed -> 401 + "WWW-Authenticate: VLCAuth" + şifre sayfası
        self.close_connection = True
        return self._yanit(401, "<html><title>Wi-Fi ile Paylaşım</title>şifre gerekli</html>",
                           basliklar={"WWW-Authenticate": "VLCAuth"})

    def do_GET(self):
        sen = self.s.senaryo
        u = urlparse(self.path)
        self.s.istekler.append({"yol": u.path, "q": parse_qs(u.query)})
        if u.path == "/public/auth.html":  # şifre denemesi: ok / ko / ban (hak bitince)
            host = self.client_address[0]
            deneme = self.s.denemeler.get(host, 0) + 1
            kod = parse_qs(u.query).get("code", [None])[0]
            if deneme >= VLC_GIRIS_HAKKI:
                sonuc = {"result": "ban", "message": "Çok fazla deneme", "remainingAttempts": ""}
            elif kod is not None and kod == sen.get("sifre"):
                self.s.yetkili.add(host)
                self.s.denemeler[host] = 0
                sonuc = {"result": "ok", "message": "", "remainingAttempts": ""}
            else:
                self.s.denemeler[host] = deneme
                sonuc = {"result": "ko", "message": "Yanlış şifre", "remainingAttempts": str(VLC_GIRIS_HAKKI - deneme)}
            return self._yanit(200, json.dumps(sonuc), "text/html")
        if u.path.startswith("/public/"):  # VLC: /public/* hiç şifre istemez
            return self._yanit(200, "body{}", "text/css")
        if not self._yetkili():
            return self._yetki_iste()
        if u.path == "/" and sen.get("kok_yonlendir"):
            return self._yanit(302, "", basliklar={"Location": "/index.html"})
        if u.path in ("/", "/index.html") and sen.get("kok_http"):
            return self._yanit(sen["kok_http"], "hata")
        if u.path in ("/", "/index.html"):
            if sen.get("yavas_cevap"):
                time.sleep(sen["yavas_cevap"])
            if sen.get("vlc_degil"):
                return self._yanit(200, "<html><title>Modem arayüzü</title>giriş yap</html>")
            dosyalar = list(self.s.alinan) + [f"Kütüphane dosyası {i}.mkv" for i in range(int(sen.get("dosya_sayisi", 0)))]
            # gerçek VLC gibi: href="download/<telefondaki tam yol, yüzde kodlu>" (createHTMLMediaObjectFromMedia)
            kok = "var/mobile/Containers/Data/Application/0A1B2C3D/Documents/"
            dosyalar += list(sen.get("telefonda") or [])
            liste = "".join(f'<div><a href="download/{quote(kok + ad)}" class="inner"><span class="first-line">'
                            f'{html.escape(ad)}</span></a></div>\n' for ad in dosyalar)
            return self._yanit(200, VLC_SAYFA_BAS + liste + VLC_SAYFA_SON)
        if u.path == "/style.css":
            return self._yanit(200, "body{}", "text/css")
        # VLC: bilinmeyen yol -> ana sayfaya yönlendirme
        return self._yanit(302, "", basliklar={"Location": "/"})

    def do_POST(self):
        sen = self.s.senaryo
        if self.path != "/upload.json":
            return self._yanit(404)
        if not self._yetkili():
            return self._yetki_iste()
        kalan = int(self.headers["Content-Length"])
        if sen.get("vlc_erken_red"):  # gövdeyi okumadan reddedip kapat
            self.close_connection = True
            return self._yanit(sen["vlc_erken_red"], "hata")
        if sen.get("vlc_http"):  # VLC gibi: gövdeyi okuyup sonra hata ver (ör. telefonda yer yok)
            self.rfile.read(kalan)
            return self._yanit(sen["vlc_http"], "hata")
        sinir = re.search(r"boundary=(\S+)", self.headers["Content-Type"]).group(1).encode()
        kopar = sen.get("vlc_kopar")  # kaç kez yarıda kessin
        if kopar and self.s.say("kopma") <= kopar:
            self.rfile.read(min(kalan, 50_000))
            self.close_connection = True
            self.connection.shutdown(2)
            return
        govde = self.rfile.read(kalan)
        bas = govde.index(b"\r\n\r\n") + 4
        ad = re.search(rb'filename="([^"]+)"', govde[:bas]).group(1).decode("utf-8")
        son = b"\r\n--" + sinir + b"--\r\n"
        assert govde.endswith(son), "kapanış sınırı hatalı"
        self.s.alinan[ad] = govde[bas:-len(son)]
        self._yanit(200, '"OK"')


class SahteVLC(_Temel):
    def __init__(self, port=0):
        self.alinan = {}
        self.yetkili = set()
        self.denemeler = {}
        super().__init__(_VLCIstekci, port)
