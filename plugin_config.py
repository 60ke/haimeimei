"""Render the schema from the selected plugin; drafts are sent via stdin to the worker."""
import json
from pathlib import Path
import sys

from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,
    QFormLayout,QGroupBox,QLabel,QLineEdit,QPlainTextEdit,QPushButton,QScrollArea,QSpinBox,QVBoxLayout,QWidget)

class ConfigDialog(QDialog):
    def __init__(self,catalog,manifest,service,parent=None):
        super().__init__(parent)
        self.catalog,self.ident,self.service=catalog,manifest['id'],service
        self.setWindowTitle(service.get('displayName',service['id'])+' · 插件配置')
        self.resize(540,520)
        outer=QVBoxLayout(self)
        scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
        body=QWidget();scroll.setWidget(body);layout=QVBoxLayout(body)
        self.readers=[]
        saved=catalog.settings(self.ident,service['id'])
        for name,schema,current in zip(('共享配置','服务配置'),(manifest,service),saved):
            readers=[]
            self.readers.append(readers)
            group=QGroupBox(name)
            form=QFormLayout(group)
            for field in schema.get('config',[]):
                key=field.get('key')
                if not key:continue
                value=current.get(key,field.get('default'))
                control,reader=self.field(field,value)
                control.setObjectName(key);control.setAccessibleName(key);form.addRow(field.get('label',key),control)
                control.setToolTip(field.get('description',''))
                readers.append((field,reader))
            if readers:layout.addWidget(group)
        if not any(self.readers):layout.addWidget(QLabel('此服务无需配置'))
        permissions=set(manifest.get('permissions',[]))|set(service.get('permissions',[]))
        if permissions:layout.addWidget(QLabel('声明权限　'+'、'.join(sorted(permissions))))
        layout.addStretch()
        self.status=QLabel();self.status.setWordWrap(True);outer.addWidget(self.status)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        self.test=self.buttons.addButton('测试连接',QDialogButtonBox.ButtonRole.ActionRole)
        self.test.clicked.connect(self.validate)
        self.buttons.accepted.connect(self.save);self.buttons.rejected.connect(self.reject);outer.addWidget(self.buttons)
        self.process=QProcess(self);self.process.finished.connect(self.finished)

    def field(self,field,value):
        kind=field.get('control','text')
        if kind=='select':
            w=QComboBox();w.setEditable(bool(field.get('editable')))
            for o in field.get('options',[]):w.addItem(str(o['label']),o['value'])
            idx=w.findData(value)
            if idx<0 and w.isEditable() and value is not None:w.setEditText(str(value))
            else:w.setCurrentIndex(idx)
            return w,lambda:w.currentData() if w.currentIndex()>=0 and w.itemText(w.currentIndex())==w.currentText() else w.currentText()
        if kind=='boolean':
            w=QCheckBox();w.setChecked(bool(value));return w,w.isChecked
        if kind in ('integer','decimal'):
            w=QSpinBox() if kind=='integer' else QDoubleSpinBox()
            if kind=='decimal':w.setDecimals(6)
            w.setRange(-2147483647,2147483647);w.setValue(value or 0);return w,w.value
        if kind=='textarea':
            w=QPlainTextEdit(str(value or ''));w.setMaximumHeight(76);return w,w.toPlainText
        w=QLineEdit(str(value or ''));w.setPlaceholderText(field.get('placeholder',''))
        if kind=='password' or field.get('secret'):w.setEchoMode(QLineEdit.EchoMode.Password)
        return w,w.text

    def values(self):
        values=[]
        for readers in self.readers:
            fields={}
            for f,read in readers:
                value=read()
                if f.get('required') and value in (None,''):
                    raise ValueError('请填写 '+f.get('label',f['key']))
                fields[f['key']]=value
            values.append(fields)
        return values

    def save(self):
        try:self.catalog.save_settings(self.ident,self.service['id'],*self.values())
        except ValueError as error:self.status.setText(str(error));return
        self.accept()

    def validate(self):
        try:draft=self.values()
        except ValueError as error:self.status.setText(str(error));return
        self.test.setEnabled(False);self.status.setText('正在测试…')
        self.process.start(sys.executable,[str(Path(__file__).with_name('plugin_runtime.py')),'--validate'])
        self.process.write(json.dumps({'directory':str(self.catalog.root),'plugin':self.ident,
            'service':self.service['id'],'kind':self.service['kind'],'draft':draft}).encode());self.process.closeWriteChannel()

    def finished(self,code,status):
        self.test.setEnabled(True)
        data=self.process.readAllStandardError() if code else self.process.readAllStandardOutput()
        self.status.setText(bytes(data).decode(errors='replace').strip())

    def done(self,code):
        if self.process.state()!=QProcess.ProcessState.NotRunning:
            self.process.kill();self.process.waitForFinished(800)
        super().done(code)
