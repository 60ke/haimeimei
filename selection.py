"""Opt-in Wayland primary-selection actions. Read text only on explicit action."""
from PyQt6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
from PyQt6.QtGui import QCursor,QIcon
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QToolButton
import translate
import subprocess
import sys
from pathlib import Path

class SelectionBar(QFrame):
    def __init__(self, translator):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.owner = translator
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        row = QHBoxLayout(self)
        self.setWindowTitle("韩梅梅 · 划词助手")
        self.buttons = {}
        commands = [("翻译", self.lookup),("翻译并复制", lambda: self.dispatch("translate-copy")),
                    ("翻译并替换", lambda: self.dispatch("replace")),("朗读",lambda: self.dispatch("speak")),
                    ("复制", self.copy),("粘贴",lambda:self.dispatch("paste")),("关闭",self.hide)]
        for label, action in commands:
            button = QToolButton()
            button.setText(label)
            button.clicked.connect(action)
            self.buttons[label] = button
            button.setVisible(translate.prefs().get("selection_actions",{}).get(label,label in ("翻译","复制","粘贴","关闭")))
            row.addWidget(button)
        self.update_layout(translate.prefs().get("selection_vertical", False))
        from pointer_clicks import PointerClicks
        self.clicks=PointerClicks(self)
        self.plugins={}
        self.apply_display(translate.prefs().get("selection_display","icon"))
        self.monitor = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('LD_LIBRARY_PATH', translate.ENV['LD_LIBRARY_PATH'])
        self.monitor.setProcessEnvironment(env)
        self.monitor.readyReadStandardOutput.connect(self.changed)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self.hide)

    def apply_display(self,mode):
        styles={'text':Qt.ToolButtonStyle.ToolButtonTextOnly,'both':Qt.ToolButtonStyle.ToolButtonTextBesideIcon}
        from app_icons import MonoIcon
        from PyQt6.QtCore import QSize
        icons=['translate','edit-copy','edit-find-replace','audio-volume-high','edit-copy','edit-paste','window-close']
        for (label,button),icon in zip(self.buttons.items(),icons):
            button.setAccessibleName(label);button.setToolTip(label);button.setIcon(QIcon(MonoIcon(label[:1],icon)));button.setIconSize(QSize(18,18))
            button.setToolButtonStyle(styles.get(mode,Qt.ToolButtonStyle.ToolButtonIconOnly))
        self.adjustSize()

    def refresh_plugins(self):
        from plugin_choice import plugin_services
        available=dict((identifier,label) for label,identifier in plugin_services("action"))
        for identifier in self.plugins.keys()-available.keys():self.plugins.pop(identifier).deleteLater()
        for identifier,label in available.items():
            if identifier in self.plugins:continue
            button=QToolButton();button.setText(label);button.setToolTip(label)
            def trigger(_,service=identifier):
                from active_target import active_window
                try:window=active_window()
                except ValueError:return
                def invoke(text):
                    child=QProcess(self)
                    child.finished.connect(child.deleteLater)
                    child.errorOccurred.connect(lambda _:child.deleteLater() if child.state()==QProcess.ProcessState.NotRunning else None)
                    child.start(sys.executable,[str(Path(__file__).with_name("selection_plugins.py")),service,window])
                    child.write(text.encode());child.closeWriteChannel()
                self.perform(invoke)
            button.clicked.connect(trigger)
            self.layout().addWidget(button);self.plugins[identifier]=button

    def dispatch(self, action):
        self.hide()
        subprocess.Popen([sys.executable,str(Path(__file__).with_name('translate.py')),action])

    def update_layout(self, vertical):
        from PyQt6.QtWidgets import QBoxLayout
        self.layout().setDirection(QBoxLayout.Direction.TopToBottom if vertical else QBoxLayout.Direction.LeftToRight)
        self.adjustSize()

    def enable(self, enabled):
        self.clicks.enable(enabled and not translate.prefs().get("selection_double",True))
        if enabled:
            self.refresh_plugins()
            self.placement(True)
            self.monitor.start(str(translate.PRIMARY), [])
        else:
            self.placement(False)
            self.monitor.kill()
            self.hide()

    def placement(self, enabled):
        # Use the actual desktop session only, never the host compositor of a nested test.
        if not translate.os.environ.get("KDE_FULL_SESSION") or "test" in translate.os.environ.get("WAYLAND_DISPLAY",""):
            return
        base=["gdbus","call","--session","--dest","org.kde.KWin","--object-path","/Scripting","--method"]
        name="manggo-replica-selection"
        try:
            def call(method,*args):
                return subprocess.run(base+["org.kde.kwin.Scripting."+method,*args],
                                      capture_output=True,timeout=2)
            call("unloadScript",name)
            if not enabled and getattr(self,'script_path',None):
                self.script_path.unlink(missing_ok=True)
                self.script_path=None
            if enabled:
                import tempfile
                cfg=translate.prefs()
                source=(Path(__file__).parent/"native/selection-placement.js").read_text()
                for key,placeholder in [('selection_dx','OFFSET_X'),('selection_dy','OFFSET_Y')]:
                    source=source.replace(placeholder,str(max(-200,min(200,int(cfg.get(key,12))))))
                with tempfile.NamedTemporaryFile(mode='w',dir=translate.os.environ['XDG_RUNTIME_DIR'],suffix='.js',delete=False) as script:
                    script.write(source)
                old=getattr(self,'script_path',None)
                self.script_path=Path(script.name)
                if old:old.unlink(missing_ok=True)
                call("loadScript",str(self.script_path),name)
                call("start")
        except (OSError,subprocess.TimeoutExpired):
            pass

    def changed(self):
        events=bytes(self.monitor.readAllStandardOutput()).splitlines()
        if not events or events[-1] != b'show':
            self.hide()
            return
        if self.owner.isActiveWindow():
            return
        cfg=translate.prefs()
        if not cfg.get("selection_double",True) and self.clicks.recent_double():return
        if cfg.get("selection_apps") or cfg.get("selection_filter")=="allow":
            from active_target import active_application
            from selection_preferences import allows
            from gi.repository import GLib
            try:allowed=allows(active_application(),cfg.get("selection_filter","deny"),cfg.get("selection_apps",[]))
            except (ValueError,GLib.Error):allowed=False
            if not allowed:self.hide();return
        self.refresh_plugins()
        self.move(QCursor.pos())
        self.show()
        self.dismiss.start(5000)

    def perform(self, action):
        self.hide()
        try:
            text = translate.selected()
        except (OSError, ValueError, translate.subprocess.SubprocessError):
            return
        action(text)

    def lookup(self):
        def submit(text):
            self.owner.accept_text("selection-translation",text)
        self.perform(submit)

    def copy(self):
        self.perform(translate.copy)

