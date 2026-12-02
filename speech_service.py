"""Local eSpeak NG voice services. SpeechPage(directory=None) embeds in the settings tree.
CLI: speech_service.py --speak (UTF-8 text via stdin), or --wav PATH --voice ID --rate WPM.
Each synthesis runs in its own short-lived worker because the native library is process-global.
"""
import array
import ctypes as C
import ctypes.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import wave
from contextlib import closing,contextmanager

from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtWidgets import (
    QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,
    QLabel,QLineEdit,QListWidget,QListWidgetItem,QMessageBox,QPlainTextEdit,
    QPushButton,QSpinBox,QVBoxLayout,QWidget,
)


class Voice(C.Structure):
    _fields_=[('name',C.c_char_p),('languages',C.c_char_p),('identifier',C.c_char_p),
              ('gender',C.c_ubyte),('age',C.c_ubyte),('variant',C.c_ubyte),
              ('reserved',C.c_ubyte),('score',C.c_int),('spare',C.c_void_p)]


def init_library():
    name=ctypes.util.find_library('espeak-ng')
    if not name:raise RuntimeError('缺少 libespeak-ng')
    lib=C.CDLL(name)
    lib.espeak_Initialize.argtypes=[C.c_int,C.c_int,C.c_char_p,C.c_int]
    rate=lib.espeak_Initialize(2,0,None,0)
    if rate<=0:raise RuntimeError('eSpeak NG 初始化失败')
    return lib,rate


def voices():
    lib,_=init_library()
    try:
        lib.espeak_ListVoices.restype=C.POINTER(C.POINTER(Voice))
        lib.espeak_ListVoices.argtypes=[C.POINTER(Voice)]
        entries=lib.espeak_ListVoices(None)
        result=[]
        i=0
        while entries[i]:
            v=entries[i].contents
            if v.languages:
                code=v.languages[1:].decode(errors='replace')
                result.append((v.name.decode(errors='replace'),code,v.identifier.decode(errors='replace')))
            i+=1
        return result
    finally:lib.espeak_Terminate()


def synthesize(text,path,voice='en-us',speed=175):
    if not text.strip():raise ValueError('请输入要朗读的文字')
    if not 80<=speed<=450:raise ValueError('语速须在 80–450 词/分钟之间')
    lib,rate=init_library()
    callback_type=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.c_void_p)
    try:
        if lib.espeak_SetVoiceByName(voice.encode()):raise ValueError('无法加载所选音色')
        lib.espeak_SetParameter(1,speed,0)
        data=text.encode('utf-8')+b'\0'
        with wave.open(str(path),'wb') as out:
            out.setparams((1,2,rate,0,'NONE','not compressed'))
            @callback_type
            def collect(samples,count,events):
                if samples and count>0:
                    out.writeframesraw(C.string_at(samples,count*2))
                return 0
            lib.espeak_SetSynthCallback(collect)
            lib.espeak_Synth.argtypes=[C.c_void_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.c_void_p,C.c_void_p]
            if lib.espeak_Synth(data,len(data),0,1,0,1,None,None):raise RuntimeError('语音合成失败')
            lib.espeak_Synchronize()
    finally:lib.espeak_Terminate()


class SpeechStore:
    def __init__(self,directory=None):
        self.root=Path(directory or Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'manggo-replica')
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.path=self.root/'speech-services.sqlite3'
        with self.db() as db:
            first=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voices'").fetchone() is None
            db.execute('CREATE TABLE IF NOT EXISTS voices(id INTEGER PRIMARY KEY, name TEXT, voice TEXT, speed INTEGER, enabled INTEGER)')
            if first:db.execute("INSERT INTO voices(name,voice,speed,enabled) VALUES('eSpeak NG','en-us',175,1)")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory=sqlite3.Row
            with db:yield db

    def list(self):
        with self.db() as db:return [dict(r) for r in db.execute('SELECT * FROM voices ORDER BY id')]
    def save(self,ident,name,voice,speed,enabled):
        if not name.strip():raise ValueError('请填写服务名称')
        with self.db() as db:
            if ident is None:
                return db.execute('INSERT INTO voices(name,voice,speed,enabled) VALUES(?,?,?,?)',(name,voice,speed,enabled)).lastrowid
            db.execute('UPDATE voices SET name=?,voice=?,speed=?,enabled=? WHERE id=?',(name,voice,speed,enabled,ident))
            return ident
    def remove(self,ident):
        with self.db() as db:db.execute('DELETE FROM voices WHERE id=?',(ident,))


