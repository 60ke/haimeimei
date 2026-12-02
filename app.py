#!/usr/bin/python3
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QProcessEnvironment, QProcess, Qt, QTimer, QEvent, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow, QMenu, QPlainTextEdit,
    QTextEdit, QPushButton, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget,
)
import translate
from branding import application_icon

ROOT = Path(__file__).resolve().parent

class TranslationInput(QPlainTextEdit):
    submitted = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.composing = False

    def inputMethodEvent(self, event):
        self.composing = bool(event.preeditString())
        super().inputMethodEvent(event)

    def keyPressEvent(self, event):
        if not self.composing and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if modifiers == Qt.KeyboardModifier.NoModifier:
                if not event.isAutoRepeat():
                    self.submitted.emit()
                event.accept()
                return
            if modifiers == Qt.KeyboardModifier.ControlModifier:
                self.insertPlainText("\n")
                event.accept()
                return
        super().keyPressEvent(event)


class Translator(QMainWindow):
    def __init__(self):
        super().__init__()
        from records import RecordStore
        self.window_kind="input-translation"
        self.store = RecordStore()
        self.setWindowTitle("翻译 — 韩梅梅")
        self.resize(428, 322)
        def compact(button, name, symbol, size):
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.setText(symbol)
            button.setFixedSize(size, size)
            button.setFlat(True)
            return button
        layout = QVBoxLayout()
        header = QHBoxLayout()
        layout.setContentsMargins(36, 30, 36, 36)
        layout.setSpacing(6)
        actions = QMenu(self)
        for key, label in translate.ACTIONS.items():
            if key == "local":
                actions.addAction(label, self.present)
            else:
                actions.addAction(label, lambda checked=False, k=key: subprocess.Popen(
                    [sys.executable, str(ROOT / "translate.py"), k]))
        tools = QToolButton()
        tools.setText("工具")
        tools.setMenu(actions)
        tools.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        pin = QPushButton("固定")
        pin.setCheckable(True)
        pin.toggled.connect(self.pin_window)
        pin.setAccessibleName("固定翻译窗口")
        pin.setChecked(bool(translate.prefs().get("pinned")))
        header.addWidget(compact(pin,"固定翻译窗口","⚑",24))
        header.addStretch()
        settings = QPushButton("⚙")
        settings.setAccessibleName("打开设置")
        settings.clicked.connect(self.open_settings)
        header.addWidget(compact(settings,"打开设置","⚙",24))
        close = QPushButton("关闭")
        close.clicked.connect(self.hide)
        header.addWidget(compact(close,"关闭翻译窗口","×",24))
        layout.addLayout(header)
        self.source = TranslationInput()
        self.source.submitted.connect(self.start)
        self.source.setToolTip("Enter 翻译，Ctrl+Enter 换行")
        self.source.setPlaceholderText("输入待翻译文本")
        self.source.setAccessibleName("原文")
        self.source.setMinimumHeight(88)
        self.source.setMaximumHeight(100)
        layout.addWidget(self.source)
        self.submit = QPushButton("翻译")
        self.submit.clicked.connect(self.start)
        editing = QHBoxLayout()
        for label, callback in [("复制原文", lambda: QApplication.clipboard().setText(self.source.toPlainText())),
                                ("粘贴并翻译", self.paste_translate), ("删除换行", self.join_lines)]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            editing.addWidget(compact(button,label,{"复制原文":"⧉","粘贴并翻译":"▤","删除换行":"↵"}[label],32))
        editing.addStretch()
        editing.addWidget(compact(self.submit,"翻译","➜",32))
        layout.addLayout(editing)
        languages = QHBoxLayout()
        self.languages = []
        for label in ["源语言","目标语言"]:
            box = QComboBox()
            box.setAccessibleName(label)
            from language_options import populate_box
            populate_box(box,translate.prefs())
            languages.addWidget(box)
            self.languages.append(box)
        swap = QPushButton("⇄")
        swap.setAccessibleName("切换语言")
        swap.clicked.connect(self.swap_languages)
        languages.insertWidget(1, compact(swap,"切换语言","⇄",32))
        layout.addLayout(languages)
        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.disclosure = QToolButton()
        self.disclosure.setText("本地翻译   ▾")
        self.disclosure.setCheckable(True)
        self.disclosure.setAccessibleName("展开结果")
        self.disclosure.toggled.connect(self.result.setVisible)
        self.disclosure.toggled.connect(lambda opened: self.resize(self.width(), 465 if opened else 322))
        layout.addWidget(self.disclosure)
        self.result.hide()
        layout.addWidget(self.result)
        copy = QPushButton("复制译文")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.result.toPlainText()))
        self.disclosure.toggled.connect(copy.setVisible)
        copy.hide()
        layout.addWidget(copy)
        body = QWidget()
        body.setLayout(layout)
        self.setCentralWidget(body)
        from translation_style import apply_translation_style
        apply_translation_style(self)
        from provider_results import AdditionalResults
        self.additional_results=AdditionalResults(self)
        self.findChild(QWidget,"translationCard").layout().addWidget(self.additional_results)
        self.last_input = translate.CONFIG / "last-input.txt"
        if translate.prefs().get("remember_source") and self.last_input.is_file():
            self.source.setPlainText(self.last_input.read_text())
        self.worker = QProcess(self)
        env=QProcessEnvironment.systemEnvironment()
        env.insert('MANGGO_PLUGIN_PROGRESS','1')
        self.worker.setProcessEnvironment(env)
        self.worker.readyReadStandardError.connect(self.read_progress)
        self.worker.finished.connect(self.finish)
        self.tray = QSystemTrayIcon(application_icon(), self)
        self.tray.setToolTip("韩梅梅")
        from selection import SelectionBar
        self.selection_bar = SelectionBar(self)
        selection = actions.addAction("启用划词助手")
        selection.setCheckable(True)
        selection.toggled.connect(self.selection_bar.enable)
        self.selection_action = selection
        selection.setChecked(translate.prefs().get("selection_enabled",False))
        selection.toggled.connect(lambda enabled: self.save_preference("selection_enabled",enabled))
        self.shortcuts_enabled = translate.prefs().get("shortcuts_enabled", True)
        hotkey_toggle = actions.addAction("启用所有快捷键")
        hotkey_toggle.setCheckable(True)
        hotkey_toggle.setChecked(self.shortcuts_enabled)
        hotkey_toggle.toggled.connect(lambda enabled: setattr(self, "shortcuts_enabled", enabled))
        hotkey_toggle.toggled.connect(lambda enabled:self.save_preference("shortcuts_enabled",enabled))
        from hotkeys import Hotkeys
        self.hotkey_toggle = hotkey_toggle
        bindings = {"toggle-hotkeys": "启用/禁用所有快捷键", "toggle-selection": "启用/禁用划词助手", **translate.ACTIONS}
        from language_hotkeys import bindings as saved_pairs
        bindings.update(saved_pairs(translate.prefs()))
        self.hotkeys = Hotkeys(bindings, self.run_shortcut)
        self.voice_worker=QProcess(self)
        self.voice_mode=None
        self.voice_key_down=False
        self.hotkeys.released=self.release_shortcut
        self.hotkeys.initialize_defaults()
        self.hotkeys.set_active(self.shortcuts_enabled)
        hotkey_toggle.toggled.connect(self.hotkeys.set_active)
        QApplication.instance().aboutToQuit.connect(self.hotkeys.close)
        actions.addAction("打开设置", self.open_settings)
        self.tray.setContextMenu(actions)
        self.actions_menu = actions
        self.tray.activated.connect(lambda reason: self.tray_click() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        actions.addSeparator()
        actions.addAction("退出", QApplication.quit)
        self.tray.show()

    def save_preference(self, key, value):
        import json, tempfile, os
        cfg=translate.prefs()
        cfg[key]=value
        translate.CONFIG.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=translate.CONFIG,mode="w",delete=False) as out:
            json.dump(cfg,out)
        os.replace(out.name,translate.CONFIG/"settings.json")

    def tray_click(self):
        from general_settings import tray_click
        tray_click(self,translate.prefs())

    def release_shortcut(self,action):
        if action=='voice':
            self.voice_key_down=False
            if self.voice_mode=='hold' and self.voice_worker.state()!=QProcess.ProcessState.NotRunning:
                self.voice_worker.write(b'stop\n')

    def run_shortcut(self, action):
        if action == "toggle-hotkeys":
            self.hotkey_toggle.toggle()
            return
        if not self.shortcuts_enabled:
            return
        if translate.prefs().get("disable_fullscreen_shortcuts"):
            from active_target import fullscreen
            if fullscreen(): return
        if action=='voice':
            if self.voice_key_down:return
            self.voice_key_down=True
            if self.voice_worker.state()==QProcess.ProcessState.NotRunning:
                self.voice_mode=translate.prefs().get('voice_trigger','hold')
                self.voice_worker.start(sys.executable,[str(ROOT/'translate.py'),'voice','--controlled'])
            elif self.voice_mode=='toggle':
                self.voice_worker.write(b'stop\n')
            return
        if action.startswith("language-pair/"):
            from language_hotkeys import bindings
            if action not in bindings(translate.prefs()):return
            _,target,fallback=action.split('/')
            self.save_preference("target",target)
            self.save_preference("secondary_target",fallback)
            self.languages[1].setCurrentIndex(0)
            if getattr(self,"settings_window",None):
                for box in self.settings_window.findChildren(QComboBox):
                    if box.accessibleName() in ("默认目标语言","备用目标语言"):
                        tag=target if box.accessibleName()=="默认目标语言" else fallback
                        box.setCurrentIndex(box.findData(tag))
            return
        if action == "toggle-selection":
            self.selection_action.toggle()
        elif action == "local":
            self.present()
        elif action == "preferences":
            self.open_settings()
        else:
            subprocess.Popen([sys.executable, str(ROOT / "translate.py"), action])

    def open_settings(self):
        from settings_ui import SettingsWindow
        if not getattr(self, "settings_window", None):
            self.settings_window = SettingsWindow(self)
            from translation_preferences import populate
            populate(self.settings_window)
            from translation_window import configure
            configure(self.settings_window)
            from plugin_choice import populate_plugin_choices
            populate_plugin_choices(self.settings_window)
            from services_ui import attach_services
            attach_services(self.settings_window)
            self.settings_window.tree.currentItemChanged.connect(lambda *_: populate_plugin_choices(self.settings_window))
            from selection import SelectionSettings
            self.settings_window.add_page("功能设置","划词助手",SelectionSettings(self.selection_bar,self.selection_action,self.settings_window))
            from hotkeys import HotkeysPage
            self.settings_window.add_page("", "热键设置", HotkeysPage(self.hotkeys,self.settings_window))
            from speech_settings_page import SpeechServices
            self.settings_window.add_page("服务设置","语音",SpeechServices(self.settings_window))
            from plugins_ui import PluginsPage
            self.settings_window.add_page("", "插件管理", PluginsPage())
            from records import RecordsPage
            self.settings_window.add_page("", "历史记录", RecordsPage(self.store,False,self.settings_window))
            from wordbook_services import WordbookServices
            self.settings_window.add_page("服务设置","生词本",WordbookServices(self.settings_window,self.store))
        self.settings_window.show()
        self.settings_window.raise_()

    def pin_window(self, enabled):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        self.show()

    def paste_translate(self):
        self.source.setPlainText(QApplication.clipboard().text())
        self.start()

    def join_lines(self):
        self.source.setPlainText(" ".join(self.source.toPlainText().splitlines()))

    def swap_languages(self):
        source, target = self.languages
        left, right = source.currentIndex(), target.currentIndex()
        source.setCurrentIndex(right)
        target.setCurrentIndex(left)

    def accept_text(self, kind, text):
        if kind not in ("input-translation","selection-translation","screenshot-translation"):
            return
        self.present(kind)
        if self.worker.state()!=QProcess.ProcessState.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished(1000)
        self.source.setPlainText(text)
        self.start(kind=kind)

    def open_page(self, page):
        self.open_settings()
        self.settings_window.select_page(page)

    def showEvent(self, event):
        from ui_locale import install_language
        install_language(QApplication.instance(),translate.prefs())
        super().showEvent(event)
        from translation_style import apply_colors
        apply_colors(self.findChild(QWidget,'translationCard'))
        if not self.result.toPlainText():
            from provider_results import display_services
            sources=display_services(translate.prefs())
            self.findChild(QLabel,'translationEngineLabel').setText(sources[0][1] if sources else '选择翻译服务')
        self.apply_visibility()
        if self.desktop_placement():
            from translation_window import position
            QTimer.singleShot(0,lambda:position(self,translate.prefs()))

    def desktop_placement(self):
        return QApplication.instance().desktopFileName()=="manggo-replica" and bool(translate.os.environ.get("KDE_FULL_SESSION"))

    def apply_visibility(self):
        cfg = translate.prefs()
        for name, hidden in [("translationEditor","hide_source"),("translationLanguages","hide_languages")]:
            widget = self.findChild(QWidget, name)
            if widget is not None:
                widget.setVisible(self.window_kind=="input-translation" or not cfg.get(hidden,False))

    def hideEvent(self, event):
        super().hideEvent(event)
        if not hasattr(self, "last_input"):
            return
        if self.desktop_placement():
            from translation_window import policy,geometry
            if policy(self,translate.prefs())=="remember-last":
                rect=geometry(self)
                if rect:self.save_preference("translation_last_xy",rect[:2])
        if self.window_kind!="input-translation":return
        if translate.prefs().get("remember_source"):
            from backup_tools import atomic_write
            atomic_write(self.last_input, self.source.toPlainText().encode())
        else:
            self.last_input.unlink(missing_ok=True)

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.Type.ActivationChange and self.isVisible() and
                not self.isActiveWindow() and self.window_kind=="input-translation" and translate.prefs().get("close_on_blur") and
                not self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint):
            QTimer.singleShot(0, self.hide_if_unfocused)

    def hide_if_unfocused(self):
        if not self.isActiveWindow() and not QApplication.activePopupWidget():
            self.hide()

    def present(self,kind="input-translation"):
        self.window_kind=kind if isinstance(kind,str) else "input-translation"
        self.apply_visibility()
        self.show()
        self.raise_()
        self.activateWindow()
        if self.window_kind=="input-translation":
            self.source.setFocus()
            if translate.prefs().get("remember_source"):self.source.selectAll()

    def start(self, _checked=False, *, kind="input-translation"):
        text = self.source.toPlainText()
        if not text.strip():
            return
        if self.worker.state() != QProcess.ProcessState.NotRunning:
            return
        self.disclosure.setChecked(True)
        self.submit.setEnabled(False)
        self.result.setPlainText("翻译中…")
        self.plugin_snapshot=None
        self.progress_text=""
        self.progress_bytes=b""
        self.worker_errors=[]
        self.pending_kind = kind
        self.pending_source = text
        cfg = translate.prefs()
        if cfg.get("show_preprocessed"):
            from translation_preferences import preprocess
            self.source.setPlainText(preprocess(text,cfg))
        from provider_results import display_services
        providers=display_services(cfg)
        self.additional_results.reset()
        if not providers:
            self.result.setPlainText("请在服务设置中启用并显示至少一个翻译服务")
            self.submit.setEnabled(True)
            return
        ident,title=providers[0]
        self.findChild(QLabel,"translationEngineLabel").setText(title)
        pair=[box.currentData() for box in self.languages]
        self.additional_results.submit(providers[1:],text,pair,cfg)
        self.worker.start(sys.executable,[str(ROOT/"app.py"),"--translate",*pair,ident])
        self.worker.write(text.encode())
        self.worker.closeWriteChannel()

    def read_progress(self):
        import json
        self.progress_bytes+=bytes(self.worker.readAllStandardError())
        lines=self.progress_bytes.split(b'\n')
        self.progress_bytes=lines.pop()
        for line in lines:
            if not line.startswith(b'MANGGO_PROGRESS '):
                self.worker_errors.append(line)
                continue
            try:
                event=json.loads(line.split(b' ',1)[1])
                from plugin_result import render
                if isinstance(event.get('snapshot'),dict):
                    self.plugin_snapshot=event['snapshot']
                    render(self,self.plugin_snapshot,translate.prefs().get('render_markdown'))
                elif isinstance(event.get('delta'),str):
                    self.progress_text+=event['delta']
                    self.result.setPlainText(self.progress_text)
            except (TypeError,ValueError,AttributeError):continue

    def finish(self, code, status):
        self.read_progress()
        output=b'\n'.join(self.worker_errors+[self.progress_bytes]) if code else bytes(self.worker.readAllStandardOutput())
        raw=output.decode(errors="replace").strip()
        from plugin_result import render
        snapshot=getattr(self,'plugin_snapshot',None) if code==0 else None
        self.plugin_snapshot=None
        markdown=translate.prefs().get("render_markdown")
        if not render(self,snapshot,markdown):
            if code==0 and markdown:self.result.setMarkdown(raw)
            else:self.result.setPlainText(raw)
        if code == 0:
            self.store.add(self.pending_source, raw, self.pending_kind)
            cfg=translate.prefs()
            mode=cfg.get("copy_result_mode","translated" if cfg.get("auto_copy") else "off")
            copied={"original":self.pending_source,"translated":self.result.toPlainText(),
                    "both":self.pending_source+"\n"+self.result.toPlainText()}
            if mode in copied:
                from copy_notification import automatic_copy
                automatic_copy(cfg,QApplication.clipboard().setText,copied[mode])
            if cfg.get("auto_window_size"):
                from translation_window import fit_result
                fit_result(self)
        self.submit.setEnabled(True)

