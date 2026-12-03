<div align="center">

<img src="anindir/web/simge.svg" width="88" alt="">

# Anindir

**Anizium bölümlerini Türkçe altyazıyla tek bir `.mkv` olarak indir, anime anime kütüphanede tut, tek tıkla iPhone'daki VLC'ye gönder.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![VLC](https://img.shields.io/badge/iPhone-VLC-FF8800?logo=vlcmediaplayer&logoColor=white)
![Testler](https://img.shields.io/badge/testler-253%20ge%C3%A7iyor-22c55e)

<img src="docs/indir.png" width="860" alt="Bölüm seçme ekranı">

</div>

> [!IMPORTANT]
> Anindir yalnızca **aktif bir Anizium üyeliğiyle**, kendi izlemen için çevrimdışı kopya almak içindir. İndirdiğin dosyaları paylaşma. Anizium ile bir bağlantısı yoktur; site değişirse çalışmayı bırakabilir.

## Neden?

Anizium'un iPhone'da indirme özelliği yok. IDM gibi araçlar videoyu yakalıyor ama altyazı ayrı geldiği için işe yaramıyor. Anindir videoyu ve altyazıyı alır, **yeniden kodlamadan** tek bir MKV'de birleştirir. Dosya iPhone'daki VLC'de altyazısıyla açılır.

## Özellikler

- **Link yapıştır, bölüm seç, indir.** Bölüm adlarını görürsün. Tıklayarak, sürükleyerek, Shift ile ya da `1-12, 15` gibi bir aralıkla seçebilirsin.
- **Kalite, ses ve altyazı seçimi:** 480p'den 4K'ya kadar, Japonca ya da dublaj, Türkçe ya da İngilizce.
- **Anizium gibi altyazı:** oynatıcıdakiyle aynı boyut ve yumuşak gölge. İstersen büyük, kalın ya da kutulu yapabilirsin.
- **İntro ve ending işaretleri:** VLC'de ••• → *Bölümler* menüsünden introyu tek dokunuşla atlarsın.
- **Kütüphane:** bölümler anime anime listelenir. Arama, sıralama, disk doluluğu ve Geri Dönüşüm Kutusu'na silme var.
- **iPhone'a gönderme:** kablosuz, VLC'nin Wi-Fi paylaşımıyla. Telefonda bölümler adlarıyla görünür. Telefonda zaten olan bölüm ikinci kez gönderilmez. Telefon uykuya geçerse gönderim bekler ve kaldığı yerden sürer.
- **Sağlam indirme:** bağlantı koparsa kaldığı yerden devam eder. Uygulama kapanınca kuyruk kaybolmaz. Aynı anda 1-4 bölüm iner.
- **Kaldığın yerden devam:** açılış ekranında son izlediğin animenin sıradaki bölümü hazır gelir.

## Ekran görüntüleri

| İndirme | Kütüphane |
|---|---|
| <img src="docs/indiriliyor.png" alt="İnen bölümler"> | <img src="docs/kutuphane.png" alt="Kütüphane, iPhone'a gönderilenler işaretli"> |
| **Ayarlar** | **iPhone'a bağlanma** |
| <img src="docs/ayarlar.png" alt="Altyazı görünümü ayarları"> | <img src="docs/iphone.png" alt="VLC Wi-Fi paylaşımına bağlanma"> |

### Altyazı: önce ve şimdi

<img src="docs/altyazi.png" alt="Solda eski büyük kutulu altyazı, sağda Anizium'daki gibi ince gölgeli altyazı">

Solda eski görünüm, sağda Anizium oynatıcısındaki görünüm (Verdana, yumuşak gölge). Eski indirdiğin bölümleri **yeniden indirmeden** yeni görünüme çevirebilirsin: Kütüphane'deki *Yeni görünüme çevir* düğmesi yalnızca altyazıyı değiştirir.

## Kurulum

1. [Python 3.10+](https://www.python.org/downloads/) ve ffmpeg kur:
   ```bash
   winget install Gyan.FFmpeg
   ```
2. Projeyi indir ve bağımlılığı kur:
   ```bash
   git clone https://github.com/TheAvici/Anindir.git
   cd Anindir
   pip install requests
   ```
3. Çalıştır. Tarayıcında Anindir açılır:
   ```bash
   python baslat.py
   ```
4. iPhone'a App Store'dan **VLC** kur.

Tek dosyalık `Anindir.exe` istersen `paketle.bat`'ı çalıştır. Önce testleri çalıştırır, sonra exe'yi `dagitim\` klasörüne üretir.

## Kullanım

1. Anizium'da bir bölüm aç ve adres çubuğundaki linki kopyala.
2. Anindir'de linki kutuya ya da sayfanın herhangi bir yerine **Ctrl+V** ile yapıştır. İlk seferde linkteki `&u=` numaran kaydedilir.
3. Bölümleri seçip **İndir**'e bas.
4. **İndirilenler** sekmesinde bölümleri seç ve **iPhone'a gönder**'e bas.

### iPhone'a gönderme

1. iPhone'da VLC → **Ağ** → **Wi-Fi ile Paylaşım**'ı aç.
2. Anindir'de sağ üstteki **iPhone'u bağla**'ya bas ve VLC'nin gösterdiği adresi yaz (ör. `192.168.1.23`; sonunda `:8888` gibi bir numara varsa o da).
3. Telefon ve bilgisayar aynı Wi-Fi'da olmalı. Gönderim bitene kadar VLC açık, ekran açık kalsın.

Kablo ile de olur: Windows'ta **Apple Devices** → iPhone → **Dosyalar** → **VLC** → dosyaları ekle.

### Komut satırı

```bash
python -m anindir "https://anizium.co/watch/641671244?season=1&episode=63"
python -m anindir "<link>" --sezon --bolumler 1-10 --kalite 720 --altyazi tr,en
```

## Sorun giderme

| Durum | Çözüm |
|---|---|
| "ffmpeg bulunamadı" | `winget install Gyan.FFmpeg` çalıştır ya da `ffmpeg.exe`'yi Anindir'in yanına koy. |
| "Anizium … reddetti" / "üyelik" | Üyeliğinin aktif olduğundan emin ol. Anizium'da bir bölüm açıp linki yeniden yapıştır. |
| "telefon cevap vermedi" | VLC'yi öne getir, ekranı açık tut, aynı Wi-Fi'da olduğundan emin ol. Gönderim 10 dakika telefonu bekler. |
| "bağlantıyı reddetti" | VLC'de Wi-Fi ile Paylaşım kapalı ya da port eksik. Adresi `:numara` dahil aynen yaz. |
| "Zaten iPhone'da" | VLC aynı dosyanın üstüne yazmaz. Yeniden göndermek için önce VLC'de o bölümü sil. |
| "VLC şifresi yanlış / engelledi" | Doğru VLC şifresini yaz. 5 yanlış denemeden sonra VLC'yi tamamen kapatıp yeniden aç. |
| Windows exe'yi engelliyor | Akıllı Uygulama Denetimi imzasız exe'leri engelleyebilir. `python baslat.py` ile çalıştır. |
| Başka bir sorun | Ayarlar → Gelişmiş → **Günlük dosyası** (`anindir.log`) ayrıntıyı gösterir. |

## Geliştirme

```
anindir/            uygulama paketi
  anizium.py        Anizium istemcisi (oynatıcı ayarları, bölüm kaynağı, altyazı)
  indirici.py       kaldığı yerden devam eden, kendiliğinden yeniden deneyen indirici
  altyazi.py        JSON altyazı → ASS (Anizium görünümü), eski ASS'i yeniden stillendirme
  ffmpeg.py         video + altyazı + bölüm işaretleri → MKV (yeniden kodlamadan)
  bolum.py          bir bölümü uçtan uca indirme, intro/ending işaretleri
  kutuphane.py      kütüphane taraması, kayıt, Geri Dönüşüm Kutusu'na silme
  vlc.py            iPhone'daki VLC'ye gönderme, telefondakileri okuma
  motor.py          kuyruk, paralel indirme, gönderim sırası, kalıcılık
  sunucu.py         yerel arayüz sunucusu (127.0.0.1:47820, yalnızca bu bilgisayar)
  web/              arayüz (HTML/CSS/JS, kütüphanesiz)
tests/              pytest takımı + sahte Anizium ve VLC sunucuları
paketleme/          exe simgesi, sürüm bilgisi, README ekran görüntüleri betiği
```

- Testler gerçek Anizium'a ya da telefona bağlanmaz, sahte sunucular kullanır:
  ```bash
  pip install pytest
  python -m pytest
  ```
- Üyelik olmadan arayüzü denemek için `python tests/sahte_calistir.py` çalıştır, sonra çıktıdaki ortam değişkenleriyle `python baslat.py` başlat.
- Ayarlar `config.json`'da, kuyruk `kuyruk.json`'da, kütüphane kaydı `indirilenler/.anindir-kayit.json`'da tutulur. Bu dosyalar git'e eklenmez.

Değişiklikler için [CHANGELOG.md](CHANGELOG.md).
