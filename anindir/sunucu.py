"""Yerel arayüz sunucusu: http://127.0.0.1:47820 — sadece bu bilgisayardan erişilir.

Güvenlik: Host başlığı 127.0.0.1/localhost olmalı (DNS rebinding'e karşı); POST istekleri X-Anindir
başlığı ister (başka bir sitenin tarayıcı üzerinden istek atmasını engeller)."""

import json
import logging
import mimetypes
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import __version__, ayarlar, gunluk as gunluk_modulu
from .hatalar import AnindirHatasi
from .motor import Motor

gunluk = logging.getLogger(__name__)

PORT = int(os.environ.get("ANINDIR_PORT", "47820"))
WEB = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "anindir" / "web"
STATIK = {"/": "index.html", "/index.html": "index.html", "/stil.css": "stil.css", "/uygulama.js": "uygulama.js",
          "/simge.svg": "simge.svg"}
BOSTA_KAPAN = 20 * 60  # arayüz bu kadar süre açılmazsa ve iş yoksa kendiliğinden kapan


class Sunucu(ThreadingHTTPServer):
    # HTTPServer portu SO_REUSEADDR ile açar; Windows'ta bu, ikinci bir Anindir'in aynı portu sessizce
    # paylaşmasına izin veriyor. Portu tek başına tut ki ikinci açılış mevcut olanı göstersin.
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, adres, motor=None):
        self.motor = motor
        super().__init__(adres, Istekci)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # Tarayıcının bağlantıyı kesmesi gibi zararsız ağ hataları konsolu kirletmesin; diğerleri günlüğe.
        tur = sys.exc_info()[0]
        if tur and issubclass(tur, (ConnectionError, TimeoutError)):
            return
        gunluk.exception("istek işlenemedi (%s)", client_address)


def _klasor_ac(yol, sec=None):
    if os.name != "nt":
        return
    if sec:
        subprocess.Popen(f'explorer /select,"{sec}"')
    else:
        os.startfile(str(yol))


