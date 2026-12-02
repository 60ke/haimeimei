"""Provider-specific speech transports. The shared playback path consumes PCM WAV."""
import base64
from functools import partial
import email.utils
import hashlib
import hmac
import io
import json
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path
from service_options import fields
from vendor_services import post,tencent,send,query

TTS={
    'openai-tts':('OpenAI TTS','https://api.openai.com/v1','gpt-4o-mini-tts','alloy'),
    'compatible-tts':('OpenAI 兼容 TTS','https://api.openai.com/v1','gpt-4o-mini-tts','alloy'),
    'anthropic-tts':('Anthropic 兼容 TTS','https://api.anthropic.com/v1','','default'),
    'mimo-tts':('小米 MiMo TTS','https://api.xiaomimimo.com/v1','mimo-v2.5-tts','mimo_default'),
    'qwen-tts':('Qwen TTS','https://dashscope.aliyuncs.com/api/v1','qwen3-tts-flash','Cherry'),
    'tencent-tts':('腾讯云 TTS','https://tts.tencentcloudapi.com','','101001'),
    'youdao-tts':('有道智云 TTS','https://openapi.youdao.com','','youxiaoqin'),
    'iflytek-tts':('讯飞在线语音合成','https://tts-api.xfyun.cn','','xiaoyan'),
    'baidu-tts':('百度智能云 TTS','https://tsn.baidu.com','','0'),
    'volcengine-tts':('火山引擎 TTS','https://openspeech.bytedance.com','volcano_tts','BV001_streaming'),
    'aliyun-sambert':('阿里云 Sambert','https://dashscope.aliyuncs.com','sambert-zhichu-v1',''),
    'doubao-tts':('豆包语音合成 2.0','https://openspeech.bytedance.com','seed-tts-2.0','zh_female_vv_uranus_bigtts'),
}
ACCOUNT_LABELS={'tencent-tts':'SecretId','youdao-tts':'应用 ID','iflytek-tts':'应用 ID',
                'baidu-tts':'API Key','doubao-tts':'应用 ID（应用认证）','volcengine-tts':'应用 ID'}
MAX_AUDIO=32*1024*1024

def read_audio(request,*,timeout=30):
    from network import opener
    from services_ui import NoRedirect
    with opener(NoRedirect()).open(request,timeout=timeout) as response:
        data=response.read(MAX_AUDIO+1)
        if not data or len(data)>MAX_AUDIO:raise ValueError('音频响应为空或过大')
        return data,response.headers.get_content_type()

def b64(value):
    return base64.b64decode(value,validate=True)

def pcm_wav(data,rate=16000):
    memory=io.BytesIO()
    with wave.open(memory,'wb') as f:
        f.setparams((1,2,rate,0,'NONE','not compressed'));f.writeframes(data)
    return memory.getvalue()

def downloaded_audio(address,base,timeout=30):
    url_address=urllib.parse.urlsplit(address)
    origin=urllib.parse.urlsplit(base)
    if url_address.username or url_address.password or not url_address.hostname or not (
        url_address.scheme=='https' or (url_address.scheme=='http' and url_address.netloc==origin.netloc and origin.scheme=='http')):
        raise ValueError('语音服务返回了无效的音频地址')
    return read_audio(urllib.request.Request(urllib.parse.urlunsplit(url_address)),timeout=timeout)[0]

def audio_from_message(data):
    for item in data.get('content',[]):
        block=item.get('source',item)
        value=block.get('data') or block.get('audio') or item.get('text','')
        if isinstance(value,str) and value.startswith('data:audio/'):return b64(value.split(',',1)[1])
        if item.get('type')=='audio' and isinstance(value,str):return b64(value)
    raise ValueError('服务没有返回音频')

