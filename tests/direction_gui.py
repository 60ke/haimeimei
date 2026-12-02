"""Exercise scoped glossary editing, KDE language switch and KWin placement in a disposable profile."""
import json,os,sys,tempfile,uuid
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtWidgets import QApplication,QCheckBox,QComboBox,QDialogButtonBox,QLineEdit,QPushButton,QWidget
from PyQt6.QtTest import QTest
from PyQt6.QtCore import QTimer,Qt
from gi.repository import Gio,GLib
from hotkeys import Hotkeys,DEST,COMPONENT

def click(widget):QTest.mouseClick(widget,Qt.MouseButton.LeftButton)
def button(root,name):return next(b for b in root.findChildren(QPushButton) if b.text()==name)
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(XDG_CONFIG_HOME=folder+'/cfg',XDG_DATA_HOME=folder+'/data')
    import translate
    from app import Translator
    from language_hotkeys import PairControls
    from translation_window import geometry,position
    from selection_preferences import allows
    from active_target import active_application,running_applications
    from glossary_terms import matching
    app=QApplication([]);app.setDesktopFileName('manggo-replica')
    component='manggo-direction-'+uuid.uuid4().hex
    with patch('hotkeys.Hotkeys',side_effect=lambda actions,fn:Hotkeys(actions,fn,component)):
        w=Translator()
    try:
        w.present();QTest.qWait(350)
        rect=geometry(w)
        assert rect and rect[2]==w.width() and w.height()<=rect[3]<=w.height()+60,rect
        position(w,{'input_position':'remember-last','translation_last_xy':[140,190]})
        QTest.qWait(150);assert geometry(w)[:2]==[140,190],geometry(w)
        w.open_settings();st=w.settings_window
        st.select_page('术语库','功能设置')
        for tag,term in [('zh-CN','纸'),('fr','papier')]:
            def edit(t=tag,v=term):
                d=app.activeModalWidget();left,right=d.findChildren(QLineEdit)
                left.setText('paper');right.setText(v)
                src,dst=d.findChildren(QComboBox);src.setCurrentIndex(src.findData('en'));dst.setCurrentIndex(dst.findData(t))
                click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
            QTimer.singleShot(90,edit);click(button(st,'添加术语'))
        assert translate.translate('paper','en','fr')=='papier'
        assert translate.translate('paper','en','zh-CN')=='纸'
        assert not matching(translate.CONFIG,'fr','en')
        st.terms.item(1,4).setCheckState(Qt.CheckState.Unchecked)
        assert not matching(translate.CONFIG,'en','fr')
        st.select_page('热键设置');ui=st.findChild(PairControls)
        def pair():
            d=app.activeModalWidget();a,b=d.findChildren(QComboBox)
            a.setCurrentIndex(a.findData('fr'));b.setCurrentIndex(b.findData('en'))
            click(d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
        QTimer.singleShot(90,pair);click(ui.add_button)
        action='language-pair/fr/en';w.hotkeys.bind(action,'Ctrl+Alt+Shift+F11')
        path=w.hotkeys.call('getComponent','(s)',(component,))[0]
        w.hotkeys.bus.call_sync(DEST,path,COMPONENT,'invokeShortcut',GLib.Variant('(s)',(action,)),None,Gio.DBusCallFlags.NONE,2000,None)
        QTest.qWait(180)
        assert translate.prefs()['target']=='fr' and translate.prefs()['secondary_target']=='en'
        click(button(ui,'删除组合'));assert not translate.prefs()['language_pairs']
        st.setting('hide_source',True);st.setting('hide_languages',True)
        st.close();w.present('selection-translation')
        assert not w.findChild(QWidget,'translationEditor').isVisible()
        w.present();assert w.findChild(QWidget,'translationEditor').isVisible()
        QTest.qWait(180)
        cls=active_application()
        assert cls in running_applications() and allows(cls,'allow',[cls]) and not allows(cls,'deny',[cls])
        print('PASS scoped glossary, disable row, language pair create/KDE activation/delete, input visibility, KWin geometry and app filter')
    finally:
        for key in list(w.hotkeys.actions):w.hotkeys.remove(key)
        w.hotkeys.close();w.hide()
