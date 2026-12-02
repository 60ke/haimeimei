"""Service cards, enablement and add actions for translation and OCR settings."""
from pathlib import Path
import sys
from PyQt6.QtCore import QProcess, Qt
from english_dictionary import database, extended_database
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QFormLayout,QFrame,QHBoxLayout,
                             QLabel,QListWidget,QListWidgetItem,QMessageBox,QPushButton,QToolButton,QVBoxLayout,QWidget)
from service_order import choices,records,save_order
from settings_style import colors
from service_widgets import CardAction,ServiceGrip,ServiceSwitch,ServiceMark,localize,primary

class DraggableCard(QFrame):
    def __init__(self,panel,key):
        super().__init__();self.panel=panel;self.key=key;self.setAcceptDrops(True)
    def dragEnterEvent(self,event):
        if event.mimeData().hasFormat(self.panel.drag_format):event.acceptProposedAction()
    def dropEvent(self,event):
        if not event.mimeData().hasFormat(self.panel.drag_format):return
        source=bytes(event.mimeData().data(self.panel.drag_format)).decode("utf-8",errors="replace")
        if self.panel.move(source,self.key):event.acceptProposedAction()

class ServicePanel(QWidget):
    def __init__(self,settings,purpose,engine,edit,refresh):
        super().__init__()
        import uuid
        self.drag_format="application/x-manggo-service-"+uuid.uuid4().hex
        self.settings=settings;self.purpose=purpose;self.engine=engine;self.edit=edit;self.reload=refresh
        self.rows=QVBoxLayout(self);self.rows.setContentsMargins(0,0,0,0);self.rows.setSpacing(8)
        self.download=QProcess(self)
        self.download.readyReadStandardOutput.connect(self.download_progress)
        self.download.finished.connect(self.download_finished)
        self.download.errorOccurred.connect(self.download_error)
        self.download_text=''

    def start_dictionary(self):
        self.download_text='正在连接…'
        args=[str(Path(__file__).with_name('english_dictionary.py'))]
        if database().is_file():args.append('--extended')
        self.download.start(sys.executable,args)
        self.render()

    def download_progress(self):
        lines=bytes(self.download.readAllStandardOutput()).decode(errors='replace').splitlines()
        if lines:
            self.download_text=lines[-1]
            self.download_button.setText(self.download_text)

    def download_error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.download_text=''
            self.render()
            QMessageBox.warning(self,'词库下载失败',self.download.errorString())

    def download_finished(self,code,status):
        self.download_text=''
        self.render()
        if code or status!=QProcess.ExitStatus.NormalExit:
            error=bytes(self.download.readAllStandardError()).decode(errors='replace').strip()
            QMessageBox.warning(self,'词库下载失败',error or '请重试')

    def model(self):
        names={key:name for name,key in choices(self.settings.directory,self.purpose)}
        stored=[(key,on) for key,on in records(self.settings.directory,self.purpose) if key in names]
        used={key for key,_ in stored}
        stored.extend((key,False) for key in names if key not in used)
        selected=self.engine.currentData()
        if selected!='ordered':stored=[(key,key==selected) for key,_ in stored]
        return names,stored
    def toggle(self,key,on):
        names,stored=self.model()
        self.store([(ident,on if key==ident else checked) for ident,checked in stored])
    def move(self,key,target):
        _,rows=self.model();keys=[ident for ident,_ in rows]
        if key not in keys or target not in keys or key==target:return False
        previous=keys.index(key);destination=keys.index(target);rows.insert(destination,rows.pop(previous))
        self.store(rows);return True
    def store(self,rows):
        save_order(self.settings.directory,self.purpose,rows)
        self.engine.setCurrentIndex(self.engine.findData('ordered'))
        self.render()
    def show_result(self,key,show):
        hidden=set(self.settings.preferences().get("translation_hidden_services",[]))
        if show:hidden.discard(key)
        else:hidden.add(key)
        self.settings.setting("translation_hidden_services",sorted(hidden))
    def remove(self,key):
        name=self.model()[0][key]
        if QMessageBox.question(self,'删除服务','删除 '+name+' 及其凭据？')!=QMessageBox.StandardButton.Yes:return
        from services_ui import ServiceStore
        ServiceStore(self.settings.directory).delete(key.removeprefix('service:'))
        if self.engine.currentData()==key:
            self.engine.setCurrentIndex(0)
        self.reload();self.render()
    def choose_plugin(self):
        from plugin_choice import plugin_services
        services=plugin_services(self.purpose)
        if not services:
            self.settings.select_page('插件管理')
            return
        dlg=QDialog(self);dlg.setWindowTitle('添加插件服务')
        layout=QVBoxLayout(dlg);items=QListWidget();layout.addWidget(items)
        for name,key in services:
            item=QListWidgetItem(name);item.setData(Qt.ItemDataRole.UserRole,key);items.addItem(item)
        items.setCurrentRow(0)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);layout.addWidget(buttons)
        items.itemDoubleClicked.connect(lambda *_:dlg.accept())
        if dlg.exec() and items.currentItem():self.toggle(items.currentItem().data(Qt.ItemDataRole.UserRole),True)
    def render(self):
        while self.rows.count():
            old=self.rows.takeAt(0).widget();old.hide();old.deleteLater()
        names,stored=self.model();c=colors()
        from services_ui import ServiceStore
        kinds={row['id']:row['kind'] for row in ServiceStore(self.settings.directory).list()}
        for key,on in stored:
            row=DraggableCard(self,key);row.setObjectName('configuredService')
            row.setStyleSheet(f'QFrame#configuredService {{background:{c["card"]};border:1px solid {c["line"]};border-radius:10px;}}')
            strip=QHBoxLayout(row);strip.setContentsMargins(14,8,14,8)
            strip.addWidget(ServiceGrip(self,key))
            strip.addWidget(ServiceMark(kinds.get(key.removeprefix('service:'),key)))
            title=QLabel(names[key]);title.setProperty("manggoUserText",key.startswith(("service:","mplugin:")))
            strip.addWidget(title,1)
            if key=='ecdict':
                installed=database().is_file()
                enhanced=extended_database().is_file()
                label='增强版已安装' if enhanced else ('下载增强版' if installed else '下载词库')
                self.download_button=QPushButton(self.download_text or label)
                self.download_button.setToolTip('ECDICT 增强版 · 下载 207 MiB，解压约 812 MiB' if installed else 'ECDICT 基础版 · 下载约 63 MiB')
                self.download_button.setEnabled(not enhanced and not self.download_text)
                self.download_button.clicked.connect(self.start_dictionary)
                strip.addWidget(self.download_button)
            if self.purpose=="translation":
                eye=QToolButton();eye.setCheckable(True);eye.setAccessibleName("在翻译窗口显示 "+names[key])
                def paint(button,show):
                    icon=QIcon.fromTheme("view-visible-symbolic" if show else "view-hidden-symbolic")
                    if icon.isNull():icon=QIcon.fromTheme("view-visible" if show else "view-hidden")
                    if icon.isNull():button.setText("◉" if show else "⊘")
                    else:button.setIcon(icon)
                    button.setToolTip("在翻译窗口显示" if show else "已在翻译窗口隐藏")
                eye.setChecked(key not in self.settings.preferences().get("translation_hidden_services",[]))
                paint(eye,eye.isChecked())
                eye.setEnabled(on)
                if not on:eye.setToolTip("启用服务后可设置翻译窗口是否显示结果")
                eye.toggled.connect(lambda show,b=eye,k=key:(paint(b,show),self.show_result(k,show)))
                strip.addWidget(eye)
            check=ServiceSwitch();check.setAccessibleName('启用 '+names[key]);check.setChecked(on)
            check.setToolTip('启用或停用此服务')
            check.toggled.connect(lambda yes,k=key:self.toggle(k,yes));strip.addWidget(check)
            if key.startswith('service:'):
                for title,slot in [('编辑',lambda checked=False,k=key:self.edit(k.removeprefix('service:'))),
                                   ('删除',lambda checked=False,k=key:self.remove(k))]:
                    button=CardAction(title);button.clicked.connect(slot);strip.addWidget(button)
            self.rows.addWidget(row);localize(row)

