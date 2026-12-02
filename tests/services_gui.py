"""Verify six provider protocols using local HTTP fixtures; no real credentials or external traffic."""
import json,os,sys,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QPushButton

seen=[]
class Endpoint(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        from urllib.parse import unquote
        assert self.path.startswith('/api/api/v1/en/zh-CN/')
        text=unquote(self.path.rsplit('/',1)[1]);seen.append((self.path,text))
        self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'translation':'lingva:'+text}).encode())

    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path=='/api/chat/completions':
            assert self.headers['Authorization']=='Bearer dummy-token'
            assert data['model']=='local-fixture'
            text=data['messages'][-1]['content']
            payload={'choices':[{'message':{'content':'chat:'+text}}]}
        elif self.path.endswith('/messages'):
            assert self.headers['x-api-key']=='dummy-token'
            text=data['messages'][0]['content'];payload={'content':[{'type':'text','text':'anthropic:'+text}]}
        elif self.path.endswith(':generateContent'):
            assert self.headers['x-goog-api-key']=='dummy-token'
            text=data['contents'][0]['parts'][0]['text'];payload={'candidates':[{'content':{'parts':[{'text':'gemini:'+text}]}}]}
        elif self.path=='/api/translate':
            assert data['source_lang']=='EN' and data['target_lang']=='ZH'
            text=data['text'];payload={'data':'deeplx:'+text}
        else:
            assert self.path=='/api/v2/translate'  and self.headers['Authorization']=='DeepL-Auth-Key dummy-token'
            assert data['source_lang']=='EN' and data['target_lang']=='ZH-HANS'
            text=data['text'][0]
            payload={'translations':[{'text':'deep:'+text}]}
        seen.append((self.path,text))
        self.send_response(200);self.end_headers();self.wfile.write(json.dumps(payload).encode())

def click(parent,label):
    button=next(b for b in parent.findChildren(QPushButton) if b.text()==label)
    QTest.mouseClick(button,Qt.MouseButton.LeftButton)
def wait(check):
    for _ in range(200):
        QTest.qWait(20)
        if check():return
    raise AssertionError('Timed out')
with tempfile.TemporaryDirectory() as tmp:
    os.environ['XDG_CONFIG_HOME']=tmp+'/cfg';os.environ['XDG_DATA_HOME']=tmp+'/data'
    from app import Translator
    from services_ui import ServiceStore
    srv=ThreadingHTTPServer(('127.0.0.1',0),Endpoint)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    app=QApplication([])
    try:
        with patch('hotkeys.Hotkeys') as backend:
            backend.return_value.actions={}
            w=Translator();w.show();w.open_settings()
            settings=w.settings_window;settings.select_page('翻译','服务设置')
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(100, lambda: app.activeModalWidget().findChild(QPushButton,'provider-openai').click())
            click(settings,'添加翻译服务')
            d=settings.services_dialog
            for kind,prefix in [('openai','chat'),('deepl','deep'),('anthropic','anthropic'),('gemini','gemini'),('deeplx','deeplx'),('lingva','lingva')]:
                d.selector.setCurrentIndex(0);d.kind.setCurrentIndex(d.kind.findData(kind))
                if kind == 'deepl':
                    assert d.deepl_endpoint.isVisible()
                    pro = d.deepl_endpoint.findText('https://api.deepl.com')
                    assert pro >= 0
                    d.deepl_endpoint.setCurrentIndex(pro)
                    assert d.endpoint.text() == 'https://api.deepl.com'
                d.name.setText(prefix);d.endpoint.setText(f'http://127.0.0.1:{srv.server_port}/api')
                d.model.setText('local-fixture');d.token.setText('dummy-token')
                click(d,'测试连接');wait(lambda:'连接成功' in d.status.text())
                click(d,'保存')
                idx=settings.engine.findText(prefix)
                assert idx>=0
                settings.engine.setCurrentIndex(idx)
                w.source.setPlainText('Example')
                QTest.mouseClick(w.submit,Qt.MouseButton.LeftButton)
                wait(w.submit.isEnabled)
                assert w.result.toPlainText()==prefix+':Example',w.result.toPlainText()
            store=ServiceStore()
            assert (store.secrets.stat().st_mode&0o777)==0o600
            assert b'dummy-token' not in store.file.read_bytes()
            assert 'dummy-token' not in (store.dir/'settings.json').read_text()
            assert len(seen)==12
            print('PASS six providers, UI connection checks and app worker requests, endpoint auth, separate credentials')
    finally:srv.shutdown();srv.server_close()
