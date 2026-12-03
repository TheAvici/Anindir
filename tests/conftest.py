import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from anindir import anizium, ayarlar, ffmpeg, indirici  # noqa: E402
from sahte_sunucular import SahteAnizium, SahteVLC  # noqa: E402


def bekle(kosul, sure=15, aralik=0.05):
    """Koşul doğru olana kadar bekler; olmazsa testi düşürür."""
    son = time.monotonic() + sure
    while time.monotonic() < son:
        if kosul():
            return True
        time.sleep(aralik)
    raise AssertionError("beklenen durum oluşmadı")


@pytest.fixture(scope="session")
def ffmpeg_yolu():
    try:
        return ffmpeg.ffmpeg_bul()
    except Exception:
        pytest.skip("ffmpeg yok")


@pytest.fixture(scope="session")
def ornek_videolar(tmp_path_factory, ffmpeg_yolu):
    """Gerçek, oynatılabilir küçük MP4'ler (görüntü + ses). Kalite başına farklı içerik."""
    klasor = tmp_path_factory.mktemp("video")
    sonuc = {}
    for ad, frekans in (("480", 440), ("1080", 660), ("720", 550)):
        yol = klasor / f"{ad}.mp4"
        subprocess.run([ffmpeg_yolu, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=10",
                        "-f", "lavfi", "-i", f"sine=frequency={frekans}:sample_rate=22050", "-t", "3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                        "-movflags", "+faststart", str(yol)], check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        sonuc[ad] = yol.read_bytes()
    return sonuc


@pytest.fixture
def veri(tmp_path, monkeypatch):
    """Geçici veri klasörü: config.json, kuyruk, indirilenler. Gerçek ayarlara dokunulmaz."""
    monkeypatch.setattr(ayarlar, "KLASOR", tmp_path)
    monkeypatch.setattr(ayarlar, "CONFIG_YOLU", tmp_path / "config.json")
    cfg = {**ayarlar.VARSAYILAN, "kullanici_id": "555", "cikti_klasoru": str(tmp_path / "indir"), "eszamanli": 2}
    ayarlar.kaydet(cfg)
    return tmp_path


@pytest.fixture
def sahte_anizium(monkeypatch, ornek_videolar):
    s = SahteAnizium(video=ornek_videolar["480"], videolar=ornek_videolar)
    monkeypatch.setattr(anizium, "EMBED_HOST", s.adres)
    monkeypatch.setattr(anizium, "SITE", s.adres)
    monkeypatch.setattr(indirici, "BEKLEMELER", (0.05, 0.05, 0.05, 0.05, 0.05))
    monkeypatch.setattr(anizium, "TEKRAR_BEKLEME", 0)
    yield s
    s.kapat()


@pytest.fixture
def sahte_vlc():
    from anindir import vlc
    vlc.onbellegi_temizle()
    s = SahteVLC()
    yield s
    s.kapat()
    vlc.onbellegi_temizle()


def ffprobe(ffmpeg_yolu, dosya):
    probe = str(Path(ffmpeg_yolu).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe"))
    cikti = subprocess.run([probe, "-v", "error", "-show_entries",
                            "stream=codec_type:stream_tags=language,title:stream_disposition=default:format=duration",
                            "-of", "json", str(dosya)], capture_output=True, text=True, encoding="utf-8", check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(cikti.stdout)
