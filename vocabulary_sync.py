"""Append-only vocabulary revisions. Independent devices never overwrite a shared manifest."""
import argparse
import fcntl
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from uuid import uuid4

from backup_tools import atomic_write
from records import RecordStore
from translate import CONFIG

PROVIDERS = {'gist':'GitHub Gist', 'drive':'Google Drive', 'onedrive':'Microsoft OneDrive',
             'webdav':'WebDAV', 's3':'S3 兼容存储'}
VERSION = re.compile(r'vocab-(\d{12})-[0-9a-f]{32}\.json')
SETTINGS = CONFIG/'vocabulary-sync.json'


def connections():
    return json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}


def remember(kind, target):
    cfg = connections()
    if target:
        cfg[kind] = target
    else:
        cfg.pop(kind, None)
    atomic_write(SETTINGS, json.dumps(cfg).encode())


def run(tool, args, data=None):
    path = shutil.which(tool)
    if path is None:
        paths=(Path.home()/'.local/bin'/tool,Path('/home/linuxbrew/.linuxbrew/bin')/tool)
        path=next((str(p) for p in paths if p.is_file()),None)
    if path is None:raise ValueError(f'未安装 {tool}')
    result = subprocess.run([path,*args],input=data,capture_output=True,text=True,timeout=100)
    if result.returncode:
        raise ValueError(result.stderr.strip()[-700:] or '远端操作失败')
    return result.stdout


def remotes(kind):
    lines = run('rclone',['listremotes','--long']).splitlines()
    return [parts[0][:-1] for line in lines if len(parts:=line.rsplit(None,1))==2 and parts[1]==kind]


class Remote:
    def __init__(self, kind, target):
        self.kind=kind
        self.target=target
        if kind=='gist':
            if not re.fullmatch(r'[0-9a-fA-F]{20,64}',target):
                raise ValueError('请输入 Gist ID')
            self.api='gists/'+target
        else:
            name,sep,folder=target.partition(':')
            if not sep or not name or name.startswith('-') or name not in remotes(kind):
                raise ValueError('请选择此类型的 rclone 连接')
            if kind=='s3' and not folder.strip('/'):
                raise ValueError('请在冒号后填写 S3 桶名，可附加子目录')
            if '..' in folder.split('/'):
                raise ValueError('远端目录无效')
            self.folder=name+':'+('/'.join(x for x in (folder.strip('/'),'hanmeimei-vocabulary') if x))

    def versions(self):
        if self.kind=='gist':
            gist=json.loads(run('gh',['api',self.api]))
            if gist['public']:
                raise ValueError('请选择私密 Gist')
            if gist.get('truncated'):
                raise ValueError('GitHub 返回了不完整的版本列表，无法安全同步')
            self.files=gist['files']
            names=self.files
        else:
            run('rclone',['mkdir',self.folder])
            names=run('rclone',['lsf','--files-only','--max-depth','1',self.folder]).splitlines()
        return sorted(n for n in names if VERSION.fullmatch(n))

    def read(self,name):
        if not VERSION.fullmatch(name):
            raise ValueError('版本编号无效')
        if self.kind=='gist':
            item=self.files[name]
            if not item.get('truncated') and isinstance(item.get('content'),str):
                return json.loads(item['content'])
            from urllib.parse import urlsplit
            from network import opener
            url=urlsplit(item['raw_url'])
            if url.scheme!='https' or url.hostname!='gist.githubusercontent.com':
                raise ValueError('GitHub 返回的文件地址无效')
            with opener().open(url.geturl(),timeout=45) as response:
                return json.load(response)
        return json.loads(run('rclone',['cat',self.folder+'/'+name]))

    def write(self,name,body):
        content=json.dumps(body,ensure_ascii=False)
        if self.kind=='gist':
            run('gh',['api','-X','PATCH',self.api,'--input','-'],
                json.dumps({'files':{name:{'content':content}}}))
        else:
            run('rclone',['rcat',self.folder+'/'+name],content)


def words(db):
    return set(db.execute('SELECT source,result FROM entries WHERE vocabulary=1'))


def pairs(values):
    if not isinstance(values,list) or any(not isinstance(p,list) or len(p)!=2 or
            not all(isinstance(s,str) for s in p) for p in values):
        raise ValueError('远端生词格式无效')
    return set(map(tuple,values))


def revision(remote, names, cutoff=None):
    state=set()
    for name in names:
        doc=remote.read(name)
        if doc.get('format')!=1:
            raise ValueError('无法识别的生词库版本')
        state.difference_update(pairs(doc['remove']))
        state.update(pairs(doc['add']))
        if name==cutoff:
            break
    return state


def sync(store, remote, scope, restore=None):
    # Persist the baseline in the same transaction as vocabulary edits. Remote
    # operations run outside the transaction so users can keep adding words.
    with (store.path.parent/'vocabulary-sync.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        names=remote.versions()
        if restore and restore not in names:
            raise ValueError('该版本不存在')
        with store.connection() as db:
            db.execute('CREATE TABLE IF NOT EXISTS vocabulary_sync(scope TEXT PRIMARY KEY, baseline TEXT NOT NULL)')
            row=db.execute('SELECT baseline FROM vocabulary_sync WHERE scope=?',(scope,)).fetchone()
            base=pairs(json.loads(row[0])) if row else set()
            before=words(db)
        cloud=revision(remote,names)
        desired=revision(remote,names,restore) if restore else (cloud | (before-base))-(base-before)
        add,remove=desired-cloud,cloud-desired
        if add or remove or not names:
            clock=int(names[-1].split('-')[1])+1 if names else 1
            name=f'vocab-{clock:012d}-{uuid4().hex}.json'
            remote.write(name,dict(format=1,at=datetime.now(timezone.utc).isoformat(),
                                   add=sorted(add),remove=sorted(remove)))
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            now=words(db)
            merged=(desired | (now-before))-(before-now)
            db.executemany('DELETE FROM entries WHERE vocabulary=1 AND source=? AND result=?',now-merged)
            db.executemany("INSERT INTO entries(vocabulary,kind,source,result) VALUES(1,'input-translation',?,?)",merged-now)
            db.execute('INSERT OR REPLACE INTO vocabulary_sync VALUES(?,?)',(scope,json.dumps(sorted(desired))))
        return f'已同步 {len(merged)} 条生词'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['create','connect','sync','history','restore'])
    parser.add_argument('kind',choices=PROVIDERS)
    parser.add_argument('value',nargs='?',default='')
    a=parser.parse_args()
    if a.action=='create':
        if a.kind!='gist':raise ValueError('请选择 GitHub Gist')
        body={'public':False,'description':'韩梅梅生词库','files':{'README.txt':{'content':'韩梅梅生词库同步版本'}}}
        gist=json.loads(run('gh',['api','-X','POST','gists','--input','-'],json.dumps(body)))
        if gist['public']:raise ValueError('未能创建私密 Gist')
        remember('gist',gist['id'])
        print('已创建并连接私密 Gist')
        return
    target=a.value if a.action=='connect' else connections()[a.kind]
    remote=Remote(a.kind,target)
    if a.action=='connect':
        remote.versions()
        remember(a.kind,target)
        print('已连接')
    elif a.action=='history':
        versions=remote.versions()
        print(json.dumps([[v,remote.read(v)['at']] for v in reversed(versions)]))
    else:
        print(sync(RecordStore(),remote,a.kind+':'+target,a.value if a.action=='restore' else None))


if __name__=='__main__':
    try:main()
    except Exception as error:
        print(str(error),file=sys.stderr)
        sys.exit(1)
