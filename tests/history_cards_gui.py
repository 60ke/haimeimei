"""Exercise all four card controls, filtering, empty states and retention on isolated data."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import QTimer,Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QDialogButtonBox,QPushButton,QSpinBox
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from history_cards import ACTIONS,action_rect

def click(widget):QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center());QApplication.processEvents()

def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        from app import Translator
        from records import RecordsPage
        app=QApplication([])
        with patch('hotkeys.Hotkeys') as hot:
            hot.return_value.actions={};w=Translator();w.open_settings();s=w.settings_window
            s.select_page('历史记录');page=next(p for p in s.findChildren(RecordsPage) if not p.vocabulary)
            QTest.qWait(60)
            assert page.empty.isVisible() and not page.clear_button.isEnabled()
            w.store.add('History fixture','界面验证');page.refresh();view=page.table;QTest.qWait(50)
            assert view.isVisible() and not page.empty.isVisible()
            if '--capture' in sys.argv:
                dest=Path(__file__).resolve().parents[1]/'evidence/settings-pages'
                assert s.grab().save(str(dest/'13-replica-with-record.png'))
            def action(key):
                rect=view.visualRect(view.model().index(0,1))
                pos=action_rect(rect,next(i for i,(k,_,_) in enumerate(ACTIONS) if k==key)).center()
                QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=pos);app.processEvents()
            action('expand');assert view.item(0,0).data(Qt.ItemDataRole.UserRole) in view.expanded
            if '--isolated-clipboard' in sys.argv:
                action('copy');assert app.clipboard().text()=='界面验证'
            action('open');assert w.isVisible() and w.source.toPlainText()=='History fixture' and w.result.toPlainText()=='界面验证';w.hide()
            s.show();page.kind.setCurrentIndex(page.kind.findData('screenshot'));assert page.empty.isVisible() and page.clear_button.isEnabled()
            page.kind.setCurrentIndex(0);page.query.setText('missing fixture');assert page.empty.isVisible()
            page.query.clear();assert view.isVisible()
            def modal():
                d=app.activeModalWidget();assert d.findChild(QSpinBox).value()==1000
                if '--capture' in sys.argv:assert d.grab().save(str(dest/'13-replica-retention.png'))
                click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Cancel))
            QTimer.singleShot(60,modal);click(next(b for b in page.findChildren(QPushButton) if b.text() in ('记录设置','Record settings')))
            action('delete');assert page.empty.isVisible() and not w.store.rows()
            s.close()
    print('PASS populated record cards: expand, open saved translation, delete, filtering, retention and empty states')
if __name__=='__main__':main()
