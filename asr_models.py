"""Local speech models with pinned, checksum-verified downloads."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

from translate import MODELS, run

MODELS_BY_ID = json.loads(Path(__file__).with_suffix('.json').read_text())
RUNTIME = Path.home()/'.local/lib/manggo-replica/asr-runtime/bin/python'

def directory(model):
    return MODELS if model.startswith('whisper-') else MODELS/model

def initialize(model):
    from network import opener
    import time
    folder = directory(model)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/('.'+model+'.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for item in MODELS_BY_ID[model]:
            path = folder/item['file']
            path.parent.mkdir(parents=True, exist_ok=True)
            def verify(candidate):
                if not candidate.exists() or candidate.stat().st_size != item['size']:
                    return False
                hashed = hashlib.sha256() if len(item['digest']) == 64 else hashlib.sha1()
                if len(item['digest']) == 40:
                    hashed.update(f"blob {item['size']}\0".encode())
                with candidate.open('rb') as reader:
                    for block in iter(lambda: reader.read(1024*1024), b''):
                        hashed.update(block)
                return hashed.hexdigest() == item['digest']
            if verify(path):
                continue
            partial = path.with_suffix(path.suffix+'.part')
            from model_download import download
            download(item,partial)
            if not verify(partial):
                if partial.stat().st_size >= item['size']:partial.unlink()
                raise ValueError('下载不完整或校验失败：'+item['file'])
            os.replace(partial,path)
            print(item['file'],flush=True)

def recognize(model,wav,language='auto'):
    if model not in MODELS_BY_ID:raise ValueError('未知的识别模型')
    folder=directory(model)
    if not all((folder/i['file']).is_file() for i in MODELS_BY_ID[model]):
        raise ValueError('请先在语音输入设置中初始化所选模型。')
    if model.startswith('whisper-'):
        with tempfile.TemporaryDirectory() as d:
            prefix=Path(d)/'transcript'
            run(['whisper-cli','-m',folder/MODELS_BY_ID[model][0]['file'],'-l',language,
                 '-f',wav,'-otxt','-of',prefix],capture_output=True,timeout=600)
            return prefix.with_suffix('.txt').read_text().strip()
    proc=subprocess.run([RUNTIME,Path(__file__).with_name('qwen_recognize.py'),folder,wav],
                        capture_output=True,text=True,timeout=600)
    if proc.returncode:raise RuntimeError(proc.stderr.strip() or '语音模型启动失败')
    return proc.stdout.strip()

def configure(settings,layout,cfg):
    from PyQt6.QtCore import QProcess
    from PyQt6.QtWidgets import QPushButton,QLabel
    from settings_style import Choice
    from PyQt6.QtWidgets import QWidget,QHBoxLayout
    from PyQt6.QtCore import QSignalBlocker
    family=Choice();family.setAccessibleName('识别模型')
    family.addItem('Qwen-ASR','qwen');family.addItem('Whisper','whisper')
    combo=Choice();combo.setAccessibleName('模型大小')
    current=cfg.get('asr_model','whisper-tiny')
    family.setCurrentIndex(max(0,family.findData(current.partition('-')[0])))
    layout.add(family,'识别模型');layout.add(combo,'模型规模')
    def fill(*_,save=True):
        with QSignalBlocker(combo):
            combo.clear()
            for ident,files in MODELS_BY_ID.items():
                group,_,size=ident.partition('-')
                if group==family.currentData():
                    mib=sum(entry['size'] for entry in files)/1024**2
                    combo.addItem(f'{size}  ·  {mib:,.1f} MiB',ident)
            combo.setCurrentIndex(max(0,combo.findData(settings.preferences().get('asr_model',current))))
        if save:settings.setting('asr_model',combo.currentData())
    fill(save=False)
    family.currentIndexChanged.connect(fill)
    combo.currentIndexChanged.connect(lambda *_:settings.setting('asr_model',combo.currentData()))
    button=QPushButton('初始化模型')
    status=QLabel()
    status.setWordWrap(True)
    holder=QWidget();row=QHBoxLayout(holder);row.setContentsMargins(0,0,0,0)
    row.addWidget(status,1);row.addWidget(button)
    layout.add(holder,'模型初始化')
    def available(*_):
        ident=combo.currentData()
        ready=all((directory(ident)/i['file']).is_file() for i in MODELS_BY_ID[ident])
        status.setText('已下载' if ready else '尚未下载')
    combo.currentIndexChanged.connect(available)
    family.currentIndexChanged.connect(available)
    available()
    proc=QProcess(button)
    def start():
        if proc.state()!=QProcess.ProcessState.NotRunning:
            proc.kill()
            return
        status.setText('正在下载和校验模型…')
        button.setText('取消下载')
        proc.start(sys.executable,[str(Path(__file__).resolve()),combo.currentData()])
    def finish(code,_):
        button.setText('初始化模型')
        status.setText('模型已就绪' if code==0 else bytes(proc.readAllStandardError()).decode(errors='replace').strip()[-400:] or '下载已停止')
    proc.finished.connect(finish)
    button.clicked.connect(start)
    settings.combo(layout,'语音快捷键','voice_trigger',[('按住录音','hold'),('切换录音','toggle')],cfg)

if __name__=='__main__':
    initialize(sys.argv[1])
