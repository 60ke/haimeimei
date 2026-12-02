"""Bidirectional basic settings from the Manggo 1.3.11 public export dialog."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import tempfile
import zipfile
import uuid

FIELDS={
    'appearance/accentColor':'ui_accent','appearance/fontSizeMode':'ui_font_size','appearance/themeMode':'ui_theme',
    'translation/window/inputAreaHidden':'hide_source','translation/window/languageBarHidden':'hide_languages',
    'translation/window/pinnedByDefault':'pinned','translation/window/autoResize':'auto_window_size',
    'translation/inputWindow/closeOnFocusOut':'close_on_blur','translation/inputWindow/rememberSource':'remember_source',
    'translation/inputWindow/positionMode':'input_position','translation/selectionWindow/positionMode':'selection_position',
    'translation/renderMarkdown':'render_markdown','translation/smartLineBreakRemoval':'join_lines',
    'translation/splitCamelCase':'split_lower_camel','translation/splitPascalCase':'split_upper_camel',
    'translation/splitSnakeCase':'split_underscore','translation/splitKebabCase':'split_hyphen',
    'translation/showPreprocessedSource':'show_preprocessed','ocr/autoCopy':'ocr_auto_copy',
    'ocr/resultPanelVisible':'ocr_panel','ocr/smartLineBreakRemoval':'ocr_join_lines',
    'network/proxy/mode':'proxy_mode','translation/onlineLanguageDetection':'online_detection',
    'ocr/closeOnFocusOut':'ocr_close_on_blur','ocr/autoMergeParagraphs':'ocr_merge_paragraphs',
    'services/usageRegion':'usage_region','tray/clickAction':'tray_action','startup/openSettings':'open_settings_on_start',
    'shortcuts/disabledInFullscreenApplications':'disable_fullscreen_shortcuts',
    'selectionAssistant/horizontalOffset':'selection_dx','selectionAssistant/verticalOffset':'selection_dy',
    'selectionAssistant/mouseDoubleClickEnabled':'selection_double','translation/autoCopyContent':'copy_result_mode',
}
GROUPS={
    'screenshot':{'crosshairGuides':'crosshair','magnifier':'magnifier','resizeHandles':'resizeHandles',
                  'colorFormat':'colorFormat'},
    'screenshotEffects':{k:k for k in ('roundedCorners','cornerRadius','shadow','shadowSize')},
    'annotationStyle':{k:k for k in ('annotationColor','fillColor','fillEnabled','fontSize','strokeWidth','mosaicBlockSize')},
    'imageExport':{'quickSave':'quickSave','filenameTemplate':'filenameTemplate','closeAfterExport':'closeAfter','saveFormat':'format','copyAsFile':'asFile'}
}
def scalar(item):
    typ=item.get('type')
    value=item.get('value')
    if {'boolean':bool,'integer':int,'string':str,'object':dict}.get(typ) is not type(value):
        raise ValueError('原版设置字段类型无效')
    return value

def read(archive,info,requested):
    if info.get('formatVersion')!=1 or info.get('application')!='Manggo':
        raise ValueError('无法识别原版归档')
    package={'compatibleSubset':True}
    if 'services' in requested and info.get('contents',{}).get('serviceConfigurations'):
        from original_service_backup import read as read_services
        rows,meta,notices=read_services(archive)
        package.update(meta,services=rows,serviceNotices=notices)
    if 'history' in requested and info.get('contents',{}).get('history'):
        from original_history import read as read_history
        package['history']=read_history(archive)
    if 'plugins' in requested and info.get('contents',{}).get('installedPlugins'):
        from original_plugin_backup import read_plugins
        package['plugins']=read_plugins(archive)
    if 'glossary' in requested and info.get('contents',{}).get('glossary'):
        from glossary_terms import read_rows,serialize
        document=json.loads(archive.read('translation-glossary.json'))
        rows=[]
        for entry in document.get('entries') or []:
            rows.append([entry['source'],entry['target'],from_tag(entry['sourceLanguage']),
                         from_tag(entry['targetLanguage']),str(int(entry.get('enabled',True)))])
        package['glossary']=''.join('\t'.join(row)+'\n' for row in serialize(read_rows(rows))).encode()
        package['glossaryEnabled']=bool(document.get('enabled'))
    if 'base' not in requested or not info.get('contents',{}).get('basicSettings'):
        if any(key in package for key in ('glossary','plugins','history','services')):return package
        raise ValueError('请选择原版 ZIP 中包含的内容')
    doc=json.loads(archive.read('settings.json'))
    if doc.get('formatVersion')!=1:raise ValueError('原版设置版本无效')
    rows=doc['settings']
    cfg={key:scalar(rows[name]) for name,key in FIELDS.items() if name in rows}
    for group,mapping in GROUPS.items():
        subset={key:scalar(rows['screenshot/'+name]) for name,key in mapping.items() if 'screenshot/'+name in rows}
        if subset:cfg[group]=subset
    package['base']=cfg
    return package

def from_tag(value):
    from languages import CODES
    if not value or value=='*':return '*'
    tag=value.replace('_','-')
    alias={'zh-Hans':'zh-CN','zh-Hant':'zh-TW'}
    lang=alias.get(tag,tag)
    if lang in CODES:return lang
    short=tag.partition('-')[0]
    if short in CODES:return short
    raise ValueError('未识别的原版语言标记：'+value)

def native_tag(value):
    from languages import REFERENCE_TAGS
    if value=='*':return ''
    return REFERENCE_TAGS.get(value,value)


def create(filename,config,folder=None,sections=('base',),data_dir=None):
    sections=set(sections)&{'base','glossary','plugins','history','services'}
    if not sections:raise ValueError('原版兼容 ZIP 可导出基础设置或术语库')
    entries={}
    def add(key,value):
        typ={bool:'boolean',int:'integer',str:'string'}.get(type(value))
        if typ:entries[key]={'type':typ,'value':value}
    for key,name in FIELDS.items():
        if name in config:add(key,config[name])
    for group,mapping in GROUPS.items():
        for name,key in mapping.items():
            if key in config.get(group,{}):add('screenshot/'+name,config[group][key])
    manifest={'application':'Manggo','applicationVersion':'1.3.11','formatVersion':1,
              'exportedAt':datetime.now(timezone.utc).isoformat(),
              'contents':{'basicSettings':'base' in sections,'serviceConfigurations':'services' in sections,'installedPlugins':'plugins' in sections,'history':'history' in sections,'glossary':'glossary' in sections}}
    notices=[]
    with tempfile.NamedTemporaryFile(dir=Path(filename).parent,delete=False) as tmp:
        try:
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('manifest.json',json.dumps(manifest))
                if 'base' in sections:archive.writestr('settings.json',json.dumps({'formatVersion':1,'settings':entries},ensure_ascii=False))
                if 'services' in sections:
                    from original_service_backup import write as write_services
                    notices=write_services(archive,folder)
                if 'plugins' in sections:
                    from original_plugin_backup import write_plugins
                    write_plugins(archive,data_dir)
                if 'history' in sections:
                    from original_history import write as write_history
                    write_history(archive,data_dir)
                if 'glossary' in sections:
                    from glossary_terms import load
                    terms=[{'id':str(uuid.uuid4()),'sourceLanguage':native_tag(src),'targetLanguage':native_tag(dst),
                            'source':word,'target':value,'enabled':on}
                           for (word,src,dst),(value,on) in load(folder).items()]
                    archive.writestr('translation-glossary.json',json.dumps({'enabled':config.get('glossary_enabled',True),'entries':terms},ensure_ascii=False))
            tmp.flush()
            os.replace(tmp.name,filename)
        finally:Path(tmp.name).unlink(missing_ok=True)
    return notices
