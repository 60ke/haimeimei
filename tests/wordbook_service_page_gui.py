"""Operate the empty state, service picker, saved accounts and local vocabulary."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (QApplication,QCheckBox,QDialogButtonBox,QFrame,QLabel,QLineEdit,QListWidget,QMessageBox,QPushButton)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def click(widget):
    QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center());QApplication.processEvents()
def button(base,title):
    return next(b for b in base.findChildren(QPushButton) if b.isVisible() and b.text()==title)
def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        from app import Translator
        from wordbook_services import WordbookServices
        from wordbook import config_path
        app=QApplication([])
        with patch('hotkeys.Hotkeys') as hot:
            hot.return_value.actions={};w=Translator();w.open_settings();s=w.settings_window;s.select_page('生词本','服务设置')
            p=s.findChild(WordbookServices);QTest.qWait(70);assert p.empty.isVisible()
            for index,key in enumerate(('anki','eudic')):
                def select():
                    d=app.activeModalWidget();d.findChild(QListWidget).setCurrentRow(index)
                    click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
                    def save():
                        d=app.activeModalWidget()
                        if key=='eudic':d.findChildren(QLineEdit)[-1].setText('fixture')
                        click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save))
                    QTimer.singleShot(50,save)
                QTimer.singleShot(55,select);click(button(p,'添加生词本服务'))
                assert config_path(key).is_file() and not p.empty.isVisible()
            row=next(r for r in p.findChildren(QFrame,'wordbookService') if r.isVisible() and any(label.text()=='Anki' for label in r.findChildren(QLabel)))
            toggle=row.findChild(QCheckBox);click(toggle);assert 'anki' in s.preferences()['wordbook_disabled']
            click(button(p,'本地生词'));assert p.vocabulary_window.isVisible();p.vocabulary_window.close()
            QTimer.singleShot(50,lambda:click(app.activeModalWidget().button(QMessageBox.StandardButton.Yes)))
            click(button(row,'删除'));assert not config_path('anki').exists()
            click(button(p,'添加插件生词本服务'));assert s.tree.currentItem() is s.pages['','插件管理']
            s.close();w.hide()
    print('PASS wordbook services picker, Anki/Eudic forms, enablement, delete, plugin navigation and local vocabulary')
if __name__=='__main__':main()
