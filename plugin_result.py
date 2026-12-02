"""Display native translation snapshots and dictionary results in the translation window."""
import base64
from html import escape
import json
from pathlib import Path
import sys

from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

def strings(items):
    return [escape(v) for v in items if isinstance(v,str) and v.strip()] if isinstance(items,list) else []

def dictionary_html(data,original):
    lines=['<h3>'+escape(data.get('word') or original)+'</h3>']
    def row(title,items):
        values=strings(items)
        if values:lines.append('<p><b>'+escape(title)+'</b> '+ ' · '.join(values)+'</p>')
    row('标签', data.get('tags'))
    for p in data.get('pronunciations',[]):
        if isinstance(p,dict):row('读音',[p.get('label'),p.get('phonetic')])
    for entry in data.get('meanings',[]):
        if not isinstance(entry,dict):continue
        row('词性',[entry.get('partOfSpeech')])
        for key,label in [('translations','释义'),('definitions','定义'),('extendedDefinitions','详细释义'),
                          ('examples','例句'),('synonyms','同义词'),('antonyms','反义词'),('tags','标签')]:
            row(label,entry.get(key))
    for form in data.get('forms',[]):
        if isinstance(form,dict):row(form.get('type') or '词形',[form.get('word')])
    for prop in data.get('properties',[]):
        if isinstance(prop,dict):row(prop.get('label') or prop.get('key') or '属性',[prop.get('value')])
    return ''.join(lines)

class Extras(QWidget):
    def __init__(self,w):
        super().__init__(w)
        self.player=QProcess(self)
        self.player.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        self.thinking=QLabel()
        self.thinking.setWordWrap(True)
        self.thinking.setTextFormat(Qt.TextFormat.PlainText)
        self.audio=QHBoxLayout()
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0)
        box.addWidget(self.thinking);box.addLayout(self.audio)
        layout=w.centralWidget().layout()
        layout.insertWidget(layout.indexOf(w.result),self)
        w.disclosure.toggled.connect(lambda open_:self.setVisible(open_ and self.has_content))
        self.has_content=False

    def update_result(self,snapshot):
        thinking=snapshot.get('thinking','')
        self.thinking.setText(thinking);self.thinking.setVisible(bool(thinking))
        while self.audio.count():
            button=self.audio.takeAt(0).widget();button.hide();button.deleteLater()
        for item in snapshot.get('dictionary',{}).get('pronunciations',[])[:16]:
            if not isinstance(item,dict) or not isinstance(item.get('audio'),dict):continue
            label=item.get('label') or item.get('phonetic') or '读音'
            button=QPushButton('▶ '+label);button.setAccessibleName('播放读音 '+label)
            button.clicked.connect(lambda checked=False,source=item['audio']:self.play(source))
            self.audio.addWidget(button)
        self.has_content=bool(thinking or self.audio.count());self.setVisible(self.has_content)

    def play(self,source):
        if self.player.state()!=QProcess.ProcessState.NotRunning:self.player.kill();self.player.waitForFinished(1000)
        self.player.start(sys.executable,[str(Path(__file__).resolve())])
        self.player.write(json.dumps(source).encode());self.player.closeWriteChannel()

def render(w,snapshot,markdown):
    extras=getattr(w,'plugin_extras',None)
    if snapshot or extras:
        if not extras:extras=w.plugin_extras=Extras(w)
        extras.update_result(snapshot or {})
    if not snapshot:return False
    if snapshot.get('kind')=='dictionary':
        w.result.setHtml(dictionary_html(snapshot['dictionary'],w.pending_source))
    elif snapshot.get('kind')=='translation':
        text=snapshot.get('text','')
        if markdown and snapshot.get('format')=='markdown':w.result.setMarkdown(text)
        else:w.result.setPlainText(text)
    else:return False
    return True

if __name__=='__main__':
    import subprocess
    from plugin_broker import CONTENT,fetch
    audio=json.load(sys.stdin)
    if audio.get('base64'):
        data=base64.b64decode(audio['base64'],validate=True)
    else:
        with fetch({'url':audio['url']}) as response:
            if response.status>=400:raise ValueError('无法获取读音')
            data=response.read(CONTENT+1)
    if not 0<len(data)<=CONTENT:raise ValueError('无效的音频大小')
    subprocess.run(['ffplay','-nodisp','-autoexit','-loglevel','error','-protocol_whitelist','pipe','-i','pipe:0'],input=data,check=True)
