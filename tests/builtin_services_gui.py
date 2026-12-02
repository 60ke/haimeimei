"""Click every built-in cloud provider's test/save controls against private HTTP/WS servers."""
import base64
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import wave
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QPushButton
from websockets.sync.server import serve
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services_ui import ServicesDialog,ServiceStore
import vendor_speech

WAVE=vendor_speech.pcm_wav(b'\x01\x00'*3200)
B64=base64.b64encode(WAVE).decode()
ERR=[]
VISITED=[]
def check(condition):
    if not condition:raise ValueError('request does not match expected shape')
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def reply(self,data,typ='application/json'):
        if typ=='application/json':data=json.dumps(data).encode()
        self.send_response(200);self.send_header('Content-Type',typ);self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path.endswith('/user/balance'):
            check(self.headers['Authorization']=='Bearer fixture');self.reply({'balance_infos':[{'total_balance':'35.50','currency':'CNY'}]})
        elif self.path.endswith('/api/user/self'):
            check(self.headers['Authorization']=='Bearer secret');self.reply({'data':{'quota':12345}})
        elif self.path.endswith('/v2/usage'):
            check(self.headers['Authorization']=='DeepL-Auth-Key fixture');self.reply({'character_count':9,'character_limit':99})
        elif self.path.endswith('/users/me/balance'):
            check(self.headers['Authorization']=='Bearer fixture');self.reply({'data':{'available_balance':7.25}})
        elif self.path.endswith('/wave'):self.reply(WAVE,'audio/wav')
        else:
            check('/api/v1/en/zh-CN/Hello' in self.path);self.reply({'translation':'OK'})
    def do_POST(self):
        try:self.handle_provider()
        except Exception:
            ERR.append(traceback.format_exc())
            self.send_error(400)
    def handle_provider(self):
        route=urllib.parse.urlsplit(self.path)
        _,kind,*parts=route.path.split('/')
        path='/'+ '/'.join(parts);params=urllib.parse.parse_qs(route.query)
        raw=self.rfile.read(int(self.headers['Content-Length']))
        ct=self.headers['Content-Type']
        form=urllib.parse.parse_qs(raw.decode()) if ct.startswith('application/x-www-form-urlencoded') else {}
        obj=json.loads(raw) if ct.startswith('application/json') else {}
        if kind in ('openai','gemini','anthropic') and self.headers['Accept']=='text/event-stream':
            def event(chunk):
                if kind=='openai':return {'choices':[{'delta':{'content':chunk}}]}
                if kind=='anthropic':return {'type':'content_block_delta','delta':{'text':chunk}}
                return {'candidates':[{'content':{'parts':[{'text':chunk}]}}]}
            if kind=='gemini':check(':streamGenerateContent' in path and params['alt']==['sse'])
            else:check(obj['stream'] is True)
            if kind=='openai':check(obj['temperature']==.35 and obj['messages'][0]['content'] in ('custom en zh-CN','custom auto auto'))
            if kind=='anthropic':check(obj['max_tokens']==8192)
            return self.reply(b''.join(b'data: '+json.dumps(event(chunk)).encode()+b'\n\n' for chunk in ('O','K')),'text/event-stream')
        if kind in ['openai','aihubmix','siliconflow','qwen','qwen-mt','deepseek','zhipu','kimi','mimo']:
            check(path=='/chat/completions')
            if kind=='qwen-mt':check(obj['translation_options']=={'source_lang':'en','target_lang':'zh'} and len(obj['messages'])==1)
            self.reply({'choices':[{'message':{'content':'OK'}}]})
        elif kind=='anthropic':
            check(path=='/messages' and self.headers['x-api-key']=='fixture')
            self.reply({'content':[{'type':'text','text':'OK'}]})
        elif kind=='gemini':
            check(':generateContent' in path and self.headers['x-goog-api-key']=='fixture')
            self.reply({'candidates':[{'content':{'parts':[{'text':'OK'}]}}]})
        elif kind=='google':
            check(path=='/language/translate/v2' and obj['q']=='Hello' and obj['model']=='nmt');self.reply({'data':{'translations':[{'translatedText':'OK'}]}})
        elif kind=='bing':
            check(params['to']==['zh-Hans'] and obj==[{'Text':'Hello'}]);self.reply([{'translations':[{'text':'OK'}]}])
        elif kind=='deepl':
            check(path=='/v2/translate' and obj['text']==['Hello'] and obj['context']=='sample context');self.reply({'translations':[{'text':'OK'}]})
        elif kind=='deeplx':
            check(path=='/translate' and obj['text']=='Hello');self.reply({'data':'OK'})
        elif kind=='caiyun':
            check(path=='/v1/translator' and obj['trans_type']=='en2zh');self.reply({'target':['OK']})
        elif kind=='baidu':
            check(path=='/api/trans/vip/translate' and form['sign']==[hashlib.md5(('idHello'+form['salt'][0]+'fixture').encode()).hexdigest()])
            self.reply({'trans_result':[{'dst':'OK'}]})
        elif kind=='youdao':
            check(path=='/api' and form['sign']==[hashlib.sha256(('idHello'+form['salt'][0]+form['curtime'][0]+'fixture').encode()).hexdigest()])
            self.reply({'translation':['OK']})
        elif kind=='niutrans':
            signed=f"apikey=fixture&appId=id&from=en&srcText=Hello&timestamp={obj['timestamp']}&to=zh"
            check(path=='/v2/text/translate' and obj['authStr']==hashlib.md5(signed.encode()).hexdigest())
            self.reply({'tgtText':'OK'})
        elif kind=='transmart':
            check(path=='/api/imt' and obj['source']['text_list']==['Hello'] and obj['model_category']=='fixture-domain');self.reply({'auto_translation':['OK']})
        elif kind=='alibaba':
            check(form['Action']==['TranslateGeneral'] and 'Signature' in form and form['Scene']==['title']);self.reply({'Data':{'Translated':'OK'}})
        elif kind in ('tencent','tencent-ocr','tencent-tts'):
            check(self.headers['Authorization'].startswith('TC3-HMAC-SHA256 Credential=id/'))
            action=self.headers['X-TC-Action']
            if action=='TextTranslate':check(obj['SourceText']=='Hello' and obj['ProjectId']==42 and self.headers['X-TC-Region']=='ap-shanghai');self.reply({'Response':{'TargetText':'OK'}})
            elif action=='GeneralBasicOCR':check(base64.b64decode(obj['ImageBase64']).startswith(b'\x89PNG'));self.reply({'Response':{'TextDetections':[{'DetectedText':'OK'}]}})
            else:check(action=='TextToVoice');self.reply({'Response':{'Audio':B64}})
        elif kind in ('volcengine','volcengine-ocr'):
            check(self.headers['Authorization'].startswith('HMAC-SHA256 Credential=id/'))
            if kind=='volcengine':check(obj['TextList']==['Hello']);self.reply({'TranslationList':[{'Translation':'OK'}]})
            else:check('image_base64' in form);self.reply({'data':{'line_texts':['OK']}})
        elif kind in ('baidu-tts','baidu-ocr'):
            if path=='/oauth/2.0/token':
                check(form['client_id']==['id']);self.reply({'access_token':'temporary'})
            elif kind=='baidu-ocr':
                check('image' in form and params['access_token']==['temporary']);self.reply({'words_result':[{'words':'OK'}]})
            else:
                check(form['tok']==['temporary'] and form['tex']==['Hello']);self.reply(WAVE,'audio/wav')
        elif kind in ('zhipu-ocr','simpletex','deepseek-ocr'):
            check(ct.startswith('multipart/form-data') and b'\x89PNG' in raw)
            if kind=='simpletex':
                canonical=f"app-id=id&enable_img_rot=true&random-str={self.headers['random-str']}&rec_mode=auto&timestamp={self.headers['timestamp']}&secret=fixture"
                check(b'\r\ntrue\r\n' in raw and self.headers['sign']==hashlib.md5(canonical.encode()).hexdigest())
                self.reply({'res':{'content':'OK'}})
            elif kind=='zhipu-ocr':self.reply({'data':{'words_result':[{'words':'OK'}]}})
            else:self.reply({'pages':[{'text':'OK'}]})
        elif kind=='glm-ocr':
            check(obj['file'].startswith('data:image/png;base64,'));self.reply({'md_results':'OK'})
        elif kind in ('openai-tts','compatible-tts'):
            check(obj['input']=='Hello' and path=='/audio/speech' and obj['speed']==1.25 and obj['instructions']=='Speak slowly');self.reply(WAVE,'audio/wav')
        elif kind=='anthropic-tts':
            check(path=='/messages' and obj['messages'][0]['content']=='Hello');self.reply({'content':[{'type':'audio','source':{'data':B64}}]})
        elif kind=='mimo-tts':
            check(path=='/chat/completions' and obj['audio']['format']=='wav');self.reply({'choices':[{'message':{'audio':{'data':B64}}}]})
        elif kind=='qwen-tts':
            check(obj['input']['text']=='Hello');self.reply({'output':{'audio':{'url':f'http://{self.headers["Host"]}/{kind}/wave'}}})
        elif kind=='youdao-tts':
            check(path=='/ttsapi' and 'voiceName' in form);self.reply(WAVE,'audio/wav')
        elif kind=='volcengine-tts':
            check(path=='/api/v1/tts' and obj['request']['text']=='Hello');self.reply({'data':B64})
        elif kind=='doubao-tts':
            check(path.endswith('/sse') and obj['req_params']['speaker'] and self.headers['X-Api-App-Id']=='id' and self.headers['X-Api-Access-Key']=='fixture')
            self.reply(b'data: '+json.dumps({'code':0,'data':base64.b64encode(b'\x00\x01'*1600).decode()}).encode()+b'\n\n','text/event-stream')
        else:raise AssertionError(kind)

