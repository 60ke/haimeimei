"""Bounded local diagnostics in the user's volatile runtime directory."""
import hashlib
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

def database(root):
    directory=Path(os.environ.get('XDG_RUNTIME_DIR',tempfile.gettempdir()))/('manggo-replica-'+str(os.getuid()))
    directory.mkdir(exist_ok=True,mode=0o700)
    return directory/(hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()+'.db')

def write(root,plugin,level,message,secrets=()):
    for secret in secrets:
        if isinstance(secret,str) and secret:message=message.replace(secret,'***')
    with closing(sqlite3.connect(database(root),timeout=1)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS logs(plugin TEXT,level TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,message TEXT)')
        db.execute('INSERT INTO logs(plugin,level,message) VALUES(?,?,?)',(plugin,level,message[:1000]))
        db.execute('DELETE FROM logs WHERE plugin=? AND rowid NOT IN (SELECT rowid FROM logs WHERE plugin=? ORDER BY rowid DESC LIMIT 80)',(plugin,plugin))

def history(root,plugin):
    path=database(root)
    if not path.exists():return []
    with closing(sqlite3.connect(path)) as db:
        return [' '.join(row) for row in db.execute('SELECT stamp,level,message FROM logs WHERE plugin=? ORDER BY rowid DESC',(plugin,))]
