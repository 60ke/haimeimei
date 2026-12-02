"""Exercise an actual HTTP proxy challenge using disposable loopback credentials."""
import base64
import sys
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from network import opener

class Proxy(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Proxy-Authorization') != 'Basic '+base64.b64encode(b'fixture:test').decode():
            self.send_response(407)
            self.send_header('Proxy-Authenticate','Basic realm="test"')
            self.end_headers()
            return
        assert self.path=='http://manggo-fixture.invalid/request'
        self.send_response(200);self.end_headers();self.wfile.write(b'OK')

    def log_message(self,*_):
        pass

with HTTPServer(('127.0.0.1',0),Proxy) as server:
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        cfg={'proxy_mode':'manual','proxy_url':f'http://127.0.0.1:{server.server_port}',
             'proxy_auth':True,'proxy_user':'fixture','proxy_password':'test'}
        with opener(config=cfg).open('http://manggo-fixture.invalid/request',timeout=3) as response:
            assert response.read()==b'OK'
    finally:
        server.shutdown();thread.join()
print('PASS HTTP proxy and authentication')
