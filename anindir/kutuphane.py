"""Kütüphane: indirme klasöründeki MKV'ler, anime anime. Bölüm adları, anime numarası ve
iPhone'a gönderilme zamanı aynı klasördeki küçük bir kayıt dosyasında tutulur."""

import json
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path

from .hatalar import AnindirHatasi

gunluk = logging.getLogger(__name__)

KAYIT_DOSYASI = ".anindir-kayit.json"
BOLUM_DESENI = re.compile(r" - S(\d+)E(\d+)$")


def geri_donusume_gonder(yollar):
    """Dosyaları kalıcı silmek yerine Geri Dönüşüm Kutusu'na taşır (Windows). Başka sistemde siler."""
    yollar = [str(Path(y)) for y in yollar]
    if not yollar:
        return
    if os.name != "nt":
        for y in yollar:
            os.remove(y)
        return
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p),
                    ("pTo", ctypes.c_void_p), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    kaynak = ctypes.create_unicode_buffer("\0".join(yollar) + "\0\0")  # çift NUL ile biten liste
    islem = SHFILEOPSTRUCTW(None, FO_DELETE, ctypes.addressof(kaynak), None,
                            FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI, False, None, None)
    sonuc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(islem))
    if sonuc != 0 or islem.fAnyOperationsAborted:
        raise OSError(f"Geri Dönüşüm Kutusu'na taşınamadı (kod {sonuc})")


