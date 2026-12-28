"""Windows kurulumu. PowerShell yürütme politikasını değiştirmez."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import venv
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]


def run(arguments, capture=False):
    result = subprocess.run([str(a) for a in arguments], cwd=ROOT, check=False,
                            capture_output=capture, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        raise RuntimeError('Komut başarısız: ' + str(arguments[0]) + f' (kod {result.returncode})')
    return result.stdout.strip() if capture else ''


def powershell(command):
    return run(['powershell.exe', '-NoProfile', '-Command',
                '[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; ' + command], capture=True)


def service_info(name='MongoDB'):
    if name not in ('MongoDB','FaturaPlusMongoDB'):raise RuntimeError('Servis adı geçersiz.')
    raw = powershell("$s=Get-Service -Name '"+name+"' -ErrorAction SilentlyContinue; if($s){$s | Select-Object Name,@{n='Status';e={$_.Status.ToString()}},@{n='StartType';e={$_.StartType.ToString()}} | ConvertTo-Json -Compress}")
    return json.loads(raw) if raw else None


def install_mongo():
    winget = shutil.which('winget')
    if winget:
        try:
            info = run([winget, 'show', '--id', 'MongoDB.Server', '--exact', '--source', 'winget', '--accept-source-agreements'], True)
            if 'fastdl.mongodb.org' not in info or 'MongoDB' not in info:
                raise RuntimeError('Paket yayıncısı doğrulanamadı.')
            run([winget, 'install', '--id', 'MongoDB.Server', '--exact', '--source', 'winget', '--silent', '--accept-source-agreements', '--accept-package-agreements'])
            return
        except RuntimeError:
            print('winget kurulumu başarısız; resmî imzalı MSI deneniyor.')
    with urllib.request.urlopen('https://downloads.mongodb.org/current.json', timeout=30) as response:
        metadata = json.load(response)
    version = next(v for v in metadata['versions'] if re.fullmatch(r'8\.0\.\d+', v['version']))
    download = next(d for d in version['downloads'] if d.get('target') == 'windows' and d.get('arch') == 'x86_64' and d.get('edition') == 'base')
    if not download['msi'].startswith('https://fastdl.mongodb.org/windows/'):
        raise RuntimeError('Resmî indirme adresi doğrulanamadı.')
    tools = ROOT / '.tools'
    tools.mkdir(exist_ok=True)
    installer = tools / 'mongodb-community.msi'
    urllib.request.urlretrieve(download['msi'], installer)
    safe_path = str(installer).replace("'", "''")
    valid = powershell(f"$s=Get-AuthenticodeSignature -LiteralPath '{safe_path}'; if($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match 'MongoDB'){{'VALID'}}else{{exit 1}}")
    if valid != 'VALID':
        raise RuntimeError('MongoDB yayıncı imzası geçersiz.')
    print('MongoDB Windows servisi kurulumu yönetici onayı gerektirir; Windows izin penceresi açılacak.')
    # UAC onayı işletim sisteminden istenir; korumalar kapatılmaz.
    powershell(f"$p=Start-Process msiexec.exe -Verb RunAs -WindowStyle Hidden -ArgumentList @('/i','\"{safe_path}\"','/qn','ADDLOCAL=ServerService','REBOOT=ReallySuppress') -Wait -PassThru; if($p.ExitCode -notin @(0,3010)){{exit 1}}")


def setup(check_only=False,portable=False,port=27018):
    if os.name != 'nt':
        raise RuntimeError('Bu kurulum yardımcısı Windows içindir.')
    print('Windows:', sys.getwindowsversion())
    if not (3, 12) <= sys.version_info[:2] <= (3, 14):
        raise RuntimeError('64-bit Python 3.12–3.14 gerekir; Python 3.13 önerilir.')
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError('64-bit Python gerekir.')
    print('Python:', sys.executable)
    target = ROOT / '.venv' / 'Scripts' / 'python.exe'
    if not check_only:
        valid = target.exists() and subprocess.run([str(target), '-c', 'import sys;sys.exit(0 if (3,12)<=sys.version_info[:2]<=(3,14) else 1)'], capture_output=True).returncode == 0
        if not valid:
            old = (ROOT / '.venv').resolve()
            destination = (ROOT / ('.venv.eski-' + datetime.now().strftime('%Y%m%d-%H%M%S'))).resolve()
            if old.parent != ROOT or destination.parent != ROOT:
                raise RuntimeError('Sanal ortam yolu güvenli değil.')
            if old.exists():
                old.rename(destination)
            venv.EnvBuilder(with_pip=True).create(ROOT / '.venv')
        requirements = ROOT / 'requirements.lock.txt'
        if not requirements.is_file():
            requirements = ROOT / 'requirements.txt'
        run([target, '-m', 'pip', 'install', '-r', requirements])
        if not (ROOT / '.env').exists():
            shutil.copy2(ROOT / '.env.example', ROOT / '.env')
    elif not target.exists():
        raise RuntimeError('Sanal ortam yok. kurulum.bat çalıştırın.')
    if portable:
        if check_only:
            run([target,'-m','scripts.check_connection'])
        else:
            run([target,'-m','scripts.local_mongo','--bootstrap-empty','--download-server','--port',str(port)])
            run([target,'-m','scripts.check_connection'])
        print('TAŞINABİLİR İZOLE KURULUM BAŞARILI; Windows servisi oluşturulmadı.')
        return
    connection=run([target,'-c',"import json;from dotenv import dotenv_values;from urllib.parse import urlsplit;v=dotenv_values('.env');u=v.get('MONGODB_URI','mongodb://127.0.0.1:27017/');print(json.dumps({'service':v.get('MONGODB_SERVICE','MongoDB'),'local':urlsplit(u).hostname in ('localhost','127.0.0.1','::1')}))"],True)
    options=json.loads(connection)
    if not options['local']:
        run([target,'-m','scripts.check_connection'])
        print('Uzak veritabanı bağlantısı doğrulandı; yerel servis değiştirilmedi.')
        return
    service_name=options['service']
    info = service_info(service_name)
    if not info and service_name=='FaturaPlusMongoDB' and not check_only:
        run([target,'-m','scripts.local_mongo','--migrate','--register-service'])
        info=service_info(service_name)
    if not info:
        existing = list(Path(os.environ.get('ProgramFiles', r'C:\Program Files')).glob('MongoDB/Server/*/bin/mongod.exe'))
        if existing:
            raise RuntimeError('MongoDB dosyaları var ancak servis yok. Mevcut kurulum korunmuştur; servis yapılandırması gerekir.')
        if check_only:
            raise RuntimeError('MongoDB servisi yok.')
        install_mongo()
        info = service_info(service_name)
        if not info:
            raise RuntimeError('MongoDB kurulumu sonrasında servis bulunamadı.')
    if info['Status'] != 'Running':
        if check_only:
            raise RuntimeError('MongoDB servisi çalışmıyor.')
        powershell("Start-Service "+service_name+" -ErrorAction Stop")
    if info['StartType'] != 'Automatic' and not check_only:
        powershell("Set-Service "+service_name+" -StartupType Automatic -ErrorAction Stop")
    print('MongoDB servisi:', service_info(service_name))
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Services'+chr(92)+service_name) as key:
        image = winreg.QueryValueEx(key, 'ImagePath')[0]
    match = re.search(r'--config\s+"([^"]+)"', image)
    if match:
        config = Path(match[1]).read_text(encoding='utf-8')
        bind = re.search(r'^\s*bindIp:\s*([^#\r\n]+)', config, re.M)
        if bind and bind[1].strip() not in ('127.0.0.1', 'localhost', '127.0.0.1,::1'):
            print('UYARI: Mevcut MongoDB localhost dışında dinliyor; mevcut yapılandırma değiştirilmedi.')
        for label in ('dbPath', 'path'):
            found = re.search(r'^\s*' + label + r':\s*(.+)', config, re.M)
            if found:
                location = Path(found[1].strip().strip('"'))
                if not (location if label == 'dbPath' else location.parent).is_dir():
                    raise RuntimeError('MongoDB veri/log dizini bulunamadı.')
    for tool in ('mongosh', 'mongodump', 'mongorestore'):
        print(tool + ':', shutil.which(tool) or 'PATH üzerinde yok; uygulama ve doğrulanan PyMongo yedeği için gerekli değil.')
    if not check_only and service_name!='FaturaPlusMongoDB':
        run([target,'-m','scripts.local_mongo','--migrate','--register-service'])
    if not check_only and (ROOT/'data'/'faturaplus.sqlite3').exists():
        run([target,'-m','scripts.migrate_sqlite'])
    run([target, '-m', 'scripts.check_connection'])
    print('KURULUM / KONTROL BAŞARILI. baslat.bat ile açabilirsiniz.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--portable',action='store_true',help='Yeni klasörde izole Python/MongoDB kurulumunu Windows servisi olmadan yapar.')
    parser.add_argument('--port',type=int,default=27018)
    args = parser.parse_args()
    try:
        setup(args.check_only,args.portable,args.port)
    except Exception as exc:
        print('KURULUM BAŞARISIZ:', exc, file=sys.stderr)
        print('Servis yönetimi için gerekirse kurulum.bat dosyasını yönetici olarak çalıştırın.', file=sys.stderr)
        raise SystemExit(1)
