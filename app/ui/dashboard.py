"""Ana panel: yükümlülük, ödeme, bütçe ve hatırlatmalar."""
from datetime import date
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QFrame, QTableWidget, QSpinBox, QPushButton, QProgressBar)
from ..models import tl
from .theme import title, card, set_table, item
from .tasks import run_task


class DashboardPage(QWidget):
    changed = pyqtSignal()
    invoice_requested = pyqtSignal(object)

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.current_rows = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)
        root.addWidget(title('Ana Panel', 'Faturalarınız, abonelikleriniz ve aylık bütçeniz'))
        cards = QGridLayout()
        for i, (heading, color, attr) in enumerate([
            ('Aktif abonelik', '#2563eb', 'active'), ('Bu ay toplam', '#2563eb', 'total'),
            ('Bu ay ödendi', '#0f9675', 'paid'), ('Kalan borç', '#cc7021', 'pending'),
            ('Geciken fatura', '#bd2e3f', 'overdue'), ('Yaklaşan ödeme', '#cc7021', 'upcoming')]):
            frame, label = card(heading, '—', color)
            setattr(self, attr, label)
            cards.addWidget(frame, i // 3, i % 3)
        root.addLayout(cards)
        self.budget_text = QLabel('Bütçe yükleniyor…')
        self.budget_text.setWordWrap(True)
        root.addWidget(self.budget_text)
        self.budget_bar = QProgressBar()
        self.budget_bar.setRange(0, 100)
        root.addWidget(self.budget_bar)
        self.next_payment_label=QLabel('Sonraki ödeme kontrol ediliyor…')
        self.next_payment_label.setTextFormat(Qt.PlainText)
        self.next_payment_label.setWordWrap(True)
        root.addWidget(self.next_payment_label)
        section = QFrame()
        section.setObjectName('section')
        layout = QVBoxLayout(section)
        self.status_label = QLabel('Yaklaşan ve geciken ödemeler · Açmak için çift tıklayın')
        layout.addWidget(self.status_label)
        self.table = QTableWidget()
        set_table(self.table, ['Fatura', 'Son ödeme', 'Tutar', 'Durum', 'Kalan gün'])
        self.table.setMinimumHeight(170)
        self.table.doubleClicked.connect(self.open_selected)
        layout.addWidget(self.table)
        root.addWidget(section, 1)
        settings = QHBoxLayout()
        settings.addWidget(QLabel('Hatırlatma eşiği:'))
        self.days = QSpinBox()
        self.days.setRange(0, 30)
        self.days.setSuffix(' gün')
        settings.addWidget(self.days)
        save = QPushButton('Hatırlatmayı kaydet')
        save.setObjectName('primary')
        save.clicked.connect(self.save_days)
        settings.addWidget(save)
        settings.addStretch()
        settings.addWidget(QLabel('Uyarılar yalnızca uygulama içindedir.'))
        root.addLayout(settings)
        self.refresh()

    def refresh(self):
        self._version = getattr(self, '_version', 0) + 1
        version = self._version
        def fetch():
            return (self.service.dashboard_summary(), self.service.reminders(),
                    int(self.service.get_setting('hatirlatma_gun', '7')),self.service.next_payment())
        def render(data):
            if version != self._version:
                return
            summary, rows, days, next_payment = data
            self.next_payment_label.setText(
                f"Sonraki ödeme: {next_payment['son_odeme_tarihi']} · {next_payment['baslik']} · {tl(next_payment['tutar_kurus'])}"
                if next_payment else 'İleri vadeli ödenmemiş fatura bulunmuyor.')
            self.days.setValue(days)
            for attr, key in [('active', 'aktif'), ('overdue', 'geciken'), ('upcoming', 'yaklasan')]:
                getattr(self, attr).setText(str(summary[key]))
            for attr, key in [('total', 'toplam'), ('paid', 'odenen'), ('pending', 'kalan')]:
                getattr(self, attr).setText(tl(summary[key]))
            if summary['butce']:
                self.budget_text.setText(f"Aylık bütçe: {tl(summary['butce'])} · Kalan bütçe: {tl(summary['kalan_butce'])} · Kullanım: %{summary['kullanim']:.1f}" +
                    (' · Bütçe aşıldı!' if summary['uyari']=='limit' else ' · Bütçenin %80 sınırına ulaşıldı.' if summary['uyari']=='warning' else ''))
            else:
                self.budget_text.setText('Aylık bütçe belirlenmedi. Ayarlar ekranından bütçe ekleyebilirsiniz.')
            self.budget_bar.setValue(min(100, int(summary['kullanim'])))
            color = '#bd2e3f' if summary['uyari']=='limit' else '#cc7021' if summary['uyari']=='warning' else '#0f9675'
            self.budget_bar.setStyleSheet(f'QProgressBar::chunk {{background: {color};}}')
            self.current_rows = rows
            self.status_label.setText(f'{len(rows)} yaklaşan/geciken ödeme · Açmak için çift tıklayın' if rows else 'Yaklaşan veya geciken ödeme bulunmuyor.')
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                left = (date.fromisoformat(row['son_odeme_tarihi']) - self.service.today).days
                for j, value in enumerate([row['baslik'], row['son_odeme_tarihi'], tl(row['tutar_kurus']), row['durum'],
                                           f'{abs(left)} gün gecikti' if left < 0 else f'{left} gün']):
                    cell = item(value, j > 0)
                    if j == 3:
                        from PyQt5.QtGui import QColor
                        cell.setForeground(QColor('#bd2e3f' if left < 0 else '#bb7a1b'))
                    self.table.setItem(i, j, cell)
        run_task(self, fetch, render)

    def open_selected(self, *_):
        row = self.table.currentRow()
        if 0 <= row < len(self.current_rows):
            self.invoice_requested.emit(self.current_rows[row]['id'])

    def save_days(self):
        days = self.days.value()
        def done(_):
            self.changed.emit()
            self.status_label.setText('Hatırlatma tercihi kaydedildi.')
        run_task(self, lambda: self.service.set_reminder_days(days), done, busy=True)
