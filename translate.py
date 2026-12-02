#!/usr/bin/python3
"""KDE actions for 韩梅梅. SPDX-License-Identifier: GPL-3.0-or-later"""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageStat

HOME = Path.home()
MODELS = HOME / '.local/share/manggo-replica/offline'
DATA = HOME / '.local/share/manggo-replica'
DEPS = HOME / '.local/lib/manggo-replica/deps/usr'
ENV = dict(os.environ, PATH=f"{DEPS}/bin:{os.environ['PATH']}", LD_LIBRARY_PATH=str(DEPS/'lib/x86_64-linux-gnu'), GGML_BACKEND_PATH=str(DEPS/'lib/x86_64-linux-gnu/ggml/backends0/libggml-cpu-alderlake.so'))
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', HOME / '.config')) / 'manggo-replica'
ACTIONS = {
    'local': '输入翻译', 'field': '输入框快捷转译', 'local-selection': '划词翻译',
    'translate-copy': '划词翻译并复制', 'replace': '划词翻译并替换', 'speak': '划词朗读',
    'voice': '语音输入', 'capture': '选区截图', 'pin': '贴图', 'capture-copy': '截图并复制',
    'ocr': '截图识别', 'shot': '截图翻译', 'overlay': '原图翻译',
    'barcode': '识别二维码和条形码', 'ocr-copy': '截图识别并复制', 'shot-copy': '截图翻译并复制',
    'document': '文档文本翻译', 'stitch': '拼接滚动截图', 'glossary': '编辑术语库',
    'paste': '粘贴', 'history': '历史记录', 'preferences': '扩展动作设置',
}

def run(args, **kwargs):
    return subprocess.run(list(map(str,args)), env=ENV, check=True, **kwargs)

def dialog(*args):
    p=subprocess.run(['kdialog','--title','韩梅梅',*map(str,args)],capture_output=True,text=True)
    if p.returncode: raise SystemExit(0)
    return p.stdout.rstrip('\n')

PRIMARY=Path(__file__).resolve().parent/"build/primary"

def selected():
    text=run([PRIMARY,'--read'],capture_output=True,text=True,timeout=4).stdout
    if not text.strip(): raise ValueError('请在原应用先选中文字')
    return text

def copy(text):
    from PyQt6.QtDBus import QDBusConnection,QDBusMessage
    message=QDBusMessage.createMethodCall('org.kde.klipper','/klipper','org.kde.klipper.klipper','setClipboardContents')
    message.setArguments([text])
    reply=QDBusConnection.sessionBus().call(message)
    if reply.type()==QDBusMessage.MessageType.ErrorMessage:raise RuntimeError(reply.errorMessage())

def prefs():
    p=CONFIG/'settings.json'
    return json.loads(p.read_text()) if p.exists() else {}

