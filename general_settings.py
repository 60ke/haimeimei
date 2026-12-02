"""Desktop appearance, login and tray activation settings for 韩梅梅."""
import os
from pathlib import Path

from PyQt6.QtGui import QColor,QFont,QFontDatabase,QFontInfo,QPalette
from PyQt6.QtWidgets import QApplication,QMessageBox
from PyQt6.QtCore import QSignalBlocker,Qt

from backup_tools import atomic_write

ACTION_LABELS = [("打开设置","open-settings"),("输入翻译","input"),("选区截图","capture"),
                 ("截图识别","ocr"),("截图翻译","shot")]

def tray_click(window,cfg):
    key=cfg.get("tray_action","open-settings")
    if key=="input":window.present()
    elif key in ("capture","ocr","shot"):
        import subprocess,sys
        subprocess.Popen([sys.executable,str(Path(__file__).with_name("translate.py")),key])
    else:window.open_settings()

def apply_appearance(app,cfg):
    from ui_locale import install_language
    install_language(app,cfg)
    if not hasattr(app,"replica_default_font"):
        app.replica_default_font=QFont(app.font())
        app.replica_default_palette=QPalette(app.palette())
    font=QFont(app.replica_default_font)
    if name:=cfg.get("ui_font",""):font.setFamily(name)
    scale={"small":0.90,"large":1.18}.get(cfg.get("ui_font_size","standard"),1)
    if font.pointSizeF()>0:font.setPointSizeF(font.pointSizeF()*scale)
    app.setFont(font)
    theme=cfg.get("ui_theme","system")
    from appearance_controls import ACCENTS
    accent=ACCENTS.get(cfg.get("ui_accent","amber"),ACCENTS["amber"])[1]
    app.setProperty("manggoAccent",accent)
    def repaint_translators():
        from translation_style import apply_colors
        for widget in app.topLevelWidgets():
            if hasattr(widget,'additional_results'):
                from PyQt6.QtWidgets import QWidget
                card=widget.findChild(QWidget,'translationCard')
                if card:apply_colors(card)
    if theme=="system":
        app.styleHints().unsetColorScheme()
        palette=QPalette(app.replica_default_palette)
        palette.setColor(QPalette.ColorRole.Highlight,QColor(accent))
        app.setPalette(palette)
        repaint_translators()
        return
    dark=theme=="dark"
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)
    palette=QPalette(app.replica_default_palette)
    for role,colors in {
        "Window":("#292a2d","#f8f8fa"),"Base":("#222326","#ffffff"),
        "AlternateBase":("#343538","#f1f1f4"),"WindowText":("#eeeeef","#29292c"),
        "Text":("#eeeeef","#29292c"),"Button":("#38393e","#eeeeef"),
        "ButtonText":("#eeeeef","#29292c"),"ToolTipBase":("#393a40","#ffffef"),
        "ToolTipText":("#f4f4f5","#252528"),"Highlight":("#a3c6fa","#3276be"),
        "HighlightedText":("#202225","#ffffff"),"PlaceholderText":("#a8a8ac","#737379")
    }.items():
        palette.setColor(getattr(QPalette.ColorRole,role),QColor(colors[0 if dark else 1]))
    palette.setColor(QPalette.ColorGroup.Disabled,QPalette.ColorRole.Text,QColor("#85858a"))
    palette.setColor(QPalette.ColorRole.Highlight,QColor(accent))
    app.setPalette(palette)
    repaint_translators()

def login_file(config_root=None):
    root=Path(config_root or os.environ.get("XDG_CONFIG_HOME",Path.home()/".config"))
    return root/"autostart/manggo-replica.desktop"

def set_login(enabled,config_root=None):
    path=login_file(config_root)
    if not enabled:path.unlink(missing_ok=True);return
    executable=Path(__file__).with_name("app.py").resolve()
    quoted=str(executable).replace("\\","\\\\").replace('"','\\"').replace("%","%%")
    desktop=("[Desktop Entry]\nType=Application\nName=韩梅梅\n"
             f'Exec="{quoted}" --background\n'
             "Icon=hanmeimei-portrait\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")
    atomic_write(path,desktop.encode())

