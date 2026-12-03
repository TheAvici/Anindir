# Değişiklikler

## 2.1.0 — 2026-12-03

### Yeni
- **Anizium gibi altyazı:** Verdana, normal kalınlık, yumuşak gölge, Anizium'un telefondaki boyutu. Yeni **Kalın** seçeneği var, kutulu görünüm Anizium'un kutusuna benzetildi.
- **Eski bölümleri yeni görünüme çevirme:** Kütüphane'de *Yeni görünüme çevir*. Yalnızca altyazı değişir, video yeniden indirilmez, dosya tarihi korunur.
- **İntro/ending işaretleri:** Anizium'un "introyu atla" zamanları MKV bölümleri olarak yazılıyor. VLC'de ••• → Bölümler.
- **Telefonda bölüm adları:** iPhone'a giden dosyanın adında bölüm adı var (VLC başlığı dosya adından alır). 100'den fazla bölümlü sezonlarda numara 3 haneli yazılıyor.
- **Telefonda zaten olan bölüm ikinci kez gönderilmiyor.** VLC aynı adlı dosyanın üstüne yazmayıp "-1" kopyası açıyordu.
- **Telefon uykuya geçerse gönderim bekliyor** (10 dakikaya kadar) ve telefon gelince kaldığı yerden sürüyor. Her dosya ayrı ayrı hataya düşmüyor.
- Silinen bölümler unutulmuyor: "Kaldığın yerden devam" ve "İndirilmeyenler" onları izlenmiş sayıyor.
- Yarım kalmış indirmeler görünüyor ve tek tıkla temizlenebiliyor. Listeden kaldırılan işin yarım dosyası da siliniyor.
- Sezon bitince "Devam" sonraki sezona geçiyor.
- Ses parçası adı (ör. "Japonca") MKV'ye yazılıyor.

### Düzeltildi
- Otomatik tekrar beklenirken "Gönderimi durdur" gönderimi durdurmuyordu.
- iPhone göstergesi yalnızca açılışta kontrol ediliyordu. Artık gönderim sonuçlarıyla güncelleniyor.
- Gönderimin bir kısmı başarısız olsa da "hepsi gönderildi" bildirimi çıkıyordu.
- Aramada görünmeyen seçili bölümler de siliniyor ya da gönderiliyordu.

## 2.0.1 — 2026-10-19

### Düzeltildi
- **iPhone'a bağlanılamıyordu.** VLC'nin sayfasında "VLC" yazısı yalnızca telefondaki dosya listesinin altında geçiyor. Birkaç bölüm gönderilince bu yazı kontrolün okuduğu ilk 4000 baytın dışına kayıyor, doğru adrese de "VLC bulunamadı" deniyordu. VLC artık sayfanın başında hep bulunan işaretlerden (`upload.json`) tanınıyor. 2000 dosyalık kütüphaneyle test edildi.
- Ön kontrol her dosyadan önce telefondaki bütün kütüphaneyi listeleyen sayfayı çekiyordu. Artık birkaç dakikada bir çekiliyor.
- Farklı ağ ipucu, bilgisayar Mobil Erişim Noktası yayınlarken yanlış adresi gösteriyordu.

### İyileştirildi
- Bağlantı hataları ayrı ayrı ve ne yapılacağıyla söyleniyor:
  - Adres çözülemedi
  - Bağlantı reddedildi (paylaşım kapalı ya da port eksik)
  - Telefon cevap vermedi (ekran kilidi, farklı ağ, VPN, misafir ağı, adres değişmiş)
  - Ağa ulaşılamıyor
  - Bağlantı koptu
  - Mobil Erişim Noktası açık ama telefon bağlı değil
- VLC şifresi: yanlış şifrede kalan deneme hakkı, 5 yanlıştan sonraki engelleme ve ne yapılacağı gösteriliyor. VLC yeniden açılınca yetki kendiliğinden tazeleniyor.
- Telefonun Wi-Fi'ı uykudan geç uyanırsa bağlantı bir kez daha deneniyor.
- Adres yazımı esnek: boşluklar, `https://`, sondaki `/` ve Türkçe klavyedeki `192,168,1,5` yazımı kabul ediliyor.
- Açılıştaki otomatik iPhone kontrolü başarısız olursa gerçek sebep gösteriliyor.
- Bu bilgisayarda Akıllı Uygulama Denetimi imzasız exe'yi engellediği için ana açılış yolu `Anindir` kısayolu oldu (imzalı Python ile çalışır). Exe başka bilgisayarlar için `dagitim\` klasöründe.
- 41 yeni bağlantı testi eklendi. Sahte VLC, gerçek VLC'nin sayfasını, şifre/engelleme akışını ve yönlendirmelerini taklit ediyor.

