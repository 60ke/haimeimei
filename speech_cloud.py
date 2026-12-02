"""OpenAI-compatible text-to-speech using an explicitly selected service."""
import json
import urllib.request
import wave
from pathlib import Path
from network import opener
from services_ui import NoRedirect, ServiceStore
from backup_tools import atomic_write

def settings(directory):
    path=Path(directory)/'speech-output.json'
    return json.loads(path.read_text()) if path.is_file() else {}

def synthesize(text,path,directory,*,service_override=None):
    cfg=settings(directory)
    if service_override is None and cfg.get('service')=='ordered':
        from service_order import run
        return run(directory,'speech',lambda ident:synthesize(text,path,directory,service_override=ident))
    if service_override is not None:
        if service_override=='':
            from speech_service import SpeechStore,synthesize as system_speech
            voice=next((s for s in SpeechStore(directory).list() if s['enabled']),None)
            if not voice:raise ValueError('没有启用的系统音色')
            return system_speech(text,path,voice['voice'],voice['speed'])
        cfg=dict(cfg,service=service_override)

    from plugin_choice import synthesize_if_selected
    if synthesize_if_selected(cfg.get('service',''),text,path):return
    service=ServiceStore(directory).load(cfg['service'])
    from vendor_speech import TTS,synthesize as render,write_audio
    from vendor_speech import ACCOUNT_LABELS
    k=service['kind'];options=service.get('options',{})
    model,voice=TTS[k][2:] if k in TTS else ('tts-1','alloy')
    default_model=options.get('cluster',model) if k in ACCOUNT_LABELS or k=='openai' else service['model'] or model
    default_voice=options.get('voice',voice)
    if service_override is not None:cfg.update(model=default_model,voice=default_voice)
    else:
        cfg.setdefault('model',default_model);cfg.setdefault('voice',default_voice)
    if service['kind'] in TTS:
        from services_ui import validate
        validate(service)
        write_audio(render(service,text,cfg['model'],cfg['voice']),path)
        return
    if service['kind']!='openai' :raise ValueError('当前服务未配置 OpenAI 兼容接口')
    endpoint=service['endpoint'].rstrip('/').removesuffix('/chat/completions')
    req=urllib.request.Request(endpoint+'/audio/speech',
        json.dumps({'input':text,'model':cfg['model'],'voice':cfg['voice'],'response_format':'wav'}).encode(),
        {'Content-Type':'application/json','Authorization':'Bearer '+service['token']})
    with opener(NoRedirect()).open(req,timeout=options.get('timeoutMs',30000)/1000) as response:
        data=response.read(32*1024*1024+1)
    if len(data)>32*1024*1024:raise ValueError('语音响应超过 32 MiB')
    import io
    try:
        with wave.open(io.BytesIO(data)) as audio:
            if not audio.getnframes():raise ValueError('返回的音频为空')
    except (wave.Error,EOFError):raise ValueError('服务未返回有效的 WAV 音频') from None
    Path(path).write_bytes(data)

def configure(parent,directory):
    from PyQt6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit
    cfg=settings(directory);dialog=QDialog(parent);dialog.setWindowTitle('朗读输出')
    form=QFormLayout(dialog)
    engine=QComboBox();engine.addItem('系统 TTS','')
    from vendor_speech import TTS
    from services_ui import ServicesDialog
    store=ServiceStore(directory)
    def refresh():
        selected=engine.currentData()
        engine.clear();engine.addItem('系统 TTS','');engine.addItem('按启用顺序调用','ordered')
        for service in store.list():
            if service['kind']=='openai' or service['kind'] in TTS:
                engine.addItem(service['name'],service['id'])
        engine.setCurrentIndex(max(0,engine.findData(selected)))
    refresh()
    from plugin_choice import populate_service_choices
    populate_service_choices(engine,'speech',cfg.get('service',''))
    engine.setCurrentIndex(max(0,engine.findData(cfg.get('service',''))))
    form.addRow('服务',engine)
    model=QLineEdit(cfg.get('model','tts-1'));form.addRow('语音模型',model)
    voice=QLineEdit(cfg.get('voice','alloy'));form.addRow('音色',voice)
    def apply_defaults():
        ident=engine.currentData()
        entry=next((s for s in store.list() if s['id']==ident),{})
        mode=entry.get('kind','')
        if mode in TTS:
            from vendor_speech import ACCOUNT_LABELS
            opt=store.load(ident).get('options',{})
            model.setText(opt.get('cluster',TTS[mode][2]) if mode in ACCOUNT_LABELS else entry['model'] or TTS[mode][2])
            voice.setText(opt.get('voice',TTS[mode][3]))
    engine.currentIndexChanged.connect(apply_defaults)
    from PyQt6.QtWidgets import QPushButton
    add=QPushButton('管理内置语音服务');form.addRow(add)
    def manage():
        sub=ServicesDialog(store,refresh,dialog,purpose="speech")
        sub.setWindowTitle("管理语音服务");sub.exec()
        from plugin_choice import populate_service_choices
        populate_service_choices(engine,'speech',engine.currentData())
    add.clicked.connect(manage)
    from service_order import OrderDialog
    order=QPushButton('服务顺序');form.addRow(order)
    order.clicked.connect(lambda:OrderDialog(directory,'speech',engine.currentData(),dialog).exec())
    hint=QLabel('可选择内置云语音、已安装插件或已配置的 OpenAI 兼容服务。');form.addRow(hint)
    # Existing services without a dedicated preset retain their saved voice/model.
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
    def save():
        record=next((s for s in store.list() if s['id']==engine.currentData()),{})
        if record.get('kind') in ('openai','anthropic-tts','openai-tts','compatible-tts','mimo-tts','qwen-tts') and not (model.text().strip() and voice.text().strip()):
            hint.setText('请填写语音模型和音色');return
        value=dict(service=engine.currentData(),model=model.text().strip(),voice=voice.text().strip())
        atomic_write(Path(directory)/'speech-output.json',json.dumps(value).encode());dialog.accept()
    buttons.accepted.connect(save);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
    return dialog.exec()