def websocket(conn):
    try:
        obj=json.loads(conn.recv())
        if conn.request.path.startswith('/iflytek-tts/'):
            check(obj['common']['app_id']=='id' and 'authorization=' in conn.request.path and obj['business']['speed']==65)
            conn.send(json.dumps({'code':0,'data':{'status':2,'audio':base64.b64encode(b'\x00\x01'*1600).decode()}}))
        else:
            check(obj['header']['action']=='run-task' and obj['payload']['input']['text']=='Hello')
            conn.send(json.dumps({'header':{'event':'task-started'}}))
            conn.send(b'\x00\x01'*1600);conn.send(json.dumps({'header':{'event':'task-finished'}}))
    except Exception:ERR.append(traceback.format_exc())

def wait_for(check):
    for _ in range(600):
        QTest.qWait(20)
        if check():return
    raise AssertionError('desktop operation timed out')

class DesktopOperations:
    def __init__(self,store):
        from app import Translator
        from capture_tools import CaptureEditor
        from speech_service import SpeechPage
        from PyQt6.QtGui import QImage,QPainter
        self.store=store;self.warning=[]
        with patch('hotkeys.Hotkeys') as hotkeys:
            hotkeys.return_value.actions={}
            self.translation=Translator()
        picture=QImage(220,64,QImage.Format.Format_RGB32);picture.fill(Qt.GlobalColor.white)
        painter=QPainter(picture);painter.drawText(8,34,'Hello Manggo');painter.end()
        self.ocr=CaptureEditor(picture)
        self.speech=SpeechPage(store.dir)

    def execute(self,purpose,record):
        k=record['kind'];ident=record['id']
        cfg=dict(engine='service:'+ident,ocr_engine='service:'+ident,source='en',target='zh-CN',ocr_panel=True)
        (self.store.dir/'settings.json').write_text(json.dumps(cfg))
        if purpose=='translation':
            w=self.translation;w.show()
            w.source.setPlainText('Hello');w.result.clear()
            QTest.mouseClick(w.submit,Qt.MouseButton.LeftButton)
            wait_for(w.submit.isEnabled)
            assert w.result.toPlainText()=='OK',(k,w.result.toPlainText())
        elif purpose=='ocr':
            w=self.ocr;w.show();w.result_text.clear()
            self.warning.clear()
            from PyQt6.QtWidgets import QMessageBox
            with patch.object(QMessageBox,'warning',side_effect=lambda _p,_t,msg:self.warning.append(msg)):
                QTest.mouseClick(w.buttons['识别文字'],Qt.MouseButton.LeftButton)
                wait_for(lambda:w.job.state().value==0)
            assert w.job.exitCode()==0 and w.result_text.toPlainText()=='OK',(k,w.result_text.toPlainText(),self.warning,ERR[-1:])
        else:
            w=self.speech;w.show()
            (self.store.dir/'speech-output.json').write_text(json.dumps(dict(service=ident)))
            w.text.setPlainText('Hello')
            button=next(b for b in w.findChildren(QPushButton) if b.text()=='试听')
            QTest.mouseClick(button,Qt.MouseButton.LeftButton)
            wait_for(lambda:w.status.text()=='播放完成' or (w.process.state().value==0 and w.status.text() not in ('正在播放','正在合成')))
            assert w.status.text()=='播放完成',(k,w.status.text())
        w.hide()

    def close(self):
        self.translation.close();self.ocr.close();self.speech.close()

