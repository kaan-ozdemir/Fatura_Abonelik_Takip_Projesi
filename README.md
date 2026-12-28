# FATURA+ – Fatura ve Abonelik Takip Sistemi

FATURA+, faturaları ve abonelikleri tek yerden takip etmek için geliştirdiğim bir masaüstü uygulamasıdır. Görsel Programlama dersi dönem projesi olarak Python ve PyQt5 ile hazırlanmıştır.

## Projenin amacı

Elektrik, su, internet ve dijital platform aboneliklerinin ödeme tarihlerini takip etmek bazen zor olabiliyor. Bu projede faturaları listelemeyi, yapılan ödemeleri kaydetmeyi ve aylık giderleri görmeyi kolaylaştırmayı amaçladım.

## Kullanılan teknolojiler

| Teknoloji | Kullanım amacı |
|---|---|
| Python | Uygulamanın geliştirilmesi |
| PyQt5 ve Qt Designer | Masaüstü arayüzü ve ekran tasarımı |
| MongoDB Community ve PyMongo | Verilerin saklanması ve veritabanı işlemleri |
| Matplotlib | Rapor ekranındaki grafikler |
| python-dotenv | Yerel bağlantı ayarlarının okunması |

## Uygulamanın özellikleri

| Ekran | Yapılabilen işlemler |
|---|---|
| Ana Panel | Aylık toplam, ödenen tutar, kalan borç, yaklaşan ve geciken faturalar ile bütçe durumunu görme |
| Abonelikler | Aylık veya yıllık abonelik ekleme, düzenleme, silme, duraklatma ve yeniden etkinleştirme |
| Faturalar / Ödemeler | Manuel ve abonelikten oluşan faturaları takip etme; arama, filtreleme, ayrıntı görüntüleme, ödeme kaydetme ve geri alma |
| Raporlar | Tarih aralığına göre özet ve grafikleri inceleme, CSV ve PDF çıktısı alma |
| Ayarlar | Kategori, aylık bütçe ve hatırlatma tercihlerini düzenleme; yedek alma ve geri yükleme |

Uygulama tek kullanıcılıdır. Ödeme kaydı kullanıcı tarafından girilir; gerçek banka işlemi yapılmaz. Hatırlatmalar uygulama içinde gösterilir, program kapalıyken bildirim gönderilmez.

## MongoDB koleksiyonları ve kısa açıklamaları

| Koleksiyon | Açıklama |
|---|---|
| `categories` | Fatura ve abonelik kategorileri |
| `subscriptions` | Abonelik bilgileri, tutarları ve ödeme dönemleri |
| `invoices` | Manuel veya abonelikten oluşan faturalar ve ödeme durumu |
| `payments` | Faturalara ait ödeme kayıtları |
| `deleted_periods` | Silinen otomatik faturaların aynı dönem için yeniden oluşmasını önleyen kayıtlar |
| `settings` | Bütçe, hatırlatma ve diğer uygulama ayarları |

Alanlar ve ilişkiler [veritabanı tasarımı belgesinde](docs/VERITABANI_TASARIMI.md) açıklanmıştır.

## Kurulum ve çalıştırma

Windows için hazırlanmıştır. Kurulum betiği 64-bit Python 3.12–3.14 aralığını kabul eder; Python 3.13 önerilir. İlk kurulumda paketleri indirmek için internet gerekir. MongoDB servisinin kurulması veya kaydı sırasında Windows yönetici onayı istenebilir.

Proje klasöründe PowerShell açıp şu komutları çalıştırın:

```powershell
.\kurulum.bat
.\baslat.bat
```

Kurulum betiği `.venv` sanal ortamını ve gerekli paketleri hazırlar, MongoDB bağlantısını kontrol eder. Yerel kurulumda FATURA+ için ayrı `FaturaPlusMongoDB` servisi varsayılan olarak `127.0.0.1:27018` adresinde hazırlanır. Bağlantı bilgileri `.env` dosyasında tutulur; bu dosya repoya eklenmez. Paket sürümleri `requirements.lock.txt` dosyasındadır.

Sonraki açılışlarda yalnızca `baslat.bat` yeterlidir. Yerel MongoDB ile kullanımda internet gerekmez. Bağlantı sorunu yaşanırsa MongoDB servisinin çalıştığını kontrol edin. Kurulumu değiştirmeden kontrol etmek için:

```powershell
.\kurulum.bat --check-only
```

Sunum için örnek verileri hazırlayıp demo modunu açabilirsiniz:

```powershell
.\.venv\Scripts\python.exe ornek_veri.py
.\baslat.bat --demo
```

Demo, gerçek kayıtlardan ayrı olan `fatura_abonelik_takip_demo` veritabanını kullanır. Proje raporu ve veritabanı tasarımı için [dokümantasyon dizinine](docs/README.md) bakabilirsiniz.

## Uygulama ekran görüntüleri

Mevcut demo verileriyle alınmış ekran görüntüleridir; görünen tutar ve tarihler örnektir.

**Ana Panel**

![Ana Panel: aylık özet, bütçe ve yaklaşan ödemeler](docs/images/ana-panel.png)

**Faturalar / Ödemeler**

![Faturalar: arama, filtreleme ve ödeme işlemleri](docs/images/faturalar.png)

**Raporlar**

![Raporlar: aylık gider ve kategori grafikleri](docs/images/raporlar.png)

## Geliştirici bilgileri

- Kaan Özdemir
- Kütahya Dumlupınar Üniversitesi
- Yazılım Mühendisliği – 2. sınıf
- Görsel Programlama dönem projesi
