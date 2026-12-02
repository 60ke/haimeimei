"""Bridge the verified native text plugin runtime to the existing translation engine choice."""
from urllib.parse import quote, unquote

from PyQt6.QtCore import QSignalBlocker

from plugin_runtime import translate_plugin
from plugins_ui import PluginCatalog

PREFIX = 'mplugin:'


def engine_id(plugin_id,service_id):
    return PREFIX+quote(plugin_id,safe='')+'/'+quote(service_id,safe='')


def populate_plugin_choices(settings):
    combo = settings.engine
    current = settings.preferences().get('engine', 'local')
    with QSignalBlocker(combo):
        for i in reversed(range(combo.count())):
            if str(combo.itemData(i)).startswith(PREFIX):
                combo.removeItem(i)
        for manifest in PluginCatalog().list():
            for service in manifest['services']:
                if service['kind'] == 'translation':
                    name = service.get('displayName') or service['id']
                    combo.addItem(f"{manifest['name']} · {name}", engine_id(manifest['id'], service['id']))
        if isinstance(current,str) and current.startswith(PREFIX) and combo.findData(current)<0:
            combo.addItem('已卸载的插件服务',current)
        combo.setCurrentIndex(max(0,combo.findData(current)))


def invoke_if_selected(config,text,source,target,*,original=None):
    engine=config.get('engine','local')
    if not isinstance(engine,str) or not engine.startswith(PREFIX):
        return None
    values=engine[len(PREFIX):].split('/')
    if len(values)!=2 or not all(values):
        raise ValueError('翻译插件配置无效，请重新选择服务')
    import os,sys,json
    def progress(value):
        print('MANGGO_PROGRESS '+json.dumps(value,ensure_ascii=False),file=sys.stderr,flush=True)
    return translate_plugin(unquote(values[0]),unquote(values[1]),text,source,target,
                            original=original,on_progress=progress if os.environ.get('MANGGO_PLUGIN_PROGRESS')=='1' else None)

def plugin_services(kind):
    items=[]
    for manifest in PluginCatalog().list():
        for service in manifest['services']:
            if service['kind']==kind:
                title=service.get('displayName',service['id'])
                items.append((manifest['name']+' · '+title,engine_id(manifest['id'],service['id'])))
    return items


def populate_service_choices(combo,kind,current):
    with QSignalBlocker(combo):
        wanted=current or combo.currentData()
        for index in reversed(range(combo.count())):
            if str(combo.itemData(index)).startswith(PREFIX):combo.removeItem(index)
        for name,identifier in plugin_services(kind):combo.addItem(name,identifier)
        if isinstance(wanted,str) and wanted.startswith(PREFIX) and combo.findData(wanted)<0:
            combo.addItem('已卸载的插件服务',wanted)
        index=combo.findData(wanted)
        if index>=0:combo.setCurrentIndex(index)


def split_id(identifier):
    if not isinstance(identifier,str) or not identifier.startswith(PREFIX):return None
    values=identifier[len(PREFIX):].split('/')
    if len(values)!=2 or not all(values):raise ValueError('插件服务标识无效')
    return tuple(unquote(s) for s in values)


def recognize_if_selected(cfg,path,tsv=False):
    import base64,csv,io,math
    from PIL import Image
    from plugin_runtime import invoke_plugin
    ids=split_id(cfg.get('ocr_engine'))
    if not ids:return None
    with Image.open(path) as image,io.BytesIO() as buffer:
        width,height=image.size
        image.save(buffer,'PNG')
        payload={'language':cfg.get('plugin_ocr_language','auto'),
                 'base64':base64.b64encode(buffer.getvalue()).decode(),
                 'image':{'pixelWidth':width,'pixelHeight':height}}
    answer=invoke_plugin(*ids,'ocr',payload)
    if not isinstance(answer,dict):raise ValueError('识别插件没有返回 OCR 结果')
    regions=answer.get('textRegions',[])
    text=answer.get('text','\n'.join(r.get('text','') for r in regions))
    if not tsv:return text
    out=io.StringIO()
    writer=csv.writer(out,delimiter='\t',lineterminator='\n')
    writer.writerow('level page_num block_num par_num line_num word_num left top width height conf text'.split())
    normalized=answer.get('coordinateSystem','normalized')!='pixels'
    for i,r in enumerate(regions[:10000],1):
        points=r.get('polygon',[])
        if not 3<=len(points)<=64:continue
        try:
            xs=[float(p['x'])*(width if normalized else 1) for p in points]
            ys=[float(p['y'])*(height if normalized else 1) for p in points]
            if not all(math.isfinite(x) for x in xs+ys):continue
            left=max(0,math.floor(min(xs)));right=min(width,math.ceil(max(xs)))
            top=max(0,math.floor(min(ys)));bottom=min(height,math.ceil(max(ys)))
            if right<=left or bottom<=top:continue
            writer.writerow([5,1,1,1,i,1,left,top,right-left,bottom-top,
                             round(float(r['confidence'])*100) if 'confidence' in r else -1,r.get('text','')])
        except (KeyError,TypeError,ValueError):continue
    return (text,out.getvalue()) if tsv=='both' else out.getvalue()


def synthesize_if_selected(identifier,text,path,language='auto'):
    import base64,subprocess,tempfile
    from pathlib import Path
    from plugin_runtime import invoke_plugin
    ids=split_id(identifier)
    if not ids:return False
    answer=invoke_plugin(*ids,'speech',{'text':text,'language':language})
    audio=base64.b64decode(answer['base64'],validate=True)
    if not audio:raise ValueError('语音插件没有返回音频')
    subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-protocol_whitelist','pipe',
                    '-i','pipe:0','-vn','-c:a','pcm_s16le','-y',str(path)],
                   input=audio,capture_output=True,check=True,timeout=30)
    return True


def add_word_if_selected(identifier,source,result,language='en',target='zh-CN'):
    from plugin_runtime import invoke_plugin
    ids=split_id(identifier)
    if not ids:return False
    labels={'en':'en-US','zh-CN':'zh-Hans','zh-TW':'zh-Hant','de':'de-DE','ja':'ja-JP','ko':'ko-KR'}
    invoke_plugin(*ids,'wordbook',{'request':{'sourceText':source.strip(),'translatedText':result,
                        'sourceLanguage':labels.get(language,language),'targetLanguage':labels.get(target,target),'translationResult':result}})
    return True


def run_selection_action(identifier,text,precheck=False):
    from plugin_runtime import invoke_plugin
    ids=split_id(identifier)
    if ids is None:return False if precheck else []
    result=invoke_plugin(*ids,'action',{'text':text},phase='precheck' if precheck else 'run')
    if precheck:return result is True
    manifest=PluginCatalog().metadata(ids[0])
    service=next(s for s in manifest['services'] if s['id']==ids[1] and s['kind']=='action')
    permissions=set(manifest.get('permissions',[]))|set(service.get('permissions',[]))
    methods={'copyToClipboard':None,'replaceSelectedText':None,'openWithDefaultBrowser':None,
             'openURI':'desktop.openURI','openPath':'desktop.openPath','revealFile':'desktop.reveal'}
    if not isinstance(result,list) or len(result)>16:raise ValueError('划词动作数量无效')
    for event in result:
        method=event.get('action') if isinstance(event,dict) else None
        if method not in methods or methods[method] and methods[method] not in permissions:
            raise ValueError('清单未授权此桌面操作')
        if not isinstance(event.get('value'),str) or len(event['value'])>1024**2:raise ValueError('桌面操作内容无效')
    return result
