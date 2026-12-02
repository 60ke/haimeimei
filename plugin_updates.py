"""Resolve manifest-directed package updates over HTTPS and verify package identity."""
import hashlib
import json
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler
from packaging.version import Version,InvalidVersion
from network import opener

def https(url):
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password:
        raise ValueError('插件更新只接受 HTTPS 地址')
    return url

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        https(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download(url,limit):
    with opener(Redirect()).open(https(url),timeout=15) as response:
        data=response.read(limit+1)
    if len(data)>limit:raise ValueError('插件更新超过大小限制')
    return data

def check(manifest):
    from plugins_ui import check_requirements
    url=manifest.get('updateUrl')
    if not url:return None
    listing=json.loads(download(url,1024**2))
    if listing.get('id',listing.get('identifier'))!=manifest['id']:raise ValueError('更新清单标识不匹配')
    current=Version(manifest['version']);candidates=[]
    for item in listing['versions']:
        try:
            version=Version(item['version'])
            check_requirements(item.get('requires',{}))
        except (ValueError,TypeError,InvalidVersion):continue
        if version>current and re.fullmatch('[0-9a-fA-F]{64}',item.get('sha256','')):
            https(item['url']);candidates.append((version,{**item,'notes':item.get('notes',item.get('desc',''))}))
    return max(candidates,key=lambda v:v[0])[1] if candidates else None

def install(catalog,manifest,update):
    from plugins_ui import inspect_package,MAX_SIZE
    import sqlite3
    from contextlib import closing
    before_digest=manifest['digest']
    data=download(update['url'],MAX_SIZE)
    digest=hashlib.sha256(data).hexdigest()
    if digest!=update['sha256'].lower():raise ValueError('更新文件校验失败')
    m=inspect_package(data,'.bobplugin' if manifest.get('_packageDialect')=='bob' else '.mplugin')
    if m['id']!=manifest['id'] or m['version']!=update['version']:raise ValueError('插件标识或版本不匹配')
    with closing(sqlite3.connect(catalog.path)) as db,db:
        count=db.execute('UPDATE packages SET bundle=?,digest=?,manifest=? WHERE id=? AND digest=?',
                         (data,digest,json.dumps(m),m['id'],before_digest)).rowcount
        if not count:raise ValueError('插件已变更，请重新检查更新')

if __name__=='__main__':
    import sys
    from plugins_ui import PluginCatalog
    try:
        r=json.load(sys.stdin);catalog=PluginCatalog(r['directory'])
        manifest=catalog.metadata(r['id'])
        if 'update' in r:
            if manifest['digest']!=r['digest']:raise ValueError('插件已变更，请重新检查更新')
            install(catalog,manifest,r['update'])
        else:print(json.dumps({'current':manifest['digest'],'update':check(manifest)}))
    except Exception as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
