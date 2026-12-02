"""Use KDE shortcut callbacks and actual PipeWire capture, then inspect voice history."""
import ctypes,json,os,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if not os.environ.get('MANGGO_TEST_X11_DISPLAY'):raise SystemExit('requires isolated X11-backed KWin')
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from PyQt6.QtCore import QProcess
import translate
from app import Translator
app=QApplication([])
w=Translator()
w.show();QTest.qWait(250)
lib=ctypes.CDLL('libX11.so.6')
lib.XOpenDisplay.restype=ctypes.c_void_p
display=ctypes.c_void_p(lib.XOpenDisplay(None))
xt=ctypes.CDLL('libXtst.so.6')
lib.XAutoRepeatOff(display);lib.XSync(display,False)
def key(code,down):
    xt.XTestFakeKeyEvent(display,code,down,0)
    lib.XSync(display,False)
    QTest.qWait(80)
def wait(test,seconds=12):
    until=time.monotonic()+seconds
    while not test() and time.monotonic()<until:QTest.qWait(30)
    assert test()
name='manggo_controlled_voice'
def pulse(*args):
    return subprocess.check_output(['pactl',*args],text=True).strip()
sink=pulse('load-module','module-null-sink','sink_name='+name)
source=pulse('load-module','module-remap-source','source_name='+name+'_input','master='+name+'.monitor')
try:
    w.hotkeys.bind('voice','Ctrl+F9')
    w.save_preference('microphone',name+'_input')
    w.save_preference('voice_output','copy')
    with tempfile.TemporaryDirectory() as td:
        sample=Path(td)/'sample.wav'
        subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','flite=text=Hello world. This is a voice input test.:voice=slt','-ar','16000',sample],check=True)
        for mode in ('hold','toggle'):
            w.save_preference('voice_trigger',mode)
            key(37,1);key(75,1)
            wait(lambda:w.voice_worker.state()==QProcess.ProcessState.Running)
            if mode=='toggle':
                key(75,0);key(37,0)
            wait(lambda:name+'_input' in subprocess.check_output(['ps','-C','pw-record','-o','args='],text=True) if subprocess.run(['pgrep','-x','pw-record'],stdout=subprocess.DEVNULL).returncode==0 else False)
            QTest.qWait(500)
            player=subprocess.Popen(['paplay','-d',name,sample])
            wait(lambda:player.poll() is not None)
            assert player.returncode==0
            QTest.qWait(350)
            if mode=='toggle':
                key(37,1);key(75,1)
            key(75,0);key(37,0)
            wait(lambda: bool(w.store.rows(kind='voice')),25)
            rows=w.store.rows(kind='voice')
            assert 'hello' in rows[0][3].lower() and 'world' in rows[0][3].lower(),rows
            w.store.remove(False)
            if w.voice_worker.state()!=QProcess.ProcessState.NotRunning:
                w.voice_worker.terminate();w.voice_worker.waitForFinished(1000)
            print('PASS',mode,rows[0][3],flush=True)
finally:
    w.hotkeys.close()
    pulse('unload-module',source);pulse('unload-module',sink)
