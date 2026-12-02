"""HTTP protocols for built-in Manggo providers with public API equivalents."""
import base64
from functools import partial
import datetime
import hashlib
import hmac
import html
import json
import re
import time
import urllib.parse as url
import urllib.request
import uuid

from service_options import fields

DEFAULT_MODELS={'openai': {'ocr': 'gpt-4.1-mini', 'translation': 'gpt-4.1-mini'}, 'anthropic': {'ocr': 'claude-sonnet-5', 'translation': 'claude-sonnet-5'}, 'mimo': {'ocr': 'mimo-v2.5', 'translation': 'mimo-v2.5-pro'}, 'qwen': {'ocr': 'qwen3.7-plus', 'translation': 'qwen3.7-plus'}, 'aliyun-sambert': {'translation': 'sambert-zhichu-v1'}, 'gemini': {'ocr': 'gemini-3.5-flash', 'translation': 'gemini-3.5-flash'}, 'deepseek': {'ocr': 'deepseek-v4-flash-vision-exp', 'translation': 'deepseek-v4-flash'}, 'siliconflow': {'ocr': 'Qwen/Qwen2.5-VL-72B-Instruct', 'translation': 'Qwen/Qwen3-8B'}, 'zhipu': {'ocr': 'glm-5v-turbo', 'translation': 'glm-5.2'}, 'kimi': {'ocr': 'kimi-k2.6', 'translation': 'kimi-k2.6'}, 'aihubmix': {'ocr': 'gpt-4.1-mini', 'translation': 'gpt-4.1-mini'}, 'qwen-mt': {'translation': 'qwen-mt-flash'}}

# The preset supplies a service address; the user chooses an available model.
MODELS = {
    'aihubmix': ('AIHubMix','https://api.inferera.com/v1'),
    'siliconflow': ('SiliconFlow','https://api.siliconflow.cn/v1'),
    'qwen': ('Qwen','https://dashscope.aliyuncs.com/compatible-mode/v1'),
    'qwen-mt': ('Qwen MT','https://dashscope.aliyuncs.com/compatible-mode/v1'),
    'deepseek': ('DeepSeek','https://api.deepseek.com'),
    'zhipu': ('智谱 AI','https://open.bigmodel.cn/api/paas/v4'),
    'kimi': ('Kimi','https://api.moonshot.cn/v1'),
    'mimo': ('小米 MiMo','https://api.xiaomimimo.com/v1'),
}
CLASSIC = {
    'google': ('Google','https://translation.googleapis.com'),
    'bing': ('Bing 翻译','https://api.cognitive.microsofttranslator.com'),
    'caiyun': ('彩云小译','https://api.interpreter.caiyunai.com'),
    'baidu': ('百度翻译','https://api.fanyi.baidu.com'),
    'youdao': ('有道翻译','https://openapi.youdao.com'),
    'niutrans': ('小牛翻译','https://api.niutrans.com'),
    'transmart': ('腾讯交互翻译','https://transmart.qq.com'),
    'alibaba': ('阿里云机器翻译','https://mt.aliyuncs.com'),
    'tencent': ('腾讯机器翻译','https://tmt.tencentcloudapi.com'),
    'volcengine': ('火山翻译','https://translate.volcengineapi.com'),
}
OCR = {
    'tencent-ocr': ('腾讯 OCR','https://ocr.tencentcloudapi.com'),
    'baidu-ocr': ('百度 OCR','https://aip.baidubce.com'),
    'volcengine-ocr': ('火山 OCR','https://visual.volcengineapi.com'),
    'zhipu-ocr': ('智谱 OCR','https://open.bigmodel.cn/api/paas/v4'),
    'glm-ocr': ('GLM-OCR','https://open.bigmodel.cn/api/paas/v4'),
    'deepseek-ocr': ('DeepSeek OCR','https://api.deepseek.com'),
    'simpletex': ('SimpleTex','https://server.simpletex.cn'),
}
ACCOUNT_LABELS = {
    'baidu':'应用 ID','niutrans':'应用 ID','youdao':'应用 ID','transmart':'用户 ID','alibaba':'AccessKey ID',
    'tencent':'SecretId','volcengine':'Access Key ID','bing':'订阅区域（可选）',
    'tencent-ocr':'SecretId','baidu-ocr':'API Key','volcengine-ocr':'Access Key ID',
    'glm-ocr':'模型名称','simpletex':'应用 ID（应用认证）',
}

