"""Exercise vendor pixel coordinates and confidence against a known 100x80 input."""
import csv,io,sys,json,os,subprocess,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from PIL import Image
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from service_regions import to_tsv

def main():
    pos={'left':10,'top':8,'width':30,'height':16}
    words={'words':'line','location':pos,'probability':{'average':.92}}
    points=[[10,8],[40,8],[40,24],[10,24]]
    fixtures={
        'tencent-ocr':{'Response':{'TextDetections':[{'DetectedText':'line','Polygon':[{'X':x,'Y':y} for x,y in points],'Confidence':92}]}},
        'baidu-ocr':{'words_result':[words]},
        'zhipu-ocr':{'data':{'words_result':[words]}},
        'volcengine-ocr':{'data':{'line_texts':['line'],'line_rects':[{'x':10,'y':8,'width':30,'height':16}],'line_probs':[.92]}},
        'glm-ocr':{'layout_details':[[{'content':'line','bbox_2d':[20,16,80,48]}]],'data_info':{'pages':[{'width':200,'height':160}]}},
        'deepseek-ocr':{'pages':[{'text':'<｜ref｜>text<｜/ref｜><｜box｜>[[100,100,400,300]]<｜/box｜>line'}]},
    }
    for kind,result in fixtures.items():
        rows=list(csv.DictReader(io.StringIO(to_tsv(kind,result,100,80)),delimiter='\t'))
        assert len(rows)==1
        assert [int(rows[0][k]) for k in ('left','top','width','height')]==[10,8,30,16],(kind,rows)
        assert rows[0]['text']=='line'
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            calls.append(self.path)
            self.send_response(200);self.end_headers();self.wfile.write(json.dumps(fixtures['tencent-ocr']).encode())
    with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        from services_ui import ServiceStore
        store=ServiceStore()
        store.put(dict(id='ocr',kind='tencent-ocr',model='demo-id',name='demo',token='fixture',endpoint=f'http://127.0.0.1:{srv.server_port}'))
        (store.dir/'settings.json').write_text(json.dumps({'ocr_engine':'service:ocr'}))
        picture=Path(tmp)/'sample.png';Image.new('RGB',(100,80),'white').save(picture)
        result=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'capture_tools.py'),'ocr',str(picture)],capture_output=True,text=True,check=True)
        assert json.loads(result.stdout)=={'text':'line','words':[[10,8,30,16,'line']]}
        assert len(calls)==1,calls
        srv.shutdown()
    print('PASS six vendor coordinate formats and capture worker returned text plus exact geometry from one signed HTTP request')
if __name__=='__main__':main()
