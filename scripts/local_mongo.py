"""Projeye ait, kimlik doğrulamalı MongoDB örneği. Ortak servise dokunmaz."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import quote_plus
import urllib.request
from uuid import uuid4
import zipfile
from pymongo import MongoClient
from pymongo.errors import PyMongoError,OperationFailure
from dotenv import dotenv_values
from app.database import ROOT,VeritabaniYoneticisi,COLLECTIONS
from app.backup import backup_database,read_backup
from app.integrity import check_integrity

MANAGED_DIR=ROOT/'.tools'/'mongodb-secure'
SERVICE_NAME='FaturaPlusMongoDB'
APP_DB='fatura_abonelik_takip'
DEMO_DB='fatura_abonelik_takip_demo'
RUNTIME_ACTIONS=['find','insert','update','remove','createCollection','createIndex',
                 'dropCollection','listCollections','listIndexes','collMod']


def create_runtime_account(admin,name,username,password,port):
    if name not in (APP_DB,DEMO_DB) and not name.startswith('fatura_test_'):
        raise ValueError('Uygulama dışındaki veritabanında hesap oluşturulamaz.')
    role='faturaplus_runtime'
    privileges=[{'resource':{'db':name,'collection':''},'actions':RUNTIME_ACTIONS}]
    info=admin[name].command('rolesInfo',role)
    if not info['roles']:admin[name].command('createRole',role,privileges=privileges,roles=[])
    if not admin[name].command('usersInfo',username)['users']:
        admin[name].command('createUser',username,pwd=password,roles=[{'role':role,'db':name}])
    return f'mongodb://{quote_plus(username)}:{quote_plus(password)}@127.0.0.1:{port}/?authSource={name}'


def private_file(path):
    """Yerel parola dosyalarını mevcut Windows kullanıcısı ve SYSTEM ile sınırla."""
    if os.name!='nt':
        path.chmod(0o600)
        return
    identity=subprocess.run(['whoami','/user','/fo','csv','/nh'],capture_output=True,text=True,check=True).stdout
    import csv,io
    sid=next(csv.reader(io.StringIO(identity)))[1].strip()
    subprocess.run(['icacls',str(path),'/inheritance:r','/grant:r',f'*{sid}:(F)','*S-1-5-18:(F)'],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


class Blob(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]


def protect(data,decrypt=False):
    """Yönetici parolası Windows DPAPI ile mevcut kullanıcıya bağlanır."""
    buffer=ctypes.create_string_buffer(data)
    incoming=Blob(len(data),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)))
    outgoing=Blob()
    crypt=ctypes.windll.crypt32
    if decrypt:
        ok=crypt.CryptUnprotectData(ctypes.byref(incoming),None,None,None,None,1,ctypes.byref(outgoing))
    else:
        ok=crypt.CryptProtectData(ctypes.byref(incoming),'FATURA+ MongoDB',None,None,None,1,ctypes.byref(outgoing))
    if not ok:raise RuntimeError('Yerel Windows parola koruması kullanılamadı.')
    try:return ctypes.string_at(outgoing.data,outgoing.size)
    finally:ctypes.windll.kernel32.LocalFree(outgoing.data)


def server_binary(prefer_installed=True):
    if prefer_installed:
        installed=list(Path(os.environ.get('ProgramFiles',r'C:\Program Files')).glob('MongoDB/Server/*/bin/mongod.exe'))
        if installed:return sorted(installed)[-1]
    target=Path(os.getenv('FATURA_MONGODB_CACHE') or ROOT/'.tools'/'mongodb-community').resolve()
    verified=target/'verified-download.json'
    if verified.exists():
        record=json.loads(verified.read_text(encoding='utf-8'))
        executable=target/record['relative_executable']
        if (executable.resolve().is_relative_to(target) and executable.is_file() and
                record['url'].startswith('https://fastdl.mongodb.org/windows/') and
                hashlib.sha256(executable.read_bytes()).hexdigest()==record['executable_sha256']):
            return executable
    with urllib.request.urlopen('https://downloads.mongodb.org/current.json',timeout=30) as response:
        metadata=json.load(response)
    release=next(v for v in metadata['versions'] if v['version'].startswith('8.0.') and '-' not in v['version'])
    download=next(d for d in release['downloads'] if d.get('target')=='windows' and d.get('arch')=='x86_64' and d.get('edition')=='base')
    archive=download['archive']
    if not archive['url'].startswith('https://fastdl.mongodb.org/windows/'):
        raise RuntimeError('Resmî MongoDB adresi doğrulanamadı.')
    target.mkdir(parents=True,exist_ok=True)
    path=target/'mongodb.zip'
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=archive['sha256']:
        urllib.request.urlretrieve(archive['url'],path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=archive['sha256']:
        raise RuntimeError('MongoDB arşiv özeti uyuşmuyor.')
    with zipfile.ZipFile(path) as bundle:
        for name in bundle.namelist():
            if not (target/name).resolve().is_relative_to(target.resolve()):
                raise RuntimeError('Arşiv dosya yolu geçersiz.')
        bundle.extractall(target)
    result=next(target.glob('*/bin/mongod.exe'))
    # Resmî ZIP'teki exe imzasız olabilir. Tüm arşiv resmî HTTPS metadata'daki
    # SHA-256 ile doğrulanır; önbellekteki executable ayrıca özetle denetlenir.
    verified.write_text(json.dumps({'url':archive['url'],'archive_sha256':archive['sha256'],
        'relative_executable':str(result.relative_to(target)),
        'executable_sha256':hashlib.sha256(result.read_bytes()).hexdigest()},indent=2),encoding='utf-8')
    return result


class LocalMongo:
    def __init__(self,directory=MANAGED_DIR,port=27018,executable=None):
        self.directory=Path(directory).resolve()
        if not self.directory.is_relative_to((ROOT/'.tools').resolve()):
            raise ValueError('Yönetilen MongoDB dizini proje .tools klasöründe olmalıdır.')
        self.port=port
        manifest=self.directory/'manifest.json'
        previous=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
        self.executable=Path(executable or previous.get('executable') or server_binary()).resolve()
        self.process=None
        self.directory.mkdir(parents=True,exist_ok=True)
        credential_file=self.directory/'credentials.dpapi'
        if credential_file.exists():
            self.credentials=json.loads(protect(credential_file.read_bytes(),decrypt=True))
        else:
            if (self.directory/'data'/'WiredTiger').exists():
                raise RuntimeError('Mevcut veri dizininin kimlik bilgileri yok; üzerine yazılmadı.')
            self.credentials={key:secrets.token_urlsafe(40) for key in ('admin','app','demo')}
            credential_file.write_bytes(protect(json.dumps(self.credentials).encode('utf-8')))
            private_file(credential_file)
        self.config=self.directory/'mongod.cfg'
        (self.directory/'data').mkdir(exist_ok=True)
        (self.directory/'log').mkdir(exist_ok=True)
        config=f'''storage:
  dbPath: {json.dumps(str(self.directory/'data'))}
systemLog:
  destination: file
  logAppend: true
  path: {json.dumps(str(self.directory/'log'/'mongod.log'))}
net:
  bindIp: 127.0.0.1
  port: {port}
security:
  authorization: enabled
'''
        if self.config.exists() and self.config.read_text(encoding='utf-8')!=config:
            raise RuntimeError('Yönetilen MongoDB ayarı beklenenden farklı; mevcut dosya korunuyor.')
        self.config.write_text(config,encoding='utf-8')
        (self.directory/'manifest.json').write_text(json.dumps({'owner':'FATURA+','executable':str(self.executable),
            'config':str(self.config),'port':port},indent=2),encoding='utf-8')

    def uri(self,account='admin'):
        user={'admin':'faturaplus_admin','app':'faturaplus_app','demo':'faturaplus_demo'}[account]
        source={'admin':'admin','app':APP_DB,'demo':DEMO_DB}[account]
        return f'mongodb://{user}:{quote_plus(self.credentials[account])}@127.0.0.1:{self.port}/?authSource={source}'

    def client(self,account='admin'):
        return MongoClient(self.uri(account),serverSelectionTimeoutMS=2000,connectTimeoutMS=2000,socketTimeoutMS=5000)

    def running(self):
        with socket.socket() as sock:return sock.connect_ex(('127.0.0.1',self.port))==0

    def start(self):
        if not self.running():
            self.process=subprocess.Popen([str(self.executable),'--config',str(self.config)],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            deadline=time.monotonic()+30
            while not self.running():
                if self.process.poll() is not None:raise RuntimeError('Yönetilen MongoDB başlatılamadı. Yerel sunucu logunu kontrol edin.')
                if time.monotonic()>deadline:raise RuntimeError('MongoDB başlatma zaman aşımı.')
                time.sleep(.15)
        # Localhost istisnası yalnız boş sunucudaki ilk yönetici oluşturulurken geçerlidir.
        try:
            with self.client() as admin:admin.admin.command('connectionStatus')
        except PyMongoError:
            with MongoClient(f'mongodb://127.0.0.1:{self.port}/',serverSelectionTimeoutMS=2000) as first:
                first.admin.command('createUser','faturaplus_admin',pwd=self.credentials['admin'],roles=['root'])
        with self.client() as admin:
            options=admin.admin.command('getCmdLineOpts')['parsed']
            if Path(options['storage']['dbPath']).resolve()!=self.directory/'data':
                raise RuntimeError('Port başka bir MongoDB örneğine ait; işlem durduruldu.')
            if options.get('security',{}).get('authorization')!='enabled':
                raise RuntimeError('Yönetilen örnekte kimlik doğrulama etkin değil; işlem durduruldu.')
            for account,name in [('app',APP_DB),('demo',DEMO_DB)]:
                role='faturaplus_runtime'
                privileges=[{'resource':{'db':name,'collection':''},'actions':RUNTIME_ACTIONS}]
                info=admin[name].command('rolesInfo',role,showPrivileges=True)
                if not info['roles']:
                    admin[name].command('createRole',role,privileges=privileges,roles=[])
                elif (len(info['roles'][0]['privileges'])!=1 or
                      info['roles'][0]['privileges'][0]['resource']!=privileges[0]['resource'] or
                      set(info['roles'][0]['privileges'][0]['actions'])!=set(RUNTIME_ACTIONS)):
                    raise RuntimeError('Uygulama rolü beklenenden farklı; otomatik genişletilmedi.')
                username='faturaplus_'+account
                if not admin[name].command('usersInfo',username)['users']:
                    admin[name].command('createUser',username,pwd=self.credentials[account],roles=[{'role':role,'db':name}])
        for account,name in [('app',APP_DB),('demo',DEMO_DB)]:
            manager=VeritabaniYoneticisi(name,self.uri(account))
            manager.close()
        return self

    def stop(self):
        if not self.running():return
        with self.client() as admin:
            options=admin.admin.command('getCmdLineOpts')['parsed']
            if Path(options['storage']['dbPath']).resolve()!=self.directory/'data':
                raise RuntimeError('Yabancı sunucu durdurulamaz.')
            try:admin.admin.command('shutdown',force=False)
            except PyMongoError:pass
        deadline=time.monotonic()+20
        while self.running() and time.monotonic()<deadline:time.sleep(.1)
        if self.process:self.process.wait(timeout=10)


def configure_environment(server):
    original=MANAGED_DIR/'environment-before.dpapi'
    if not original.exists() and (ROOT/'.env').exists():
        original.write_bytes(protect((ROOT/'.env').read_bytes()))
        private_file(original)
    values=dotenv_values(ROOT/'.env')
    # Yönetici parolası .env'ye yazılmaz; çalışma hesapları yalnız kendi DB'sine yetkilidir.
    values.update({'MONGODB_URI':server.uri('app'),'MONGODB_DATABASE':APP_DB,
                   'MONGODB_DEMO_URI':server.uri('demo'),
                   'MONGODB_TEST_URI':values.get('MONGODB_TEST_URI') or 'mongodb://127.0.0.1:27017/',
                   'MONGODB_SERVICE':SERVICE_NAME})
    temporary=ROOT/'.env.new'
    temporary.write_text(''.join(key+'='+json.dumps(str(value),ensure_ascii=False)+'\n' for key,value in values.items() if value is not None),encoding='utf-8')
    private_file(temporary)
    temporary.replace(ROOT/'.env')


def migrate_owned_databases(server):
    values=dotenv_values(ROOT/'.env')
    report={}
    for account,name in [('app',APP_DB),('demo',DEMO_DB)]:
        source_uri=(values.get('MONGODB_DEMO_URI') if account=='demo' else None) or values.get('MONGODB_URI','mongodb://127.0.0.1:27017/')
        if source_uri==server.uri(account):
            report[name]='already_configured'
            continue
        source=VeritabaniYoneticisi(name,source_uri)
        target=VeritabaniYoneticisi(name,server.uri(account))
        try:
            backup=backup_database(source)
            data=read_backup(backup)['data']
            fresh=not (target.db.invoices.count_documents({}) or target.db.subscriptions.count_documents({}))
            with target.operation():
                for collection,rows in data.items():
                    for row in rows:
                        if collection=='settings' and row['_id']=='_write_lock':continue
                        existing=target.db[collection].find_one({'_id':row['_id']})
                        if existing is not None:
                            if collection=='settings' and fresh:
                                target.db.settings.replace_one({'_id':row['_id']},row)
                                continue
                            # Varsayılan kategori/ayar kayıtları kaynakla eşlenir.
                            if collection=='categories' and existing.get('search')==row.get('search'):continue
                            if existing!=row and collection not in ('settings',):
                                raise RuntimeError('Hedefte farklı kullanıcı kaydı var; üzerine yazılmadı.')
                            continue
                        if collection=='categories':
                            duplicate=target.db.categories.find_one({'search':row['search']})
                            if duplicate:
                                # Yeni örnekte yalnız otomatik açılan boş varsayılanlar silinir.
                                if target.db.invoices.count_documents({}) or target.db.subscriptions.count_documents({}):
                                    raise RuntimeError('Kategori eşleşmesi için hedefin boş olması gerekir.')
                                target.db.categories.delete_one({'_id':duplicate['_id']})
                        target.db[collection].insert_one(row)
                issues=check_integrity(target)
                if issues:raise RuntimeError('Güvenli veritabanı ilişki doğrulaması başarısız.')
                for collection in ('subscriptions','invoices','payments','deleted_periods'):
                    if target.db[collection].count_documents({})!=len(data[collection]):
                        raise RuntimeError('Taşıma kayıt sayıları uyuşmuyor.')
            report[name]={'backup':str(backup),'counts':{c:len(data[c]) for c in ('subscriptions','invoices','payments','deleted_periods')}}
        finally:
            source.close()
            target.close()
    configure_environment(server)
    (ROOT/'backups'/'secure-migration-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--migrate',action='store_true')
    parser.add_argument('--stop',action='store_true')
    parser.add_argument('--register-service',action='store_true')
    parser.add_argument('--bootstrap-empty',action='store_true',help='Yeni, boş ve izole taşınabilir kurulum; eski kaynağı taşımaz.')
    parser.add_argument('--port',type=int,default=27018)
    parser.add_argument('--download-server',action='store_true')
    args=parser.parse_args()
    binary=server_binary(prefer_installed=False) if args.download_server else None
    server=LocalMongo(port=args.port,executable=binary)
    if args.stop:server.stop();return
    server.start()
    if args.migrate:migrate_owned_databases(server)
    if args.bootstrap_empty:
        if (ROOT/'data'/'faturaplus.sqlite3').exists():
            raise RuntimeError('Eski SQLite bulunan projede boş kurulum kullanılamaz.')
        configure_environment(server)
    if args.register_service:
        register_service(server)
    print('Kimlik doğrulamalı FATURA+ MongoDB hazır. Port:',server.port)


def register_service(server):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Services'+chr(92)+SERVICE_NAME):
            return
    except FileNotFoundError:pass
    server.stop()
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            from scripts.register_mongo_service import register
            register()
        else:
            # Komutta parola yoktur. UAC normal Windows onayıdır.
            executable=str(Path(sys.executable).resolve()).replace("'","''")
            working=str(ROOT).replace("'","''")
            command=(f"$p=Start-Process -FilePath '{executable}' -Verb RunAs -WindowStyle Hidden "
                     f"-WorkingDirectory '{working}' -ArgumentList '-m scripts.register_mongo_service' -Wait -PassThru;exit $p.ExitCode")
            result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True)
            if result.returncode:raise RuntimeError('Windows servis onayı/kurulumu tamamlanmadı.')
    except Exception:
        server.start()
        raise
    server.start()


if __name__=='__main__':
    try:main()
    except Exception as exc:
        if isinstance(exc,RuntimeError):print(str(exc))
        print('Güvenli MongoDB hazırlığı tamamlanamadı. Veri dizini ve kaynak kayıtlar korunmuştur.')
        raise SystemExit(1)