def qwen_base(base,options):
    address=url.urlsplit(base)
    if address.hostname!='dashscope.aliyuncs.com':return base
    region=options.get('qwenRegion','cn-beijing');workspace=options.get('workspaceId')
    if workspace:
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,62}',workspace):raise ValueError('业务空间 ID 格式无效')
        host=f'{workspace}.{region}.maas.aliyuncs.com'
    else:
        host={'cn-beijing':'dashscope.aliyuncs.com','us-east-1':'dashscope-us.aliyuncs.com','ap-southeast-1':'dashscope-intl.aliyuncs.com'}.get(region)
        if not host:raise ValueError('此区域需要填写业务空间 ID')
    return url.urlunsplit(('https',host,address.path,'',''))

def sha(data):return hashlib.sha256(data).hexdigest()
def mac(key,message):return hmac.digest(key,message.encode(),'sha256')
def query(params):return url.urlencode(sorted(params.items()),quote_via=url.quote,safe='-_.~')
def json_bytes(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
def lang(value):return {'zh-CN':'zh','zh-TW':'zh-TW'}.get(value,value)

def tencent(s,service,action,version,payload):
    ts=int(time.time())
    day=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%Y-%m-%d')
    host=url.urlsplit(s['endpoint']).netloc
    body=json_bytes(payload)
    content='application/json; charset=utf-8'
    uri=url.urlsplit(s['endpoint']).path or '/'
    signed='content-type;host;x-tc-action'
    canonical=f'POST\n{uri}\n\ncontent-type:{content}\nhost:{host}\nx-tc-action:{action.lower()}\n\n{signed}\n'+sha(body)
    scope=f'{day}/{service}/tc3_request'
    key=mac(mac(mac(('TC3'+s['token']).encode(),day),service),'tc3_request')
    signature=mac(key,f'TC3-HMAC-SHA256\n{ts}\n{scope}\n'+sha(canonical.encode())).hex()
    headers={'Content-Type':content,'X-TC-Action':action,'X-TC-Version':version,'X-TC-Timestamp':str(ts),
             'X-TC-Region':s.get('options',{}).get('region','ap-guangzhou'),'Authorization':f"TC3-HMAC-SHA256 Credential={s['model']}/{scope}, SignedHeaders={signed}, Signature={signature}"}
    return urllib.request.Request(s['endpoint'],body,headers)

def volcengine(s,service,action,version,payload,form=False):
    address=s['endpoint'].rstrip('/')+'/'
    parts=url.urlsplit(address)
    params=query({'Action':action,'Version':version})
    body=url.urlencode(payload).encode() if form else json_bytes(payload)
    ct='application/x-www-form-urlencoded' if form else 'application/json'
    digest=sha(body)
    now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    region=s.get('options',{}).get('region','cn-north-1')
    keys='content-type;host;x-content-sha256;x-date'
    canon=f'POST\n{parts.path}\n{params}\ncontent-type:{ct}\nhost:{parts.netloc}\nx-content-sha256:{digest}\nx-date:{now}\n\n{keys}\n{digest}'
    scope=f'{now[:8]}/{region}/{service}/request'
    key=mac(mac(mac(mac(s['token'].encode(),now[:8]),region),service),'request')
    signature=mac(key,f'HMAC-SHA256\n{now}\n{scope}\n'+sha(canon.encode())).hex()
    return urllib.request.Request(address+'?'+params,body,{'Content-Type':ct,'X-Date':now,'X-Content-Sha256':digest,
        'Authorization':f"HMAC-SHA256 Credential={s['model']}/{scope}, SignedHeaders={keys}, Signature={signature}"})

def send(request,*,timeout=30):
    from network import opener
    from services_ui import NoRedirect
    try:
        with opener(NoRedirect()).open(request,timeout=timeout) as response:
            data=response.read(8*1024*1024+1)
    except urllib.error.HTTPError as exc:raise ValueError(f'服务返回 HTTP {exc.code}') from None
    if len(data)>8*1024*1024:raise ValueError('服务响应超过 8 MiB')
    return json.loads(data)

def post(address,path,payload,headers=None,form=False):
    data=url.urlencode(payload).encode() if form else json_bytes(payload)
    return urllib.request.Request(address.rstrip('/')+path,data,
        {'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json', **(headers or {})})

def translation(s,text,source,target):
    kind=s['kind'];base=s['endpoint'];token=s['token'];user=s['model']
    options=fields(kind)|s.get('options',{})
    request_json=partial(send,timeout=options['timeoutMs']/1000)
    fr,to=lang(source),lang(target)
    if kind=='google':
        params={'q':text,'target':target,'format':'text'}
        if source!='auto':params['source']=source
        if options['model']:params['model']=options['model']
        res=request_json(post(base,'/language/translate/v2',params,{'X-Goog-Api-Key':token}))
        return html.unescape(res['data']['translations'][0]['translatedText'])
    if kind=='bing':
        convert=lambda lg:{'zh-CN':'zh-Hans','zh-TW':'zh-Hant'}.get(lg,lg)
        params={'api-version':'3.0','to':convert(target)}
        if fr!='auto':params['from']=convert(source)
        headers={'Ocp-Apim-Subscription-Key':token}
        if user:headers['Ocp-Apim-Subscription-Region']=user
        return request_json(post(base,'/translate?'+query(params),[{'Text':text}],headers))[0]['translations'][0]['text']
    if kind=='caiyun':
        result=request_json(post(base,'/v1/translator',{'source':[text],'trans_type':fr+'2'+to,'detect':fr=='auto','request_id':str(uuid.uuid4())},{'X-Authorization':'token '+token}))
        return '\n'.join(result['target'])
    if kind=='baidu':
        codes={'zh-TW':'cht','ja':'jp','ko':'kor','fr':'fra','es':'spa','ar':'ara','vi':'vie','uk':'ukr'}
        salt=uuid.uuid4().hex
        payload={'q':text,'from':codes.get(fr,fr),'to':codes.get(to,to),'appid':user,'salt':salt,
                 'sign':hashlib.md5((user+text+salt+token).encode()).hexdigest()}
        path='/api/trans/vip/translate'
        if options['translationMode']=='largeModel':
            path='/ait/api/aiTextTranslate';payload['model_type']='llm'
        if options['translationMode']=='field':
            if not options['domain']:raise ValueError('领域翻译需要填写领域代码')
            path='/api/trans/vip/fieldtranslate'
            payload['domain']=options['domain']
            payload['sign']=hashlib.md5((user+text+salt+options['domain']+token).encode()).hexdigest()
        return '\n'.join(i['dst'] for i in request_json(post(base,path,payload,form=True))['trans_result'])
    if kind=='youdao':
        salt=uuid.uuid4().hex;clock=str(int(time.time()));q=text if len(text)<=20 else text[:10]+str(len(text))+text[-10:]
        payload={'q':text,'appKey':user,'salt':salt,'curtime':clock,'signType':'v3',
                 'from':{'zh':'zh-CHS','zh-TW':'zh-CHT'}.get(fr,fr),'to':{'zh':'zh-CHS','zh-TW':'zh-CHT'}.get(to,to),
                 'sign':sha((user+q+salt+clock+token).encode())}
        for key in ('domain','vocabId'):
            if options[key]:payload[key]=options[key]
        if options['strict']:payload['strict']='true'
        if options['rejectFallback']:payload['rejectFallback']='true'
        result=request_json(post(base,'/api',payload,form=True))
        return '\n'.join(result['translation'])
    if kind=='niutrans':
        payload={'appId':user,'from':fr,'to':to,'srcText':text,'timestamp':int(time.time()*1000)}
        signed={'apikey':token,**payload}
        canonical='&'.join(f'{key}={signed[key]}' for key in sorted(signed))
        payload['authStr']=hashlib.md5(canonical.encode()).hexdigest()
        return request_json(post(base,'/v2/text/translate',payload))['tgtText']
    if kind=='transmart':
        payload={'header':{'fn':'auto_translation','user':user,'token':token},'source':{'lang':fr,'text_list':[text]},'target':{'lang':to}}
        payload['type']=options['contentType']
        if options['modelCategory']:payload['model_category']=options['modelCategory']
        return '\n'.join(request_json(post(base,'/api/imt',payload))['auto_translation'])
    if kind=='tencent':
        obj=request_json(tencent(s,'tmt','TextTranslate','2018-03-21',{'SourceText':text,'Source':fr,'Target':to,'ProjectId':options['projectId']}))
        return obj['Response']['TargetText']
    if kind=='volcengine':
        payload={'TargetLanguage':to,'TextList':[text]}
        if fr!='auto':payload['SourceLanguage']=fr
        return '\n'.join(i['Translation'] for i in request_json(volcengine(s,'translate','TranslateText','2020-06-01',payload))['TranslationList'])
    if kind=='alibaba':
        payload={'Action':'TranslateGeneral','Version':'2018-10-12','Format':'JSON','FormatType':'text',
                 'SourceLanguage':fr,'TargetLanguage':to,'SourceText':text,'AccessKeyId':user,'SignatureMethod':'HMAC-SHA1',
                 'SignatureVersion':'1.0','SignatureNonce':uuid.uuid4().hex,'Timestamp':datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
        payload['Scene']=options['scene']
        message='POST&%2F&'+url.quote(query(payload),safe='')
        payload['Signature']=base64.b64encode(hmac.digest((token+'&').encode(),message.encode(),'sha1')).decode()
        return request_json(post(base,'/',payload,form=True))['Data']['Translated']
    raise ValueError('未知翻译服务')

def multipart(s,path,image,fields,headers):
    boundary='manggo'+uuid.uuid4().hex
    parts=[]
    for key,value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="selection.png"\r\nContent-Type: image/png\r\n\r\n'.encode(),
                  image,f'\r\n--{boundary}--\r\n'.encode()])
    return urllib.request.Request(s['endpoint'].rstrip('/')+path,b''.join(parts),{'Content-Type':'multipart/form-data; boundary='+boundary,**headers})

