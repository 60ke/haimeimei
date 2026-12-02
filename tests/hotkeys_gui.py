"""Register temporary test component, dispatch via KDE, verify conflicts and clean up."""
import sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hotkeys import *
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
app=QApplication([])
seen=[]
manager=Hotkeys({'first':'测试动作','second':'第二项'},seen.append,'manggoreplicatest'+uuid.uuid4().hex)
try:
    command='Ctrl+Alt+Shift+F11'
    manager.bind('first',command)
    assert manager.call('shortcut','(as)',(manager.ident('first'),))[0]==manager.keys['first']
    for invalid in [command,'Ctrl+Shift+V','Meta+V']:
        try:manager.bind('second',invalid)
        except ValueError:pass
        else:raise AssertionError(invalid)
    object_path=manager.call('getComponent','(s)',(manager.component,))[0]
    manager.bus.call_sync(DEST,object_path,COMPONENT,'invokeShortcut',GLib.Variant('(s)',('first',)),
        None,Gio.DBusCallFlags.NONE,3000,None)
    for _ in range(100):
        QTest.qWait(10)
        if seen:break
    assert seen==['first'],seen
    page=HotkeysPage(manager);page.show();QTest.qWait(100)
    clear=next(b for b in page.findChildren(QPushButton) if b.accessibleName()=='清空: 测试动作')
    QTest.mouseClick(clear,Qt.MouseButton.LeftButton)
    assert not manager.call('shortcut','(as)',(manager.ident('first'),))[0]
    print('PASS KDE registration, conflict guard, reserved paste keys, dispatch, clear button')
finally:
    for key in manager.actions:
        manager.call('unRegister','(as)',(manager.ident(key),))
    manager.bus.signal_unsubscribe(manager.subscription)
