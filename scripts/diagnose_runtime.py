"""Native çökmeleri ana süreçten ayıran bağımsız sürüm/DLL tanılaması."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

PRELUDE = '''import ctypes, faulthandler, sys
if sys.platform == 'win32':
    ctypes.windll.kernel32.SetErrorMode(2)
faulthandler.enable()
'''
QT = '''from PyQt5.QtCore import qInstallMessageHandler, QTimer, QLibraryInfo, QT_VERSION_STR, PYQT_VERSION_STR
qInstallMessageHandler(lambda level, context, message: print('QT MESSAGE:', message, flush=True))
from PyQt5.QtWidgets import QApplication
print('BEFORE QApplication', QT_VERSION_STR, PYQT_VERSION_STR, QLibraryInfo.location(QLibraryInfo.PluginsPath), flush=True)
if sys.platform == 'win32':
    kernel = ctypes.windll.kernel32
    kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel.GetModuleHandleW.restype = ctypes.c_void_p
    kernel.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
    module_path = ctypes.create_unicode_buffer(32768)
    kernel.GetModuleFileNameW(kernel.GetModuleHandleW('Qt5Core.dll'), module_path, 32768)
    print('LOADED Qt5Core:', module_path.value, flush=True)
app = QApplication([])
print('AFTER QApplication', flush=True)
QTimer.singleShot(100, app.quit)
app.exec_()
print('QT CLEAN EXIT', flush=True)
'''


def diagnose(python=None, platform='minimal', output_name='runtime-diagnostics.json'):
    python = str(Path(python or sys.executable).resolve())
    cases = {
        'qt_only': QT,
        'mongo_only': "from pymongo import MongoClient;c=MongoClient('mongodb://127.0.0.1:27017/',serverSelectionTimeoutMS=3000);print(c.admin.command('ping'));c.close()",
        'matplotlib_only': "from matplotlib.figure import Figure;from matplotlib.backends.backend_agg import FigureCanvasAgg;f=Figure();f.subplots().plot([1,2],[2,1]);FigureCanvasAgg(f).draw();print('MATPLOTLIB OK')",
        'combined': 'from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg\nimport pymongo\n' + QT,
    }
    env = dict(os.environ, QT_QPA_PLATFORM=platform, PYTHONIOENCODING='utf-8')
    result = {}
    for name, code in cases.items():
        try:
            run = subprocess.run([python or sys.executable, '-u', '-X', 'faulthandler', '-c', PRELUDE + code],
                                 capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=12, env=env)
            result[name] = {'exit_code': run.returncode, 'stdout': run.stdout, 'stderr': run.stderr}
        except subprocess.TimeoutExpired as exc:
            result[name] = {'exit_code': 'timeout', 'stdout': str(exc.stdout), 'stderr': str(exc.stderr)}
        print(name, result[name], flush=True)
    output = Path('test-results')
    output.mkdir(exist_ok=True)
    (output / output_name).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--python')
    parser.add_argument('--platform', default='minimal')
    parser.add_argument('--output', default='runtime-diagnostics.json')
    args = parser.parse_args()
    results = diagnose(args.python, args.platform, args.output)
    raise SystemExit(0 if all(r['exit_code'] == 0 for r in results.values()) else 1)