def run():
    app=QApplication([])
    with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Handler) as server,serve(websocket,'127.0.0.1',0) as ws:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        for srv in (server,ws):threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            store=ServiceStore()
            desktop=DesktopOperations(store)
            for purpose in ('translation','ocr','speech'):
                dialog=ServicesDialog(store,lambda:None,purpose=purpose);dialog.show()
                test=next(b for b in dialog.findChildren(QPushButton) if b.text()=='测试连接')
                save=next(b for b in dialog.findChildren(QPushButton) if b.text()=='保存')
                for i in range(dialog.kind.count()):
                    dialog.selector.setCurrentIndex(0);dialog.kind.setCurrentIndex(i)
                    k=dialog.kind.currentData();port=ws.socket.getsockname()[1] if k in ('aliyun-sambert','iflytek-tts') else server.server_port
                    dialog.name.setText(purpose+'-'+k);dialog.endpoint.setText(f'http://127.0.0.1:{port}/{k}')
                    dialog.model.setText('id');dialog.token.setText('fixture');dialog.second_secret.setText('secret')
                    changed={
                      'openai':{'streamOutput':True,'temperature':.35,'systemPrompt':'custom {source_language} {target_language}','ocrPrompt':'custom {source_language} {target_language}'},
                      'gemini':{'streamOutput':True},'anthropic':{'streamOutput':True,'maxTokens':8192},
                      'google':{'model':'nmt'},'deepl':{'context':'sample context'},'transmart':{'modelCategory':'fixture-domain'},
                      'alibaba':{'scene':'title'},'tencent':{'projectId':42,'region':'ap-shanghai'},
                      'simpletex':{'rotation':True,'authMode':'app'},'doubao-tts':{'authMode':'app'},'iflytek-tts':{'speed':65},
                      'openai-tts':{'speed':1.25,'instructions':'Speak slowly'},
                      'compatible-tts':{'speed':1.25,'instructions':'Speak slowly'},
                    }.get(k,{})
                    balance={'aihubmix':'12345','deepseek':'35.50','kimi':'7.25','deepl':'9 / 99'}.get(k)
                    if 'ocrPrompt' in changed:changed.pop('ocrPrompt' if purpose=='translation' else 'systemPrompt')
                    if balance:changed['showBalance']=True
                    if changed:
                        if not dialog.advanced.isChecked():QTest.mouseClick(dialog.advanced,Qt.MouseButton.LeftButton)
                        for key,value in changed.items():
                            w=dialog.options.widgets[key]
                            if type(value) is bool:w.setChecked(value)
                            elif type(value) in (int,float):w.setValue(value)
                            elif hasattr(w,'setCurrentText'):w.setCurrentText(value)
                            elif hasattr(w,'setPlainText'):w.setPlainText(value)
                            else:w.setText(value)
                    QTest.mouseClick(test,Qt.MouseButton.LeftButton)
                    for _ in range(450):
                        QTest.qWait(20)
                        if dialog.worker.state().value==0:break
                    assert dialog.status.text().startswith('连接成功'),(purpose,k,dialog.status.text(),ERR[-1:])
                    QTest.mouseClick(save,Qt.MouseButton.LeftButton)
                    assert dialog.status.text()=='已保存'
                    record=store.load(dialog.selector.currentData())
                    assert record['kind']==k and record['endpoint'].endswith('/'+k)
                    if changed:assert record['options']==changed
                    if balance:
                        QTest.mouseClick(dialog.balance_button,Qt.MouseButton.LeftButton)
                        for _ in range(160):
                            QTest.qWait(20)
                            if dialog.worker.state().value==0:break
                        assert balance in dialog.status.text(),(k,dialog.status.text())
                    print('desktop',purpose,k,flush=True)
                    desktop.execute(purpose,record)
                    VISITED.append((purpose,k))
                dialog.close()
            desktop.close()
        finally:
            server.shutdown();ws.shutdown()
    assert not ERR,ERR
    for purpose in ('translation','ocr','speech'):
        keys=[k for p,k in VISITED if p==purpose]
        print('PASS',purpose,len(keys),', '.join(keys),flush=True)
if __name__=='__main__':run()
