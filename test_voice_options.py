import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch,Mock
import voice_options as v

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert self.path=='/v1/chat/completions' and body['messages'][1]['content']=='test transcript'
        assert self.headers['Authorization']=='Bearer synthetic'
        result=json.dumps({'choices':[{'message':{'content':'Hello world.'}}]}).encode()
        self.send_response(200);self.end_headers();self.wfile.write(result)
    def log_message(self,*args):pass

server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
thread=Thread(target=server.serve_forever,daemon=True);thread.start()
try:
    cfg={'voice_endpoint':f'http://127.0.0.1:{server.server_port}/v1','voice_polish':True,
        'voice_model':'test','voice_api_key':'synthetic','voice_translate':True}
    result=v.process_text('test transcript',cfg)
    assert '世界' in result,result
    assert v.deliver(result,cfg,None)==result
    cfg['voice_output']='paste';node=Mock();target=('id',node,0,0)
    node.get_n_selections.return_value=0;node.insert_text.return_value=True
    with patch.object(v,'capture_target',return_value=target):
        assert v.deliver(result,cfg,target) is None
        node.insert_text.assert_called_once_with(0,result,len(result))
    with patch.object(v,'capture_target',return_value=None),patch.object(v.translate,'copy') as copy:
        assert result in v.deliver(result,cfg,target);copy.assert_called_once_with(result)
    print('PASS synthetic polish HTTP, real local translation, focus guard branches')
finally:
    server.shutdown();server.server_close()
