"""Map public built-in configurations from a Manggo 1.3.11 provider SQLite archive."""
from collections import Counter
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
import sqlite3
from services_ui import IMAGE_SERVICES,PROVIDERS,ServiceStore,validate
from vendor_services import DEFAULT_MODELS,OCR
from vendor_speech import TTS
from service_options import clean,fields

SCHEMA="""
CREATE TABLE provider_configs (
 instance_id TEXT PRIMARY KEY, service_type TEXT NOT NULL DEFAULT 'translation', provider_id TEXT NOT NULL,
 plugin_id TEXT NOT NULL DEFAULT 'builtin',name TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,
 visible_in_translation_window INTEGER NOT NULL DEFAULT 1,priority INTEGER NOT NULL DEFAULT 0,
 timeout_ms INTEGER NOT NULL DEFAULT 30000,concurrency_limit INTEGER NOT NULL DEFAULT 1,
 config_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
CREATE INDEX idx_provider_configs_enabled_priority ON provider_configs(enabled,priority DESC,name ASC);
CREATE INDEX idx_provider_configs_service_enabled_priority ON provider_configs(service_type,enabled,priority DESC,name ASC);
CREATE INDEX idx_provider_configs_provider ON provider_configs(provider_id,plugin_id);
"""
COLUMNS=('instance_id','service_type','provider_id','plugin_id','name','enabled','visible_in_translation_window',
         'priority','timeout_ms','concurrency_limit','config_json','created_at','updated_at')
NATIVE_TRANSLATION={'openai':'openai-compatible','anthropic':'anthropic-compatible','mimo':'xiaomi-mimo','alibaba':'aliyun','transmart':'tencent-transmart'}
NATIVE_OCR={'tencent-ocr':'tencent','volcengine-ocr':'volcengine','baidu-ocr':'baidu'}
NATIVE_SPEECH={'openai-tts':'openai','compatible-tts':'openai-compatible','anthropic-tts':'anthropic-compatible',
               'mimo-tts':'xiaomi-mimo','qwen-tts':'qwen','doubao-tts':'doubao-tts-v2'}
MAP={}
for kind in PROVIDERS:
    if kind in TTS:MAP['speech',NATIVE_SPEECH.get(kind,kind)]=kind
    else:
        if kind in IMAGE_SERVICES:MAP['ocr',NATIVE_OCR.get(kind,NATIVE_TRANSLATION.get(kind,kind))]=kind
        if kind not in OCR:MAP['translation',NATIVE_TRANSLATION.get(kind,kind)]=kind

ACCOUNT={
 'alibaba':'accessKeyId','transmart':'user','baidu':'appId','youdao':'appKey','niutrans':'appId','tencent':'secretId',
 'volcengine':'accessKeyId','baidu-ocr':'apiKey','tencent-ocr':'secretId','volcengine-ocr':'accessKeyId',
 'iflytek-tts':'appId','baidu-tts':'apiKey','volcengine-tts':'appId','youdao-tts':'appId','tencent-tts':'secretId',
 'simpletex':'appId','doubao-tts':'appId',
}
SECRET={'token','apiKey','appSecret','apiSecret','secretKey','secretAccessKey','accessKeySecret','appKey','accessToken','balanceAccessKey'}
PUBLIC_NAMES={'qwenRegion':'region','recognitionMode':'recognitionMode','rotation':'enableImageRotation',
              'volcAction':'action','voiceAuth':'authHeader','authMode':'authentication'}
def field_map(kind,purpose):
    result={}
    for key in fields(kind):
        if key in ('timeoutMs','systemPrompt','ocrPrompt'):continue
        if key in ('promptMessages','ocrMessages','speechMessages'):
            if key!={'translation':'promptMessages','ocr':'ocrMessages','speech':'speechMessages'}[purpose]:continue
            result[key]='promptMessages'
        else:result[key]=PUBLIC_NAMES.get(key,key)
    return result

def native_kind(purpose,kind):
    return next((native for (config_type,native),matched in MAP.items() if config_type==purpose and matched==kind),None)

