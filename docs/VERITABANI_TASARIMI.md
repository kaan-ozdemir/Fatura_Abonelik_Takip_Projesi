# MongoDB Veritabanı Tasarımı

Uygulamanın veritabanı `fatura_abonelik_takip`, sunum için kullanılan ayrı veritabanı ise `fatura_abonelik_takip_demo` adını taşır. Bağlantı ayarları yerel `.env` dosyasından okunur.

## Koleksiyonlar ve temel alanlar

| Koleksiyon | Temel alanlar | Görevi |
|---|---|---|
| `categories` | `_id`, `name`, `search` | Kategori adlarını ve arama karşılıklarını tutar. |
| `subscriptions` | `_id`, `name`, `category_id`, `amount_cents`, `billing_day`, `start_date`, `state`, `cycle` | Aboneliğin tutarını, ödeme gününü, aylık/yıllık dönemini ve durumunu tutar. |
| `invoices` | `_id`, `title`, `category_id`, `subscription_id`, `period`, `due_date`, `amount_cents`, `payment` | Fatura bilgilerini ve varsa ödemeyi tutar. Manuel faturada `subscription_id` boş olabilir. |
| `payments` | `_id`, `invoice_id`, `amount_cents`, `date` | Faturanın içindeki asıl ödeme kaydının ayrı koleksiyondaki kopyasını tutar; gerektiğinde bu kayıttan yeniden oluşturulabilir. |
| `deleted_periods` | `_id`, `subscription_id`, `period`, `deleted_date` | Silinen otomatik faturaların aynı dönem için yeniden oluşmasını engeller. |
| `settings` | `_id`, `value` | Aylık bütçeyi, hatırlatma tercihlerini ve uygulamanın diğer ayarlarını tutar. |

## İlişkiler

```mermaid
erDiagram
    CATEGORIES ||--o{ SUBSCRIPTIONS : kategori
    CATEGORIES ||--o{ INVOICES : kategori
    SUBSCRIPTIONS o|--o{ INVOICES : kaynak
    INVOICES ||--o| PAYMENTS : odeme
    SUBSCRIPTIONS ||--o{ DELETED_PERIODS : silinen_donem
```

Bir kategoriye birden fazla abonelik veya fatura bağlı olabilir. Bir abonelik farklı dönemlerde faturalar oluşturabilir; manuel faturanın abonelik ilişkisi olmak zorunda değildir. Her faturanın en fazla bir ödeme kaydı vardır.

MongoDB ilişkiler için yabancı anahtar uygulamaz. Kimlikler `ObjectId` ile tutulur ve bağlantılı kayıtların uygunluğu servis katmanında kontrol edilir.

## Veri kuralları

- Para değerleri tam sayı kuruş olarak saklanır. Örneğin 125,50 TL, `12550` olarak tutulur.
- Günlük tarihler `YYYY-MM-DD`, fatura dönemi `YYYY-MM` biçimindedir.
- `subscriptions.state` alanı `active`, `paused` veya `cancelled`; `cycle` alanı `monthly` veya `yearly` olabilir.
- `invoices` koleksiyonunda abonelik kimliği ve dönem birlikte benzersizdir. Bu kural otomatik faturalar içindir; manuel faturaları sınırlamaz.
- `payments.invoice_id` ve `deleted_periods` içindeki abonelik–dönem çifti benzersizdir.
- Tutar ve tarih girişleri uygulamada, alan türleri ayrıca MongoDB şemalarında kontrol edilir.

Şema ve indeksler `app/database.py`, iş kuralları `app/services.py` dosyasındadır. Standalone MongoDB üzerinde tüm veritabanını kapsayan atomik geri yükleme garantisi yoktur.
