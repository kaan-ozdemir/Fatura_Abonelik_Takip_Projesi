# FATURA+ — Fatura ve Abonelik Takip Sistemi

**Kaan Özdemir · Kütahya Dumlupınar Üniversitesi · Yazılım Mühendisliği**  
Görsel Programlama dönem projesi. Python, PyQt5, Qt Designer, MongoDB Community,
PyMongo ve Matplotlib ile geliştirilmiş tek kullanıcılı masaüstü uygulaması.

Amaç; aboneliklerden doğan faturaları, ödemeleri, vadeleri ve aylık bütçeyi aynı
yerden takip etmektir. Yerel MongoDB ile çalışırken internet gerekmez.

## Kurulum ve çalıştırma

Windows'ta `kurulum.bat` dosyasını çalıştırın. Betik uygun 64-bit Python'ı bulur,
bozuk `.venv` klasörünü silmeden saklar, sanal ortamı ve sabitlenmiş paketleri
kurar. Mevcut MongoDB kurulumu kaynak olarak korunur. FATURA+ için ayrı,
kimlik doğrulamalı `FaturaPlusMongoDB` servisi, localhost **27018** portunda
hazırlanır. Ortak servisin güvenlik ayarları değiştirilmez. Sunucu eksikse
doğrulanan resmî dağıtım kullanılır. Servis kaydı Windows yönetici onayı gerektirir.
Güvenlik politikaları değiştirilmez.

Python yoksa winget üzerinden Python 3.13 kurulumu denenir. Python ve winget'in
ikisi de yoksa uygulanabilir hata mesajı gösterilir. İlk paket kurulumu internet
ister; sonraki yerel kullanım istemez. MongoDB zaten servis olmadan kurulmuşsa
betik bu kurulumun üzerine yazmaz ve açık bir hata verir.

```powershell
.\kurulum.bat
.\baslat.bat
```

Kurulumun yalnızca kontrol edilmesi: `.\kurulum.bat --check-only`.
`baslat.bat` her zaman `.venv\Scripts\python.exe` kullanır; önce MongoDB ping
kontrolünü yapar. Bağlantı kurulamazsa uygulama yeniden deneme penceresi açar.
`python` komutunun PATH üzerinde olması zorunlu değildir.

`.env.example`, ilk kurulumda varsa mevcut `.env` korunarak kopyalanır:

```dotenv
MONGODB_URI=mongodb://127.0.0.1:27017/
MONGODB_DATABASE=fatura_abonelik_takip
```

Bu adres eski kurulumun aktarım kaynağıdır. Güvenli kurulum, uygulama ve demo
için farklı MongoDB kullanıcıları üretip `.env` dosyasını 27018 adresindeki
kimlik doğrulamalı bağlantılarla günceller. Parolalar terminale yazılmaz.
`.env` erişimi mevcut Windows kullanıcısı ve SYSTEM ile sınırlanır; yönetici
parolası yalnız Windows DPAPI ile şifrelenmiş yerel dosyada tutulur.
Normal çalışma hesabı sadece kendi veritabanında CRUD, indeks/şema ve geçici
geri yükleme koleksiyonları için yetkilidir; başka DB, kullanıcı yönetimi veya
`dropDatabase` yetkisi yoktur. Demo hesabı da yalnız demo DB'sine erişir.

Temiz klasör kabul testi için `.venv\Scripts\python.exe -m scripts.verify_clean_install`
komutu vardır. Resmî bağımsız Python ve yeni MongoDB/venv indirerek ana kurulumdan
ayrı çalışır. Bu test temiz Windows VM testi değildir. `kurulum.bat --portable --port PORT`
bu amaçla yeni, kullanıcı verisi içermeyen bir proje kopyasında kullanılabilir.

Atlas için kullanıcı tarafından sağlanan `mongodb+srv://...` adresi kullanılabilir.
Uzak bağlantılarda kimlik doğrulama ve TLS zorunludur. Yerel servis `127.0.0.1`
üzerinde tutulur; betik güvenlik duvarı kuralı veya internet portu açmaz.
Mevcut MongoDB kurulumunun güvenlik ayarlarını değiştirmez.

## Doğrulanan çalışma ortamı

