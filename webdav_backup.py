"""Opt-in WebDAV transfer for versioned Manggo Replica backups."""
import base64
import ipaddress
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from network import opener
import xml.etree.ElementTree as ET

from backup_tools import MAX_BYTES

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class WebDAV:
    def __init__(self,url,username="",password=""):
        base=urllib.parse.urlsplit(url.strip())
        local=base.hostname=="localhost"
        try:local=local or ipaddress.ip_address(base.hostname).is_loopback
        except ValueError:pass
        if (not base.hostname or base.username or base.password or base.query or base.fragment or
            (base.scheme!="https" and not (local and base.scheme=="http"))):
            raise ValueError("请输入 HTTPS WebDAV 目录地址，本机测试服务可用 HTTP。")
        self.base=url.strip().rstrip("/")+"/"
        self.authorization=("Basic "+base64.b64encode((username+":"+password).encode()).decode()
                            if username or password else None)
        self.opener=opener(NoRedirect())

    def request(self,method,url,data=None,headers=None):
        request=urllib.request.Request(url,method=method,data=data,headers=headers or {})
        if self.authorization:request.add_unredirected_header("Authorization",self.authorization)
        try:return self.opener.open(request,timeout=30)
        except urllib.error.HTTPError as exc:raise ValueError(f"WebDAV {method} 返回 HTTP {exc.code}") from None
        except urllib.error.URLError as exc:raise OSError(f"WebDAV 连接失败：{exc.reason}") from None

    def list(self):
        body=b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
        with self.request("PROPFIND",self.base,body,{"Depth":"1","Content-Type":"application/xml"}) as reply:
            xml=reply.read(4_194_305)
        if len(xml)>4_194_304:raise ValueError("WebDAV 目录超过大小限制")
        root=ET.fromstring(xml)
        if root.tag!="{DAV:}multistatus":raise ValueError("服务端未返回 WebDAV 目录")
        directory=urllib.parse.urlsplit(self.base)
        names=set()
        for entry in root.findall("{DAV:}response"):
            href=entry.findtext("{DAV:}href")
            if not href or entry.find(".//{DAV:}collection") is not None:continue
            url=urllib.parse.urlsplit(urllib.parse.urljoin(self.base,href))
            if url.scheme!=directory.scheme or url.netloc!=directory.netloc:continue
            path=urllib.parse.unquote(url.path)
            parent=urllib.parse.unquote(directory.path)
            if not path.startswith(parent):continue
            name=path[len(parent):]
            if self.valid_name(name):names.add(name)
        return sorted(names,reverse=True)

    @staticmethod
    def valid_name(name):
        return (isinstance(name,str) and name.endswith(".mgbak") and name not in (".","..")
            and not any(c in name for c in "/\\\r\n\0") and len(name)<=255)

    def remote(self,name):
        if not self.valid_name(name):raise ValueError("无效的远端备份文件名")
        return self.base+urllib.parse.quote(name,safe="")

    def upload(self,path):
        path=Path(path);size=path.stat().st_size
        if size>MAX_BYTES:raise ValueError("备份超过大小限制")
        with path.open("rb") as src,self.request("PUT",self.remote(path.name),src,
                {"Content-Type":"application/octet-stream","Content-Length":str(size),"If-None-Match":"*"}) as reply:
            if reply.status not in (200,201,204):raise OSError("上传失败")

    def download(self,name,directory):
        directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        with self.request("GET",self.remote(name)) as reply,tempfile.NamedTemporaryFile(dir=directory,delete=False) as fp:
            try:
                total=0
                while chunk:=reply.read(262144):
                    total+=len(chunk)
                    if total>MAX_BYTES:raise ValueError("备份超过大小限制")
                    fp.write(chunk)
                fp.flush();os.fsync(fp.fileno())
                return Path(fp.name)
            except BaseException:
                Path(fp.name).unlink(missing_ok=True);raise
