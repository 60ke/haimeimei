#!/usr/bin/python3
"""Develop native Han Meimei plugins using JSON or MCP stdio."""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from agent_stdio import serve
from backup_tools import atomic_write
from plugins_ui import CAPABILITIES, KINDS, PluginCatalog, inspect_package, safe_name

MANIFEST='manggo.plugin.json'
EXAMPLES={
    'translation':("translate","export function translate(text, from, to, options) {\n  const words = { hello: '你好', world: '世界' };\n  return words[text.toLowerCase()] ?? text;\n}\n",{'text':'hello','from':'en','to':'zh-CN'}),
    'action':("run","export function run(text, { manggo }) {\n  manggo.copyToClipboard(text.trim());\n}\n",{'text':'  Hello  '}),
    'wordbook':("save","export async function save(request) {\n  const path = '/data/words.json';\n  const file = Bun.file(path);\n  const words = await file.exists() ? await file.json() : {};\n  words[request.sourceText] = request.translatedText;\n  await Bun.write(path, JSON.stringify(words));\n  return { success: true };\n}\n",{'request':{'sourceText':'hello','translatedText':'你好','sourceLanguage':'en-US','targetLanguage':'zh-Hans','translationResult':'你好'}}),
    'ocr':("recognize","// Input plumbing example. Replace the size report with your OCR engine.\nexport function recognize(base64, language, { image }) {\n  return { text: image.pixelWidth + ' × ' + image.pixelHeight };\n}\n",{'language':'en','base64':'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aL90AAAAASUVORK5CYII=','image':{'pixelWidth':1,'pixelHeight':1}}),
    'speech':("speak","// Audio transport example: return a short silent WAV. Replace with synthesis.\nexport function speak(text, language, options) {\n  return { format: 'wav', base64: '"+base64.b64encode(b'RIFF'+(836).to_bytes(4,'little')+b'WAVEfmt '+bytes.fromhex('1000000001000100401f0000803e000002001000')+b'data'+(800).to_bytes(4,'little')+bytes(800)).decode()+"' };\n}\n",{'text':'hello','language':'en'}),
}
STR={'type':'string','minLength':1}
OBJ={'type':'object'}
DIGEST={'type':'string','pattern':'^[0-9a-f]{64}$'}
TOOLS={
    'sdk':('Read the local plugin guide, supported kinds and capabilities.',{}),
    'template':('Create editable manifest and JavaScript sources plus a sample test input.',
                {'kind':{'type':'string','enum':list(KINDS)},'id':STR,'name':STR}),
    'build':('Validate and package source files as an immutable .mplugin. Use resources for base64 binary assets.',
             {'files':{'type':'object','additionalProperties':{'type':'string'}},'resources':{'type':'object','additionalProperties':{'type':'string'}}}),
    'test':('Run a service in an isolated temporary catalog using sample or custom payload and draft settings.',
            {'digest':DIGEST,'service':STR,'payload':OBJ,'shared_config':OBJ,'service_config':OBJ}),
    'install':('Install the exact build into the application. Set replace only for an intentional update.',
               {'digest':DIGEST,'replace':{'type':'boolean'}}),
    'installed':('List installed plugins and their services.',{})
}
OPTIONAL={'resources','shared_config','service_config','replace'}


def tools_list():
    return [dict(name=k,description=desc,inputSchema=dict(type='object',properties=props,
                 required=[p for p in props if p not in OPTIONAL],additionalProperties=False))
            for k,(desc,props) in TOOLS.items()]


def artifact(digest):
    if not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('无效的构建摘要')
    root=Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'hanmeimei-plugin-dev'
    return root/(digest+'.mplugin')


def build(files,resources):
    if len(files)+len(resources)>512 or files.keys() & resources.keys():raise ValueError('重复文件或文件过多')
    buffer=io.BytesIO()
    size=0
    with zipfile.ZipFile(buffer,'w') as z:
        for name in sorted([*files,*resources]):
            if not safe_name(name) or str(PurePosixPath(name))!=name or name=='.' or '\x00' in name:
                raise ValueError('无效的包内文件名')
            content=files[name].encode() if name in files else base64.b64decode(resources[name],validate=True)
            size+=len(content)
            if size>128*1024**2:raise ValueError('包内容超过 128 MiB')
            z.writestr(zipfile.ZipInfo(name),content,compress_type=zipfile.ZIP_DEFLATED)
    data=buffer.getvalue()
    manifest=inspect_package(data,'.mplugin')
    digest=hashlib.sha256(data).hexdigest()
    path=artifact(digest)
    atomic_write(path,data)
    return dict(digest=digest,path=str(path),manifest=manifest)


