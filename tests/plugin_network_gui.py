"""Install a public example .mplugin and drive the form, network runtime and output controls."""
import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import wave
import zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QDialogButtonBox,QLineEdit,QPushButton
from plugins_ui import PluginCatalog,PluginsPage
from plugin_choice import engine_id,recognize_if_selected,synthesize_if_selected,add_word_if_selected,run_selection_action
from plugin_runtime import invoke_plugin

class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        assert self.headers['Authorization']=='Bearer fixture-only'
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path=='/audio/speech':
            assert data['input']=='Hello' and data['response_format']=='wav'
            output=io.BytesIO()
            with wave.open(output,'wb') as wav:
                wav.setparams((1,2,16000,0,'NONE','not compressed'));wav.writeframes(b'\0\0'*3200)
            self.send_response(200);self.end_headers();self.wfile.write(output.getvalue());return
        assert self.path=='/chat/completions'
        assert data['stream']
        content=data['messages'][-1]['content']
        if isinstance(content,list):
            encoded=content[1]['image_url']['url'].split(',')[1]
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:assert image.size==(60,32)
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
        for part in ('Hello ', '世界'):
            self.wfile.write(('data: '+json.dumps({'choices':[{'delta':{'content':part}}]},ensure_ascii=False)+'\n\n').encode())
            self.wfile.flush();time.sleep(.35)
        self.wfile.write(b'data: [DONE]\n\n')
def click(widget):QTest.mouseClick(widget,Qt.MouseButton.LeftButton)
def button(page,label):return next(w for w in page.findChildren(QPushButton) if w.text()==label)
def wait(test):
    for _ in range(220):
        QTest.qWait(25)
        if test():return
    raise AssertionError('Timed out')

if __name__=='__main__':
    package=Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as d,ThreadingHTTPServer(('127.0.0.1',0),Fixture) as srv:
        os.environ.update(XDG_CONFIG_HOME=d+'/cfg',XDG_DATA_HOME=d+'/data')
        thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
        app=QApplication([])
        try:
            catalog=PluginCatalog()
            manifest=catalog.install(package);ident=manifest['id'];endpoint=f'http://127.0.0.1:{srv.server_port}'
            page=PluginsPage(catalog);page.resize(820,400);page.show();QTest.qWait(150)
            root=page.tree.topLevelItem(0)
            entry=root.child(0)
            page.tree.setCurrentItem(entry);click(button(page,'配置服务'));dialog=page.config_dialog
            dialog.findChild(QLineEdit,'baseUrl').setText(endpoint)
            secret=dialog.findChild(QLineEdit,'apiKey')
            assert secret.echoMode()==QLineEdit.EchoMode.Password
            secret.setText('fixture-only')
            click(dialog.test);wait(lambda:dialog.test.isEnabled())
            assert dialog.status.text()=='连接测试通过',dialog.status.text()
            assert catalog.settings(ident,'translation')==({},{})
            click(dialog.buttons.button(QDialogButtonBox.StandardButton.Save))
            click(button(page,'测试翻译服务'));window=page.translation_window
            window.source.setPlainText('Hello');click(window.submit)
            wait(lambda:window.result.toPlainText()=='Hello ' and not window.submit.isEnabled())
            wait(window.submit.isEnabled)
            assert window.result.toPlainText()=='Hello 世界'
            assert (catalog.root/'plugin-config.sqlite3').stat().st_mode&0o777==0o600
            assert catalog.settings(ident,'ocr')==({},{})
            for service in ['ocr','speech']:
                catalog.save_settings(ident,service,{},dict(baseUrl=endpoint,apiKey='fixture-only',responseFormat='wav'))
            image=Path(d)/'image.png';Image.new('RGB',(60,32)).save(image)
            assert recognize_if_selected({'ocr_engine':engine_id(ident,'ocr')},image)=='Hello 世界'
            audio=Path(d)/'voice.wav'
            assert synthesize_if_selected(engine_id(ident,'speech'),'Hello',audio)
            with wave.open(str(audio)) as wav:assert wav.getnframes()==3200

            local=dict(id='test.local',name='Local',version='1',manifestVersion=1,runtime={'kind':'moejs','api':'manggo.plugin.v1','main':'main.js'},
                services=[dict(id='test',entry='run',kind='translation'),dict(id='save',entry='word',kind='wordbook'),
                          dict(id='action',entry='act',precheck='check',kind='action')])
            src="""import {mark} from './sub/lib.mjs'; export async function run(text,from,to,{utils}) {
                const data=await import('./data.json'); if(data.default.value!=='hi')throw Error('data');
                if(text==='resource')return mark+await utils.readTextFile('/package/plain.txt');
                return (await utils.fetch(text)).text()
            }
            export function word(request){if(request.sourceText!==' paper '.trim()||request.targetLanguage!=='zh-Hans')throw Error('word');return {success:true}}
            export function check(t){return t==='yes'}
            export function act(t,{manggo}){manggo.copyToClipboard(t)}
            """
            file=Path(d)/'sample.mplugin'
            with zipfile.ZipFile(file,'w') as z:
                z.writestr('manggo.plugin.json',json.dumps(local));z.writestr('main.js',src);z.writestr('sub/lib.mjs','export const mark="verified:";')
                z.writestr('data.json','{"value":"hi"}');z.writestr('plain.txt','本地插件资源')
            catalog.install(file)
            def run_local(text):
                return invoke_plugin('test.local','test','translation',{'text':text,'from':'en','to':'zh-CN'})
            assert run_local('resource')=='verified:本地插件资源'
            try:run_local(endpoint)
            except RuntimeError as err:assert '未授权' in str(err)
            else:raise AssertionError('undeclared network permission')
            assert add_word_if_selected(engine_id('test.local','save'),'paper','纸')
            assert run_selection_action(engine_id('test.local','action'),'yes',True)
            assert not run_selection_action(engine_id('test.local','action'),'no',True)
            assert run_selection_action(engine_id('test.local','action'),'yes')==[{'action':'copyToClipboard','value':'yes'}]
            print('PASS public package, GUI draft validation and save, live SSE before completion, OCR, decoded speech, service isolation, permission denial, imports, resources, wordbook and precheck/action')
        finally:srv.shutdown()
