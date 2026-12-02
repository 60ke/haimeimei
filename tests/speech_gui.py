"""Generate and play a synthetic phrase on the Wayland session; save fixtures only to temp dirs."""
import array,sys,tempfile,wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from speech_service import *
from PyQt6.QtCore import QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
app=QApplication([])
def click(widget):QTest.mouseClick(widget,Qt.MouseButton.LeftButton)
def action(widget,text):click(next(b for b in widget.findChildren(QPushButton) if b.text()==text))
def wait(fn):
    for _ in range(300):
        QTest.qWait(30)
        if fn():return
    raise AssertionError('timed out')
with tempfile.TemporaryDirectory() as tmp:
    page=SpeechPage(tmp);page.resize(750,420);page.show();QTest.qWait(80)
    def edit():
        d=app.activeModalWidget()
        d.findChild(QLineEdit).setText('测试英语')
        combo=d.findChild(QComboBox)
        idx=next(i for i in range(combo.count()) if 'English' in combo.itemText(i) and combo.itemData(i).startswith('gmw/'))
        combo.setCurrentIndex(idx)
        d.findChild(QSpinBox).setValue(225)
        click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save))
    QTimer.singleShot(80,edit);action(page,'添加语音服务')
    assert SpeechStore(tmp).list()[1]['name']=='测试英语'
    page.text.setPlainText('Speech test.');action(page,'试听')
    wait(lambda:page.status.text()=='播放完成')
    with wave.open(str(page.preview)) as wav:
        samples=array.array('h',wav.readframes(wav.getnframes()))
        assert wav.getframerate()==22050 and len(samples)>2000 and max(samples)>100
    page.text.setPlainText('Stop this speech test. '*50);action(page,'试听')
    wait(lambda:page.status.text()=='正在播放');action(page,'停止')
    wait(lambda:page.process.state()==QProcess.ProcessState.NotRunning)
    assert page.status.text()=='已停止'
    print('PASS GUI add voice, select tone, save speed; audible-signal WAV; PipeWire playback completion and cancellation')
