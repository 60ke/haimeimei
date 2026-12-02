"""Validate the real CLI field route on a disposable accessible editor."""
import sys
from pathlib import Path
from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import QApplication,QPlainTextEdit
from PyQt6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from active_target import active_window
from focused_edit import focused_field
app=QApplication([])
app.setApplicationName('Manggo field fixture')
editor=QPlainTextEdit()
editor.setWindowTitle('Manggo controlled field verification')
editor.setAccessibleName('Manggo controlled field verification')
editor.setPlainText('Hello world.')
editor.show()
editor.activateWindow()
editor.setFocus()
QTest.qWait(350)
# Let a child verify target identity and ownership before invoking the action.
worker=QProcess()
worker.start(sys.executable,['-c',"""
from active_target import active_window
from focused_edit import focused_field
from translate import main
import sys
field=focused_field(True,active_window())
assert field and field[0].get_name()=='Manggo controlled field verification' and field[1]=='Hello world.'
sys.argv=['translate.py','field']
main()
"""])
for _ in range(120):
    QTest.qWait(50)
    if worker.state()==QProcess.ProcessState.NotRunning:break
assert worker.state()==QProcess.ProcessState.NotRunning and worker.exitCode()==0,bytes(worker.readAllStandardError())
assert '世界' in editor.toPlainText()
print('PASS actual field command restored translated text to controlled editor')
