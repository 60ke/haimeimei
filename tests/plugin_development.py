"""Exercise the Agent workflow against a temporary installation through real stdio."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(XDG_DATA_HOME=tmp+'/data',XDG_CONFIG_HOME=tmp+'/config',XDG_CACHE_HOME=tmp+'/cache')
    process=subprocess.Popen([ROOT/'plugin_dev.py','--mcp'],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def rpc(method,params):
        process.stdin.write(json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params))+'\n')
        process.stdin.flush()
        return json.loads(process.stdout.readline())['result']
    def tool(name,args,fail=False):
        reply=rpc('tools/call',dict(name=name,arguments=args))
        text=reply['content'][0]['text']
        assert bool(reply.get('isError'))==fail,text
        return text if fail else json.loads(text)
    try:
        assert rpc('initialize',{})['serverInfo']['name']=='hanmeimei-plugin-dev'
        assert len(rpc('tools/list',{})['tools'])==6
        for kind in tool('sdk',{})['kinds']:
            template=tool('template',dict(kind=kind,id='sample.'+kind,name=kind))
            files=template['files']
            if kind=='action':
                files['main.js']=files['main.js'].replace('text.trim()', 'text.trim().toUpperCase()')
            build=tool('build',dict(files=files))
            digest=build['digest']
            assert tool('build',dict(files=files))['digest']==digest
            result=tool('test',dict(digest=digest,service=template['service'],payload=template['payload']))['result']
            if kind=='action':assert result==[dict(action='copyToClipboard',value='HELLO')]
            elif kind=='translation':assert result=='你好'
            elif kind=='ocr':assert result['text']=='1 × 1'
            elif kind=='speech':assert result['format']=='wav' and result['base64'].startswith('UklG')
            elif kind=='wordbook':assert result['success']
            if kind=='translation':
                assert tool('install',dict(digest=digest))['installed']=='sample.translation'
                tool('install',dict(digest=digest),True)
                files['main.js']=files['main.js'].replace('你好','您好')
                updated=tool('build',dict(files=files))
                assert updated['digest']!=digest
                tool('install',dict(digest=updated['digest'],replace=True))
                from plugin_choice import engine_id,invoke_if_selected
                assert invoke_if_selected({'engine':engine_id('sample.translation','main')},'hello','en','zh-CN')=='您好'
        assert len(tool('installed',{})['plugins'])==1
        tool('build',dict(files={'../x':'bad'}),True)
        print('PASS all five plugin kinds, source edits, reproducible builds, isolated tests, installation and upgrade through app translation entry')
    finally:
        process.stdin.close();process.wait(5)
