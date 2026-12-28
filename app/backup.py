"""Yalnızca seçili uygulama veritabanı için Extended JSON yedekleme."""
import gzip
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from bson import json_util
from .database import COLLECTIONS, ROOT


def backup_database(manager, directory=None):
    directory = Path(directory or ROOT / 'backups')
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    path = directory / f'{manager.name}-{stamp}.json.gz'
    with manager.operation():
        data = {name: list(manager.db[name].find({'_id': {'$ne': '_write_lock'}} if name == 'settings' else {})) for name in COLLECTIONS}
        payload = json_util.dumps(data, ensure_ascii=False)
        envelope = {'format': 'faturaplus-backup-v1', 'database': manager.name,
                    'created_utc': stamp, 'sha256': hashlib.sha256(payload.encode('utf-8')).hexdigest(),
                    'payload': payload, 'counts': {k: len(v) for k, v in data.items()}}
        with gzip.open(path, 'wt', encoding='utf-8') as stream:
            stream.write(json_util.dumps(envelope, ensure_ascii=False))
        checked = read_backup(path)
        if checked['counts'] != envelope['counts']:
            raise ValueError('Yedek doğrulanamadı.')
        manager.db.settings.update_one({'_id':'_last_backup'},{'$set':{'value':{
            'completed_at':datetime.now(timezone.utc).isoformat(),'file_name':path.name,
            'counts':envelope['counts']}}},upsert=True)
    return path


def read_backup(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        raw = stream.read(100_000_001)
    if len(raw) > 100_000_000:
        raise ValueError('Yedek bu masaüstü uygulamasının 100 MB sınırını aşıyor.')
    envelope = json_util.loads(raw)
    if envelope.get('format') != 'faturaplus-backup-v1':
        raise ValueError('Desteklenmeyen yedek biçimi.')
    if hashlib.sha256(envelope['payload'].encode('utf-8')).hexdigest() != envelope['sha256']:
        raise ValueError('Yedek bütünlük kontrolü başarısız.')
    data = json_util.loads(envelope['payload'])
    if set(data) != set(COLLECTIONS) or any(not isinstance(v, list) for v in data.values()):
        raise ValueError('Yedek koleksiyonları geçersiz.')
    if envelope['counts'] != {k: len(v) for k, v in data.items()}:
        raise ValueError('Yedek kayıt sayıları uyuşmuyor.')
    envelope['data'] = data
    return envelope


def restore_database(manager, path, confirmation, backup_dir=None):
    """Açık onay + aynı DB adı + staging doğrulaması + geri dönüş yedeği."""
    if confirmation != manager.name:
        raise ValueError('Geri yükleme için veritabanı adını yazarak açık onay verin.')
    envelope = read_backup(path)
    if envelope['database'] != manager.name:
        raise ValueError('Bu yedek farklı bir veritabanına ait; geri yükleme engellendi.')
    from .integrity import check_integrity
    # Hazırlık koleksiyonları aynı veritabanındadır: uygulama hesabına başka
    # veritabanlarında yetki veya dropDatabase izni vermek gerekmez.
    prefix='_restore_'+uuid4().hex+'_'
    names={name:prefix+name for name in COLLECTIONS}
    class StagingView:
        def __getattr__(self,name):
            if name not in names: raise AttributeError(name)
            return manager.db[names[name]]
        def __getitem__(self,name):
            return manager.db[names[name]]
    staging=SimpleNamespace(db=StagingView())
    created=[]
    try:
        for name, rows in envelope['data'].items():
            options=manager.db[name].options()
            manager.db.create_collection(names[name],validator=options.get('validator',{}))
            created.append(names[name])
            for index_name,info in manager.db[name].index_information().items():
                if index_name=='_id_':continue
                staging.db[name].create_index(info['key'],**{key:info[key] for key in
                    ('unique','sparse','partialFilterExpression') if key in info})
            if rows:
                staging.db[name].insert_many(rows)
        issues = check_integrity(staging)
        if issues:
            raise ValueError('Yedek ilişki kontrolü başarısız: ' + '; '.join(issues[:3]))
        with manager.operation():
            safety = backup_database(manager, backup_dir)
            # İşlem yarıda kalırsa tam geri dönüş yedeği diskte kalır.
            try:
                for name, rows in envelope['data'].items():
                    condition = {'_id': {'$nin': ['_write_lock','_last_backup']}} if name == 'settings' else {}
                    manager.db[name].delete_many(condition)
                    if name=='settings':rows=[r for r in rows if r['_id'] not in ('_write_lock','_last_backup')]
                    if rows:
                        manager.db[name].insert_many(rows)
            except Exception:
                # Süreç canlıysa anında geri dön. Güç kesilmesinde diskteki
                # safety yedeği aynı açık onaylı akışla tekrar yüklenebilir.
                previous = read_backup(safety)['data']
                for name, rows in previous.items():
                    condition = {'_id': {'$nin': ['_write_lock','_last_backup']}} if name == 'settings' else {}
                    manager.db[name].delete_many(condition)
                    if name=='settings':rows=[r for r in rows if r['_id'] not in ('_write_lock','_last_backup')]
                    if rows:
                        manager.db[name].insert_many(rows)
                raise
        return safety
    finally:
        for name in created:manager.db[name].drop()
