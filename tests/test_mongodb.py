"""Gerçek MongoDB entegrasyon testleri; yalnızca benzersiz fatura_test_* DB."""
import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import gzip
import json
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile
import unittest
from uuid import uuid4
from bson import ObjectId
from bson import json_util
from pymongo.errors import DuplicateKeyError, OperationFailure
from app.database import DatabaseError, VeritabaniYoneticisi, configuration
from app.models import Abonelik, Fatura, iso_date, normalize, to_cents
from app.services import OdemeYoneticisi
from app.backup import backup_database, read_backup, restore_database
from app.integrity import check_integrity
from scripts.migrate_sqlite import migrate
from scripts.demo import seed_demo


class MongoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = VeritabaniYoneticisi('fatura_test_' + uuid4().hex)
        self.s = OdemeYoneticisi(self.db, date(2026, 10, 14))
        self.c = self.s.categories()[0]['id']

    def tearDown(self):
        self.db.client.drop_database(self.db.name)
        self.db.close()
        self.tmp.cleanup()

    def sub(self, day=20, start='2026-09-01', **kwargs):
        return self.s.add_subscription(Abonelik('İnternet', self.c, 10000, day, start, **kwargs))

    def inv(self, title='Elektrik', due='2026-10-20', amount=10000):
        return self.s.add_invoice(Fatura(title, self.c, amount, due))

    def test_connection_and_schema(self):
        self.assertTrue(self.db.ping())
        self.assertIn('invoices', self.db.db.list_collection_names())
        with self.assertRaises(OperationFailure):
            self.db.db.invoices.insert_one({'title': 'Eksik alanlar'})

    def test_unique_period_index(self):
        self.sub()
        row = self.db.db.invoices.find_one()
        row['_id'] = ObjectId()
        row['due_date'] = row['period'] + '-25'
        with self.assertRaises(DuplicateKeyError):
            self.db.db.invoices.insert_one(row)

    def test_day_change_no_duplicate_or_past_debt(self):
        key = self.sub(day=10)
        before = self.s.invoices()
        self.s.update_subscription(key, Abonelik('Yeni İnternet', self.c, 20000, 20, '2026-09-01'))
        rows = self.s.invoices()
        self.assertEqual(len(rows), 3)
        self.assertEqual([(r['son_odeme_tarihi'],r['tutar_kurus']) for r in rows[:2]],
                         [(r['son_odeme_tarihi'],r['tutar_kurus']) for r in before[:2]])
        self.assertEqual(rows[-1]['son_odeme_tarihi'], '2026-11-20')
        self.assertEqual(rows[-1]['tutar_kurus'], 20000)

    def test_paid_period_not_rebilled(self):
        key = self.sub(start='2026-10-01')
        invoice = self.s.invoices()[0]
        self.s.mark_paid(invoice['id'])
        self.s.update_subscription(key, Abonelik('Yeni', self.c, 50000, 25, '2026-10-01'))
        rows = self.s.invoices(start='2026-10-01',end='2026-10-31')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['durum'], 'Ödendi')
        self.assertEqual(rows[0]['tutar_kurus'], 10000)
        self.assertEqual(rows[0]['son_odeme_tarihi'], '2026-10-20')

    def test_edited_billing_day_does_not_create_retroactive_debt(self):
        key=self.sub(start='2026-10-01')
        self.s.update_subscription(key,Abonelik('İnternet',self.c,10000,5,'2026-10-01'))
        self.assertEqual(self.s.invoices()[0]['son_odeme_tarihi'],'2026-10-20')
        self.assertEqual(self.s.invoices()[0]['durum'],'Bekliyor')

    def test_day_moved_to_past_still_updates_future_invoice_amount_and_category(self):
        key=self.sub(start='2026-10-01')
        category=self.s.add_category('Yeni kategori')
        self.s.update_subscription(key,Abonelik('Yeni ad',category,20000,5,'2026-10-01'))
        rows=self.s.invoices()
        self.assertEqual((rows[0]['son_odeme_tarihi'],rows[0]['tutar_kurus'],rows[0]['kategori_id'],rows[0]['baslik']),
                         ('2026-10-20',20000,category,'Yeni ad'))
        self.assertEqual((rows[1]['son_odeme_tarihi'],rows[1]['tutar_kurus']),('2026-11-05',20000))

    def test_reminder_milestones_can_be_selected_and_overdue_disabled(self):
        from datetime import timedelta
        for offset in (-1,0,1,2,3,7):self.inv(str(offset),(self.s.today+timedelta(days=offset)).isoformat())
        self.s.set_reminder_preferences(7,[3,0],False)
        self.assertEqual({r['baslik'] for r in self.s.claim_reminder()},{'0','3'})
        self.assertEqual(self.s.claim_reminder(),[])
        self.s.set_reminder_preferences(7,[],False)
        self.assertEqual(self.s.claim_reminder(),[])
        self.assertEqual(len(self.s.reminders()),6)
        self.s.set_reminder_preferences(0,[7],False)
        self.assertEqual({r['baslik'] for r in self.s.claim_reminder()},{'7'})
        for args in [(31,[1],True),(7,[2],True),(7,[True],True),(7,[1],'yes')]:
            with self.assertRaises(ValueError):self.s.set_reminder_preferences(*args)

    def test_last_backup_is_recorded_only_after_successful_verification(self):
        self.assertIsNone(self.s.last_backup())
        self.inv()
        path=backup_database(self.db,self.tmp.name)
        metadata=self.s.last_backup()
        self.assertEqual(metadata['file_name'],path.name)
        self.assertEqual(metadata['counts']['invoices'],1)
        self.assertIn('completed_at',metadata)
        restore_database(self.db,path,self.db.name,self.tmp.name)
        self.assertNotEqual(self.s.last_backup()['file_name'],path.name)

    def test_next_payment_excludes_overdue_paid_and_voided(self):
        self.assertIsNone(self.s.next_payment())
        self.inv('Overdue','2026-10-13')
        paid=self.inv('Paid','2026-10-14')
        self.s.mark_paid(paid)
        next_key=self.inv('Next','2026-10-15')
        self.inv('Later','2026-10-20')
        self.assertEqual(self.s.next_payment()['id'],next_key)

    def test_trend_exposes_budget_obligation_and_paid_separately(self):
        key=self.inv(amount=12500)
        self.inv(amount=5000)
        self.s.mark_paid(key)
        self.s.set_budget(2026,10,25000)
        row=self.s.monthly_trend(1,2026,10)[0]
        self.assertEqual((row['butce'],row['toplam'],row['odenen']),(25000,17500,12500))

    def test_deleted_period_survives_day_change_and_restart(self):
        key = self.sub(start='2026-10-01')
        self.s.delete_invoice(self.s.invoices()[0]['id'])
        self.s.update_subscription(key, Abonelik('İnternet',self.c,10000,25,'2026-10-01'))
        other = VeritabaniYoneticisi(self.db.name)
        try:
            second = OdemeYoneticisi(other, self.s.today)
            second.generate_invoices()
            self.assertEqual(second.invoices(start='2026-10-01',end='2026-10-31'), [])
        finally:
            other.close()

    def test_manual_invoices_not_subject_to_subscription_unique_index(self):
        self.inv()
        self.inv()
        self.assertEqual(len(self.s.invoices()), 2)

    def test_february_leap_year_and_year_boundary(self):
        self.s._fake_today = date(2028,2,1)
        self.sub(day=31,start='2028-01-01')
        self.assertEqual([r['son_odeme_tarihi'] for r in self.s.invoices()], ['2028-01-31','2028-02-29','2028-03-31'])
        self.s._fake_today = date(2028,12,15)
        self.s.generate_invoices()
        self.assertIn('2029-01-31', [r['son_odeme_tarihi'] for r in self.s.invoices()])

    def test_yearly_subscription_anniversary_month(self):
        key = self.sub(day=31,start='2025-10-01',periyot='yearly')
        self.assertEqual([r['son_odeme_tarihi'] for r in self.s.invoices()], ['2026-10-31'])
        self.s._fake_today = date(2027,10,1)
        self.s.generate_invoices()
        self.assertEqual([r['donem'] for r in self.s.invoices()], ['2026-10','2027-10'])

    def test_pause_cancel_reactivate(self):
        key = self.sub(start='2026-10-01')
        for state in ('paused','cancelled'):
            self.s.update_subscription(key, Abonelik('İnternet',self.c,10000,20,'2026-10-01',durum=state))
            self.s.generate_invoices()
            self.assertEqual(self.s.invoices(), [])
        self.s.update_subscription(key, Abonelik('İnternet',self.c,10000,20,'2026-10-01',durum='active'))
        self.assertEqual(len(self.s.invoices()), 2)

    def test_turkish_search(self):
        for name in ('İnternet','FATURA','DOĞALGAZ','IŞIK'):
            self.inv(name)
        for search in ('internet','fatura','doğalgaz','ışık'):
            self.assertEqual(len(self.s.invoices(search=search)),1)
        self.assertEqual(normalize('İI'), 'iı')
        self.sub()
        self.assertEqual(len(self.s.subscriptions(search='internet')),1)

    def test_strict_dates_and_amounts(self):
        for value in ('20261020','2026-1-01','2026-W42-2','2026-02-29',None,{'$gt':''}):
            with self.assertRaises(ValueError): iso_date(value)
        for value in ('0.001','NaN','Infinity','-3','0','1000001'):
            with self.assertRaises(ValueError): to_cents(value)
        self.assertEqual(to_cents('0.005'),1)
        for value in (True, 1.5, '100'):
            with self.assertRaises(ValueError): Fatura('X', self.c, value, '2026-10-20').validate()

    def test_invalid_object_ids_and_missing_category(self):
        for value in ('invalid', 42, {'$ne':None}):
            with self.assertRaises(ValueError): self.s.invoice(value)
        with self.assertRaises(ValueError):
            self.s.add_invoice(Fatura('X',ObjectId(),100,'2026-10-20'))

    def test_budget_obligation_and_payment_are_separate(self):
        paid = self.inv(amount=8000)
        self.inv(amount=2000)
        self.s.mark_paid(paid)
        self.s.set_budget(2026,10,10000)
        report = self.s.budget_summary(2026,10)
        self.assertEqual((report['toplam'],report['odenen'],report['kalan'],report['kalan_butce'],report['kullanim']), (10000,8000,2000,0,100))
        self.assertEqual(report['uyari'],'limit')
        self.s.set_budget(2026,10,12500)
        self.assertEqual(self.s.budget_summary(2026,10)['uyari'],'warning')

    def test_reminder_thresholds_and_deduplication(self):
        from datetime import timedelta
        for offset in (-1,0,1,3,7,8):
            self.inv(str(offset),(self.s.today+timedelta(days=offset)).isoformat())
        for days, count in ((0,2),(1,3),(3,4),(7,5)):
            self.assertEqual(len(self.s.reminders(days)),count)
        self.s.set_reminder_days(7)
        self.assertEqual(len(self.s.claim_reminder()),5)
        self.assertEqual(self.s.claim_reminder(),[])

    def test_payment_projection_recovers_after_interruption(self):
        key = self.inv()
        self.s.mark_paid(key)
        self.db.db.payments.delete_many({})
        self.assertEqual(self.s.invoice(key)['durum'],'Ödendi')
        self.s.reconcile()
        self.assertEqual(check_integrity(self.db),[])
        self.s.undo_payment(key)
        self.assertEqual(self.db.db.payments.count_documents({}),0)

    def test_deletion_tombstone_recovers_after_interruption(self):
        self.sub(start='2026-10-01')
        row = self.db.db.invoices.find_one({'period':'2026-10'})
        self.db.db.deleted_periods.insert_one({'subscription_id':row['subscription_id'],'period':row['period']})
        self.s.generate_invoices()
        self.assertIsNone(self.s.invoice(row['_id']))
        self.assertEqual(check_integrity(self.db),[])

    def test_subscription_update_recovery(self):
        key = self.sub(start='2026-10-01')
        self.db.db.subscriptions.update_one({'_id':key},{'$set':{'billing_day':25,'amount_cents':22000,'needs_sync':True}})
        self.s.generate_invoices()
        self.assertEqual(self.s.invoices()[0]['son_odeme_tarihi'],'2026-10-25')
        self.assertEqual(self.s.invoices()[0]['tutar_kurus'],22000)

    def test_concurrent_generation_across_clients(self):
        self.sub()
        managers = [VeritabaniYoneticisi(self.db.name) for _ in range(4)]
        try:
            services = [OdemeYoneticisi(db,self.s.today) for db in managers]
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda service:service.generate_invoices(),services))
            self.assertEqual(self.db.db.invoices.count_documents({}),3)
        finally:
            for db in managers: db.close()

    def test_concurrent_payment_has_one_winner(self):
        key=self.inv()
        def pay(_):
            try:
                self.s.mark_paid(key)
                return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(pay,range(4))),1)
        self.assertEqual(check_integrity(self.db),[])

    def test_no_sql_injection_and_escaped_regex(self):
        self.inv('Normal fatura')
        with self.assertRaises(ValueError): self.s.invoices(search={'$ne':''})
        with self.assertRaises(ValueError): self.s.invoices(category_id={'$ne':None})
        self.assertEqual(self.s.invoices(search='.*'),[])
        self.inv('Özel .* fatura')
        self.assertEqual(len(self.s.invoices(search='.*')),1)

    def test_connection_failure_is_safe(self):
        with self.assertRaises(DatabaseError) as caught:
            VeritabaniYoneticisi('fatura_test_unreachable',uri='mongodb://127.0.0.1:1/',timeout_ms=500)
        self.assertNotIn('mongodb://',str(caught.exception))

    def test_remote_connection_requires_auth_and_tls(self):
        for uri in ('mongodb://example.com/','mongodb://user:secret@example.com/'):
            with self.assertRaises(ValueError): configuration(uri,'fatura_test_remote')
        with self.assertRaises(ValueError): configuration('mongodb://127.0.0.1/','admin')

    def test_category_creation_and_report(self):
        category = self.s.add_category('Özel Eğitim')
        self.assertEqual(category,self.s.add_category('özel eğitim'))
        self.s.add_invoice(Fatura('Kitap',category,25000,'2026-10-20'))
        self.assertEqual(self.s.category_report(2026,10),[{'kategori':'Özel Eğitim','toplam':25000}])

    def test_csv_formula_escape_and_pdf(self):
        self.inv('=1+1')
        path = Path(self.tmp.name)/'rapor.csv'
        self.s.export_invoices(path)
        with path.open(encoding='utf-8-sig',newline='') as handle:
            self.assertEqual(list(csv.reader(handle,delimiter=';'))[1][0],"'=1+1")
        pdf = Path(self.tmp.name)/'rapor.pdf'
        self.assertEqual(self.s.export_pdf(pdf,'2026-10-01','2026-10-31'),1)
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF-'))
        self.assertGreater(pdf.stat().st_size,5000)

    def test_backup_restore_requires_confirmation_and_matching_database(self):
        self.inv()
        path=backup_database(self.db,self.tmp.name)
        self.inv('Sonradan eklendi')
        with self.assertRaises(ValueError): restore_database(self.db,path,'yanlis',self.tmp.name)
        self.assertEqual(len(self.s.invoices()),2)
        safety=restore_database(self.db,path,self.db.name,self.tmp.name)
        self.assertTrue(safety.is_file())
        self.assertEqual(len(self.s.invoices()),1)
        other=VeritabaniYoneticisi('fatura_test_'+uuid4().hex)
        try:
            with self.assertRaises(ValueError): restore_database(other,path,other.name,self.tmp.name)
        finally:
            other.client.drop_database(other.name)
            other.close()

    def test_backup_integrity(self):
        path=backup_database(self.db,self.tmp.name)
        with gzip.open(path,'rt',encoding='utf-8') as handle: envelope=json_util.loads(handle.read())
        envelope['payload']='tampered'
        with gzip.open(path,'wt',encoding='utf-8') as handle:handle.write(json_util.dumps(envelope))
        with self.assertRaises(ValueError): read_backup(path)

    def test_demo_rejects_user_database(self):
        self.inv()
        with self.assertRaises(ValueError): seed_demo(self.db,reset=True)
        self.assertEqual(len(self.s.invoices()),1)

    def sqlite_fixture(self,duplicate=False):
        path=Path(self.tmp.name)/'legacy.sqlite3'
        with closing(sqlite3.connect(path)) as c, c:
            c.executescript('''CREATE TABLE kategoriler(id INTEGER,ad TEXT);
                CREATE TABLE abonelikler(id INTEGER,ad TEXT,kategori_id INTEGER,tutar_kurus INTEGER,odeme_gunu INTEGER,baslangic_tarihi TEXT,aktif INTEGER,aciklama TEXT);
                CREATE TABLE faturalar(id INTEGER,baslik TEXT,kategori_id INTEGER,tutar_kurus INTEGER,son_odeme_tarihi TEXT,abonelik_id INTEGER,aciklama TEXT);
                CREATE TABLE odemeler(id INTEGER,fatura_id INTEGER,tutar_kurus INTEGER,odeme_tarihi TEXT);
                CREATE TABLE atlanan_faturalar(abonelik_id INTEGER,son_odeme_tarihi TEXT);
                CREATE TABLE ayarlar(anahtar TEXT,deger TEXT);
                INSERT INTO kategoriler VALUES(1,'İnternet');
                INSERT INTO abonelikler VALUES(1,'Ev interneti',1,15000,20,'2026-01-01',1,'Açıklama');
                INSERT INTO faturalar VALUES(1,'Ev interneti',1,15000,'2026-09-20',1,'Eski kayıt');
                INSERT INTO odemeler VALUES(1,1,15000,'2026-09-18');
                INSERT INTO atlanan_faturalar VALUES(1,'2026-08-20');
                INSERT INTO ayarlar VALUES('hatirlatma_gun','3');''')
            if duplicate:c.execute("INSERT INTO faturalar VALUES(2,'İkinci',1,15000,'2026-09-25',1,'')")
        return path

    def test_migration_idempotent_and_preserves_values_relations(self):
        path=self.sqlite_fixture()
        first=migrate(path,self.db,self.tmp.name)
        self.assertEqual(first['status'],'completed')
        self.assertTrue(first['verified'])
        self.assertTrue(Path(first['source_backup']).exists())
        self.assertTrue(path.exists())
        row=self.s.invoices()[0]
        self.assertEqual((row['tutar_kurus'],row['durum'],row['son_odeme_tarihi'],row['odeme_tarihi']), (15000,'Ödendi','2026-09-20','2026-09-18'))
        second=migrate(path,self.db,self.tmp.name)
        self.assertTrue(second['already_migrated'])
        self.assertEqual(len(self.s.invoices()),1)
        self.assertEqual(check_integrity(self.db),[])

    def test_migration_reports_ambiguous_duplicate_without_writes(self):
        result=migrate(self.sqlite_fixture(True),self.db,self.tmp.name)
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(result['conflicts'])
        self.assertEqual(self.s.invoices(),[])


if __name__=='__main__':
    unittest.main()
