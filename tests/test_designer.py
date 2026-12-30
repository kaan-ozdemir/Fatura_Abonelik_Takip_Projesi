"""Designer dosyaları veritabanı ve özel Designer eklentisi olmadan açılabilmeli."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'minimal')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from PyQt5 import uic
from PyQt5.QtWidgets import QApplication, QWidget, QPushButton, QDialogButtonBox, QDialog
from bson import ObjectId
from app.ui import forms
from app.ui.dialogs import AbonelikDialog, FaturaDialog


class DesignerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_forms_open_without_database_or_custom_plugins(self):
        for filename in ('main_window.ui', 'abonelik_dialog.ui', 'fatura_dialog.ui'):
            with self.subTest(filename=filename):
                path = forms.DESIGNER_DIR / filename
                document = ET.parse(path)
                names = [node.get('name') for node in document.iter()
                         if node.tag in ('widget', 'layout', 'spacer')]
                self.assertEqual(len(names), len(set(names)))
                window = uic.loadUi(str(path))
                self.assertIn('#11213b', window.styleSheet())
                if filename == 'main_window.ui':
                    self.assertEqual(window.pageStack.count(), 5)
                    self.assertEqual(window.dashboardPage_table.columnCount(), 5)
                    self.assertEqual(window.invoicesPage_table.columnCount(), 6)
                else:
                    prefix = document.find('widget').get('name') + '_'
                    self.assertEqual(getattr(window, prefix + 'amount').maximum(), 1_000_000)
                    self.assertEqual(len(window.findChildren(QPushButton)), 2)
                window.close()
                window.deleteLater()

    def test_all_five_pages_load_their_controls_from_main_form(self):
        required = {
            'dashboardPage': ('table', 'budget_bar', 'save_days_button'),
            'subscriptionsPage': ('search', 'active', 'add_button'),
            'invoicesPage': ('quick_month', 'detail_note', 'pay'),
            'reportsPage': ('chart_layout', 'months', 'pdf_button'),
            'settingsPage': ('month', 'reminder_7', 'restore_button'),
        }
        for name, fields in required.items():
            with self.subTest(page=name):
                page = QWidget()
                forms.load_page(page, name)
                for field in fields:
                    self.assertIsNotNone(getattr(page, field))
                page.deleteLater()

    def test_designer_edits_are_used_by_the_runtime_page(self):
        document = ET.parse(forms.MAIN_UI)
        button = document.find('.//widget[@name="dashboardPage_save_days_button"]/property[@name="text"]/string')
        button.text = 'Designer duzenlemesi'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'main_window.ui'
            document.write(path, encoding='utf-8', xml_declaration=True)
            page = QWidget()
            with patch.object(forms, 'MAIN_UI', path):
                forms.load_page(page, 'dashboardPage')
            self.assertEqual(page.save_days_button.text(), 'Designer duzenlemesi')
            page.deleteLater()

    def test_dialog_save_and_cancel_buttons_keep_their_actions(self):
        categories = [{'ad': 'Ornek', 'id': ObjectId()}]
        for cls in (AbonelikDialog, FaturaDialog):
            with self.subTest(dialog=cls.__name__):
                dialog = cls(categories)
                self.assertEqual(len(dialog.findChildren(QPushButton)), 2)
                dialog.name.setText('Ornek kayit')
                dialog.amount.setValue(125.50)
                dialog.buttons.button(QDialogButtonBox.Save).click()
                self.assertEqual(dialog.result(), QDialog.Accepted)
                self.assertEqual(dialog.result_model.tutar_kurus, 12550)
                dialog.buttons.button(QDialogButtonBox.Cancel).click()
                self.assertEqual(dialog.result(), QDialog.Rejected)
                dialog.deleteLater()


if __name__ == '__main__':
    unittest.main()
