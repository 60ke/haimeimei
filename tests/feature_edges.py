"""Operate language detection, microphone level, ASR initialization and OCR paragraph controls."""
import json,os,subprocess,sys,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication,QComboBox,QPushButton,QLabel
from PyQt6.QtTest import QTest
from unittest.mock import patch
from overlay_layout import paragraphs
from service_regions import COLUMNS

def row(x,y,text):
    return [dict(left=x,top=y,width=90,height=13,text=text)]
assert [b['lines'] for b in paragraphs([row(1,0,'one'),row(180,0,'column'),row(1,16,'two')],True)]==[['one','two'],['column']]
assert len(paragraphs([row(1,0,'one'),row(1,16,'two')],False))==2
with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_CONFIG_HOME=d+'/cfg',XDG_DATA_HOME=d+'/data')
    import translate
    from language_detection import detect
    from services_ui import ServiceStore
    from app import Translator
    requests=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path,body))
            self.send_response(200);self.end_headers()
            self.wfile.write(b'{"data":{"detections":[[{"language":"fr"}]]}}')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    store=ServiceStore(translate.CONFIG)
    store.put(dict(id='fixture',name='Google fixture',kind='google',model='',endpoint=f'http://127.0.0.1:{server.server_port}',token='fixture-only'))
    app=QApplication([])
    with patch('hotkeys.Hotkeys') as backend:
        backend.return_value.actions=translate.ACTIONS
        backend.return_value.text=lambda key:''
        w=Translator();w.open_settings();st=w.settings_window
        st.select_page('翻译','功能设置');app.processEvents()
        def box(name):return next(x for x in st.findChildren(QComboBox) if x.accessibleName()==name and x.isVisible())
        from PyQt6.QtWidgets import QCheckBox
        toggle=next(x for x in st.findChildren(QCheckBox) if x.text()=='使用在线语种识别')
        toggle.click();combo=box('语种识别服务');combo.setCurrentIndex(combo.findData('fixture'))
        assert detect('salut',st.preferences(),['en','fr'],st.directory)=='fr'
        assert requests==[('/language/translate/v2/detect',{'q':'salut'})]
        toggle.click();assert detect('salut',st.preferences(),['en','fr'],st.directory)=='en' and len(requests)==1
        st.select_page('语音输入','功能设置');app.processEvents()
        family=box('识别模型');size=box('模型大小')
        for ind in range(family.count()):
            family.setCurrentIndex(ind)
            for j in range(size.count()):
                size.setCurrentIndex(j)
                assert st.preferences().get('asr_model','whisper-tiny')==size.currentData()
        family.setCurrentIndex(family.findData('whisper'));size.setCurrentIndex(size.findData('whisper-tiny'))
        init=next(x for x in st.findChildren(QPushButton) if x.text()=='初始化模型')
        init.click()
        for i in range(90):
            QTest.qWait(40)
            if any(x.text()=='模型已就绪' for x in st.findChildren(QLabel)):break
        assert any(x.text()=='模型已就绪' for x in st.findChildren(QLabel))
        mic=next(x for x in st.findChildren(QPushButton) if x.text()=='测试麦克风')
        name='manggo_feature_mic'
        def pulse(*args):return subprocess.check_output(['pactl',*args],text=True).strip()
        sink=pulse('load-module','module-null-sink','sink_name='+name)
        source=pulse('load-module','module-remap-source','source_name='+name+'_input','master='+name+'.monitor')
        try:
            st.setting('microphone',name+'_input')
            mic.click();QTest.qWait(350)
            sample=Path(d)/'microphone.wav'
            subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','sine=frequency=900:duration=1','-ar','16000',sample],check=True)
            player=subprocess.Popen(['paplay','-d',name,sample])
            for i in range(100):
                QTest.qWait(40)
                if mic.text()=='测试麦克风':break
            player.wait(timeout=2)
            assert any(x.text()=='检测到声音' for x in st.findChildren(QLabel))
        finally:pulse('unload-module',source);pulse('unload-module',sink)
        st.close();w.close()
    server.shutdown()
    print('PASS paragraph layout and columns, remote language detection switch and HTTP, both ASR families and scales, verified model initialization, actual microphone meter')
