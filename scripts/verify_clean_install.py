"""Mevcut kurulumdan ayrı klasörde yeni Python, yeni venv ve yeni MongoDB kabul testi.

Bu bir temiz Windows VM testi değildir; sistem Python/MongoDB kurulumları kullanılmaz.
"""
import base64
import hashlib
import gzip
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request
from uuid import uuid4
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def public_json(url):
    with urllib.request.urlopen(url,timeout=30) as response:data=response.read()
    return json.loads(gzip.decompress(data) if data[:2]==b'\x1f\x8b' else data)


def download_python():
    version='3.13.11'
    folder=ROOT/'.tools'/'clean-python313'
    executable=folder/'tools'/'python.exe'
    receipt=folder/'verified-python.json'
    if executable.is_file() and receipt.is_file():
        record=json.loads(receipt.read_text(encoding='utf-8'))
        if hashlib.sha256(executable.read_bytes()).hexdigest()==record['executable_sha256']:
            return executable
    folder.mkdir(parents=True,exist_ok=True)
    registration=f'https://api.nuget.org/v3/registration5-gz-semver2/python/{version}.json'
    info=public_json(registration)
    entry=info['catalogEntry']
    if isinstance(entry,str):
        entry=public_json(entry)
    archive=folder/'python.nupkg'
    if not archive.exists() or base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()!=entry['packageHash']:
        urllib.request.urlretrieve(f'https://api.nuget.org/v3-flatcontainer/python/{version}/python.{version}.nupkg',archive)
    if entry.get('packageHashAlgorithm')!='SHA512' or base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()!=entry['packageHash']:
        raise RuntimeError('Resmî Python paket özeti doğrulanamadı.')
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if not (folder/name).resolve().is_relative_to(folder.resolve()):raise RuntimeError('Python arşiv yolu geçersiz.')
        bundle.extractall(folder)
    safe=str(executable).replace("'","''")
    checked=subprocess.run(['powershell.exe','-NoProfile','-Command',
        f"$s=Get-AuthenticodeSignature -LiteralPath '{safe}';if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch 'Python Software Foundation'){{exit 1}}"],capture_output=True)
    if checked.returncode:raise RuntimeError('Python yayıncı imzası doğrulanamadı.')
    receipt.write_text(json.dumps({'version':version,'package_sha512':entry['packageHash'],
        'executable_sha256':hashlib.sha256(executable.read_bytes()).hexdigest()}),encoding='utf-8')
    return executable


def verify():
    from scripts.local_mongo import server_binary
    # Kurulu sistem mongod'u yerine resmî indirilip doğrulanan arşiv kullanılır.
    binary=server_binary(prefer_installed=False)
    stamp=uuid4().hex[:10]
    target=ROOT/'.tools'/('clean-install-'+stamp)
    target.mkdir(parents=True)
    for directory in ('app','scripts'):
        shutil.copytree(ROOT/directory,target/directory,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for name in ('main.py','requirements.txt','requirements.lock.txt','.env.example','kurulum.bat','baslat.bat'):
        shutil.copy2(ROOT/name,target/name)
    print('CLEAN_STAGE new_project_folder',flush=True)
    python=download_python()
    print('CLEAN_STAGE official_python_verified',flush=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    env=dict(os.environ,FATURA_BOOTSTRAP_PYTHON=str(python),PYTHONIOENCODING='utf-8',QT_QPA_PLATFORM='windows')
    env['FATURA_MONGODB_CACHE']=str(binary.parents[2])
    for key in ('PYTHONHOME','PYTHONPATH','MONGODB_URI','MONGODB_DATABASE','MONGODB_DEMO_URI','MONGODB_TEST_URI','MONGODB_SERVICE'):
        env.pop(key,None)
    env['PATH']=os.pathsep.join([os.environ.get('SystemRoot',r'C:\Windows'),
        str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'),
        str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0')])
    log_path=ROOT/'test-results'/'clean-install.log'
    report={'target':str(target),'isolated_port':port,'clean_windows_vm':False,'checks':{}}
    child_python=target/'.venv'/'Scripts'/'python.exe'
    started=False
    with log_path.open('w',encoding='utf-8') as log:
        def run(args,timeout=900):
            result=subprocess.run([str(a) for a in args],cwd=target,env=env,
                stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
            log.flush()
            if result.returncode:raise RuntimeError('İzole kurulum adımı başarısız. clean-install.log dosyasını kontrol edin.')
        try:
            run(['cmd.exe','/c',str(target/'kurulum.bat'),'--portable','--port',str(port)])
            started=True
            report['checks']['fresh_python_venv_packages_mongodb_setup']=True
            print('CLEAN_STAGE setup_passed',flush=True)
            run([child_python,'-m','pip','check'])
            run([child_python,'-c',"from app.database import VeritabaniYoneticisi;from app.services import OdemeYoneticisi;from app.models import Fatura;d=VeritabaniYoneticisi();s=OdemeYoneticisi(d);c=s.categories()[0]['id'];k=s.add_invoice(Fatura('Acceptance',c,10000,s.today.isoformat()));s.mark_paid(k);assert s.invoice(k)['durum']=='Ödendi';s.undo_payment(k);s.delete_invoice(k);assert not s.invoices();d.close();print('FRESH_AUTHENTICATED_CRUD_OK')"])
            report['checks']['authenticated_crud_and_dependencies']=True
            run([child_python,'-m','scripts.demo'])
            report['checks']['isolated_demo_created']=True
            run(['cmd.exe','/c',str(target/'baslat.bat'),'--demo','--smoke-test'],timeout=45)
            report['checks']['launcher_and_five_native_windows_screens']=True
            for i in range(5):
                if not (target/'test-results'/f'smoke-{i}.png').is_file():raise RuntimeError('Yeni kurulum ekran çıktısı eksik.')
            print('CLEAN_STAGE five_screens_passed',flush=True)
        finally:
            if child_python.is_file():
                # Yalnız bu kabul testinin portu/veri dizini durdurulur.
                subprocess.run([str(child_python),'-m','scripts.local_mongo','--port',str(port),'--stop'],
                    cwd=target,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=30)
            report['success']=len(report['checks'])==4 and all(report['checks'].values())
            (ROOT/'test-results'/'clean-install-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('CLEAN_INSTALL_SUCCESS',report['success'],flush=True)
    return report


if __name__=='__main__':
    try:verify()
    except Exception:
        print('Temiz klasör kabul testi tamamlanamadı; test-results/clean-install.log dosyasına bakın.')
        raise SystemExit(1)
