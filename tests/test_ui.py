"""Qt bileşenleri gerçek event loop ve ayrı MongoDB ile çalıştırılır."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'minimal')
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
import unittest
from uuid import uuid4
from PyQt5.QtCore import QDate, QThread, QThreadPool, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox
from app.database import VeritabaniYoneticisi
from app.models import Abonelik, Fatura
from app.services import OdemeYoneticisi
from app.ui.main_window import MainWindow
from app.ui.dialogs import AbonelikDialog, FaturaDialog
from app.ui.theme import find_data


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.messages = []
        cls.old_warning, cls.old_info, cls.old_question = QMessageBox.warning, QMessageBox.information, QMessageBox.question
        QMessageBox.warning = lambda *args: cls.messages.append(args[2])
        QMessageBox.information = lambda *args: None
        QMessageBox.question = lambda *args: QMessageBox.Yes

    @classmethod
    def tearDownClass(cls):
        QMessageBox.warning, QMessageBox.information, QMessageBox.question = cls.old_warning, cls.old_info, cls.old_question

    def setUp(self):
        self.messages.clear()
        self.db = VeritabaniYoneticisi('fatura_test_ui_' + uuid4().hex)
        self.service = OdemeYoneticisi(self.db)
        self.category = self.service.categories()[0]['id']
        self.key = self.service.add_invoice(Fatura('Elektrik', self.category, 12550, (date.today()+timedelta(days=1)).isoformat()))
        self.win = MainWindow(self.service)
        self.win.show()
        self.drain()

    def drain(self):
        limit = time.monotonic() + 12
        while time.monotonic() < limit:
            self.app.processEvents()
            jobs = any(getattr(w, '_jobs', None) for w in [self.win, *self.win.pages])
            if not jobs and not QThreadPool.globalInstance().activeThreadCount():
                self.app.processEvents()
                return
            QTest.qWait(15)
        self.fail('Qt arka plan işlemleri zamanında tamamlanmadı.')

    def tearDown(self):
        self.drain()
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()
        self.db.client.drop_database(self.db.name)
        self.db.close()
        self.assertEqual(self.messages, [])

    def test_all_five_screens_navigation_and_graphics(self):
        for index, button in enumerate(self.win.buttons):
            QTest.mouseClick(button, Qt.LeftButton)
            self.drain()
            self.assertEqual(self.win.pageStack.currentIndex(), index)
            self.assertFalse(self.win.pages[index].grab().isNull())
        self.assertEqual(len(self.win.pages[3].figure.axes), 4)

    def test_background_result_returns_to_gui_thread(self):
        from app.ui.tasks import run_task
        observed=[]
        run_task(self.win,lambda:QThread.currentThread() is self.app.thread(),
                 lambda ran_on_gui:observed.append((ran_on_gui,QThread.currentThread() is self.app.thread())))
        self.drain()
        self.assertEqual(observed,[(False,True)])

    def test_worker_and_callback_errors_are_reported_without_native_abort(self):
        from app.ui.tasks import run_task
        from pymongo.errors import ServerSelectionTimeoutError
        def fail():
            raise ServerSelectionTimeoutError('mongodb://hidden-secret@example.com')
        run_task(self.win,fail)
        self.drain()
        self.assertEqual(len(self.messages),1)
        self.assertNotIn('hidden-secret',self.messages[0])
        self.messages.clear()
        def invalid_callback(_):
            raise ValueError('Test doğrulama hatası')
        run_task(self.win,lambda:1,invalid_callback)
        self.drain()
        self.assertEqual(self.messages,['Test doğrulama hatası'])
        self.messages.clear()

    def test_invoice_payment_undo_and_delete_buttons(self):
        page=self.win.pages[2]
        self.win.go(2)
        self.drain()
        page.table.selectRow(0)
        QTest.mouseClick(page.pay, Qt.LeftButton)
        self.drain()
        self.assertEqual(self.service.invoice(self.key)['durum'], 'Ödendi')
        page.table.selectRow(0)
        QTest.mouseClick(page.pay, Qt.LeftButton)
        self.drain()
        self.assertEqual(self.service.invoice(self.key)['durum'], 'Bekliyor')
        page.table.selectRow(0)
        page.delete()
        self.drain()
        self.assertIsNone(self.service.invoice(self.key))

    def test_turkish_search_and_status_filters(self):
        self.service.add_invoice(Fatura('İnternet', self.category, 10000, date.today().isoformat()))
        page=self.win.pages[2]
        page.search.setText('internet')
        self.drain()
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0,0).text(),'İnternet')
        page.status.setCurrentIndex(page.status.findData('Ödendi'))
        self.drain()
        self.assertEqual(page.table.rowCount(),0)

    def test_invoice_quick_filters_combine_search_category_and_unpaid_status(self):
        self.service._fake_today=date(2026,12,28)
        other_category=self.service.add_category('Hızlı filtre diğer kategorisi')
        records={}
        for name,due,category in [
                ('Geciken','2026-12-01',self.category),('Bugün','2026-12-28',self.category),
                ('Sınır','2027-01-04',self.category),('Dışarı','2027-01-05',self.category),
                ('Ödenen','2026-12-30',self.category),('Diğer','2026-12-29',other_category)]:
            records[name]=self.service.add_invoice(Fatura('Hızlı '+name,category,10000,due))
        self.service.mark_paid(records['Ödenen'])
        page=self.win.pages[2]
        self.win.go(2)
        page.search.setText('Hızlı')
        page.category.setCurrentIndex(find_data(page.category,self.category))
        QTest.mouseClick(page.quick_buttons['month'],Qt.LeftButton)
        self.drain()
        self.assertEqual({r['id'] for r in page.current_rows},{records[k] for k in ('Geciken','Bugün','Ödenen')})
        QTest.mouseClick(page.quick_buttons['overdue'],Qt.LeftButton)
        self.drain()
        self.assertEqual({r['id'] for r in page.current_rows},{records['Geciken']})
        self.assertFalse(page.period.isChecked())
        QTest.mouseClick(page.quick_buttons['upcoming'],Qt.LeftButton)
        self.drain()
        self.assertEqual({r['id'] for r in page.current_rows},{records['Bugün'],records['Sınır']})
        self.assertEqual(page.search.text(),'Hızlı')
        self.assertEqual(page.category.currentData(),self.category)
        self.assertTrue(page.quick_buttons['upcoming'].isChecked())
        self.assertFalse(page.quick_buttons['month'].isChecked())
        self.assertFalse(page.quick_buttons['overdue'].isChecked())
        QTest.mouseClick(page.clear_filters_button,Qt.LeftButton)
        self.drain()
        self.assertEqual(len(page.current_rows),7)
        self.assertEqual(page.search.text(),'')
        self.assertIsNone(page.category.currentData())
        self.assertFalse(any(b.isChecked() for b in page.quick_buttons.values()))

    def test_quick_filter_leap_month_year_boundary_and_manual_changes(self):
        page=self.win.pages[2]
        self.service._fake_today=date(2028,2,15)
        page.apply_quick_filter('month')
        self.drain()
        self.assertEqual((page.filters()['start'],page.filters()['end']),('2028-02-01','2028-02-29'))
        self.assertTrue(page.quick_buttons['month'].isChecked())
        page.end.setDate(QDate(2028,2,28))
        self.drain()
        self.assertFalse(page.quick_buttons['month'].isChecked())
        self.service._fake_today=date(2026,12,31)
        page.apply_quick_filter('upcoming')
        self.drain()
        self.assertEqual((page.filters()['start'],page.filters()['end']),('2026-12-31','2027-01-07'))

    def test_category_selection_is_preserved_when_categories_reload(self):
        page=self.win.pages[2]
        page.category.setCurrentIndex(find_data(page.category,self.category))
        self.win.refresh_all()
        self.drain()
        self.assertEqual(page.category.currentData(),self.category)
        existing=self.service.invoice(self.key)
        dialog=FaturaDialog(self.service.cached_categories(),existing=existing,parent=self.win)
        self.assertEqual(dialog.build_model().kategori_id,self.category)
        dialog.deleteLater()

    def test_invoice_details_refresh_after_edit_payment_and_undo(self):
        page=self.win.pages[2]
        self.win.go(2)
        self.drain()
        page.table.selectRow(0)
        self.assertEqual(page.detail_labels['tutar'].text(),'125,50 ₺')
        self.assertEqual(page.detail_labels['kaynak'].text(),'Manuel fatura')
        self.assertEqual(page.detail_labels['odeme'].text(),'Henüz ödenmedi')
        note='Açıklama: <b>bu bir metindir</b>\nİkinci satır'
        self.service.update_invoice(self.key,Fatura('<b>Telefon</b>',self.category,20000,date.today().isoformat(),note))
        page.refresh()
        self.drain()
        self.assertEqual(page.selected(False)['id'],self.key)
        self.assertEqual(page.detail_title.text(),'<b>Telefon</b>')
        self.assertEqual(page.detail_title.textFormat(),Qt.PlainText)
        self.assertEqual(page.detail_note.toPlainText(),note)
        self.assertIn('Bugün son gün',page.detail_labels['vade'].text())
        QTest.mouseClick(page.pay,Qt.LeftButton)
        self.drain()
        self.assertEqual(page.detail_status.text(),'Ödendi')
        self.assertIn('200,00 ₺',page.detail_labels['odeme'].text())
        self.assertIn('Ödeme tamamlandı',page.detail_labels['vade'].text())
        QTest.mouseClick(page.pay,Qt.LeftButton)
        self.drain()
        self.assertEqual(page.detail_status.text(),'Bekliyor')
        self.assertEqual(page.detail_labels['odeme'].text(),'Henüz ödenmedi')

    def test_invoice_selection_survives_row_reordering_and_clears_when_filtered_out(self):
        page=self.win.pages[2]
        self.win.go(2)
        self.drain()
        page.table.selectRow(0)
        self.service.add_invoice(Fatura('Önce gelen',self.category,10000,(date.today()-timedelta(days=2)).isoformat()))
        page.refresh()
        self.drain()
        self.assertEqual(page.selected(False)['id'],self.key)
        self.assertEqual(page.table.currentRow(),1)
        page.search.setText('Önce gelen')
        self.drain()
        self.assertIsNone(page.selected(False))
        self.assertTrue(page.detail_body.isHidden())
        self.assertFalse(page.detail_hint.isHidden())
        self.assertFalse(page.pay.isEnabled())
        self.assertEqual(page.detail_note.toPlainText(),'')
        page.focus_invoice(self.key)
        self.drain()
        self.assertEqual(page.selected(False)['id'],self.key)
        self.assertEqual(page.detail_title.text(),'Elektrik')

    def test_invoice_details_show_subscription_source_and_scroll_long_notes(self):
        key=self.service.add_subscription(Abonelik('Örnek abonelik',self.category,15000,28,date.today().replace(day=1).isoformat()))
        automatic=next(r for r in self.service.invoices() if r['abonelik_id']==key)
        page=self.win.pages[2]
        self.win.go(2)
        page.focus_invoice(automatic['id'])
        self.drain()
        self.assertEqual(page.detail_labels['kaynak'].text(),'Örnek abonelik')
        self.assertEqual(page.detail_labels['donem'].text(),automatic['donem'])
        self.assertEqual(page.detail_note.toPlainText(),'Abonelikten otomatik oluşturuldu')
        note='Uzun açıklama\n'*200
        self.service.update_invoice(self.key,Fatura('Uzun açıklamalı',self.category,12550,date.today().isoformat(),note))
        page.focus_invoice(self.key)
        self.drain()
        self.assertEqual(page.detail_note.toPlainText(),note.strip())
        self.assertLessEqual(page.detail_note.height(),48)

    def test_invoice_details_fit_inside_small_window_with_scrolling(self):
        page = self.win.pages[2]
        self.win.resize(1000, 680)
        self.win.go(2)
        page.focus_invoice(self.key)
        self.drain()
        QTest.qWait(50)
        self.app.processEvents()
        self.assertEqual(self.win.height(), 680)
        self.assertGreaterEqual(page.detail_note.height(), 36)
        self.assertLessEqual(page.detail_note.geometry().bottom(), page.detail_body.height())
        for label in page.detail_labels.values():
            self.assertLessEqual(label.geometry().bottom(), page.detail_body.height())
        page.content_scroll.ensureWidgetVisible(page.detail_note)
        self.app.processEvents()
        self.assertGreater(page.content_scroll.verticalScrollBar().maximum(), 0)

    def test_subscription_form_yearly_state_and_validation(self):
        dialog=AbonelikDialog(self.service.cached_categories(),parent=self.win)
        dialog.name.setText('Adobe')
        dialog.amount.setValue(123.45)
        dialog.cycle.setCurrentIndex(dialog.cycle.findData('yearly'))
        dialog.state.setCurrentIndex(dialog.state.findData('paused'))
        model=dialog.build_model()
        model.validate()
        self.assertEqual((model.tutar_kurus,model.periyot,model.state),(12345,'yearly','paused'))
        key=self.service.add_subscription(model)
        self.win.refresh_all()
        self.drain()
        self.assertEqual(self.win.pages[1].table.rowCount(),1)
        self.assertEqual(self.service.subscription(key)['durum'],'paused')
        dialog.deleteLater()

    def test_invoice_form_and_budget_category_settings(self):
        dialog=FaturaDialog(self.service.cached_categories(),parent=self.win)
        dialog.name.setText('Telefon')
        dialog.amount.setValue(99.99)
        model=dialog.build_model()
        model.validate()
        self.assertEqual(model.tutar_kurus,9999)
        page=self.win.pages[4]
        page.amount.setValue(1000)
        page.save_budget()
        self.drain()
        self.assertIn('1.000,00',self.win.pages[0].budget_text.text())
        page.category.setText('Sunum kategorisi')
        page.add_category()
        self.drain()
        self.assertGreaterEqual(self.win.pages[2].category.findText('Sunum kategorisi'),0)
        dialog.deleteLater()

    def test_reminder_preferences_and_backup_date_in_settings(self):
        from app.backup import backup_database
        page=self.win.pages[4]
        page.reminder_days.setValue(7)
        for day,checkbox in page.reminder_checks.items():checkbox.setChecked(day in (3,0))
        page.reminder_overdue.setChecked(False)
        page.save_reminders()
        self.drain()
        self.assertEqual(self.service.reminder_preferences(),{'days':7,'milestones':[3,0],'overdue':False})
        with tempfile.TemporaryDirectory() as folder:
            path=backup_database(self.db,folder)
            page.refresh()
            self.drain()
            self.assertIn(path.name,page.last_backup_label.text())

    def test_dashboard_next_payment_and_three_budget_series(self):
        self.assertIn('Elektrik',self.win.pages[0].next_payment_label.text())
        reports=self.win.pages[3]
        self.assertEqual([container.get_label() for container in reports.figure.axes[3].containers],
                         ['Bütçe','Yükümlülük','Ödenen'])

    def test_connection_indicator_manual_retry(self):
        self.win.set_connection_state(False)
        QTest.mouseClick(self.win.reconnect_button,Qt.LeftButton)
        self.drain()
        self.assertTrue(self.win.connected)
        self.assertIn('açık',self.win.connection_label.text())

    def test_dashboard_opens_invoice_and_empty_report(self):
        page=self.win.pages[0]
        self.assertGreater(page.table.rowCount(),0)
        page.table.selectRow(0)
        page.open_selected()
        self.drain()
        self.assertEqual(self.win.pageStack.currentIndex(),2)
        self.assertEqual(self.win.pages[2].selected(False)['id'],self.key)
        reports=self.win.pages[3]
        reports.start.setDate(QDate(2000,1,1))
        reports.end.setDate(QDate(2000,1,31))
        self.drain()
        self.assertEqual(reports.count.text(),'0')


if __name__ == '__main__':
    unittest.main()
