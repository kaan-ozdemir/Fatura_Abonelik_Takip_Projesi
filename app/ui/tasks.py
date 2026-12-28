"""Veritabanı ve dosya işlerini Qt iş parçacığı havuzunda çalıştırır."""
from PyQt5 import sip
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt5.QtWidgets import QMessageBox
from pymongo.errors import PyMongoError
from ..database import DatabaseError


def safe_error(exc):
    if isinstance(exc, (PyMongoError, DatabaseError)):
        return 'MongoDB işlemine ulaşılamadı. Servisi ve bağlantı ayarlarını kontrol edip yeniden deneyin.'
    if isinstance(exc, ValueError):
        return str(exc)
    if isinstance(exc, OSError):
        return 'Dosya işlemi başarısız. Dosya yolunu ve erişim izinlerini kontrol edin.'
    return 'İşlem tamamlanamadı. Lütfen yeniden deneyin.'


class Signals(QObject):
    finished = pyqtSignal(object, object)


class Job(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work = work
        self.signals = Signals()

    def run(self):
        try:
            result, error = self.work(), None
        except Exception as exc:
            result, error = None, safe_error(exc)
            self.database_error=isinstance(exc,(PyMongoError,DatabaseError))
        self.signals.finished.emit(result, error)


def run_task(owner, work, success=None, busy=False, on_error=None):
    job = Job(work)
    if not hasattr(owner, '_jobs'):
        owner._jobs = set()
    owner._jobs.add(job)
    if busy:
        owner.setEnabled(False)

    def complete(result, error):
        if sip.isdeleted(owner):
            return
        owner._jobs.discard(job)
        if getattr(owner.window(), '_closing', False):
            return
        if busy:
            owner.setEnabled(True)
        if error:
            owner.last_error = error
            window=owner.window()
            if getattr(job,'database_error',False) and hasattr(window,'set_connection_state'):
                window.set_connection_state(False)
            if on_error:on_error(error)
            else:QMessageBox.warning(owner, 'İşlem tamamlanamadı', error)
        elif success:
            try:
                owner.last_error=None
                success(result)
            except Exception as exc:
                # Bir Python slot hatası Qt'nin native abort yoluna taşınmaz.
                owner.last_error = safe_error(exc)
                QMessageBox.warning(owner, 'İşlem tamamlanamadı', owner.last_error)

    job.signals.finished.connect(complete)
    QThreadPool.globalInstance().start(job)
    return job