def run_test(path,args):
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,XDG_CONFIG_HOME=tmp,XDG_DATA_HOME=tmp,XDG_RUNTIME_DIR=tmp)
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',str(path)],
                              input=json.dumps(args),text=True,capture_output=True,env=env,timeout=90)
        if result.returncode:raise ValueError(result.stderr.strip() or '插件试运行失败')
        return json.loads(result.stdout)


def worker(path,args):
    from plugin_diagnostics import history
    from plugin_runtime import invoke_plugin
    catalog=PluginCatalog()
    m=catalog.install(path)
    service=next((s for s in m['services'] if s['id']==args['service']),None)
    if not service:raise ValueError('找不到测试服务')
    kind=service['kind']
    payload=args['payload']
    required=EXAMPLES[kind][2].keys()
    if required-payload.keys() or payload.keys()-required-{'originalText'}:raise ValueError('输入字段应为 '+', '.join(required))
    try:
        result=invoke_plugin(m['id'],service['id'],kind,payload,catalog=catalog,
                             draft=(args.get('shared_config',{}),args.get('service_config',{})))
    except Exception as exc:
        raise ValueError('\n'.join([str(exc),*history(catalog.root,m['id'])[-5:]])) from exc
    return dict(result=result,logs=history(catalog.root,m['id']))


def dispatch(tool,args):
    if tool not in TOOLS or not isinstance(args,dict):raise ValueError('无效的工具调用')
    props=TOOLS[tool][1]
    if args.keys()-props.keys() or props.keys()-OPTIONAL-args.keys():raise ValueError('参数与工具定义不符')
    for key,value in args.items():
        spec=props[key]
        if not isinstance(value,{'string':str,'object':dict,'boolean':bool}[spec['type']]):raise ValueError('参数类型无效 '+key)
        if isinstance(value,str) and (not value.strip() or 'enum' in spec and value not in spec['enum']):raise ValueError('无效参数 '+key)
        if 'additionalProperties' in spec and not all(isinstance(v,str) for v in value.values()):raise ValueError('文件内容应为字符串')
    if tool=='sdk':
        return dict(guide=Path(__file__).resolve().with_name('PLUGIN_SDK.md').read_text(),capabilities=sorted(CAPABILITIES),kinds=KINDS)
    if tool=='template':
        kind=args['kind']
        if not re.fullmatch(r'[a-zA-Z0-9][\w.-]{0,127}',args['id'],re.ASCII):raise ValueError('使用字母、数字、点、下划线或短横线命名插件 ID')
        entry,source,payload=EXAMPLES[kind]
        manifest=dict(manifestVersion=1,id=args['id'],name=args['name'],version='0.1.0',
                      runtime=dict(kind='moejs',api='manggo.plugin.v1',main='main.js'),
                      services=[dict(id='main',name=args['name'],kind=kind,entry=entry)])
        return dict(files={MANIFEST:json.dumps(manifest,ensure_ascii=False,indent=2),'main.js':source},service='main',payload=payload)
    if tool=='build':return build(args['files'],args.get('resources',{}))
    if tool=='installed':return dict(plugins=PluginCatalog().list())
    path=artifact(args['digest'])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=args['digest']:
        raise ValueError('构建不存在或已更改，请重新 build')
    if tool=='test':return run_test(path,args)
    try:manifest=PluginCatalog().install(path,replace=args.get('replace',False))
    except FileExistsError:raise ValueError('插件 ID 已安装；如要更新请指定 replace=true') from None
    return dict(installed=manifest['id'],version=manifest['version'],digest=args['digest'])


if __name__=='__main__':
    try:
        if sys.argv[1:]==['--mcp']:serve('hanmeimei-plugin-dev',tools_list,dispatch)
        elif sys.argv[1:]==['--list']:print(json.dumps(tools_list(),ensure_ascii=False))
        elif sys.argv[1:2]==['--worker']:print(json.dumps(worker(Path(sys.argv[2]),json.load(sys.stdin))))
        else:print(json.dumps(dispatch(sys.argv[1],json.load(sys.stdin)),ensure_ascii=False))
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