def recognize(s,image,*,details=False,language='auto'):
    def output(text,result):return (text,result) if details else text
    kind=s['kind'];base=s['endpoint'];token=s['token']
    options=fields(kind)|s.get('options',{})
    request_json=partial(send,timeout=options['timeoutMs']/1000)
    encoded=base64.b64encode(image).decode('ascii')
    if kind=='tencent-ocr':
        result=request_json(tencent(s,'ocr',options['action'],'2018-11-19',{'ImageBase64':encoded}))
        return output('\n'.join(item['DetectedText'] for item in result['Response']['TextDetections']),result)
    if kind=='baidu-ocr':
        access=request_json(post(base,'/oauth/2.0/token',{'grant_type':'client_credentials','client_id':s['model'],'client_secret':token},form=True))['access_token']
        operation=options['endpoint']
        if operation not in ('general','general_basic','accurate','accurate_basic','handwriting','webimage'):raise ValueError('百度识别接口无效')
        data={'image':encoded,'detect_direction':str(options['detectDirection']).lower()}
        if details:data['probability']='true'
        supported={'zh-CN':'CHN_ENG','zh':'CHN_ENG','en':'ENG','ja':'JAP','ko':'KOR','fr':'FRE','de':'GER','es':'SPA','pt':'POR','ru':'RUS','it':'ITA'}
        if language in supported:data['language_type']=supported[language]
        result=request_json(post(base,'/rest/2.0/ocr/v1/'+operation+'?'+query({'access_token':access}),data,form=True))
        return output('\n'.join(item['words'] for item in result['words_result']),result)
    if kind=='volcengine-ocr':
        multi=options['volcAction']=='MultiLanguageOCR'
        version='2022-08-31' if multi else '2020-08-26'
        result=request_json(volcengine(s,'cv',options['volcAction'],version,{'image_base64':encoded},form=True))
        texts=[line['text'] for line in result['data']['ocr_infos']] if multi else result['data']['line_texts']
        return output('\n'.join(texts),result)
    bearer={'Authorization':'Bearer '+token}
    if kind=='glm-ocr':
        result=request_json(post(base,'/layout_parsing',{'model':s['model'] or 'glm-ocr','file':'data:image/png;base64,'+encoded},bearer))
        return output(result['md_results'],result)
    if kind=='simpletex':
        operation=options['endpoint']
        if not operation.replace('_','').isalnum():raise ValueError('SimpleTex 识别接口无效')
        data={'rec_mode':options['recognitionMode'],'enable_img_rot':str(options['rotation']).lower()}
        headers={'token':token}
        if options['authMode']=='app':
            headers={'app-id':s['model'],'random-str':uuid.uuid4().hex[:16],'timestamp':str(int(time.time()))}
            signed=headers|data
            canonical='&'.join(f'{key}={signed[key]}' for key in sorted(signed))+'&secret='+token
            headers['sign']=hashlib.md5(canonical.encode()).hexdigest()
        result=request_json(multipart(s,'/api/'+operation,image,data,headers))['res']
        return output(next((result[key] for key in ('content','latex','text','markdown') if isinstance(result.get(key),str)), ''),result)
    if kind=='zhipu-ocr':
        data={'tool_type':'hand_write','probability':str(options['probability']).lower()}
        codes={'zh-CN':'CHN_ENG','en':'ENG','ja':'JAP','ko':'KOR','fr':'FRE','de':'GER'}
        if language in codes:data['language_type']=codes[language]
        obj=request_json(multipart(s,'/files/ocr',image,data,bearer))
        data=obj.get('data',obj)
        return output('\n'.join(item['words'] for item in data['words_result']),obj)
    if kind=='deepseek-ocr':
        path='/tools/ocr' if base.rstrip('/').endswith('/v1') else '/v1/tools/ocr'
        obj=request_json(multipart(s,path,image,{'purpose':'text_recognition'},bearer))
        return output('\n'.join(page['text'] for page in obj['pages']),obj)
    raise ValueError('未知识别服务')