26.12.2026 tarihinde Python **3.12.14 x64**, MongoDB **9.0.8**, PyQt5 **5.15.11**,
Qt **5.15.2**, SIP **12.20.2**, Matplotlib **3.11.2**, PyMongo **4.20.3** ile
çalıştırıldı. Tam sürümler `requirements.lock.txt` içindedir.

Bu bilgisayarda PyQt5 5.15.12 bağımsız `QApplication` denemesinde native çökme
üretti. Aynı Python, Qt ve SIP ile 5.15.11 başarılı oldu. Bu yüzden Qt paketleri
sabitlenmiştir; rastgele yükseltilmemelidir. Açılışta sürümler kontrol edilir,
Qt eklentileri uygulamanın kendi ortamından yüklenir. Ayrıntılar:
[Çökme incelemesi](docs/COKME_ANALIZI.md).

## Ekranlar ve özellikler

| Ekran | İşlev |
|---|---|
| Ana Panel | Aktif abonelik, aylık yükümlülük/ödeme/borç, yaklaşan/geciken adet, sonraki ödeme, bütçe yüzdesi ve uyarısı; faturaya çift tıklayarak erişim |
| Abonelikler | Ekleme, güncelleme, silme, duraklatma, iptal, yeniden etkinleştirme; aylık/yıllık periyot; Türkçe arama ve filtreler |
| Faturalar / Ödemeler | Manuel fatura, otomatik faturaları listeleme, ödeme/geri alma, silme, hızlı filtreler, seçili fatura ayrıntıları ve CSV |
| Raporlar | Vade aralığı, 6/12 ay eğilimi, kategori, ödenen/ödenmeyen; ayrı bütçe–yükümlülük–ödenen serileri; CSV/PDF |
| Ayarlar | Aylık bütçe, özel kategori, 7/3/1 gün ve ödeme günü hatırlatma seçimi, geciken uyarısı, son başarılı yedek tarihi, yedek ve açık onaylı geri yükleme |

Uzun sorgular ve dosya işlemleri `QThreadPool` içinde yapılır. Widget güncellemeleri
Qt ana iş parçacığına sinyal ile döner. Pencere kapanırken zamanlayıcılar durur;
işçiler bitmeden MongoClient kapatılmaz. Gün değişiminde faturalar ve panel yenilenir.
Üst bölümde bağlantı durumu gösterilir. Bağlantı 10 saniyede bir arka planda
denetlenir; **Yeniden bağlan** düğmesiyle bağlantı/onarım ve sayfa yenilemesi yapılır.
Başarısız bir ödeme/ekleme işlemi kullanıcı adına otomatik tekrar gönderilmez.

Faturalar ekranında **Bu ay**, **Gecikenler**, **Önümüzdeki 7 gün** düğmeleri vardır.
Bu ay bütün ödeme durumlarını kapsar; diğer iki düğme yalnız ödenmemiş faturaları
gösterir. Önümüzdeki 7 gün, bugün ve 7 gün sonrasındaki vade dahil hesaplanır.
Arama ve kategori seçimleri korunur; **Filtreleri temizle** bütün filtreleri kaldırır.
Bir satır seçildiğinde alt panelde tutar, kategori, vade/kalan gün, dönem, kaynak
abonelik, ödeme tarihi/tutarı ve açıklama görünür. Ödeme ve yenileme sonrası seçim
kimliğe göre korunur; filtre dışında kalan faturanın ayrıntıları temizlenir.

## Temel iş kuralları

- Para yalnızca **tam sayı kuruş** olarak saklanır; giriş dönüşümü Decimal kullanır.
  Sıfıra yuvarlanan, negatif, NaN, Infinity tutarlar reddedilir. Üst sınır 1.000.000 TL.
- Tarihler kesin `YYYY-MM-DD` biçimindedir. Ayın 29/30/31'i kısa aylarda son güne çekilir.
- Otomatik faturanın benzersiz anahtarı **abonelik ObjectId + YYYY-AA dönemidir**.
  Manuel faturalar bu indeksin dışında kalır.
- İlk abonelik kaydında önceki, mevcut ve sonraki ay penceresi üretilir; başlangıç
  tarihinden öncesi üretilmez. Uygulamanın açılmadığı bütün yıllar topluca doldurulmaz.
- Yıllık abonelik yalnızca başlangıç tarihinin **ayı** için üretilir. Ödeme günü o ayda
  uygulanır. Aynı üç aylık pencere kullanılır; tutar yıllık tutardır.
