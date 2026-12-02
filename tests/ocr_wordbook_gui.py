"""Use GUI controls to select a cloud OCR model and send a saved word to a local Anki fixture."""
import base64,io,json,os,sys,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from PIL import Image
from PyQt6.QtCore import QTimer,Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QPushButton,QDialogButtonBox,QLineEdit
calls=[]
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        code=200
        if self.path=='/audio/speech':
            import wave,math,struct
            assert body['input']=='test' and body['response_format']=='wav' and body['voice']=='alloy'
            audio=io.BytesIO()
            with wave.open(audio,'wb') as wav:
                wav.setparams((1,2,16000,0,'NONE','not compressed'))
                wav.writeframes(b''.join(struct.pack('<h',int(1500*math.sin(i/9))) for i in range(1600)))
            self.send_response(200);self.end_headers();self.wfile.write(audio.getvalue());calls.append('tts');return
        if self.path=='/eudic':
            assert self.headers['Authorization']=='fixture'
            assert body=={'id':'0','language':'en','words':['paper']}
            calls.append('eudic');reply={'message':'ok'};code=201
        elif body.get('action')=='addNote':
            assert body['params']['note']['fields']=={'Front':'paper','Back':'纸'}
            reply={'error':None,'result':203}
            calls.append('anki')
        else:
            if self.path.endswith('/messages'):
                data=body['messages'][0]['content'][0]['source']['data']
                reply={'content':[{'type':'text','text':'word'}]}
            elif self.path.endswith('generateContent'):
                data=body['contents'][0]['parts'][0]['inlineData']['data']
                reply={'candidates':[{'content':{'parts':[{'text':'word'}]}}]}
            else:
                data=body['messages'][-1]['content'][0]['image_url']['url'].split(',',1)[1]
                reply={'choices':[{'message':{'content':'word'}}]}
            with Image.open(io.BytesIO(base64.b64decode(data))) as image:assert image.size==(75,50)
            calls.append('ocr')
        self.send_response(code);self.end_headers();self.wfile.write(json.dumps(reply).encode())
    def log_message(self,*_): pass

with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
    os.environ.update(XDG_CONFIG_HOME=tmp+'/config',XDG_DATA_HOME=tmp+'/data')
    from app import Translator
    from services_ui import ServiceStore
    from translate import recognize
    from records import RecordsPage
    import wordbook
    app=QApplication([])
    thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        endpoint=f'http://127.0.0.1:{srv.server_port}'
        for kind in ['openai','anthropic','gemini']:
            ServiceStore().put(dict(id=kind,kind=kind,model='local',endpoint=endpoint,token='fixture',name=kind))
        with patch('hotkeys.Hotkeys') as backend:
            backend.return_value.actions={}
            w=Translator();w.open_settings()
            settings=w.settings_window
            settings.select_page('识别','服务设置')
            from PyQt6.QtWidgets import QComboBox
            combo=next(c for c in settings.findChildren(QComboBox) if c.accessibleName()=='识别服务')
            image=Path(tmp)/'sample.png';Image.new('RGB',(75,50)).save(image)
            for kind in ['openai','anthropic','gemini']:
                combo.setCurrentIndex(combo.findData('service:'+kind))
                assert recognize(image)=='word'
            settings.select_page('生词本','服务设置')
            QTest.mouseClick(next(b for b in settings.findChildren(QPushButton) if b.isVisible() and b.text()=='本地生词'),Qt.MouseButton.LeftButton)
            page=next(p for p in settings.findChildren(RecordsPage) if p.vocabulary)
            w.store.add('paper','纸',vocabulary=True);page.refresh();page.table.selectRow(0)
            def configure():
                form=app.activeModalWidget()
                form.findChildren(QLineEdit)[0].setText(endpoint)
                form.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            QTimer.singleShot(120,configure)
            def click(name):
                QTest.mouseClick(next(b for b in page.findChildren(QPushButton) if b.text()==name),Qt.MouseButton.LeftButton)
            click('添加生词本服务');click('写入 Anki')
            for _ in range(100):
                QTest.qWait(30)
                if '已写入' in page.wordbook_status.text():break
            assert page.wordbook_status.text()=='已写入 Anki'
            def config_eudic():
                dialog=app.activeModalWidget()
                dialog.findChildren(QLineEdit)[-1].setText('fixture')
                dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            QTimer.singleShot(100,config_eudic)
            click('配置欧路词典')
            cfg=json.loads(wordbook.config_path('eudic').read_text())
            wordbook.add_eudic(cfg,'paper',endpoint+'/eudic')
            settings.select_page('语音','服务设置')
            from speech_service import SpeechPage
            QTest.mouseClick(next(b for b in settings.stack.currentWidget().findChildren(QPushButton) if b.isVisible() and b.text()=='试听'),Qt.MouseButton.LeftButton)
            sp=settings.findChild(SpeechPage)
            def pick_voice_service():
                dialog=app.activeModalWidget()
                box=dialog.findChild(QComboBox);box.setCurrentIndex(box.findData('openai'))
                dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
            QTimer.singleShot(90,pick_voice_service)
            QTest.mouseClick(next(b for b in sp.findChildren(QPushButton) if b.text()=='朗读输出'),Qt.MouseButton.LeftButton)
            sp.text.setPlainText('test')
            QTest.mouseClick(next(b for b in sp.findChildren(QPushButton) if b.text()=='试听'),Qt.MouseButton.LeftButton)
            for _ in range(150):
                QTest.qWait(30)
                if sp.status.text()=='播放完成':break
            assert sp.status.text()=='播放完成',sp.status.text()
            assert calls==['ocr','ocr','ocr','anki','eudic','tts']
    finally:srv.shutdown()
print('PASS three image model protocols, Anki setup dialog and explicit note export, Eudic configuration and add-word protocol, compatible TTS synthesis and actual playback')
