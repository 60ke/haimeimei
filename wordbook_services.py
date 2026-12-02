"""Settings for built-in and installed wordbook services; local vocabulary opens separately."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox,QFrame,QHBoxLayout,QLabel,
                             QMessageBox,QPushButton,QScrollArea,QVBoxLayout,QWidget)
from settings_style import colors
from service_widgets import CardAction,ServiceSwitch,ServiceMark,icon_label,localize,primary
from wordbook import config_path,configure,configure_eudic

BUILTINS={'anki':('Anki',configure),'eudic':('欧路词典',configure_eudic)}

from service_picker import choose

class WordbookServices(QWidget):
    def __init__(self,settings,store):
        super().__init__(settings)
        self.settings=settings;self.store=store;self.vocabulary_window=None
        layout=QVBoxLayout(self);layout.setContentsMargins(24,18,24,16);layout.setSpacing(8)
        scroll=QScrollArea();scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True)
        area=QWidget();scroll.setWidget(area);layout.addWidget(scroll,1)
        list_layout=QVBoxLayout(area);list_layout.setContentsMargins(0,0,0,0)
        self.cards=QVBoxLayout();list_layout.addLayout(self.cards)
        list_layout.addStretch()
        self.empty=QWidget();empty=QVBoxLayout(self.empty);empty.setSpacing(8)
        for element in (icon_label("accessories-dictionary"),QLabel("尚未配置生词本服务。"),QLabel("添加内置服务或插件服务，即可开始使用。")):
            empty.addWidget(element,alignment=Qt.AlignmentFlag.AlignCenter)
        list_layout.addWidget(self.empty);list_layout.addStretch()
        footer=QHBoxLayout();layout.addLayout(footer)
        for name,action in [('本地生词',self.words),('在线同步',self.online_sync),('添加插件生词本服务',self.add_plugin),('添加生词本服务',self.add)]:
            button=QPushButton(name);button.clicked.connect(action);footer.addWidget(button)
            if name=='本地生词':footer.addStretch()
            if name=='添加生词本服务':primary(button)
    def online_sync(self):
        from vocabulary_sync_ui import SyncDialog
        SyncDialog(self).exec()
        if self.vocabulary_window is not None:
            from records import RecordsPage
            self.vocabulary_window.findChild(RecordsPage).refresh()

    def words(self):
        from records import RecordsDialog
        if self.vocabulary_window is None:self.vocabulary_window=RecordsDialog(self.store,True,self)
        self.vocabulary_window.show();self.vocabulary_window.raise_()
    def add(self):
        kind=choose(self,'添加生词本服务',[(name,key) for key,(name,_) in BUILTINS.items()])
        if kind:self.edit(kind)
    def edit(self,key):
        BUILTINS[key][1](self);self.render()
    def add_plugin(self):
        from plugin_choice import plugin_services
        available=plugin_services('wordbook')
        if not available:self.settings.select_page('插件管理');return
        key=choose(self,'添加插件生词本服务',available)
        if key:
            keys=self.settings.preferences().get('wordbook_plugins',[])
            if key not in keys:self.settings.setting('wordbook_plugins',keys+[key])
            self.render()
    def toggle(self,key,on):
        disabled=set(self.settings.preferences().get('wordbook_disabled',[]))
        if on:disabled.discard(key)
        else:disabled.add(key)
        self.settings.setting('wordbook_disabled',sorted(disabled))
    def remove(self,key,title):
        if QMessageBox.question(self,'删除服务','删除 '+title+' 的配置？')!=QMessageBox.StandardButton.Yes:return
        if key in BUILTINS:config_path(key).unlink(missing_ok=True)
        else:self.settings.setting('wordbook_plugins',[k for k in self.settings.preferences().get('wordbook_plugins',[]) if k!=key])
        self.toggle(key,True);self.render()
    def render(self):
        from plugin_choice import plugin_services
        while self.cards.count():
            widget=self.cards.takeAt(0).widget();widget.hide();widget.deleteLater()
        cfg=self.settings.preferences();services=[(name,key) for key,(name,_) in BUILTINS.items() if config_path(key).is_file()]
        services.extend((name,key) for name,key in plugin_services('wordbook') if key in cfg.get('wordbook_plugins',[]))
        self.empty.setVisible(not services)
        for title,key in services:
            frame=QFrame();frame.setObjectName('wordbookService');c=colors()
            frame.setStyleSheet(f'QFrame#wordbookService {{background:{c["card"]};border:1px solid {c["line"]};border-radius:10px;}}')
            row=QHBoxLayout(frame);row.setContentsMargins(14,8,14,8);row.addWidget(ServiceMark(key));label=QLabel(title);label.setProperty('manggoUserText',key not in BUILTINS);row.addWidget(label,1)
            flag=ServiceSwitch();flag.setChecked(key not in cfg.get('wordbook_disabled',[]))
            flag.toggled.connect(lambda on,k=key:self.toggle(k,on));row.addWidget(flag)
            if key in BUILTINS:
                button=CardAction('编辑');button.clicked.connect(lambda _,k=key:self.edit(k));row.addWidget(button)
            button=CardAction('删除');button.clicked.connect(lambda _,k=key,n=title:self.remove(k,n));row.addWidget(button)
            self.cards.addWidget(frame);localize(frame)
    def showEvent(self,event):
        super().showEvent(event);self.render()
