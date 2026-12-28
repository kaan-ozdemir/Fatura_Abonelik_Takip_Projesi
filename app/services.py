"""İş kuralları. PyQt5 bu katmana bağımlıdır; bu katman arayüzü tanımaz."""
import calendar
import csv
import re
from datetime import datetime, timezone
from datetime import date, timedelta
from decimal import Decimal
from pymongo.errors import DuplicateKeyError
from .models import Abonelik, Fatura, cents, iso_date, normalize, object_id, text, tl


class OdemeYoneticisi:
    def __init__(self, db, today=None):
        self.db = db
        self.store = db.db
        self._fake_today = today
        self._category_cache = self.categories()

    @property
    def today(self):
        return self._fake_today or date.today()

    def categories(self):
        return [{'id': r['_id'], 'ad': r['name']} for r in self.store.categories.find().sort('search', 1)]

    def cached_categories(self):
        return list(self._category_cache)

    def add_category(self, name):
        name = text(name, 'Kategori', 80)
        with self.db.operation():
            key = {'search': normalize(name)}
            self.store.categories.update_one(key, {'$setOnInsert': {'name': name}}, upsert=True)
            self._category_cache = self.categories()
            return self.store.categories.find_one(key)['_id']

    def _category(self, key):
        key = object_id(key)
        if not self.store.categories.find_one({'_id': key}, {'_id': 1}):
            raise ValueError('Kategori bulunamadı.')
        return key

    def get_setting(self, key, default=''):
        row = self.store.settings.find_one({'_id': str(key)})
        return row.get('value', default) if row else default

    def set_reminder_days(self, days):
        if type(days) is not int or not 0 <= days <= 30:
            raise ValueError('Hatırlatma süresi 0 ile 30 gün arasında olmalıdır.')
        self.store.settings.update_one({'_id': 'hatirlatma_gun'}, {'$set': {'value': str(days)}}, upsert=True)

    def reminder_preferences(self):
        row=self.store.settings.find_one({'_id':'hatirlatma_gun'}) or {}
        return {'days':int(row.get('value',7)), 'milestones':row.get('milestones',[7,3,1,0]),
                'overdue':row.get('include_overdue',True)}

    def set_reminder_preferences(self,days,milestones,overdue):
        if type(days) is not int or not 0<=days<=30:
            raise ValueError('Hatırlatma süresi 0–30 gün arasında olmalıdır.')
        if (not isinstance(milestones,(list,tuple)) or any(type(v) is not int or v not in (7,3,1,0) for v in milestones)
                or type(overdue) is not bool):
            raise ValueError('Geçersiz hatırlatma seçenekleri.')
        self.store.settings.update_one({'_id':'hatirlatma_gun'}, {'$set':{
            'value':str(days),'milestones':sorted(set(milestones),reverse=True),'include_overdue':overdue}},upsert=True)

    def last_backup(self):
        return self.get_setting('_last_backup',None)

    def next_payment(self):
        row=self.store.invoices.find_one({'voided':{'$ne':True},'deleting':{'$ne':True},
            'payment':{'$exists':False},'due_date':{'$gte':self.today.isoformat()}},sort=[('due_date',1),('_id',1)])
        return self._invoice_public(row) if row else None

    def set_budget(self, year, month, amount_cents):
        period = self._period(year, month)
        cents(amount_cents, allow_zero=True)
        self.store.settings.update_one({'_id': 'budget:' + period}, {'$set': {'value': amount_cents}}, upsert=True)

    @staticmethod
    def _period(year, month):
        return date(year, month, 1).strftime('%Y-%m')

    def budget_summary(self, year, month):
        summary = self.monthly_summary(year, month)
        limit = int(self.get_setting('budget:' + self._period(year, month), 0))
        ratio = float(Decimal(summary['toplam']) * 100 / limit) if limit else 0
        return {**summary, 'butce': limit, 'kalan_butce': limit - summary['toplam'],
                'kullanim': ratio, 'uyari': 'limit' if limit and ratio >= 100 else 'warning' if limit and ratio >= 80 else 'ok'}

    def _sub_public(self, row, categories=None):
        if not row:
            return None
        category = (categories or {}).get(row['category_id'], '')
        return {'id': row['_id'], 'ad': row['name'], 'kategori_id': row['category_id'],
                'kategori': category, 'tutar_kurus': row['amount_cents'], 'odeme_gunu': row['billing_day'],
                'baslangic_tarihi': row['start_date'], 'aktif': row['state'] == 'active',
                'durum': row['state'], 'periyot': row['cycle'], 'aciklama': row.get('note', '')}

    def subscriptions(self, search='', category_id=None, active=None):
        query = {'deleted': {'$ne': True}}
        normalized = normalize(search).strip()
        if normalized:
            query['search'] = {'$regex': re.escape(normalized)}
        if category_id is not None:
            query['category_id'] = object_id(category_id)
        if isinstance(active, str):
            if active not in ('active', 'paused', 'cancelled'):
                raise ValueError('Geçersiz abonelik durumu.')
            query['state'] = active
        elif active is not None:
            query['state'] = 'active' if active else {'$ne': 'active'}
        cats = {c['id']: c['ad'] for c in self.categories()}
        return [self._sub_public(r, cats) for r in self.store.subscriptions.find(query).sort('search', 1)]

    def subscription(self, key):
        return self._sub_public(self.store.subscriptions.find_one({'_id': object_id(key), 'deleted': {'$ne': True}}))

    @staticmethod
    def _sub_document(model):
        return {'name': model.ad.strip(), 'search': normalize(model.ad.strip()),
                'category_id': object_id(model.kategori_id), 'amount_cents': model.tutar_kurus,
                'billing_day': model.odeme_gunu, 'start_date': model.baslangic_tarihi,
                'state': model.state, 'cycle': model.periyot, 'note': model.aciklama.strip()}

    def add_subscription(self, model):
        model.validate()
        with self.db.operation():
            self._category(model.kategori_id)
            document = self._sub_document(model)
            # Abonelik oluşturulunca ilk üretim penceresi kalıcı olarak saklanır.
            # Sonraki düzenlemeler önceki aylarda yeni borç doğurmaz.
            document['generation_from'] = self._month_offset(-1).strftime('%Y-%m')
            key = self.store.subscriptions.insert_one(document).inserted_id
            self._generate_one(self.store.subscriptions.find_one({'_id': key}))
            return key

    def update_subscription(self, key, model):
        model.validate()
        key = object_id(key)
        with self.db.operation():
            self._category(model.kategori_id)
            previous = self.store.subscriptions.find_one({'_id': key, 'deleted': {'$ne': True}})
            if not previous:
                raise ValueError('Abonelik bulunamadı.')
            values = self._sub_document(model)
            # Üretim sınırı ilerler; düzenleme geçmişte olmayan bir dönemi oluşturamaz.
            values['generation_from'] = self.today.strftime('%Y-%m')
            if previous['state'] != 'active' and model.state == 'active':
                values['generation_from'] = self.today.strftime('%Y-%m')
            values['needs_sync'] = True
            values['prevent_past_generation'] = True
            self.store.subscriptions.update_one({'_id': key}, {'$set': values})
            self._sync_subscription(self.store.subscriptions.find_one({'_id': key}))

    def delete_subscription(self, key):
        key = object_id(key)
        with self.db.operation():
            # Soft delete geçmiş faturaların kaynak ilişkisini kaybetmez.
            self.store.subscriptions.update_one({'_id': key}, {'$set': {'deleted': True, 'state': 'cancelled', 'needs_sync': False}})
            self.store.invoices.update_many({'subscription_id': key, 'due_date': {'$gte': self.today.isoformat()},
                                             'payment': {'$exists': False}}, {'$set': {'voided': True}})

    @staticmethod
    def _billing_date(year, month, day):
        return date(year, month, min(day, calendar.monthrange(year, month)[1]))

    def _month_offset(self, offset):
        index = self.today.year * 12 + self.today.month - 1 + offset
        year, m = divmod(index, 12)
        return date(year, m + 1, 1)

    def _due(self, sub, year, month):
        starts = iso_date(sub['start_date'])
        if sub['cycle'] == 'yearly' and starts.month != month:
            return None
        due = self._billing_date(year, month, sub['billing_day'])
        return due if due >= starts else None

    def _invoice_values(self, sub, due):
        return {'title': sub['name'], 'search': sub['search'], 'category_id': sub['category_id'],
                'amount_cents': sub['amount_cents'], 'due_date': due.isoformat(),
                'note': 'Abonelikten otomatik oluşturuldu'}

    def _generate_one(self, sub):
        if sub['state'] != 'active' or sub.get('deleted'):
            return
        for offset in (-1, 0, 1):
            month = self._month_offset(offset)
            period = month.strftime('%Y-%m')
            if period < sub.get('generation_from', period):
                continue
            due = self._due(sub, month.year, month.month)
            key = {'subscription_id': sub['_id'], 'period': period}
            if due is None or self.store.deleted_periods.find_one(key):
                continue
            if sub.get('prevent_past_generation') and due < self.today:
                continue
            try:
                self.store.invoices.update_one(key, {'$setOnInsert': self._invoice_values(sub, due)}, upsert=True)
            except DuplicateKeyError:
                # Eş zamanlı üretimde benzersiz indeks son savunmadır.
                pass

    def _sync_subscription(self, sub):
        for invoice in self.store.invoices.find({'subscription_id': sub['_id'],
                'due_date': {'$gte': self.today.isoformat()}, 'payment': {'$exists': False}}):
            year, month = map(int, invoice['period'].split('-'))
            due = self._due(sub, year, month)
            skipped = self.store.deleted_periods.find_one({'subscription_id': sub['_id'], 'period': invoice['period']})
            if due and sub['state'] == 'active' and not skipped:
                if due < self.today:
                    # Gün değişikliği henüz gelmemiş vadeyi geçmişe çekmez.
                    # Tutar/kategori/ad yine güncellenir; yalnız eski vade korunur.
                    due=iso_date(invoice['due_date'])
                self.store.invoices.update_one({'_id': invoice['_id'], 'payment': {'$exists': False}},
                    {'$set': {**self._invoice_values(sub, due), 'voided': False}})
            else:
                self.store.invoices.update_one({'_id': invoice['_id'], 'payment': {'$exists': False}}, {'$set': {'voided': True}})
        self._generate_one(sub)
        self.store.subscriptions.update_one({'_id': sub['_id']}, {'$set': {'needs_sync': False}})

    def generate_invoices(self):
        with self.db.operation():
            self.reconcile()
            for sub in self.store.subscriptions.find({'deleted': {'$ne': True}}):
                if sub.get('needs_sync'):
                    self._sync_subscription(sub)
                else:
                    self._generate_one(sub)

    def reconcile(self):
        """Yarım kalan silmeleri ve ödeme projeksiyonunu tekrar çalıştırarak tamamla."""
        with self.db.operation():
            for sub in self.store.subscriptions.find({'deleted': True}, {'_id': 1}):
                self.store.invoices.update_many({'subscription_id': sub['_id'],
                    'due_date': {'$gte': self.today.isoformat()}, 'payment': {'$exists': False}}, {'$set': {'voided': True}})
            for skipped in self.store.deleted_periods.find():
                self.store.invoices.delete_many({'subscription_id': skipped['subscription_id'], 'period': skipped['period']})
            for row in self.store.invoices.find({'deleting': True}):
                self.store.invoices.delete_one({'_id': row['_id']})
            for row in self.store.invoices.find({'payment': {'$exists': True}}):
                self.store.payments.update_one({'invoice_id': row['_id']}, {'$set': row['payment']}, upsert=True)
            for payment in self.store.payments.find():
                if not self.store.invoices.find_one({'_id': payment['invoice_id'], 'payment': {'$exists': True}}):
                    self.store.payments.delete_one({'_id': payment['_id']})

    def add_invoice(self, model):
        model.validate()
        if model.abonelik_id is not None:
            raise ValueError('Otomatik faturalar abonelik üzerinden oluşturulur.')
        with self.db.operation():
            self._category(model.kategori_id)
            return self.store.invoices.insert_one({'title': model.baslik.strip(), 'search': normalize(model.baslik.strip()),
                'category_id': object_id(model.kategori_id), 'amount_cents': model.tutar_kurus,
                'due_date': model.son_odeme_tarihi, 'period': model.son_odeme_tarihi[:7],
                'subscription_id': None, 'note': model.aciklama.strip()}).inserted_id

    def _invoice_public(self, row, cats=None, subs=None):
        payment = row.get('payment', {})
        status = 'Ödendi' if payment else 'Gecikti' if iso_date(row['due_date']) < self.today else 'Bekliyor'
        return {'id': row['_id'], 'baslik': row['title'], 'kategori_id': row['category_id'],
                'kategori': (cats or {}).get(row['category_id'], ''), 'tutar_kurus': row['amount_cents'],
                'son_odeme_tarihi': row['due_date'], 'abonelik_id': row.get('subscription_id'),
                'abonelik_adi': (subs or {}).get(row.get('subscription_id'), ''), 'aciklama': row.get('note', ''),
                'donem': row['period'], 'durum': status, 'odeme_tarihi': payment.get('date'),
                'odenen_kurus': payment.get('amount_cents')}

    def invoice(self, key):
        row = self.store.invoices.find_one({'_id': object_id(key), 'voided': {'$ne': True}, 'deleting': {'$ne': True}})
        return self._invoice_public(row) if row else None

    def update_invoice(self, key, model):
        model.validate()
        key = object_id(key)
        with self.db.operation():
            self._category(model.kategori_id)
            row = self.store.invoices.find_one({'_id': key})
            if not row:
                raise ValueError('Fatura bulunamadı.')
            if row.get('subscription_id') is not None:
                raise ValueError('Otomatik fatura için kaynak aboneliği düzenleyin.')
            if row.get('payment'):
                raise ValueError('Önce ödemeyi geri alınız.')
            self.store.invoices.update_one({'_id': key, 'payment': {'$exists': False}}, {'$set': {
                'title': model.baslik.strip(), 'search': normalize(model.baslik.strip()),
                'category_id': object_id(model.kategori_id), 'amount_cents': model.tutar_kurus,
                'due_date': model.son_odeme_tarihi, 'period': model.son_odeme_tarihi[:7], 'note': model.aciklama.strip()}})

    def delete_invoice(self, key):
        key = object_id(key)
        with self.db.operation():
            row = self.store.invoices.find_one({'_id': key})
            if not row:
                return
            if row.get('subscription_id'):
                self.store.deleted_periods.update_one({'subscription_id': row['subscription_id'], 'period': row['period']},
                    {'$setOnInsert': {'deleted_date': self.today.isoformat()}}, upsert=True)
            self.store.invoices.update_one({'_id': key}, {'$set': {'deleting': True}})
            self.store.payments.delete_one({'invoice_id': key})
            self.store.invoices.delete_one({'_id': key})

    def mark_paid(self, key, payment_date=None):
        day = iso_date(payment_date) if payment_date else self.today
        if day > self.today:
            raise ValueError('Gelecekteki tarih ödeme tarihi olamaz.')
        key = object_id(key)
        with self.db.operation():
            row = self.store.invoices.find_one({'_id': key, 'voided': {'$ne': True}, 'deleting': {'$ne': True}})
            if not row:
                raise ValueError('Fatura bulunamadı.')
            payment = {'amount_cents': row['amount_cents'], 'date': day.isoformat()}
            changed = self.store.invoices.update_one({'_id': key, 'payment': {'$exists': False}}, {'$set': {'payment': payment}})
            if not changed.modified_count:
                raise ValueError('Bu fatura zaten ödenmiş.')
            self.store.payments.update_one({'invoice_id': key}, {'$set': payment}, upsert=True)

    def undo_payment(self, key):
        key = object_id(key)
        with self.db.operation():
            self.store.invoices.update_one({'_id': key}, {'$unset': {'payment': ''}})
            self.store.payments.delete_one({'invoice_id': key})

    def _filters(self, search='', category_id=None, status=None, start=None, end=None):
        query = {'voided': {'$ne': True}, 'deleting': {'$ne': True}}
        search = normalize(search).strip()
        if len(search) > 200:
            raise ValueError('Arama en fazla 200 karakter olmalıdır.')
        if search:
            query['search'] = {'$regex': re.escape(search)}
        if category_id is not None:
            query['category_id'] = object_id(category_id)
        dates = {}
        if start:
            dates['$gte'] = iso_date(start).isoformat()
        if end:
            dates['$lte'] = iso_date(end).isoformat()
        if start and end and start > end:
            raise ValueError('Başlangıç tarihi bitişten sonra olamaz.')
        if dates:
            query['due_date'] = dates
        if status == 'Ödendi':
            query['payment'] = {'$exists': True}
        elif status in ('Gecikti', 'Bekliyor'):
            query['payment'] = {'$exists': False}
            comparison = {'due_date': {'$lt' if status == 'Gecikti' else '$gte': self.today.isoformat()}}
            query['$and'] = [comparison]
        elif status is not None:
            raise ValueError('Geçersiz fatura durumu.')
        return query

    def invoices(self, search='', category_id=None, status=None, start=None, end=None):
        query = self._filters(search, category_id, status, start, end)
        cats = {c['id']: c['ad'] for c in self.categories()}
        # Yalnızca kaynak adı için gerekli alanlar okunur; fatura sorgusu sunucuda filtrelenir.
        subs = {s['_id']: s['name'] for s in self.store.subscriptions.find({}, {'name': 1})}
        return [self._invoice_public(r, cats, subs) for r in self.store.invoices.find(query).sort([('due_date', 1), ('_id', -1)])]

    def reminders(self, days=None):
        days = int(self.get_setting('hatirlatma_gun', '7')) if days is None else days
        if type(days) is not int or not 0 <= days <= 30:
            raise ValueError('Geçersiz hatırlatma süresi.')
        return self.invoices(status='Gecikti') + self.invoices(end=(self.today + timedelta(days=days)).isoformat(), status='Bekliyor')

    def claim_reminder(self):
        preferences=self.reminder_preferences()
        # Paneldeki gün aralığı ile seçilen bildirim günleri bağımsızdır.
        rows = [r for r in self.reminders(max(preferences['milestones'],default=0))
                if (r['durum']=='Gecikti' and preferences['overdue']) or
                   (iso_date(r['son_odeme_tarihi'])-self.today).days in preferences['milestones']]
        signature = self.today.isoformat() + ':' + ','.join(sorted(str(r['id']) + r['durum'] for r in rows))
        with self.db.operation():
            if not rows or self.get_setting('reminder_signature') == signature:
                return []
            self.store.settings.update_one({'_id': 'reminder_signature'}, {'$set': {'value': signature}}, upsert=True)
        return rows

    def summary(self, start, end):
        query = self._filters(start=start, end=end)
        pipeline = [{'$match': query}, {'$group': {'_id': None, 'toplam': {'$sum': '$amount_cents'},
            'odenen': {'$sum': {'$ifNull': ['$payment.amount_cents', 0]}}, 'adet': {'$sum': 1}}}]
        row = next(self.store.invoices.aggregate(pipeline), {'toplam': 0, 'odenen': 0, 'adet': 0})
        return {'toplam': row['toplam'], 'odenen': row['odenen'], 'kalan': row['toplam'] - row['odenen'], 'adet': row['adet']}

    def monthly_summary(self, year, month):
        return self.summary(date(year, month, 1).isoformat(), date(year, month, calendar.monthrange(year, month)[1]).isoformat())

    def category_report(self, year=None, month=None, start=None, end=None):
        if start is None:
            start = date(year, month, 1).isoformat()
            end = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
        rows = self.store.invoices.aggregate([{'$match': self._filters(start=start, end=end)},
            {'$group': {'_id': '$category_id', 'toplam': {'$sum': '$amount_cents'}}}, {'$sort': {'toplam': -1}}])
        cats = {r['id']: r['ad'] for r in self.categories()}
        return [{'kategori': cats.get(r['_id'], 'Diğer'), 'toplam': r['toplam']} for r in rows]

    def monthly_trend(self, months=6, year=None, month=None):
        if months not in range(1, 121):
            raise ValueError('Geçersiz rapor süresi.')
        year = year or self.today.year
        month = month or self.today.month
        self._period(year, month)
        current = year * 12 + month - 1
        trend = []
        for index in range(current - months + 1, current + 1):
            y, m = divmod(index, 12)
            report = self.monthly_summary(y, m + 1)
            trend.append({'ay': f'{y:04d}-{m+1:02d}', 'toplam': report['toplam'], 'odenen': report['odenen'],
                          'butce': int(self.get_setting(f'budget:{y:04d}-{m+1:02d}', 0))})
        return trend

    def dashboard_summary(self):
        reminders = self.reminders()
        return {**self.budget_summary(self.today.year, self.today.month),
                'aktif': self.store.subscriptions.count_documents({'state': 'active', 'deleted': {'$ne': True}}),
                'geciken': sum(r['durum'] == 'Gecikti' for r in reminders),
                'yaklasan': sum(r['durum'] == 'Bekliyor' for r in reminders)}

    @staticmethod
    def _csv_text(value):
        value = str(value)
        return "'" + value if value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else value

    def export_invoices(self, path, **filters):
        rows = self.invoices(**filters)
        with open(path, 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle, delimiter=';')
            writer.writerow(['Fatura', 'Kategori', 'Tutar (TL)', 'Son ödeme', 'Durum', 'Ödeme tarihi', 'Abonelik'])
            for row in rows:
                writer.writerow([self._csv_text(row['baslik']), self._csv_text(row['kategori']),
                    f"{Decimal(row['tutar_kurus']) / 100:.2f}".replace('.', ','), row['son_odeme_tarihi'],
                    row['durum'], row['odeme_tarihi'] or '', self._csv_text(row['abonelik_adi'])])
        return len(rows)

    def export_pdf(self, path, start, end):
        from .reporting import export_pdf
        return export_pdf(self, path, start, end)
