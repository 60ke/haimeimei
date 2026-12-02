"""Exercise the settings toolbar layout and use the moved tool in a real editor."""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtCore import Qt,QPoint,QProcess
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QMenu,QPushButton,QScrollArea

from capture_tools import CaptureEditor
from settings_ui import SettingsWindow

app=QApplication([])
with tempfile.TemporaryDirectory() as temp:
    frame=SettingsWindow(directory=Path(temp));frame.select_page("截图")
    frame.show();QTest.qWait(100)
    from tests.wayland_input import seat_event
    seat_event(frame)
    panel=frame.toolbar_editor
    btn=panel.tools["矩形"]
    page=frame.stack.currentWidget()
    page.findChild(QScrollArea).ensureWidgetVisible(btn);QTest.qWait(60)
    def choose_item(menu,label):
        action=next(a for a in menu.actions() if a.text()==label)
        QTest.mouseClick(menu,Qt.MouseButton.LeftButton,pos=menu.actionGeometry(action).center())
        QTest.qWait(80)
    QTest.mouseClick(btn,Qt.MouseButton.LeftButton);QTest.qWait(50)
    choose_item(app.activePopupWidget(),"向前移动")
    assert panel.order["toolbar"][0]=="矩形"
    QTest.mouseClick(btn,Qt.MouseButton.LeftButton);QTest.qWait(50)
    choose_item(app.activePopupWidget(),"移到更多菜单")
    assert frame.preferences()["screenshotToolbar"]["more"]==["矩形"]
    if "--drag" in sys.argv:
        # Exercise the platform's pointer events against an isolated test X server.
        import ctypes
        X=ctypes.CDLL("libX11.so.6");Xt=ctypes.CDLL("libXtst.so.6")
        X.XOpenDisplay.restype=ctypes.c_void_p;display=ctypes.c_void_p(X.XOpenDisplay(None));assert display
        from PyQt6.QtCore import QTimer
        target=panel.tools["箭头"]
        page.findChild(QScrollArea).ensureWidgetVisible(btn)
        p=btn.mapToGlobal(btn.rect().center());q=target.mapToGlobal(target.rect().center())
        def move(x,y):Xt.XTestFakeMotionEvent(display,-1,x,y,0);X.XFlush(display)
        def press(state):Xt.XTestFakeButtonEvent(display,1,state,0);X.XFlush(display)
        move(p.x(),p.y());press(1)
        for i in range(1,16):
            QTimer.singleShot(i*20,lambda i=i:move(p.x()+(q.x()-p.x())*i//15,p.y()+(q.y()-p.y())*i//15))
        QTimer.singleShot(400,lambda:press(0))
        QTest.qWait(600)
        assert "矩形" not in frame.preferences()["screenshotToolbar"]["more"]
        # Test the overflow action again after drag verification.
        panel.move("矩形","more",None)
    with patch("translate.prefs",return_value=frame.preferences()):
        img=QImage(320,200,QImage.Format.Format_RGB32);img.fill(Qt.GlobalColor.white)
        editor=CaptureEditor(img);editor.show();QTest.qWait(100)
        assert not editor.buttons["矩形"].isVisible()
        menu=editor.buttons["更多"].menu()
        menu.popup(editor.mapToGlobal(QPoint(20,20)));QTest.qWait(60)
        choose_item(menu,"矩形")
        assert editor.canvas.tool=="矩形"
        editor.close()
    reset=next(x for x in panel.findChildren(QPushButton) if x.text()=="恢复默认")
    frame.raise_();frame.activateWindow();page.findChild(QScrollArea).ensureWidgetVisible(reset);QTest.qWait(80)
    QTest.mouseClick(reset,Qt.MouseButton.LeftButton)
    assert frame.preferences()["screenshotToolbar"]["toolbar"][:2]==["选区","矩形"]
    frame.close()
print("PASS toolbar reorder, overflow, editor annotation dispatch, reset", "and system drag/drop" if "--drag" in sys.argv else "")
