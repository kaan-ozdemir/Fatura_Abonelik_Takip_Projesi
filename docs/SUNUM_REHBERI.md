# 5–10 Dakikalık Sunum Rehberi

**Kaan Özdemir — Kütahya Dumlupınar Üniversitesi, Yazılım Mühendisliği**

## Sunumdan önce

1. `kurulum.bat --check-only` ile servis/bağlantıyı doğrulayın.
2. `.venv\Scripts\python.exe ornek_veri.py` ile demo kayıtlarını hazırlayın.
3. `baslat.bat --demo` ile açın; başlıkta SUNUM MODU yazdığını kontrol edin.
4. İnternet kapalıyken aynı yerel bağlantıyla açıldığını gösterin. MongoDB servisini
   durdurmayın; aynı bilgisayarda başka projeler de bu servisi kullanabilir.
5. Sunum için gerçek kullanıcı verisini sıfırlamayın. Gerekirse yalnızca
   `python -m scripts.demo --reset` komutunu **sanal ortam yorumlayıcısıyla** kullanın.

## Ekran sırası

| Süre | Anlatım ve gösterim |
|---|---|
| 0:00–1:00 | Problem: farklı aboneliklerin vade ve toplamlarını takip etmek. Yerel ve tek kullanıcılı çözüm. |
| 1:00–2:00 | Ana Panel: aktif abonelik, borç/ödeme farkı, yaklaşan/geciken kayıt, sonraki ödeme ve bütçe uyarısı. Üstte bağlantı durumunu gösterin. |
| 2:00–3:30 | Abonelikler: yeni abonelik ekleyin; aylık/yıllık ve üç durumu açıklayın. Ödeme gününü değiştirip aynı ayın çoğalmadığını gösterin. |
| 3:30–5:00 | Faturalar: Türkçe `internet` araması, durum filtresi, ödeme/geri alma, silmede onay. |
| 5:00–6:30 | Raporlar: tarih aralığı, 6/12 ay, kategori, ödenen/ödenmeyen, ayrı bütçe–yükümlülük–ödenen serileri. CSV/PDF çıktısı alın. |
| 6:30–7:30 | Ayarlar: özel kategori, bütçe ve 7/3/1 gün/ödeme günü bildirimleri. Yedek alın, son yedek tarihini gösterin. Açık onaylı geri yüklemeyi açıklayın. |
| 7:30–9:00 | Kod/mimari: model → servis → PyMongo; Qt işçisi ve ana iş parçacığı ayrımı. Dönem indeksi ve test sonuçları. |
| 9:00–10:00 | Sınırlar ve sorular: gerçek banka işlemi yok; kapalıyken bildirim yok; standalone işlem stratejisi. |

## Beklenen teknik sorular

**MongoDB neden seçildi?**  
Proje kapsamındaki doküman modelleme, ObjectId ilişkileri, unique indeks ve
aggregation kullanımını öğrenmek için. Bu ölçekte SQLite da uygun olabilir;
MongoDB'nin servis ve bütünlük maliyetini açıkça kabul ediyoruz.

**Aynı fatura nasıl engelleniyor?**  
`subscription_id + period` birleşik unique indeksi ve `setOnInsert` upsert ile.
Tam vade tarihi kimlik değildir; ödeme günü değişince yeni ay borcu oluşmaz.

**Neden para float değil?**  
Küsurat hatalarını önlemek için kuruş tam sayısı. Girişte Decimal ve açık
yuvarlama kullanılır. `0.001` sıfıra yuvarlandığı için reddedilir.

**MongoDB'de foreign key yoksa ilişkiler?**  
Servis kimlikleri kontrol eder, abonelik geçmişi soft delete ile korunur,
şema/indeksler ek savunmadır. Migrasyon/yedek ilişki kontrolü ayrıca yapılır.

**Uygulama başka veritabanına erişebilir mi?**  
Aktif kurulum ayrı, kimlik doğrulamalı MongoDB servisidir. Uygulama ve demo
kullanıcıları yalnız kendi DB'lerine yetkilidir. Başka DB erişimi, kullanıcı
oluşturma ve dropDatabase negatif entegrasyon testlerinde reddedilmiştir.

**Bağlantı kesilirse ne olur?**  
Gösterge bağlantının kesildiğini bildirir; sorgular arka planda olduğundan GUI
yanıt vermeye devam eder. Yeniden bağlan düğmesi bağlantıyı sınar, yarım kalan
projeksiyonları onarır ve ekranları yeniler. Ödeme/ekleme otomatik tekrar gönderilmez.

**Standalone üzerinde ödeme atomik mi?**  
Ödeme, fatura içindeki tek bir atomik alandır. Ayrı `payments` koleksiyonu
onarılabilir projeksiyondur. Çok koleksiyonlu ACID transaction kullandığımızı
söylemiyoruz. Açılış onarımı ve süreli yazma kilidi vardır.

**Arayüz neden donmuyor?**  
Sorgular ve uzun dosya işleri QThreadPool içinde. Sonuç sinyali ana Qt iş
parçacığında widget'lara uygulanır; bu davranış testte de doğrulandı.

**Yıllık abonelik hangi ayda oluşur?**  
Başlangıç tarihinin ayı yıldönümü ayıdır; ödeme günü kısa aya göre ayarlanır.
Üretim penceresi önceki/mevcut/sonraki aydır; bütün geçmiş yıllar doldurulmaz.

**Rapor ödemeyi hangi aya yazar?**  
Faturanın vade ayına. Ödeme tarihi saklanır fakat bu ekran banka nakit akışı
raporu değildir. Bütçe kullanımı ödemeden bağımsız toplam yükümlülüktür.

**Native çökme nasıl çözüldü?**  
Faulthandler ve Windows Olay Günlüğü ile Qt5Core modülü belirlendi. Bağımsız Qt
denemesiyle MongoDB/işçi kodu elendi; aynı ortamda PyQt5 sürümleri karşılaştırıldı.
Başarılı sürüm sabitlendi, temiz ortam kuruldu ve beş ekran test edildi.

**Program kapalıyken hatırlatır mı?**  
Hayır. Açılışta uygulama içi bildirim ve panel listesi vardır; aynı gün aynı
liste tekrar bildirilmez. Windows arka plan servisi veya zamanlanmış görev yoktur.
