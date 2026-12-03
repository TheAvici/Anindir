"""Uygulamanın çekirdeği: indirme kuyruğu (paralel, kalıcı), iPhone'a gönderim sırası, kütüphane ve ayarlar.
Arayüz (sunucu.py) yalnızca bu sınıfın metotlarını çağırır."""

import json
import logging
import os
import queue
import threading
import time
import uuid
from pathlib import Path

import requests

from . import altyazi, ayarlar, bolum, ffmpeg, kutuphane as kutuphane_modulu, vlc
from .anizium import Anizium
from .hatalar import AnindirHatasi, BaglantiHatasi, IptalEdildi
from .kutuphane import Kutuphane
from .yardimci import dosya_adi_temizle, link_coz

gunluk = logging.getLogger(__name__)

AKTIF = ("bekliyor", "indiriliyor", "birlestiriliyor")
BITMIS = ("tamam", "hata", "iptal")
TEKRAR_BEKLEME = 5        # gönderim koparsa tekrar denemeden önce (sn)
TELEFON_BEKLEME = 600     # telefon cevap vermezse sıranın onu bekleyeceği en uzun süre (sn)
TELEFON_YOKLAMA = 10      # beklerken telefonu yoklama aralığı (sn)
KALICI_ALANLAR = ("id", "anahtar", "anime_id", "ad", "u", "plan", "sezon", "bolum", "etiket", "bolum_adi", "hane",
                  "ayar", "durum", "bilgi", "mesaj", "indirilen", "toplam", "dosya", "eklenme")


