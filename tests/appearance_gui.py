"""Exercise live locale, accent, language editing and information dialogs with disposable data."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import QTimer,Qt
from PyQt6.QtGui import QDesktopServices,QPalette
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (QApplication,QComboBox,QDialogButtonBox,QLabel,QPlainTextEdit,
                             QPushButton,QScrollArea)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from appearance_controls import ACCENTS
from backup_tools import public_options
from general_settings import apply_appearance
from language_options import LanguageDialog
from settings_ui import SettingsWindow
from ui_locale import CAPTIONS,LOCALES

def click(widget):
    parent=widget.parentWidget()
    while parent:
        if isinstance(parent,QScrollArea):parent.ensureWidgetVisible(widget,10,10)
        parent=parent.parentWidget()
    QApplication.processEvents()
    QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center())
    QApplication.processEvents()

def main():
    app=QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);w=SettingsWindow(directory=root)
        w.show();QTest.qWait(100)
        def button(text):
            return next(b for b in w.findChildren(QPushButton) if b.isVisible() and b.text()==text)
        def choose(box,index):
            from PyQt6.QtCore import QEvent
            from PyQt6.QtGui import QKeyEvent
            key=Qt.Key.Key_Down if index>box.currentIndex() else Qt.Key.Key_Up
            for _ in range(abs(box.currentIndex()-index)):
                QApplication.sendEvent(box,QKeyEvent(QEvent.Type.KeyPress,key,Qt.KeyboardModifier.NoModifier))
            QApplication.processEvents()
            assert box.currentIndex()==index,(box.currentIndex(),index,box.currentText())
        locale=next(b for b in w.findChildren(QComboBox) if b.accessibleName()=='应用语言')
        assert locale.count()==15
        for name,tag in LOCALES[1:]:
            choose(locale,locale.findData(tag))
            expected='General' if tag=='en' else '常规设置' if tag=='zh' else CAPTIONS[tag]['常规设置']
            assert w.pages['','常规设置'].text(0)==expected,(tag,w.pages['','常规设置'].text(0))
            assert w.preferences()['ui_language']==tag
        choose(locale,locale.findData('zh'))
        for key,(_,color) in ACCENTS.items():
            click(w.findChild(QPushButton,'accent-'+key))
            assert app.palette().color(QPalette.ColorRole.Highlight).name()==color,key
        click(button('其他地区'));assert w.preferences()['usage_region']=='other-regions'
        def edit(save):
            d=app.activeModalWidget();assert isinstance(d,LanguageDialog)
            from language_options import AddLanguages
            def select_new():
                new=app.activeModalWidget();assert isinstance(new,AddLanguages)
                assert new.table.rowCount()==164
                new.search.setText("af-ZA");assert new.table.rowCount()==1
                click(new.add_button)
            QTimer.singleShot(50,select_new);click(d.add_button)
            row=d.codes.index('de');d.table.selectRow(row);click(d.remove_button)
            group=d.findChild(QDialogButtonBox)
            click(group.button(QDialogButtonBox.StandardButton.Save if save else QDialogButtonBox.StandardButton.Cancel))
        QTimer.singleShot(40,lambda:edit(False));click(button('设置语言'));assert 'enabled_languages' not in w.preferences()
        QTimer.singleShot(40,lambda:edit(True));click(button('设置语言'))
        assert 'af' in w.preferences()['enabled_languages'] and w.target.findData('de')==-1 and w.target.findData('af')>=0
        assert public_options(w.preferences())['enabled_languages']==w.preferences()['enabled_languages']
        w.select_page('权限');click(button('重新检查'));click(button('查看诊断信息'))
        assert w.status.isVisible() and str(root) in w.status.text()
        w.select_page('关于')
        for title in ('开源库与致谢','建议与反馈','隐私政策','用户协议','快速入门'):
            def inspect():
                d=app.activeModalWidget();assert d.findChild(QPlainTextEdit).toPlainText()
                if title=='开源库与致谢':
                    assert '部分界面布局与交互参考了 Manggo 1.3.11' in d.findChild(QPlainTextEdit).toPlainText()
                    with patch.object(QDesktopServices,'openUrl',return_value=True) as opened:
                        click(next(b for b in d.findChildren(QPushButton) if b.text()=='访问参考项目'))
                        assert opened.call_args.args[0].host()=='manggo.pylogmon.cn'
                if title=='建议与反馈':
                    copy=next(b for b in d.findChildren(QPushButton) if b.text()=='复制诊断信息')
                    click(copy);assert str(root) in app.clipboard().text()
                d.accept()
            QTimer.singleShot(40,inspect);click(button(title))
        assert not button('检查更新').isEnabled()
        w.select_page('常规设置');choose(locale,locale.findData('ja'));w.close()
        restored=SettingsWindow(directory=root);restored.show();QTest.qWait(50)
        assert restored.pages['','常规设置'].text(0)=='一般設定'
        restored.close()
    print('PASS 14 runtime locales, eight accents, region, enabled-language add/remove/save/cancel, permissions, six About actions and locale persistence')
if __name__=='__main__':main()
