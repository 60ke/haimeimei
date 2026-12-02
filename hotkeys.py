"""KDE shortcut registration. Construct Hotkeys(action_id_to_label, on_action) once in the main app.
Pass that instance to HotkeysPage(manager). KDE persists the binding, and the same process
receives activation while running. close() releases active ownership and keeps the saved keys.
"""
from gi.repository import Gio, GLib
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QKeySequenceEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

DEST='org.kde.kglobalaccel'
IFACE='org.kde.KGlobalAccel'
COMPONENT='org.kde.kglobalaccel.Component'
PORTABLE=QKeySequence.SequenceFormat.PortableText
RESERVED={'Ctrl+V','Ctrl+Shift+V','Meta+V','Shift+Ins','Shift+Insert'}


class Hotkeys:
    def __init__(self, actions, callback, component='manggoreplica'):
        self.actions=dict(actions)
        self.callback=callback
        self.component=component
        self.keys={}
        self.released=None
        self.active=True
        self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        for action in self.actions:
            ident=self.ident(action)
            self.call('doRegister','(as)',(ident,))
            self.keys[action]=self.call('setShortcut','(asaiu)',(ident,[],2))[0]
        self.subscription=self.bus.signal_subscribe(DEST,COMPONENT,'globalShortcutPressed',None,
            component,Gio.DBusSignalFlags.NONE,self.on_activation)

        self.release_subscription=self.bus.signal_subscribe(DEST,COMPONENT,'globalShortcutReleased',None,
            component,Gio.DBusSignalFlags.NONE,self.on_release)

    def on_release(self,bus,sender,path,interface,member,parameters):
        _,action,_=parameters.unpack()
        if self.released:QTimer.singleShot(0,lambda:self.released(action))

    def initialize_defaults(self):
        # KDE saves an explicit empty shortcut. Remember initialization separately
        # so clearing a key or declining an occupied binding survives restart.
        import translate
        marker=translate.CONFIG/'default-shortcuts-v1'
        if marker.exists():return
        for action,key in (('local','Alt+G'),('local-selection','Alt+D'),('capture','Alt+Z'),
                           ('ocr','Alt+X'),('shot','Alt+C')):
            if action in self.keys and not self.keys[action]:
                try:self.bind(action,key)
                except (ValueError,GLib.Error):pass
        translate.CONFIG.mkdir(parents=True,exist_ok=True)
        marker.touch(mode=0o600,exist_ok=True)

    def register(self,action,label):
        if action in self.actions:return
        self.actions[action]=label
        ident=self.ident(action)
        self.call('doRegister','(as)',(ident,))
        self.keys[action]=self.call('setShortcut','(asaiu)',(ident,[],2))[0]
        if not self.active:self.call('setInactive','(as)',(ident,))

    def remove(self,action):
        self.call('unRegister','(as)',(self.ident(action),))
        del self.actions[action],self.keys[action]

    def ident(self, action):
        return [self.component,action,'韩梅梅',self.actions[action]]

    def call(self,method,signature,values):
        reply=self.bus.call_sync(DEST,'/kglobalaccel',IFACE,method,
            GLib.Variant(signature,values),None,Gio.DBusCallFlags.NONE,3000,None)
        return reply.unpack()

    def on_activation(self,bus,sender,path,interface,member,parameters):
        _,action,_=parameters.unpack()
        if (self.active or action == 'toggle-hotkeys') and action in self.actions:
            QTimer.singleShot(0, lambda: self.callback(action))

    def text(self,action):
        keys=self.keys[action]
        return QKeySequence(keys[0]).toString(PORTABLE) if keys else ''

    def bind(self,action,text):
        seq=QKeySequence.fromString(text,PORTABLE)
        values=[]
        if text:
            if seq.count()!=1 or not seq[0].keyboardModifiers().value:
                raise ValueError('请选择带修饰键的单个组合键')
            normalized=seq.toString(PORTABLE)
            if not normalized or normalized in RESERVED:
                raise ValueError('此按键保留给系统粘贴，请更换组合键')
            code=seq[0].toCombined()
            owner=self.call('action','(i)',(code,))[0]
            if owner and owner[:2]!=self.ident(action)[:2]:
                raise ValueError('快捷键已被占用：'+(owner[-1] or owner[0]))
            values=[code]
        actual=self.call('setShortcut','(asaiu)',(self.ident(action),values,6))[0]
        self.keys[action]=actual
        if not self.active and action != 'toggle-hotkeys':
            self.call('setInactive', '(as)', (self.ident(action),))
        if actual!=values:
            raise ValueError('系统未接受该快捷键')

    def set_active(self, enabled):
        if self.active == enabled:
            return
        for action in self.actions:
            if action == "toggle-hotkeys":
                continue
            ident = self.ident(action)
            if enabled:
                self.call('doRegister', '(as)', (ident,))
                self.keys[action] = self.call('setShortcut', '(asaiu)', (ident, [], 2))[0]
            else:
                self.call('setInactive', '(as)', (ident,))
        self.active = enabled

    def close(self):
        self.bus.signal_unsubscribe(self.subscription)
        self.bus.signal_unsubscribe(self.release_subscription)
        for action in self.actions:
            self.call('setInactive','(as)',(self.ident(action),))


from shortcut_controls import ShortcutPage as HotkeysPage
