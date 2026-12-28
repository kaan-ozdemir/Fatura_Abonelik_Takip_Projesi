"""Bütçe, özel kategori, yedek ve açık onaylı geri yükleme."""
from PyQt5.QtCore import QDate,Qt, pyqtSignal
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QLabel, QDateEdit,
    QDoubleSpinBox, QPushButton, QLineEdit, QFileDialog, QInputDialog, QMessageBox,
    QCheckBox,QSpinBox,QHBoxLayout,QScrollArea)
from datetime import datetime
from ..backup import backup_database, restore_database
from ..models import to_cents
from .theme import title
from .tasks import run_task


class SettingsPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, service):
        super().__init__()
        self.service = service
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content=QWidget()
        content.setObjectName('settingsContent')
        content.setStyleSheet('QWidget#settingsContent {background: #f4f7fc;}')
        scroll.setWidget(content)
        outer.addWidget(scroll)
        root = QVBoxLayout(content)
        root.setContentsMargins(0,0,0,0)
        root.addWidget(title('Ayarlar', 'Bütçe, kategoriler ve verilerinizin yedeği'))
        self.database_label = QLabel('Veritabanı: ' + service.db.name)
        root.addWidget(self.database_label)
        form = QFormLayout()
        self.month = QDateEdit()
        self.month.setDate(QDate.currentDate())
        self.month.setDisplayFormat('MMMM yyyy')
        self.month.setCalendarPopup(True)
        self.amount = QDoubleSpinBox()
        self.amount.setDecimals(2)
        self.amount.setRange(0, 1_000_000)
        self.amount.setSuffix(' ₺')
        save = QPushButton('Bütçeyi kaydet')
        save.setObjectName('primary')
        save.clicked.connect(self.save_budget)
        form.addRow('Bütçe ayı', self.month)
        form.addRow('Aylık limit (0: kapalı)', self.amount)
        form.addRow('', save)
        self.category = QLineEdit()
        self.category.setPlaceholderText('Özel kategori adı')
        add = QPushButton('Kategori ekle')
        add.clicked.connect(self.add_category)
        form.addRow('Yeni kategori', self.category)
        form.addRow('', add)
        self.reminder_days=QSpinBox()
        self.reminder_days.setRange(0,30)
        self.reminder_days.setSuffix(' gün')
        form.addRow('Panelde yaklaşan ödeme aralığı',self.reminder_days)
        reminder_row=QHBoxLayout()
        self.reminder_checks={}
        for value,label in [(7,'7 gün kala'),(3,'3 gün kala'),(1,'1 gün kala'),(0,'Ödeme günü')]:
            checkbox=QCheckBox(label)
            self.reminder_checks[value]=checkbox
            reminder_row.addWidget(checkbox)
        form.addRow('Açılış bildirimleri',reminder_row)
        self.reminder_overdue=QCheckBox('Geciken ödemeleri bildir')
        form.addRow('',self.reminder_overdue)
        reminder_save=QPushButton('Hatırlatma tercihlerini kaydet')
        reminder_save.clicked.connect(self.save_reminders)
        form.addRow('',reminder_save)
        self.last_backup_label=QLabel('Henüz doğrulanmış yedek yok.')
        self.last_backup_label.setTextFormat(Qt.PlainText)
        self.last_backup_label.setWordWrap(True)
        form.addRow('Son başarılı yedek',self.last_backup_label)
        backup = QPushButton('Veritabanını yedekle')
        backup.clicked.connect(self.backup)
        restore = QPushButton('Yedekten geri yükle…')
        restore.setObjectName('danger')
        restore.clicked.connect(self.restore)
        form.addRow('Veri güvenliği', backup)
        form.addRow('', restore)
        root.addLayout(form)
        self.status = QLabel('Yedekler yalnızca uygulama verilerini içerir. Bağlantı parolaları yedeğe dahil edilmez.')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        about = QLabel('Kaan Özdemir · Kütahya Dumlupınar Üniversitesi\nYazılım Mühendisliği · Görsel Programlama dönem projesi')
        root.addWidget(about)
        root.addStretch()
        self.month.dateChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        year, month = self.month.date().year(), self.month.date().month()
        self._version=getattr(self,'_version',0)+1
        version=self._version
        def fetch():
            return self.service.budget_summary(year,month),self.service.reminder_preferences(),self.service.last_backup()
        def render(result):
            if version!=self._version:return
            budget,preferences,last=result
            self.amount.setValue(budget['butce']/100)
            self.reminder_days.setValue(preferences['days'])
            for days,checkbox in self.reminder_checks.items():checkbox.setChecked(days in preferences['milestones'])
            self.reminder_overdue.setChecked(preferences['overdue'])
            self.last_backup_label.setText(
                datetime.fromisoformat(last['completed_at']).astimezone().strftime('%d.%m.%Y %H:%M')+' · '+last['file_name']
                if last else 'Henüz doğrulanmış yedek yok.')
        run_task(self,fetch,render)

    def save_reminders(self):
        days=self.reminder_days.value()
        milestones=[day for day,checkbox in self.reminder_checks.items() if checkbox.isChecked()]
        overdue=self.reminder_overdue.isChecked()
        run_task(self,lambda:self.service.set_reminder_preferences(days,milestones,overdue),self.saved,busy=True)

    def save_budget(self):
        year, month = self.month.date().year(), self.month.date().month()
        amount = to_cents(str(self.amount.value())) if self.amount.value() else 0
        run_task(self, lambda: self.service.set_budget(year, month, amount), self.saved, busy=True)

    def add_category(self):
        name = self.category.text()
        run_task(self, lambda: self.service.add_category(name), self.saved, busy=True)

    def saved(self, _=None):
        self.status.setText('İşlem başarıyla kaydedildi.')
        self.category.clear()
        self.changed.emit()

    def backup(self):
        directory = QFileDialog.getExistingDirectory(self, 'Yedeğin kaydedileceği klasör')
        if directory:
            def done(path):
                self.status.setText('Yedek doğrulandı: '+str(path))
                self.refresh()
            run_task(self, lambda: backup_database(self.service.db, directory),done,busy=True)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Geri yüklenecek yedek', '', 'FATURA+ yedeği (*.json.gz)')
        if not path:
            return
        confirmation, ok = QInputDialog.getText(self, 'Geri yükleme onayı',
            'Mevcut veriler önce yedeklenecek. Seçili veritabanının içeriği değişecek.\nOnaylamak için şu veritabanı adını yazın:\n' + self.service.db.name)
        if ok:
            def done(safety):
                self.status.setText('Geri yükleme tamamlandı. Önceki verilerin yedeği: ' + str(safety))
                self.changed.emit()
            run_task(self, lambda: restore_database(self.service.db, path, confirmation), done, busy=True)
