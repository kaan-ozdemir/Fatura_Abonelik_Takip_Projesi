# MongoDB Veritabanı Tasarımı

Aktif: `fatura_abonelik_takip`. Demo: `fatura_abonelik_takip_demo`.
Test: her test için benzersiz `fatura_test_*`. Bağlantı `.env` dosyasındadır;
URI ve parolalar dokümanlara veya yedek manifestine eklenmez.

Aktif kurulum ayrı `FaturaPlusMongoDB` servisini, `127.0.0.1:27018` adresinde
`authorization: enabled` ile kullanır. Windows servis hesabı NetworkService'tir;
yalnız kendi veri/log klasörlerinde yazma izni vardır. Uygulama ve demo için ayrı
SCRAM kullanıcıları ve yalnız kendi DB'sine bağlı özel `faturaplus_runtime` rolü
oluşturulur. Rolün işlemleri: find/insert/update/remove, createCollection,
createIndex, dropCollection, listCollections, listIndexes, collMod.
Kullanıcı/rol oluşturma, başka DB'ye erişim ve dropDatabase izni verilmez.
Yönetici kimliği uygulama sürecine aktarılmaz; Windows DPAPI dosyasında saklanır.
Geri yükleme hazırlığı aynı DB'deki `_restore_<uuid>_*` koleksiyonlarını kullanır;
bu nedenle başka DB oluşturma yetkisi gerekmez.

## Koleksiyonlar

| Koleksiyon | Önemli alanlar | İndeks / ilişki |
|---|---|---|
| `categories` | `_id:ObjectId`, `name:string`, `search:string` | `search` unique |
| `subscriptions` | `_id`, `name`, `search`, `category_id:ObjectId`, `amount_cents:int`, `billing_day:int`, `start_date:string`, `state`, `cycle`, `note`, `generation_from`, `needs_sync`, `deleted` | `state + search`; kategori serviste doğrulanır |
| `invoices` | `_id`, `title`, `search`, `category_id`, `subscription_id:ObjectId/null`, `period:YYYY-AA`, `due_date:YYYY-AA-GG`, `amount_cents:int`, `payment:object`, `note`, `voided`, `deleting` | Kısmi unique `subscription_id + period`; `due_date`; `category_id + period` |
| `payments` | `_id`, `invoice_id:ObjectId`, `amount_cents:int`, `date:string` | `invoice_id` unique; atomik fatura ödemesinin projeksiyonu |
| `deleted_periods` | `_id`, `subscription_id:ObjectId`, `period:string`, `deleted_date` | `subscription_id + period` unique |
| `settings` | `_id:string`, `value`, kilit/migrasyon alanları | `_id` unique; bütçe anahtarı `budget:YYYY-AA` |

Tarihlerin sabit uzunlukta ISO metin saklanması vade sorgularının sözlük sırasıyla
doğru çalışmasını sağlar. Günlük vade için saat dilimi dönüşümü yapılmaz; kilit
zamanı BSON UTC datetime'dır. Para kayan noktalı sayı olarak saklanmaz.

`invoices` benzersiz indeksinin `partialFilterExpression` koşulu
`subscription_id` türünün ObjectId olmasıdır. Bu sayede aynı tarihte birden fazla
manuel fatura bulunabilir. Yıllık fatura da ödeme vadesinin ayıyla temsil edilir;
üretim yalnızca başlangıcın yıldönümü ayına izin verir.

MongoDB JSON Schema, zorunlu alanları, ObjectId türlerini, pozitif tutarı,
ödeme gününü, abonelik durumu/periyodunu ve tarih desenlerini doğrular.
Takvim günü ve tam iş kuralları modellerde/serviste doğrulanır. Görünen Türkçe
metin değiştirilmez; `search` alanı Türkçe harf kurallarıyla normalize edilir.

## İlişki diyagramı

```mermaid
erDiagram
    CATEGORIES ||--o{ SUBSCRIPTIONS : kategori
    CATEGORIES ||--o{ INVOICES : kategori
    SUBSCRIPTIONS o|--o{ INVOICES : kaynak
    SUBSCRIPTIONS ||--o{ DELETED_PERIODS : atlanan_donem
    INVOICES ||--o| PAYMENTS : odeme_projeksiyonu
```

MongoDB yabancı anahtar uygulamaz. Servis kategori/kaynak kimliğini kontrol eder.
Abonelik silinmesi soft delete'dir; geçmiş ilişkiler kopmaz. Fatura silinmesi
ödeme projeksiyonunu da kaldırır. `check_integrity` yetim kayıtları, tutar farkını,
silinen dönemde fatura varlığını ve ödeme projeksiyonunu doğrular.

## Standalone bütünlük stratejisi

1. Servis yazmaları `_write_lock` ayarıyla süreçler arasında sıralanır; sahip
   belirteci ve süre sonu vardır. Canlı işlem kilidi yeniler. Başka işlem kilidi
   bırakamaz. Çöken işlemden kalan kilit en geç 10 dakika sonra geçersiz olur.
2. Üretim `setOnInsert` upsert ve dönem unique indeksiyle tekrar çalıştırılabilir.
3. Ödeme, fatura belgesine koşullu tek atomik güncellemedir. Okuma, durum ve
   raporlar bu asıl kaydı kullanır. `payments` daha sonra onarılabilir.
4. Otomatik silmede önce dönem mezar taşı yazılır. Açılış onarımı yarım kalan
   silmeyi bitirir; üretim mezar taşını kontrol eder.
5. Abonelik güncellemesi `needs_sync` ile işaretlenir. Açılış yarım kalan
   gelecek fatura eşitlemesini tamamlar. Ödemeler/geçmiş vadeler korunur.

Bu mekanizma replica-set ACID transaction iddiası değildir; uygulama dışından
doğrudan yapılan yazmaları kilitlemez. Kendi MongoDB hesabıyla doğrudan belge
değiştiren biri servis kurallarını atlayabilir; şema/indeks son savunmadır.

## Migrasyon

Kaynağın dosya yolu ve eski tablo/ID birleşiminden kararlı ObjectId türetilir.
Varsayılanla çakışan kategori adı normalleştirilmiş ad üzerinden mevcut kategoriye
eşlenir. Diğer eski alanlar ve ödeme tarihi/tutarı korunur. Kaynak tablolara yazılmaz.
İlk başarılı aktarımın parmak izi ve sayıları `settings` içine kaydedilir. Aynı
kaynak tekrar kopyalanmaz; kaynak değişmişse çakışma raporu gerekir.

Aktarım öncesinde aynı abonelik/dönem için iki fatura, silinen dönemle çakışma
ve ödeme tutar uyuşmazlığı raporlanır. Belirsiz ödemeler otomatik silinmez.
