"""SQLite sadece burada okunur. Kaynak silinmez; belirsiz çakışma otomatik çözülmez."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from bson import ObjectId
from app.database import ROOT, VeritabaniYoneticisi
from app.integrity import check_integrity
from app.models import Abonelik, Fatura, iso_date, normalize


def migrate(source, manager, backup_dir=None):
    source = Path(source).resolve(strict=True)
    directory = Path(backup_dir or ROOT / 'backups')
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup_path = directory / f'sqlite-oncesi-{stamp}.sqlite3'
    # SQLite backup API açık uygulamadaki WAL verilerini de tutarlı biçimde alır.
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as conn:
        with closing(sqlite3.connect(backup_path)) as target:
            conn.backup(target)
    with closing(sqlite3.connect(backup_path)) as conn:
        conn.row_factory = sqlite3.Row
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        names = ('kategoriler', 'abonelikler', 'faturalar', 'odemeler', 'atlanan_faturalar', 'ayarlar')
        data = {name: [dict(r) for r in conn.execute(f'SELECT * FROM {name}')] if name in tables else [] for name in names}
    namespace = hashlib.sha256(str(source).encode('utf-8')).hexdigest()[:16]

    def oid(table, key):
        return ObjectId(hashlib.sha256(f'{namespace}:{table}:{key}'.encode()).hexdigest()[:24])

    report = {'source_backup': str(backup_path), 'source_counts': {k: len(v) for k, v in data.items()},
              'conflicts': [], 'status': 'preflight', 'target_database': manager.name}
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    marker = manager.db.settings.find_one({'_id': 'migration:' + namespace})
    if marker and marker.get('fingerprint') == fingerprint:
        return {**report, 'status': 'completed', 'verified': True, 'already_migrated': True}
    if marker:
        report['conflicts'].append('Daha önce taşınan SQLite kaynağı değişmiş. MongoDB değişikliklerini korumak için otomatik tekrar aktarım engellendi.')
    payments = {r['fatura_id']: r for r in data['odemeler']}
    seen = {}
    category_keys = {r['id'] for r in data['kategoriler']}
    subscription_keys = {r['id'] for r in data['abonelikler']}
    skipped = {(r['abonelik_id'], r['son_odeme_tarihi'][:7]) for r in data['atlanan_faturalar']}
    for row in data['faturalar']:
        if row['kategori_id'] not in category_keys or (row['abonelik_id'] is not None and row['abonelik_id'] not in subscription_keys):
            report['conflicts'].append(f"Fatura {row['id']}: geçersiz kaynak ilişkisi.")
        try:
            iso_date(row['son_odeme_tarihi'])
            Fatura(row['baslik'], oid('kategoriler', row['kategori_id']), row['tutar_kurus'], row['son_odeme_tarihi']).validate()
        except ValueError as exc:
            report['conflicts'].append(f"Fatura {row['id']}: {exc}")
        if row['abonelik_id'] is not None:
            key = (row['abonelik_id'], row['son_odeme_tarihi'][:7])
            if key in seen:
                report['conflicts'].append(f"Abonelik {key[0]} / {key[1]}: mükerrer faturalar {seen[key]}, {row['id']}. Ödemeler korunmalı; manuel inceleme gerekli.")
            seen[key] = row['id']
            if key in skipped:
                report['conflicts'].append(f'Abonelik {key[0]} / {key[1]}: silinen dönemde mevcut fatura.')
    for row in data['odemeler']:
        invoice = next((r for r in data['faturalar'] if r['id'] == row['fatura_id']), None)
        if not invoice or invoice['tutar_kurus'] != row['tutar_kurus']:
            report['conflicts'].append(f"Ödeme {row['id']}: tutar veya fatura ilişkisi uyuşmuyor.")
        iso_date(row['odeme_tarihi'])
    for row in data['abonelikler']:
        if row['kategori_id'] not in category_keys:
            report['conflicts'].append(f"Abonelik {row['id']}: kategori bulunamadı.")
        Abonelik(row['ad'], oid('kategoriler', row['kategori_id']), row['tutar_kurus'], row['odeme_gunu'], row['baslangic_tarihi']).validate()
    report_path = directory / f'migrasyon-{stamp}.json'
    if report['conflicts']:
        report['status'] = 'blocked'
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        return report
    db = manager.db
    # Aynı kaynak+eski ID her çalıştırmada aynı ObjectId üretir; mevcut MongoDB
    # kullanıcı değişiklikleri $setOnInsert sayesinde ezilmez.
    with manager.operation():
        from app.backup import backup_database
        report['mongo_backup'] = str(backup_database(manager, directory))
        category_ids = {}
        for row in data['kategoriler']:
            found = db.categories.find_one({'search': normalize(row['ad'])})
            key = found['_id'] if found else oid('kategoriler', row['id'])
            category_ids[row['id']] = key
            db.categories.update_one({'_id': key}, {'$setOnInsert': {'name': row['ad'], 'search': normalize(row['ad'])}}, upsert=True)
        source_subs = {r['id'] for r in data['abonelikler']}
        for row in data['abonelikler']:
            document = {'name': row['ad'], 'search': normalize(row['ad']), 'category_id': category_ids[row['kategori_id']],
                'amount_cents': row['tutar_kurus'], 'billing_day': row['odeme_gunu'], 'start_date': row['baslangic_tarihi'],
                'state': 'active' if row['aktif'] else 'paused', 'cycle': 'monthly', 'note': row['aciklama'],
                'generation_from': datetime.now().strftime('%Y-%m'), 'prevent_past_generation': True,
                'legacy_id': row['id'], 'migration_source': namespace}
            db.subscriptions.update_one({'_id': oid('abonelikler', row['id'])}, {'$setOnInsert': document}, upsert=True)
        for row in data['faturalar']:
            sub = oid('abonelikler', row['abonelik_id']) if row['abonelik_id'] in source_subs else None
            key = oid('faturalar', row['id'])
            document = {'title': row['baslik'], 'search': normalize(row['baslik']), 'category_id': category_ids[row['kategori_id']],
                'amount_cents': row['tutar_kurus'], 'due_date': row['son_odeme_tarihi'], 'period': row['son_odeme_tarihi'][:7],
                'subscription_id': sub, 'note': row['aciklama'], 'legacy_id': row['id'], 'migration_source': namespace}
            if row['id'] in payments:
                payment = payments[row['id']]
                document['payment'] = {'date': payment['odeme_tarihi'], 'amount_cents': payment['tutar_kurus']}
            db.invoices.update_one({'_id': key}, {'$setOnInsert': document}, upsert=True)
            actual = db.invoices.find_one({'_id': key})
            if actual.get('payment'):
                db.payments.update_one({'invoice_id': key}, {'$set': actual['payment']}, upsert=True)
        for row in data['atlanan_faturalar']:
            if row['abonelik_id'] not in source_subs:
                raise ValueError('Silinen dönem için kaynak abonelik bulunamadı.')
            db.deleted_periods.update_one({'subscription_id': oid('abonelikler', row['abonelik_id']), 'period': row['son_odeme_tarihi'][:7]},
                {'$setOnInsert': {'migration_source': namespace}}, upsert=True)
        for row in data['ayarlar']:
            if row['anahtar'] == 'hatirlatma_gun':
                db.settings.update_one({'_id': 'hatirlatma_gun'}, {'$set': {'value': str(max(0, min(30, int(row['deger']))))}}, upsert=True)
        report['target_counts'] = {
            'abonelikler': db.subscriptions.count_documents({'migration_source': namespace}),
            'faturalar': db.invoices.count_documents({'migration_source': namespace}),
            'odemeler': sum(bool(db.invoices.find_one({'_id': oid('faturalar', r['fatura_id']), 'payment': {'$exists': True}})) for r in data['odemeler']),
            'atlanan_faturalar': sum(bool(db.deleted_periods.find_one({'subscription_id': oid('abonelikler', r['abonelik_id']), 'period': r['son_odeme_tarihi'][:7]})) for r in data['atlanan_faturalar'])}
        report['relation_issues'] = check_integrity(manager)
        report['verified'] = not report['relation_issues'] and all(report['target_counts'][k] == report['source_counts'][k] for k in report['target_counts'])
        report['status'] = 'completed' if report['verified'] else 'verification_failed'
        if report['verified']:
            db.settings.update_one({'_id': 'migration:' + namespace}, {'$set': {'fingerprint': fingerprint,
                'source_counts': report['source_counts'], 'target_counts': report['target_counts']}}, upsert=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', default=str(ROOT / 'data' / 'faturaplus.sqlite3'))
    parser.add_argument('--database')
    args = parser.parse_args()
    manager = VeritabaniYoneticisi(args.database)
    try:
        report = migrate(args.source, manager)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['status'] == 'completed' else 1
    finally:
        manager.close()


if __name__ == '__main__':
    raise SystemExit(main())