def summarize(counter):
    return [f'{reason}（{count} 项）' for reason,count in counter.items()]

def read(archive):
    notices=Counter();rows=[];options={};present={};purposes={};accounts={};order=[]
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(archive.read('provider-config.sqlite3'))
        db.execute('pragma trusted_schema=off');db.execute('pragma query_only=on')
        if not any(r[1:3]==('provider_configs','table') for r in db.execute('pragma table_list')):
            raise ValueError('原版服务配置缺少数据表')
        seen=set();ordinal=Counter()
        for values in db.execute('select '+','.join(COLUMNS)+' from provider_configs order by service_type,priority desc,name,instance_id'):
            row=dict(zip(COLUMNS,values));ident=row['instance_id'];purpose=row['service_type'];native=row['provider_id']
            kind=MAP.get((purpose,native))
            if row['plugin_id']!='builtin' or kind is None:
                notices['已跳过 '+str(native)[:80]+'（原版托管、本地或插件服务）']+=1;continue
            if type(ident) is not str or not ident or ident=='ordered' or ident.startswith('mplugin:') or ident in seen:
                raise ValueError('原版服务 ID 重复或无效')
            cfg=json.loads(row['config_json'])
            if not isinstance(cfg,dict):raise ValueError('原版服务参数无效')
            model=cfg.get('model',TTS[kind][2] if kind in TTS else DEFAULT_MODELS.get(kind,{}).get(purpose,'glm-ocr' if kind=='glm-ocr' else ''))
            if kind=='bing':model=cfg.get('region','')
            if kind in ACCOUNT:model=''
            endpoint=cfg.get('baseUrl') or PROVIDERS[kind][1]
            title=row['name'] or PROVIDERS[kind][0]
            public=dict(id=ident,name=title,kind=kind,endpoint=endpoint,model=model)
            if not all(isinstance(x,str) for x in public.values()):
                notices['已跳过字段类型不兼容的 '+native]+=1;continue
            candidate=dict(public,token='validation-only')
            if kind in ACCOUNT:candidate['model']='local-account-required'
            try:validate(candidate)
            except ValueError:
                notices['已跳过地址或必填字段不兼容的 '+native]+=1;continue
            opts={};mapped=field_map(kind,purpose)
            leftovers=set(cfg)-{'baseUrl','model',ACCOUNT.get(kind),'region' if kind=='bing' else '',*SECRET,*mapped.values()}
            if any(cfg.get(key) for key in SECRET):notices['归档中的密钥未导入，原本机同地址同账号的凭据可保留']+=1
            if kind in ACCOUNT and isinstance(cfg.get(ACCOUNT[kind]),str) and cfg[ACCOUNT[kind]]:
                accounts[ident]=hashlib.sha256(cfg[ACCOUNT[kind]].encode()).hexdigest()
            for key,native_key in mapped.items():
                if native_key not in cfg:continue
                val=cfg[native_key]
                if key=='authMode':val={'uat':'token','app':'app'}.get(val,val)
                try:opts.update(clean(kind,{key:val}))
                except (TypeError,ValueError):leftovers.add(native_key)
            if kind=='doubao-tts' and not cfg.get('apiKey') and cfg.get('appId') and cfg.get('accessToken'):opts['authMode']='app'
            try:opts.update(clean(kind,{'timeoutMs':row['timeout_ms']}))
            except ValueError:leftovers.add('timeout_ms')
            if row['concurrency_limit']!=1:leftovers.add('concurrency_limit')
            if row['visible_in_translation_window']!=1:leftovers.add('visible_in_translation_window')
            if leftovers:notices['以下原版参数未导入 '+native+' / '+', '.join(sorted(str(k)[:50] for k in leftovers))]+=1
            key=ident if purpose=='speech' else 'service:'+ident
            order.append([purpose,key,ordinal[purpose],int(bool(row['enabled']))]);ordinal[purpose]+=1
            rows.append(public);options[ident]=opts;purposes[ident]=purpose;seen.add(ident)
            present[ident]=[key for key,name in mapped.items() if name in cfg]+['timeoutMs','workspaceId','qwenRegion','authMode']
    return rows,dict(serviceOptions=options,serviceOptionPresent=present,servicePurposes=purposes,serviceAccounts=accounts,serviceOrder=order,mergeServices=True),summarize(notices)

