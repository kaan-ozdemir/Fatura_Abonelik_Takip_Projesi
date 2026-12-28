"""Yalnız FATURA+ yönetilen örneğini NetworkService hesabıyla kaydeder."""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
import winreg
from app.database import ROOT

NAME='FaturaPlusMongoDB'


def register():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError('Windows servis kaydı yönetici onayı gerektirir.')
    directory=(ROOT/'.tools'/'mongodb-secure').resolve()
    metadata=json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    config=Path(metadata['config']).resolve()
    executable=Path(metadata['executable']).resolve()
    if metadata.get('owner')!='FATURA+' or config!=directory/'mongod.cfg' or not executable.is_file():
        raise RuntimeError('Yönetilen servis yolları doğrulanamadı.')
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Services'+chr(92)+NAME) as key:
            current=winreg.QueryValueEx(key,'ImagePath')[0]
        if str(config).lower() not in current.lower():
            raise RuntimeError('Aynı isimde başka servis var; değiştirilmedi.')
        existing=True
    except FileNotFoundError:
        existing=False
    # Hesap yalnız sunucunun veri/log klasörlerinde yazma yetkisi alır.
    for path,rights in [(directory,'(RX)'),(config,'(R)'),
                         (directory/'data','(OI)(CI)(M)'),(directory/'log','(OI)(CI)(M)')]:
        command=['icacls',str(path),'/grant','*S-1-5-20:'+rights]
        if path.name in ('data','log'):command+=['/T','/C']
        subprocess.run(command,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if not existing:
        commandline=subprocess.list2cmdline([str(executable),'--config',str(config),'--service'])
        subprocess.run(['sc.exe','create',NAME,'binPath=',commandline,'start=','auto',
            'obj=','NT AUTHORITY\\NetworkService','DisplayName=','FATURA+ MongoDB'],check=True,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    check=subprocess.run(['sc.exe','query',NAME],capture_output=True,text=True)
    if 'RUNNING' not in check.stdout:
        subprocess.run(['sc.exe','start',NAME],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    (ROOT/'test-results').mkdir(exist_ok=True)
    (ROOT/'test-results'/'service-registration.json').write_text(json.dumps(
        {'service':NAME,'registered':True,'automatic':True,'account':'NetworkService'}),encoding='utf-8')


if __name__=='__main__':
    try:register()
    except Exception:
        print('FATURA+ servis kaydı tamamlanamadı. Mevcut ortak MongoDB servisi değiştirilmedi.',file=sys.stderr)
        raise SystemExit(1)
