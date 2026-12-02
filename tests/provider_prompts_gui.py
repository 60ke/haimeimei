"""Edit, move, save, back up and invoke multiple provider prompt messages."""
import json,sys,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from PyQt6.QtWidgets import QApplication,QDialogButtonBox,QPushButton
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from provider_prompts import PromptEditor,apply
from services_ui import ServiceStore,ServicesDialog,request_translation
from backup_tools import Backups
def click(d,label):QTest.mouseClick(next(b for b in d.findChildren(QPushButton) if b.text()==label),Qt.MouseButton.LeftButton)
def main():
    app=QApplication([]);received=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200);self.end_headers();self.wfile.write(b'{"choices":[{"message":{"content":"translated"}}]}')
    with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        dcfg=Path(tmp)/'cfg';store=ServiceStore(dcfg);d=ServicesDialog(store,lambda:None)
        d.show();d.endpoint.setText(f'http://127.0.0.1:{srv.server_port}');d.model.setText('demo');d.name.setText('configured')
        if not d.advanced.isChecked():click(d,'高级设置')
        expected=[{'role':'system','content':'Translate to {target_language}'},{'role':'assistant','content':'example'},{'role':'user','content':'{text}'}]
        editor=d.options.widgets['promptMessages']
        assert isinstance(editor,PromptEditor)
        d.scroll.ensureWidgetVisible(editor)
        for data in (expected[0],expected[2],expected[1]):
            click(editor,'添加消息')
            row=editor.table.currentRow()
            editor.table.cellWidget(row,0).setCurrentText(data['role'])
            editor.table.cellWidget(row,1).setPlainText(data['content'])
        click(editor,'上移')
        assert app.activeModalWidget() is None
        click(d,'保存');record=store.load(d.selector.currentData())
        assert record['options']['promptMessages']==expected
        archive=Backups(dcfg,Path(tmp)/'data').snapshot(['services'])
        store.put({**record,'options':{}})
        Backups(dcfg,Path(tmp)/'data').restore(archive,['services'])
        assert request_translation(store.load(record['id']),'hello {target_language}','en','fr')=='translated'
        assert received[-1]['messages']==[{'role':'system','content':'Translate to fr'},expected[1],{'role':'user','content':'hello {target_language}'}]
        for kind in ('anthropic','gemini'):
            data={}
            apply(kind,data,expected,{'target_language':'fr','text':'hello'},'image-data')
            if kind=='anthropic':assert data['messages'][-1]['content'][-1]['source']['data']=='image-data'
            else:assert data['contents'][-1]['parts'][-1]['inlineData']['data']=='image-data'
        d.close();srv.shutdown()
    print('PASS edited roles and order from UI, saved and restored custom messages, final HTTP request expands each variable exactly once')
if __name__=='__main__':main()
