"""Detect uncertain Latin-script input using local profiles or a configured cloud provider."""
import ctypes
import functools
import re
from pathlib import Path
from languages import CODES,infer

@functools.lru_cache(maxsize=1)
def profiles():
    path=Path('/usr/share/libexttextcat')
    try:
        lib=ctypes.CDLL('libexttextcat-2.0.so.0')
        lib.special_textcat_Init.argtypes=[ctypes.c_char_p,ctypes.c_char_p]
        lib.special_textcat_Init.restype=ctypes.c_void_p
        lib.textcat_Classify.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_size_t]
        lib.textcat_Classify.restype=ctypes.c_char_p
        handle=lib.special_textcat_Init(str(path/'fpdb.conf').encode(),(str(path)+'/').encode())
        if handle:
            import atexit
            lib.textcat_Done.argtypes=[ctypes.c_void_p]
            atexit.register(lib.textcat_Done,handle)
            return lib,handle
    except OSError:pass
    return None

def short_tag(tag):
    return {'zh-Hans':'zh-CN','zh-Hant':'zh-TW','zh':'zh-CN','zh-TW':'zh-TW'}.get(tag,tag.partition('-')[0])

def detect(text,cfg,enabled,directory):
    fallback=infer(text,cfg.get('source','en'),enabled)
    if re.search(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7ff\u0400-\u052f\u0600-\u06ff\u0e00-\u0e7f]',text):
        return fallback
    sample=text.strip()[:1200]
    if len(sample)>=25 and (classifier:=profiles()):
        lib,handle=classifier
        data=sample.encode()
        match=re.findall(r'\[([^]]+)\]',lib.textcat_Classify(handle,data,len(data)).decode())
        if len(match)==1:
            tag=short_tag(match[0].split('--')[0])
            if tag in enabled:return tag
    if cfg.get('online_detection') and cfg.get('detector_id') and sample:
        from services_ui import ServiceStore
        from vendor_services import post,send
        try:
            service=ServiceStore(directory).load(cfg['detector_id'])
            kind,token,base=service['kind'],service['token'],service['endpoint']
            if kind=='google':
                reply=send(post(base,'/language/translate/v2/detect',{'q':sample},{'X-Goog-Api-Key':token}))
                tag=reply['data']['detections'][0][0]['language']
            elif kind=='bing':
                headers={'Ocp-Apim-Subscription-Key':token}
                if service['model']:headers['Ocp-Apim-Subscription-Region']=service['model']
                reply=send(post(base,'/detect?api-version=3.0',[{'Text':sample}],headers))
                tag=reply[0]['language']
            else:return fallback
            tag=short_tag(tag)
            if tag in enabled:return tag
        except (OSError,ValueError,KeyError,IndexError,TypeError):pass
    return fallback

def configure(settings,card,cfg):
    from services_ui import ServiceStore
    from PyQt6.QtCore import QSignalBlocker
    settings.check(card,'使用在线语种识别','online_detection',cfg)
    options=[('选择已配置的 Google 或 Bing 服务','')]
    box=settings.combo(card,'语种识别服务','detector_id',options,cfg)
    def refresh():
        with QSignalBlocker(box):
            box.clear();box.addItem(*options[0])
            for row in ServiceStore(settings.directory).list():
                if row['kind'] in ('google','bing'):box.addItem(row['name'],row['id'])
            box.setCurrentIndex(max(0,box.findData(settings.preferences().get('detector_id',''))))
    settings.tree.currentItemChanged.connect(lambda *_:refresh())
    refresh()