class Kutuphane:
    def __init__(self, cikti_getir):
        """cikti_getir: o anki indirme klasörünü (Path) döndüren fonksiyon; ayar değişebilir."""
        self._cikti_getir = cikti_getir
        self._kilit = threading.Lock()

    @property
    def cikti(self):
        return Path(self._cikti_getir()).resolve()

    # ---------------------------------------------------------------- kayıt dosyası

    def _kayit_yolu(self):
        return self.cikti / KAYIT_DOSYASI

    def kayit_oku(self):
        try:
            veri = json.loads(self._kayit_yolu().read_text(encoding="utf-8-sig"))
            return veri if isinstance(veri, dict) else {}
        except (OSError, ValueError):
            return {}

    def anahtar(self, dosya):
        try:
            return Path(dosya).resolve().relative_to(self.cikti).as_posix()
        except ValueError:
            return None  # indirme klasörü dışında / ayar değişmiş

    def kayit_guncelle(self, degisiklikler, sadece_eksikse=False):
        """degisiklikler: {dosya_yolu: {alan: değer}}. sadece_eksikse: dolu alanların üstüne yazma."""
        with self._kilit:
            kayit = self.kayit_oku()
            degisti = False
            for dosya, alanlar in degisiklikler.items():
                anahtar = self.anahtar(dosya)
                if not anahtar:
                    continue
                girdi = kayit.setdefault(anahtar, {})
                for k, v in alanlar.items():
                    if sadece_eksikse and girdi.get(k):
                        continue
                    if girdi.get(k) != v:
                        girdi[k], degisti = v, True
            if degisti:
                self._kayit_yaz(kayit)

    def _kayit_yaz(self, kayit):
        yol = self._kayit_yolu()
        yol.parent.mkdir(parents=True, exist_ok=True)
        gecici = yol.with_name(yol.name + ".tmp")
        gecici.write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
        gecici.replace(yol)

    # ---------------------------------------------------------------- tarama

    def icindeki_mkv(self, dosya):
        """Dosya indirme klasörünün içinde gerçek bir MKV ise Path'i, değilse None döndürür."""
        try:
            p = Path(str(dosya)).resolve()
        except (OSError, ValueError):
            return None
        if p.suffix.lower() != ".mkv" or self.cikti not in p.parents or not p.is_file():
            return None
        return p

    def tara(self):
        """{klasor, disk: {bos, toplam}, animeler: [{anime, anime_id, boyut, son, bolumler: [...]}],
            gecmis: [{anime, anime_id, son, bolumler: [{sezon, bolum, bolum_adi}]}],  # silinmiş bölümler
            yarim: [{yol, anime, ad, boyut, tarih}]}                             # yarım kalmış indirmeler
        En son indirilen anime en üstte; bölümler sezon/bölüm sırasıyla."""
        cikti = self.cikti
        kayit = self.kayit_oku()
        gruplar = {}
        yarim = []
        if cikti.is_dir():
            for d in cikti.glob("*/.indiriliyor-*"):
                if d.is_dir():
                    try:
                        dosyalar = [f.stat() for f in d.rglob("*") if f.is_file()]
                    except OSError:
                        continue
                    yarim.append({"yol": str(d), "anime": d.parent.name, "ad": d.name[len(".indiriliyor-"):],
                                  "boyut": sum(s.st_size for s in dosyalar),
                                  "tarih": max((s.st_mtime for s in dosyalar), default=d.stat().st_mtime)})
            for p in cikti.rglob("*.mkv"):
                rel = p.relative_to(cikti)
                if any(parca.startswith(".") for parca in rel.parts):
                    continue  # .indiriliyor-* geçici klasörleri
                try:
                    st = p.stat()
                except OSError:
                    continue
                m = BOLUM_DESENI.search(p.stem)
                k = kayit.get(rel.as_posix(), {})
                anime = rel.parts[0] if len(rel.parts) > 1 else "Filmler"
                gruplar.setdefault(anime, []).append({
                    "yol": str(p), "ad": p.stem, "anime": anime,
                    "sezon": int(m.group(1)) if m else None, "bolum": int(m.group(2)) if m else None,
                    "bolum_adi": k.get("bolum_adi", ""), "anime_id": k.get("anime_id"),
                    "boyut": st.st_size, "tarih": st.st_mtime, "gonderildi": k.get("gonderildi"),
                    "eski_gonderim": k.get("eski_gonderim"), "stil": k.get("stil"),
                })
        animeler = []
        for anime, bolumler in gruplar.items():
            bolumler.sort(key=lambda b: (b["sezon"] is None, b["sezon"] or 0, b["bolum"] or 0, b["ad"]))
            kimlikler = [b["anime_id"] for b in bolumler if b["anime_id"]]
            animeler.append({
                "anime": anime, "anime_id": kimlikler[-1] if kimlikler and anime != "Filmler" else None,
                "bolumler": bolumler, "boyut": sum(b["boyut"] for b in bolumler),
                "son": max(b["tarih"] for b in bolumler),
            })
        animeler.sort(key=lambda g: g["son"], reverse=True)

        # Silinen (izlenip yer açmak için silinen) bölümler unutulmaz: "kaldığın yerden devam" ve
        # "indirilmeyenler" onları indirilmiş sayar.
        mevcut = {b["yol"] for a in animeler for b in a["bolumler"]}
        gecmis = {}
        for anahtar, k in kayit.items():
            if not isinstance(k, dict) or not k.get("silindi"):
                continue
            yol = cikti / anahtar
            m = BOLUM_DESENI.search(Path(anahtar).stem)
            if str(yol) in mevcut or not m or len(Path(anahtar).parts) < 2:
                continue
            g = gecmis.setdefault(Path(anahtar).parts[0], {"anime": Path(anahtar).parts[0], "anime_id": None,
                                                           "son": 0, "bolumler": []})
            g["anime_id"] = k.get("anime_id") or g["anime_id"]
            g["son"] = max(g["son"], float(k["silindi"]) if isinstance(k["silindi"], (int, float)) else 0)
            g["bolumler"].append({"sezon": int(m.group(1)), "bolum": int(m.group(2)), "bolum_adi": k.get("bolum_adi", "")})
        for g in gecmis.values():
            g["bolumler"].sort(key=lambda b: (b["sezon"], b["bolum"]))
        try:
            disk = shutil.disk_usage(cikti if cikti.exists() else cikti.anchor)
            disk = {"bos": disk.free, "toplam": disk.total}
        except OSError:
            disk = None
        return {"klasor": str(cikti), "disk": disk, "animeler": animeler,
                "gecmis": sorted(gecmis.values(), key=lambda g: g["son"], reverse=True),
                "yarim": sorted(yarim, key=lambda y: y["tarih"], reverse=True)}

    def silinmis_mi(self, dosya, kayit=None):
        """Bölüm indirilip sonra Anindir'den silinmiş mi?"""
        k = (kayit if kayit is not None else self.kayit_oku()).get(self.anahtar(dosya) or "", {})
        return bool(isinstance(k, dict) and k.get("silindi")) and not Path(dosya).exists()

    # ---------------------------------------------------------------- silme

    def yarimlari_sil(self, klasorler):
        """Yarım kalmış indirme klasörlerini Geri Dönüşüm Kutusu'na taşır. Boşalan bayt sayısını döndürür."""
        yollar = []
        for k in klasorler:
            try:
                p = Path(str(k)).resolve()
            except (OSError, ValueError):
                continue
            if p.is_dir() and p.name.startswith(".indiriliyor-") and p.parent.parent == self.cikti and p not in yollar:
                yollar.append(p)
        if not yollar:
            return 0
        bosalan = sum(f.stat().st_size for p in yollar for f in p.rglob("*") if f.is_file())
        try:
            geri_donusume_gonder(yollar)
        except OSError as e:
            gunluk.warning("yarım indirme silinemedi: %s", e)
            raise AnindirHatasi(f"Yarım indirmeler silinemedi: {e}")
        gunluk.info("%d yarım indirme Geri Dönüşüm Kutusu'na taşındı (%d bayt)", len(yollar), bosalan)
        return bosalan

    def sil(self, dosyalar):
        """Seçilen bölümleri Geri Dönüşüm Kutusu'na taşır. (silinen_sayısı, boşalan_bayt) döndürür."""
        yollar = []
        for d in dosyalar if isinstance(dosyalar, list) else []:
            p = self.icindeki_mkv(d)
            if p and p not in yollar:
                yollar.append(p)
        if not yollar:
            return 0, 0
        bosalan = sum(p.stat().st_size for p in yollar)
        try:
            geri_donusume_gonder(yollar)
        except OSError as e:
            gunluk.error("silme başarısız: %s", e)
            raise AnindirHatasi(f"Bölümler silinemedi: {e}. Dosya VLC gibi bir programda açık olabilir.")
        with self._kilit:  # kayıt silinmez: bölüm adı, anime ve gönderim bilgisi "izlendi" olarak kalır
            kayit = self.kayit_oku()
            for p in yollar:
                girdi = kayit.get(self.anahtar(p) or "")
                if isinstance(girdi, dict):
                    girdi["silindi"] = time.time()
                    girdi.pop("stil", None)
                elif self.anahtar(p):
                    kayit[self.anahtar(p)] = {"silindi": time.time()}
            self._kayit_yaz(kayit)
        for klasor in {p.parent for p in yollar}:
            if klasor != self.cikti:
                try:
                    klasor.rmdir()  # boş kaldıysa anime klasörünü de kaldır
                except OSError:
                    pass
        gunluk.info("%d bölüm Geri Dönüşüm Kutusu'na taşındı (%d bayt)", len(yollar), bosalan)
        return len(yollar), bosalan
