"""Move the synthetic parent X pointer over each nested output and inspect actual KWin geometry."""
import ctypes as c,json,os,re,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from unittest.mock import patch
from app import Translator
from active_target import query_workspace
if not os.environ.get('MANGGO_TEST_X11_DISPLAY'):raise SystemExit('requires private X11-backed compositor')
app=QApplication([]);app.setDesktopFileName('manggo-replica')
with patch('hotkeys.Hotkeys'):
    w=Translator();bar=w.selection_bar
    w.save_preference('selection_dx',31);w.save_preference('selection_dy',17)
    bar.placement(True)
    try:
        tree=subprocess.check_output(['xwininfo','-root','-tree'],text=True)
        windows=re.findall(r'(0x[0-9a-f]+) "KDE Wayland Compositor',tree)
        assert len(windows)==2,windows
        lib=c.CDLL('libX11.so.6');lib.XOpenDisplay.restype=c.c_void_p
        display=c.c_void_p(lib.XOpenDisplay(None))
        seen=set()
        for wid in windows:
            xid=int(wid,16);lib.XRaiseWindow(display,xid)
            lib.XWarpPointer(display,0,xid,0,0,0,0,300,240);lib.XSync(display,False)
            QTest.qWait(150)
            bar.show();QTest.qWait(350)
            rect=json.loads(query_workspace("""(()=>{const w=workspace.windowList().find(w=>w.caption.includes('划词助手'));
                 const g=w.frameGeometry;const p=workspace.cursorPos;return JSON.stringify([p.x,p.y,g.x,g.y,w.output.name]);})()"""))
            print('output geometry',rect,flush=True);seen.add(rect[-1])
            assert rect[2:4]==[rect[0]+31,rect[1]+17],rect
            bar.hide();QTest.qWait(200)
        assert len(seen)==2,seen
        print('PASS selection toolbar anchored to pointer plus custom offsets on both outputs')
    finally:bar.placement(False)
