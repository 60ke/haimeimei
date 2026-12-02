"""Run Bob and Pot plugins through the installed-package chooser against a real HTTP server."""
import json,os,sys,tempfile,threading,zipfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_CONFIG_HOME=d+'/config',XDG_DATA_HOME=d+'/data')
    from plugins_ui import PluginCatalog
    from plugin_choice import invoke_if_selected,engine_id
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path=='/api/v1/en/zh/test'
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
            self.wfile.write(json.dumps({'translation':'网络译文'}).encode())
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert self.path=='/v1/chat/completions' and 'model' in payload
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream' if payload.get('stream') else 'application/json');self.end_headers()
            if payload.get('stream'):
                event={'choices':[{'delta':{'content':'网络译文'},'finish_reason':None}]}
                self.wfile.write(('data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n').encode())
            else:self.wfile.write(json.dumps({'choices':[{'message':{'content':'网络译文'}}]}).encode())
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    host='http://127.0.0.1:'+str(server.server_port)
    cat=PluginCatalog()
    folder=Path(sys.argv[1])
    pot=Path(d)/'public.potext'
    with zipfile.ZipFile(pot,'w') as z:
        for name in ['main.js','info.json']:z.write(folder/name,name)
    m=cat.install(pot);cat.save_settings(m['id'],'translate',{},dict(requestPath=host))
    def invoke(ident):return invoke_if_selected({'engine':engine_id(ident,'translate')},'test','en','zh-CN')
    assert invoke(m['id'])=='网络译文'
    bob=Path(d)/'sample.bobplugin'
    with zipfile.ZipFile(bob,'w') as z:
        z.writestr('info.json',json.dumps({'identifier':'example.bob','name':'Bob fixture','version':'1','category':'translate',
          'options':[{'identifier':'endpoint','type':'text','title':'Endpoint','defaultValue':host}]}))
        z.writestr('helper.json','{"path":"/api/v1/en/zh/"}')
        z.writestr('util.js',"const b=require('./helper.json');exports.prefix=b.path;")
        z.writestr('main.js',"""const {prefix}=require('./util');const crypto=require('crypto-js');
exports.translate=async q=>{const {data}=await $http.get($option.endpoint+prefix+q.text);
const saved=$data.fromUTF8(data.translation);$file.write({path:'$sandbox/hello',data:saved});
q.onCompletion({result:{toParagraphs:[$file.read('$sandbox/hello').toUTF8,crypto.SHA256('a').toString().slice(0,4)]}})}""")
    cat.install(bob)
    assert invoke('example.bob')=='网络译文\nca97'
    if len(sys.argv)>2:
        m=cat.install(sys.argv[2]);ident=m['id']
        settings={'apiKeys':'fixture-placeholder','model':'custom','customModel':'test-model',
                  'apiUrl':host+'/v1/chat/completions','stream':'disable'}
        cat.save_settings(ident,'translate',{},settings)
        assert invoke(ident)=='网络译文'
        from plugin_runtime import invoke_plugin
        assert invoke_plugin(ident,'translate','translation',{},phase='validate')=={'available':True}
        cat.save_settings(ident,'translate',{},dict(settings,stream='enable'))
        assert invoke(ident)=='网络译文'
        print('PASS published OpenAI Translator Bob package, real HTTP and SSE, native pluginValidate')
    server.shutdown()
    print('PASS original Pot Lingva template against real HTTP; Bob CommonJS require/JSON, HTTP, config, private file/bytes, CryptoJS, callback result')
