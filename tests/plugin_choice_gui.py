"""Verify preferences to actual GUI translation worker using isolated XDG config and data."""
import json,os,sys,tempfile,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPushButton
from PyQt6.QtTest import QTest

with tempfile.TemporaryDirectory() as tmp:
    os.environ['XDG_CONFIG_HOME']=tmp+'/config'
    os.environ['XDG_DATA_HOME']=tmp+'/data'
    from app import Translator
    import translate
    from plugin_choice import PluginCatalog,engine_id
    assert translate.CONFIG.is_relative_to(tmp),'Worker must use the isolated XDG configuration'
    fixture=Path(tmp)/'test.mplugin'
    with zipfile.ZipFile(fixture,'w') as z:
        m=dict(id='example.fixture',name='测试插件',version='1',manifestVersion=1,runtime=dict(kind='moejs',api='manggo.plugin.v1',main='main.js'),
               services=[dict(id='hello',kind='translation',entry='tr',displayName='测试服务')])
        z.writestr('manggo.plugin.json',json.dumps(m))
        z.writestr('main.js',"export function tr(text){return '插件译文 '+text;}")
    PluginCatalog().install(fixture)
    app=QApplication([])
    # Avoid duplicate registration of the active desktop application's global keys in this UI fixture.
    with patch('hotkeys.Hotkeys') as backend:
        backend.return_value.actions={}
        w=Translator()
        w.show()
        btn=next(b for b in w.findChildren(QPushButton) if b.accessibleName()=='打开设置')
        QTest.mouseClick(btn,Qt.MouseButton.LeftButton)
        settings=w.settings_window
        settings.select_page('翻译','服务设置')
        box=settings.engine
        idx=box.findData(engine_id('example.fixture','hello'))
        assert idx>=0
        settings.show();QTest.qWait(60)
        from wayland_input import seat_event
        seat_event(settings)
        QTest.mouseClick(box,Qt.MouseButton.LeftButton)
        QTest.qWait(80)
        view=box.view()
        assert view.isVisible()
        QTest.keyClick(view,Qt.Key.Key_Home)
        for _ in range(idx):
            QTest.keyClick(view,Qt.Key.Key_Down)
        QTest.keyClick(view,Qt.Key.Key_Return)
        QTest.qWait(150)
        assert settings.preferences()['engine']==engine_id('example.fixture','hello')
        settings.hide()
        w.source.setPlainText('Hello')
        QTest.mouseClick(w.submit,Qt.MouseButton.LeftButton)
        for i in range(320):
            QTest.qWait(25)
            if w.submit.isEnabled():break
        assert w.result.toPlainText()=='插件译文 Hello',w.result.toPlainText()
        print('PASS settings popup selection persisted; app subprocess produced fixture plugin translation')
        w.tray.hide()
        settings.hide()
        w.hide()
        w.deleteLater()
        from PyQt6.QtCore import QCoreApplication,QEvent
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
