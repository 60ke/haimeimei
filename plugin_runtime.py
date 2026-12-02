"""Isolated native .mplugin text translation. No host filesystem, process handles or network APIs
are passed into the JS context. Bubblewrap is required, failure never falls back to running on the host.
"""
import asyncio
import base64
import functools
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import zipfile
from contextlib import closing

from plugins_ui import PluginCatalog


@functools.lru_cache(maxsize=1)
def runtime_command():
    node=shutil.which('node')
    bwrap=shutil.which('bwrap')
    if not node or not bwrap:
        raise RuntimeError('需要 Node.js 和 bubblewrap')
    # Read shared libraries for the trusted system runtime only.
    libs=subprocess.check_output(['/usr/bin/ldd',node],text=True)
    paths=set(re.findall(r'(/\S+)\s+\(0x',libs))
    if not paths:
        raise RuntimeError('无法定位 Node.js 动态库')
    args=[bwrap,'--unshare-all','--unshare-user','--die-with-parent','--new-session','--disable-userns','--cap-drop','ALL',
          '--clearenv','--setenv','LANG','C.UTF-8','--ro-bind',node,'/runtime/node',
          '--ro-bind',str(Path(__file__).with_name('plugin_translate.js')),'/runtime/worker.js',
          '--dev','/dev','--proc','/proc','--chdir','/runtime']
    for lib in sorted(paths):
        args.extend(['--ro-bind',lib,lib])
    # prlimit limits the sandbox process and all descendants without Python's threaded preexec_fn.
    return ['/usr/bin/prlimit','--cpu=12','--nofile=64','--fsize=0','--core=0','--',*args,
            '/runtime/node','--disable-warning=ExperimentalWarning','--experimental-vm-modules',
            '--permission','--allow-fs-read=/runtime/worker.js','--max-old-space-size=192','/runtime/worker.js']


def invoke_plugin(plugin_id,service_id,kind,payload,*,catalog=None,phase='run',draft=None,on_progress=None):
    from plugin_broker import exchange
    catalog=catalog or PluginCatalog()
    with closing(sqlite3.connect(catalog.path)) as db:
        row=db.execute('SELECT bundle,manifest FROM packages WHERE id=?',(plugin_id,)).fetchone()
    if not row:raise ValueError('插件未安装')
    manifest=json.loads(row[1])
    from plugins_ui import check_requirements
    check_requirements(manifest.get('requires',{}))
    service=next((s for s in manifest['services'] if s['id']==service_id and s['kind']==kind),None)
    if not service:raise ValueError('插件服务未安装')
    def fields(schema,values):
        return {f['key']:values.get(f['key'],f.get('default')) for f in schema if 'key' in f}
    saved_shared, saved_service=catalog.settings(plugin_id,service_id) if draft is None else draft
    shared=fields(manifest.get('config',[]),saved_shared)
    options={**shared,**fields(service.get('config',[]),saved_service)}
    langmap=service.get('language',{})
    aliases={'en':['en-US','en_US'],'zh-CN':['zh-Hans','zh_CN'],'zh-TW':['zh-Hant','zh_TW'],
             'ja':['ja-JP','ja_JP'],'ko':['ko-KR','ko_KR'],'de':['de-DE','de_DE'],
             'pt':['pt-PT','pt_PT'],'fr':['fr-FR','fr_FR'],'ru':['ru-RU','ru_RU'],
             'it':['it-IT','it_IT'],'es':['es-ES','es_ES'],'uk':['uk-UA','uk_UA'],'vi':['vi-VN','vi_VN']}
    def mapped(lang):
        if not langmap:return {'zh-CN':'zh'}.get(lang,lang)
        for candidate in [lang,*aliases.get(lang,[])]:
            if langmap.get(candidate):return langmap[candidate]
        raise ValueError('插件未声明支持此语言：'+str(lang))
    args=dict(payload,progress=on_progress is not None,kind=kind,phase=phase,entry=service['entry'],validate=service.get('validate','validate'),
              precheck=service.get('precheck'),config=options,sharedConfig=shared,
              resultType=service.get('resultType','text'),glossary=[])
    if phase=='run':
        if kind=='translation':
            source,target=payload['from'],payload['to']
            args['from'],args['to']=mapped(source),mapped(target)
            from translate import CONFIG,prefs
            from glossary_terms import matching
            terms=matching(CONFIG,source,target) if prefs().get('glossary_enabled',True) else {}
            if service.get('glossary'):
                args['glossary']=[dict(source=k,target=v) for k,v in terms.items()]
            elif service.get('resultType')=='dictionary':
                args['text']=args.get('originalText',args['text'])
            elif terms:
                import re
                keys=sorted(terms,key=len,reverse=True)
                args['text']=re.sub('|'.join(map(re.escape,keys)),lambda m:terms[m.group()],args['text'])
        if kind in ('ocr','speech'):args['language']=mapped(payload.get('language','auto'))
    permissions=set(manifest.get('permissions',[]))|set(service.get('permissions',[]))
    args['desktopPermissions']=sorted(permissions & {'desktop.openURI','desktop.openPath','desktop.reveal'}) if kind=='action' and phase=='run' else []
    args['network']=phase!='precheck' and 'network' in permissions
    entry=service.get('main',manifest['runtime']['main'])
    with zipfile.ZipFile(io.BytesIO(row[0])) as archive:
        from plugin_storage import Storage
        storage=Storage(catalog.root,plugin_id,archive,phase=='precheck')
        modules={name:archive.read(name).decode('utf-8-sig') for name in archive.namelist()
                 if name.endswith(('.js','.mjs','.json','.cjs')) and archive.getinfo(name).file_size<=4*1024**2}
        if entry not in modules:raise ValueError('缺少插件脚本或脚本过大')
        if manifest.get('_packageDialect'):
            from plugin_legacy import prepare
            entry=prepare(modules,manifest['_packageDialect'])
            args['legacyInfo']=json.loads(modules['info.json'])
        from plugin_diagnostics import write
        redactions=[options.get(f.get('key')) for f in manifest.get('config',[])+service.get('config',[])
                    if f.get('secret') or f.get('control')=='password']
        def log(level,msg):write(catalog.root,plugin_id,level,msg,redactions)
        try:
            return asyncio.run(exchange(runtime_command(),dict(modules=modules,entry=entry,args=args),
                                    'network' in permissions,storage,phase=='precheck',on_progress,log))
        except (RuntimeError,ValueError) as exc:
            log('error',str(exc));raise
        finally:storage.close()

