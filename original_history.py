"""Transfer the history portion of an original configuration archive."""
from contextlib import closing
from datetime import datetime,timezone
import io
from pathlib import PurePosixPath
import sqlite3
import uuid
from PIL import Image
from records import KINDS,RecordStore

SCHEMA="""CREATE TABLE history_entries (id TEXT PRIMARY KEY NOT NULL,type TEXT NOT NULL,
source_text TEXT NOT NULL DEFAULT '',result_text TEXT NOT NULL DEFAULT '',
source_language TEXT NOT NULL DEFAULT '',target_language TEXT NOT NULL DEFAULT '',
image_file TEXT NOT NULL DEFAULT '',metadata TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL);
CREATE INDEX history_entries_created_at ON history_entries(created_at DESC);"""

def read(archive):
    data={'rows':[],'options':[],'images':{},'retention':None,'portable':True,'originalMeta':{}}
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(archive.read('history/history.sqlite3'))
        db.execute('pragma trusted_schema=off')
        db.execute('pragma query_only=on')
        if not any(r[1:3]==('history_entries','table') for r in db.execute('pragma table_list')):
            raise ValueError('原版历史表无效')
        for kind,src,dst,filename,stamp,ident,source_lang,target_lang,metadata in db.execute('select type,source_text,result_text,image_file,created_at,id,source_language,target_language,metadata from history_entries order by created_at,rowid'):
            if kind not in KINDS or not all(isinstance(v,str) for v in (src,dst,filename)) or not isinstance(stamp,int):
                raise ValueError('原版历史记录字段无效')
            when=datetime.fromtimestamp(stamp/1000,timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
            if filename:
                leaf=PurePosixPath(filename).name
                if filename not in (leaf,'history/images/'+leaf) or not leaf.endswith('.png') or chr(92) in leaf:
                    raise ValueError('原版历史图片路径无效')
                image=archive.read('history/images/'+leaf)
                with Image.open(io.BytesIO(image)) as info:
                    if info.format!='PNG':raise ValueError('原版历史图片格式无效')
                    info.verify()
                data['images'][len(data['rows'])]=image
            data['originalMeta'][len(data['rows'])]=[ident,source_lang,target_lang,metadata,stamp]
            data['rows'].append((0,kind,src,dst,when))
    return data

def write(archive,folder):
    archive.writestr('history/','');archive.writestr('history/images/','')
    store=RecordStore(folder)
    with store.connection() as source,closing(sqlite3.connect(':memory:')) as db:
        db.executescript(SCHEMA)
        for idx,kind,src,dst,when,image in source.execute("""select id,kind,source,result,time,png from entries
                left join images on images.entry_id=entries.id where vocabulary=0 order by id"""):
            stamp=int(datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp()*1000)
            original=source.execute('select original_id,source_language,target_language,metadata,created_at from original_history_meta where entry_id=?',(idx,)).fetchone()
            ident,sl,tl,metadata,stamp=original or (str(uuid.uuid4()),'','','',stamp)
            filename=ident+'.png' if image else ''
            if image:archive.writestr('history/images/'+filename,image)
            db.execute("insert into history_entries(id,type,source_text,result_text,image_file,created_at,source_language,target_language,metadata) values(?,?,?,?,?,?,?,?,?)",
                       (ident,kind,src,dst,filename,stamp,sl,tl,metadata))
        db.commit();archive.writestr('history/history.sqlite3',db.serialize())
