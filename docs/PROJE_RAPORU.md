# FATURA+ Proje Raporu

Kaan Özdemir · Kütahya Dumlupınar Üniversitesi · Yazılım Mühendisliği, 2. sınıf

Görsel Programlama dönem projesi.

## Amaç ve kapsam

FATURA+, farklı fatura ve aboneliklerin ödeme tarihlerini ve aylık toplamlarını takip etmek için geliştirilmiştir. Kullanıcı aboneliklerini kaydeder, faturalarını görüntüler ve yaptığı ödemeleri işaretler. Ana Panel ve Raporlar ekranlarından giderlerini inceleyebilir.

Uygulama Python ve PyQt5 ile geliştirilmiştir. Ana pencere tasarımında Qt Designer, verilerin saklanmasında MongoDB ve PyMongo, grafiklerde Matplotlib kullanılmıştır. Güncel uygulama MongoDB ile çalışır; SQLite yalnızca eski verilerin aktarılması için kullanılan araçlarda yer alır.

## Kodun temel yapısı

| Dosya veya sınıf | Görevi |
|---|---|
| `app/models.py` — `Abonelik`, `Fatura` | Abonelik ve fatura bilgilerini temsil eder; tutar ve tarih gibi girişleri kontrol eder. |
| `app/database.py` — `VeritabaniYoneticisi` | MongoDB bağlantısını, koleksiyonları ve indeksleri yönetir. |
| `app/services.py` — `OdemeYoneticisi` | Abonelik, fatura, ödeme, bütçe ve rapor işlemlerini yürütür. |
| `app/ui/` — `MainWindow` ve sayfalar | Designer'dan yüklenen bileşenlere veri aktarır ve kullanıcı işlemlerini yönetir. |
| `app/ui/designer/main_window.ui` | Ana pencere, beş ekranın yerleşimi, tablolar, düğmeler ve stillerdir. |
| `app/ui/designer/abonelik_dialog.ui`, `fatura_dialog.ui` | Abonelik ve fatura giriş formlarıdır. |
| `app/ui/forms.py` | Ana tasarımdaki sayfaları ve giriş formlarını ilgili Python sınıflarına yükler. |
| `app/backup.py`, `app/reporting.py` | Yedekleme, geri yükleme ve PDF çıktısını hazırlar. |

Arayüzdeki bir düğmeye basıldığında ilgili işlem signal-slot bağlantısıyla başlatılır. Veritabanı ve uzun dosya işlemleri `QThreadPool` üzerinden yürütülür; sonuçlar ana iş parçacığında arayüze yansıtılır.

Qt Designer'da `main_window.ui` açıldığında Ana Panel tasarımı görünür. Diğer ekranları incelemek için Object Inspector içindeki `pageStack` seçilip sağ üstteki sayfa okları veya `currentIndex` özelliği kullanılır (0–4). `Ctrl+R` tasarım önizlemesini açar. Veritabanı kayıtları ve grafikler uygulama çalıştırıldığında doldurulur. Düzenleme sırasında kodun kullandığı `objectName` kimlikleri korunmalıdır.

## Örnek kullanım akışı

1. Kullanıcı ad, kategori, tutar, başlangıç tarihi ve ödeme günü girerek bir abonelik ekler.
2. Uygulama aboneliğin uygun dönem faturalarını oluşturur.
3. Kullanıcı Faturalar / Ödemeler ekranında kayıtları arayıp filtreler ve ödediği faturayı işaretler.
4. Ana Panel'deki borç ve ödeme toplamları güncellenir. Raporlar ekranında dönem ve kategori dağılımı görüntülenir.

Aynı abonelik için aynı dönemde ikinci bir otomatik fatura oluşturulması benzersiz indeksle engellenir. Tutarlar küsurat hatasını önlemek için tam sayı kuruş olarak saklanır. Ödenmiş faturaların geçmiş bilgileri korunur.

## Kapsamın sınırları

Tek kullanıcılı bir masaüstü uygulamasıdır; arayüzde kullanıcı girişi bulunmaz. Gerçek banka işlemi yapılmaz ve program kapalıyken bildirim gönderilmez. Sunum için gerçek verilerden ayrı bir demo veritabanı kullanılır.

Kurulum ve ekran özellikleri [ana README'de](../README.md), koleksiyon ilişkileri [veritabanı tasarımında](VERITABANI_TASARIMI.md) yer alır.
