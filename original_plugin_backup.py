"""Convert each original ZIP plugins/<package key>/ tree into an inert installed bundle."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import stat
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

from plugins_ui import inspect_package,MAX_SIZE

def package_key(ident):
    return sha256(ident.strip().encode('utf-8')).hexdigest()

def member_name(info):
    name=info.filename.removesuffix('/')
    parts=name.split('/')
    if ('\\' in name or any(p in ('','.','..') for p in parts)
            or any(':' in p or any(ord(c)<32 for c in p) for p in parts)):
        raise ValueError('插件备份包含不可移植的路径')
    kind=stat.S_IFMT(info.external_attr>>16)
    if kind and kind!=(stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
        raise ValueError('插件备份含有非常规文件')
    if info.flag_bits & 1:raise ValueError('不支持加密插件成员')
    return parts

def copy_member(source,destination,info,name):
    directory=info.is_dir()
    out=ZipInfo(name+('/' if directory else ''))
    mode=0o755 if directory or info.external_attr>>16&0o111 else 0o644
    out.create_system=3
    out.external_attr=((stat.S_IFDIR if directory else stat.S_IFREG)|mode)<<16
    if directory:out.external_attr|=0x10
    out.compress_type=ZIP_DEFLATED
    destination.writestr(out,b'' if directory else source.read(info))

def validate_tree(items):
    if len(items)>8192 or sum(info.file_size for info,_ in items)>MAX_SIZE:
        raise ValueError('插件备份超过大小限额')
    paths=set()
    files=set()
    parents=set()
    for info,name in items:
        # An explicit directory entry may follow its children. A file cannot be a parent.
        if name in paths or not info.is_dir() and name in parents:
            raise ValueError('插件包目录存在名称冲突')
        paths.add(name)
        segments=name.split('/')
        for n in range(1,len(segments)):
            parent='/'.join(segments[:n])
            if parent in files:raise ValueError('插件文件与目录冲突')
            parents.add(parent)
        if not info.is_dir():files.add(name)

def read_plugins(archive):
    groups=defaultdict(list)
    present=False
    for info in archive.infolist():
        if info.filename.split('/',1)[0]!='plugins':continue
        parts=member_name(info);present=True
        if len(parts)==1:
            if not info.is_dir():raise ValueError('插件目录无效')
            continue
        key=parts[1]
        if len(key)!=64 or any(c not in '0123456789abcdef' for c in key):
            raise ValueError('原版插件目录标识无效')
        if len(parts)==2:
            if not info.is_dir():raise ValueError('不支持的插件包结构')
            groups.setdefault(key,[])
        else:groups[key].append((info,'/'.join(parts[2:])))
    if not present:raise ValueError('备份清单已勾选插件，但缺少 plugins 目录')
    rows=[]
    for key,items in sorted(groups.items()):
        validate_tree(items)
        files={name:info for info,name in items if not info.is_dir()}
        if 'manggo.plugin.json' in files:suffix='.mplugin'
        elif 'info.json' in files:
            desc=json.loads(archive.read(files['info.json']))
            if not isinstance(desc,dict):raise ValueError('插件信息无效')
            suffix='.potext' if 'plugin_type' in desc else '.bobplugin'
        else:raise ValueError('备份中缺少插件清单')
        stream=BytesIO()
        with ZipFile(stream,'w') as package:
            for info,name in items:copy_member(archive,package,info,name)
        body=stream.getvalue()
        manifest=inspect_package(body,suffix)
        ident=manifest['id']
        if package_key(ident)!=key:raise ValueError('插件清单与备份目录标识不匹配')
        rows.append((ident,json.dumps(manifest,ensure_ascii=False),sha256(body).hexdigest(),body))
    return rows

def write_plugins(archive,data_dir):
    archive.writestr('plugins/',b'')
    db_path=Path(data_dir)/'plugins.sqlite3'
    if not db_path.is_file():return
    with closing(sqlite3.connect(db_path.absolute().as_uri()+'?mode=ro',uri=True)) as db:
        for ident,descriptor,digest,body in db.execute('SELECT id,manifest,digest,bundle FROM packages ORDER BY id'):
            dialect=json.loads(descriptor).get('_packageDialect')
            suffix={'bob':'.bobplugin','pot':'.potext'}.get(dialect,'.mplugin')
            if sha256(body).hexdigest()!=digest or inspect_package(body,suffix)['id']!=ident:
                raise ValueError('本地插件记录与安装包不一致')
            base='plugins/'+package_key(ident)+'/'
            archive.writestr(base,b'')
            with ZipFile(BytesIO(body)) as package:
                items=[(info,'/'.join(member_name(info))) for info in package.infolist()]
                validate_tree(items)
                for info,name in items:copy_member(package,archive,info,base+name)
