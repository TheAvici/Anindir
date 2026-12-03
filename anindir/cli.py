"""Komut satırı: python -m anindir "<bölüm linki>" [--sezon] [--bolumler 1-5,8] [--kalite 720] [--altyazi tr,en]"""

import argparse
import logging
import sys
from pathlib import Path

import requests

from . import __version__, ayarlar, bolum, ffmpeg, gunluk as gunluk_modulu
from .anizium import Anizium
from .hatalar import AnindirHatasi, IptalEdildi
from .yardimci import boyut_yaz, bolum_araligi_coz, link_coz

gunluk = logging.getLogger(__name__)


def konsol_bildir(olay, **v):
    if olay == "basladi":
        print(f"[indiriliyor] {v['etiket']}  ses: {v['ses']}  kalite: {v['kalite']}p")
    elif olay == "atlandi":
        print(f"[atlandı] {v['etiket']} zaten var: {v['dosya']}")
    elif olay == "uyari":
        print(f"\n    uyarı: {v['mesaj']}")
    elif olay == "video":
        if v.get("bitti"):
            print(f"\r    video: 100.0% {boyut_yaz(v['indirilen'])}" + " " * 30)
        else:
            yuzde = f"{v['indirilen'] * 100 / v['toplam']:5.1f}%" if v["toplam"] else ""
            print(f"\r    video: {yuzde} {boyut_yaz(v['indirilen'])} / {boyut_yaz(v['toplam'])}  {boyut_yaz(v['hiz'])}/s   ",
                  end="", flush=True)
    elif olay == "birlestiriliyor":
        print("    birleştiriliyor…")
    elif olay == "tamam":
        print(f"[tamam] {v['dosya']}")


def main(argv=None):
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass
    gunluk_modulu.kur()

    p = argparse.ArgumentParser(prog="python -m anindir", description="Anizium bölümlerini altyazılı MKV olarak indirir.")
    p.add_argument("linkler", nargs="*", help="Anizium bölüm linkleri (anizium.co/watch/...)")
    p.add_argument("--liste", help="Her satırında bir link olan metin dosyası")
    p.add_argument("--sezon", action="store_true", help="Linkteki sezonun tüm bölümlerini indir")
    p.add_argument("--bolumler", help="Sezondan sadece bu bölümler, örn. 1-5,8")
    p.add_argument("--kalite", type=int, help="En yüksek kalite (480/720/1080/1440/2160)")
    p.add_argument("--ses", help="Ses grubu: original (Japonca) veya dublaj grubu adı")
    p.add_argument("--altyazi", help="Altyazı dilleri, virgülle: tr,en")
    p.add_argument("--cikti", help="Çıktı klasörü")
    p.add_argument("--surum", action="version", version=f"Anindir {__version__}")
    a = p.parse_args(argv)

    try:
        cfg = ayarlar.oku()
        if a.kalite:
            cfg["kalite"] = a.kalite
        if a.ses:
            cfg["ses"] = a.ses
        if a.altyazi:
            cfg["altyazilar"] = [x.strip() for x in a.altyazi.split(",") if x.strip()]
        if a.cikti:
            cfg["cikti_klasoru"] = a.cikti
        secilen = bolum_araligi_coz(a.bolumler) if a.bolumler else None

        linkler = list(a.linkler)
        if a.liste:
            linkler += [s.strip() for s in Path(a.liste).read_text(encoding="utf-8-sig").splitlines()
                        if s.strip() and not s.lstrip().startswith("#")]
        if not linkler:
            p.print_help()
            return 1

        ffmpeg_yolu = ffmpeg.ffmpeg_bul()
        cikti = ayarlar.cikti_klasoru(cfg)
        hatalar = 0
        apiler = {}

        def hedefleri_bul(link):
            l = link_coz(link)
            kullanici = l["u"] or cfg["kullanici_id"]
            api = apiler.setdefault(kullanici, None) or Anizium(kullanici, l["plan"] or cfg["plan"])
            apiler[kullanici] = api
            bolum_no = l["bolum"] or (1 if l["sezon"] is not None else None)  # sadece sezon linki: ilk bölüm
            hedefler = [(l["sezon"], bolum_no)]
            if (a.sezon or secilen) and l["sezon"] is not None:
                veri = api.kaynak(l["id"], l["sezon"], bolum_no)
                sezon_bilgisi = next((s for s in veri.get("seasons") or [] if s.get("number") == l["sezon"]), None)
                bolumler = [e["number"] for e in (sezon_bilgisi or {}).get("episodes", [])]
                if secilen:
                    bolumler = [b for b in bolumler if b in secilen]
                hedefler = [(l["sezon"], b) for b in bolumler]
                print(f"{len(hedefler)} bölüm indirilecek.")
            return api, l["id"], hedefler

        for link in linkler:
            # Bir link ya da bölüm hata verirse diğerleri yine de insin.
            try:
                api, anime_id, hedefler = hedefleri_bul(link)
            except (AnindirHatasi, requests.RequestException) as e:
                hatalar += 1
                print(f"[hata] {link}: {e}")
                continue
            for sezon, bolum_no in hedefler:
                etiket = f"S{sezon}E{bolum_no}" if sezon is not None else "film"
                try:
                    bolum.bolum_indir(api, cfg, ffmpeg_yolu, anime_id, sezon, bolum_no, cikti, bildir=konsol_bildir)
                except IptalEdildi:
                    raise KeyboardInterrupt
                except AnindirHatasi as e:
                    hatalar += 1
                    print(f"\n[hata] {etiket}: {e}")
                except requests.RequestException as e:
                    hatalar += 1
                    print(f"\n[hata] {etiket}: bağlantı sorunu: {e}")
                except OSError as e:
                    hatalar += 1
                    print(f"\n[hata] {etiket}: dosya hatası: {e}")
                except Exception as e:  # beklenmeyen hata yalnızca bu bölümü etkilesin
                    hatalar += 1
                    gunluk.exception("beklenmeyen hata %s", etiket)
                    print(f"\n[hata] {etiket}: beklenmeyen hata: {e!r}")

        if hatalar:
            print(f"\n{hatalar} bölüm indirilemedi. Komutu tekrar çalıştırırsan kalanlar kaldığı yerden devam eder.")
            return 1
        print("\nBitti.")
        return 0
    except AnindirHatasi as e:
        print(f"[hata] {e}")
        return 1
    except KeyboardInterrupt:
        print("\nDurduruldu. Tekrar çalıştırırsan kaldığı yerden devam eder.")
        return 130
