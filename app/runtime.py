"""Qt import edilmeden önce desteklenen yerel çalışma ortamını hazırlar."""
import faulthandler
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import struct
import sys

_dll_handles = []
_crash_log = None


def prepare_runtime():
    global _crash_log
    if struct.calcsize('P') != 8 or not (3, 12) <= sys.version_info[:2] <= (3, 14):
        raise RuntimeError('64-bit Python 3.12–3.14 gerekir. kurulum.bat ile ortamı hazırlayın.')
    expected = {'PyQt5': '5.15.11', 'PyQt5-Qt5': '5.15.2', 'PyQt5-sip': '12.20.2'}
    try:
        for package, pinned in expected.items():
            if version(package) != pinned:
                raise RuntimeError(f'{package} sürümü doğrulanan sürümle uyuşmuyor ({pinned}). kurulum.bat çalıştırın.')
    except PackageNotFoundError:
        raise RuntimeError('Qt paketleri eksik. kurulum.bat çalıştırın.') from None
    import PyQt5
    qt = Path(PyQt5.__file__).resolve().parent / 'Qt5'
    plugin = qt / 'plugins'
    if not (plugin / 'platforms' / ('qwindows.dll' if os.name == 'nt' else 'libqxcb.so')).is_file():
        raise RuntimeError('Qt platform eklentisi eksik. Sanal ortamı kurulum.bat ile onarın.')
    # OpenCV / başka Qt kurulumlarından miras kalan eklenti yolları bu sürece taşınmaz.
    os.environ['QT_API'] = 'pyqt5'
    os.environ['QT_PLUGIN_PATH'] = str(plugin)
    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(plugin / 'platforms')
    if os.name == 'nt':
        _dll_handles.append(os.add_dll_directory(str(qt / 'bin')))
    logs = Path(__file__).resolve().parents[1] / 'logs'
    logs.mkdir(exist_ok=True)
    _crash_log = (logs / 'native-crash.log').open('a', encoding='utf-8')
    faulthandler.enable(_crash_log, all_threads=True)
