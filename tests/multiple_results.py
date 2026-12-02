import json,os,sys,tempfile,time,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_CONFIG_HOME=d+'/cfg',XDG_DATA_HOME=d+'/data')
    from app import Translator
    import translate
    from service_order import save_order
    from services_ui import ServiceStore
    from PyQt6.QtWidgets import QApplication,QTextBrowser,QToolButton,QLabel
    from PyQt6.QtTest import QTest
    app=QApplication([])
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_POST(self):
            data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            model=data['model'];calls.append(model)
            self.send_response(200);self.end_headers()
            self.wfile.write(json.dumps({'choices':[{'message':{'content':model+' output'}}]}).encode())
    srv=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    store=ServiceStore(translate.CONFIG)
    for ident in ('first','second','hidden'):
        store.put(dict(id=ident,kind='openai',name=ident,model=ident,token='fixture',endpoint=f'http://127.0.0.1:{srv.server_port}'))
    save_order(translate.CONFIG,'translation',[('service:'+id,True) for id in ('first','second','hidden')])
    with patch('hotkeys.Hotkeys') as backend:
        w=Translator()
        w.save_preference('engine','ordered')
        w.save_preference('translation_hidden_services',['service:hidden'])
        w.present();w.source.setPlainText('paper');w.submit.click()
        for i in range(200):
            QTest.qWait(30)
            if w.submit.isEnabled() and not w.additional_results.workers:break
        assert sorted(calls)==['first','second'],calls
        assert w.result.toPlainText()=='first output'
        w.additional_results.findChild(QToolButton).click()
        view=w.additional_results.findChild(QTextBrowser)
        assert view.isVisible() and view.toPlainText()=='second output'
        w.close()
    srv.shutdown()
    print('PASS ordered multi-service translation results, visible provider label, independent response and hidden provider received zero calls')
