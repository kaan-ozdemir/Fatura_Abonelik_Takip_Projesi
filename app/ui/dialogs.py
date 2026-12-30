"""Designer formlarına bağlı abonelik ve fatura giriş pencereleri."""
from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QMessageBox
from ..models import Abonelik, Fatura, to_cents
from .forms import load_dialog
from .theme import find_data


class RecordDialog(QDialog):
    def __init__(self, title, filename, parent=None):
        super().__init__(parent)
        load_dialog(self, filename)
        self.setWindowTitle(title)
        self.buttons.button(QDialogButtonBox.Save).setText('Kaydet')
        self.buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.try_accept)

    def try_accept(self):
        try:
            self.result_model = self.build_model()
            self.result_model.validate()
            self.accept()
        except ValueError as exc:
            QMessageBox.warning(self, 'Eksik veya hatalı bilgi', str(exc))


class AbonelikDialog(RecordDialog):
    def __init__(self, categories, existing=None, parent=None):
        super().__init__('Abonelik Düzenle' if existing else 'Yeni Abonelik', 'abonelik_dialog.ui', parent)
        for category in categories:
            self.category.addItem(category['ad'], category['id'])
        for index, value in enumerate(['active', 'paused', 'cancelled']):
            self.state.setItemData(index, value)
        for index, value in enumerate(['monthly', 'yearly']):
            self.cycle.setItemData(index, value)
        self.name.setText(existing['ad'] if existing else '')
        self.amount.setValue(existing['tutar_kurus'] / 100 if existing else 0)
        self.day.setValue(existing['odeme_gunu'] if existing else QDate.currentDate().day())
        self.start.setDate(QDate.fromString(existing['baslangic_tarihi'], 'yyyy-MM-dd') if existing else QDate.currentDate())
        if existing:
            self.category.setCurrentIndex(find_data(self.category, existing['kategori_id']))
            self.state.setCurrentIndex(self.state.findData(existing.get('durum', 'active')))
            self.cycle.setCurrentIndex(self.cycle.findData(existing.get('periyot', 'monthly')))
            self.note.setPlainText(existing['aciklama'])

    def build_model(self):
        return Abonelik(ad=self.name.text(),kategori_id=self.category.currentData(),
            tutar_kurus=to_cents(str(self.amount.value())),odeme_gunu=self.day.value(),
            baslangic_tarihi=self.start.date().toString('yyyy-MM-dd'),
            aktif=self.state.currentData()=='active', durum=self.state.currentData(),
            periyot=self.cycle.currentData(), aciklama=self.note.toPlainText())



class FaturaDialog(RecordDialog):
    def __init__(self, categories, existing=None, parent=None):
        super().__init__('Fatura Düzenle' if existing else 'Yeni Fatura', 'fatura_dialog.ui', parent)
        for category in categories:
            self.category.addItem(category['ad'], category['id'])
        self.name.setText(existing['baslik'] if existing else '')
        self.amount.setValue(existing['tutar_kurus'] / 100 if existing else 0)
        self.due.setDate(QDate.fromString(existing['son_odeme_tarihi'], 'yyyy-MM-dd') if existing else QDate.currentDate())
        if existing:
            self.category.setCurrentIndex(find_data(self.category, existing['kategori_id']))
            self.note.setPlainText(existing['aciklama'])

    def build_model(self):
        return Fatura(baslik=self.name.text(),kategori_id=self.category.currentData(),
                      tutar_kurus=to_cents(str(self.amount.value())),
                      son_odeme_tarihi=self.due.date().toString('yyyy-MM-dd'),
                      aciklama=self.note.toPlainText())
