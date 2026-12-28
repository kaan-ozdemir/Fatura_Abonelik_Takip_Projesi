# FATURA+ Test ve Teslim Raporu

Tarih: **26.12.2026**. Testler gerçek yerel MongoDB Community 9.0.8 üzerinde,
Python 3.12.14 x64 ve sabitlenmiş bağımlılıklarla çalıştırıldı.

## Sonuç özeti

| Kontrol | Ölçülen sonuç |
|---|---|
| Otomatik testler | **69 test başarılı; 0 hata, 0 başarısız, 0 atlanan** |
| Eski test kapsamı | 12 çekirdek test korundu, MongoDB'ye uyarlandı ve geçti |
| MongoDB entegrasyonu | 35 test; gerçek sunucu, benzersiz `fatura_test_*` veritabanları |
| Kimlik doğrulama / canlı kesinti | 4 test; ayrı mongod süreci, ayrı port ve kullanıcı/rol |
| Qt ekran/işçi testleri | 17 test; gerçek QApplication/event loop, butonlar, sinyaller, grafikler |
| Native başlangıç regresyonu | 1 test içinde 5 bağımsız Qt+Matplotlib süreci; hepsi temiz çıkış |
| Bağımsız Qt / PyMongo / Matplotlib / birlikte test | 4/4 temiz çıkış, gerçek ping başarılı |
| `kurulum.bat` | Tam paket kontrolü/kurulum ve bağlantı kontrolü başarılı |
| `kurulum.bat --check-only` | Servis Running / Automatic; ping başarılı |
| `baslat.bat --demo --smoke-test` | Beş ekran native Windows üzerinde açıldı, görüntülendi ve temiz kapandı |
| `pip check` | Bağımlılık çakışması bulunmadı |
| `compileall` | Python kaynakları derlendi |
| SQLite migrasyonu | 2 abonelik, 3 fatura, 1 ödeme; sayılar/ilişkiler doğrulandı |
| Bağımsız sıfır kurulum kabul testi | Python 3.13.11 + MongoDB 8.0.40; yeni venv, kimlik doğrulamalı CRUD, demo ve beş ekran başarılı |

Son tam çalıştırma çıktısı `test-results/unittest-latest.txt`, bağımsız native
sonuçlar `test-results/runtime-diagnostics.json` altındadır. Test veritabanları
her test sonunda kendi isimleriyle temizlenir. Gerçek kullanıcı veritabanında
CRUD veya yedekten geri yükleme testi yapılmadı.

## Senaryo kapsamı

- Bağlantı/ping ve MongoDB şema reddi; yanlış kimlik ve bulunmayan kategori.
- Abonelik ekleme/güncelleme/silme, aylık/yıllık üretim.
- Aynı dönem benzersiz indeksi, gün değişikliği, ödenmiş dönemin korunması,
  geçmiş fatura tutarlarının korunması ve geçmişe yeni borç eklememe.
- Silinen dönemlerin gün değişikliği ve yeniden başlatmada korunması.
- 31. gün, şubat, artık yıl ve yıl geçişi.
- Duraklatma, iptal, yeniden etkinleştirme ve yıllık yıldönümü ayı.
- Türkçe arama; kompakt/bozuk tarih, NaN/Infinity/negatif/sıfıra yuvarlanan tutar.
- Ödeme, geri alma, aynı anda ödeme için tek kazanan, ödeme projeksiyonunun onarımı.
- Ayrı MongoClient'larla eş zamanlı üretim; tombstone sonrası yarım silme ve
  yarım abonelik güncellemesinin onarımı.
- Bütçe yükümlülük/ödeme ayrımı, %80/%100 eşikleri, hatırlatma 0/1/3/7 gün ve tekrar kontrolü.
- Aylık özet, kategori, 6 aylık seri; CSV içerik/BOM/ayraç/formül koruması ve PDF imzası/içeriği.
- Kaynak SQLite taşıma, aynı aktarımı yineleme, tutar/tarih/ilişki koruması,
  belirsiz mükerrer kayıtta yazmadan durma.
- NoSQL operatör girdisi, kaçışlı regex; ulaşılamayan gerçek bağlantı adresinde güvenli hata.
- Demo üretiminin gerçek/test veritabanında reddedilmesi.
- Yedek bütünlüğü, explicit isim onayı, farklı DB yedeğinin reddi, staging kontrolü,
  geri yükleme ve işlem öncesi güvenlik yedeği.
- Beş ekran gezintisi, ödeme/geri alma/silme butonları, formlar, kategori ve bütçe
  ayarları, Türkçe arama/durum filtresi, panelden faturaya geçiş ve boş rapor.