def translate_plugin(plugin_id,service_id,text,source,target,*,catalog=None,on_progress=None,original=None):
    if len(text.encode())>1024**2:raise ValueError('文本超过 1 MiB')
    return invoke_plugin(plugin_id,service_id,'translation',{'text':text,'originalText':text if original is None else original,'from':source,'to':target},catalog=catalog,on_progress=on_progress)

if __name__=='__main__':
    import sys
    try:
        request=json.load(sys.stdin)
        if '--validate' in sys.argv:
            cfg=dict(catalog=PluginCatalog(request['directory']),draft=request['draft'])
            kind=request['kind']
            args=(request['plugin'],request['service'],kind)
            checked=invoke_plugin(*args,{},phase='validate',**cfg)
            if not checked['available']:
                if kind=='action':
                    print('入口模块加载成功');sys.exit(0)
                if kind=='wordbook':raise ValueError('此生词本插件没有连接验证入口')
                payload={'text':'Hello','from':'en','to':'zh-CN','language':'en'}
                if kind=='ocr':
                    from PIL import Image,ImageDraw
                    image=Image.new('RGB',(96,32),'white');ImageDraw.Draw(image).text((2,5),'Hello',fill='black')
                    buf=io.BytesIO();image.save(buf,'PNG')
                    payload.update(base64=base64.b64encode(buf.getvalue()).decode(),image={'pixelWidth':96,'pixelHeight':32})
                invoke_plugin(*args,payload,**cfg)
            print('连接测试通过');sys.exit(0)
        def report(value):
            print('MANGGO_PROGRESS '+json.dumps(value,ensure_ascii=False),file=sys.stderr,flush=True)
        print(translate_plugin(request['plugin'],request['service'],request['text'],
                               request['source'],request['target'],catalog=PluginCatalog(request['directory']),on_progress=report if request.get('progress') else None))
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
