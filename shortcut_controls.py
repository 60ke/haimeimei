"""Grouped hotkey cards and single-chord recording controls."""
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtGui import QIcon,QKeySequence
from PyQt6.QtWidgets import (QFrame,QHBoxLayout,QLabel,QPushButton,QScrollArea,
                             QVBoxLayout,QWidget)
from gi.repository import GLib
from settings_style import Card,Switch,colors
from ui_locale import render

GROUPS=(('行为',('toggle-hotkeys','toggle-selection')),
        ('输入',('voice','local','field')),
        ('选区',('local-selection','translate-copy','replace','speak')),
        ('截图',('capture','pin','capture-copy','ocr','shot','overlay','barcode','ocr-copy','shot-copy')))

class Recorder(QPushButton):
    def __init__(self,label,save,cancel):
        super().__init__();self.recording=False;self.save=save;self.cancel=cancel
        self.setAccessibleName('录入快捷键: '+label);self.setToolTip('录入快捷键: '+label)
        self.setIcon(QIcon.fromTheme('input-keyboard'));self.setFixedSize(29,27);self.setFlat(True)
        self.clicked.connect(self.begin)
    def begin(self):
        self.recording=True;self.setFocus(Qt.FocusReason.OtherFocusReason);self.cancel(True)
    def end(self):
        self.recording=False;self.cancel(False)
    def focusOutEvent(self,event):
        if self.recording:self.end()
        super().focusOutEvent(event)
    def keyPressEvent(self,event):
        if not self.recording:return super().keyPressEvent(event)
        if event.isAutoRepeat():event.accept();return
        if event.key()==Qt.Key.Key_Escape:self.end()
        elif event.key() not in (Qt.Key.Key_Control,Qt.Key.Key_Shift,Qt.Key.Key_Alt,Qt.Key.Key_Meta,Qt.Key.Key_AltGr,Qt.Key.Key_unknown):
            self.recording=False;self.save(QKeySequence(event.keyCombination()).toString(QKeySequence.SequenceFormat.PortableText))
        event.accept()

class BindingRow(QWidget):
    def __init__(self,manager,action,label,report,lang):
        super().__init__();self.manager=manager;self.action=action;self.report=report;self.lang=lang
        row=QHBoxLayout(self);row.setContentsMargins(0,3,0,3);row.setSpacing(5);self.setMinimumHeight(49)
        row.addWidget(QLabel(label),1)
        self.caps=QWidget();self.keys=QHBoxLayout(self.caps);self.keys.setContentsMargins(0,0,0,0);self.keys.setSpacing(3);row.addWidget(self.caps)
        self.record=Recorder(label,self.save,self.recording);row.addWidget(self.record)
        clear=QPushButton();clear.setFlat(True);clear.setFixedSize(28,27)
        clear.setIcon(QIcon.fromTheme('edit-clear'));clear.setAccessibleName('清空: '+label);clear.setToolTip('清空: '+label)
        clear.clicked.connect(lambda:self.save(''));row.addWidget(clear)
        self.state=QLabel();self.state.setAlignment(Qt.AlignmentFlag.AlignCenter);self.state.setFixedSize(139,20);row.addWidget(self.state)
        self.refresh()
    def recording(self,on):
        if on:self.badge('请按快捷键','recording')
        else:self.refresh()
    def badge(self,text,mode):
        c=colors();bg={'active':'#d9f2e0','recording':c['active'],'ordinary':c['page']}[mode]
        fg={'active':'#187e41','recording':c['accent'],'ordinary':c['ink']}[mode]
        self.state.setStyleSheet(f'background:{bg};color:{fg};border-radius:8px;padding:2px')
        self.state.setText(render(text,self.lang()))
    def save(self,sequence):
        try:
            self.manager.bind(self.action,sequence);self.report('')
        except (ValueError,GLib.Error) as error:self.report(str(error))
        self.record.recording=False;self.refresh()
    def refresh(self):
        while self.keys.count():
            item=self.keys.takeAt(0).widget();item.hide();item.deleteLater()
        value=self.manager.text(self.action)
        if not isinstance(value,str):value=''
        parts=value.split('+') if value else ['—']
        if value.endswith('++'):parts=[*parts[:-2],'+']
        for part in parts:
            k=QLabel(part);k.setAlignment(Qt.AlignmentFlag.AlignCenter);k.setMinimumWidth(18);k.setFixedHeight(20)
            k.setStyleSheet(f'background:{colors()["page"]};border-radius:4px;padding:1px 3px;');self.keys.addWidget(k)
        active=self.action=='toggle-hotkeys' or self.manager.active is not False
        self.snapshot=(value,active,self.lang())
        self.badge('已禁用' if not active else '已注册' if value else '未注册','active' if value and active else 'ordinary')

class ShortcutPage(QWidget):
    def __init__(self,manager,parent=None):
        super().__init__(parent);self.manager=manager;self.bindings=[]
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        scroll=QScrollArea();scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True)
        container=QWidget();container.setObjectName("preferenceBody");scroll.setWidget(container);outer.addWidget(scroll)
        rows=QVBoxLayout(container);rows.setContentsMargins(24,15,24,16);rows.setSpacing(0);rows.addStretch()
        self.status=QLabel();self.status.setWordWrap(True);self.status.setStyleSheet('color:#bb3539;padding:4px;');outer.addWidget(self.status);self.status.hide()
        def report(message):self.status.setText(message);self.status.setVisible(bool(message))
        def lang():
            from PyQt6.QtWidgets import QApplication
            return getattr(getattr(QApplication.instance(),'manggo_chrome',None),'language','zh')
        known={key for _,actions in GROUPS for key in actions}
        groups=[*GROUPS,('其他动作',tuple(key for key in manager.actions if key not in known and not key.startswith('language-pair/')))]
        for title,actions in groups:
            actions=[key for key in actions if key in manager.actions]
            if not actions and title!='行为':continue
            card=Card(rows,title)
            if title=='行为':
                full=Switch('在全屏应用中禁用快捷键')
                import translate
                cfg=parent.preferences() if parent and hasattr(parent,'preferences') else translate.prefs()
                full.setChecked(cfg.get('disable_fullscreen_shortcuts',False))
                if parent and hasattr(parent,'setting'):full.toggled.connect(lambda on:parent.setting('disable_fullscreen_shortcuts',on))
                holder=QWidget();line=QVBoxLayout(holder);line.setContentsMargins(0,0,0,3);line.setSpacing(0);line.addWidget(full)
                note=QLabel("当活动窗口全屏时暂停触发常规快捷键。");note.setStyleSheet("color:#777;");note.setWordWrap(True);line.addWidget(note);card.add(holder)
            for key in actions:
                binding=BindingRow(manager,key,manager.actions[key],report,lang);card.add(binding);self.bindings.append(binding)
        if parent and hasattr(parent,'preferences'):
            from language_hotkeys import PairControls
            rows.insertWidget(rows.count()-1,PairControls(manager,parent))
        self.timer=QTimer(self);self.timer.setInterval(500);self.timer.timeout.connect(self.sync_status)
    def sync_status(self):
        for binding in self.bindings:
            active=binding.action=='toggle-hotkeys' or self.manager.active is not False
            text=self.manager.text(binding.action)
            if not binding.record.recording and binding.snapshot!=(text if isinstance(text,str) else '',active,binding.lang()):binding.refresh()
    def showEvent(self,event):
        super().showEvent(event);self.sync_status();self.timer.start()
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)
