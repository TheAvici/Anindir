"""Ayarlar (config.json): okuma, kaydetme ve her değeri güvenli tipe çevirme.

Veri klasörü: ANINDIR_VERI ortam değişkeni > .exe'nin yanı > proje klasörü.
"""

import json
import logging
import os
import sys
import time
from pathlib import Path

from .altyazi import ALTYAZI_BOYUTLARI

gunluk = logging.getLogger(__name__)


def _veri_klasoru():
    ozel = os.environ.get("ANINDIR_VERI")
    if ozel:
        return Path(ozel).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


KLASOR = _veri_klasoru()
CONFIG_YOLU = KLASOR / "config.json"

VARSAYILAN = {
    "kullanici_id": "",
    "plan": "standart",
    "ses": "original",
    "altyazilar": ["tr"],
    "kalite": 1080,
    "cikti_klasoru": "indirilenler",
    "altyazi_boyut": "normal",
    "altyazi_kutu": False,
    "altyazi_kalin": False,
    "eszamanli": 2,
    "iphone_adres": "",
    "iphone_sifre": "",
    "gorunum": "adli",       # bölüm kutucukları: "adli" (adlarıyla) | "kompakt" (sadece numara)
    "bildirim": True,        # indirme/gönderim bitince masaüstü bildirimi
}


def _metin(v):
    return str(v or "").strip() if not isinstance(v, (dict, list)) else ""


def _sayi(v):
    try:
        return int(v) or None
    except (TypeError, ValueError):
        return None


def _bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "evet", "açık", "acik", "on")
    return bool(v)


DONUSTURUCULER = {
    "kullanici_id": lambda v: "".join(ch for ch in _metin(v) if ch.isdigit()),
    "plan": lambda v: _metin(v) or "standart",
    "ses": _metin,
    "altyazilar": lambda v: [str(x) for x in v if isinstance(x, (str, int))] if isinstance(v, list) else ["tr"],
    "kalite": _sayi,
    "cikti_klasoru": lambda v: _metin(v) or "indirilenler",
    "altyazi_boyut": lambda v: v if isinstance(v, str) and v in ALTYAZI_BOYUTLARI else "normal",
    "altyazi_kutu": _bool,
    "altyazi_kalin": _bool,
    "eszamanli": lambda v: max(1, min(4, _sayi(v) or 1)),
    "iphone_adres": _metin,
    "iphone_sifre": _metin,
    "gorunum": lambda v: v if v in ("adli", "kompakt") else "adli",
    "bildirim": _bool,
}


def cevir(anahtar, deger):
    """Değeri güvenli tipe çevirir; çevrilemezse varsayılanı kullanır. Bilinmeyen alanlar olduğu gibi kalır."""
    donustur = DONUSTURUCULER.get(anahtar)
    if donustur is None:
        return deger
    try:
        return donustur(deger)
    except Exception:
        return donustur(VARSAYILAN.get(anahtar))


def oku(yol=None):
    """Ayarları okur. Dosya yoksa oluşturur; bozuksa yedekleyip varsayılanlarla devam eder."""
    yol = Path(yol or CONFIG_YOLU)
    if not yol.exists():
        kaydet(VARSAYILAN, yol)
        return dict(VARSAYILAN)
    try:
        veri = json.loads(yol.read_text(encoding="utf-8-sig"))  # BOM'lu (Not Defteri) dosya da olur
        if not isinstance(veri, dict):
            raise ValueError("config.json bir nesne değil")
    except (ValueError, OSError) as e:
        yedek = yol.with_name(f"config.bozuk-{time.strftime('%Y%m%d-%H%M%S')}.json")
        try:
            yol.replace(yedek)
            kaydet(VARSAYILAN, yol)
            gunluk.warning("config.json okunamadı (%s); %s olarak saklandı", e, yedek.name)
        except OSError:
            gunluk.warning("config.json okunamadı (%s); bu oturumda varsayılanlar kullanılıyor", e)
        veri = {}
    return {k: cevir(k, v) for k, v in {**VARSAYILAN, **veri}.items()}


def kaydet(cfg, yol=None):
    """Yarım kalmış dosya bırakmamak için önce geçici dosyaya yazar, sonra yerine koyar."""
    yol = Path(yol or CONFIG_YOLU)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_name(yol.name + ".tmp")
    gecici.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    gecici.replace(yol)


def cikti_klasoru(cfg):
    yol = Path(cfg.get("cikti_klasoru") or "indirilenler")
    return yol if yol.is_absolute() else KLASOR / yol
