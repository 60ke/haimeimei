"""Exercise the source editor's submission, newline and IME composition paths."""
from pathlib import Path
import sys
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QInputMethodEvent, QKeyEvent
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import TranslationInput

app = QApplication([])
editor = TranslationInput()
editor.show()
editor.setFocus()
submitted = QSignalSpy(editor.submitted)
QTest.keyClicks(editor, 'first')
QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
QTest.keyClicks(editor, 'second')
assert editor.toPlainText() == 'first\nsecond' and len(submitted) == 0
QTest.keyClick(editor, Qt.Key.Key_Return)
assert editor.toPlainText() == 'first\nsecond' and len(submitted) == 1
app.sendEvent(editor, QInputMethodEvent('ni', []))
QTest.keyClick(editor, Qt.Key.Key_Return)
assert len(submitted) == 1
app.sendEvent(editor, QInputMethodEvent('', []))
editor.clear()
keypad = Qt.KeyboardModifier.KeypadModifier
for modifiers in (keypad | Qt.KeyboardModifier.ControlModifier, keypad):
    app.sendEvent(editor, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Enter, modifiers))
assert editor.toPlainText() == '\n' and len(submitted) == 2
print('PASS Enter, Ctrl+Enter, keypad Enter and IME preedit')
