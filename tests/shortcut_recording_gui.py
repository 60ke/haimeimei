"""Record a chord, cancel, trigger a conflict and clear it using a temporary KDE component."""
import sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import QEvent,Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication,QPushButton
from PyQt6.QtTest import QTest
from hotkeys import Hotkeys,HotkeysPage
from shortcut_controls import BindingRow

def main():
    app=QApplication([]);manager=Hotkeys({'local':'输入翻译','capture':'选区截图'},lambda a:None,'manggorecordtest'+uuid.uuid4().hex)
    page=HotkeysPage(manager);page.resize(700,450);page.show();QTest.qWait(70)
    def chord(row,key,mods=Qt.KeyboardModifier.NoModifier):
        QTest.mouseClick(row.record,Qt.MouseButton.LeftButton)
        assert row.record.recording
        app.sendEvent(row.record,QKeyEvent(QEvent.Type.KeyPress,key,mods));app.processEvents()
        assert not row.record.recording
    try:
        rows={r.action:r for r in page.findChildren(BindingRow)};row=rows['local']
        mods=Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier|Qt.KeyboardModifier.ShiftModifier
        chord(row,Qt.Key.Key_F11,mods)
        assert manager.text('local')=='Ctrl+Alt+Shift+F11'
        assert row.state.text()=='已注册'
        chord(row,Qt.Key.Key_Escape);assert manager.text('local')=='Ctrl+Alt+Shift+F11'
        chord(rows['capture'],Qt.Key.Key_F11,mods);assert page.status.isVisible() and not manager.text('capture')
        chord(row,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier);assert page.status.isVisible() and manager.text('local')=='Ctrl+Alt+Shift+F11'
        clear=next(b for b in row.findChildren(QPushButton) if b.accessibleName()=='清空: 输入翻译')
        QTest.mouseClick(clear,Qt.MouseButton.LeftButton);assert not manager.text('local') and row.state.text()=='未注册'
        manager.set_active(False);row.refresh();assert row.state.text()=='已禁用';manager.set_active(True)
        page.close()
    finally:
        for action in manager.actions:manager.call('unRegister','(as)',(manager.ident(action),))
        manager.bus.signal_unsubscribe(manager.subscription);manager.bus.signal_unsubscribe(manager.release_subscription)
    print('PASS recording, caps, KDE registration, cancel, conflict, protected keys, status, clear and disabled state')
if __name__=='__main__':main()
