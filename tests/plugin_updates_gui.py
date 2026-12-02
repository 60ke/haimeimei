"""Exercise a real HTTPS update from the package manager and open its diagnostics."""
import hashlib
import io
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QDialog,QMessageBox,QPlainTextEdit,QPushButton
from plugins_ui import PluginCatalog,PluginsPage
from plugin_runtime import translate_plugin

def package(version,url):
    manifest={'id':'fixture.update','name':'Upgrade fixture','version':version,'manifestVersion':1,'updateUrl':url+'/updates',
              'runtime':{'kind':'moejs','api':'manggo.plugin.v1','main':'main.js'},
              'services':[{'id':'tr','kind':'translation','entry':'tr','config':[{'key':'key','control':'password'}]}]}
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        z.writestr('manggo.plugin.json',json.dumps(manifest))
        z.writestr('main.js',"export function tr(t,f,to,o){console.info('diagnostics',o.config.key);return "+repr(version)+"}")
    return stream.getvalue()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        if self.path=='/updates':
            data=json.dumps({'id':'fixture.update','versions':[{'version':'2.0','url':self.server.url+'/package',
                            'sha256':hashlib.sha256(self.server.package).hexdigest(),'notes':'Test release'}]}).encode()
        elif self.path=='/package':data=self.server.package
        elif self.path=='/bob':
            data=json.dumps({'identifier':'fixture.bob','versions':[{'version':'2.0','url':self.server.url+'/bob-package',
               'sha256':hashlib.sha256(self.server.bob).hexdigest(),'desc':'更新内容'}]}).encode()
        elif self.path=='/bob-package':data=self.server.bob
        else:self.send_error(404);return
        self.send_response(200);self.end_headers();self.wfile.write(data)

with tempfile.TemporaryDirectory() as d,ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
    temp=Path(d);cert=temp/'cert.pem';key=temp/'key.pem'
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN=localhost',
                    '-addext','subjectAltName=IP:127.0.0.1','-days','1','-keyout',key,'-out',cert],capture_output=True,check=True)
    os.environ.update(XDG_CONFIG_HOME=d+'/config',XDG_DATA_HOME=d+'/data',SSL_CERT_FILE=str(cert))
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key);server.socket=context.wrap_socket(server.socket,server_side=True)
    url=server.url=f'https://127.0.0.1:{server.server_port}';server.package=package('2.0',url)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        cat=PluginCatalog();bundle=temp/'old.mplugin';bundle.write_bytes(package('1.0',url));cat.install(bundle)
        cat.save_settings('fixture.update','tr',{},dict(key='secret-fixture'))
        app=QApplication([]);page=PluginsPage(cat);page.show()
        page.tree.setCurrentItem(page.tree.topLevelItem(0))
        def click(label):QTest.mouseClick(next(b for b in page.findChildren(QPushButton) if b.text()==label),Qt.MouseButton.LeftButton)
        def accept():
            active=app.activeModalWidget()
            if isinstance(active,QMessageBox):active.button(QMessageBox.StandardButton.Yes).click()
        timer=QTimer();timer.timeout.connect(accept);timer.start(35)
        click('检查更新')
        for _ in range(200):
            QTest.qWait(30)
            if page.status.text()=='已更新':break
        timer.stop();assert page.status.text()=='已更新',page.status.text()
        assert translate_plugin('fixture.update','tr','hello','en','zh-CN')=='2.0'
        page.tree.setCurrentItem(page.tree.topLevelItem(0));seen=[]
        def read_log():
            dialog=app.activeModalWidget()
            seen.append(dialog.findChild(QPlainTextEdit).toPlainText());dialog.accept()
        QTimer.singleShot(90,read_log);click('诊断')
        assert 'diagnostics ***' in seen[0] and 'secret-fixture' not in seen[0]
        def bob(version):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as zipout:
                zipout.writestr('info.json',json.dumps({'identifier':'fixture.bob','category':'translate','version':version,'name':'Bob','appcast':url+'/bob'}))
                zipout.writestr('main.js',"exports.translate=q=>q.onCompletion({result:{toParagraphs:["+repr(version)+"]}})")
            return stream.getvalue()
        server.bob=bob('2.0');old=temp/'old.bobplugin';old.write_bytes(bob('1.0'));cat.install(old);page.reload()
        for _ in range(150):
            QTest.qWait(30)
            if any(b.text()=='可更新 · 2.0' for b in page.findChildren(QPushButton)):break
        page.reload();timer.start();click('可更新 · 2.0')
        for _ in range(150):
            QTest.qWait(30)
            if cat.metadata('fixture.bob')['version']=='2.0':break
        timer.stop()
        assert translate_plugin('fixture.bob','translate','test','en','zh-CN')=='2.0'
        for _ in range(100):
            QTest.qWait(25)
            if not page.auto_checks:break
        assert not page.auto_checks
        print('PASS Bob appcast badge, published-style notes and verified upgrade')
        print('PASS verified HTTPS upgrade via settings, preserved configuration, upgraded code, masked diagnostics')
    finally:server.shutdown()
