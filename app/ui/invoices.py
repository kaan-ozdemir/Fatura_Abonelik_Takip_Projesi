"""Fatura/ödeme işlemleri, arama, tarih filtresi ve CSV dışa aktarma."""
from PyQt5.QtCore import Qt, QDate, QSignalBlocker, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QWidget, QMessageBox, QFileDialog
from ..models import tl
from .forms import load_page
from .theme import set_table, item
from .dialogs import FaturaDialog
from .tasks import run_task


class InvoicesPage(QWidget):
    changed=pyqtSignal()

    def __init__(self, service):
        super().__init__()
        self.service = service
        self.current_rows = []
        load_page(self, 'invoicesPage')
        for category in service.cached_categories():
            self.category.addItem(category['ad'], category['id'])
        for index, value in enumerate([None, 'Bekliyor', 'Gecikti', 'Ödendi']):
            self.status.setItemData(index, value)
        for edit, offset in ((self.start, -2), (self.end, 2)):
            edit.setDate(QDate.currentDate().addMonths(offset))
            edit.setEnabled(False)
        set_table(self.table)
        self.table.setMinimumHeight(150)
        self.quick_buttons = {'month': self.quick_month, 'overdue': self.quick_overdue,
                              'upcoming': self.quick_upcoming}
        for mode, button in self.quick_buttons.items():
            button.clicked.connect(lambda checked=False, mode=mode: self.apply_quick_filter(mode))
        self.detail_labels = {key: getattr(self, 'detail_' + key)
                              for key in ('kategori', 'tutar', 'vade', 'kaynak', 'donem', 'odeme')}
        self.detail_body.hide()
        self.add_button.clicked.connect(self.add)
        self.export_button.clicked.connect(self.export)
        self.pay.clicked.connect(self.toggle_paid)
        self.edit_button.clicked.connect(self.edit)
        self.delete_button.clicked.connect(self.delete)
        self.clear_filters_button.clicked.connect(self.clear_filters)
        self.table.doubleClicked.connect(self.edit)
        self.search.textChanged.connect(self.refresh)
        self.category.currentIndexChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        self.start.dateChanged.connect(self.refresh)
        self.end.dateChanged.connect(self.refresh)
        self.period.toggled.connect(self.toggle_period)
        self.table.itemSelectionChanged.connect(self.update_selection)
        self.update_selection()
        self.refresh()

    def quick_dates(self,mode):
        today=QDate.fromString(self.service.today.isoformat(),'yyyy-MM-dd')
        if mode=='month':
            return QDate(today.year(),today.month(),1),QDate(today.year(),today.month(),today.daysInMonth())
        return today,today.addDays(7)

    def apply_quick_filter(self,mode):
        blockers=[QSignalBlocker(widget) for widget in (self.status,self.period,self.start,self.end)]
        use_dates=mode!='overdue'
        self.period.setChecked(use_dates)
        if use_dates:
            start,end=self.quick_dates(mode)
            self.start.setDate(start)
            self.end.setDate(end)
        status={'month':None,'overdue':'Gecikti','upcoming':'Bekliyor'}[mode]
        self.status.setCurrentIndex(self.status.findData(status))
        self.start.setEnabled(use_dates)
        self.end.setEnabled(use_dates)
        del blockers
        self.refresh()

    def clear_filters(self,*_,refresh=True):
        blockers=[QSignalBlocker(widget) for widget in (self.search,self.category,self.status,self.period)]
        self.search.clear()
        self.category.setCurrentIndex(0)
        self.status.setCurrentIndex(0)
        self.period.setChecked(False)
        self.start.setEnabled(False)
        self.end.setEnabled(False)
        del blockers
        if refresh: self.refresh()

    def sync_quick_buttons(self,filters):
        for mode,button in self.quick_buttons.items():
            if mode=='overdue':
                active=filters['status']=='Gecikti' and filters['start'] is None
            else:
                start,end=self.quick_dates(mode)
                active=(filters['status']==(None if mode=='month' else 'Bekliyor') and
                        filters['start']==start.toString('yyyy-MM-dd') and filters['end']==end.toString('yyyy-MM-dd'))
            button.setChecked(active)

    def toggle_period(self,checked):
        self.start.setEnabled(checked)
        self.end.setEnabled(checked)
        self.refresh()

    def filters(self):
        return dict(search=self.search.text(),category_id=self.category.currentData(),
            status=self.status.currentData(),
            start=self.start.date().toString('yyyy-MM-dd') if self.period.isChecked() else None,
            end=self.end.date().toString('yyyy-MM-dd') if self.period.isChecked() else None)

    def refresh(self,*_,select_id=None):
        filters=self.filters()
        self.sync_quick_buttons(filters)
        self._version=getattr(self,'_version',0)+1
        version=self._version
        if filters['start'] and filters['end'] and filters['start']>filters['end']:
            self.render_rows([])
            self.counter.setText('Başlangıç tarihi bitişten sonra olamaz.')
            return
        def render(rows):
            if version==self._version: self.render_rows(rows,select_id)
        run_task(self,lambda:self.service.invoices(**filters),render)

    def render_rows(self,rows,select_id=None):
        try:
            previous=self.selected(False)
            selected_id=select_id if select_id is not None else previous['id'] if previous else None
            blocker=QSignalBlocker(self.table)
            self.current_rows=rows
            self.table.clearSelection()
            self.table.setCurrentCell(-1,-1)
            self.table.setRowCount(len(self.current_rows))
            for i,r in enumerate(self.current_rows):
                values=[r['baslik'],r['kategori'],r['son_odeme_tarihi'],
                        tl(r['tutar_kurus']),r['durum'],r['odeme_tarihi'] or '—']
                for j,value in enumerate(values):
                    cell=item(value,j>=2)
                    if j==4:
                        colors={'Ödendi':'#0a8d69','Bekliyor':'#ae7217','Gecikti':'#c43947'}
                        cell.setForeground(QColor(colors.get(value,'#263b5a')))
                    self.table.setItem(i,j,cell)
            for index,row in enumerate(rows):
                if row['id']==selected_id:
                    self.table.selectRow(index)
                    self.table.scrollToItem(self.table.item(index,0))
                    break
            del blocker
            self.counter.setText(f'{len(self.current_rows)} fatura listelendi' if rows else 'Gösterilecek fatura bulunamadı.')
            self.update_selection()
        except Exception as exc:
            QMessageBox.warning(self,'Veri hatası',str(exc))

    def selected(self,show_message=True):
        index=self.table.currentRow()
        if not self.table.selectionModel().hasSelection() or not 0<=index<len(self.current_rows):
            if show_message: QMessageBox.information(self,'Seçim gerekli','Önce bir fatura seçiniz.')
            return None
        return self.current_rows[index]

    def update_payment_button(self):
        r=self.selected(False)
        self.pay.setText('Ödemeyi Geri Al' if r and r['durum']=='Ödendi' else 'Ödendi İşaretle')

    def update_selection(self):
        row=self.selected(False)
        self.update_payment_button()
        for button in (self.pay,self.edit_button,self.delete_button):
            button.setEnabled(row is not None)
        self.detail_body.setVisible(row is not None)
        self.detail_hint.setVisible(row is None)
        self.detail_status.setVisible(row is not None)
        if row is None:
            self.detail_title.setText('Fatura ayrıntıları')
            self.detail_status.clear()
            self.detail_note.clear()
            for label in self.detail_labels.values(): label.setText('—')
            return
        self.detail_title.setText(row['baslik'])
        self.detail_status.setText(row['durum'])
        color={'Ödendi':'#0a8d69','Bekliyor':'#ae7217','Gecikti':'#c43947'}[row['durum']]
        self.detail_status.setStyleSheet(f'color: {color}; font-weight: 700;')
        due=QDate.fromString(row['son_odeme_tarihi'],'yyyy-MM-dd')
        days=(due.toPyDate()-self.service.today).days
        timing='Ödeme tamamlandı' if row['durum']=='Ödendi' else f'{abs(days)} gün gecikti' if days<0 else 'Bugün son gün' if days==0 else f'{days} gün kaldı'
        payment=(QDate.fromString(row['odeme_tarihi'],'yyyy-MM-dd').toString('dd.MM.yyyy')+
                 ' · '+tl(row['odenen_kurus'])) if row['odeme_tarihi'] else 'Henüz ödenmedi'
        values={'kategori':row['kategori'],'tutar':tl(row['tutar_kurus']),
                'vade':due.toString('dd.MM.yyyy')+' · '+timing,
                'kaynak':(row['abonelik_adi'] or 'Otomatik abonelik faturası') if row['abonelik_id'] else 'Manuel fatura',
                'donem':row['donem'],'odeme':payment}
        for key,value in values.items():
            self.detail_labels[key].setText(value)
            self.detail_labels[key].setToolTip(value)
        self.detail_note.setPlainText(row.get('aciklama',''))

    def add(self):
        dlg=FaturaDialog(self.service.cached_categories(),parent=self)
        if dlg.exec_():
            try:
                run_task(self,lambda:self.service.add_invoice(dlg.result_model),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Eklenemedi',str(exc))

    def edit(self,*_):
        r=self.selected()
        if not r: return
        if r['abonelik_id'] is not None:
            QMessageBox.information(self,'Abonelik faturası',
                'Bu fatura bir abonelikten otomatik oluştu.\n'
                'Özelliklerini Abonelikler ekranından güncelleyebilirsiniz.')
            return
        if r['durum']=='Ödendi':
            QMessageBox.information(self,'Ödenmiş fatura',
                'Ödenmiş faturayı düzenlemeden önce ödemeyi geri alınız.')
            return
        dlg=FaturaDialog(self.service.cached_categories(),existing=r,parent=self)
        if dlg.exec_():
            try:
                run_task(self,lambda:self.service.update_invoice(r['id'],dlg.result_model),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Güncellenemedi',str(exc))

    def delete(self):
        r=self.selected()
        if not r: return
        if QMessageBox.question(self,'Faturayı sil',
              f'"{r["baslik"]}" faturası ve varsa ödeme bilgisi kalıcı olarak silinsin mi?',
              QMessageBox.Yes | QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            try:
                run_task(self,lambda:self.service.delete_invoice(r['id']),self.saved,busy=True)
            except Exception as exc:
                QMessageBox.warning(self,'Silinemedi',str(exc))

    def toggle_paid(self):
        r=self.selected()
        if not r: return
        try:
            if r['durum']=='Ödendi':
                if QMessageBox.question(self,'Ödemeyi geri al',
                     'Ödeme kaydı kaldırılsın mı?',QMessageBox.Yes | QMessageBox.No,
                     QMessageBox.No)!=QMessageBox.Yes:
                    return
                work=lambda:self.service.undo_payment(r['id'])
            else:
                # Varsayılan ödeme tarihi sistem tarihidir.
                work=lambda:self.service.mark_paid(r['id'])
            run_task(self,work,self.saved,busy=True)
        except Exception as exc:
            QMessageBox.warning(self,'Ödeme hatası',str(exc))

    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'Faturaları CSV olarak kaydet',
                                            'faturalar.csv','CSV dosyası (*.csv)')
        if not path: return
        try:
            filters=self.filters()
            if filters['start'] and filters['end'] and filters['start'] > filters['end']:
                QMessageBox.warning(self,'Tarih hatası','Başlangıç tarihi bitişten önce olmalıdır.')
                return
            run_task(self,lambda:self.service.export_invoices(path,**filters),
                lambda n:QMessageBox.information(self,'Dışa aktarıldı',f'{n} fatura CSV dosyasına kaydedildi.'),busy=True)
        except Exception as exc:
            QMessageBox.warning(self,'Dışa aktarma hatası',str(exc))

    def saved(self,_=None):
        self.refresh()
        self.changed.emit()
        self.counter.setText('İşlem başarıyla kaydedildi.')

    def focus_invoice(self,key):
        self.clear_filters(refresh=False)
        self.refresh(select_id=key)