class SpeechPage(QWidget):
    def __init__(self,directory=None,parent=None):
        super().__init__(parent)
        self.store=SpeechStore(directory)
        self.folder=tempfile.TemporaryDirectory()
        self.preview=Path(self.folder.name)/'preview.wav'
        layout=QVBoxLayout(self)
        self.items=QListWidget();layout.addWidget(self.items)
        bar=QHBoxLayout();layout.addLayout(bar)
        for label,slot in [('添加语音服务',lambda:self.edit(True)),('编辑',lambda:self.edit(False)),('删除',self.remove)]:
            b=QPushButton(label);b.clicked.connect(slot);bar.addWidget(b)
        from speech_cloud import configure
        output=QPushButton('朗读输出');output.clicked.connect(lambda:configure(self,self.store.root));bar.addWidget(output)
        self.enabled=QCheckBox('启用')
        self.enabled.toggled.connect(self.toggle);bar.addWidget(self.enabled)
        self.text=QPlainTextEdit();self.text.setPlaceholderText('输入试听文本');layout.addWidget(self.text)
        buttons=QHBoxLayout();layout.addLayout(buttons)
        for label,slot in [('试听',self.play),('停止',self.stop)]:
            b=QPushButton(label);b.clicked.connect(slot);buttons.addWidget(b)
        self.status=QLabel();layout.addWidget(self.status)
        self.process=QProcess(self);self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)
        self.playing=False
        self.cancelled=False
        self.items.currentRowChanged.connect(self.selected)
        self.reload()

    def reload(self,ident=None):
        self.items.clear()
        for record in self.store.list():
            item=QListWidgetItem(record['name']);item.setData(Qt.ItemDataRole.UserRole,record)
            self.items.addItem(item)
            if record['id']==ident:self.items.setCurrentItem(item)
        if self.items.currentRow()<0 and self.items.count():self.items.setCurrentRow(0)
        self.selected()
    def record(self):
        item=self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None
    def selected(self):
        r=self.record()
        self.enabled.blockSignals(True);self.enabled.setEnabled(bool(r))
        self.enabled.setChecked(bool(r and r['enabled']));self.enabled.blockSignals(False)
    def toggle(self,on):
        r=self.record()
        if r:self.store.save(r['id'],r['name'],r['voice'],r['speed'],on);self.reload(r['id'])
    def edit(self,new):
        r=None if new else self.record()
        if not new and not r:return
        d=QDialog(self);d.setWindowTitle('添加语音服务' if new else '编辑语音服务')
        form=QFormLayout(d)
        name=QLineEdit(r['name'] if r else 'eSpeak NG')
        form.addRow('服务名称',name)
        combo=QComboBox()
        try:
            for title,lang,identifier in voices():combo.addItem(f'{title} · {lang}',identifier)
        except RuntimeError as err:self.status.setText(str(err));return
        wanted=r['voice'] if r else 'en-us'
        idx=combo.findData(wanted)
        if idx<0:combo.addItem(wanted,wanted);idx=combo.count()-1
        combo.setCurrentIndex(idx);form.addRow('音色',combo)
        speed=QSpinBox();speed.setRange(80,450);speed.setValue(r['speed'] if r else 175);form.addRow('语速',speed)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        btn.accepted.connect(d.accept);btn.rejected.connect(d.reject);form.addRow(btn)
        if d.exec():
            try:ident=self.store.save(r['id'] if r else None,name.text(),combo.currentData(),speed.value(),r['enabled'] if r else True)
            except ValueError as err:self.status.setText(str(err));return
            self.reload(ident)
    def remove(self):
        r=self.record()
        if r and QMessageBox.question(self,'删除','删除此语音服务？')==QMessageBox.StandardButton.Yes:
            self.store.remove(r['id']);self.reload()
    def play(self):
        if self.process.state()!=QProcess.ProcessState.NotRunning:return
        r=self.record()
        from speech_cloud import settings
        cloud=settings(self.store.root).get('service')
        if not cloud and (not r or not r['enabled']):self.status.setText('请选择已启用的语音服务');return
        text=self.text.toPlainText().strip()
        if not text:self.status.setText('请输入试听文本');return
        self.cancelled=False;self.playing=False;self.status.setText('正在合成')
        args=['--cloud-directory',str(self.store.root)] if cloud else ['--voice',r['voice'],'--rate',str(r['speed'])]
        self.process.start(sys.executable,[str(Path(__file__).resolve()),'--wav',str(self.preview),*args])
        self.process.write(text.encode());self.process.closeWriteChannel()
    def stop(self):
        self.cancelled=True
        if self.process.state()!=QProcess.ProcessState.NotRunning:self.process.kill()
        self.status.setText('已停止')
    def failed(self,error):
        if self.cancelled:return
        if error==QProcess.ProcessError.FailedToStart:self.status.setText('无法启动语音服务或播放器')
    def finished(self,code,status):
        if self.cancelled:return
        if code:
            self.status.setText(bytes(self.process.readAllStandardError()).decode(errors='replace').strip() or '语音服务失败');return
        if self.playing:self.status.setText('播放完成');self.playing=False;return
        self.playing=True;self.status.setText('正在播放');self.process.start('pw-play',[str(self.preview)])


def main():
    import argparse
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--wav',type=Path);group.add_argument('--speak',action='store_true')
    parser.add_argument('--voice',default='en-us');parser.add_argument('--rate',default=175,type=int)
    parser.add_argument('--cloud-directory',type=Path)
    args=parser.parse_args();text=sys.stdin.read()
    from speech_cloud import synthesize as cloud_synthesize,settings
    if args.wav and args.cloud_directory:
        cloud_synthesize(text,args.wav,args.cloud_directory);return
    if args.wav:synthesize(text,args.wav,args.voice,args.rate);return
    store=SpeechStore()
    if settings(store.root).get('service'):
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'speech.wav';cloud_synthesize(text,wav,store.root)
            subprocess.run(['pw-play',str(wav)],check=True)
        return
    service=next((s for s in store.list() if s['enabled']),None)
    if not service:raise ValueError('没有启用的语音服务')
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/'speech.wav'
        synthesize(text,wav,service['voice'],service['speed'])
        subprocess.run(['pw-play',str(wav)],check=True)


if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,OSError,subprocess.CalledProcessError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