def translate(text, source_override=None, target_override=None,*,engine_override=None):
    cfg=prefs()
    if engine_override is not None:cfg={**cfg,'engine':engine_override}
    if cfg.get('engine')=='ordered':
        from service_order import run as try_services
        return try_services(CONFIG,'translation',lambda ident:translate(text,source_override,target_override,engine_override=ident))
    if cfg.get('engine')=='ecdict':
        from english_dictionary import lookup
        return lookup(text)
    from translation_preferences import preprocess
    original=text
    text=preprocess(text,cfg)
    lang=cfg.get('target','auto')
    from languages import CODES, infer
    from language_options import enabled_codes
    enabled=enabled_codes(cfg)
    from language_detection import detect
    source=source_override if source_override in CODES else detect(text,cfg,enabled,CONFIG)
    target=('en' if source.startswith('zh') else 'zh-CN') if lang=='auto' else lang
    if lang=='auto' and target not in enabled:
        target=next((code for code in enabled if code!=source),enabled[0])
    if target_override in CODES:
        target=target_override
    alternate=cfg.get("secondary_target", "auto")
    if source==target and target_override in (None,"auto") and alternate not in ("auto",source):
        target=alternate
    from services_ui import invoke_if_selected as invoke_service
    from plugin_choice import invoke_if_selected,split_id
    if split_id(cfg.get("engine")):
        return invoke_if_selected(cfg,text,source,target,original=original)
    from glossary_terms import matching
    terms=matching(CONFIG, source, target) if cfg.get("glossary_enabled",True) else {}
    pattern='|'.join(re.escape(k) for k in sorted(terms,key=len,reverse=True))
    pieces=re.split('('+pattern+')',text) if pattern else [text]
    result=[]
    for piece in pieces:
        if piece in terms or not piece.strip():
            result.append(terms.get(piece,piece));continue
        service_result=invoke_service(cfg,piece,source,target)
        if service_result is not None:
            result.append(service_result);continue
        if cfg.get('engine','local')=='local':
            if source==target:
                result.append(piece);continue
            languages={'zh-CN':'zh','en':'en'}
            if source not in languages or target not in languages:raise ValueError('本地模型支持中英互译，其他语言请在服务设置中选择支持该语种的在线服务')
            worker=Path(__file__).resolve().with_name('offline.py')
            python=HOME/'.local/lib/manggo-replica/ml/bin/python'
            result.append(run([python,worker,languages[source],languages[target]],input=piece,capture_output=True,text=True,timeout=240).stdout)
            continue
        # The public service limits each query to 500 UTF-8 bytes.
        while piece:
            end=min(len(piece),450)
            while len(piece[:end].encode())>450:end-=1
            if end<len(piece):
                cuts=list(re.finditer(r'[。！？.!?\n]|\s+',piece[:end]))
                if cuts:end=cuts[-1].end()
            part,piece=piece[:end],piece[end:]
            if source==target:result.append(part);continue
            url='https://api.mymemory.translated.net/get?'+urllib.parse.urlencode({'q':part,'langpair':source+'|'+target})
            from network import opener
            with opener(config=cfg).open(url,timeout=20) as response:data=json.load(response)
            if str(data.get('responseStatus'))!='200' or data.get('quotaFinished'):raise ValueError(str(data.get('responseDetails') or '在线翻译配额已用完'))
            import html
            result.append(html.unescape(data['responseData']['translatedText']))
    return ''.join(result)

def recognize(path,tsv=False,*,engine_override=None):
    cfg=prefs()
    if engine_override is not None:cfg={**cfg,'ocr_engine':engine_override}
    if cfg.get('ocr_engine')=='ordered':
        from service_order import run as try_services
        return try_services(CONFIG,'ocr',lambda ident:recognize(path,tsv,engine_override=ident))
    engine=cfg.get('ocr_engine','paddle')
    if engine.startswith('mplugin:'):
        from plugin_choice import recognize_if_selected
        result=recognize_if_selected(cfg,path,tsv=tsv)
    elif engine.startswith('service:'):
        from service_regions import recognize_file
        result=recognize_file(CONFIG,engine[8:],path,tsv,cfg.get('ocr_api_language','auto'))
    elif engine=='paddle':
        import paddle_recognize
        result=paddle_recognize.recognize(path,tsv,cfg.get('paddle_language','auto'))
    else:
        cmd=['tesseract',path,'stdout','--tessdata-dir',MODELS/'tessdata','-l',prefs().get('ocr_language','chi_sim+eng')]
        if tsv:cmd.extend(['-c','tessedit_create_tsv=1'])
        result=run(cmd,capture_output=True,text=True,timeout=90).stdout.strip()
    if not tsv and cfg.get("ocr_join_lines"):
        from translation_preferences import preprocess
        result=preprocess(result, {"join_lines":True})
    return result

def capture(path):
    from capture_tools import select_capture
    if not select_capture(path):raise SystemExit(0)
    if not path.exists():raise SystemExit(0)
    from records import RecordStore
    RecordStore().add_image(path,'screenshot')
    if prefs().get('save_captures'):
        import shutil
        directory=DATA/'captures';directory.mkdir(mode=0o700,exist_ok=True)
        shutil.copyfile(path,directory/f'{time.time_ns()}.png')

