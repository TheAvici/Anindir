"""README ekran görüntüleri: uygulamayı sahte sunucularla açıp headless Chrome'da (DevTools protokolü) gezer.

Önce (ayrı pencerelerde):
    python tests/sahte_calistir.py
    set ANINDIR_EMBED_HOST=http://127.0.0.1:56600 & set ANINDIR_SITE=http://127.0.0.1:56600
    set ANINDIR_VERI=<boş klasör, config.json'da iphone_adres=127.0.0.1:56601> & set ANINDIR_PORT=47841
    python baslat.py --tarayici-acma
Sonra:
    python paketleme/ekran_goruntuleri.py
Görüntüler docs/ klasörüne yazılır. Harici paket gerektirmez (küçük bir WebSocket istemcisi içerir).
"""

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "docs"
UYGULAMA = os.environ.get("ANINDIR_ADRES", "http://127.0.0.1:47841")
SAHTE = os.environ.get("ANINDIR_SAHTE", "http://127.0.0.1:56600")
ARALIK = os.environ.get("ANINDIR_ARALIK", "4-8")


def senaryo(sorgu):
    urllib.request.urlopen(f"{SAHTE}/_senaryo?{sorgu}").read()
PORT = 9333
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)), None)


class WS:
    """Yalnızca metin çerçeveleri için en küçük WebSocket istemcisi (DevTools yerel bağlantısı)."""

    def __init__(self, url):
        host, _, yol = url[len("ws://"):].partition("/")
        h, p = host.split(":")
        self.s = socket.create_connection((h, int(p)))
        anahtar = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{yol} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {anahtar}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        cevap = b""
        while b"\r\n\r\n" not in cevap:
            cevap += self.s.recv(1)
        assert b" 101 " in cevap.split(b"\r\n")[0], cevap
        self.n = 0

    def _oku(self, n):
        v = b""
        while len(v) < n:
            parca = self.s.recv(n - len(v))
            if not parca:
                raise ConnectionError
            v += parca
        return v

    def gonder(self, metin):
        veri = metin.encode()
        maske = os.urandom(4)
        bas = bytes([0x81])
        if len(veri) < 126:
            bas += bytes([0x80 | len(veri)])
        elif len(veri) < 65536:
            bas += bytes([0x80 | 126]) + struct.pack(">H", len(veri))
        else:
            bas += bytes([0x80 | 127]) + struct.pack(">Q", len(veri))
        self.s.sendall(bas + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(veri)))

    def al(self):
        parcalar = b""
        while True:
            b1, b2 = self._oku(2)
            uz = b2 & 0x7F
            if uz == 126:
                uz = struct.unpack(">H", self._oku(2))[0]
            elif uz == 127:
                uz = struct.unpack(">Q", self._oku(8))[0]
            parcalar += self._oku(uz)
            if b1 & 0x80:
                return parcalar.decode()

    def cagir(self, yontem, **param):
        self.n += 1
        self.gonder(json.dumps({"id": self.n, "method": yontem, "params": param}))
        while True:
            m = json.loads(self.al())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m.get("result", {})


def calistir(ws, js):
    r = ws.cagir("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
    if r.get("exceptionDetails"):
        raise RuntimeError(r["exceptionDetails"])
    return r.get("result", {}).get("value")


def bekle_js(ws, kosul, sure=60):
    son = time.time() + sure
    while time.time() < son:
        if calistir(ws, kosul):
            return
        time.sleep(0.3)
    raise TimeoutError(kosul)


def goruntu(ws, ad):
    veri = ws.cagir("Page.captureScreenshot", format="png")["data"]
    (CIKTI / ad).write_bytes(base64.b64decode(veri))
    print("yazıldı:", ad)


def main():
    if not CHROME:
        sys.exit("Chrome ya da Edge bulunamadı.")
    CIKTI.mkdir(exist_ok=True)
    profil = tempfile.mkdtemp(prefix="anindir_chrome_")
    tarayici = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profil}",
                                 "--window-size=1280,820", "--hide-scrollbars", "--force-color-profile=srgb",
                                 "--no-first-run", "about:blank"])
    try:
        for _ in range(50):
            try:
                hedefler = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))
                sayfa = next(h for h in hedefler if h["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        ws = WS(sayfa["webSocketDebuggerUrl"])
        ws.cagir("Page.enable")
        ws.cagir("Emulation.setDeviceMetricsOverride", width=1280, height=820, deviceScaleFactor=1.5, mobile=False)
        ws.cagir("Page.navigate", url=UYGULAMA + "/")
        bekle_js(ws, "document.readyState === 'complete' && !!document.querySelector('#link')")
        time.sleep(1)

        # 1) link → bölümler, aralık seçili
        calistir(ws, "getir('https://anizium.co/watch/3003?season=1&episode=4&u=555')")
        bekle_js(ws, "document.querySelectorAll('#izgara .karo').length > 5")
        calistir(ws, """(() => { const a = document.querySelector('#aralik'); a.value = 'ARALIK';
            a.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); })()""".replace("ARALIK", ARALIK))
        time.sleep(0.6)
        goruntu(ws, "indir.png")

        # 2) indirme sürerken
        senaryo("video_yavas=0.05")  # ilerleme görünsün
        calistir(ws, "document.querySelector('#indirBtn').click()")
        time.sleep(4)
        calistir(ws, "document.querySelector('.sekme[data-sekme=\"liste\"]').click()")
        bekle_js(ws, "[...document.querySelectorAll('.is')].some(e => e.classList.contains('indiriliyor'))")
        time.sleep(3)
        goruntu(ws, "indiriliyor.png")
        senaryo("video_yavas=0")

        # 3) kütüphane: hepsi inince birkaçını seç
        bekle_js(ws, "isler.length && isler.every(i => i.durum === 'tamam')", sure=180)
        time.sleep(2)
        calistir(ws, "kutuphaneYukle()")
        time.sleep(1)
        calistir(ws, "gonder(kutuphane.animeler[0].bolumler.slice(0, 4).map(b => b.yol))")
        bekle_js(ws, "Object.keys(gonderimler).length && Object.values(gonderimler).every(g => g.durum === 'gonderildi')")
        time.sleep(6)  # bildirimler kaybolsun
        calistir(ws, "kutuphaneYukle()")
        time.sleep(1)
        calistir(ws, """(() => { const y = kutuphane.animeler[0].bolumler.map(b => b.yol);
            kSecili = new Set(y.slice(4, 7)); kutuphaneDurumlari(); })()""")
        time.sleep(0.6)
        goruntu(ws, "kutuphane.png")

        # 4) ayarlar (altyazı önizlemesi)
        calistir(ws, "kSecili = new Set(); kutuphaneDurumlari(); ayarlariAc()")
        time.sleep(1)
        goruntu(ws, "ayarlar.png")
        calistir(ws, "document.querySelector('#ayarDlg').close()")

        # 5) iPhone bağlantısı
        calistir(ws, "telefonAc()")
        time.sleep(0.8)
        goruntu(ws, "iphone.png")
    finally:
        tarayici.terminate()
        time.sleep(0.5)
        shutil.rmtree(profil, ignore_errors=True)


if __name__ == "__main__":
    main()
