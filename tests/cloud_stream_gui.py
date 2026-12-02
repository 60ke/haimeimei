"""The first cloud SSE fragment must be visible before the server sends the final one."""
import json,os,sys,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
release=threading.Event()
class Endpoint(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        obj=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert obj['stream'] and obj['messages'][-1]['content']=='test'
        self.send_response(200);self.send_header('Content-type','text/event-stream');self.end_headers()
        for delta in ['part',' two']:
            self.wfile.write(b'data: '+json.dumps({'choices':[{'delta':{'content':delta}}]}).encode()+b'\n\n');self.wfile.flush()
            if delta=='part':release.wait(6)

def main():
    with tempfile.TemporaryDirectory() as temp,ThreadingHTTPServer(('127.0.0.1',0),Endpoint) as server:
        os.environ.update(XDG_CONFIG_HOME=temp+'/cfg',XDG_DATA_HOME=temp+'/data')
        from app import Translator
        from services_ui import ServiceStore
        store=ServiceStore()
        store.put(dict(id='stream',name='s',kind='openai',endpoint=f'http://127.0.0.1:{server.server_port}',model='test',token='',options={'streamOutput':True}))
        (store.dir/'settings.json').write_text(json.dumps({'engine':'service:stream','source':'en','target':'zh-CN'}))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        app=QApplication([])
        with patch('hotkeys.Hotkeys') as hk:
            hk.return_value.actions={}
            win=Translator();win.show();win.source.setPlainText('test');QTest.mouseClick(win.submit,Qt.MouseButton.LeftButton)
            for _ in range(150):
                QTest.qWait(20)
                if win.result.toPlainText()=='part':break
            try:assert win.result.toPlainText()=='part' and not win.submit.isEnabled(),win.result.toPlainText()
            finally:release.set()
            for _ in range(150):
                QTest.qWait(20)
                if win.submit.isEnabled():break
            assert win.result.toPlainText()=='part two' and win.submit.isEnabled()
            win.close()
        server.shutdown()
        print('PASS Wayland GUI showed first cloud fragment while request was still active, then displayed final result')
if __name__=='__main__':main()
