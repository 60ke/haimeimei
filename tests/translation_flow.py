"""Exercise the real translation window, settings entry and persisted result on Wayland."""
import os, sys, tempfile
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Translator

app = QApplication([])
with tempfile.TemporaryDirectory() as temp:
    os.environ['XDG_DATA_HOME'] = temp
    window = Translator()
    window.show()
    def click(name):
        button = next(b for b in window.findChildren(QPushButton) if b.accessibleName() == name)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    QTest.qWait(100)
    window.source.setPlainText('Hello\nworld.')
    click('删除换行')
    assert window.source.toPlainText() == 'Hello world.'
    click('翻译')
    for _ in range(150):
        QTest.qWait(40)
        if window.submit.isEnabled():
            break
    assert '世界' in window.result.toPlainText()
    assert window.store.rows()[0][2] == 'Hello world.'
    click('打开设置')
    for group, name in window.settings_window.pages:
        window.settings_window.select_page(name, group)
        QTest.qWait(10)
    window.settings_window.close()
    QTest.mouseClick(window.disclosure,Qt.MouseButton.LeftButton)
    assert not window.result.isVisible()
    click('固定翻译窗口')
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    click('关闭翻译窗口')
    assert not window.isVisible()
    window.hotkeys.close()
print('PASS Wayland translation, history, settings navigation, result collapse, pin, close')
