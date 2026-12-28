"""Migrasyon, yedek ve entegrasyon testlerinin ortak ilişki kontrolü."""
def check_integrity(manager):
    db = manager.db
    issues = []
    cats = {r['_id'] for r in db.categories.find({}, {'_id': 1})}
    subs = {r['_id'] for r in db.subscriptions.find({}, {'_id': 1})}
    for name in ('subscriptions', 'invoices'):
        for row in db[name].find():
            if row['category_id'] not in cats:
                issues.append(f'{name}: bulunamayan kategori')
            if row.get('subscription_id') and row['subscription_id'] not in subs:
                issues.append('invoices: bulunamayan abonelik')
    for row in db.invoices.find({'payment': {'$exists': True}}):
        payment = db.payments.find_one({'invoice_id': row['_id']})
        if row['payment']['amount_cents'] != row['amount_cents']:
            issues.append('Fatura/ödeme tutar uyuşmazlığı')
        if not payment or any(payment.get(k) != v for k, v in row['payment'].items()):
            issues.append('Ödeme projeksiyonu uyuşmazlığı')
    for row in db.payments.find():
        if not db.invoices.find_one({'_id': row['invoice_id'], 'payment': {'$exists': True}}):
            issues.append('Yetim ödeme kaydı')
    for row in db.deleted_periods.find():
        if row['subscription_id'] not in subs:
            issues.append('Yetim silinen dönem')
        if db.invoices.find_one({'subscription_id': row['subscription_id'], 'period': row['period']}):
            issues.append('Silinen dönem için mevcut fatura')
    return issues
