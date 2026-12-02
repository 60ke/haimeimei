"""Exercise published Pot plugin templates and local Bob OCR/TTS packages using real HTTP."""
import base64,io,json,os,sys,tempfile,threading,wave,zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_CONFIG_HOME=d+'/config',XDG_DATA_HOME=d+'/data')
    from plugins_ui import PluginCatalog
    from plugin_choice import add_word_if_selected,engine_id,recognize_if_selected,synthesize_if_selected
    import plugin_broker
    body=io.BytesIO()
    with wave.open(body,'wb') as wav:
        wav.setparams((1,2,8000,0,'NONE',''));wav.writeframes(b'\x00\x00'*1200)
    audio=body.getvalue()
    events=[]
    class Handler(BaseHTTPRequestHandler):
        def reply(self,data):
            self.send_response(200);self.end_headers();self.wfile.write(json.dumps(data).encode())
        def do_GET(self):
            assert self.path.startswith('/api/v1/audio/en/')
            self.reply({'audio':list(audio)})
        def do_POST(self):
            body=self.rfile.read(int(self.headers['Content-Length']))
            if self.path=='/parse/image':
                fields=parse_qs(body.decode());assert fields['base64Image'][0].startswith('data:image/png;base64,')
                assert fields['language']==['eng'] and self.headers['apikey']=='fixture'
                self.reply({'result':{'ParsedResults':[{'ParsedText':'Hello OCR'}]}})
            else:
                event=json.loads(body);events.append(event);self.reply({'result':None,'error':None})
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    host='http://127.0.0.1:'+str(server.server_port);cat=PluginCatalog()
    def install(kind,config):
        with zipfile.ZipFile(Path(d)/'public.potext','w') as z:
            folder=Path(sys.argv[1]+'-'+kind)
            for name in ('main.js','info.json'):z.write(folder/name,name)
        m=cat.install(Path(d)/'public.potext')
        key=m['services'][0]['id'];cat.save_settings(m['id'],key,{},config);return engine_id(m['id'],key)
    ident=install('tts',{'requestPath':host});wav=Path(d)/'out.wav'
    assert synthesize_if_selected(ident,'test',wav,'en') and wav.read_bytes().startswith(b'RIFF')
    ident=install('collection',{'port':str(server.server_port)})
    assert add_word_if_selected(ident,'word','词') and events[-1]['action']=='addNote'
    assert events[-1]['params']['note']['fields']['Back']=='词'
    ident=install('recognize',{'apikey':'fixture','engine':'1'})
    image=Path(d)/'input.png';Image.new('RGB',(64,48),'white').save(image)
    real_fetch=plugin_broker.fetch
    def local_ocr(call):
        assert call['url']=='https://api.ocr.space/parse/image'
        return real_fetch({**call,'url':host+'/parse/image'})
    with patch.object(plugin_broker,'fetch',side_effect=local_ocr):
        answer=recognize_if_selected({'ocr_engine':ident,'plugin_ocr_language':'en'},image)
        # Upstream loops over array indices and reads ParsedText from each index string.
        assert answer=='undefined',repr(answer)
        with zipfile.ZipFile(Path(d)/'corrected.potext','w') as z:
            folder=Path(sys.argv[1]+'-recognize')
            z.write(folder/'info.json','info.json')
            z.writestr('main.js',(folder/'main.js').read_text().replace('const { ParsedText } = i;','const { ParsedText } = ParsedResults[i];'))
        cat.install(Path(d)/'corrected.potext',replace=True)
        assert recognize_if_selected({'ocr_engine':ident,'plugin_ocr_language':'en'},image)=='Hello OCR'
    for kind in ('ocr','tts'):
        p=Path(d)/(kind+'.bobplugin')
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('info.json',json.dumps({'identifier':'example.'+kind,'name':kind,'version':'1','category':kind}))
            z.writestr('main.js',"exports.ocr=q=>q.onCompletion({result:{texts:[{text:q.image.length>20?'bob OCR':'bad'}]}})" if kind=='ocr'
                       else "exports.tts=q=>q.onCompletion({result:{audio:$data.fromBase64("+json.dumps(base64.b64encode(audio).decode())+")}})")
        m=cat.install(p);ident=engine_id(m['id'],kind)
        if kind=='ocr':assert recognize_if_selected({'ocr_engine':ident},image)=='bob OCR'
        else:assert synthesize_if_selected(ident,'test',wav,'en') and wav.read_bytes().startswith(b'RIFF')
    server.shutdown()
    print('PASS original Pot Lingva speech, AnkiConnect create/add, OCR.Space screenshot+form (HTTP fixture); Bob raw image and speech Data callbacks')
