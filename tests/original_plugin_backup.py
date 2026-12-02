"""Round-trip three inert packages from the original application's public export dialog."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
from zipfile import ZipFile,ZipInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from original_plugin_backup import read_plugins,write_plugins,package_key
from plugins_ui import PluginCatalog

original=Path(__file__).resolve().parents[1]/'evidence/original-plugin-backup.zip'
def contents(z):
    return {name:z.read(name) for name in z.namelist() if name.startswith('plugins/') and not name.endswith('/')}

with tempfile.TemporaryDirectory() as d,ZipFile(original) as reference:
    root=Path(d)
    rows=read_plugins(reference)
    assert {r[0] for r in rows}=={'example.backup.native','example.backup.bob','plugin.com.pot.fixture'}
    catalog=PluginCatalog(root)
    with closing(sqlite3.connect(catalog.path)) as db,db:db.executemany('INSERT INTO packages VALUES(?,?,?,?)',rows)
    result=root/'out.zip'
    with ZipFile(result,'w') as z:write_plugins(z,root)
    with ZipFile(result) as z:
        assert contents(z)==contents(reference)
        resultrows=read_plugins(z)
        for ident,m,digest,body in resultrows:
            assert sha256(body).hexdigest()==digest
            with ZipFile(BytesIO(body)) as bundle:
                assert bundle.read('docs/marker.txt')==b'only a text resource'
                assert bundle.read('main.js').startswith(b'// inert')
    def rejected(write):
        stream=BytesIO()
        with ZipFile(stream,'w') as z:write(z)
        try:
            with ZipFile(stream) as z:read_plugins(z)
        except ValueError:return
        raise AssertionError('unexpected archive accepted')
    rejected(lambda z:None)
    with ZipFile(root/'empty.zip','w') as z:write_plugins(z,root/'empty')
    with ZipFile(root/'empty.zip') as z:assert read_plugins(z)==[]
    key=package_key('example.backup.native');base='plugins/'+key+'/'
    rejected(lambda z:z.writestr(base+'../escape',b''))
    def symlink(z):
        entry=ZipInfo(base+'linked');entry.create_system=3;entry.external_attr=(stat.S_IFLNK|0o777)<<16
        z.writestr(entry,b'/etc/hosts')
    rejected(symlink)
    def wrongid(z):
        for n,b in contents(reference).items():
            if n.startswith(base):z.writestr(n.replace(key,'0'*64),b)
    rejected(wrongid)
    assert catalog.list() and not (root/'empty').exists()
    print('PASS original 1.3.11 backup: native, Bob, Pot archive members and bytes intact; explicit empty backup; unsafe link/path and mismatched key rejected')
