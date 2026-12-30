"""Ana panel: yükümlülük, ödeme, bütçe ve hatırlatmalar."""
from datetime import date
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QWidget
from ..models import tl
from .forms import load_page
from .theme import set_table, item
from .tasks import run_task


class DashboardPage(QWidget):
    changed = pyqtSignal()
    invoice_requested = pyqtSignal(object)

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.current_rows = []
        load_page(self, 'dashboardPage')
        set_table(self.table)
        self.table.setMinimumHeight(170)
        self.table.doubleClicked.connect(self.open_selected)
        self.save_days_button.clicked.connect(self.save_days)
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
