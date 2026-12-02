"""Bounded line-framed RPC between the isolated plugin process and the desktop."""
import asyncio
import base64
import json
from pathlib import PurePosixPath
import sqlite3
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request

from network import opener

FRAME = 32 * 1024 * 1024
CONTENT = 16 * 1024 * 1024

def origin(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username is not None or p.password is not None:
        raise ValueError('插件网络请求仅支持 HTTP(S) 地址')
    return p.scheme, p.hostname, p.port or (443 if p.scheme == 'https' else 80)

class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = origin(newurl)
        request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if request is not None and origin(req.full_url) != target:
            for name in list(request.headers):
                if name.lower() not in ('accept','accept-language','content-type','user-agent'):
                    request.remove_header(name)
        return request

def fetch(call):
    url = call['url']
    origin(url)
    method = call.get('method','GET').upper()
    if method not in ('GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS'):
        raise ValueError('不支持的 HTTP 方法')
    body = call.get('body')
    headers = call.get('headers', {})
    if not isinstance(headers,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in headers.items()):
        raise ValueError('请求头格式无效')
    headers = {k:v for k,v in headers.items() if k.lower() not in ('host','connection','transfer-encoding','content-length','proxy-authorization')}
    data = base64.b64decode(body,validate=True) if body is not None else None
    if data and len(data)>CONTENT:raise ValueError('插件请求内容超过 16 MiB')
    request = Request(url,data=data,method=method,headers=headers)
    try:
        response = opener(Redirects()).open(request,timeout=20)
    except HTTPError as exc:
        response = exc
    return response

async def exchange(command,initial,network,storage,precheck,on_progress=None,logger=None):
    from plugin_websocket import Sockets,WebSocketException
    sockets=Sockets()
    streams={}
    next_id=0
    proc = await asyncio.create_subprocess_exec(*command,stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,limit=FRAME)
    async def write(obj):
        data=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
        if len(data)>FRAME:raise ValueError('插件消息超过大小限制')
        proc.stdin.write(data+b'\n');await proc.stdin.drain()
    async def loop():
        await write(initial)
        nonlocal next_id
        for _ in range(32768):
            line=await proc.stdout.readline()
            if not line:
                raise RuntimeError('插件工作进程提前结束')
            message=json.loads(line)
            kind=message.get('kind')
            if kind=='result':return message['value']
            if kind=='log':
                if logger:logger(str(message.get('level','info'))[:10],str(message.get('message',''))[:1000])
                continue
            if kind=='progress':
                if on_progress:on_progress(message.get('value'))
                continue
            if kind=='error':raise RuntimeError(str(message.get('message','插件执行失败'))[:1000])
            try:
                if kind=='fetch':
                    if precheck or not network:raise PermissionError('清单未授权此次网络请求')
                    if len(streams)>=8:raise ValueError('同时读取的网络响应过多')
                    response=await asyncio.to_thread(fetch,message)
                    next_id+=1
                    streams[next_id]=(response,0)
                    value={'id':next_id,'status':response.status,'statusText':response.reason,'url':response.geturl(),
                           'headers':dict(response.headers.items())}
                elif kind=='readResponse':
                    key=message['id'];response,size=streams[key]
                    read=getattr(response,'read1',response.read)
                    chunk=await asyncio.to_thread(read,65536)
                    size+=len(chunk)
                    if size>CONTENT:
                        response.close();del streams[key];raise ValueError('响应内容超过 16 MiB')
                    value=base64.b64encode(chunk).decode()
                    if chunk:streams[key]=(response,size)
                    else:response.close();del streams[key]
                elif kind=='closeResponse':
                    response,_=streams.pop(message['id']);response.close();value=True
                elif kind=='read':
                    value=base64.b64encode(storage.read(message['path'])).decode()
                elif kind=='fs':
                    value=storage.file_op(message)
                elif kind=='write':
                    value=storage.write(message['path'],base64.b64decode(message['body'],validate=True))
                elif kind=='websocket':
                    if precheck or not network:raise PermissionError('清单未授权此次网络请求')
                    value=await sockets.call(message)
                elif kind=='sqlite':
                    value=storage.sql(message)
                else:raise ValueError('不支持的宿主调用')
                reply={'value':value}
            except (OSError,ValueError,KeyError,sqlite3.Error,WebSocketException) as exc:
                reply={'error':str(exc)[:600]}
            await write(reply)
        raise RuntimeError('插件调用次数超限')
    try:
        async with asyncio.timeout(2 if precheck else 65):
            return await loop()
    except TimeoutError as exc:raise RuntimeError('插件运行超时') from exc
    finally:
        if proc.returncode is None:
            try:proc.kill()
            except ProcessLookupError:pass
        for response,_ in streams.values():response.close()
        await sockets.close()
        await proc.communicate()