def write(archive,config_dir):
    store=ServiceStore(config_dir);notices=Counter()
    with store.db() as source,closing(sqlite3.connect(':memory:')) as db:
        source.execute('BEGIN')
        rows=[dict(r) for r in source.execute('select * from services order by name,id')]
        opts={ident:json.loads(value) for ident,value in source.execute('select id,payload from service_options')}
        purposes=dict(source.execute('select id,purpose from service_purposes'))
        ordered={(p,k):(pos,enabled) for p,k,pos,enabled in source.execute('select purpose,service,ordinal,enabled from provider_order')}
        db.executescript(SCHEMA);now=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
        uses={}
        for row in rows:
            key=row['id'];kind=row['kind']
            primary=purposes.get(key) or ('speech' if kind in TTS else 'ocr' if kind in OCR else 'translation')
            other=[p for p in ('translation','ocr') if p!=primary and (p,'service:'+key) in ordered and native_kind(p,kind)]
            uses[key]=[primary,*other]
        variants=[(row,p,index) for row in rows for index,p in enumerate(uses[row['id']])]
        exported=0
        for row,purpose,index in variants:
            kind=row['kind'];ident=row['id']
            native=native_kind(purpose,kind)
            if not native:notices['未导出独立版服务 '+kind]+=1;continue
            fixed_endpoint=kind in ('qwen','qwen-mt','qwen-tts','baidu-tts','iflytek-tts','youdao-tts','volcengine-tts','doubao-tts','tencent-tts','aliyun-sambert')
            if fixed_endpoint and row['endpoint']!=PROVIDERS[kind][1]:
                notices['未导出 '+kind+'：原版固定接口不支持此自定义地址']+=1;continue
            config={} if fixed_endpoint else {'baseUrl':row['endpoint']}
            if kind in ACCOUNT:
                if row['model']:notices['账号标识和密钥留在本机']+=1
            elif kind=='bing':config['region']=row['model']
            elif row['model']:config['model']=row['model']
            options=opts.get(ident,{})
            effective=fields(kind)|options
            for key,native_key in field_map(kind,purpose).items():
                if key in effective:
                    val=effective[key]
                    if key in ('ocrMessages','promptMessages','speechMessages') and not val:continue
                    if key=='authMode':
                        if kind=='doubao-tts':continue
                        val={'token':'uat','app':'app'}[val]
                    config[native_key]=val
            if options.get('systemPrompt') or options.get('ocrPrompt'):
                prompt=options.get('ocrPrompt' if purpose=='ocr' else 'systemPrompt')
                if prompt and 'promptMessages' not in config:
                    config['promptMessages']=[dict(role='system',content=prompt),dict(role='user',content='{text}' if purpose!='ocr' else 'Recognize the image.')]
            key=ident if purpose=='speech' else 'service:'+ident
            pos,active=ordered.get((purpose,key),(len(ordered),1))
            if index:
                import uuid
                ident=str(uuid.uuid5(uuid.NAMESPACE_URL,'manggo-replica:'+ident+':'+purpose))
            db.execute('insert into provider_configs values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (ident,purpose,native,'builtin',row['name'],active,1,1000000-pos,options.get('timeoutMs',30000),1,json.dumps(config,ensure_ascii=False),now,now))
            exported+=1
        if exported:notices['服务配置已导出，厂商密钥需在目标设备填写']+=exported
        unmatched=sum(1 for p,k in ordered if k in ('','paddle','local','tesseract','online') or k.startswith('mplugin:'))
        if unmatched:notices['本地或插件服务顺序未写入原版厂商配置表']+=unmatched
        db.commit();archive.writestr('provider-config.sqlite3',db.serialize())
    return summarize(notices)
