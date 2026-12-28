"""PyMongo bağlantısı, şema ve indeksler. Aktif uygulamada SQLite kullanılmaz."""
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.uri_parser import parse_uri
from .models import normalize

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATEGORIES = ('Elektrik', 'Su', 'Doğalgaz', 'İnternet', 'Telefon',
                      'Dijital platformlar', 'Müzik', 'Yazılım', 'Eğitim', 'Spor', 'Diğer')
COLLECTIONS = ('categories', 'subscriptions', 'invoices', 'payments', 'deleted_periods', 'settings')


class DatabaseError(RuntimeError):
    pass


def configuration(uri=None, name=None):
    load_dotenv(ROOT / '.env', override=False)
    name = name or os.getenv('MONGODB_DATABASE', 'fatura_abonelik_takip')
    if uri is None:
        if name.startswith('fatura_test_'):
            uri=os.getenv('MONGODB_TEST_URI','mongodb://127.0.0.1:27017/')
        elif name=='fatura_abonelik_takip_demo':
            uri=os.getenv('MONGODB_DEMO_URI') or os.getenv('MONGODB_URI','mongodb://127.0.0.1:27017/')
        else:
            uri=os.getenv('MONGODB_URI','mongodb://127.0.0.1:27017/')
    if not re.fullmatch(r'fatura_[a-zA-Z0-9_]{1,55}', name):
        raise ValueError('Veritabanı adı fatura_ ile başlamalı ve yalnızca harf, sayı, alt çizgi içermelidir.')
    try:
        parsed = parse_uri(uri)
        local = all(host in ('localhost', '127.0.0.1', '::1') for host, port in parsed['nodelist'])
        options = {str(k).lower(): v for k, v in parsed['options'].items()}
        if not local and (not parsed.get('username') or not options.get('tls', uri.startswith('mongodb+srv://'))):
            raise ValueError('Uzak MongoDB bağlantısı kimlik doğrulama ve TLS gerektirir.')
        if options.get('tlsallowinvalidcertificates') or options.get('tlsallowinvalidhostnames') or options.get('tlsinsecure'):
            raise ValueError('Güvensiz TLS seçenekleri kullanılamaz.')
    except ValueError:
        raise
    except Exception:
        raise ValueError('MongoDB bağlantı ayarı geçersiz.') from None
    return uri, name


