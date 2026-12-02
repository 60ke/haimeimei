"""Resume large immutable model files, verifying HTTP ranges before appending."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import time
import urllib.request
from network import opener

CHUNK=8*1024*1024

def download(item,partial):
    size=item['size']
    offset=partial.stat().st_size if partial.exists() else 0
    if offset>size:
        partial.unlink();offset=0
    def fetch(start):
        end=min(start+CHUNK,size)-1
        for attempt in range(5):
            url=item['url']+f'?download=true&range={start}&attempt={time.time_ns()}'
            req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'})
            try:
                with opener().open(req,timeout=60) as response:
                    if response.status==206:
                        if response.headers.get('Content-Range')!=f'bytes {start}-{end}/{size}':
                            raise OSError('服务器返回了错误的字节范围')
                    elif response.status!=200 or start or end+1!=size:
                        raise OSError('服务器未接受分段下载')
                    data=response.read(end-start+2)
                    if len(data)!=end-start+1:raise OSError('分片提前结束')
                    return data
            except (HTTPException,OSError):
                if attempt==4:raise
                time.sleep(min(4,attempt+1))
    with partial.open('ab') as output,ThreadPoolExecutor(max_workers=4) as pool:
        for batch in range(offset,size,CHUNK*4):
            starts=range(batch,min(size,batch+CHUNK*4),CHUNK)
            for data in pool.map(fetch,starts):output.write(data)
