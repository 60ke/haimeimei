"""Select, enable, edit, reorder and delete through the Linux service-card pages."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QCheckBox,QFrame,QListWidget,QMessageBox,QPushButton,QToolButton,QDialogButtonBox
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def click(widget):
    QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center())
    QApplication.processEvents()

def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/config',XDG_DATA_HOME=tmp+'/data')
        from app import Translator
        from service_order import enabled
        from services_ui import ServiceStore
        from translate import ACTIONS
        store=ServiceStore()
        store.put(dict(id='card',name='Card fixture',kind='openai',model='fixture',endpoint='http://localhost:19281',token=''))
        app=QApplication([])
        with patch('hotkeys.Hotkeys') as backend:
            backend.return_value.actions=ACTIONS;backend.return_value.text=lambda k:''
            window=Translator();window.open_settings();s=window.settings_window
            for purpose,label in [('ocr','识别'),('translation','翻译')]:
                s.select_page(label,'服务设置');QTest.qWait(80);page=s.stack.currentWidget()
                def button(text,base=None):
                    return next(w for w in (base or page).findChildren(QPushButton) if w.isVisible() and w.text()==text)
                def row():
                    return next(w for w in page.findChildren(QFrame,'configuredService') if w.isVisible() and any(c.accessibleName()=='启用 Card fixture' for c in w.findChildren(QCheckBox)))
                click(row().findChild(QCheckBox));assert 'service:card' in enabled(s.directory,purpose)
                from service_widgets import ServiceGrip
                from service_order import records
                from PyQt6.QtCore import QEvent,QMimeData,QPoint,QPointF
                from PyQt6.QtGui import QKeyEvent,QDragEnterEvent,QDropEvent
                panel=s.translation_panel if purpose=='translation' else s.ocr_services_panel
                original=[key for key,_ in records(s.directory,purpose)]
                QApplication.sendEvent(row().findChild(ServiceGrip),QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Up,Qt.KeyboardModifier.AltModifier))
                QTest.qWait(25)
                moved=[key for key,_ in records(s.directory,purpose)]
                assert moved.index('service:card')==original.index('service:card')-1
                target=next(r for r in page.findChildren(QFrame,'configuredService') if r.isVisible() and r.key==original[-2])
                mime=QMimeData();mime.setData(panel.drag_format,b'service:card')
                enter=QDragEnterEvent(QPoint(5,5),Qt.DropAction.MoveAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
                drop=QDropEvent(QPointF(5,5),Qt.DropAction.MoveAction,mime,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(target,enter);QApplication.sendEvent(target,drop);QTest.qWait(25)
                assert drop.isAccepted() and [key for key,_ in records(s.directory,purpose)]==original
                if purpose=='translation':
                    eye=row().findChild(QToolButton);assert eye.isChecked()
                    click(eye);assert 'service:card' in s.preferences()['translation_hidden_services']
                    assert 'service:card' in enabled(s.directory,purpose)
                    s.select_page('常规设置');s.select_page('翻译','服务设置');QTest.qWait(65);assert not row().findChild(QToolButton).isChecked()
                    click(row().findChild(QToolButton));assert 'service:card' not in s.preferences()['translation_hidden_services']
                click(button('调用选项'));assert (s.engine if purpose=='translation' else s.ocr_services_panel.engine).isVisible()
                click(button('调用选项'));assert not (s.engine if purpose=='translation' else s.ocr_services_panel.engine).isVisible()
                def order():
                    d=app.activeModalWidget();items=d.findChild(QListWidget)
                    items.setCurrentRow(items.count()-1)
                    click(next(b for b in d.findChildren(QPushButton) if b.text()=='上移'))
                    click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save))
                QTimer.singleShot(55,order);click(button('服务顺序'))
                if purpose=='ocr':
                    def inspect():
                        d=app.activeModalWidget();assert d.selector.currentData()=='card';d.reject()
                    QTimer.singleShot(50,inspect);click(button('编辑',row()))
                else:
                    click(button('编辑',row()))
                    assert s.services_dialog.selector.currentData()=='card';s.services_dialog.reject()
                    def confirm():
                        d=app.activeModalWidget();click(d.button(QMessageBox.StandardButton.Yes))
                    QTimer.singleShot(55,confirm);click(button('删除',row()));assert not store.list()
                click(button('添加插件'+label+'服务'));assert s.tree.currentItem() is s.pages['','插件管理']
            s.close();window.hide()
    print('PASS translation/OCR cards, enabled chains, options, reorder, edit, delete and plugin navigation')
if __name__=='__main__':main()
