"""Native Qt başlatmayı alt süreçlerde doğrular; çökme ana test sürecini bozmaz."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class RuntimeTests(unittest.TestCase):
    def test_five_independent_qt_matplotlib_starts(self):
        code = '''import faulthandler
faulthandler.enable()
from app.runtime import prepare_runtime
prepare_runtime()
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
app=QApplication([])
figure=Figure()
figure.subplots().plot([1,2],[2,1])
canvas=FigureCanvasQTAgg(figure)
canvas.draw()
QTimer.singleShot(30,app.quit)
app.exec_()
print('NATIVE_OK')
'''
        env=dict(os.environ,QT_QPA_PLATFORM='windows' if os.name=='nt' else 'offscreen',PYTHONIOENCODING='utf-8')
        for index in range(5):
            with self.subTest(start=index+1):
                result=subprocess.run([sys.executable,'-u','-X','faulthandler','-c',code],
                    cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertIn('NATIVE_OK',result.stdout)
