"""Sunum verileri yalnızca adı _demo ile biten ayrı veritabanına yazılır."""
import argparse
from datetime import date, timedelta
from app.database import VeritabaniYoneticisi
from app.models import Abonelik, Fatura
from app.services import OdemeYoneticisi
from app.backup import backup_database

DEMO_DATABASE = 'fatura_abonelik_takip_demo'


def seed_demo(manager, reset=False):
    if manager.name != DEMO_DATABASE:
        raise ValueError('Örnek veri yalnızca fatura_abonelik_takip_demo veritabanında oluşturulabilir.')
    service = OdemeYoneticisi(manager)
    with manager.operation():
        if service.subscriptions() or service.invoices():
            if not reset:
                return 0
            backup_database(manager)
            for name in ('subscriptions', 'invoices', 'payments', 'deleted_periods'):
                manager.db[name].delete_many({})
        cats = {r['ad']: r['id'] for r in service.categories()}
        today = service.today
        start_index = today.year * 12 + today.month - 1 - 6
        y, m = divmod(start_index, 12)
        starts = date(y, m + 1, 1).isoformat()
        examples = [('Netflix', 'Dijital platformlar', 29999, 20), ('Spotify', 'Müzik', 9999, 15),
                    ('YouTube Premium', 'Dijital platformlar', 12999, 28), ('Adobe', 'Yazılım', 49900, 10),
                    ('Spor salonu', 'Spor', 120000, 5)]
        for name, category, amount, day in examples:
            service.add_subscription(Abonelik(name, cats[category], amount, day, starts))
        for offset in range(-6, 1):
            anchor = service._month_offset(offset)
            for name, category, amount in [('Elektrik faturası', 'Elektrik', 46550), ('Su faturası', 'Su', 18900),
                    ('Doğalgaz faturası', 'Doğalgaz', 78000), ('İnternet faturası', 'İnternet', 59990), ('Telefon faturası', 'Telefon', 28990)]:
                due = service._billing_date(anchor.year, anchor.month, min(28, today.day + 2))
                key = service.add_invoice(Fatura(name, cats[category], amount + (offset + 6) * 100, due.isoformat()))
                if offset < -1:
                    service.mark_paid(key, min(due, today).isoformat())
            for sub in manager.db.subscriptions.find():
                period = anchor.strftime('%Y-%m')
                due = service._billing_date(anchor.year, anchor.month, sub['billing_day'])
                manager.db.invoices.update_one({'subscription_id': sub['_id'], 'period': period},
                    {'$setOnInsert': service._invoice_values(sub, due)}, upsert=True)
            service.set_budget(anchor.year, anchor.month, 400000)
        for row in service.invoices(end=(today - timedelta(days=35)).isoformat()):
            if row['durum'] != 'Ödendi':
                service.mark_paid(row['id'], row['son_odeme_tarihi'])
        # Her sunum gününde bekleyen ve geciken kayıt bulunmasını garanti et.
        service.add_invoice(Fatura('Sunum: yaklaşan ödeme', cats['Diğer'], 4500, (today + timedelta(days=1)).isoformat()))
        service.add_invoice(Fatura('Sunum: geciken ödeme', cats['Diğer'], 6500, (today - timedelta(days=1)).isoformat()))
        return len(service.invoices())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reset', action='store_true', help='Yalnızca demo kayıtlarını yedekleyip yeniden oluşturur.')
    args = parser.parse_args()
    manager = VeritabaniYoneticisi(DEMO_DATABASE)
    try:
        print(f'Demo hazır: {seed_demo(manager, args.reset)} yeni fatura. Veritabanı: {manager.name}')
    finally:
        manager.close()


if __name__ == '__main__':
    main()
