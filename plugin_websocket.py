"""Per-invocation WebSocket connections for plugins that declare network use."""
import asyncio
import base64
from urllib.parse import quote,urlsplit,urlunsplit
import websockets
from websockets.exceptions import ConnectionClosed,WebSocketException

class Connect(websockets.connect):
    def process_redirect(self,exc):
        # Application authentication headers belong to the configured endpoint.
        return exc

class Sockets:
    def __init__(self):
        self.items={}
        self.counter=0

    async def call(self,msg):
        op=msg['op']
        if op=='open':
            if len(self.items)>=4:raise ValueError('同时打开的 WebSocket 过多')
            parsed=urlsplit(msg['url'])
            if parsed.scheme not in ('ws','wss') or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError('需要有效的 WebSocket 地址')
            from translate import prefs
            cfg=prefs();proxy=True
            if cfg.get('proxy_mode')=='direct':proxy=None
            elif cfg.get('proxy_mode')=='manual':
                p=urlsplit(cfg.get('proxy_url',''))
                if p.scheme not in ('http','https') or not p.hostname:raise ValueError('代理地址无效')
                origin=p.netloc
                if cfg.get('proxy_auth'):
                    origin=quote(cfg.get('proxy_user',''),safe='')+':'+quote(cfg.get('proxy_password',''),safe='')+'@'+origin
                proxy=urlunsplit((p.scheme,origin,'','',''))
            headers={k:v for k,v in msg.get('headers',{}).items()
                     if k.lower() not in ('host','connection','upgrade','proxy-authorization') and not k.lower().startswith('sec-websocket-')}
            sock=await Connect(msg['url'],additional_headers=headers,subprotocols=msg.get('protocols') or None,
                          proxy=proxy,max_size=1024**2,open_timeout=8,close_timeout=1)
            self.counter+=1
            self.items[self.counter]=dict(sock=sock,read=asyncio.create_task(sock.recv()),sent=0,received=0)
            return {'id':self.counter,'protocol':sock.subprotocol or ''}
        entry=self.items[msg['id']];sock=entry['sock']
        if op=='send':
            value=base64.b64decode(msg['data'],validate=True) if msg.get('binary') else msg['data']
            n=len(value.encode()) if isinstance(value,str) else len(value)
            entry['sent']+=n
            if n>1024**2 or entry['sent']>64*1024**2:raise ValueError('WebSocket 发送数据超限')
            await sock.send(value);return True
        if op=='poll':
            task=entry['read']
            if not task.done():return None
            try:value=task.result()
            except ConnectionClosed:
                del self.items[msg['id']]
                return {'kind':'close','code':sock.close_code or 1006,'reason':sock.close_reason or ''}
            n=len(value.encode()) if isinstance(value,str) else len(value)
            entry['received']+=n
            if entry['received']>64*1024**2:raise ValueError('WebSocket 接收数据超限')
            entry['read']=asyncio.create_task(sock.recv())
            return {'kind':'message','binary':isinstance(value,bytes),'data':base64.b64encode(value).decode() if isinstance(value,bytes) else value}
        if op=='close':
            await sock.close(msg.get('code',1000),msg.get('reason',''));return True
        raise ValueError('未知的 WebSocket 操作')

    async def close(self):
        for item in self.items.values():
            task=item['read'];task.cancel()
            await asyncio.gather(task,return_exceptions=True)
            await item['sock'].close()