def account_balance(service):
    kind=service['kind'];base=service['endpoint'].rstrip('/')
    if kind=='aihubmix':
        token=service.get('balance_token')
        if not token:raise ValueError('请填写独立的余额查询密钥')
        endpoint=base.removesuffix('/v1')+'/api/user/self'
    else:
        token=service['token']
        if kind=='deepl':endpoint=base.removesuffix('/v2/translate')+'/v2/usage'
        elif kind=='deepseek':endpoint=base.removesuffix('/chat/completions').removesuffix('/v1')+'/user/balance'
        elif kind=='kimi':endpoint=base.removesuffix('/chat/completions')+'/users/me/balance'
        else:raise ValueError('此服务没有余额接口')
    auth=('DeepL-Auth-Key ' if kind=='deepl' else 'Bearer ')+token
    result=send(urllib.request.Request(endpoint,headers={'Authorization':auth,'Accept':'application/json'}),timeout=service.get('options',{}).get('timeoutMs',30000)/1000)
    try:
        if kind=='deepl':return f"已用 {result['character_count']} / {result['character_limit']} 字符"
        if kind=='deepseek':return ' · '.join(str(r['total_balance'])+' '+str(r['currency']) for r in result['balance_infos'])
        if kind=='aihubmix':return f"剩余配额 {result['data']['quota']}"
        return f"可用余额 {result['data']['available_balance']}"
    except (KeyError,TypeError,IndexError):raise ValueError('余额响应无效') from None