- Ödenmiş faturanın tutarı/vadesi korunur. Geçmiş vadeli faturalar düzenlemeyle
  değişmez. Gelecek ödenmemiş faturalar güncellenir; vade bugünden önceye çekilmez.
  Düzenleme, duraklatmadan dönüş ve iptalden dönüş geçmişte yeni borç üretmez.
- Duraklatma/iptalde gelecekteki ödenmemiş otomatik kayıtlar `voided` olarak saklanır
  ve görünmez. Yeniden etkinleştirme uygun gelecek kayıtları açabilir. Geçmiş ve
  ödenmiş kayıtlar korunur. Silinen abonelik soft delete ile kaynak ilişkisini korur.
- Silinen otomatik faturanın **dönemi** `deleted_periods` içine yazılır; gün değişikliği
  veya yeniden açılış o dönemi geri getirmez.
- Ödemenin asıl kaydı fatura içindeki atomik `payment` alanıdır. `payments` bunun
  onarılabilir projeksiyonudur. Standalone sunucuda transaction kullanılmaz.
  Süreli yazma kilidi, benzersiz indeksler ve açılış onarımı birlikte kullanılır.
- Bütçe kullanımı **toplam yükümlülük / limit**, kalan bütçe **limit − yükümlülük**;
  kalan borç **yükümlülük − ödenen** olarak ayrı hesaplanır. %80/%100 uyarıları vardır.
- Raporlar ödeme yapıldığı aya değil **vade aralığına** göredir; banka nakit akışı
  raporu değildir. Hatırlatma 0–30 gün seçilebilir; gecikenler de listelenir. Aynı
  gün aynı liste için açılış bildirimi tekrarlanmaz. Program kapalıyken bildirim yoktur.
- Ayarlar'daki 7/3/1 gün, ödeme günü ve geciken bildirim seçimleri açılış uyarılarını
  belirler. Panelin 0–30 günlük liste aralığı bu seçimlerden bağımsızdır.
- CSV UTF-8 BOM ve `;` kullanır; metin hücrelerindeki formül başlangıçları korunur.
  PDF Türkçe destekli DejaVu Sans ile oluşturulur.

