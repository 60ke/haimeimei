"""Run a native fixture twice to verify persistent plugin-private resources and SQLite calls."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import zipfile
from websockets.sync.server import serve
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from plugin_runtime import invoke_plugin
from plugins_ui import PluginCatalog

SCRIPT="""
import {readFile,writeFile} from 'node:fs/promises';
import {mkdirSync, readdirSync, renameSync, rmSync, existsSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
export async function probe(arg,src,dst,{utils,manggo}){
  if(arg==='ws'){
    return new Promise((resolve,reject)=>{
      const s=new WebSocket(utils.osType==='Linux'?thisUrl():'',{headers:{'X-Fixture':'yes'},protocols:['demo']});
      s.onopen=()=>s.send('verified');s.onmessage=e=>{s.close();resolve(s.protocol+':'+e.data)};
      s.onerror=e=>reject(Error(e.message));
    })
  }
  if(arg==='live'){let res=await fetch('https://example.com/');return (await res.text()).includes('Example Domain')?'verified':'unrecognized'}
  if(arg==='initialize'){
    await writeFile(join(utils.cacheDir,'word.txt'),'世界');
    const dir='/data/temp';
    mkdirSync(dir,{recursive:true});await Bun.write(dir+'/copy.txt',Bun.file('/data/word.txt'));
    renameSync(dir+'/copy.txt',dir+'/moved.txt');
    if(readdirSync(dir)[0]!=='moved.txt'||!existsSync(dir+'/moved.txt'))throw Error('scoped fs');
    const copied=Bun.file(dir+'/moved.txt',{type:'text/plain'});
    if(copied.name!=='moved.txt'||copied.size!==6||await copied.text()!=='世界'||!await copied.exists())throw Error('Bun.file');
    rmSync(dir,{recursive:true});
    const db=await manggo.sqlite.open('seed.db',{mode:'readWrite'});
    await db.execute('insert into words values (?,?)',['next',new Uint8Array([65,66])]);await db.close();
    return 'ok';
  }
  const seed=await manggo.sqlite.open('seed.db');
  const first=await seed.query('select word from words order by rowid');
  if(first.length!==1||first[0].word!=='seed')throw Error('seed changed');
  await seed.close();
  const db=await manggo.sqlite.open('/data/seed.db');
  const added=await db.query('select value from words where word=?',['next']);await db.close();
  return await readFile('/data/word.txt','utf8')+':'+Buffer.from(added[0].value).toString('utf8')+':'+createHash('sha256').update('a').digest('hex').slice(0,4);
}
export async function canShow(t,{utils}){
  try{await Bun.write('/data/word.txt','altered');return false}catch(_){return (await utils.readTextFile('/data/word.txt'))==='世界'}
}
"""
def run():
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(XDG_DATA_HOME=d+'/data',XDG_CONFIG_HOME=d+'/config')
        folder=Path(d)
        with sqlite3.connect(folder/'seed') as db:
            db.execute('create table words(word text,value blob)')
            db.execute('insert into words values (?,?)',('seed',b'old'))
        def echo(socket):
            assert socket.request.headers['X-Fixture']=='yes'
            socket.send(socket.recv())
        with serve(echo,'127.0.0.1',0,subprotocols=['demo']) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url='ws://127.0.0.1:'+str(server.socket.getsockname()[1]);entry=folder/'sample.mplugin'
            def install(ident):
                with zipfile.ZipFile(entry,'w') as pkg:
                    pkg.writestr('manggo.plugin.json',json.dumps({'id':ident,'name':'Local fixture','version':'1','manifestVersion':1,
                        'permissions':['network'],'runtime':{'kind':'moejs','api':'manggo.plugin.v1','main':'main.mjs'},
                        'services':[{'id':'run','entry':'probe','kind':'translation'},{'id':'action','entry':'probe','precheck':'canShow','kind':'action'}]}))
                    pkg.writestr('main.mjs',SCRIPT+'\nfunction thisUrl(){return '+json.dumps(url)+'}');pkg.write(folder/'seed','seed.db')
                PluginCatalog().install(entry)
            def invoke(ident,text):
                return invoke_plugin(ident,'run','translation',{'text':text,'from':'en','to':'zh-CN'})
            install('org.first');install('org.second')
            assert invoke('org.first','initialize')=='ok'
            assert invoke('org.first','fetch')=='世界:AB:ca97'
            try:invoke('org.second','fetch')
            except RuntimeError:pass
            else:raise AssertionError('private data crossed plugin boundaries')
            assert invoke_plugin('org.first','action','action',{'text':'sample'},phase='precheck') is True
            assert invoke('org.first','ws')=='demo:verified'
            if '--public' in sys.argv:assert invoke('org.first','live')=='verified'
            server.shutdown();thread.join()
    print('PASS private resource and SQLite persistence, SQLite seed isolation, bound binary, precheck write restriction, builtin hash/path/fs, real ws handshake+headers+message'+(', HTTPS example.com' if '--public' in sys.argv else ''))

if __name__=='__main__':run()
