"""Günlük (log) kaydı: veri klasöründe anindir.log (en fazla ~3 MB, eskileri döner)."""

import logging
import sys
from logging.handlers import RotatingFileHandler

from . import ayarlar


def gunluk_yolu():
    return ayarlar.KLASOR / "anindir.log"


def kur(konsola_yaz=True):
    kok = logging.getLogger()
    if any(getattr(h, "_anindir", False) for h in kok.handlers):
        return
    kok.setLevel(logging.INFO)
    bicim = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    try:
        dosya = RotatingFileHandler(gunluk_yolu(), maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        dosya.setFormatter(bicim)
        dosya._anindir = True
        kok.addHandler(dosya)
    except OSError:
        pass
    if konsola_yaz and sys.stderr is not None:
        konsol = logging.StreamHandler(sys.stderr)
        konsol.setLevel(logging.WARNING)
        konsol.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        konsol._anindir = True
        kok.addHandler(konsol)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