- İşçinin GUI dışında çalışması ve callback'in GUI thread'e dönmesi; hatalı işçi
  ve callback'in native abort olmadan, hassas URI göstermeden raporlanması.
- Hızlı fatura filtrelerinde arama/kategoriyle birleşim, ödenmiş faturaların
  yaklaşan listeden dışlanması, gün sınırlarının dahil edilmesi, artık yıl/yıl geçişi,
  manuel tarih değişikliğinde düğme vurgusu ve bütün filtrelerin temizlenmesi.
- Ayrıntı panelinde düzenleme/ödeme/geri alma güncellemeleri, satır sırası değişince
  kimliğe göre seçim koruma, filtre dışında kalan seçimin temizlenmesi, abonelik
  kaynağı, açıklamanın düz metin gösterimi ve uzun açıklamanın kaydırılması.
- Kategori listesi yenilenirken ve düzenleme formunda ObjectId değerine göre
  seçimin korunması. Qt'nin Python nesne kimliğiyle araması yerine değer karşılaştırması.
- Ödeme günü geçmişe alınsa bile ileri vadeli faturanın tutar/kategorisinin güncellenmesi;
  vadenin korunması ve aynı dönemin çoğalmaması.
- Ayrı 7/3/1/0 gün bildirim tercihleri, geciken uyarısının kapatılması; panel aralığı
  ile bildirim günlerinin bağımsız olması ve günlük tekrar koruması.
- Başarılı yedekten sonra tarih/dosya/sayı metadatası, geri yüklemede güvenlik yedeğinin
  son yedek olarak korunması; sonraki ödemenin geçmiş ve ödenmiş kayıtlardan ayrılması.
- Bütçe, toplam yükümlülük ve ödenen grafik serilerinin ayrı doğrulanması.
- Gerçek kimlik doğrulamalı sunucuda uygulama hesabının başka DB'de okuma/yazma,
  kullanıcı oluşturma ve dropDatabase işlemlerinde reddedilmesi; yanlış parola ve anonim erişim reddi.
- Sınırlı hesapla aynı DB'deki staging koleksiyonlarında yedekten geri yükleme.
- İzole mongod gerçekten kapatılıp yeniden açılarak GUI yanıt verebilirliği,
  bağlantı göstergesi, Yeniden bağlan düğmesi ve kayıtların korunması.

Fatura paneli 1300×810 ve 1000×680 pencerelerde native Windows ile görüntülendi;
ekran dışına taşan pencere oluşmadı. Görüntüler `test-results/invoice-quick-details.png`
ve `invoice-quick-details-small.png` dosyalarında; her iki denemede arayüz hata listesi boştu.

## Çökme incelemesi

Windows Application Event 1000 hatalı modülü `Qt5Core.dll` olarak bildirdi.
PyQt5 5.15.12 bağımsız Qt başlangıcında başarısız oldu. Aynı Python/Qt/SIP ile
5.15.11 geçti; ana ortam temiz kuruldu ve sürümler sabitlendi. Faulthandler,
eklenti/DLL yolu ve yaşam döngüsü kontrolü yapıldı. Ayrıntılar `COKME_ANALIZI.md`.

## Bağımlılık güvenlik taraması

`pip-audit 2.10.1` ayrı tanılama ortamında `requirements.lock.txt` üzerinde
çalıştırıldı. Sonuç: **1 bilinen bulgu, 1 paket**. Rapor
`test-results/pip-audit.json`. Sonuç temizmiş gibi sunulmamıştır.

Bulgu: Pillow 13.0.0 için **CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9**.
26.12.2026 kontrolünde yayımlanmış düzeltilmiş sürüm bulunmuyordu; eski Pillow
sürümleri de etkilenen aralık içindeydi. Bu nedenle güvensiz bir eski sürüme
dönülmedi veya tarama sonucu bastırılmadı.

Risk, özel bir `ImageMath` integer bölme/mod alma işlemiyle ilgili native
çökmedir. Uygulama kullanıcıdan TIFF/görüntü almaz ve `ImageMath` kullanmaz;
Matplotlib grafik/PDF üretiminde bu işlem yolu çağrılmaz. Bulgu bağımlılık
seviyesinde açık kalır; resmî düzeltme yayımlandığında yükseltilip yeniden
test edilmelidir. Bu, QApplication sırasında tespit edilen Qt çökmesinin
kaynağı değildir: Qt tek başına testi Pillow işlemi olmadan hatayı üretmiştir.

Kaynak: [GitHub güvenlik duyurusu](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).
Paket metadata taraması bütün native Qt DLL açıklarının eksiksiz taraması değildir.

## Sınırlar ve doğrulanmayan yollar

