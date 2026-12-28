"""FATURA+ başlangıcı. Bağlantı ve ilk üretim GUI'yi dondurmadan yapılır."""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--smoke-test', action='store_true', help='Beş ekranı açıp otomatik kapanır; gerçek veriyi kullanmaz.')
    args = parser.parse_args()
    from app.runtime import prepare_runtime
    try:
        prepare_runtime()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    try:
        from PyQt5.QtCore import QTimer, QThreadPool
        from PyQt5.QtWidgets import QApplication, QLabel, QMessageBox,QWidget,QVBoxLayout,QPushButton
        from app.database import VeritabaniYoneticisi
        from app.services import OdemeYoneticisi
        from app.ui.main_window import MainWindow
        from app.ui.tasks import run_task
    except ImportError:
        print('Paketler eksik. Önce kurulum.bat dosyasını çalıştırın.', file=sys.stderr)
        return 1
    # Uygulama seçeneklerini argparse tüketir; Qt'ye göreli betik yolu verilmez.
    app = QApplication([])
    if args.smoke_test:
        def smoke_warning(parent, title, message, *unused):
            print('GUI TEST ERROR:', message, file=sys.stderr, flush=True)
            app.exit(1)
        QMessageBox.warning = smoke_warning
        QMessageBox.critical = smoke_warning
        QMessageBox.information = lambda *unused: None
        QTimer.singleShot(30_000, lambda: app.exit(1))
    app.setApplicationName('FATURA+ | Abonelik Takip')
    app.setStyle('Fusion')
    loading = QWidget()
    loading.setWindowTitle('FATURA+ · Bağlantı')
    loading_layout=QVBoxLayout(loading)
    loading_layout.setContentsMargins(24,24,24,24)
    loading_text=QLabel('FATURA+\nMongoDB bağlantısı hazırlanıyor…')
    loading_text.setWordWrap(True)
    loading_layout.addWidget(loading_text)
    retry_button=QPushButton('Yeniden bağlan')
    loading_layout.addWidget(retry_button)
    retry_button.setEnabled(False)
    loading.setMinimumSize(380, 130)
    loading.show()
    state = {}

    def prepare():
        from uuid import uuid4
        name = 'fatura_abonelik_takip_demo' if args.demo else ('fatura_test_gui_' + uuid4().hex if args.smoke_test else None)
        manager = VeritabaniYoneticisi(name)
        state['db']=manager
        try:
            service = OdemeYoneticisi(manager)
            service.generate_invoices()
        except Exception:
            manager.close()
            raise
        return manager, service

    def ready(result):
        if args.smoke_test: print('GUI: MongoDB hazır', flush=True)
        manager, service = result
        state['db'] = manager
        win = MainWindow(service)
        state['window'] = win
        loading.hide()
        win.show()
        if args.smoke_test: print('GUI: pencere açıldı', flush=True)
        if args.smoke_test:
            output = Path('test-results')
            output.mkdir(exist_ok=True)
            def capture(index=0):
                if index == len(win.pages):
                    app.exit(0)
                    return
                win.go(index)
                def save():
                    win.grab().save(str(output / f'smoke-{index}.png'))
                    capture(index + 1)
                QTimer.singleShot(1200, save)
            # Smoke modunda bildirimin modal pencere açması önlenir.
            win.show_reminders = lambda rows: None
            QTimer.singleShot(1500, capture)
    def failed(message):
        loading._connect_pending=False
        loading_text.setText(message)
        retry_button.setEnabled(True)
        if args.smoke_test:
            print('GUI TEST ERROR:',message,file=sys.stderr,flush=True)
            app.exit(1)
    def attempt_connection(*_):
        if getattr(loading,'_connect_pending',False):return
        loading._connect_pending=True
        retry_button.setEnabled(False)
        loading_text.setText('MongoDB bağlantısı hazırlanıyor…')
        run_task(loading,prepare,ready,on_error=failed)
    retry_button.clicked.connect(attempt_connection)
    attempt_connection()
    code = app.exec_()
    QThreadPool.globalInstance().waitForDone()
    if 'db' in state:
        manager = state['db']
        if args.smoke_test and manager.name.startswith('fatura_test_gui_'):
            manager.client.drop_database(manager.name)
        manager.close()
    return code


if __name__ == '__main__':
    sys.exit(main())
