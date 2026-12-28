"""Abonelik CRUD ekranı."""
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QTableWidget, QPushButton, QComboBox, QMessageBox, QLabel)
from ..models import tl
from .theme import title, set_table, item, category_combo
from .dialogs import AbonelikDialog
from .tasks import run_task


class SubscriptionsPage(QWidget):
    changed=pyqtSignal()

    def __init__(self, service):
        super().__init__()
        self.service=service
        self.current_rows=[]
        root=QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(17)
        head=QHBoxLayout()
        head.addWidget(title('Abonelikler','Düzenli ödemelerinizi ekleyin ve yönetin'))
        head.addStretch()
        add=QPushButton('+  Yeni Abonelik')
        add.setObjectName('primary')
        add.clicked.connect(self.add)
        head.addWidget(add)
        root.addLayout(head)
        filters=QHBoxLayout()
        self.search=QLineEdit()
        self.search.setPlaceholderText('Abonelik adına göre ara...')
        self.category=category_combo(service.cached_categories())
        self.active=QComboBox()
        self.active.addItem('Tüm durumlar',None)
        self.active.addItem('Aktif','active')
        self.active.addItem('Duraklatılmış','paused')
        self.active.addItem('İptal edilmiş','cancelled')
        filters.addWidget(self.search,3)
        filters.addWidget(self.category,2)
        filters.addWidget(self.active,1)
        root.addLayout(filters)
        self.table=QTableWidget()
        set_table(self.table,['Abonelik','Kategori','Dönem tutarı','Ödeme günü','Başlangıç','Durum / Periyot'])
        self.table.doubleClicked.connect(self.edit)
        root.addWidget(self.table,1)
        bottom=QHBoxLayout()
        self.counter=QLabel()
        self.counter.setStyleSheet('color: #71819a;')
        bottom.addWidget(self.counter)
        bottom.addStretch()
        edit=QPushButton('Düzenle')
        edit.clicked.connect(self.edit)
        remove=QPushButton('Sil')
        remove.setObjectName('danger')
        remove.clicked.connect(self.delete)
        bottom.addWidget(edit)
        bottom.addWidget(remove)
        root.addLayout(bottom)
        self.search.textChanged.connect(self.refresh)
        self.category.currentIndexChanged.connect(self.refresh)
        self.active.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        search,category,active=self.search.text(),self.category.currentData(),self.active.currentData()
        self._version=getattr(self,'_version',0)+1
        version=self._version
        def render(rows):
            if version!=self._version: return
            self.render_rows(rows)
        run_task(self,lambda:self.service.subscriptions(search,category,active),render)

    def render_rows(self,rows):
        try:
            self.current_rows=rows
            self.table.setRowCount(len(self.current_rows))
            for i,r in enumerate(self.current_rows):
                values=[r['ad'],r['kategori'],tl(r['tutar_kurus']),
                        str(r['odeme_gunu']),r['baslangic_tarihi'],
                        {'active':'Aktif','paused':'Duraklatılmış','cancelled':'İptal edilmiş'}[r['durum']] +
                        (' / Yıllık' if r['periyot']=='yearly' else ' / Aylık')]
                for j,value in enumerate(values):
                    self.table.setItem(i,j,item(value, j>=2))
            self.counter.setText(f'{len(self.current_rows)} abonelik listelendi')
        except Exception as exc:
            QMessageBox.warning(self,'Veri hatası',str(exc))

    def selected(self):
        n=self.table.currentRow()
        if n<0 or n>=len(self.current_rows):
            QMessageBox.information(self,'Seçim gerekli','Önce listeden bir abonelik seçiniz.')
            return None
        return self.current_rows[n]

    def add(self):
        dialog=AbonelikDialog(self.service.cached_categories(),parent=self)
        if dialog.exec_():
            try:
                run_task(self,lambda:self.service.add_subscription(dialog.result_model),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Kaydedilemedi',str(exc))

    def edit(self, *_):
        r=self.selected()
        if not r: return
        dialog=AbonelikDialog(self.service.cached_categories(), existing=r, parent=self)
        if dialog.exec_():
            try:
                run_task(self,lambda:self.service.update_subscription(r['id'],dialog.result_model),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Güncellenemedi',str(exc))

    def delete(self):
        r=self.selected()
        if not r: return
        ok=QMessageBox.question(self,'Silme onayı',
           f'"{r["ad"]}" aboneliği silinsin mi?\nGeçmiş faturalar saklanır.',
           QMessageBox.Yes | QMessageBox.No,QMessageBox.No)
        if ok==QMessageBox.Yes:
            try:
                run_task(self,lambda:self.service.delete_subscription(r['id']),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Silinemedi',str(exc))

    def saved(self,_=None):
        self.refresh()
        self.changed.emit()
        self.counter.setText('İşlem başarıyla kaydedildi.')