def stream_audio(s,text,model,voice):
    from websockets.sync.client import connect
    base=urllib.parse.urlsplit(s['endpoint'])
    scheme='wss' if base.scheme=='https' else 'ws'
    address=f'{scheme}://{base.netloc}'+base.path.rstrip('/')
    options=fields(s['kind'])|s.get('options',{})
    headers={};xf=s['kind']=='iflytek-tts'
    if xf:
        api_key,secret=json.loads(s['token'])
        date=email.utils.formatdate(usegmt=True)
        canonical=f'host: {base.netloc}\ndate: {date}\nGET /v2/tts HTTP/1.1'
        sig=base64.b64encode(hmac.digest(secret.encode(),canonical.encode(),'sha256')).decode()
        auth=f'api_key="{api_key}", algorithm="hmac-sha256", headers="host date request-line", signature="{sig}"'
        address+='/v2/tts?'+query({'host':base.netloc,'date':date,'authorization':base64.b64encode(auth.encode()).decode()})
        data={'common':{'app_id':s['model']},'business':{'aue':'raw','auf':'audio/L16;rate=16000','vcn':voice,'tte':'UTF8','speed':options['speed']},
              'data':{'status':2,'text':base64.b64encode(text.encode()).decode()}}
    else:
        address+='/api-ws/v1/inference'
        headers['Authorization']='Bearer '+s['token']
        data={'header':{'action':'run-task','task_id':uuid.uuid4().hex,'streaming':'out'},
              'payload':{'task_group':'audio','task':'tts','function':'SpeechSynthesizer','model':model,
                         'parameters':{'text_type':'PlainText','format':'pcm','sample_rate':16000,'rate':options['speed']},'input':{'text':text}}}
    timeout=options['timeoutMs']/1000
    audio=bytearray();deadline=time.monotonic()+timeout
    with connect(address,additional_headers=headers,open_timeout=min(timeout,8),close_timeout=2) as ws:
        ws.send(json.dumps(data))
        while time.monotonic()<deadline:
            msg=ws.recv(timeout=max(.1,deadline-time.monotonic()))
            done=False
            if isinstance(msg,bytes):audio.extend(msg)
            elif xf:
                body=json.loads(msg)
                if body.get('code')!=0:raise ValueError('讯飞合成失败')
                audio.extend(b64(body['data'].get('audio','')))
                done=body['data']['status']==2
            else:
                event=json.loads(msg)['header']['event']
                if event=='task-failed':raise ValueError('Sambert 合成失败')
                done=event=='task-finished'
            if len(audio)>MAX_AUDIO:raise ValueError('音频过大')
            if done:
                if not audio:raise ValueError('未收到音频')
                return pcm_wav(audio)
    raise ValueError('语音合成超时')

