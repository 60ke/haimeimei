"""Public per-provider options and their editor. Credentials stay in ServiceStore's vault."""
from PyQt6.QtWidgets import QCheckBox,QComboBox,QDoubleSpinBox,QFormLayout,QLineEdit,QSpinBox,QPlainTextEdit,QWidget

# Labels and parameter names are presented in the selected provider's own units.
LABELS={
 'showBalance':'显示余额','voice':'音色','cluster':'语音集群','thinkingLevel':'思考等级','volcAction':'识别模式','timeoutMs':'超时（毫秒）','endpointMode':'语音接口','voiceAuth':'语音认证','qwenRegion':'服务区域','strict':'严格翻译','rejectFallback':'禁止领域回退','promptMessages':'翻译消息','ocrMessages':'识别消息','speechMessages':'语音消息','authMode':'认证模式','region':'服务区域','projectId':'项目 ID','action':'识别接口','scene':'翻译场景','contentType':'文本格式',
 'modelCategory':'模型类别','context':'翻译上下文','modelType':'翻译模型','domain':'领域','vocabId':'术语表 ID',
 'translationMode':'翻译模式','detectDirection':'检测文字方向','endpoint':'识别接口','probability':'返回置信度',
 'rotation':'自动旋转图片','recognitionMode':'识别模式','temperature':'温度','reasoningEffort':'推理强度',
 'maxTokens':'最大输出 Token','apiVersion':'接口版本','authHeader':'认证方式','workspaceId':'业务空间 ID',
 'thinkingType':'思考模式','systemPrompt':'系统提示词','ocrPrompt':'识别提示词','speed':'语速',
 'instructions':'声音指令','responseFormat':'音频格式','model':'翻译模型','streamOutput':'流式响应',
}
REGION={'tencent':'ap-guangzhou','tencent-ocr':'ap-guangzhou','tencent-tts':'ap-guangzhou',
        'volcengine':'cn-north-1','volcengine-ocr':'cn-north-1'}
SPEED={'openai-tts':1.0,'compatible-tts':1.0,'tencent-tts':0.0,'youdao-tts':1.0,'iflytek-tts':50,
       'baidu-tts':5,'volcengine-tts':1.0,'aliyun-sambert':1.0,'doubao-tts':0}
SPEED_LIMITS={'tencent-tts':(-2,6),'iflytek-tts':(0,100),'baidu-tts':(0,15),'doubao-tts':(-50,100),
              'youdao-tts':(.5,2),'volcengine-tts':(.2,3),'aliyun-sambert':(.5,2)}
CHOICES={
 'thinkingLevel':['','minimal','low','medium','high'],'volcAction':['OCRNormal','MultiLanguageOCR'],'voiceAuth':['bearer','api-key'],'endpointMode':['audio-speech','chat-completions-audio'],'qwenRegion':['cn-beijing','ap-southeast-1','us-east-1','eu-central-1','ap-northeast-1'],'authMode':['token','app'],'recognitionMode':['auto','document','formula'],'action':['GeneralBasicOCR','GeneralAccurateOCR','GeneralFastOCR','GeneralHandwritingOCR','EnglishOCR'],
 'modelType':['prefer_quality_optimized','quality_optimized','latency_optimized'],
 'translationMode':['general','largeModel','field'],'contentType':['plain','html'],'reasoningEffort':['','low','medium','high'],
 'thinkingType':['','disabled','enabled'],'authHeader':['x-api-key','bearer'],'responseFormat':['wav','mp3','aac','flac','opus'],
}
def fields(kind):
    from vendor_services import MODELS
    options={"timeoutMs":30000}
    if kind in {*MODELS,'openai','anthropic','gemini'}:
        if kind!='qwen-mt':options.update(systemPrompt='',ocrPrompt='',promptMessages=[],ocrMessages=[])
        if kind not in ('anthropic','qwen-mt'):
            options['temperature']={'kimi':.6,'mimo':.3,'qwen':.1,'zhipu':.2}.get(kind,0.0)
        if kind in ('openai','deepseek','aihubmix'):options['reasoningEffort']=''
        if kind in ('qwen','kimi','mimo','deepseek'):options['thinkingType']='disabled'
        if kind in ('qwen','qwen-mt'):options['workspaceId']=''
        options['streamOutput']=False
    if kind=='anthropic-tts':options['speechMessages']=[]
    if kind=='anthropic-tts':options['responseFormat']='wav'
    if kind in ('qwen','qwen-mt','qwen-tts'):options['qwenRegion']='cn-beijing'
    if kind=='compatible-tts':options.update(endpointMode='audio-speech',voiceAuth='bearer')
    if kind in ('anthropic','anthropic-tts'):options.update(maxTokens=4096,apiVersion='2023-06-01',authHeader='x-api-key')
    if kind=='gemini':options['thinkingLevel']=''
    if kind=='volcengine-ocr':options['volcAction']='OCRNormal'
    if kind=='volcengine-tts':options['cluster']='volcano_tts'
    from vendor_speech import TTS
    if kind in TTS and kind!='aliyun-sambert':options['voice']=TTS[kind][3]
    if kind in ('aihubmix','deepseek','kimi','deepl'):options['showBalance']=False
    if kind in REGION:options['region']=REGION[kind]
    if kind in SPEED:options['speed']=SPEED[kind]
    if kind in ('openai-tts','compatible-tts','mimo-tts'):options.update(instructions='',responseFormat='wav')
    options.update({
        'google':{'model':''},'tencent':{'projectId':0},'tencent-ocr':{'action':'GeneralBasicOCR'},
        'alibaba':{'scene':'general'},'baidu':{'translationMode':'general','domain':''},
        'youdao':{'domain':'general','vocabId':'','strict':False,'rejectFallback':False},'transmart':{'contentType':'plain','modelCategory':''},
        'baidu-ocr':{'endpoint':'general','detectDirection':True},
        'doubao-tts':{'authMode':'token'},'simpletex':{'authMode':'token','endpoint':'simpletex_ocr','rotation':False,'recognitionMode':'auto'},
        'zhipu-ocr':{'probability':False},'deepl':{'context':'','modelType':'prefer_quality_optimized'},
    }.get(kind,{}))
    return options