def SelectionSettings(bar,toggle,settings):
    from PyQt6.QtWidgets import QComboBox
    from settings_style import Card,Switch,make_page,segmented
    from selection_preview import Preview
    page,body=make_page('划词助手')
    preview=Preview(bar)
    body.insertWidget(body.count()-1,preview)
    cfg=settings.preferences()
    card=Card(body,'基础设置')
    enabled=Switch('启用划词助手')
    enabled.setChecked(toggle.isChecked());enabled.toggled.connect(toggle.setChecked)
    toggle.toggled.connect(enabled.setChecked);card.add(enabled)
    double=Switch('监听鼠标双击');double.setChecked(cfg.get('selection_double',True))
    double.setToolTip('开启后，双击选中文字也会显示划词助手。')
    def policy(on):
        settings.setting('selection_double',on)
        bar.clicks.enable(bar.monitor.state().value!=0 and not on)
    double.toggled.connect(policy);card.add(double)
    layout=QComboBox();layout.addItems(['横向','纵向'])
    layout.setCurrentIndex(int(cfg.get('selection_vertical',False)))
    def change(index):
        settings.setting('selection_vertical',bool(index))
        bar.update_layout(bool(index));preview.update_options(settings.preferences())
    layout.currentIndexChanged.connect(change)
    segmented(card,layout,'排列方向',['水平排列','垂直排列'])
    from selection_preferences import populate
    populate(body,card,bar,settings,preview)
    actions=Card(body,'划词动作')
    required=Switch('翻译');required.setChecked(True);required.setEnabled(False);actions.add(required)
    def change_action(label,on):
        values=settings.preferences().get('selection_actions',{})
        values[label]=on
        settings.setting('selection_actions',values)
        bar.buttons[label].setVisible(on);bar.adjustSize()
        preview.update_options(settings.preferences())
    for label in ('翻译并复制','翻译并替换','朗读','复制','粘贴'):
        check=Switch(label)
        check.setChecked(cfg.get('selection_actions',{}).get(label,label in ('复制','粘贴')))
        check.toggled.connect(lambda on,t=label:change_action(t,on))
        actions.add(check)
    preview.update_options(cfg)
    return page
