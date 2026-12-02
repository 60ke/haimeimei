"""Operate enable/order/save controls and exercise failover through the real HTTP adapter."""
import json,os,sys,tempfile,threading,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QDialogButtonBox,QPushButton
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backup_tools import Backups
from service_order import OrderDialog,enabled,run
from services_ui import ServiceStore,invoke_if_selected
from speech_cloud import synthesize

class Endpoint(BaseHTTPRequestHandler):
    history=[]
    def log_message(self,*args):pass
    def do_POST(self):
        self.history.append(self.path)
        if self.path.startswith('/fail/'):
            self.send_error(503);return
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200);self.end_headers()
        self.wfile.write(json.dumps({'translations':[{'text':'reply '+data['text'][0]}]}).encode())

def click(dialog,title):
    b=next(x for x in dialog.findChildren(QPushButton) if x.text()==title)
    QTest.mouseClick(b,Qt.MouseButton.LeftButton)

def configure(directory,kind,ids):
    d=OrderDialog(directory,kind,ids[-1]);d.show();QTest.qWait(20)
    for i in range(d.list.count()):
        item=d.list.item(i);ident=item.data(Qt.ItemDataRole.UserRole)
        item.setCheckState(Qt.CheckState.Checked if ident in ids else Qt.CheckState.Unchecked)
    for target in reversed(ids):
        index=next(i for i in range(d.list.count()) if d.list.item(i).data(Qt.ItemDataRole.UserRole)==target)
        d.list.setCurrentRow(index)
        for _ in range(index):click(d,'上移')
    save=d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
    QTest.mouseClick(save,Qt.MouseButton.LeftButton)
    assert enabled(directory,kind)==ids

def main():
    app=QApplication([])
    with tempfile.TemporaryDirectory() as temp,ThreadingHTTPServer(('127.0.0.1',0),Endpoint) as server:
        os.environ.update(XDG_CONFIG_HOME=temp+'/cfg',XDG_DATA_HOME=temp+'/data')
        threading.Thread(target=server.serve_forever,daemon=True).start()
        store=ServiceStore();directory=store.dir
        for key in ('fail','work','skip'):
            store.put(dict(id=key,kind='deepl',name=key,model='',endpoint=f'http://127.0.0.1:{server.server_port}/{key}',token='fixture'))
        ids=['service:fail','service:work']
        configure(directory,'translation',ids)
        assert run(directory,'translation',lambda x:invoke_if_selected({'engine':x},'item','en','fr'))=='reply item'
        assert Endpoint.history==['/fail/v2/translate','/work/v2/translate']
        from voice_options import process_text
        assert process_text('spoken',{'voice_translate':True,'voice_language':'en','voice_target':'fr'})=='reply spoken'
        assert Endpoint.history[-2:]==['/fail/v2/translate','/work/v2/translate']
        store.put(dict(id='tts',kind='openai-tts',name='broken',model='tts-1',endpoint=f'http://127.0.0.1:{server.server_port}/fail',token='fixture'))
        configure(directory,'speech',['tts',''])
        (directory/'speech-output.json').write_text(json.dumps({'service':'ordered','model':'','voice':''}))
        wav=Path(temp)/'speech.wav';synthesize('test',wav,directory)
        with wave.open(str(wav)) as f:assert f.getnframes()>0
        archive=Backups(directory,Path(temp)/'data').snapshot(['services'])
        configure(directory,'translation',['service:skip'])
        Backups(directory,Path(temp)/'data').restore(archive,['services'])
        assert enabled(directory,'translation')==ids and enabled(directory,'speech')==['tts','']
        print('PASS ordered GUI service enable, disable, reorder, real failure then success, system speech fallback, backup restore')
        server.shutdown()
if __name__=='__main__':main()
