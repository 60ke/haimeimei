"""Exercise primary selection, toolbar and real translation inside an isolated compositor."""
import os,sys,tempfile,subprocess,time
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication,QToolButton
from PyQt6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import Translator
if os.environ['WAYLAND_DISPLAY']!='manggo-selection-test' and not os.environ.get('MANGGO_TEST_X11_DISPLAY'):raise SystemExit('requires private Wayland display')
app=QApplication([])
w=Translator()
bar=w.selection_bar
bar.enable(True)
QTest.qWait(300)
with tempfile.TemporaryDirectory() as d:
    folder=Path(d)
    (folder/'manifest').write_text('text/plain;charset=utf-8\t0\n')
    (folder/'0').write_text('Hello world.')
    producer=subprocess.Popen([sys.argv[1]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        assert producer.stdout.readline().strip()=='READY'
        producer.stdin.write('SET\t'+d+'\n');producer.stdin.flush()
        for _ in range(80):
            QTest.qWait(30)
            if bar.isVisible():break
        assert bar.isVisible(),'selection bar did not appear'
        QTest.mouseClick(next(b for b in bar.findChildren(QToolButton) if b.text()=='翻译'),Qt.MouseButton.LeftButton)
        for _ in range(100):
            QTest.qWait(50)
            if '世界' in w.result.toPlainText():break
        assert w.source.toPlainText()=='Hello world.' and '世界' in w.result.toPlainText()
    finally:
        producer.terminate();producer.wait()
        bar.enable(False);bar.monitor.waitForFinished(1000);w.hotkeys.close()
print('PASS primary selection -> automatic toolbar -> click -> real translation')
