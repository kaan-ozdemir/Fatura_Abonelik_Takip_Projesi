"""Arayüze bağımlı olmayan iş kuralları testleri."""
import csv
import sys
from datetime import date
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.models import Abonelik,Fatura,to_cents,tl
from app.database import VeritabaniYoneticisi
from app.services import OdemeYoneticisi


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=VeritabaniYoneticisi('fatura_test_' + uuid4().hex)
        self.service=OdemeYoneticisi(self.db,today=date(2026,10,14))
        self.service.set_reminder_days(3)
        self.category=self.service.categories()[0]['id']

    def tearDown(self):
        self.db.client.drop_database(self.db.name)
        self.db.close()
        self.tmp.cleanup()

    def invoice(self,name='Elektrik',when='2026-10-16',amount=32050):
        return self.service.add_invoice(Fatura(name,self.category,amount,when))

    def test_money(self):
        self.assertEqual(to_cents('99,99'),9999)
        self.assertEqual(to_cents('1.005'),101)
        self.assertEqual(tl(123456),'1.234,56 ₺')
        for value in ('-1', '0', 'abc', 'Infinity'):
            with self.assertRaises(ValueError): to_cents(value)

    def test_validation(self):
        for bad in (Fatura('',self.category,500,'2026-10-10'),
                    Fatura('Su',self.category,0,'2026-10-10'),
                    Fatura('Su',self.category,100,'2026-02-30')):
            with self.assertRaises(ValueError): bad.validate()

    def test_invoice_crud_and_status(self):
        number=self.invoice()
        self.assertEqual(self.service.invoice(number)['baslik'],'Elektrik')
        self.service.update_invoice(number,Fatura('Doğalgaz',self.category,40000,'2026-10-10'))
        self.assertEqual(self.service.invoices()[0]['durum'],'Gecikti')
        self.service.mark_paid(number,'2026-10-14')
        self.assertEqual(self.service.invoices()[0]['durum'],'Ödendi')
        self.assertEqual(self.service.invoices()[0]['odeme_tarihi'],'2026-10-14')
        with self.assertRaises(ValueError):
            self.service.update_invoice(number,Fatura('x',self.category,400,'2026-10-10'))
        self.service.undo_payment(number)
        self.assertEqual(self.service.invoices()[0]['durum'],'Gecikti')
        self.service.delete_invoice(number)
        self.assertEqual(len(self.service.invoices()),0)

    def test_mark_paid_cannot_duplicate_or_use_future(self):
        num=self.invoice()
        with self.assertRaises(ValueError): self.service.mark_paid(num,'2026-11-01')
        self.service.mark_paid(num)
        with self.assertRaises(ValueError): self.service.mark_paid(num)

    def test_reminders(self):
        for days in (1,3,4,-1):
            self.invoice(str(days),date.fromordinal(date(2026,10,14).toordinal()+days).isoformat())
        self.assertEqual(len(self.service.reminders()),3)
        self.service.set_reminder_days(4)
        self.assertEqual(len(self.service.reminders()),4)
        with self.assertRaises(ValueError): self.service.set_reminder_days(31)

    def test_filtering_multiple_criteria(self):
        self.invoice('Su','2026-10-12')
        pay=self.invoice('İnternet','2026-10-19')
        self.service.mark_paid(pay)
        self.assertEqual(len(self.service.invoices(search='su',status='Gecikti')),1)
        self.assertEqual(len(self.service.invoices(status='Ödendi',start='2026-10-15')),1)
        self.assertEqual(len(self.service.invoices(status='Ödendi',end='2026-10-15')),0)

    def test_month_summary_and_category(self):
        a=self.invoice('F1','2026-10-05',10000)
        self.invoice('F2','2026-10-08',20000)
        self.service.mark_paid(a)
        r=self.service.monthly_summary(2026,10)
        self.assertEqual(r,{'toplam':30000,'odenen':10000,'kalan':20000,'adet':2})
        self.assertEqual(self.service.category_report(2026,10)[0]['toplam'],30000)
        self.assertEqual(len(self.service.monthly_trend(6,2026,10)),6)

    def test_subscription_generation_day_31_and_idempotence(self):
        subs=Abonelik('Spotify',self.category,9999,31,'2026-09-01')
        key=self.service.add_subscription(subs)
        inv=self.service.invoices(search='Spotify')
        self.assertEqual([r['son_odeme_tarihi'] for r in inv],
            ['2026-09-30','2026-10-31','2026-11-30'])
        self.service.generate_invoices()
        self.assertEqual(len(self.service.invoices(search='Spotify')),3)
        self.service.update_subscription(key,Abonelik('Spotify',self.category,10999,28,'2026-09-01'))
        invoices=self.service.invoices(search='Spotify')
        self.assertIn('2026-10-28',[r['son_odeme_tarihi'] for r in invoices])
        self.assertNotIn('2026-10-31',[r['son_odeme_tarihi'] for r in invoices])

    def test_subscription_start_later_and_pause(self):
        sub=Abonelik('Netflix',self.category,20000,12,'2026-10-14')
        id=self.service.add_subscription(sub)
        self.assertEqual([r['son_odeme_tarihi'] for r in self.service.invoices()],['2026-11-12'])
        self.service.update_subscription(id,Abonelik('Netflix',self.category,20000,12,'2026-10-14',aktif=False))
        self.assertEqual(self.service.invoices(),[])

    def test_delete_subscription_preserves_history(self):
        num=self.service.add_subscription(Abonelik('Ev',self.category,1000,10,'2026-10-01'))
        invoice=self.service.invoices(search='Ev')[1]
        self.service.mark_paid(invoice['id'])
        self.service.delete_subscription(num)
        self.assertEqual(self.service.subscriptions(),[])
        self.assertEqual(len(self.service.invoices(search='Ev')),2)
        self.assertEqual(len(self.service.invoices(status='Ödendi')),1)

    def test_deleted_auto_invoice_is_not_regenerated(self):
        self.service.add_subscription(Abonelik('Dijital',self.category,12000,20,'2026-10-01'))
        record=self.service.invoices(search='Dijital')[0]
        with self.assertRaises(ValueError):
            self.service.update_invoice(record['id'],Fatura('Yenisi',self.category,500,'2026-10-20'))
        self.service.delete_invoice(record['id'])
        self.service.generate_invoices()
        self.assertNotIn('2026-10-20',[r['son_odeme_tarihi'] for r in self.service.invoices(search='Dijital')])

    def test_csv_export(self):
        self.invoice('Fatura1')
        f=Path(self.tmp.name)/'export.csv'
        self.assertEqual(self.service.export_invoices(f),1)
        with open(f,encoding='utf-8-sig',newline='') as fp:
            rows=list(csv.reader(fp,delimiter=';'))
        self.assertEqual(rows[1][0],'Fatura1')
        self.assertEqual(rows[1][2],'320,50')


if __name__=='__main__': unittest.main()