## 2.0.0 — 2026-10-19

### Yeni
- Kutucuklarda **bölüm adları** ("Adlarıyla / Kompakt" görünümü). Ad ve numara kütüphanede de görünüyor.
- **Kaldığın yerden devam et**: açılış ekranında son animeler. Tıklayınca bir sonraki bölüm seçili açılıyor.
- **Kalıcı kuyruk**: uygulama kapanınca ya da çökünce inenler bir sonraki açılışta kaldığı yerden devam ediyor.
- **Tümünü duraklat / devam ettir / hatalıları tekrar dene**, iş başına kalan süre, sekme başlığında yüzde.
- **Kütüphanede silme** (Geri Dönüşüm Kutusu'na, ne kadar yer açılacağını söyleyen onayla), arama, sıralama, disk doluluk çubuğu, "Gönderilmeyenler" seçimi.
- iPhone'a gönderimi **durdurma**. Bağlantı koparsa gönderim bir kez kendiliğinden tekrarlanıyor. Göndermeden önce şifre ve bağlantı ön kontrolü yapılıyor.
- **Masaüstü bildirimi**: indirme ya da gönderim bitince.
- Linki sayfanın her yerine **Ctrl+V** ile yapıştırma, **sürükle-bırak**, klavye kısayolları (Ctrl+A, Esc, 1/2).
- İndirme ya da gönderim sürerken **bilgisayarın uykuya geçmesi engelleniyor**.
- **Günlük dosyası** (`anindir.log`). Ayarlar'dan açılabiliyor.
- Exe konsol penceresiz açılıyor, simgesi ve sürüm bilgisi var. Uzun süre kullanılmazsa kendiliğinden kapanıyor. Engellenirse `Anindir (yedek)` kısayolu kullanılabiliyor.

### Sağlamlık
- Bağlantı koparsa video **kendiliğinden kaldığı yerden** devam ediyor (5 deneme). Geçici sunucu hatalarında Anizium istekleri tekrar deneniyor. Süresi dolan token yenileniyor.
- Yarım dosya diske tamponsuz yazılıyor: kapanma ya da çökmede inen kısım kaybolmuyor.
- Disk yeri indirme başlamadan kontrol ediliyor.
- Yavaş bağlantıda da ilerleme anında görünüyor, duraklatma hemen tepki veriyor.
- Kalite ya da ses değişince yarım dosyalar birbirine karışmıyor. Sunucunun "devam" cevabı doğrulanıyor, bitişte boyut kontrol ediliyor.
- Her HTTP hatası için ne yapılacağını söyleyen Türkçe mesaj veriliyor (üyelik, bulunamadı, çok istek, sunucu hatası…).
- Bozuk ya da elle düzenlenmiş `config.json`, `kuyruk.json` ve kayıt dosyası uygulamayı çökertmiyor.
- Aynı anda iki Anindir açılamıyor. İkinci açılış mevcut olanı gösteriyor.
- Uzun anime adları Windows yol sınırına takılmıyor. Yasak adlar (CON, NUL…) güvenli hâle getiriliyor.
- VLC'nin erken reddi (şifre vb.) "bağlantı koptu" yerine gerçek sebebiyle gösteriliyor.
- Yerel sunucu yalnızca bu bilgisayardan erişilebiliyor (Host kontrolü, özel başlık, çerçeveleme yasağı). Klasör açma ve silme yalnızca indirme klasöründeki dosyalarla sınırlı.

### Yapı
- Tek dosyalık kod, modüllere ayrılmış bir pakete (`anindir/`) dönüştürüldü. Arayüz HTML/CSS/JS olarak ayrıldı.
- Sahte Anizium ve VLC sunucularıyla çalışan **160 testlik** pytest takımı eklendi. `paketle.bat` önce testleri çalıştırıyor.

## 1.x — 2026-10-18
- İlk sürüm: link yapıştırıp bölüm seçme, altyazılı MKV indirme, kuyruk, iPhone'a gönderme, altyazı stilleri.