def populate(settings,layout,cfg,config_root=None):
    from settings_style import Card, Switch, segmented, style
    appearance=Card(layout,"外观")
    fonts=[("系统默认","")]+[(family,family) for family in QFontDatabase.families()]
    from appearance_controls import theme_selector,accent_selector
    from PyQt6.QtWidgets import QComboBox,QLabel
    theme=QComboBox();theme.setAccessibleName("主题")
    for name,code in [("跟随系统","system"),("浅色","light"),("深色","dark")]:theme.addItem(name,code)
    theme.setCurrentIndex(max(0,theme.findData(cfg.get("ui_theme","system"))))
    settings.bound_widgets.append((theme,("ui_theme",),"system"))
    theme.currentIndexChanged.connect(lambda _:settings.setting("ui_theme",theme.currentData()))
    def update_appearance():
        apply_appearance(QApplication.instance(),settings.preferences())
        style(settings)
        font_px.setText(f"{QFontInfo(QApplication.font()).pixelSize()} px")
        settings.update()
    theme_selector(appearance,theme)
    accent_selector(appearance,settings,cfg,update_appearance)
    family=settings.combo(appearance,"应用字体","ui_font",fonts,cfg)
    size=QComboBox();size.setAccessibleName("字体大小")
    for label,key in [("更小","small"),("标准","standard"),("更大","large")]:size.addItem(label,key)
    size.setCurrentIndex(max(0,size.findData(cfg.get("ui_font_size","standard"))))
    settings.bound_widgets.append((size,("ui_font_size",),"standard"))
    size.currentIndexChanged.connect(lambda _:settings.setting("ui_font_size",size.currentData()))
    size_group=segmented(appearance,size,"文字字号",["更小","标准","更大"])
    font_px=QLabel(f"{QFontInfo(QApplication.font()).pixelSize()} px")
    size_group.layout().addWidget(font_px)
    size_group.setFixedWidth(size_group.sizeHint().width()+10)
    for control in (theme,family,size):
        control.currentIndexChanged.connect(update_appearance)
    from ui_locale import LOCALES
    locale=settings.combo(appearance,"应用语言","ui_language",LOCALES,cfg)
    locale.setProperty("manggoTranslateOptions",False)
    from ui_locale import install_language
    locale.currentIndexChanged.connect(lambda _:install_language(QApplication.instance(),settings.preferences()))
    region=Card(layout,"语言和地区")
    from PyQt6.QtWidgets import QPushButton
    regions=QComboBox();regions.setAccessibleName("使用区域")
    for label,code in [("中国大陆","mainland-china"),("其他地区","other-regions")]:regions.addItem(label,code)
    region_value=cfg.get("usage_region","mainland-china")
    regions.setCurrentIndex(max(0,regions.findData({"cn":"mainland-china","global":"other-regions"}.get(region_value,region_value))))
    settings.bound_widgets.append((regions,("usage_region",),"mainland-china"))
    regions.currentIndexChanged.connect(lambda _:settings.setting("usage_region",regions.currentData()))
    segmented(region,regions,"使用区域",["中国大陆","其他地区"])
    from language_options import edit_languages
    enabled=QPushButton("设置语言");enabled.clicked.connect(lambda:edit_languages(settings))
    region.add(enabled,"启用的语言")
    startup=Card(layout,"启动与更新")
    flag=Switch("开机自启动");flag.setChecked(login_file(config_root).exists())
    def save(enabled):
        try:set_login(enabled,config_root)
        except OSError as exc:
            with QSignalBlocker(flag):flag.setChecked(not enabled)
            QMessageBox.warning(settings,"自启动设置失败",str(exc))
    flag.toggled.connect(save);startup.add(flag)
    settings.combo(startup,"单击托盘图标时","tray_action",ACTION_LABELS,cfg)
    settings.check(startup,"启动时打开设置","open_settings_on_start",cfg)
    notices=Card(layout,"通知与隐私")
    settings.check(notices,"自动复制后发送系统通知","notify_auto_copy",cfg)