def overlay(path,dest):
    im=Image.open(path).convert('RGB')
    groups={}
    for r in csv.DictReader(io.StringIO(recognize(path,True)),delimiter='\t'):
        if r['level']=='5' and (r.get('text') or '').strip():groups.setdefault((r['block_num'],r['par_num'],r['line_num']),[]).append(r)
    if not groups:raise ValueError('图片中没有识别到文字')
    fontfile=run(['fc-match','-f','%{file}','sans:lang=zh'],capture_output=True,text=True).stdout
    source_lines, translated_lines = [], []
    from overlay_layout import paragraphs,fit
    for block in paragraphs(groups.values(),prefs().get('ocr_merge_paragraphs',True)):
        x,y,right,bottom=block['box']
        source_line=' '.join(block['lines'])
        t=translate(source_line)
        source_lines.append(source_line)
        translated_lines.append(t)
        font,lines,step=fit(t,fontfile,block['height'],max(1,right-x),max(1,bottom-y))
        patch=Image.new('RGB',(max(1,right-x),max(1,bottom-y)),'white')
        painter=ImageDraw.Draw(patch)
        for index,line in enumerate(lines):
            painter.text((0,index*step),line,font=font,fill='black',anchor='lt')
        im.paste(patch,(x,y))
    im.save(dest)
    from records import RecordStore
    RecordStore().add("\n".join(source_lines), "\n".join(translated_lines), "image-translation")

def stitch(paths,dest):
    image=Image.open(paths[0]).convert('RGB')
    for path in paths[1:]:
        nxt=Image.open(path).convert('RGB')
        if image.width!=nxt.width:raise ValueError('请选取相同宽度的区域')
        a=image.resize((48,image.height)).convert('L');b=nxt.resize((48,nxt.height)).convert('L')
        def score(h):
            return ImageStat.Stat(ImageChops.difference(a.crop((0,image.height-h,48,image.height)),b.crop((0,0,48,h)))).mean[0]
        candidates=range(12,min(nxt.height,image.height)+1)
        h=min(candidates,key=score)
        if score(h)>10:raise ValueError('无法可靠识别重叠区域，请多保留几行相同内容')
        out=Image.new('RGB',(image.width,image.height+nxt.height-h));out.paste(image);out.paste(nxt,(0,image.height-h));image=out
    image.save(dest)

def show_result(text,force=False):
    if not text.strip():raise ValueError('没有可用结果')
    cfg=prefs()
    if force or cfg.get('auto_copy'):
        from copy_notification import automatic_copy
        automatic_copy(cfg,copy,text)
    if force:return
    from PyQt6.QtWidgets import QApplication,QDialog,QVBoxLayout,QPlainTextEdit,QPushButton
    app=QApplication.instance() or QApplication([]);win=QDialog();win.setWindowTitle('韩梅梅 · 结果');win.resize(590,350);layout=QVBoxLayout(win);edit=QPlainTextEdit(text);layout.addWidget(edit);button=QPushButton('复制结果');button.clicked.connect(lambda:copy(edit.toPlainText()));layout.addWidget(button);win.exec()

from active_target import active_window