def _uyku_engeli(acik):
    """İndirme/gönderim sürerken Windows'un uykuya geçmesini engeller."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if acik else 0))
    except Exception:
        pass


class Motor:
    def __init__(self, kalici=True, arka_plan=True):
        self.kilit = threading.RLock()
        self.cfg = ayarlar.oku()
        self.kutuphane = Kutuphane(lambda: ayarlar.cikti_klasoru(self.cfg))
        self.isler = {}  # id -> iş (ekleme sırası korunur)
        self.calisan = 0
        self.uyandir = threading.Event()
        self.gonderim_kuyrugu = queue.Queue()
        self.gonderimler = {}  # dosya yolu -> {durum: bekliyor|gonderiliyor|gonderildi|hata, yuzde, mesaj}
        self.gonderim_iptal = threading.Event()
        self._telefon_listesi = None  # (zaman, adres, {bölüm anahtarı}) — bir gönderim dizisi boyunca geçerli
        self.yenileme_kuyrugu = queue.Queue()
        self.yenilemeler = {}  # dosya yolu -> {durum: bekliyor|yenileniyor|tamam|hata, mesaj}
        self.ffmpeg = None
        self.son_istek = time.monotonic()
        self._kalici = kalici
        self._kuyruk_yolu = ayarlar.KLASOR / "kuyruk.json"
        self._uyku_acik = False
        self.kapaniyor = False
        if kalici:
            self._kuyrugu_yukle()
        if arka_plan:
            threading.Thread(target=self._dagitici, name="dagitici", daemon=True).start()
            threading.Thread(target=self._gonderici, name="gonderici", daemon=True).start()
            threading.Thread(target=self._yenileyici, name="yenileyici", daemon=True).start()

    # ================================================================ ayarlar

    def ayar_guncelle(self, yeni):
        if not isinstance(yeni, dict):
            raise AnindirHatasi("Geçersiz ayar.")
        with self.kilit:
            for k in ayarlar.DONUSTURUCULER:
                if k in yeni:
                    self.cfg[k] = ayarlar.cevir(k, yeni[k])
            ayarlar.kaydet(self.cfg)
            self.uyandir.set()
            return dict(self.cfg)

    def _api(self, u=None, plan=None):
        kullanici = u or self.cfg.get("kullanici_id")
        if not kullanici:
            raise AnindirHatasi("Kullanıcı numarası yok. Anizium'da bir bölüm açıp adres çubuğundaki linki "
                                "(sonunda &u=... olan) yapıştır.")
        return Anizium(kullanici, plan or self.cfg.get("plan"))

    # ================================================================ anime bilgisi

    def bilgi(self, link):
        """Linkteki animenin sezon/bölüm listesi (adlarıyla), ses/kalite/altyazı seçenekleri."""
        l = link_coz(link)
        if l["u"] and l["u"] != self.cfg.get("kullanici_id"):
            self.ayar_guncelle({"kullanici_id": l["u"]})  # linkten kullanıcı numarasını öğren
        api = self._api(l["u"], l["plan"])
        try:
            veri = api.kaynak(l["id"], l["sezon"] or 1, l["bolum"] or 1)
        except AnindirHatasi:
            if l["sezon"] is not None:
                raise
            veri = api.kaynak(l["id"])  # film olabilir
        icerik = veri.get("content") or {}
        ad = str(icerik.get("name") or f"anime-{l['id']}")
        cikti = ayarlar.cikti_klasoru(self.cfg)

        sezonlar, kayit = [], {}
        eski_kayit = self.kutuphane.kayit_oku()
        for s in veri.get("seasons") or []:
            if not isinstance(s, dict) or s.get("number") is None:
                continue
            bolumler = []
            bolum_listesi = [e for e in s.get("episodes") or [] if isinstance(e, dict) and isinstance(e.get("number"), int)]
            hane = max([2] + [len(str(e["number"])) for e in bolum_listesi])  # VLC'de E099 < E100 sıralansın
            for e in bolum_listesi:
                yol = bolum.cikti_yolu(cikti, ad, s["number"], e["number"])
                var = yol.exists()
                if var:  # eski indirmelerin adını ve anime numarasını kütüphane kaydına tamamla
                    kayit[str(yol)] = {"bolum_adi": e.get("name") or "", "anime_id": l["id"], "hane": hane}
                bolumler.append({"numara": e["number"], "ad": e.get("name") or "", "indirildi": var,
                                 "silindi": not var and self.kutuphane.silinmis_mi(yol, eski_kayit)})
            sezonlar.append({"numara": s["number"], "hane": hane, "bolumler": bolumler})
        if kayit:
            self.kutuphane.kayit_guncelle(kayit, sadece_eksikse=True)

        gruplar = veri.get("groups") or []
        kaliteler = sorted({o.get("quality") for g in gruplar for o in g.get("items") or [] if o.get("quality")}, reverse=True)
        altyazilar = [{"grup": s.get("group"), "ad": s.get("name") or s.get("group")}
                      for s in veri.get("subtitles") or [] if isinstance(s, dict) and s.get("group")]
        mevcut_diller = [a["grup"] for a in altyazilar]
        film = not sezonlar
        return {
            "anime_id": l["id"], "u": l["u"], "plan": l["plan"], "ad": ad, "film": film,
            "film_indirildi": bolum.cikti_yolu(cikti, ad, None, None).exists() if film else False,
            "secili_sezon": l["sezon"] or (sezonlar[0]["numara"] if sezonlar else None),
            "secili_bolum": l["bolum"],
            "sezonlar": sezonlar,
            "sesler": [{"grup": g.get("group"), "ad": g.get("name") or g.get("group")} for g in gruplar],
            "kaliteler": kaliteler,
            "altyazilar": altyazilar,
            "varsayilan": {
                "ses": bolum.ses_grubu_sec(gruplar, self.cfg.get("ses")).get("group") if gruplar else None,
                "kalite": self.cfg.get("kalite"),
                "altyazilar": [d for d in self.cfg.get("altyazilar") or [] if d in mevcut_diller]
                              or (["tr"] if "tr" in mevcut_diller else []),
            },
        }

    # ================================================================ indirme kuyruğu

    def ekle(self, istek):
        anime_id = str(istek.get("anime_id") or "").strip()
        if not anime_id.isdigit():
            raise AnindirHatasi("Önce bir bölüm linki getir.")
        try:
            sezon_no = int(istek["sezon"]) if istek.get("sezon") is not None else None
            bolumler = [int(b) for b in istek.get("bolumler") or []] or [None]
        except (TypeError, ValueError):
            raise AnindirHatasi("Geçersiz bölüm seçimi.")
        if sezon_no is not None and None in bolumler:
            raise AnindirHatasi("Bölüm seçilmedi.")
        adlar = istek.get("adlar") if isinstance(istek.get("adlar"), dict) else {}
        ad = str(istek.get("ad") or "").strip()
        altyazilar = [str(x) for x in istek.get("altyazilar") or [] if isinstance(x, str)]
        try:  # sezondaki en büyük bölüm numarasının hane sayısı (telefona gönderilen adda kullanılır)
            hane = min(4, max(2, int(istek.get("hane") or 2)))
        except (TypeError, ValueError):
            hane = 2
        eklenen = 0
        with self.kilit:
            for b in bolumler:
                sezon = sezon_no if b is not None else None
                anahtar = f"{anime_id}-{sezon}-{b}"
                if any(i["anahtar"] == anahtar and i["durum"] in AKTIF for i in self.isler.values()):
                    continue
                is_id = uuid.uuid4().hex[:10]
                self.isler[is_id] = {
                    "id": is_id, "anahtar": anahtar, "anime_id": anime_id, "ad": ad,
                    "u": istek.get("u"), "plan": istek.get("plan"),
                    "sezon": sezon, "bolum": b, "etiket": ad + (f" S{sezon:02d}E{b:02d}" if sezon is not None else ""),
                    "bolum_adi": str(adlar.get(str(b)) or ""),
                    "hane": hane,
                    "ayar": {"ses": istek.get("ses"), "kalite": ayarlar.cevir("kalite", istek.get("kalite")), "altyazilar": altyazilar},
                    "durum": "bekliyor", "bilgi": "", "mesaj": "", "indirilen": 0, "toplam": 0, "hiz": 0,
                    "dosya": None, "eklenme": time.time(), "iptal": threading.Event(),
                }
                eklenen += 1
            self._kuyrugu_kaydet()
        self.uyandir.set()
        return eklenen

    def _dagitici(self):
        while True:
            self.uyandir.wait(1)
            self.uyandir.clear()
            if self.kapaniyor:
                return
            try:
                with self.kilit:
                    limit = ayarlar.cevir("eszamanli", self.cfg.get("eszamanli"))
                    # Aynı bölümün iki işi aynı yarım dosyaya yazmasın: biri bitene kadar diğeri sırada bekler.
                    calisanlar = {i["anahtar"] for i in self.isler.values() if i["durum"] in ("indiriliyor", "birlestiriliyor")}
                    for is_ in self.isler.values():
                        if self.calisan >= limit:
                            break
                        if is_["durum"] == "bekliyor" and is_["anahtar"] not in calisanlar:
                            is_.update(durum="indiriliyor", mesaj="başlatılıyor…")
                            calisanlar.add(is_["anahtar"])
                            self.calisan += 1
                            threading.Thread(target=self._calistir, args=(is_,), daemon=True).start()
                    aktif = self.aktif_mi()
                if aktif != self._uyku_acik:
                    self._uyku_acik = aktif
                    _uyku_engeli(aktif)
            except Exception:
                gunluk.exception("dağıtıcı hatası")

    def _calistir(self, is_):
        def bildir(olay, **v):
            with self.kilit:
                if olay == "basladi":
                    is_["bilgi"], is_["mesaj"] = " · ".join(x for x in (v.get("ses"), f"{v.get('kalite')}p" if v.get("kalite") else "") if x), ""
                elif olay == "video":
                    is_["indirilen"], is_["toplam"], is_["hiz"] = v["indirilen"], v["toplam"], v["hiz"]
                    if not v.get("bitti") and is_["mesaj"].startswith("Bağlantı koptu") and v["hiz"]:
                        is_["mesaj"] = ""
                elif olay == "birlestiriliyor":
                    is_["durum"], is_["hiz"] = "birlestiriliyor", 0
                    self._kuyrugu_kaydet()
                elif olay == "uyari":
                    is_["mesaj"] = v["mesaj"]
                elif olay == "atlandi":
                    is_["dosya"], is_["mesaj"] = v["dosya"], "zaten indirilmişti"
                    yeni[0] = False

        yeni = [True]  # dosya bu iş tarafından mı yazıldı (atlanmadı mı)

        try:
            if not self.ffmpeg:
                self.ffmpeg = ffmpeg.ffmpeg_bul()
            with self.kilit:
                cfg = {"ses": is_["ayar"].get("ses") or self.cfg.get("ses"), "kalite": is_["ayar"].get("kalite"),
                       "altyazilar": is_["ayar"].get("altyazilar") or [],
                       "altyazi_boyut": self.cfg.get("altyazi_boyut"), "altyazi_kutu": self.cfg.get("altyazi_kutu"),
                       "altyazi_kalin": self.cfg.get("altyazi_kalin")}
                cikti = ayarlar.cikti_klasoru(self.cfg)
                self._kuyrugu_kaydet()
            api = self._api(is_["u"], is_["plan"])
            dosya = bolum.bolum_indir(api, cfg, self.ffmpeg, is_["anime_id"], is_["sezon"], is_["bolum"], cikti,
                                      bildir=bildir, iptal=is_["iptal"])
            kayit = {"anime_id": is_["anime_id"], "silindi": None,
                     **({"bolum_adi": is_["bolum_adi"]} if is_["bolum_adi"] else {}),
                     **({"hane": is_["hane"]} if is_.get("hane") else {})}
            if yeni[0]:
                kayit["stil"] = altyazi.stil_imzasi(cfg["altyazi_boyut"], cfg["altyazi_kutu"], cfg["altyazi_kalin"])
            self.kutuphane.kayit_guncelle({str(dosya): kayit})
            with self.kilit:
                is_.update(durum="tamam", dosya=str(dosya), hiz=0)
                is_["indirilen"] = is_["toplam"] = is_["toplam"] or dosya.stat().st_size
                if is_["mesaj"].startswith(("başlatılıyor", "Bağlantı koptu", "video daha önce")):
                    is_["mesaj"] = ""
            gunluk.info("indirildi: %s", dosya)
        except IptalEdildi:
            with self.kilit:
                if self.kapaniyor:  # uygulama kapanıyor: bir sonraki açılışta kendiliğinden devam etsin
                    is_.update(durum="bekliyor", mesaj="Uygulama kapanmıştı; kaldığı yerden devam edecek.", hiz=0)
                else:
                    is_.update(durum="iptal", mesaj="Duraklatıldı. Devam ettirince kaldığı yerden sürer.", hiz=0)
        except AnindirHatasi as e:
            gunluk.warning("indirme hatası (%s): %s", is_["etiket"], e)
            with self.kilit:
                is_.update(durum="hata", mesaj=str(e), hiz=0)
        except requests.RequestException as e:
            gunluk.warning("bağlantı hatası (%s): %s", is_["etiket"], e)
            with self.kilit:
                is_.update(durum="hata", mesaj="Bağlantı sorunu. İnternetini kontrol edip tekrar dene.", hiz=0)
        except OSError as e:
            gunluk.exception("dosya hatası (%s)", is_["etiket"])
            with self.kilit:
                is_.update(durum="hata", mesaj=f"Dosya hatası: {e.strerror or e}", hiz=0)
        except Exception as e:  # beklenmeyen hata arayüzde görünsün, günlüğe ayrıntısı yazılsın
            gunluk.exception("beklenmeyen hata (%s)", is_["etiket"])
            with self.kilit:
                is_.update(durum="hata", mesaj=f"Beklenmeyen hata: {e}. Ayrıntı günlükte (Ayarlar → Günlük).", hiz=0)
        finally:
            with self.kilit:
                self.calisan -= 1
                self._kuyrugu_kaydet()
            self.uyandir.set()

    def iptal(self, is_id):
        """Duraklat: bekleyen iş hemen, inen iş bir sonraki parçada durur (birleştirme yarıda kesilmez)."""
        with self.kilit:
            is_ = self.isler.get(is_id)
            if not is_:
                return
            if is_["durum"] == "bekliyor":
                is_.update(durum="iptal", mesaj="Duraklatıldı.")
            elif is_["durum"] == "indiriliyor":
                is_["iptal"].set()
                is_["mesaj"] = "duraklatılıyor…"
            self._kuyrugu_kaydet()

    def tekrar(self, is_id):
        with self.kilit:
            is_ = self.isler.get(is_id)
            if not is_ or is_["durum"] not in ("hata", "iptal"):
                return
            if any(j is not is_ and j["anahtar"] == is_["anahtar"] and j["durum"] in AKTIF for j in self.isler.values()):
                raise AnindirHatasi("Bu bölüm zaten sırada ya da iniyor.")
            is_.update(durum="bekliyor", mesaj="", hiz=0, iptal=threading.Event())
            self._kuyrugu_kaydet()
        self.uyandir.set()

    def kaldir(self, is_id):
        """Biten, hata veren ya da duraklatılan işi listeden kaldırır. İndirilmiş dosyaya dokunmaz; yarım kalmış
        bir işse diskte gizli duran yarım videosu Geri Dönüşüm Kutusu'na gider (vazgeçildi)."""
        with self.kilit:
            is_ = self.isler.get(is_id)
            if not is_ or is_["durum"] not in BITMIS:
                return
            del self.isler[is_id]
            self._kuyrugu_kaydet()
            klasor = None
            if is_["durum"] in ("hata", "iptal") and is_.get("ad") and not any(
                    j["anahtar"] == is_["anahtar"] for j in self.isler.values()):
                klasor = bolum.gecici_klasor(ayarlar.cikti_klasoru(self.cfg), is_["ad"], is_["sezon"], is_["bolum"])
        if klasor is not None and klasor.is_dir():
            try:
                self.kutuphane.yarimlari_sil([klasor])
            except AnindirHatasi as e:
                gunluk.warning("yarım indirme temizlenemedi: %s", e)

    def _kullanilan_yarimlar(self):
        """Kuyruktaki (bekleyen, inen, duraklatılmış, hatalı) işlerin yarım klasörleri: bunlara dokunulmaz."""
        cikti = ayarlar.cikti_klasoru(self.cfg)
        with self.kilit:
            return {str(bolum.gecici_klasor(cikti, i["ad"], i["sezon"], i["bolum"]).resolve())
                    for i in self.isler.values() if i["durum"] != "tamam" and i.get("ad")}

    def yarimlari_temizle(self):
        """Hiçbir işe ait olmayan yarım indirmeleri siler. Boşalan bayt sayısını döndürür."""
        kullanilan = self._kullanilan_yarimlar()
        yarimlar = [y["yol"] for y in self.kutuphane.tara()["yarim"] if str(Path(y["yol"]).resolve()) not in kullanilan]
        return {"bosalan": self.kutuphane.yarimlari_sil(yarimlar)}

    def tumunu_duraklat(self):
        with self.kilit:
            ids = [i["id"] for i in self.isler.values() if i["durum"] in ("bekliyor", "indiriliyor")]
        for is_id in ids:
            self.iptal(is_id)
        return len(ids)

    def tumunu_devam(self, sadece_hatalar=False):
        """Duraklatılan (ve hata veren) işleri yeniden sıraya koyar."""
        durumlar = ("hata",) if sadece_hatalar else ("hata", "iptal")
        sayi = 0
        with self.kilit:
            for is_ in list(self.isler.values()):
                if is_["durum"] in durumlar:
                    try:
                        self.tekrar(is_["id"])
                        sayi += 1
                    except AnindirHatasi:
                        pass
        return sayi

    def kapat(self, bekle=10.0):
        """Düzgün kapanış: inen işleri durdurup dosyalarını kapatır, gönderimi keser, kuyruğu kaydeder.
        Yarım kalan işler bir sonraki açılışta kaldığı yerden devam eder."""
        with self.kilit:
            self.kapaniyor = True
            for is_ in self.isler.values():
                if is_["durum"] == "indiriliyor":
                    is_["iptal"].set()
            self.gonderim_iptal.set()
        son = time.monotonic() + bekle
        while time.monotonic() < son:
            with self.kilit:  # birleştirme birkaç saniye sürer, o da bitsin
                if not any(i["durum"] in ("indiriliyor", "birlestiriliyor") for i in self.isler.values()):
                    break
            time.sleep(0.05)
        with self.kilit:
            self._kuyrugu_kaydet()
        _uyku_engeli(False)

    def aktif_mi(self):
        with self.kilit:
            return (any(i["durum"] in AKTIF for i in self.isler.values())
                    or any(g["durum"] in ("bekliyor", "gonderiliyor") for g in self.gonderimler.values())
                    or any(y["durum"] in ("bekliyor", "yenileniyor") for y in self.yenilemeler.values()))

    def durum(self):
        with self.kilit:
            return {
                "isler": [{k: v for k, v in i.items() if k != "iptal"} for i in self.isler.values()],
                "calisan": self.calisan,
                "eszamanli": self.cfg.get("eszamanli"),
                "gonderimler": {y: dict(g) for y, g in self.gonderimler.items()},
                "yenilemeler": {y: dict(g) for y, g in self.yenilemeler.items()},
            }

    # ---------------------------------------------------------------- kalıcı kuyruk

    def _kuyrugu_kaydet(self):
        """Bitmemiş işleri kuyruk.json'a yazar; uygulama yeniden açılınca kaldığı yerden devam eder."""
        if not self._kalici:
            return
        veri = [{k: i.get(k) for k in KALICI_ALANLAR} for i in self.isler.values() if i["durum"] != "tamam"]
        try:
            self._kuyruk_yolu.parent.mkdir(parents=True, exist_ok=True)
            gecici = self._kuyruk_yolu.with_name(self._kuyruk_yolu.name + ".tmp")
            gecici.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
            gecici.replace(self._kuyruk_yolu)
        except OSError as e:
            gunluk.warning("kuyruk kaydedilemedi: %s", e)

    def _kuyrugu_yukle(self):
        try:
            veri = json.loads(self._kuyruk_yolu.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            gunluk.warning("kuyruk okunamadı, boş başlanıyor: %s", e)
            return
        for k in veri if isinstance(veri, list) else []:
            if not isinstance(k, dict) or not k.get("id") or not str(k.get("anime_id") or "").isdigit():
                continue
            is_ = {a: k.get(a) for a in KALICI_ALANLAR}
            is_["ayar"] = is_["ayar"] if isinstance(is_["ayar"], dict) else {}
            for a in ("ad", "etiket", "bolum_adi", "bilgi", "mesaj", "anahtar"):
                is_[a] = str(is_[a] or "")
            is_["indirilen"], is_["toplam"], is_["hiz"] = int(is_["indirilen"] or 0), int(is_["toplam"] or 0), 0
            if is_["durum"] in ("indiriliyor", "birlestiriliyor"):
                is_.update(durum="bekliyor", mesaj="Uygulama kapanmıştı; kaldığı yerden devam edecek.")
            elif is_["durum"] not in ("bekliyor", "hata", "iptal"):
                continue
            is_["iptal"] = threading.Event()
            self.isler[is_["id"]] = is_
        if self.isler:
            gunluk.info("kuyruk geri yüklendi: %d iş", len(self.isler))

    # ================================================================ kütüphane

    def _stil(self):
        with self.kilit:
            return (ayarlar.cevir("altyazi_boyut", self.cfg.get("altyazi_boyut")), bool(self.cfg.get("altyazi_kutu")),
                    bool(self.cfg.get("altyazi_kalin")))

    def kutuphane_tara(self):
        """Kütüphane + her bölümün altyazısı şimdiki görünüm ayarlarıyla mı yazılmış (stil_guncel)."""
        veri = self.kutuphane.tara()
        kullanilan = self._kullanilan_yarimlar()
        veri["yarim"] = [y for y in veri["yarim"] if str(Path(y["yol"]).resolve()) not in kullanilan]
        imza = altyazi.stil_imzasi(*self._stil())
        for a in veri["animeler"]:
            for b in a["bolumler"]:
                b["stil_guncel"] = b.pop("stil", None) == imza
        return veri

    def _mesgul(self, yol):
        """Dosya şu an gönderiliyor ya da altyazısı güncelleniyor mu? (kilit alınmış olmalı)"""
        return ((self.gonderimler.get(yol) or {}).get("durum") in ("bekliyor", "gonderiliyor")
                or (self.yenilemeler.get(yol) or {}).get("durum") in ("bekliyor", "yenileniyor"))

    # ---------------------------------------------------------------- altyazı görünümünü güncelleme

    def stil_yenile(self, dosyalar):
        """Seçilen bölümlerin altyazısını şimdiki görünüm ayarlarıyla yeniden yazar (yeniden indirmeden)."""
        sayi = 0
        with self.kilit:
            for d in dosyalar if isinstance(dosyalar, list) else []:
                p = self.kutuphane.icindeki_mkv(d)
                if not p or self._mesgul(str(p)):
                    continue
                self.yenilemeler[str(p)] = {"durum": "bekliyor", "mesaj": ""}
                self.yenileme_kuyrugu.put(str(p))
                sayi += 1
        self.uyandir.set()
        return sayi

    def _yenileyici(self):
        while True:
            dosya = self.yenileme_kuyrugu.get()
            with self.kilit:
                durum = self.yenilemeler.get(dosya)
                if not durum or durum["durum"] != "bekliyor" or self.kapaniyor:
                    continue
                durum["durum"] = "yenileniyor"
            boyut, kutu, kalin = self._stil()
            try:
                if not self.ffmpeg:
                    self.ffmpeg = ffmpeg.ffmpeg_bul()
                ffmpeg.altyazilari_yenile(self.ffmpeg, dosya, lambda m: altyazi.yeniden_stillendir(m, boyut, kutu, kalin))
                onceki = self.kutuphane.kayit_oku().get(self.kutuphane.anahtar(dosya) or "", {})
                # Telefondaki kopya eski görünümde kaldı: yeniden gönderilebilsin diye "gönderildi" işareti kalkar.
                self.kutuphane.kayit_guncelle({dosya: {
                    "stil": altyazi.stil_imzasi(boyut, kutu, kalin), "gonderildi": None,
                    "eski_gonderim": onceki.get("gonderildi") or onceki.get("eski_gonderim")}})
                with self.kilit:
                    durum.update(durum="tamam", mesaj="")
                gunluk.info("altyazı görünümü güncellendi: %s", dosya)
            except AnindirHatasi as e:
                with self.kilit:
                    durum.update(durum="hata", mesaj=str(e))
            except OSError as e:
                gunluk.warning("altyazı güncelleme dosya hatası (%s): %s", dosya, e)
                with self.kilit:
                    durum.update(durum="hata", mesaj=f"Dosya hatası: {e.strerror or e}")
            except Exception as e:
                gunluk.exception("altyazı güncelleme hatası (%s)", dosya)
                with self.kilit:
                    durum.update(durum="hata", mesaj=f"Beklenmeyen hata: {e}")
            self.uyandir.set()

    def sil(self, dosyalar):
        with self.kilit:
            suren = {y for y in list(self.gonderimler) + list(self.yenilemeler) if self._mesgul(y)}
        dosyalar = [d for d in dosyalar if str(d) not in suren] if isinstance(dosyalar, list) else []
        sayi, bayt = self.kutuphane.sil(dosyalar)
        with self.kilit:
            for d in dosyalar:
                self.gonderimler.pop(str(d), None)
        return {"silinen": sayi, "bosalan": bayt}

    # ================================================================ iPhone (VLC Wi-Fi paylaşımı)

    def vlc_adi(self, dosya):
        """Telefona gönderilen dosyanın adı. VLC listede, oynatırken ve kilit ekranında dosya adını başlık olarak
        gösterir: 'Monster - S01E63 - Alakasız Cinayetler.mkv'. 100'den fazla bölümü olan sezonlarda numara
        3 haneli yazılır, yoksa VLC E100'ü E10'dan hemen sonra sıralar. Diskteki ad değişmez."""
        p = Path(dosya)
        m = kutuphane_modulu.BOLUM_DESENI.search(p.stem)
        if not m:
            return p.name
        k = self.kutuphane.kayit_oku().get(self.kutuphane.anahtar(p) or "", {})
        try:
            hane = min(4, max(2, int(k.get("hane") or 2)))
        except (TypeError, ValueError):
            hane = 2
        ad = f"{p.stem[:m.start()]} - S{int(m.group(1)):02d}E{int(m.group(2)):0{hane}d}"
        if isinstance(k.get("bolum_adi"), str) and k["bolum_adi"].strip():
            ek = " - " + dosya_adi_temizle(k["bolum_adi"], 80)
            while ek and len((ad + ek + p.suffix).encode("utf-8")) > 200:  # iOS'ta dosya adı en fazla 255 bayt
                ek = ek[:-1].rstrip(" .-")
            ad += ek if len(ek) > 3 else ""
        return ad + p.suffix

    def iphone_test(self, adres=None, sifre=None):
        adres = adres if adres is not None else self.cfg.get("iphone_adres")
        if not adres:
            raise AnindirHatasi("Önce iPhone'u bağla.")
        return vlc.test(adres, sifre if sifre is not None else self.cfg.get("iphone_sifre"))

    def gonder(self, dosyalar):
        if not self.cfg.get("iphone_adres"):
            raise AnindirHatasi("Önce iPhone'u bağla (sağ üstteki iPhone düğmesi).")
        sayi = 0
        with self.kilit:
            self._telefon_listesi = None  # yeni gönderim: telefondakiler yeniden okunsun (arada silinmiş olabilir)
            for d in dosyalar if isinstance(dosyalar, list) else []:
                p = self.kutuphane.icindeki_mkv(d)  # sadece indirme klasöründeki MKV'ler gönderilebilir
                if not p:
                    continue
                anahtar = str(p)
                if self._mesgul(anahtar):
                    continue
                self.gonderimler[anahtar] = {"durum": "bekliyor", "yuzde": 0, "mesaj": ""}
                # Her gönderim, eklendiği andaki durdurma işaretini taşır: "Durdur"dan sonra eklenen yeni
                # gönderim, durdurulmuş eski gönderimi yeniden canlandıramaz.
                self.gonderim_kuyrugu.put((anahtar, self.gonderim_iptal))
                sayi += 1
        self.uyandir.set()
        return sayi

    def gonderimi_durdur(self):
        """Süren gönderimi keser, sıradakileri iptal eder."""
        with self.kilit:
            self.gonderim_iptal.set()
            self.gonderim_iptal = threading.Event()
            for y in [y for y, g in self.gonderimler.items() if g["durum"] == "bekliyor"]:
                del self.gonderimler[y]

    def _gonderici(self):
        while True:
            dosya, iptal = self.gonderim_kuyrugu.get()
            with self.kilit:
                durum = self.gonderimler.get(dosya)
                if not durum or durum["durum"] != "bekliyor" or iptal.is_set():
                    continue  # durdurulmuş
                durum.update(durum="gonderiliyor", mesaj="")
                adres, sifre = self.cfg.get("iphone_adres"), self.cfg.get("iphone_sifre")
            try:
                self._dosyayi_gonder(dosya, durum, adres, sifre, iptal)
            except Exception:  # gönderici iş parçacığı hiçbir hatada ölmesin
                gunluk.exception("gönderici hatası (%s)", dosya)
                with self.kilit:
                    durum.update(durum="hata", mesaj="Beklenmeyen hata. Ayrıntı günlükte (Ayarlar → Günlük).")
            self.uyandir.set()

    def _dosyayi_gonder(self, dosya, durum, adres, sifre, iptal):
        def ilerleme(gonderilen, toplam):
            with self.kilit:
                durum["yuzde"] = round(gonderilen * 100 / toplam, 1) if toplam else 0
                if durum["mesaj"]:
                    durum["mesaj"] = ""

        def durduruldu():
            with self.kilit:
                self.gonderimler.pop(dosya, None)

        # VLC aynı adlı dosyanın üstüne yazmaz, "-1" ekleyip ikinci kopya açar (ve sırayla ikisini de oynatır).
        anahtar = vlc.bolum_anahtari(dosya)
        if anahtar and anahtar in (self._telefondakiler(adres, sifre) or ()):
            return self._zaten_telefonda(dosya, durum)

        kopma = 0
        while True:
            try:
                vlc.gonder(adres, sifre, dosya, ilerleme, iptal=iptal, ad=self.vlc_adi(dosya))
                self.kutuphane.kayit_guncelle({dosya: {"gonderildi": time.time(), "eski_gonderim": None}})
                with self.kilit:
                    if anahtar and self._telefon_listesi and self._telefon_listesi[2] is not None:
                        self._telefon_listesi[2].add(anahtar)
                with self.kilit:
                    durum.update(durum="gonderildi", yuzde=100, mesaj="")
                gunluk.info("iPhone'a gönderildi: %s", dosya)
                return
            except IptalEdildi:
                return durduruldu()
            except BaglantiHatasi as e:
                kopma += 1
                if kopma == 1:  # bağlantı bir kez koptuysa kısa bir süre sonra kendiliğinden tekrar dene
                    with self.kilit:
                        durum.update(yuzde=0, mesaj=f"Bağlantı koptu, {TEKRAR_BEKLEME} sn sonra tekrar deneniyor…")
                    if iptal.wait(TEKRAR_BEKLEME):
                        return durduruldu()
                    continue
                # Telefon cevap vermiyor (ekran kilitlendi, VLC arka planda…): her dosyayı tek tek hataya
                # düşürmek yerine sıra telefonun geri gelmesini bekler.
                sonuc = self._telefonu_bekle(adres, sifre, durum, iptal, str(e))
                if sonuc is True:
                    kopma = 0
                    continue
                if iptal.is_set():
                    return durduruldu()
                return self._gonderimi_birak(durum, sonuc)
            except AnindirHatasi as e:
                with self.kilit:
                    durum.update(durum="hata", mesaj=str(e))
                return
            except OSError as e:
                with self.kilit:
                    durum.update(durum="hata", mesaj=f"Dosya okunamadı: {e.strerror or e}")
                return

    def _telefondakiler(self, adres, sifre):
        """Telefondaki bölümlerin anahtarları; okunamazsa None. Bir gönderim dizisi boyunca bir kez okunur."""
        with self.kilit:
            onbellek = self._telefon_listesi
        if onbellek and onbellek[1] == adres and time.monotonic() - onbellek[0] < vlc.ONBELLEK_SURE:
            return onbellek[2]
        adlar = vlc.telefondakiler(adres, sifre)
        anahtarlar = None if adlar is None else {k for k in map(vlc.bolum_anahtari, adlar) if k}
        with self.kilit:
            self._telefon_listesi = (time.monotonic(), adres, anahtarlar)
        return anahtarlar

    def _zaten_telefonda(self, dosya, durum):
        k = self.kutuphane.kayit_oku().get(self.kutuphane.anahtar(dosya) or "", {})
        if k.get("eski_gonderim"):
            mesaj = "iPhone'daki kopyası eski görünümde. Önce VLC'de o bölümü sil, sonra tekrar gönder."
        else:
            mesaj = "Zaten iPhone'da. Tekrar göndermek istersen önce VLC'de sil."
            self.kutuphane.kayit_guncelle({dosya: {"gonderildi": k.get("gonderildi") or time.time()}})
        with self.kilit:
            durum.update(durum="telefonda", yuzde=0, mesaj=mesaj)
        gunluk.info("zaten iPhone'da, gönderilmedi: %s", dosya)

    def _telefonu_bekle(self, adres, sifre, durum, iptal, sebep):
        """Telefon yeniden cevap verene kadar (en fazla TELEFON_BEKLEME sn) bekler.
        True: telefon geldi. Aksi halde kullanıcıya gösterilecek hata mesajı."""
        son = time.monotonic() + TELEFON_BEKLEME
        gunluk.info("iPhone'a ulaşılamıyor, bekleniyor: %s", sebep)
        while True:
            kalan = son - time.monotonic()
            if kalan <= 0:
                return f"iPhone'a {TELEFON_BEKLEME // 60} dakika boyunca ulaşılamadı. {sebep}"
            with self.kilit:
                durum.update(yuzde=0, telefon_bekleniyor=True,
                             mesaj="iPhone'a ulaşılamıyor. VLC'yi öne getir, Wi-Fi ile Paylaşım açık ve ekran açık "
                                   f"kalsın. Bekleniyor… ({int(kalan // 60)}:{int(kalan % 60):02d})")
            if iptal.wait(min(TELEFON_YOKLAMA, max(kalan, 0.01))):
                return "durduruldu"
            try:
                vlc.test(adres, sifre)
            except BaglantiHatasi as e:
                sebep = str(e)
                continue
            except AnindirHatasi as e:  # telefon geldi ama başka bir sorun var (şifre vb.)
                return str(e)
            finally:
                with self.kilit:
                    durum.pop("telefon_bekleniyor", None)
            with self.kilit:
                durum["mesaj"] = "iPhone yeniden bağlandı, devam ediliyor…"
            return True

    def _gonderimi_birak(self, durum, mesaj):
        """Telefon gelmedi: bu dosya ve sıradaki tüm dosyalar tek bir sebeple hata olur (her biri ayrıca beklemez)."""
        with self.kilit:
            durum.update(durum="hata", mesaj=mesaj)
            for g in self.gonderimler.values():
                if g["durum"] == "bekliyor":
                    g.update(durum="hata", mesaj="Gönderilmedi: iPhone'a ulaşılamadı.")
