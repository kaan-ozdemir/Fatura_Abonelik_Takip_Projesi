"""Qt Designer ile hazırlanmış iskeleti, 4 işlevsel ekrana bağlar."""
from pathlib import Path
from PyQt5 import uic
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QMainWindow, QMessageBox,QFrame,QHBoxLayout,QLabel,QPushButton
from .theme import STYLE, find_data
from .dashboard import DashboardPage
from .subscriptions import SubscriptionsPage
from .invoices import InvoicesPage
from .reports import ReportsPage
from .settings import SettingsPage
from .tasks import run_task


class MainWindow(QMainWindow):
    def __init__(self, service):
        super().__init__()
        ui_path=Path(__file__).parent / 'designer' / 'main_window.ui'
        uic.loadUi(str(ui_path),self)
        self.setStyleSheet(STYLE)
        self.service=service
        self.connection_bar=QFrame()
        connection_layout=QHBoxLayout(self.connection_bar)
        connection_layout.setContentsMargins(0,0,0,0)
        self.connection_label=QLabel()
        connection_layout.addWidget(self.connection_label,1)
        self.reconnect_button=QPushButton('Yeniden bağlan')
        self.reconnect_button.clicked.connect(self.reconnect)
        connection_layout.addWidget(self.reconnect_button)
        self.contentLayout.insertWidget(1,self.connection_bar)
        self.set_connection_state(True)
        self._health_pending=False
        self.pages=[DashboardPage(service),SubscriptionsPage(service),
                    InvoicesPage(service),ReportsPage(service),SettingsPage(service)]
        for index,page in enumerate(self.pages):
            old=self.pageStack.widget(index)
            self.pageStack.removeWidget(old)
            old.deleteLater()
            self.pageStack.insertWidget(index,page)
        self.buttons=[self.navDashboard,self.navSubscriptions,self.navInvoices,self.navReports,self.navSettings]
        for i,b in enumerate(self.buttons):
            b.clicked.connect(lambda checked=False,n=i:self.go(n))
        for page in [*self.pages[:3],self.pages[4]]:
            page.changed.connect(self.refresh_all)
        self.pages[0].invoice_requested.connect(self.open_invoice)
        if service.db.name.endswith('_demo'):
            self.setWindowTitle(self.windowTitle()+' · SUNUM MODU')
        self.go(0)
        self.setMinimumSize(1000,680)
        self.resize(1300,810)
        # Pencere göründükten sonra tek seferlik kullanıcı içi hatırlatma.
        self.startup_timer=QTimer(self)
        self.startup_timer.setSingleShot(True)
        self.startup_timer.timeout.connect(self.startup_reminder)
        self.startup_timer.start(800)
        self.day_timer=QTimer(self)
        self.day_timer.setInterval(60_000)
        self.last_day=service.today
        self.day_timer.timeout.connect(self.check_day)
        self.day_timer.start()
        self.connection_timer=QTimer(self)
        self.connection_timer.setInterval(10_000)
        self.connection_timer.timeout.connect(self.check_connection)
        self.connection_timer.start()

    def set_connection_state(self,connected):
        self.connected=connected
        self.connection_label.setText('● MongoDB bağlantısı açık' if connected else '● MongoDB bağlantısı kesildi. Yeniden bağlanmayı deneyin.')
        self.connection_label.setStyleSheet('color: '+('#0f9675' if connected else '#bd2e3f')+'; font-size: 12px;')

    def check_connection(self):
        if self._health_pending or getattr(self,'_closing',False):return
        self._health_pending=True
        def done(_):
            self._health_pending=False
            self.set_connection_state(True)
        def failed(_):
            self._health_pending=False
            self.set_connection_state(False)
        run_task(self,self.service.db.ping,done,on_error=failed)

    def reconnect(self):
        if self._health_pending:return
        self._health_pending=True
        self.reconnect_button.setEnabled(False)
        self.connection_label.setText('MongoDB bağlantısı yeniden kuruluyor…')
        def work():
            self.service.db.reconnect()
            self.service.generate_invoices()
        def done(_):
            self._health_pending=False
            self.reconnect_button.setEnabled(True)
            self.set_connection_state(True)
            self.refresh_all()
        def failed(_):
            self._health_pending=False
            self.reconnect_button.setEnabled(True)
            self.set_connection_state(False)
        run_task(self,work,done,on_error=failed)

    def go(self,index):
        self.pageStack.setCurrentIndex(index)
        for i,b in enumerate(self.buttons):
            b.setProperty('active','true' if i==index else 'false')
            b.style().unpolish(b)
            b.style().polish(b)
        self.topEyebrow.setText('KİŞİSEL FİNANS TAKİBİ  /  '+
             ['GENEL GÖRÜNÜM','ABONELİKLER','FATURALAR & ÖDEMELER','RAPORLAR','AYARLAR'][index])
        self.pages[index].refresh()

    def refresh_all(self):
        def update_categories(rows):
            self.service._category_cache=rows
            for page in self.pages[1:3]:
                selected=page.category.currentData()
                page.category.blockSignals(True)
                page.category.clear()
                page.category.addItem('Tüm kategoriler',None)
                for row in rows: page.category.addItem(row['ad'],row['id'])
                page.category.setCurrentIndex(max(0,find_data(page.category,selected)))
                page.category.blockSignals(False)
            for page in self.pages: page.refresh()
        run_task(self,self.service.categories,update_categories)

    def startup_reminder(self):
        if getattr(self,'_closing',False): return
        run_task(self,self.service.claim_reminder,self.show_reminders)

    def show_reminders(self,reminders):
        if not reminders: return
        overdue=sum(r['durum']=='Gecikti' for r in reminders)
        upcoming=len(reminders)-overdue
        QMessageBox.information(self,'Ödeme hatırlatıcısı',
           f'{upcoming} yaklaşan, {overdue} gecikmiş ödeme var.\n\n'
           'Ayrıntıları Faturalar / Ödemeler ekranında inceleyebilirsiniz.')

    def open_invoice(self,key):
        self.go(2)
        self.pages[2].focus_invoice(key)

    def check_day(self):
        if self.last_day!=self.service.today:
            self.last_day=self.service.today
            run_task(self,self.service.generate_invoices,lambda _:self.refresh_all())

    def closeEvent(self,event):
        self._closing=True
        self.startup_timer.stop()
        self.day_timer.stop()
        self.connection_timer.stop()
        super().closeEvent(event)