- Ayrı NetworkService Windows servisinin yönetici onayıyla kaydı ve otomatik
  başlangıcı doğrulandı. Ayrı temiz Windows VM üzerinde winget/MSI ile sıfır
  sistem kurulumu yapılmadı; aşağıdaki izole kurulum bununla aynı test değildir.
- mongosh/mongodump/mongorestore PATH üzerinde bulunmadı. Uygulama ve doğrulanan
  Extended JSON yedeği bunlara ihtiyaç duymadığından ayrıca kurulmadılar.
- Bağlantı kesintisi testi ayrı test mongod sürecini gerçekten kapatıp açar.
  Ortak MongoDB ve aktif FATURA+ servisi test için durdurulmadı.
- Atlas hesabı/uzak veritabanı oluşturulmadı; uzaktaki gerçek Atlas bağlantısı
  kullanıcı kimlik bilgileri olmadığı için entegrasyon testinden geçirilmedi.
- Güç kesintisi fiziksel olarak denenmedi. Standalone geri yükleme tam DB
  transaction değildir; bu sınır README'de belirtilmiştir.
- Qt minimal eklentisi bu makinede metin çizmedi. Asıl görsel kontrol native
  Windows platformuyla yapıldı; tüm platformlarda aynı görünüm iddia edilmez.
- PyQt5 paket sabitlemesi bilinen makine üzerindeki çökme için doğrulanmış
  çözümdür; gelecekteki bağımlılık güncellemeleri yeniden native test gerektirir.

## Aktif yetkilendirme kurulumu

`FaturaPlusMongoDB` Windows servisi Running/Automatic durumunda, NetworkService
hesabıyla localhost 27018'de çalışır. Uygulama ve demo ayrı, tek DB'ye bağlı
roller kullanır. `.env` ACL ile, yönetici parolası Windows DPAPI ile korunur.
Kaynaklar silinmeden aktif 2 abonelik, 7 fatura, 1 ödeme ve demo 5 abonelik,
77 fatura, 54 ödeme taşınmış; sayılar ve ilişkiler doğrulanmıştır.

Kaynak ortak sunucudaki eski kopyalar arşiv olarak korunur; yeni yetkilendirme
bu eski kopyaları kendiliğinden korumaz. Başka projeleri etkilememek için ortak
sunucunun yetkilendirme ayarı değiştirilmemiştir.

## Bağımsız sıfır kurulum kabul testi

`scripts.verify_clean_install`, `.env`, `.venv`, veriler ve ayarlar olmadan yeni
bir proje klasörü oluşturdu. Kurulu sistem Python'ı yerine resmî NuGet paketindeki
PSF imzası ve SHA-512 özeti doğrulanan Python **3.13.11** kullanıldı. Yeni venv ve
sabitlenmiş paketler kuruldu. Kurulu sistem mongod'u yerine resmî **8.0.40** ZIP
paketi indirildi, resmî HTTPS metadata'daki SHA-256 ile doğrulandı ve ayrı boş veri
dizini/portta kimlik doğrulamayla başlatıldı. Önceden doğrulanan indirme arşivleri
önbellekten kullanılabilir; Python/MongoDB veri ortamları ayrıdır.

Dört kabul aşaması başarılı: kurulum; bağımlılık/kimlik doğrulamalı CRUD; ayrı
demo üretimi; `baslat.bat --demo --smoke-test` ile beş native Windows ekranı.
Test MongoDB'sinin sonunda durduğu ayrıca doğrulandı. Sonuçlar
`test-results/clean-install-report.json` ve `clean-install.log` dosyalarındadır.

İlk deneme, resmî MongoDB ZIP'indeki exe için Authenticode imzası varsayımının
yanlış olduğunu ortaya çıkardı. ZIP dağıtımı resmî arşiv SHA-256'sı ve önbellek
exe özetiyle doğrulanacak biçimde düzeltildi; MSI yolu imza denetimini korur.
Windows güvenlik politikaları veya yürütme politikası değiştirilmedi.

Bu sonuç aynı Windows üzerinde temiz klasör/dependency/veri ortamını doğrular;
başka bilgisayar veya tamamen temiz Windows VM testi yapıldığı iddia edilmez.

## Sunum durumu ve kullanım

Yerel MongoDB ile **demo sunumu çalıştırılarak doğrulandı**. Başlangıç:
`baslat.bat --demo`; gerçek veriler: `baslat.bat`.

Demo verisi ayrı veritabanındadır; altı aydan uzun fatura geçmişi, ödenen,
bekleyen ve geciken örnekler içerir. Bildirimler yalnız uygulama içidir.
Teknik güvenlik/transaction sınırları sunumda gizlenmemelidir.