if __name__ == "__main__":
    if sys.argv[1:2] == ["--translate"]:
        try:print(translate.translate(sys.stdin.read(), *sys.argv[2:4],engine_override=sys.argv[4] if len(sys.argv)>4 else None))
        except Exception as error:
            print(str(error),file=sys.stderr);sys.exit(1)
    else:
        app = QApplication(sys.argv)
        app.setApplicationDisplayName("韩梅梅")
        app.setWindowIcon(application_icon())
        app.setDesktopFileName("manggo-replica")
        from general_settings import apply_appearance
        apply_appearance(app,translate.prefs())
        app.setQuitOnLastWindowClosed(False)
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        name = "org.local.ManggoReplica"
        reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "RequestName",
                              GLib.Variant("(su)", (name, 4)), None, Gio.DBusCallFlags.NONE, 2000, None)
        page = sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--page" else ""
        kind=sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--input" else ""
        text=sys.stdin.read() if kind else ""
        if reply.unpack()[0] != 1:
            if "--background" in sys.argv:sys.exit(0)
            if kind:
                bus.emit_signal(name,"/org/local/ManggoReplica",name,"TranslateText",GLib.Variant("(ss)",(kind,text)))
            else:
                bus.emit_signal(name, "/org/local/ManggoReplica", name, "Present", GLib.Variant("(s)",(page,)))
            bus.flush_sync(None)
            sys.exit(0)
        window = Translator()
        bus.signal_subscribe(None, name, "Present", "/org/local/ManggoReplica", None,
                             Gio.DBusSignalFlags.NONE, lambda bus,sender,path,interface,member,args: window.open_page(args.unpack()[0]) if args.unpack()[0] else window.present())
        bus.signal_subscribe(None,name,"TranslateText","/org/local/ManggoReplica",None,
                             Gio.DBusSignalFlags.NONE,lambda bus,sender,path,interface,member,args:window.accept_text(*args.unpack()))
        if kind:window.accept_text(kind,text)
        elif page:window.open_page(page)
        elif translate.prefs().get("open_settings_on_start"):window.open_settings()
        elif "--background" not in sys.argv:window.show()
        sys.exit(app.exec())
