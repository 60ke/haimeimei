"""Run a locally authored native API fixture via installed-plugin selection and the test window."""
import json,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from plugins_ui import *
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
app=QApplication([])
script="""export async function translate(t,from,to,opts){
if(typeof fetch!=='undefined'||typeof process!=='undefined'||typeof require!=='undefined')throw Error('Unexpected host API');
if(from!=='English'||to!=='Chinese')throw Error('Language map failed');
opts.setResult(opts.config.prefix);opts.setResult(t==='Hello'?'你好':t); return;
}"""
with tempfile.TemporaryDirectory() as tmp:
    cat=PluginCatalog(tmp)
    path=Path(tmp)/'test.mplugin'
    with zipfile.ZipFile(path,'w') as z:
        manifest=dict(id='test.sample',version='1',name='Sample',manifestVersion=1,
            runtime=dict(main='main.js',api='manggo.plugin.v1',kind='moejs'),
            services=[dict(id='tr',entry='translate',kind='translation',
                language={'en_US':'English','zh_CN':'Chinese'},config=[{'key':'prefix','default':'示例：'}])])
        z.writestr('manggo.plugin.json',json.dumps(manifest))
        z.writestr('main.js',script)
    cat.install(path)
    page=PluginsPage(cat);page.resize(800,400);page.show();QTest.qWait(60)
    child=page.tree.topLevelItem(0).child(0)
    QTest.mouseClick(page.tree.viewport(),Qt.MouseButton.LeftButton,pos=page.tree.visualItemRect(child).center())
    test=next(b for b in page.findChildren(QPushButton) if b.text()=='测试翻译服务')
    QTest.mouseClick(test,Qt.MouseButton.LeftButton)
    d=page.translation_window
    d.source.setPlainText('Hello')
    QTest.mouseClick(d.submit,Qt.MouseButton.LeftButton)
    for _ in range(200):
        QTest.qWait(25)
        if d.submit.isEnabled():break
    assert d.result.toPlainText()=='示例：你好',d.result.toPlainText()
    print('PASS actual plugin selection, invoke text ESM in isolated namespace, read streamed result')
