"""Vade aralığına göre grafikler; sorgular iş parçacığında, çizim GUI'de."""
from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QWidget, QFileDialog, QMessageBox
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from ..models import tl
from .forms import load_page
from .tasks import run_task


class ReportsPage(QWidget):
    def __init__(self, service):
        super().__init__()
        self.service = service
        load_page(self, 'reportsPage')
        today = QDate.currentDate()
        self.start.setDate(QDate(today.year(), today.month(), 1))
        self.end.setDate(QDate(today.year(), today.month(), today.daysInMonth()))
        self.months.setItemData(0, 6)
        self.months.setItemData(1, 12)
        self.figure = Figure(figsize=(10, 6), dpi=100, layout='constrained')
        self.canvas = FigureCanvas(self.figure)
        self.chart_hint.hide()
        self.chart_layout.addWidget(self.canvas)
        self.csv_button.clicked.connect(self.export_csv)
        self.pdf_button.clicked.connect(self.export_pdf)
        self.start.dateChanged.connect(self.refresh)
        self.end.dateChanged.connect(self.refresh)
        self.months.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def dates(self):
        return self.start.date().toString('yyyy-MM-dd'), self.end.date().toString('yyyy-MM-dd')

    def refresh(self):
        start, end = self.dates()
        if start > end:
            self.status.setText('Başlangıç tarihi bitişten sonra olamaz.')
            return
        months = self.months.currentData()
        year, month = self.end.date().year(), self.end.date().month()
        self._version = getattr(self, '_version', 0) + 1
        version = self._version
        def fetch():
            return (self.service.summary(start, end), self.service.category_report(start=start, end=end),
                    self.service.monthly_trend(months, year, month))
        def render(data):
            if version != self._version:
                return
            summary, categories, trend = data
            self.total.setText(tl(summary['toplam']))
            self.paid.setText(tl(summary['odenen']))
            self.count.setText(str(summary['adet']))
            self.figure.clear()
            ax1, ax2, ax3, ax4 = self.figure.subplots(2, 2).flatten()
            labels = [r['ay'][5:] + '/' + r['ay'][2:4] for r in trend]
            ax1.bar(labels, [r['toplam']/100 for r in trend], color='#4c80e9')
            ax1.set_title(f'Son {months} ayın yükümlülüğü (TL)', fontsize=10)
            if categories:
                ax2.pie([r['toplam'] for r in categories], labels=[r['kategori'] for r in categories],
                        autopct=lambda p: f'{p:.0f}%' if p >= 5 else '', textprops={'fontsize': 8})
            else:
                ax2.text(.5, .5, 'Seçilen aralıkta kayıt bulunamadı', ha='center', transform=ax2.transAxes)
                ax2.axis('off')
            ax2.set_title('Kategori dağılımı', fontsize=10)
            ax3.bar(['Ödenen', 'Ödenmeyen'], [summary['odenen']/100, summary['kalan']/100], color=['#25b997', '#f2a34d'])
            ax3.set_title('Seçili aralıktaki ödemeler (TL)', fontsize=10)
            positions = list(range(len(trend)))
            ax4.bar([x-.25 for x in positions], [r['butce']/100 for r in trend], width=.25, label='Bütçe', color='#8193a8')
            ax4.bar(positions, [r['toplam']/100 for r in trend], width=.25, label='Yükümlülük', color='#f2a34d')
            ax4.bar([x+.25 for x in positions], [r['odenen']/100 for r in trend], width=.25, label='Ödenen', color='#25b997')
            ax4.set_xticks(positions, labels, fontsize=8)
            ax4.set_title('Bütçe, yükümlülük ve ödenen (TL)', fontsize=10)
            ax4.legend(fontsize=8)
            for ax in (ax1, ax3, ax4):
                ax.grid(axis='y', alpha=.15)
                ax.set_axisbelow(True)
                ax.tick_params(labelsize=8)
            self.canvas.draw_idle()
            self.status.setText(f'{start} – {end} · {summary["adet"]} fatura. Grafikler vade ayına göredir; nakit akışı raporu değildir.')
        run_task(self, fetch, render)

    def export_csv(self):
        self.export('CSV')

    def export_pdf(self):
        self.export('PDF')

    def export(self, kind):
        start, end = self.dates()
        if start > end:
            QMessageBox.warning(self, 'Tarih hatası', 'Başlangıç tarihi bitişten sonra olamaz.')
            return
        path, _ = QFileDialog.getSaveFileName(self, kind + ' raporu kaydet', 'rapor.' + kind.lower(), kind + ' (*.' + kind.lower() + ')')
        if not path:
            return
        work = (lambda: self.service.export_pdf(path, start, end)) if kind=='PDF' else (lambda: self.service.export_invoices(path, start=start, end=end))
        run_task(self, work, lambda n: QMessageBox.information(self, 'Rapor kaydedildi', f'{n} fatura rapora aktarıldı.'), busy=True)