def synthesize(s,text,model,voice):
    kind=s['kind'];base=s['endpoint'].rstrip('/');token=s['token'];auth={'Authorization':'Bearer '+token}
    options=fields(kind)|s.get('options',{})
    timeout=options['timeoutMs']/1000
    request_json=partial(send,timeout=timeout)
    receive_audio=partial(read_audio,timeout=timeout)
    if kind in ('iflytek-tts','aliyun-sambert'):return stream_audio(s,text,model,voice)
    if kind=='qwen-tts':
        from vendor_services import qwen_base
        base=qwen_base(base,options)
    if kind=='compatible-tts' and options['voiceAuth']=='api-key':auth={'api-key':token}
    if kind in ('openai-tts','compatible-tts') and options.get('endpointMode')!='chat-completions-audio':
        payload={'input':text,'voice':voice,'model':model,'response_format':options['responseFormat'],'speed':options['speed']}
        if options['instructions']:payload['instructions']=options['instructions']
        return receive_audio(post(base,'/audio/speech',payload,auth))[0]
    if kind=='anthropic-tts':
        payload={'model':model,'max_tokens':options['maxTokens'],'system':f"Synthesize the supplied text using voice {voice} and return {options['responseFormat']} audio.",'messages':[{'role':'user','content':text}]}
        if options['speechMessages']:
            from provider_prompts import apply
            apply('anthropic',payload,options['speechMessages'],dict(voice=voice,text=text,audio_format=options['responseFormat']))
        req=post(base,'/messages',payload,
                 {'anthropic-version':options['apiVersion'],**(auth if options['authHeader']=='bearer' else {'x-api-key':token}),'Accept':'audio/*, application/json'})
        data,ctype=receive_audio(req)
        return audio_from_message(json.loads(data)) if ctype=='application/json' else data
    if kind=='mimo-tts' or options.get('endpointMode')=='chat-completions-audio':
        messages=[{'role':'assistant','content':text}]
        if options['instructions']:messages.insert(0,{'role':'user','content':options['instructions']})
        obj=request_json(post(base,'/chat/completions',{'model':model,'messages':messages,'audio':{'format':options['responseFormat'],'voice':voice},'stream':False},{'api-key':token} if kind=='mimo-tts' else auth))
        return b64(obj['choices'][0]['message']['audio']['data'])
    if kind=='qwen-tts':
        obj=request_json(post(base,'/services/aigc/multimodal-generation/generation',{'model':model,'input':{'text':text,'voice':voice,'language_type':'Auto'}},auth))
        return downloaded_audio(obj['output']['audio']['url'],base,timeout)
    if kind=='tencent-tts':
        response=send(tencent(s,'tts','TextToVoice','2019-08-23',{'Text':text,'SessionId':uuid.uuid4().hex,'VoiceType':int(voice),'ModelType':1,'Codec':'wav','SampleRate':16000,'Speed':options['speed']}))
        return b64(response['Response']['Audio'])
    if kind=='baidu-tts':
        token_base='https://aip.baidubce.com' if urllib.parse.urlsplit(base).hostname=='tsn.baidu.com' else base
        access=request_json(post(token_base,'/oauth/2.0/token',{'grant_type':'client_credentials','client_id':s['model'],'client_secret':token},form=True))['access_token']
        return receive_audio(post(base,'/text2audio',{'tex':text,'tok':access,'cuid':'manggo-replica','ctp':1,'lan':'zh','aue':6,'per':voice,'spd':options['speed']},form=True))[0]
    if kind=='youdao-tts':
        salt=uuid.uuid4().hex;ts=str(int(time.time()));q=text if len(text)<=20 else text[:10]+str(len(text))+text[-10:]
        sig=hashlib.sha256((s['model']+q+salt+ts+token).encode()).hexdigest()
        return receive_audio(post(base,'/ttsapi',{'q':text,'appKey':s['model'],'salt':salt,'curtime':ts,'sign':sig,'signType':'v3','voiceName':voice,'format':'wav','speed':options['speed']},form=True))[0]
    if kind=='volcengine-tts':
        obj=request_json(post(base,'/api/v1/tts',{'app':{'appid':s['model'],'token':token,'cluster':model or 'volcano_tts'},
                 'user':{'uid':'manggo-replica'},'audio':{'voice_type':voice,'encoding':'wav','speed_ratio':options['speed']},
                 'request':{'reqid':str(uuid.uuid4()),'text':text,'operation':'query'}},{'Authorization':'Bearer;'+token}))
        return b64(obj['data'])
    if kind=='doubao-tts':
        credentials={'X-Api-Key':token}
        if options['authMode']=='app':credentials={'X-Api-App-Id':s['model'],'X-Api-Access-Key':token}
        data,_=receive_audio(post(base,'/api/v3/tts/unidirectional/sse',{'user':{'uid':'manggo-replica'},'req_params':{'text':text,'speaker':voice,'audio_params':{'format':'pcm','sample_rate':16000,'speech_rate':options['speed']}}},
            {**credentials,'X-Api-Resource-Id':model or 'seed-tts-2.0','X-Api-Request-Id':str(uuid.uuid4()),'Accept':'text/event-stream'}))
        audio=bytearray()
        for line in data.splitlines():
            if line.startswith(b'data:'):
                event=json.loads(line[5:])
                if event.get('code',0) not in (0,20000000):raise ValueError('豆包合成失败')
                if event.get('data'):audio.extend(b64(event['data']))
        if not audio:raise ValueError('豆包未返回音频')
        return pcm_wav(audio)
    raise ValueError('不支持的语音服务')

def write_audio(data,path):
    try:
        with wave.open(io.BytesIO(data)) as wav:
            if not wav.getnframes():raise ValueError('返回音频为空')
        Path(path).write_bytes(data)
    except (EOFError,wave.Error):
        # Inputs such as MP3 may be returned by compatible servers. Decode only
        # a local pipe; never let demuxers open further URLs or files.
        result=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-protocol_whitelist','pipe','-i','pipe:0','-t','600','-ac','1','-ar','16000','-f','s16le','pipe:1'],
                              input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if result.returncode or not result.stdout:raise ValueError('服务未返回可播放的音频')
        Path(path).write_bytes(pcm_wav(result.stdout))
