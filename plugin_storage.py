"""Virtual /package and /data paths. Each invocation owns its database handles."""
import base64
import hashlib
import json
import os
import stat
from pathlib import Path,PurePosixPath
import sqlite3
import time

MAX_FILE=16*1024**2

class Storage:
    def __init__(self,root,plugin,archive,read_only):
        self.root=Path(root)/'plugin-data'/hashlib.sha256(plugin.encode()).hexdigest()
        self.archive=archive
        self.read_only=read_only
        self.handles={}
        self.next=0

    def path(self,name,*,root=False):
        if not isinstance(name,str) or not name or '\0' in name or '\\' in name:
            raise ValueError('插件路径无效')
        p=PurePosixPath(name)
        if not p.is_absolute():p=PurePosixPath('/package')/p
        if '..' in p.parts or len(p.parts)<(2 if root else 3) or p.parts[1] not in ('package','data'):
            raise ValueError('插件路径超出私有目录')
        key='/'.join(p.parts[2:])
        if p.parts[1]=='data':
            directory=self.root/'files'
            if not (directory/key).resolve().is_relative_to(directory.resolve()):
                raise ValueError('私有文件位于插件目录之外')
        return p.parts[1],key

    def read(self,name):
        area,key=self.path(name)
        if area=='package':
            if self.archive.getinfo(key).file_size>MAX_FILE:raise ValueError('插件资源过大')
            return self.archive.read(key)
        p=self.root/'files'/key
        if p.stat().st_size>MAX_FILE:raise ValueError('插件文件过大')
        return p.read_bytes()

    def write(self,name,data):
        area,key=self.path(name)
        if self.read_only or area!='data':raise ValueError('当前路径或阶段只读')
        if len(data)>MAX_FILE:raise ValueError('写入文件过大')
        from backup_tools import atomic_write
        atomic_write(self.root/'files'/key,data)
        return len(data)

    def file_op(self,msg):
        op=msg['op']
        area,key=self.path(msg['path'],root=op in ('stat','list','mkdir','access'))
        p=self.root/'files'/key
        if area=='package':
            entries=self.archive.namelist()
            path_prefix=key.rstrip('/')+'/' if key else ''
            children={n[len(path_prefix):].split('/')[0] for n in entries if n.startswith(path_prefix) and n!=path_prefix}
            if op=='list':
                if not children:raise FileNotFoundError(key)
                return sorted(children)
            if op in ('stat','access'):
                if key not in entries and not children:raise FileNotFoundError(key)
                return {'dir':bool(children),'size':0 if children else self.archive.getinfo(key).file_size}
            raise ValueError('插件包为只读')
        if op in ('stat','access'):
            if not key:return {'dir':True,'size':0}
            st=p.stat();return {'dir':stat.S_ISDIR(st.st_mode),'size':st.st_size}
        if op=='list':
            if not key and not p.exists():return []
            return sorted(child.name for child in p.iterdir())
        if self.read_only:raise ValueError('预检阶段仅允许读取')
        if op=='mkdir':p.mkdir(mode=0o700,parents=bool(msg.get('recursive')),exist_ok=bool(msg.get('recursive')));return True
        if op=='append':
            old=self.read(msg['path']) if p.exists() else b''
            return self.write(msg['path'],old+base64.b64decode(msg['data'],validate=True))
        if op=='remove':
            if p.is_dir():
                if msg.get('recursive'):
                    import shutil
                    shutil.rmtree(p)
                else:p.rmdir()
            else:p.unlink(missing_ok=bool(msg.get('force')))
            return True
        if op=='chmod':
            p.chmod(int(msg['mode'])&(0o700 if p.is_dir() else 0o600));return True
        if op=='rename':
            target,target_key=self.path(msg['target'])
            if target!='data':raise ValueError('目标为只读')
            p.rename(self.root/'files'/target_key);return True
        raise ValueError('未知的文件操作')

    def open(self,name,mode):
        if len(self.handles)>=8:raise ValueError('同时打开的插件数据库过多')
        area,key=self.path(name)
        write=mode=='readWrite'
        if mode not in ('readOnly','readWrite') or (write and self.read_only):raise ValueError('不允许的数据库模式')
        if area=='package' and not write:
            db=sqlite3.connect(':memory:',isolation_level=None)
            try:db.deserialize(self.read(name))
            except Exception:db.close();raise
        else:
            location=self.root/'files'/key
            if write:
                location.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                if area=='package' and not location.exists():
                    # Never replace a concurrently initialized private copy.
                    import tempfile
                    data=self.read(name)
                    with tempfile.NamedTemporaryFile(dir=location.parent) as tmp:
                        tmp.write(data);tmp.flush()
                        try:os.link(tmp.name,location)
                        except FileExistsError:pass
            db=sqlite3.connect(location.absolute().as_uri()+('?mode=rwc' if write else '?mode=ro'),
                               uri=True,isolation_level=None,timeout=3)
        try:
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA temp_store=MEMORY')
            db.execute('PRAGMA max_page_count=32768')
            if not write:db.execute('PRAGMA query_only=ON')
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,8*1024**2)
            db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH,256*1024)
            flags=(sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH,sqlite3.SQLITE_PRAGMA,
                   sqlite3.SQLITE_CREATE_VTABLE,sqlite3.SQLITE_DROP_VTABLE)
            def allowed(op,arg1,arg2,db_name,caller):
                if op in flags or (op==sqlite3.SQLITE_FUNCTION and str(arg2).lower()=='load_extension'):
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            db.set_authorizer(allowed)
            self.next+=1;self.handles[self.next]=(db,write)
            return self.next
        except Exception:db.close();raise

    def sql(self,request):
        action=request['op']
        if action=='open':return self.open(request['path'],request.get('mode','readOnly'))
        idx=request['id'];db,write=self.handles[idx]
        if action=='close':
            db.close();del self.handles[idx];return True
        if action=='execute' and not write:raise ValueError('只读插件数据库')
        args=request.get('args',[])
        if not isinstance(args,list) or len(args)>256 or len(json.dumps(args))>2*1024**2:raise ValueError('SQL 参数超出限制')
        params=[base64.b64decode(v['$blob'],validate=True) if isinstance(v,dict) else v for v in args]
        deadline=time.monotonic()+2
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),5000)
        cur=db.execute(request['statement'],params)
        if action=='execute':return {'changes':max(0,cur.rowcount),'lastInsertRowid':cur.lastrowid}
        if action!='query':raise ValueError('未知的 SQL 操作')
        result=[];size=0
        for row in cur:
            record={k:({'$blob':base64.b64encode(v).decode()} if isinstance(v,bytes) else v) for k,v in dict(row).items()}
            size+=len(json.dumps(record))
            if len(result)>=10000 or size>8*1024**2:raise ValueError('查询结果过多，请分页')
            result.append(record)
        return result

    def close(self):
        for db,_ in self.handles.values():db.close()
