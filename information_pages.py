"""Linux permission checks and information about this independent installation."""
import importlib.metadata
import os
import shutil
from pathlib import Path
from PyQt6.QtCore import Qt,QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QGridLayout,QLabel,QPlainTextEdit,QPushButton,
                             QVBoxLayout,QWidget)
from settings_style import Card

def permission_rows(settings,layout):
    screen=Card(layout,"系统权限")
    settings.screen_status=QLabel();screen.add(settings.screen_status,"截图")
    description=QLabel("截图访问由桌面管理。截取屏幕时，桌面可能会要求确认。")
    description.setWordWrap(True);screen.add(description)
    speech=Card(layout,"语音输入")
    settings.microphone_status=QLabel()
    speech.add(settings.microphone_status,"麦克风")
    button=QPushButton("重新检查");button.clicked.connect(settings.inspect)
    speech.add(button,"所需设备")
    more=QPushButton("查看诊断信息");more.setCheckable(True)
    settings.status=QLabel();settings.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    settings.status.setWordWrap(True);settings.status.hide();more.toggled.connect(settings.status.setVisible)
    layout.insertWidget(layout.count()-1,more);layout.insertWidget(layout.count()-1,settings.status)

def inspect_permissions(settings):
    import translate
    from recorder import devices
    mics=devices()[1:]
    available=bool(shutil.which("spectacle"))
    settings.screen_status.setText("由桌面管理" if available else "未安装 Spectacle")
    settings.microphone_status.setText("检测到 "+str(len(mics))+" 个输入源" if mics else "没有可用输入源")
    settings.status.setText("\n".join(["桌面会话　"+os.getenv("XDG_SESSION_TYPE","未知"),
        "截图服务　"+("已安装 Spectacle" if available else "未安装"),
        "可选麦克风　"+str(len(mics)),"Wayland 划词工具　"+("已安装" if translate.PRIMARY.is_file() else "缺少本机组件"),
        "设置目录　"+str(settings.directory),"设置目录可写　"+("是" if os.access(settings.directory if settings.directory.exists() else settings.directory.parent,os.W_OK) else "否")]))

def show_text(settings,title,body,copy=False,reference_url=None):
    dialog=QDialog(settings);dialog.setWindowTitle(title);dialog.resize(640,430)
    layout=QVBoxLayout(dialog);content=QPlainTextEdit(body);content.setReadOnly(True);layout.addWidget(content)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    if reference_url:
        link=buttons.addButton("访问参考项目",QDialogButtonBox.ButtonRole.ActionRole)
        link.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(reference_url)))
    if copy:
        button=buttons.addButton("复制诊断信息",QDialogButtonBox.ButtonRole.ActionRole)
        button.clicked.connect(lambda:QApplication.clipboard().setText(body))
    buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
    from ui_locale import localize_dialog
    localize_dialog(dialog)
    dialog.exec()

def libraries(settings):
    from PyQt6.QtCore import PYQT_VERSION_STR,QT_VERSION_STR
    components=[("Qt",QT_VERSION_STR),("PyQt",PYQT_VERSION_STR)]
    for package in ["Pillow","PyGObject"]:
        try:components.append((package,importlib.metadata.version(package)))
        except importlib.metadata.PackageNotFoundError:continue
    text="\n".join(name+"    "+version for name,version in components)
    show_text(settings,"开源库与致谢","开源组件\n"+text+"\n\n设计参考\n部分界面布局与交互参考了 Manggo 1.3.11。"
              +"\n\n韩梅梅的许可协议\n\n"+Path(__file__).with_name('LICENSE').read_text(),reference_url="https://manggo.pylogmon.cn/")

def about(settings,layout):
    from settings_style import colors
    palette=colors()
    intro=QWidget();intro.setObjectName("aboutCard");intro.setStyleSheet(
        f"QWidget#aboutCard {{background:{palette['card']};border:1px solid {palette['line']};border-radius:13px;}}")
    box=QVBoxLayout(intro);box.setContentsMargins(24,26,24,24);box.setSpacing(10)
    from branding import application_icon
    badge=QLabel();badge.setPixmap(application_icon().pixmap(54,54));badge.setFixedSize(54,54);badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.addWidget(badge,alignment=Qt.AlignmentFlag.AlignHCenter)
    title=QLabel("韩梅梅");title.setStyleSheet("font-weight:650;font-size:24px")
    for item in (title,QLabel("桌面翻译、截图识别与语音输入工具")):
        item.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(item)
    layout.insertWidget(layout.count()-1,intro);layout.insertSpacing(layout.count()-1,14)
    grid=QGridLayout();layout.insertLayout(layout.count()-1,grid)
    def diagnostics():
        settings.inspect()
        show_text(settings,"建议与反馈","韩梅梅 · Linux\n"+settings.status.text(),True)
    def guide():
        show_text(settings,"快速入门","输入翻译\n从托盘打开输入翻译，输入原文并选择目标语言。点击箭头查看译文。\n\n"
                  "划词助手\n在托盘启用划词助手，选中文字后点击翻译。\n\n"
                  "截图与识别\n从托盘选择截图识别，拖动选区后查看文字。截图工具条可以绘制标注、贴图和保存。\n\n"
                  "语音输入\n先在功能设置中选择麦克风，然后启动语音输入。完成录音后即可查看或插入转写文字。")
    def privacy():
        show_text(settings,"隐私政策","本地翻译、识别和听写在本机处理。记录和设置保存在当前用户目录。\n\n"
                  "选择在线服务后，相应文字、图片或音频会发送给所选服务。选择 WebDAV 备份时，所选备份内容会发送给配置的服务器。")
    actions=[("开源库与致谢",lambda:libraries(settings)),
             ("建议与反馈",diagnostics),("隐私政策",privacy),("用户协议",settings.license),("快速入门",guide)]
    for i,(label,action) in enumerate(actions):
        button=QPushButton(label);button.clicked.connect(action);button.setMinimumHeight(33);grid.addWidget(button,i//3,i%3)
    settings.release_status=QLabel("当前为本机源码安装");settings.release_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
    update=QPushButton("检查更新");update.setToolTip("当前独立版没有配置发布渠道");update.setEnabled(False)
    grid.addWidget(update,2,1);layout.insertWidget(layout.count()-1,settings.release_status)
