"""Bütçe, özel kategori, yedek ve açık onaylı geri yükleme."""
from PyQt5.QtCore import QDate, pyqtSignal
from PyQt5.QtWidgets import QWidget, QFileDialog, QInputDialog, QMessageBox
from datetime import datetime
from ..backup import backup_database, restore_database
from ..models import to_cents
from .forms import load_page
from .tasks import run_task


class SettingsPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, service):
        super().__init__()
        self.service = service
        load_page(self, 'settingsPage')
        self.database_label.setText('Veritabanı: ' + service.db.name)
        self.month.setDate(QDate.currentDate())
        self.reminder_checks = {days: getattr(self, 'reminder_' + str(days)) for days in (7, 3, 1, 0)}
        self.save_budget_button.clicked.connect(self.save_budget)
        self.add_category_button.clicked.connect(self.add_category)
        self.save_reminders_button.clicked.connect(self.save_reminders)
        self.backup_button.clicked.connect(self.backup)
        self.restore_button.clicked.connect(self.restore)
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