class Istekci(BaseHTTPRequestHandler):
    server_version = "Anindir"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    @property
    def motor(self):
        return self.server.motor

    def _host_gecerli(self):
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def _gonder(self, kod, govde, tur):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, veri, kod=200):
        self._gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _hata(self, kod, mesaj):
        self._json({"hata": mesaj}, kod)

    # ---------------------------------------------------------------- GET

    def do_GET(self):
        if not self._host_gecerli():
            return self._hata(403, "Yasak.")
        self.motor.son_istek = time.monotonic()
        yol = urlparse(self.path).path
        try:
            if yol in STATIK:
                dosya = WEB / STATIK[yol]
                tur = mimetypes.guess_type(dosya.name)[0] or "application/octet-stream"
                if tur.startswith("text/") or tur in ("application/javascript", "image/svg+xml"):
                    tur += "; charset=utf-8"
                return self._gonder(200, dosya.read_bytes(), tur)
            if yol == "/api/durum":
                return self._json(self.motor.durum())
            if yol == "/api/kutuphane":
                return self._json(self.motor.kutuphane_tara())
            if yol == "/api/ayarlar":
                return self._json(self.motor.cfg)
            if yol == "/api/surum":
                return self._json({"surum": __version__, "veri": str(ayarlar.KLASOR)})
            return self._hata(404, "Bulunamadı.")
        except Exception as e:
            gunluk.exception("GET %s", yol)
            return self._hata(500, f"Beklenmeyen hata: {e}")

    # ---------------------------------------------------------------- POST

    def do_POST(self):
        if not self._host_gecerli() or self.headers.get("X-Anindir") != "1":
            self.close_connection = True  # gövde okunmadı; bağlantı yeniden kullanılırsa gövde istek sanılır
            return self._hata(403, "Yasak.")
        self.motor.son_istek = time.monotonic()
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
            if uzunluk > 1_000_000:
                self.close_connection = True
                return self._hata(413, "İstek çok büyük.")
            veri = json.loads(self.rfile.read(uzunluk) or b"{}")
            if not isinstance(veri, dict):
                raise ValueError
        except ValueError:
            self.close_connection = True
            return self._hata(400, "Geçersiz istek.")
        yol = urlparse(self.path).path
        m = self.motor
        try:
            if yol == "/api/bilgi":
                return self._json(m.bilgi(veri.get("link", "")))
            if yol == "/api/indir":
                return self._json({"eklenen": m.ekle(veri)})
            if yol == "/api/iptal":
                m.iptal(veri.get("id"))
            elif yol == "/api/tekrar":
                m.tekrar(veri.get("id"))
            elif yol == "/api/kaldir":
                m.kaldir(veri.get("id"))
            elif yol == "/api/tumunu-duraklat":
                return self._json({"sayi": m.tumunu_duraklat()})
            elif yol == "/api/tumunu-devam":
                return self._json({"sayi": m.tumunu_devam(sadece_hatalar=bool(veri.get("sadece_hatalar")))})
            elif yol == "/api/ayarlar":
                return self._json(m.ayar_guncelle(veri))
            elif yol == "/api/gonder":
                return self._json({"eklenen": m.gonder(veri.get("dosyalar") or [])})
            elif yol == "/api/gonderimi-durdur":
                m.gonderimi_durdur()
            elif yol == "/api/yarim-temizle":
                return self._json(m.yarimlari_temizle())
            elif yol == "/api/stil-yenile":
                return self._json({"eklenen": m.stil_yenile(veri.get("dosyalar") or [])})
            elif yol == "/api/sil":
                return self._json(m.sil(veri.get("dosyalar") or []))
            elif yol == "/api/iphone-test":
                m.iphone_test(veri.get("adres"), veri.get("sifre"))
            elif yol == "/api/klasor-ac":
                hedef = ayarlar.cikti_klasoru(m.cfg)
                dosya = m.kutuphane.icindeki_mkv(veri.get("dosya")) if veri.get("dosya") else None
                # yalnızca indirme klasöründeki bir dosyayı seçili göster; başka bir yolu asla açma
                if dosya:
                    _klasor_ac(dosya.parent, sec=dosya)
                else:
                    hedef.mkdir(parents=True, exist_ok=True)
                    _klasor_ac(hedef)
            elif yol == "/api/gunluk-ac":
                _klasor_ac(ayarlar.KLASOR, sec=gunluk_modulu.gunluk_yolu() if gunluk_modulu.gunluk_yolu().exists() else None)
            elif yol == "/api/kapat":
                self._json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            else:
                return self._hata(404, "Bulunamadı.")
            return self._json({"ok": True})
        except AnindirHatasi as e:
            return self._hata(400, str(e))
        except requests.RequestException as e:
            gunluk.warning("ağ hatası %s: %s", yol, e)
            return self._hata(502, "Anizium'a bağlanılamadı. İnternet bağlantını kontrol et.")
        except Exception as e:
            gunluk.exception("POST %s", yol)
            return self._hata(500, f"Beklenmeyen hata: {e}. Ayrıntı günlükte.")


def _bosta_kapat(sunucu):
    """Arayüz uzun süre açılmadıysa ve indirme/gönderim yoksa arka planda boşuna çalışma."""
    while True:
        time.sleep(30)
        if time.monotonic() - sunucu.motor.son_istek > BOSTA_KAPAN and not sunucu.motor.aktif_mi():
            gunluk.info("uzun süredir kullanılmadı, kapanıyor")
            sunucu.shutdown()
            return


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for akis in (sys.stdout, sys.stderr):  # Türkçe konsol kod sayfasında (cp1254/cp857) çökmesin
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    gunluk_modulu.kur()
    adres = f"http://127.0.0.1:{PORT}"
    try:
        sunucu = Sunucu(("127.0.0.1", PORT))
    except OSError:
        # Zaten açık: sadece arayüzü göster (kuyruğu yükleyip ikinci kez indirmeye başlamadan).
        if "--tarayici-acma" not in argv:
            webbrowser.open(adres)
        return 0
    sunucu.motor = Motor()
    gunluk.info("Anindir %s başladı: %s (veri: %s)", __version__, adres, ayarlar.KLASOR)
    if sys.stdout is not None:
        print(f"Anindir {__version__} çalışıyor: {adres}")
        print("Kapatmak için arayüzdeki Kapat düğmesini kullan.")
    if "--tarayici-acma" not in argv:
        threading.Timer(0.4, webbrowser.open, args=(adres,)).start()
    if "--bosta-kapanma" not in argv:
        threading.Thread(target=_bosta_kapat, args=(sunucu,), daemon=True).start()
    try:
        sunucu.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        sunucu.motor.kapat()  # inen dosyaları düzgün kapat, kuyruğu kaydet
        sunucu.server_close()
    gunluk.info("Anindir kapandı")
    return 0
