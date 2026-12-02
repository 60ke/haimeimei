"""Exercise WebDAV across isolated devices and the installed screenshot stdio protocol."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def exercise(folder):
    os.environ.update(XDG_CONFIG_HOME=str(folder/'config'),XDG_CACHE_HOME=str(folder/'cache'),
                      XDG_DATA_HOME=str(folder/'data'),RCLONE_CONFIG=str(folder/'rclone.conf'))
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PyQt6.QtWidgets import QApplication,QPushButton,QInputDialog
    from PyQt6.QtTest import QTest
    from PyQt6.QtGui import QImage
    from unittest.mock import patch
    app=QApplication([])
    from vocabulary_sync import Remote, remotes, sync
    from records import RecordStore
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    address=f'127.0.0.1:{port}'
    (folder/'remote').mkdir()
    Path(os.environ['RCLONE_CONFIG']).write_text(f'[fixture]\ntype = webdav\nurl = http://{address}\nvendor = other\n')
    rclone=Path.home()/'.local/bin/rclone'
    proc=subprocess.Popen([rclone,'serve','webdav',folder/'remote','--addr',address],stderr=subprocess.DEVNULL)
    try:
        for attempt in range(50):
            try:
                with socket.create_connection(('127.0.0.1',port),.1):break
            except OSError:time.sleep(.1)
        assert 'fixture' in remotes('webdav')
        from vocabulary_sync_ui import SyncDialog
        dialog=SyncDialog(None)
        dialog.show();app.processEvents()
        assert len([b for b in dialog.findChildren(QPushButton) if b.isVisible() and b.text()=='连接'])==5
        def finish():
            for _ in range(400):
                QTest.qWait(20)
                if dialog.rows.isEnabled():return
            raise AssertionError('sync dialog timeout')
        with patch.object(QInputDialog,'getItem',return_value=('fixture:ui',True)):
            dialog.action('webdav','connect')
        finish()
        assert '已连接' in dialog.status.text(),dialog.status.text()
        dialog.action('webdav','sync');finish()
        assert '已同步' in dialog.status.text(),dialog.status.text()
        dialog.action('webdav','disconnect');dialog.close()
        remote=Remote('webdav','fixture:')
        first,second=[RecordStore(folder/dev) for dev in ('a','b')]
        first.add('alpha','甲',vocabulary=True)
        first.add('private','history')
        sync(first,remote,'test')
        old,=remote.versions()
        second.add('beta','乙',vocabulary=True)
        sync(second,remote,'test')
        sync(first,remote,'test')
        assert len(first.rows(True))==2
        first.remove(True,next(r[0] for r in first.rows(True) if r[2]=='alpha'))
        sync(first,remote,'test')
        sync(second,remote,'test')
        assert [r[2] for r in second.rows(True)]==['beta']
        sync(second,remote,'test',old)
        sync(first,remote,'test')
        assert [r[2] for r in first.rows(True)]==['alpha'] and len(first.rows())==1
        assert 'private' not in ''.join(p.read_text() for p in (folder/'remote').rglob('*.json'))
        print('PASS WebDAV merge, deletion, history restore, private history exclusion',flush=True)
    finally:
        proc.terminate();proc.wait(10)
    from translate import CONFIG
    CONFIG.mkdir(parents=True,exist_ok=True)
    (CONFIG/'settings.json').write_text(json.dumps({'ocr_engine':'tesseract','ocr_language':'eng','proxy_mode':'direct'}))
    image=Image.new('RGB',(600,100),'white')
    ImageDraw.Draw(image).text((20,15),'Hello world',font=ImageFont.truetype('DejaVuSans.ttf',52),fill='black')
    path=folder/'fixture.jpg'
    image.save(path)
    question='What does this image say?'
    class Vision(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            content=body['messages'][-1]['content']
            assert content[0]['text']==question and content[1]['image_url']['url'].startswith('data:image/png;base64,iVBOR')
            self.send_response(200);self.end_headers()
            self.wfile.write(b'{"choices":[{"message":{"content":"fixture-ok"}}]}')
    server=HTTPServer(('127.0.0.1',0),Vision)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    from services_ui import ServiceStore
    ServiceStore().put(dict(kind='openai',name='Fixture',id='local',model='fixture',token='',
                            endpoint=f'http://127.0.0.1:{server.server_port}'))
    tools=subprocess.Popen([ROOT/'capture_api.py','--mcp'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def rpc(method,params):
        tools.stdin.write(json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params))+'\n');tools.stdin.flush()
        return json.loads(tools.stdout.readline())['result']
    def call(name,**args):
        return rpc('tools/call',dict(name=name,arguments=args))
    try:
        assert rpc('initialize',{})['capabilities']['tools']=={}
        assert len(rpc('tools/list',{})['tools'])>=15
        args=dict(path=str(path))
        assert call('view',**args)['content'][0]['type']=='image'
        def value(name,**args):
            response=call(name,**args)
            assert 'isError' not in response,response
            return json.loads(response['content'][0]['text'])
        assert value('color',**args,x=0,y=0)['color']=='#ffffff'
        assert value('crop',**args,box=[0,0,100,55])['height']==55
        marked=value('mark',**args,box=[20,15,200,75],style='redact')
        assert value('color',path=marked['path'],x=30,y=30)['color']=='#000000'
        assert call('crop',**args,box=[2,2,1,1])['isError']
        assert 'Hello' in value('ocr',**args)['text']
        assert value('vision_services')['services'][0]['id']=='local'
        assert value('analyze',**args,question=question,service_id='local')['text']=='fixture-ok'
        from capture_tools import CaptureEditor
        editor=CaptureEditor(QImage(str(path)))
        editor.show()
        with patch.object(QInputDialog,'getItem',return_value=('Fixture · fixture (local)',True)),patch.object(QInputDialog,'getText',return_value=(question,True)):
            editor.ops['ai'].click()
        for _ in range(400):
            QTest.qWait(20)
            if editor.result_text.toPlainText()=='fixture-ok':break
        assert editor.result_text.toPlainText()=='fixture-ok' and editor.result_text.isVisible()
        editor.close()
        print('PASS editor AI action and sync dialog connection, sync and disconnect')
        print('PASS MCP discovery, preview, crop, mark, color, invalid bounds, local OCR, visual HTTP request',flush=True)
    finally:
        tools.stdin.close();tools.wait(8);server.shutdown();server.server_close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:exercise(Path(tmp))
