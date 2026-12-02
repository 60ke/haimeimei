"""Adapt Bob and Pot packages to Manggo services inside the existing isolated worker."""
import json
from pathlib import Path

KINDS={'translate':'translation','ocr':'ocr','recognize':'ocr','tts':'speech','collection':'wordbook'}
def manifest(info,dialect):
    bob=dialect=='bob'
    category=info['category' if bob else 'plugin_type']
    ident=info['identifier' if bob else 'id']
    name=info['name' if bob else 'display']
    fields=[]
    for opt in info.get('options' if bob else 'needs',[]):
        if bob:
            field={'key':opt.get('identifier'),'label':opt.get('title'),'description':opt.get('desc',''),
                   'default':opt.get('defaultValue','')}
            choices=[{'label':v['title'],'value':v['value']} for v in opt.get('menuValues',[])]
            secret=opt.get('textConfig',{}).get('type')=='secure'
        else:
            field={'key':opt.get('key'),'label':opt.get('display'),'default':opt.get('default','')}
            choices=[{'label':label,'value':value} for value,label in opt.get('options',{}).items()]
            secret=opt.get('type')=='password' or any(v in str(field['key']).lower() for v in ('apikey','token','secret'))
        if choices:field.update(control='select',options=choices)
        if secret:field.update(control='password',secret=True)
        if field['key']:fields.append(field)
    if category not in KINDS:raise ValueError('不支持的插件类型 '+str(category))
    lang={k.replace('_','-').lower():v for k,v in info.get('language',{}).items()}
    langs={('zh-CN' if k=='zh-cn' else 'zh-TW' if k=='zh-tw' else k):v for k,v in lang.items()}
    service={'id':category,'kind':KINDS[category],'entry':'run','config':fields,'displayName':name,'language':langs}
    return {'manifestVersion':1,'id':ident,'name':name,'version':str(info.get('version','0')),'permissions':['network'],
            'runtime':{'main':'main.js','kind':'moejs','api':'manggo.plugin.v1'},'_packageDialect':dialect,
            'services':[service],'updateUrl':info.get('appcast',''),'homepage':info.get('homepage','')}

def prepare(modules,dialect):
    base=Path(__file__).resolve().parent
    def internal(name):
        while name in modules:name='_'+name
        return name
    crypto=internal('manggo-crypto.mjs')
    js=(base/'vendor/crypto-js/crypto-js.js').read_text()
    modules[crypto]='const module={exports:{}};let exports=module.exports;\n'+js+'\nexport default module.exports;'
    layer=internal('manggo-compat.mjs')
    adapter=(base/'plugin_legacy.js').read_text().replace("'CRYPTO_MODULE'",json.dumps('./'+crypto))
    if dialect=='pot':
        original=modules['main.js']
        # A plain script is the standard template. ESM default and named exports also work.
        modules['main.js']=original+'\nexport const __legacyEntries = {'+','.join(
              name+':typeof '+name+'==="function"?'+name+':undefined' for name in ('translate','tts','recognize','collection'))+'};'
        adapter+="\nimport * as entry from './main.js';\nexport function run(...args){return pot(entry,args)}"
    else:
        wrappers=[]
        for name,source in list(modules.items()):
            if name==crypto:continue
            key=json.dumps(name)
            if name.endswith('.json'):
                wrappers.append(key+':(require,module)=>{module.exports=JSON.parse('+json.dumps(source)+')}');continue
            if name.endswith(('.js','.cjs')):
                wrappers.append(key+':function(require,module,exports){'+source+'\n;for (const [k,v] of Object.entries({'+
                    ','.join(k+':typeof '+k+'==="function"?'+k+':undefined' for k in ('translate','ocr','tts','supportLanguages'))+
                    '}))if(v!==undefined && !(k in module.exports))module.exports[k]=v;}')
        adapter+='\nconst factories={'+',\n'.join(wrappers)+'};\nexport function run(...args){return bob(factories,args)}'
        if "pluginValidate" in modules["main.js"]:
            adapter+="\nexport function validate(options){return bob(factories,[options],true)}"
    modules[layer]=adapter
    return layer
