"""Kimlik doğrulama ve gerçek kesinti testi tamamen ayrı mongod sürecindedir."""
from datetime import date,timedelta
import os
os.environ.setdefault('QT_QPA_PLATFORM','windows')
from pathlib import Path
import secrets
import socket
import tempfile
import time
import unittest
from uuid import uuid4
from pymongo import MongoClient
from pymongo.errors import OperationFailure
from app.database import ROOT,VeritabaniYoneticisi
from app.models import Fatura
from app.services import OdemeYoneticisi
from app.backup import backup_database,restore_database
from scripts.local_mongo import LocalMongo,create_runtime_account


class ManagedMongoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        cls.server=LocalMongo(ROOT/'.tools'/'test-servers'/uuid4().hex,port=port).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()

    def setUp(self):
        self.name='fatura_test_auth_'+uuid4().hex
        self.username='test_'+uuid4().hex
        self.password=secrets.token_urlsafe(32)
        with self.server.client() as admin:
            self.uri=create_runtime_account(admin,self.name,self.username,self.password,self.server.port)
        self.manager=VeritabaniYoneticisi(self.name,self.uri,timeout_ms=1000)
        self.service=OdemeYoneticisi(self.manager)
        self.category=self.service.categories()[0]['id']
        self.tmp=tempfile.TemporaryDirectory()

    def tearDown(self):
        self.manager.close()
        with self.server.client() as admin:
            admin[self.name].command('dropUser',self.username)
            admin[self.name].command('dropRole','faturaplus_runtime')
            admin.drop_database(self.name)
        self.tmp.cleanup()

    def test_account_can_use_only_its_database(self):
        key=self.service.add_invoice(Fatura('Scoped',self.category,10000,date.today().isoformat()))
        self.assertIsNotNone(self.service.invoice(key))
        for command in (lambda:self.manager.client['fatura_test_forbidden'].invoices.find_one(),
                        lambda:self.manager.client['fatura_test_forbidden'].invoices.insert_one({'x':1}),
                        lambda:self.manager.db.command('dropDatabase'),
                        lambda:self.manager.db.command('createUser','forbidden',pwd='not-a-real-secret',roles=['root'])):
            with self.assertRaises(OperationFailure) as error:command()
            self.assertEqual(error.exception.code,13)

    def test_wrong_password_and_anonymous_access_are_rejected(self):
        with MongoClient(f'mongodb://127.0.0.1:{self.server.port}/',serverSelectionTimeoutMS=1000) as anonymous:
            with self.assertRaises(OperationFailure):anonymous[self.name].invoices.find_one()
        with MongoClient(f'mongodb://127.0.0.1:{self.server.port}/',username=self.username,
                         password='wrong-password',authSource=self.name,serverSelectionTimeoutMS=1000) as wrong:
            with self.assertRaises(OperationFailure):wrong[self.name].invoices.find_one()

    def test_scoped_backup_restore_needs_no_other_database_access(self):
        key=self.service.add_invoice(Fatura('Saved',self.category,10000,date.today().isoformat()))
        path=backup_database(self.manager,self.tmp.name)
        self.service.delete_invoice(key)
        restore_database(self.manager,path,self.name,self.tmp.name)
        self.assertIsNotNone(self.service.invoice(key))
        self.assertFalse(any(name.startswith('_restore_') for name in self.manager.db.list_collection_names()))

    def test_live_disconnect_reconnect_is_responsive_and_preserves_data(self):
        from PyQt5.QtCore import QTimer,QThreadPool,Qt
        from PyQt5.QtTest import QTest
        from PyQt5.QtWidgets import QApplication,QMessageBox
        from app.ui.main_window import MainWindow
        type(self).app=QApplication.instance() or QApplication([])
        app=type(self).app
        warnings=[]
        old_warning,old_info=QMessageBox.warning,QMessageBox.information
        QMessageBox.warning=lambda *args:warnings.append(args[2])
        QMessageBox.information=lambda *args:None
        key=self.service.add_invoice(Fatura('Persistent',self.category,12550,(date.today()+timedelta(days=1)).isoformat()))
        window=MainWindow(self.service)
        window.startup_timer.stop()
        window.connection_timer.stop()
        window.show()
        def drain():
            limit=time.monotonic()+15
            while time.monotonic()<limit:
                app.processEvents()
                if not QThreadPool.globalInstance().activeThreadCount() and not any(getattr(w,'_jobs',None) for w in [window,*window.pages]):return
                QTest.qWait(15)
            self.fail('Bağlantı testi zaman aşımı.')
        try:
            drain()
            self.server.stop()
            responsive=[]
            QTimer.singleShot(50,lambda:responsive.append(True))
            window.check_connection()
            drain()
            self.assertTrue(responsive)
            self.assertFalse(window.connected)
            self.assertIn('kesildi',window.connection_label.text())
            self.server.start()
            QTest.mouseClick(window.reconnect_button,Qt.LeftButton)
            drain()
            self.assertTrue(window.connected)
            self.assertEqual(self.service.invoice(key)['tutar_kurus'],12550)
            self.assertEqual(warnings,[])
        finally:
            if not self.server.running():self.server.start()
            window.close()
            QThreadPool.globalInstance().waitForDone()
            QMessageBox.warning,QMessageBox.information=old_warning,old_info