def attach(settings,layout,purpose,engine,edit,refresh,add,order):
    kind='翻译' if purpose=='translation' else '识别'
    panel=ServicePanel(settings,purpose,engine,edit,refresh)
    old_controls=[]
    for index in range(layout.count()):
        item=layout.itemAt(index)
        if isinstance(item.layout(),QFormLayout):
            form=item.layout()
            for i in range(form.count()):
                widget=form.itemAt(i).widget()
                if widget:old_controls.append(widget)
    layout.removeWidget(order);layout.removeWidget(add)
    for widget in old_controls:widget.hide()
    layout.insertWidget(0,panel)
    layout.addSpacing(10)
    foot=QHBoxLayout();layout.addLayout(foot)
    options=QPushButton('调用选项');options.setCheckable(True)
    def show_options(on):
        for widget in old_controls:widget.setVisible(on)
    options.toggled.connect(show_options)
    from service_order import OrderDialog
    def choose_order():
        dialog=OrderDialog(settings.directory,purpose,engine.currentData(),settings)
        if dialog.exec():
            engine.setCurrentIndex(engine.findData("ordered"))
            panel.render()
    order.clicked.connect(choose_order)
    foot.addWidget(options);foot.addWidget(order);foot.addStretch()
    plugin=QPushButton('添加插件'+kind+'服务');plugin.clicked.connect(panel.choose_plugin)
    primary(add);foot.addWidget(plugin);foot.addWidget(add)
    engine.currentIndexChanged.connect(panel.render)
    settings.tree.currentItemChanged.connect(lambda *_:panel.render() if panel.isVisible() else None)
    panel.render()
    return panel
