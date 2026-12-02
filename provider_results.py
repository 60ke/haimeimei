"""Render independently enabled translation services without repeating billable requests."""
import json
from pathlib import Path
import sys
from PyQt6.QtCore import Qt,QProcess,QProcessEnvironment
from PyQt6.QtWidgets import QLabel,QToolButton,QTextBrowser,QVBoxLayout,QWidget,QScrollArea
import translate
from service_order import choices,enabled

def display_services(cfg):
    selected=cfg.get('engine','local')
    names={key:title for title,key in choices(translate.CONFIG,'translation')}
    ids=enabled(translate.CONFIG,'translation') if selected=='ordered' else [selected]
    hidden=cfg.get('translation_hidden_services',[])
    return [(key,names.get(key,key)) for key in ids if key not in hidden]

class AdditionalResults(QScrollArea):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setMaximumHeight(235)
        self.content=QWidget()
        self.layout_=QVBoxLayout(self.content);self.layout_.setContentsMargins(0,0,0,0)
        self.layout_.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(self.content)
        self.workers=[];self.queue=[]
        self.hide()

    def reset(self):
        self.queue.clear()
        for proc in self.workers:
            proc.blockSignals(True)
            if proc.state()!=QProcess.ProcessState.NotRunning:
                proc.kill();proc.waitForFinished(1200)
            proc.deleteLater()
        self.workers.clear()
        while self.layout_.count():
            item=self.layout_.takeAt(0)
            item.widget().hide();item.widget().deleteLater()
        self.hide()

    def submit(self,services,text,languages,cfg):
        self.reset()
        for ident,title in services:
            toggle=QToolButton();toggle.setText(title);toggle.setAccessibleName(title);toggle.setCheckable(True)
            toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            toggle.setArrowType(Qt.ArrowType.RightArrow)
            result=QTextBrowser();result.setAccessibleName(title+'译文');result.setMinimumHeight(60)
            self.layout_.addWidget(toggle);self.layout_.addWidget(result);result.hide()
            toggle.toggled.connect(result.setVisible)
            toggle.toggled.connect(lambda on,b=toggle:b.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow))
            self.queue.append((ident,title,toggle,result,text,languages,cfg))
        self.setVisible(bool(services))
        self.advance()

    def advance(self):
        while self.queue and len(self.workers)<2:
            self.start_one(*self.queue.pop(0))

    def start_one(self,ident,title,toggle,result,text,languages,cfg):
        proc=QProcess(self);self.workers.append(proc)
        env=QProcessEnvironment.systemEnvironment();env.insert('MANGGO_PLUGIN_PROGRESS','1')
        proc.setProcessEnvironment(env)
        tail=b'';errors=[];delta='';snapshot={}
        def progress():
            nonlocal tail,delta,snapshot
            chunks=(tail+bytes(proc.readAllStandardError())).split(b'\n');tail=chunks.pop()
            for chunk in chunks:
                if not chunk.startswith(b'MANGGO_PROGRESS '):
                    errors.append(chunk);continue
                try:ev=json.loads(chunk.split(b' ',1)[1])
                except ValueError:continue
                if isinstance(ev.get('delta'),str):
                    delta+=ev['delta'];result.setPlainText(delta)
                if isinstance(ev.get('snapshot'),dict):
                    snapshot=ev['snapshot']
                    if isinstance(snapshot.get('text'),str):result.setPlainText(snapshot['text'])
        def finish(code,_):
            progress()
            data=bytes(proc.readAllStandardOutput()).decode(errors='replace').strip()
            if code:
                result.setPlainText(b'\n'.join(errors+[tail]).decode(errors='replace').strip())
                toggle.setText(title+' · 失败')
            elif snapshot.get('kind')=='dictionary' and isinstance(snapshot.get('dictionary'),dict):
                from plugin_result import dictionary_html
                result.setHtml(dictionary_html(snapshot['dictionary'],text))
            elif cfg.get('render_markdown'):result.setMarkdown(data)
            else:result.setPlainText(data)
            self.workers.remove(proc);proc.deleteLater()
            self.advance()
        proc.readyReadStandardError.connect(progress);proc.finished.connect(finish)
        proc.start(sys.executable,[str(Path(__file__).with_name('app.py')),'--translate',*languages,ident])
        proc.write(text.encode());proc.closeWriteChannel()
