"""Kullanıcı veri giriş pencereleri."""
from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout, QFormLayout,
    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QDateEdit,
    QCheckBox, QTextEdit, QMessageBox, QLabel)
from ..models import Abonelik, Fatura, to_cents
from .theme import category_combo, find_data


class RecordDialog(QDialog):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(430)
        self.layout_root=QVBoxLayout(self)
        hint=QLabel('Zorunlu alanları doldurup Kaydet’e basınız.')
        hint.setStyleSheet('color: #64748b;')
        self.layout_root.addWidget(hint)
        self.form=QFormLayout()
        self.form.setSpacing(13)
        self.layout_root.addLayout(self.form)
        self.buttons=QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Save).setText('Kaydet')
        self.buttons.button(QDialogButtonBox.Cancel).setText('Vazgeç')
        self.layout_root.addWidget(self.buttons)
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.try_accept)

    def try_accept(self):
        try:
            self.result_model = self.build_model()
            self.result_model.validate()
            self.accept()
        except ValueError as exc:
            QMessageBox.warning(self, 'Eksik veya hatalı bilgi', str(exc))

    def money(self, amount=0):
        f=QDoubleSpinBox()
        f.setDecimals(2)
        f.setRange(0,1_000_000)
        f.setSuffix(' ₺')
        f.setValue(amount/100)
        return f

    def date_field(self, value=None):
        d=QDateEdit()
        d.setCalendarPopup(True)
        d.setDisplayFormat('dd.MM.yyyy')
        d.setDate(QDate.fromString(value,'yyyy-MM-dd') if value else QDate.currentDate())
        return d


class AbonelikDialog(RecordDialog):
    def __init__(self, categories, existing=None, parent=None):
        super().__init__('Abonelik Düzenle' if existing else 'Yeni Abonelik',parent)
        self.name=QLineEdit(existing['ad'] if existing else '')
        self.name.setPlaceholderText('Örn. Netflix, İnternet')
        self.category=category_combo(categories,all_label=None)
        if existing:
            ix=find_data(self.category,existing['kategori_id'])
            self.category.setCurrentIndex(ix)
        self.amount=self.money(existing['tutar_kurus'] if existing else 0)
        self.day=QSpinBox()
        self.day.setRange(1,31)
        self.day.setValue(existing['odeme_gunu'] if existing else QDate.currentDate().day())
        self.start=self.date_field(existing['baslangic_tarihi'] if existing else None)
        self.state=QComboBox()
        for label, value in [('Aktif','active'),('Duraklatılmış','paused'),('İptal edilmiş','cancelled')]:
            self.state.addItem(label,value)
        self.state.setCurrentIndex(self.state.findData(existing.get('durum','active')) if existing else 0)
        self.cycle=QComboBox()
        self.cycle.addItem('Aylık','monthly')
        self.cycle.addItem('Yıllık','yearly')
        self.cycle.setCurrentIndex(self.cycle.findData(existing.get('periyot','monthly')) if existing else 0)
        self.note=QTextEdit(existing['aciklama'] if existing else '')
        self.note.setMaximumHeight(76)
        for title,widget in [('Abonelik adı *',self.name),('Kategori *',self.category),
             ('Aylık tutar *',self.amount),('Ödeme günü *',self.day),
             ('Başlangıç tarihi *',self.start),('Ödeme periyodu',self.cycle),('Durum',self.state),('Açıklama',self.note)]:
            self.form.addRow(title,widget)

    def build_model(self):
        return Abonelik(ad=self.name.text(),kategori_id=self.category.currentData(),
            tutar_kurus=to_cents(str(self.amount.value())),odeme_gunu=self.day.value(),
            baslangic_tarihi=self.start.date().toString('yyyy-MM-dd'),
            aktif=self.state.currentData()=='active', durum=self.state.currentData(),
            periyot=self.cycle.currentData(), aciklama=self.note.toPlainText())


class FaturaDialog(RecordDialog):
    def __init__(self, categories, existing=None, parent=None):
        super().__init__('Fatura Düzenle' if existing else 'Yeni Fatura', parent)
        self.name=QLineEdit(existing['baslik'] if existing else '')
        self.name.setPlaceholderText('Örn. Elektrik faturası')
        self.category=category_combo(categories,all_label=None)
        if existing:
            self.category.setCurrentIndex(find_data(self.category,existing['kategori_id']))
        self.amount=self.money(existing['tutar_kurus'] if existing else 0)
        self.due=self.date_field(existing['son_odeme_tarihi'] if existing else None)
        self.note=QTextEdit(existing['aciklama'] if existing else '')
        self.note.setMaximumHeight(90)
        for title, widget in [('Başlık *',self.name),('Kategori *',self.category),
             ('Tutar *',self.amount),('Son ödeme tarihi *',self.due),('Açıklama',self.note)]:
            self.form.addRow(title,widget)

    def build_model(self):
        return Fatura(baslik=self.name.text(),kategori_id=self.category.currentData(),
                      tutar_kurus=to_cents(str(self.amount.value())),
                      son_odeme_tarihi=self.due.date().toString('yyyy-MM-dd'),
                      aciklama=self.note.toPlainText())
