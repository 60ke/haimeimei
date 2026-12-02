"""Configure and switch local and vendor speech services from their settings cards."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtWidgets import (QApplication,QCheckBox,QDialogButtonBox,QFrame,QLabel,QLineEdit,QListWidget,QMessageBox,QPushButton)
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def click(widget):
    QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center());QApplication.processEvents()
def btn(base,title):
    return next(b for b in base.findChildren(QPushButton) if b.isVisible() and b.text()==title)
def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        from app import Translator
        from speech_settings_page import SpeechServices
        from service_order import enabled
        from speech_cloud import settings
        from services_ui import ServiceStore
        app=QApplication([])
        with patch('hotkeys.Hotkeys') as hot:
            hot.return_value.actions={};w=Translator();w.open_settings();s=w.settings_window
            s.select_page('语音','服务设置');p=s.findChild(SpeechServices);QTest.qWait(60)
            def row(name):
                return next(f for f in p.findChildren(QFrame,'speechService') if f.isVisible() and any(label.text()==name for label in f.findChildren(QLabel)))
            local=p.voice.store.list()[0]
            click(row(local['name']).findChild(QCheckBox));assert not p.voice.store.list()[0]['enabled']
            click(row(local['name']).findChild(QCheckBox));assert p.voice.store.list()[0]['enabled']
            def add_local():
                d=app.activeModalWidget();d.findChild(QListWidget).setCurrentRow(0)
                click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
                def save():
                    d=app.activeModalWidget();d.findChild(QLineEdit).setText('voice fixture')
                    click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save))
                QTimer.singleShot(65,save)
            QTimer.singleShot(50,add_local);click(btn(p,'添加语音服务'));assert row('voice fixture')
            def add_cloud():
                d=app.activeModalWidget();d.findChild(QListWidget).setCurrentRow(1)
                click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
                def save():
                    d=app.activeModalWidget();d.name.setText('vendor fixture');d.token.setText('fixture')
                    d.model.setText('fixture')
                    click(btn(d,'保存'));assert d.status.text()=='已保存';d.accept()
                QTimer.singleShot(65,save)
            QTimer.singleShot(55,add_cloud);click(btn(p,'添加语音服务'))
            cloud=ServiceStore(s.directory).list()[0]['id']
            click(row('vendor fixture').findChild(QCheckBox))
            assert settings(s.directory)['service']=='ordered' and cloud in enabled(s.directory,'speech')
            QTimer.singleShot(55,lambda:click(app.activeModalWidget().button(QMessageBox.StandardButton.Yes)))
            click(btn(row('vendor fixture'),'删除'));assert cloud not in enabled(s.directory,'speech')
            click(btn(p,'添加插件语音服务'));assert s.tree.currentItem() is s.pages['','插件管理']
            s.close();w.hide()
    print('PASS speech card enablement, local and cloud add dialogs, ordered output, removal and plugin navigation')
if __name__=='__main__':main()
