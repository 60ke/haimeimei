"""Configured speech services in the settings window, with separate voice preview."""
import json
from PyQt6.QtWidgets import QCheckBox,QDialog,QFrame,QHBoxLayout,QLabel,QMessageBox,QPushButton,QScrollArea,QVBoxLayout,QWidget
from backup_tools import atomic_write
from plugin_choice import plugin_services
from service_order import OrderDialog,records,save_order
from service_picker import choose
from services_ui import ServiceStore,ServicesDialog
from settings_style import colors
from service_widgets import CardAction,ServiceSwitch,ServiceMark,localize,primary
from speech_cloud import configure as configure_output,settings as output_settings
from speech_service import SpeechPage
from vendor_speech import TTS

class SpeechServices(QWidget):
    def __init__(self,settings):
        super().__init__(settings);self.settings=settings;self.cloud=ServiceStore(settings.directory)
        self.preview=QDialog(self);self.preview.setWindowTitle('语音试听');self.preview.resize(740,410)
        self.voice=SpeechPage(settings.directory,self.preview);QVBoxLayout(self.preview).addWidget(self.voice)
        layout=QVBoxLayout(self);layout.setContentsMargins(24,18,24,16);layout.setSpacing(8)
        scroll=QScrollArea();scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True)
        area=QWidget();scroll.setWidget(area);layout.addWidget(scroll,1)
        content=QVBoxLayout(area);content.setContentsMargins(0,0,0,0)
        self.rows=QVBoxLayout();content.addLayout(self.rows);content.addStretch()
        foot=QHBoxLayout();layout.addLayout(foot)
        for title,action in [('试听',self.listen),('朗读输出',self.output),('服务顺序',self.order),('添加插件语音服务',self.plugin),('添加语音服务',self.add)]:
            if title=='添加插件语音服务':foot.addStretch()
            button=QPushButton(title);button.clicked.connect(action);foot.addWidget(button)
            if title=="添加语音服务":primary(button)
    def listen(self):
        self.voice.reload();self.preview.show();self.preview.raise_()
    def output(self):
        configure_output(self,self.settings.directory);self.render()
    def set_output(self,ident):
        cfg=output_settings(self.settings.directory);cfg['service']=ident
        atomic_write(self.settings.directory/'speech-output.json',json.dumps(cfg,ensure_ascii=False).encode())
    def order(self):
        selected=output_settings(self.settings.directory).get('service','')
        if OrderDialog(self.settings.directory,'speech',selected,self).exec():self.set_output('ordered');self.render()
    def plugin(self):
        options=plugin_services('speech')
        if not options:self.settings.select_page('插件管理');return
        ident=choose(self,'添加插件语音服务',options)
        if ident:self.toggle_cloud(ident,True)
    def add(self):
        selected=choose(self,'添加语音服务',[('系统语音合成','local')]+[(v[0],k) for k,v in TTS.items()])
        if selected=='local':self.voice.edit(True);self.render()
        elif selected:self.edit_cloud(kind=selected)
    def edit_cloud(self,ident=None,kind=None):
        dialog=ServicesDialog(self.cloud,self.render,self,purpose='speech')
        dialog.setWindowTitle('语音服务')
        if ident:dialog.reload(ident)
        if kind:dialog.kind.setCurrentIndex(dialog.kind.findData(kind))
        dialog.exec();self.render()
    def edit_local(self,ident):
        self.voice.reload(ident);self.voice.edit(False);self.render()
    def remove_local(self,ident):
        self.voice.reload(ident);self.voice.remove();self.render()
    def toggle_local(self,record,on):
        self.voice.store.save(record['id'],record['name'],record['voice'],record['speed'],on);self.voice.reload(record['id'])
    def toggle_cloud(self,key,on):
        old=dict(records(self.settings.directory,'speech'));selected=output_settings(self.settings.directory).get('service','')
        if selected!='ordered':old={selected:True}
        old[key]=on
        save_order(self.settings.directory,'speech',old.items());self.set_output('ordered');self.render()
    def remove_cloud(self,key):
        if QMessageBox.question(self,'删除服务','删除此语音服务及其凭据？')!=QMessageBox.StandardButton.Yes:return
        self.cloud.delete(key)
        if output_settings(self.settings.directory).get('service')==key:self.set_output('')
        self.render()
    def card(self,name,on,toggle,edit=None,remove=None,kind='tts'):
        row=QFrame();row.setObjectName('speechService');c=colors()
        row.setStyleSheet(f'QFrame#speechService {{background:{c["card"]};border:1px solid {c["line"]};border-radius:10px;}}')
        strip=QHBoxLayout(row);strip.setContentsMargins(14,8,14,8);strip.addWidget(ServiceMark(kind));label=QLabel(name);label.setProperty("manggoUserText",True);strip.addWidget(label,1)
        flag=ServiceSwitch();flag.setChecked(on);flag.toggled.connect(toggle);strip.addWidget(flag)
        for text,callback in [('编辑',edit),('删除',remove)]:
            if callback:
                button=CardAction(text);button.clicked.connect(callback);strip.addWidget(button)
        self.rows.addWidget(row);localize(row)
    def render(self):
        while self.rows.count():
            old=self.rows.takeAt(0).widget();old.hide();old.deleteLater()
        for r in self.voice.store.list():
            self.card(r['name'],r['enabled'],lambda on,v=r:self.toggle_local(v,on),
                      lambda _,i=r['id']:self.edit_local(i),lambda _,i=r['id']:self.remove_local(i))
        selected=output_settings(self.settings.directory).get('service','')
        enabled=dict(records(self.settings.directory,'speech')) if selected=='ordered' else {selected:True}
        for r in self.cloud.list():
            ident=r['id']
            if r['kind'] not in TTS and r['kind']!='openai':continue
            edit=(lambda _,i=ident:self.edit_cloud(i)) if r['kind'] in TTS else self.output
            self.card(r['name'],enabled.get(ident,False),lambda on,i=ident:self.toggle_cloud(i,on),edit,lambda _,i=ident:self.remove_cloud(i),kind=r['kind'])
        for name,key in plugin_services('speech'):
            self.card(name,enabled.get(key,False),lambda on,i=key:self.toggle_cloud(i,on),kind=key)
    def showEvent(self,event):
        super().showEvent(event);self.render()
