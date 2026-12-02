"""Open the settings add action and select every shipped translation service."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service_picker import TRANSLATION_GROUPS

with tempfile.TemporaryDirectory() as profile:
    os.environ.update(XDG_CONFIG_HOME=profile+'/config', XDG_DATA_HOME=profile+'/data')
    from app import Translator
    from services_ui import ServiceStore
    app = QApplication([])
    with patch('hotkeys.Hotkeys'):
        window = Translator()
        window.open_settings()
        settings = window.settings_window
        settings.select_page('翻译', '服务设置')
        add = next(b for b in settings.findChildren(QPushButton) if b.text() == '添加翻译服务')
        keys = [key for _, group in TRANSLATION_GROUPS for key in group]
        assert len(set(keys)) == 24
        for key in [None, *keys]:
            def pick():
                dialog = app.activeModalWidget()
                scroll = dialog.findChild(QScrollArea)
                assert scroll.verticalScrollBar().value() == 0
                labels = [w.text() for w in scroll.findChildren(QLabel)]
                assert labels == ['传统机器翻译', '大模型翻译']
                if key is None:
                    if '--capture' in sys.argv:
                        dest = Path(__file__).resolve().parents[1] / 'evidence/translation-picker.png'
                        assert dialog.grab().save(str(dest))
                    dialog.reject()
                    return
                card = dialog.findChild(QPushButton, 'provider-' + key)
                scroll.ensureWidgetVisible(card)
                QTest.mouseClick(card, Qt.MouseButton.LeftButton)
            QTimer.singleShot(75, pick)
            QTest.mouseClick(add, Qt.MouseButton.LeftButton)
            if key:
                editor = settings.services_dialog
                assert editor.kind.currentData() == key
                editor.reject()
        assert not ServiceStore(settings.directory).list()
        settings.close()
        print('PASS cancel, all 13 machine and 11 model translation cards, correct editor defaults')
