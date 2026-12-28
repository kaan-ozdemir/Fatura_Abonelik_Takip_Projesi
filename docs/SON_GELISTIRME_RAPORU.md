# Son Geliştirme Teslimi

## Uygulananlar

- Ayarlar'da 7/3/1 gün kala, ödeme günü ve geciken bildirim tercihleri; günlük tekrar
  koruması. Paneldeki liste aralığı ile bildirim tercihleri ayrı çalışır.
- Bütçe grafiğinde üç ayrı seri: bütçe limiti, toplam yükümlülük, ödenen tutar.
- Bağlantı durumu, arka planda 10 saniyelik kontrol, Yeniden bağlan ve açılışta
  bağlantı başarısızsa tekrar deneme penceresi. Başarısız kullanıcı işlemi otomatik
  tekrar gönderilmez; yeniden bağlantıda onarım ve ekran yenilemesi yapılır.
- Son başarılı yedeğin tarihi/dosya adı; yalnız doğrulanan yedekten sonra güncellenir.
- Ana Panel'de sonraki ileri vadeli, ödenmemiş fatura bilgisi.
- Ödeme günü geçmişe alınırken henüz vadeli faturanın tutar/kategori/ad güncellemesinin
  atlanması düzeltildi. Eski vade korunur, yeni tutar uygulanır; dönem çoğalmaz.

## Güvenli yerel veritabanı

`FaturaPlusMongoDB`, NetworkService hesabıyla Running/Automatic çalışır; yalnız
localhost 27018 dinlenir ve kimlik doğrulama açıktır. Uygulama/demo farklı hesap
ve tek DB'ye bağlı özel rollerdir. Başka DB okuma/yazma, kullanıcı yönetimi ve
dropDatabase yetkisi yoktur. Geri yükleme staging koleksiyonları aynı DB içindedir.

Parolalar konsola veya belgelere yazılmaz. `.env` yalnız mevcut Windows kullanıcısı
ve SYSTEM'e açıktır. Yönetici kimliği Windows DPAPI ile korunur. Aktif gerçek
2 abonelik, 7 fatura, 1 ödeme; demo 5 abonelik, 77 fatura, 54 ödeme yeni örnekte
doğrulanmıştır. Kaynak SQLite/ortak MongoDB ve yedekleri silinmemiştir; diğer
projenin veritabanı ve servisi değiştirilmemiştir.

## Doğrulama

69 otomatik test başarılıdır. Gerçek kesinti testi ayrı mongod sürecini kapatıp
açar; GUI yanıt verebilirliği, yeniden bağlantı ve veri koruması doğrulanır.
Yetki negatif testleri, sınırlı kullanıcıyla geri yükleme ve yanlış parola/anonim
erişim reddi gerçek sunucudadır. Tam kurulum betiğinin tekrar çalışması ve
başlatıcıyla beş ekranın açılması doğrulanmıştır.

Yeni proje klasöründe resmî bağımsız Python 3.13.11, MongoDB 8.0.40, yeni venv,
kimlik doğrulamalı CRUD, demo ve beş ekran kabul testi başarılıdır. Test sunucusu
sonunda durdurulmuştur. Bu, temiz Windows VM testi değildir; mevcut Windows
üzerinde izole bileşenlerle yapılmıştır.

## Kullanım ve kalan sınırlar

Gerçek kullanım: `baslat.bat`. Sunum: `baslat.bat --demo`.
Kontrol: `kurulum.bat --check-only`.

Başka temiz Windows makine/VM üzerindeki sistem kurulum testi henüz yapılmadı.
Pillow için önceki bağımlılık taramasındaki açık bulgu devam eden izleme konusudur;
uygulama riskli ImageMath yolunu kullanmaz. Standalone geri yüklemenin güç kesintisinde
tam DB atomikliği yoktur. Eski ortak sunucudaki arşiv kopyaları yeni servisin
yetkilendirmesiyle korunmaz. Ayrıntılar `TEST_RAPORU.md` ve README'dedir.