## Eski SQLite verilerinin taşınması

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_sqlite
```

Kaynak `data/faturaplus.sqlite3` değiştirilmez/silinmez. Önce SQLite backup API ile
anlık yedeği alınır; hedef MongoDB de yedeklenir. Kategoriler, abonelikler, faturalar,
ödemeler, silinen dönemler ve hatırlatma ayarı taşınır. Eski ID'ler kararlı ObjectId'lere
eşlenir. Sayı ve ilişki doğrulaması `backups/migrasyon-*.json` raporuna yazılır.
Aynı kaynak yeniden işlendiğinde kayıtlar çoğalmaz. Taşınmış kaynak sonradan
değişirse otomatik tekrar aktarım durur. Mükerrer dönem gibi belirsiz kayıtlar
silinmez; aktarım öncesi raporlanır ve hedefe yazılmaz.

Mevcut yerel kaynakta **2 abonelik, 3 fatura, 1 ödeme** doğrulanarak taşındı.
Aktif uygulama SQLite kullanmaz; SQLite yalnızca bağımsız migrasyon ve test
fikstüründe bulunur.

## Demo / üniversite sunumu

```powershell
.\.venv\Scripts\python.exe ornek_veri.py
.\baslat.bat --demo
```

Demo yalnızca `fatura_abonelik_takip_demo` veritabanındadır. Netflix, Spotify,
YouTube Premium, Adobe, spor salonu, elektrik, su, doğalgaz, internet ve telefon
kayıtları ile en az altı aylık geçmiş içerir. Ödenen, bekleyen ve geciken kayıtlar
bulunur. Tekrar üretim veri çoğaltmaz. Yalnızca demoyu yedekleyip sıfırlamak için:
`.\.venv\Scripts\python.exe -m scripts.demo --reset`.

## Yedekleme / geri yükleme

Ayarlar ekranında tarihli, sıkıştırılmış Extended JSON yedeği alınabilir. ObjectId
ve veri tipleri korunur; SHA-256 bütünlük ve kayıt sayıları doğrulanır. Bağlantı URI'si
yedeğe yazılmaz. Bu yöntem için mongodump/mongorestore zorunlu değildir.

Geri yüklemede kullanıcı veritabanı adını yazarak açık onay verir. Farklı veritabanına
ait yedek reddedilir. Önce aynı DB'deki izole, geçici staging koleksiyonlarında indeks/şema/ilişki kontrolü
yapılır, mevcut hedef ayrıca yedeklenir. İşlem sırasında hata olursa geri dönüş
denenir. Standalone MongoDB'de güç kesintisine karşı tüm veritabanı düzeyinde
atomik geri yükleme garantisi yoktur; güvenlik yedeğiyle tekrar geri yüklenebilir.
Yedekler şifreli değildir; güvenilir, erişimi sınırlı bir klasörde saklanmalıdır.

## Mimari ve dosyalar

```text
app/models.py              Doğrulama, ObjectId, Türkçe normalleştirme, para
app/database.py            MongoClient, şemalar, indeksler, yazma kilidi
app/services.py            CRUD, dönem üretimi, ödeme, bütçe, rapor sorguları
app/backup.py              Yedek ve onaylı geri yükleme
app/integrity.py           Koleksiyon ilişkileri ve ödeme kontrolü
app/reporting.py           PDF raporu
app/runtime.py             Sabit Qt sürümleri, eklenti yolu, faulthandler
app/ui/                    Mevcut PyQt5 ekranları ve işçi altyapısı
app/ui/designer/            Qt Designer ana iskeleti (5 sayfa)
scripts/                   Kurulum, bağlantı, migrasyon, demo, native tanılama
tests/                     Çekirdek, gerçek MongoDB ve gerçek Qt testleri
docs/                      Tasarım, rapor, test ve sunum belgeleri
```

MongoDB tercihinin gerekçesi bu proje için doküman modelini, ObjectId ilişkilerini,
indeksleri ve atomik belge güncellemelerini uygulamaktır. SQLite bu ölçekte geçersiz
bir tercih değildir; MongoDB ayrıca servis kurulumu ve bütünlük yönetimi gerektirir.

## Testler ve güvenlik

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.diagnose_runtime --platform windows
.\baslat.bat --demo --smoke-test
```

Testler sadece benzersiz `fatura_test_*` veritabanları oluşturup siler. Gerçek
kullanıcı veritabanı test hedefi değildir. PyMongo ve yerel MongoDB zorunludur;
yalnız mock testleri kullanılmaz. Qt testleri gerçek event loop ve butonlarla
çalışır. Smoke modu beş ekranın görüntüsünü `test-results/` içine kaydeder.

NoSQL operatörleri kullanıcıdan sorgu olarak alınmaz. ObjectId/tutar/tarih/metin
kontrolleri ve kaçışlı regex kullanılır. Bağlantı hataları URI/parola göstermeyen
mesajlara çevrilir. `.env`, ortamlar, kullanıcı verileri, loglar ve yedekler
`.gitignore` kapsamındadır. Ayrıntılar ve ölçülen sonuçlar [test raporunda](docs/TEST_RAPORU.md).

## Belgeler ve sınırlar

- [Proje raporu](docs/PROJE_RAPORU.md)
- [Veritabanı tasarımı](docs/VERITABANI_TASARIMI.md)
- [Test raporu](docs/TEST_RAPORU.md)
- [Sunum rehberi](docs/SUNUM_REHBERI.md)
- [Native çökme analizi](docs/COKME_ANALIZI.md)
- [Son geliştirme teslimi](docs/SON_GELISTIRME_RAPORU.md)

Tek kullanıcılı yerel uygulamadır; arayüz kullanıcı girişi, banka entegrasyonu, kısmi
ödeme ve kapalıyken Windows bildirimi bulunmaz. Tablo sonuçları seçili filtreyle
belleğe alınır; büyük kurumsal veri için sayfalama gerekir. Yedek okuma sınırı
100 MB'dır. Aktif veritabanı MongoDB kullanıcı/rol denetimiyle korunur.
Eski SQLite ve ortak MongoDB kaynak kopyaları yedek olarak silinmeden korunur;
eski ortak sunucudaki kaynak kopyaya yeni servisin yetkilendirmesi uygulanmaz.
Kaynak ve yedek dosyalarının korunması ayrıca işletim sistemi erişim izinlerine bağlıdır.
