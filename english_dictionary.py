"""Install a pinned ECDICT dataset on demand and look up words entirely offline."""
import csv
import hashlib
import heapq
import re
import shutil
import zipfile
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

URL = 'https://raw.githubusercontent.com/skywind3000/ECDICT/39cfb9672c0906b63569e0453c2e6abfb9ab182a/ecdict.csv'
SIZE = 66009548
DIGEST = 'd1ecbdf9ee2b920afb6f430ca6b6bb9f559588cf0dff86e04bd255f9390843cc'


def database():
    home = Path(os.getenv('XDG_DATA_HOME') or Path.home()/'.local/share')
    return home/'manggo-replica/dictionaries/ecdict.sqlite3'


EXTENDED_URL = 'https://github.com/skywind3000/ECDICT/releases/download/1.0.28/ecdict-sqlite-28.zip'
EXTENDED_SIZE = 216765132
EXTENDED_DIGEST = 'ea01f76a3b3351021ce47077e89234465cc9441c8793054495320d06c0c3f3f6'


def extended_database():
    return database().with_name('ecdict-28.sqlite3')


def download(source, url, size, checksum):
    from network import opener
    digest = hashlib.sha256()
    received = 0
    with opener().open(url,timeout=45) as response, source.open('wb') as output:
        while chunk := response.read(512*1024):
            received += len(chunk)
            if received > size:
                raise ValueError('词库文件超过预期大小')
            digest.update(chunk)
            output.write(chunk)
            print(f'正在下载 {received*100//size}%',flush=True)
    if received != size or digest.hexdigest() != checksum:
        raise ValueError('词库下载不完整或校验失败')


def install_extended():
    dest = extended_database()
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        archive = Path(folder)/'release.zip'
        index = Path(folder)/'dictionary.db'
        download(archive,EXTENDED_URL,EXTENDED_SIZE,EXTENDED_DIGEST)
        print('正在解压增强版词库',flush=True)
        with zipfile.ZipFile(archive) as bundle:
            members = [m for m in bundle.infolist() if m.filename.lower().endswith('.db')]
            if len(members)!=1:
                raise ValueError('增强版词库格式无效')
            with bundle.open(members[0]) as src, index.open('wb') as out:
                shutil.copyfileobj(src,out,1024*1024)
        with closing(sqlite3.connect(index.as_uri()+'?mode=ro',uri=True)) as db:
            db.execute('SELECT word,phonetic,translation,definition FROM stardict LIMIT 1').fetchone()
        os.replace(index,dest)


def install():
    dest = database()
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        source = Path(folder)/'words.csv'
        download(source,URL,SIZE,DIGEST)
        print('正在建立词条索引',flush=True)
        index = Path(folder)/'index.db'
        with closing(sqlite3.connect(index)) as db, source.open(encoding='utf-8',newline='') as handle:
            db.execute('CREATE TABLE entries(word TEXT PRIMARY KEY COLLATE NOCASE, phonetic TEXT, translation TEXT, definition TEXT) WITHOUT ROWID')
            rows = csv.DictReader(handle)
            db.executemany('INSERT OR IGNORE INTO entries VALUES(?,?,?,?)',
                           ((r['word'],r['phonetic'],r['translation'],r['definition']) for r in rows))
            db.commit()
        os.replace(index,dest)


def render(row):
    word,phonetic,translation,definition = row
    heading = word + ('  /'+phonetic.strip('/')+'/' if phonetic else '')
    return '\n\n'.join(x.replace(r'\n','\n') for x in (heading,translation,definition) if x)


def reverse_lookup(db, table, query):
    # Prefer a standalone dictionary sense, then common headwords with pronunciation.
    boundary = re.compile(r'(?:^|[\s.,;，；、：:])' + re.escape(query) + r'(?=$|[\s.,;，；、。])')
    freq = 'frq' if table == 'stardict' else '0'
    rows = db.execute(f'SELECT word,phonetic,translation,{freq} FROM {table} WHERE instr(translation,?)>0',(query,))
    def rank(row):
        word,phonetic,translation,frq = row
        sense = translation.replace(r'\n','\n')
        return (not bool(boundary.search(sense)),not word.isalpha(),not bool(phonetic),
                frq if frq and frq>0 else 10**8,sense.find(query),len(word),word)
    hits = heapq.nsmallest(10,rows,key=rank)
    return '\n\n'.join(render((word,ipa,meaning,None)) for word,ipa,meaning,_ in hits)


def lookup(text):
    query = text.strip()
    if not query:
        raise ValueError('请输入要查询的词')
    sources = [(path,table) for path,table in ((extended_database(),'stardict'),(database(),'entries')) if path.is_file()]
    if not sources:
        raise ValueError('请在设置 → 服务设置 → 翻译中点击“下载词库”')
    chinese = re.search(r'[\u3400-\u9fff]',query)
    for path,table in sources:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            row=db.execute(f'SELECT word,phonetic,translation,definition FROM {table} WHERE word=? COLLATE NOCASE',(query,)).fetchone()
            if row:
                return render(row)
            if chinese:
                result=reverse_lookup(db,table,query)
                if result:
                    return result
    raise ValueError('ECDICT 未找到匹配的词条或释义')


if __name__ == '__main__':
    try:
        if sys.argv[1:]==['--extended']:
            install_extended()
        else:
            install()
    except Exception as error:
        sys.exit(str(error))
