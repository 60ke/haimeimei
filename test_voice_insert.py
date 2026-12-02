"""Verify AT-SPI delivery only in a disposable editor, with no clipboard writes."""
import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication,QPlainTextEdit
from PyQt6.QtCore import QProcess
from PyQt6.QtTest import QTest
if sys.argv[1:]==['--insert']:
    import voice_options as v
    cfg={'voice_output':'paste'}
    target=v.capture_target(cfg)
    if not target or target[1].get_name()!='Manggo speech fixture':sys.exit('No controlled target')
    v.translate.copy=lambda _: sys.exit('Refused clipboard fallback in test')
    if v.deliver('安全的测试',cfg,target) is not None:sys.exit('Did not insert')
    sys.exit()
app=QApplication(sys.argv)
app.setDesktopFileName('manggo-voice-fixture')
w=QPlainTextEdit();w.setAccessibleName('Manggo speech fixture');w.setWindowTitle('Manggo speech fixture');w.show()
QTest.qWait(400);w.activateWindow();w.setFocus();QTest.qWait(200)
worker=QProcess();worker.start(sys.executable,[str(Path(__file__).resolve()),'--insert'])
for _ in range(100):
    QTest.qWait(100)
    if worker.state()==QProcess.ProcessState.NotRunning:break
assert worker.exitCode()==0,bytes(worker.readAllStandardError())
assert w.toPlainText()=='安全的测试',w.toPlainText()
w.close()
print('PASS focused AT-SPI insert into controlled Wayland editor')
