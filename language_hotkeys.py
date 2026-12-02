"""KDE shortcuts that set a primary and a fallback translation language."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,QKeySequenceEdit,
                             QLabel,QPushButton,QVBoxLayout,QWidget)
from languages import LANGUAGES, CODES
from hotkeys import PORTABLE

NAMES=dict((tag,name) for name,tag in LANGUAGES)

def action_name(primary,fallback):
    return 'language-pair/'+primary+'/'+fallback

def bindings(config):
    actions={}
    for entry in config.get('language_pairs',[]):
        if not isinstance(entry,list) or len(entry)!=2:continue
        primary,fallback=entry
        if primary in CODES and fallback in CODES and primary!=fallback:
            actions[action_name(primary,fallback)]=NAMES[primary]+' / '+NAMES[fallback]
    return actions

class PairControls(QWidget):
    def __init__(self,manager,settings):
        super().__init__()
        self.manager,self.settings=manager,settings
        self.body=QVBoxLayout(self)
        self.body.setContentsMargins(0,0,0,0)
        self.body.addWidget(QLabel('切换目标语言'))
        self.add_button=QPushButton('添加语言组合')
        self.body.addWidget(self.add_button)
        self.add_button.clicked.connect(self.add_pair)
        self.rows={}
        for action,label in bindings(settings.preferences()).items():
            self.show_pair(action,label)

    def show_pair(self,action,label):
        row=QWidget()
        layout=QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
        layout.addWidget(QLabel(label),1)
        editor=QKeySequenceEdit(QKeySequence(self.manager.text(action)))
        editor.setAccessibleName('录入快捷键: '+label);editor.setMaximumSequenceLength(1)
        status=QLabel()
        def bind():
            try:
                self.manager.bind(action,editor.keySequence().toString(PORTABLE));status.clear()
            except Exception as err:status.setText(str(err))
            editor.setKeySequence(QKeySequence(self.manager.text(action)))
        editor.editingFinished.connect(bind)
        layout.addWidget(editor);layout.addWidget(status)
        delete=QPushButton('删除组合')
        def remove():
            self.manager.remove(action)
            pairs=[k.split('/')[1:] for k in self.rows if k!=action]
            self.settings.setting('language_pairs',pairs)
            self.rows.pop(action);row.deleteLater()
        delete.clicked.connect(remove);layout.addWidget(delete)
        self.body.insertWidget(self.body.count()-1,row)
        self.rows[action]=row

    def add_pair(self):
        dialog=QDialog(self);dialog.setWindowTitle('添加语言组合');form=QFormLayout(dialog)
        primary,secondary=QComboBox(),QComboBox()
        for label,tag in LANGUAGES[1:]:
            primary.addItem(label,tag);secondary.addItem(label,tag)
        secondary.setCurrentIndex(1);form.addRow('目标语言',primary);form.addRow('备用目标语言',secondary)
        message=QLabel();form.addRow(message)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        def add():
            p,s=primary.currentData(),secondary.currentData();action=action_name(p,s)
            if p==s or action in self.rows:message.setText('请选择两个不同的语言，且组合不能重复。');return
            label=NAMES[p]+' / '+NAMES[s]
            self.manager.register(action,label)
            self.show_pair(action,label)
            self.settings.setting('language_pairs',[k.split('/')[1:] for k in self.rows])
            dialog.accept()
        buttons.accepted.connect(add);buttons.rejected.connect(dialog.reject);form.addRow(buttons);dialog.exec()