class VeritabaniYoneticisi:
    def __init__(self, name=None, uri=None, timeout_ms=4000):
        self.uri, self.name = configuration(uri, name)
        self.client = MongoClient(self.uri, serverSelectionTimeoutMS=timeout_ms,
                                  connectTimeoutMS=timeout_ms, socketTimeoutMS=10000,
                                  tz_aware=True, appname='FaturaPlus')
        self.db = self.client[self.name]
        self._mutex = threading.RLock()
        self._depth = threading.local()
        try:
            self.client.admin.command('ping')
            self.initialize()
        except PyMongoError:
            self.client.close()
            raise DatabaseError('MongoDB bağlantısı kurulamadı. Servisi ve .env ayarlarını kontrol edin.') from None

    def ping(self):
        try:
            return self.client.admin.command('ping')['ok'] == 1
        except PyMongoError:
            raise DatabaseError('MongoDB bağlantısı kesildi. Servisi kontrol edip yeniden deneyin.') from None

    def close(self):
        self.client.close()

    def reconnect(self):
        # PyMongo havuzu bağlantı geri geldiğinde soketleri yeniden kurar.
        # Aynı MongoClient korunur; devam eden okumalarda kapalı istemci yaratılmaz.
        return self.ping()

    def initialize(self):
        oid = {'bsonType': 'objectId'}
        amount = {'bsonType': ['int', 'long'], 'minimum': 1, 'maximum': 100_000_000}
        day = {'bsonType': 'string', 'pattern': r'^\d{4}-\d{2}-\d{2}$'}
        schemas = {
            'categories': (['name', 'search'], {'name': {'bsonType': 'string'}, 'search': {'bsonType': 'string'}}),
            'subscriptions': (['name', 'category_id', 'amount_cents', 'billing_day', 'start_date', 'state', 'cycle'], {
                'category_id': oid, 'amount_cents': amount, 'start_date': day,
                'billing_day': {'bsonType': 'int', 'minimum': 1, 'maximum': 31},
                'state': {'enum': ['active', 'paused', 'cancelled']}, 'cycle': {'enum': ['monthly', 'yearly']}}),
            'invoices': (['title', 'category_id', 'amount_cents', 'due_date', 'period'], {
                'category_id': oid, 'amount_cents': amount, 'due_date': day,
                'subscription_id': {'bsonType': ['objectId', 'null']},
                'period': {'bsonType': 'string', 'pattern': r'^\d{4}-\d{2}$'},
                'payment': {'bsonType': 'object', 'required': ['amount_cents', 'date'],
                            'properties': {'amount_cents': amount, 'date': day}}}),
            'payments': (['invoice_id', 'amount_cents', 'date'], {'invoice_id': oid, 'amount_cents': amount, 'date': day}),
            'deleted_periods': (['subscription_id', 'period'], {'subscription_id': oid, 'period': {'bsonType': 'string', 'pattern': r'^\d{4}-\d{2}$'}}),
            'settings': ([], {}),
        }
        existing = self.db.list_collection_names()
        for name, (required, properties) in schemas.items():
            schema = {'bsonType': 'object', 'properties': properties}
            if required:
                schema['required'] = required
            validator = {'$jsonSchema': schema}
            if name not in existing:
                self.db.create_collection(name, validator=validator)
            else:
                self.db.command('collMod', name, validator=validator, validationLevel='strict')
        self.db.categories.create_index('search', unique=True)
        self.db.subscriptions.create_index([('state', 1), ('search', 1)])
        self.db.invoices.create_index([('subscription_id', 1), ('period', 1)], unique=True,
            partialFilterExpression={'subscription_id': {'$type': 'objectId'}})
        self.db.invoices.create_index('due_date')
        self.db.invoices.create_index([('category_id', 1), ('period', 1)])
        self.db.payments.create_index('invoice_id', unique=True)
        self.db.deleted_periods.create_index([('subscription_id', 1), ('period', 1)], unique=True)
        for name in DEFAULT_CATEGORIES:
            self.db.categories.update_one({'search': normalize(name)}, {'$setOnInsert': {'name': name}}, upsert=True)
        self.db.settings.update_one({'_id': 'hatirlatma_gun'}, {'$setOnInsert': {'value': '7'}}, upsert=True)

    @contextmanager
    def operation(self):
        """Yazmaları süreçler arasında sırala; çökmede süreli kilit açılır.

        Ödemenin asıl kaydı fatura içindedir. Diğer adımlar tekrar çalıştırılabilir.
        Bu kilit replica-set transaction yerine ACID garantisi vermez.
        """
        with self._mutex:
            depth = getattr(self._depth, 'value', 0)
            if depth:
                self._depth.value += 1
                try:
                    yield
                finally:
                    self._depth.value -= 1
                return
            owner = uuid4().hex
            deadline = time.monotonic() + 15
            while True:
                now = datetime.now(timezone.utc)
                try:
                    lock = self.db.settings.find_one_and_update(
                        {'_id': '_write_lock', '$or': [{'expires': {'$lte': now}}, {'owner': owner}]},
                        {'$set': {'owner': owner, 'expires': now + timedelta(minutes=10)}},
                        upsert=True, return_document=ReturnDocument.AFTER)
                    if lock:
                        break
                except DuplicateKeyError:
                    pass
                if time.monotonic() > deadline:
                    raise DatabaseError('Başka bir işlem devam ediyor. Biraz sonra tekrar deneyin.')
                time.sleep(.04)
            self._depth.value = 1
            stop = threading.Event()
            def renew():
                while not stop.wait(20):
                    try:
                        self.db.settings.update_one({'_id': '_write_lock', 'owner': owner},
                            {'$set': {'expires': datetime.now(timezone.utc) + timedelta(minutes=10)}})
                    except PyMongoError:
                        return
            heartbeat = threading.Thread(target=renew, daemon=True)
            heartbeat.start()
            try:
                yield
            finally:
                stop.set()
                heartbeat.join(timeout=1)
                self._depth.value = 0
                self.db.settings.delete_one({'_id': '_write_lock', 'owner': owner})
