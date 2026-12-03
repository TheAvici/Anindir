"""Arayüzü uçtan uca denemek için sahte Anizium + sahte VLC'yi ayağa kaldırır (üyelik gerektirmez).

    python tests/sahte_calistir.py
Çıktıdaki ortam değişkenleriyle uygulamayı başlat:
    set ANINDIR_EMBED_HOST=... & set ANINDIR_SITE=... & set ANINDIR_VERI=<boş klasör> & set ANINDIR_PORT=47821
    python baslat.py
"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from anindir import ffmpeg  # noqa: E402
from sahte_sunucular import KATALOG, SahteAnizium, SahteVLC  # noqa: E402

KATALOG["3003"] = {"ad": "Örnek Anime", "sezonlar": {
    1: ["Karanlıkta Başlayan Yolculuk", "Kayıp Şehrin Sırrı", "Eski Bir Dost", "Fırtına Öncesi", "Yüzleşme",
        "Ayrılık", "Yeni Bir Umut", "Gölgeler", "Kararsız Kalp", "Son Savaş", "Sonrası", "Veda"],
    2: ["Dönüş", "Yabancı", "Hatıralar", "Final"],
}}


def videolar(klasor, sure=20):
    yol = ffmpeg.ffmpeg_bul()
    sonuc = {}
    for ad, boyut in (("480", "320x180"), ("1080", "640x360"), ("720", "480x270")):
        hedef = Path(klasor) / f"{ad}.mp4"
        subprocess.run([yol, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=24",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", str(sure), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(hedef)],
                       check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        sonuc[ad] = hedef.read_bytes()
    return sonuc


if __name__ == "__main__":
    v = videolar(tempfile.mkdtemp(prefix="anindir_sahte_"))
    anizium = SahteAnizium(video=v["480"], videolar=v, port=56600)
    anizium.senaryo["video_yavas"] = float(sys.argv[1]) if len(sys.argv) > 1 else 0.004  # ilerleme görünsün
    # 20 sn'lik videoda intro/ending işaretleri (MKV bölümleri) de denensin
    anizium.senaryo["icerik_ek"] = {"opening": {"start": "00:00:03", "end": "00:00:08"}, "next_episode": "00:00:15",
                                    "next_episode_end": None, "finish": None}
    vlc = SahteVLC(port=56601)
    print(f"ANINDIR_EMBED_HOST={anizium.adres}", flush=True)
    print(f"ANINDIR_SITE={anizium.adres}", flush=True)
    print(f"VLC={vlc.adres}", flush=True)
    print("Örnek link:", "https://anizium.co/watch/3003?season=1&episode=4&u=555", flush=True)
    while True:
        time.sleep(3600)