def bounds(kind,key):
    if key=='timeoutMs':return 100,600000
    if key=='temperature':return 0,2
    if key=='speed':return SPEED_LIMITS.get(kind,(.25,4))
    return (1,128000) if key=='maxTokens' else (0,2147483647)

def clean(kind,value):
    if not isinstance(value,dict):raise ValueError('高级设置格式无效')
    values={}
    for key,default in fields(kind).items():
        if key not in value:continue
        item=value[key]
        if isinstance(default,list):
            from provider_prompts import validate
            validate(item)
        elif isinstance(default,bool):
            if type(item) is not bool:raise ValueError('无效选项 '+LABELS[key])
        elif isinstance(default,(int,float)):
            if type(item) not in (int,float) or (type(default) is int and type(item) is not int):raise ValueError('无效数值 '+LABELS[key])
            low,high=bounds(kind,key)
            if not low<=item<=high:raise ValueError('数值超出范围 '+LABELS[key])
        else:
            if type(item) is not str or len(item)>16384 or (key in CHOICES and item not in CHOICES[key]):raise ValueError('无效选项 '+LABELS[key])
        if item!=default:values[key]=item
    return values

class OptionEditor(QWidget):
    def __init__(self):
        super().__init__()
        self.form=QFormLayout(self)
        self.widgets={}
    def reset(self,kind,saved,purpose='translation'):
        while self.form.rowCount():self.form.removeRow(0)
        self.widgets={};self.kind=kind;self.inactive={}
        hidden={'translation':{'ocrPrompt','ocrMessages'},'ocr':{'systemPrompt','promptMessages'},'speech':set()}[purpose]
        for key,default in fields(kind).items():
            if key=='timeoutMs':continue
            if key in hidden:
                if key in saved:self.inactive[key]=saved[key]
                continue
            value=saved.get(key,default)
            if type(default) is list:
                from provider_prompts import PromptEditor
                w=PromptEditor(value)
            elif key=='voice':
                from voice_presets import VOICES
                w=QComboBox();w.setEditable(True);w.addItems(VOICES.get(kind,[default]));w.setCurrentText(value)
            elif key in CHOICES:
                w=QComboBox();w.addItems(CHOICES[key]);w.setCurrentText(value)
            elif type(default) is bool:
                w=QCheckBox();w.setChecked(value)
            elif type(default) in (int,float):
                w=QSpinBox() if type(default) is int else QDoubleSpinBox()
                w.setRange(*bounds(kind,key));w.setValue(value)
                if type(default) is float:w.setSingleStep(.1)
            elif key in ('systemPrompt','ocrPrompt','instructions'):
                w=QPlainTextEdit();w.setMaximumHeight(70);w.setPlainText(value)
            else:
                w=QLineEdit(value)
            self.widgets[key]=w;self.form.addRow(LABELS[key],w)
    def values(self):
        def read(w):
            from provider_prompts import PromptEditor
            if isinstance(w,PromptEditor):return w.values()
            if isinstance(w,QComboBox):return w.currentText()
            if isinstance(w,QCheckBox):return w.isChecked()
            if isinstance(w,(QDoubleSpinBox,QSpinBox)):return w.value()
            if isinstance(w,QPlainTextEdit):return w.toPlainText()
            return w.text()
        return clean(self.kind,self.inactive|{k:read(w) for k,w in self.widgets.items()})

def stream_text(lines,kind,report=None):
    import json
    chunks=[]
    for line in lines:
        if not line.startswith(b'data:'):continue
        data=line[5:].strip()
        if not data or data==b'[DONE]':continue
        item=json.loads(data)
        before=len(chunks)
        if kind=='anthropic':
            if item.get('type')=='content_block_delta':chunks.append(item['delta'].get('text',''))
        elif kind=='gemini':
            for candidate in item.get('candidates',[])[:1]:
                chunks.extend(p.get('text','') for p in candidate.get('content',{}).get('parts',[]) if not p.get('thought'))
        else:
            for choice in item.get('choices',[])[:1]:chunks.append(choice.get('delta',{}).get('content') or '')
        if report:
            for chunk in chunks[before:]:
                if chunk:report(chunk)
    if not chunks or not ''.join(chunks).strip():raise ValueError('流式服务没有返回文本')
    return ''.join(chunks)

def bounded_lines(response,limit=8*1024*1024):
    while limit>=0:
        line=response.readline(limit+1)
        if not line:return
        limit-=len(line)
        if limit<0:raise ValueError('流式响应过大')
        yield line
