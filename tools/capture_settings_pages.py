"""Capture the replica's eighteen settings pages with disposable config and history."""
import argparse
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from compare_settings import PAGES, ROOT
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument("--language",default="en",help="UI locale of the captured reference settings")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg', XDG_DATA_HOME=tmp+'/data')
        config=Path(tmp,'cfg','manggo-replica');config.mkdir(parents=True)
        (config/'settings.json').write_text(json.dumps({'ui_language':args.language}))
        from app import Translator
        import translate
        app=QApplication([])
        dest=ROOT/'evidence/settings-pages'
        dest.mkdir(parents=True,exist_ok=True)
        with patch('hotkeys.Hotkeys') as backend:
            manager=backend.return_value
            def temporary_bindings(bindings,*_):
                manager.actions=dict(bindings);return manager
            backend.side_effect=temporary_bindings
            backend.return_value.text=lambda key:''
            window=Translator()
            window.open_settings()
            settings=window.settings_window
            for index,(group,name) in enumerate(PAGES,1):
                settings.select_page(name,group)
                QTest.qWait(100)
                assert settings.tree.currentItem() is settings.pages[group,name]
                assert settings.grab().save(str(dest/f'{index:02d}-replica.png'))
                if name=='热键设置':
                    from shortcut_controls import BindingRow
                    from PyQt6.QtCore import QEvent,Qt
                    from PyQt6.QtGui import QKeyEvent
                    binding=next(r for r in settings.findChildren(BindingRow) if r.action=='local')
                    QTest.mouseClick(binding.record,Qt.MouseButton.LeftButton);QTest.qWait(60)
                    assert binding.record.recording and settings.grab().save(str(dest/'02-replica-recording.png'))
                    app.sendEvent(binding.record,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Escape,Qt.KeyboardModifier.NoModifier))
            settings.close()
