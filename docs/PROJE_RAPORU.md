# FATURA+ Proje Raporu

**Kaan Özdemir — Kütahya Dumlupınar Üniversitesi — Yazılım Mühendisliği**  
Görsel Programlama dönem projesi, 26.12.2026.

## Problem ve hedef

Farklı abonelikler ve faturalar ayrı ayrı izlendiğinde vade kaçırmak ve aylık
yükümlülüğü yanlış hesaplamak kolaydır. FATURA+ faturaları, ödemeleri ve bütçeyi
yerel bir masaüstü uygulamasında birleştirir. Gerçek ödeme göndermez; kullanıcının
ödeme yaptığını kaydeder.

## Teknolojiler ve sorumluluklar

| Katman / sınıf | Görev |
|---|---|
| `Abonelik`, `Fatura` | Dataclass; giriş doğrulama, tutar, tarih ve ObjectId kuralları |
| `VeritabaniYoneticisi` | PyMongo bağlantısı, ping, koleksiyon şemaları, indeksler, yazma kilidi |
| `OdemeYoneticisi` | Abonelik/fatura CRUD, dönem üretimi, ödeme, hatırlatma, bütçe ve rapor sorguları |
| `MainWindow` | Qt Designer iskeleti, beş ekran, gezinme, günlük yenileme ve açılış bildirimi |
| Sayfa widget'ları | Formlar, tablolar, filtreler; veri işi `run_task` üzerinden yürütülür |
| `backup`, `integrity` | Onaylı geri yükleme, yedek bütünlüğü ve ilişki kontrolü |
| `reporting` | Türkçe PDF; CSV servis katmanındadır |
| `runtime` | Test edilmiş Qt sürümleri, yerel eklenti yolu ve native hata kaydı |

Mevcut proje sıfırdan kurulmadı. `app/ui/` ve Designer ana iskeleti korunup
genişletildi. İlişkisel SQL sorguları MongoDB sorgu/aggregation işlemleriyle değiştirildi.
Özel bir ORM veya gereksiz repository katmanı eklenmedi.

## İş akışı

```mermaid
flowchart TD
    A[baslat.bat] --> B[Sanal ortam ve MongoDB ping]
    B --> C[Qt sürüm ve eklenti kontrolü]
    C --> D[QApplication ve yükleniyor ekranı]
    D --> E[Arka planda MongoDB şeması ve onarım]
    E --> F[Dönem faturalarını tamamla]
    F --> G[Beş ekranı aç]
    G --> H[Kullanıcı işlemi]
    H --> I[Model doğrulama]
    I --> J[İşçi içinde servis işlemi]
    J --> K[Sonucu ana Qt iş parçacığına ilet]
    K --> G
```

```mermaid
flowchart TD
    A[Aktif abonelik] --> B[Ay veya yıllık yıldönümü ayı]
    B --> C[Başlangıç ve geçmişe borç eklememe kontrolü]
    C --> D{Silinen dönem var mı?}
    D -- Evet --> E[Atla]
    D -- Hayır --> F[Abonelik + dönem ile upsert]
    F --> G[Benzersiz indeks ikinci kaydı engeller]
    G --> H[Ödenmiş kayıt değişmez]
```

## Düzeltilen sorunlar

1. Ödeme günü değişikliğinde aynı ayın yeniden faturalandırılması dönem indeksiyle giderildi.
2. Ödenmiş tutar ve vade korunur; aynı dönem yeniden borçlandırılmaz.
3. Silinen dönemler tam tarihten bağımsız tutulur; tarih değişikliği bunları geri getirmez.
4. `İ/i`, `I/ı` dahil Türkçe normalleştirme ve kaçışlı regex araması eklendi.
5. Sıfıra yuvarlanan para ve kompakt tarih biçimleri reddedilir.
6. Bozuk/eski Python ortamları silinmeden saklanır; başlatıcı `.venv` kullanır.
7. PyQt5 5.15.12 ile üretilen native çökme kontrollü sürüm karşılaştırmasıyla
   izole edildi; 5.15.11 sabitlendi. Olay Günlüğü ve faulthandler kanıtları ayrı belgede.
8. Kapanmış pencerenin hatırlatma zamanlayıcısının çalışması durduruldu.

## Eklenen işlevler

Aylık/yıllık periyot, üç abonelik durumu, özel kategori, bütçe, %80/%100 uyarısı,
beşinci Ayarlar sayfası, aralık filtreli rapor, 6/12 aylık grafik, PDF, formül
başlangıcından korunan CSV, kalıcı hatırlatma tekrarı kontrolü, demo izolasyonu,
doğrulanan yedek ve açık onaylı geri yükleme uygulanmıştır.

Son geliştirmelerde Ayarlar'a ayrı 7/3/1 gün, ödeme günü ve geciken bildirim
tercihleri, son başarılı yedek tarihi; Ana Panel'e sonraki ödeme bilgisi eklendi.
Bütçe grafiği bütçe/yükümlülük/ödenen tutarı ayrı gösterir. Bağlantı göstergesi
ve yeniden bağlanma iş akışı gerçek sunucu kesintisiyle test edildi. Vade geçmişe
çekilmeden tutar/kategori değişikliğinin uygulanmadığı uç durum düzeltildi.

## Taşıma ve teslim durumu

MongoDB Community 9.0.8 zaten kurulu ve servis Running/Automatic idi; yeniden
kurulmadı. Mevcut `seyahat_db` dahil diğer veritabanları değiştirilmedi. Kaynak
SQLite önce yedeklendi; 2 abonelik, 3 fatura, 1 ödeme sayıları ve ilişkileri
doğrulanarak `fatura_abonelik_takip` içine aktarıldı. Kaynak dosya korunmuştur.

Ardından aktif 2 abonelik, 7 fatura, 1 ödeme ve demo verileri yedeklenerek ayrı
kimlik doğrulamalı `FaturaPlusMongoDB` servisine taşındı. Servis otomatik başlar;
NetworkService hesabıyla, localhost 27018'de çalışır. Her çalışma hesabı yalnız
kendi DB'sine yetkilidir. Eski ortak servis ve kaynak kopyalar korunmuştur.

Değişen mevcut dosyalar: `main.py`, `baslat.bat`, `ornek_veri.py`, `requirements.txt`,
`README.md`, `.vscode/launch.json`, `app/database.py`, `app/models.py`, `app/services.py`,
`app/ui/` sayfaları ve Designer dosyası, `tests/test_core.py`.

Yeni dosyalar: `kurulum.bat`, `.env.example`, `.gitignore`, `requirements.lock.txt`,
`app/runtime.py`, `backup.py`, `integrity.py`, `reporting.py`, `app/ui/tasks.py`,
`app/ui/settings.py`, `scripts/`, yeni MongoDB/Qt testleri ve `docs/` belgeleri.

## Sınırlar

Tek kullanıcılıdır. Standalone çok belgeli transaction içermez. Atomik ödeme
belgesi ve tekrar çalıştırılabilir onarım kullanılır; tam veritabanı geri yüklemesi
güç kesintisinde atomik değildir. Aktif servis ayrı kullanıcı/rollerle korunur;
eski kaynak kopyaların erişim koruması ayrıca değerlendirilmelidir.
Test edilen ortam dışındaki işletim sistemleri/sürümler için aynı
sonucun garantisi verilmez. Tam test sonuçları `TEST_RAPORU.md` içindedir.