def open_translation(text,kind):
    subprocess.run([sys.executable,str(Path(__file__).with_name("app.py")),"--input",kind],
                   input=text,text=True,check=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',nargs='?',choices=list(ACTIONS));parser.add_argument('--image',type=Path);parser.add_argument('--controlled',action='store_true');args=parser.parse_args()
    act=args.action or dialog('--menu','选择操作',*[v for item in ACTIONS.items() for v in item])
    CONFIG.mkdir(mode=0o700,parents=True,exist_ok=True)

    if act=='local':return subprocess.Popen([sys.executable,str(Path(__file__).with_name('app.py'))])
    if act=='local-selection':return open_translation(selected(),'selection-translation')
    if act in ('preferences','glossary'):
        return subprocess.Popen([sys.executable,str(Path(__file__).with_name('app.py')),'--page','术语库' if act=='glossary' else '常规设置'])
    if act=='history':
        from records import RecordStore, RecordsDialog
        from PyQt6.QtWidgets import QApplication
        app=QApplication.instance() or QApplication([])
        return RecordsDialog(RecordStore()).exec()
    if act=='paste':
        before=active_window()
        if before==active_window():
            run([HOME/'.config/toshy/.venv/bin/python',Path(__file__).resolve().with_name('editor_key.py'),'paste'])
        return
    if act in ('translate-copy','replace','field','speak'):
        replacing=act in ('replace','field')
        if replacing:
            from focused_edit import focused_field
            field=focused_field(act=='field',active_window())
            if field:
                node,original=field
                if not original.strip():raise ValueError('输入框为空')
                translated=translate(original)
                if focused_field(act=='field',active_window())!=field:raise ValueError('焦点或文字已变更，已取消替换')
                from records import RecordStore
                RecordStore().add(original, translated, 'input-translation' if act=='field' else 'selection-translation')
                if node.set_text_contents(translated):return
                copy(translated)
                return dialog('--msgbox','译文已复制，请粘贴到目标位置')
        focus=active_window() if replacing else None
        if act=='field':
            run([HOME/'.config/toshy/.venv/bin/python',Path(__file__).resolve().with_name('editor_key.py'),'select'])
            time.sleep(.12)
        original=selected()
        if act=='speak':return subprocess.run([sys.executable,str(Path(__file__).with_name('speech_service.py')),'--speak'],input=original,text=True,check=True)
        translated=translate(original)
        if replacing and (focus!=active_window() or selected()!=original):raise ValueError('焦点或选区已变更，已取消替换')
        from records import RecordStore
        RecordStore().add(original, translated, 'input-translation' if act=='field' else 'selection-translation')
        copy(translated)
        if replacing:
            time.sleep(.12)
            if active_window()!=focus:raise ValueError('译文已复制，原窗口发生变化，请手动粘贴')
            run([HOME/'.config/toshy/.venv/bin/python',Path(__file__).resolve().with_name('editor_key.py'),'paste'])
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp);image=args.image or tmp/'shot.png'
        if act=='voice':
            from voice_options import capture_target, process_text, deliver
            from records import RecordStore
            cfg=prefs()
            target=capture_target(cfg)
            from recorder import record
            wav=tmp/'speech.wav'
            if not record(wav,cfg.get('microphone',''),controlled=args.controlled):return
            from asr_models import recognize as transcribe
            transcript=transcribe(cfg.get('asr_model','whisper-tiny'),wav,cfg.get('voice_language','auto'))
            text=process_text(transcript, cfg)
            RecordStore().add('', text, 'voice')
            notice=deliver(text,cfg,target)
            if notice:return show_result(notice)
            return
        if act=='document':
            path=Path(dialog('--getopenfilename',str(HOME),'*.txt *.md *.pdf|文本、Markdown 或 PDF'))
            source=run(['pdftotext','-layout',path,'-'],capture_output=True,text=True).stdout if path.suffix.lower()=='.pdf' else path.read_text()
            return show_result(translate(source))
        if act=='stitch':
            from capture_tools import continuous_capture
            return continuous_capture()
        if act in ('capture','overlay','ocr','barcode') and not args.image:
            from capture_tools import capture_and_edit
            return capture_and_edit(None if act=='capture' else act)
        if not args.image:capture(image)
        if act=='capture':
            from capture_tools import edit_capture
            return edit_capture(image)
        if act=='pin':
            from capture_tools import pin_capture
            return pin_capture(image)
        if act=='capture-copy':return run(['wl-copy','--type','image/png'],input=image.read_bytes())
        if act=='shot':return open_translation(recognize(image),'screenshot-translation')
        if act=='barcode':return show_result(run(['ZXingReader','-bytes',image],capture_output=True).stdout.decode(errors='replace'))
        if act=='overlay':
            dest=dialog('--getsavefilename',str(HOME/'Pictures/译图.png'));overlay(image,dest);return run(['xdg-open',dest])
        text=recognize(image)
        from records import RecordStore
        RecordStore().add('',text,'ocr')
        if act=='shot-copy':
            result=translate(text)
            RecordStore().add(text,result,'screenshot-translation')
            return show_result(result,True)
        if act=='ocr' and prefs().get('ocr_auto_copy'):
            from copy_notification import automatic_copy
            automatic_copy(prefs(),copy,text)
        if act=='ocr' and not prefs().get('ocr_panel',True):return
        return show_result(text,act=='ocr-copy')
if __name__=='__main__':
    try:main()
    except Exception as e:
        subprocess.run(['kdialog','--error',str(e)[:500]]);sys.exit(1)
