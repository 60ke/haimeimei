"""Settings and glossary editor for 韩梅梅."""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, QProcess, QSignalBlocker
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSlider, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget)

import translate
from settings_style import Card, Choice, Sidebar, Switch, icon_for, make_page, style, pixel_slider

from glossary_terms import GlossaryEditor, HEADER

def header_title(group,name):
    if group=="服务设置":return name+"服务"
    return {"截图":"截图设置","翻译":"翻译设置","术语库":"翻译术语库","识别":"识别设置",
            "权限":"权限管理","网络":"网络设置"}.get(name,name)

class SettingsWindow(QDialog, GlossaryEditor):
    def __init__(self, parent=None, directory=None, data_directory=None):
        super().__init__(parent)
        self.directory = Path(directory or translate.CONFIG)
        from backup_tools import Backups
        self.backups=Backups(self.directory,data_directory or (self.directory/"data" if directory else translate.DATA))
        self.bound_widgets=[]
        self.pages = {}
        self.groups = {}
        self.setWindowTitle("设置 — 韩梅梅")
        self.resize(900, 650)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0,0,0,0);outer.setSpacing(1)
        self.setObjectName("settingsWindow")
        self.tree = Sidebar()
        self.tree.setObjectName("settingsNav")
        self.tree.setFixedWidth(212)
        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        outer.addWidget(self.tree)
        outer.addWidget(self.stack, 1)
        self.tree.currentItemChanged.connect(self.navigate)
        cfg = self.preferences()
        general = self.page("", "常规设置")
        from general_settings import populate as fill_general
        fill_general(self,general,cfg,self.directory/"xdg" if directory else None)
        self.auto_copy = self.check(Card(general,"复制"), "自动复制结果", "auto_copy", cfg)
        capture = self.page("功能设置", "截图")
        self.capture_options(capture,cfg)
        self.save_captures = self.check(Card(capture,"历史记录"), "保存截图历史", "save_captures", cfg)
        trans = self.page("功能设置", "翻译")
        from languages import LANGUAGES
        self.language_options=Card(trans,"语言")
        self.target = self.combo(self.language_options, "默认目标语言", "target",
            [("自动","auto"),*LANGUAGES[1:]], cfg)
        glossary = self.page("功能设置", "术语库")
        from glossary_page import populate as populate_glossary
        populate_glossary(self,glossary,cfg)
        ocr=self.page("功能设置","识别")
        self.ocr_language=self.combo(Card(ocr,"语言"),"默认识别语言","ocr_language",[
            ("简体中文 + 英语","chi_sim+eng"),("英语","eng"),("简体中文","chi_sim")],cfg)
        self.ocr_button=QPushButton("测试本地识别")
        self.ocr_button.clicked.connect(self.test_ocr)
        ocr.insertWidget(ocr.count()-1,self.ocr_button)
        self.ocr_status=QLabel();ocr.insertWidget(ocr.count()-1,self.ocr_status)
        self.ocr_process=QProcess(self)
        self.ocr_process.finished.connect(self.ocr_finished)
        self.ocr_process.errorOccurred.connect(self.ocr_error)
        voice=self.page("功能设置","语音输入")
        recognition=Card(voice,"语音识别")
        from asr_models import configure as configure_asr
        self.combo(recognition,"识别语言","voice_language",[("自动","auto"),("中文","zh"),("英语","en"),("日语","ja"),("韩语","ko"),("法语","fr"),("德语","de"),("西班牙语","es")],cfg)
        configure_asr(self,recognition,cfg)
        from recorder import devices
        self.combo(recognition,"麦克风","microphone",devices(),cfg)
        from microphone_test import attach as microphone_test
        microphone_test(self,recognition)
        polish=Card(voice,"AI 润色")
        self.check(polish,"AI 润色","voice_polish",cfg)
        self.text_setting(polish,"服务地址","voice_endpoint",cfg,"https://host/v1")
        self.text_setting(polish,"模型名称","voice_model",cfg)
        self.text_setting(polish,"API 密钥","voice_api_key",cfg,secret=True)
        self.text_setting(polish,"润色指令","voice_instruction",cfg)
        translation=Card(voice,"翻译")
        self.check(translation,"翻译转写结果","voice_translate",cfg)
        from languages import LANGUAGES
        self.combo(translation,"转写译文语言","voice_target",LANGUAGES,cfg)
        self.combo(Card(voice,"粘贴上屏"),"粘贴上屏","voice_output",[("显示结果","preview"),("复制到剪贴板","copy"),("插入原输入框","paste")],cfg)
        services = self.page("服务设置","翻译")
        self.engine = self.combo(services,"翻译服务","engine",
            [("本地中英模型","local"),("MyMemory（在线）","online"),("英文词典 ECDICT","ecdict")], cfg)
        permissions = self.page("更多设置","权限")
        from information_pages import permission_rows
        permission_rows(self,permissions)
        backup = self.page("更多设置","导入导出")
        from backup_tools import SECTIONS
        self.backup_sections={}
        contents=Card(backup,"备份内容")
        for key in ("base","services","plugins","glossary","history"):
            label=SECTIONS[key]
            box=Switch(label);box.setChecked(key!='history')
            self.backup_sections[key]=box;contents.add(box)
        locations=Card(backup,"备份位置")
        def actions_row(title,items):
            holder=QWidget();row=QHBoxLayout(holder);row.setContentsMargins(0,0,0,0)
            for label,action in items:
                btn=QPushButton(label);btn.clicked.connect(action);row.addWidget(btn)
            locations.add(holder,title)
        actions_row("本地文件",[("导入文件",self.import_archive),("导出到文件",self.export_archive)])
        actions_row("本地备份",[("浏览备份",self.browse_snapshots),("立即备份",self.save_snapshot)])
        from webdav_ui import WebDAVControls
        remote=Card(backup,"WebDAV");holder=QWidget();dav=QHBoxLayout(holder)
        remote.add(holder);self.webdav=WebDAVControls(self,dav)
        self.archive_status=QLabel();self.archive_status.setWordWrap(True);backup.insertWidget(backup.count()-1,self.archive_status)
        about = self.page("","关于")
        from information_pages import about as populate_about
        populate_about(self,about)
        self.load_terms()
        self.inspect()
        self.tree.expandAll()
        self.select_page("常规设置")
        style(self)
        from ui_locale import install_language
        install_language(QApplication.instance(),cfg)

    def showEvent(self,event):
        super().showEvent(event)
        from ui_locale import install_language
        install_language(QApplication.instance(),self.preferences())

    def preferences(self):
        path = self.directory / "settings.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def save_file(self,name,data):
        self.directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.directory,delete=False) as dest:
            try:
                dest.write(data)
                dest.flush()
                os.replace(dest.name,self.directory/name)
            finally:
                Path(dest.name).unlink(missing_ok=True)

    def setting(self,key,value):
        cfg=self.preferences()
        cfg[key]=value
        self.save_file("settings.json",json.dumps(cfg,ensure_ascii=False,indent=2))

    def capture_options(self,layout,cfg):
        def save(name,key,val):
            group=self.preferences().get(name,{})
            self.setting(name,dict(group,**{key:val}))
        def check(name,key,label,default):
            button=Switch(label);button.setObjectName(name+"."+key)
            button.setChecked(cfg.get(name,{}).get(key,default))
            self.bound_widgets.append((button,(name,key),default))
            button.toggled.connect(lambda state:save(name,key,state))
            card.add(button)
        card=Card(layout,"选区")
        for key,label,default in [
                ("crosshair","显示十字参考线",False),("magnifier","显示放大镜",True),
                ("sizeHint","显示选区像素尺寸",True),("resizeHandles","显示选区控制点",True),
                ("showHints","显示提示信息",True),("showEffectControls","显示圆角、阴影设置",True),
                ("windowDetection","窗口识别",True)]:
            check("screenshot",key,label,default)
        from toolbar_preferences import ToolbarPreferences
        toolbar_card=Card(layout,"自定义截图工具条")
        self.toolbar_editor=ToolbarPreferences(cfg.get("screenshotToolbar"),lambda value:self.setting("screenshotToolbar",value))
        toolbar_card.add(self.toolbar_editor)
        formats=Choice();formats.setAccessibleName("颜色格式")
        formats.addItem("HEX","hex");formats.addItem("RGB","rgb")
        formats.setCurrentIndex(max(0,formats.findData(cfg.get("screenshot",{}).get("colorFormat","hex"))))
        self.bound_widgets.append((formats,("screenshot","colorFormat"),"hex"))
        formats.currentIndexChanged.connect(lambda _,b=formats:save("screenshot","colorFormat",b.currentData()))
        card=Card(layout,"选区效果")
        card.add(formats,"颜色格式")
        for key,name,size,label,default in [
                ("roundedCorners","圆角","cornerRadius","圆角半径",12),
                ("shadow","阴影","shadowSize","阴影大小",16)]:
            check("screenshotEffects",key,name,False)
            slider=pixel_slider(card,label,0,128,cfg.get("screenshotEffects",{}).get(size,default))
            self.bound_widgets.append((slider,("screenshotEffects",size),default))
            slider.valueChanged.connect(lambda val,k=size:save("screenshotEffects",k,val))

        card=Card(layout,"图片导出")
        for key,label in [("quickSave","快捷保存"),("asFile","将图片复制为文件"),("closeAfter","结果态复制或保存图片后关闭窗口")]:
            check("imageExport",key,label,False)
        export=cfg.get("imageExport",{})
        formats=Choice();formats.setAccessibleName("图片格式")
        for fmt in ("png","jpg","jpeg","webp"):formats.addItem(fmt.upper(),fmt)
        formats.setCurrentIndex(max(0,formats.findData(export.get("format","png"))))
        self.bound_widgets.append((formats,("imageExport","format"),"png"))
        formats.currentIndexChanged.connect(lambda _,b=formats:save("imageExport","format",b.currentData()))
        card.add(formats,"图片格式")
        directory=QLineEdit(export.get("directory",""));directory.setPlaceholderText(str(Path.home()/"Pictures"))
        directory.setAccessibleName("保存目录")
        self.bound_widgets.append((directory,("imageExport","directory"),""))
        directory.editingFinished.connect(lambda:save("imageExport","directory",directory.text().strip()))
        choose=QPushButton("浏览");row=QHBoxLayout();row.addWidget(directory);row.addWidget(choose)
        def browse():
            selected=QFileDialog.getExistingDirectory(self,"选择保存目录",directory.text() or str(Path.home()/"Pictures"))
            if selected:directory.setText(selected);save("imageExport","directory",selected)
        choose.clicked.connect(browse)
        holder=QWidget();row.setContentsMargins(0,0,0,0);holder.setLayout(row);card.add(holder,"保存目录")
        template=QLineEdit(export.get("filenameTemplate",""));template.setAccessibleName("文件名模板")
        template.setPlaceholderText("截图-%Y%m%d-%H%M%S")
        self.bound_widgets.append((template,("imageExport","filenameTemplate"),""))
        template.editingFinished.connect(lambda:save("imageExport","filenameTemplate",template.text().strip()))
        card.add(template,"文件名模板")

    def navigate(self,item,_old):
        if item is not None:
            index=item.data(0,Qt.ItemDataRole.UserRole)
            if index is not None:
                self.stack.setCurrentIndex(index)

    def order_navigation(self,parent,labels):
        if isinstance(parent,QTreeWidget):
            parent=parent.invisibleRootItem()
        items=parent.takeChildren()
        order={label:index for index,label in enumerate(labels)}
        parent.addChildren(sorted(items,key=lambda item:order.get(item.data(0,Qt.ItemDataRole.UserRole.value+64) or item.text(0),len(order))))

    def add_page(self,group,name,widget):
        parent=self.tree
        if group:
            if group not in self.groups:
                branch=QTreeWidgetItem(self.tree,[group])
                branch.setIcon(0,icon_for(group))
                branch.setFlags(branch.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                self.groups[group]=branch
            parent=self.groups[group]
        if widget.objectName()!="preferencePage":
            panel=QWidget();panel.setObjectName("preferencePage")
            outer=QVBoxLayout(panel);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
            header=QLabel(header_title(group,name));header.setObjectName("pageHeader");header.setFixedHeight(37)
            outer.addWidget(header);outer.addWidget(widget,1)
            widget=panel
        item=QTreeWidgetItem(parent,[name])
        item.setIcon(0,icon_for(name))
        item.setData(0,Qt.ItemDataRole.UserRole,self.stack.addWidget(widget))
        self.pages[(group,name)]=item
        # Use the reference settings navigation order even for pages registered later.
        order={
            "功能设置":["划词助手","截图","翻译","术语库","识别","语音输入"],
            "服务设置":["翻译","识别","语音","生词本"],
            "更多设置":["权限","网络","导入导出","关于"]
        }
        current=self.tree.currentItem()
        self.tree.blockSignals(True)
        if group:self.order_navigation(parent,order.get(group,[]))
        self.order_navigation(self.tree,["常规设置","热键设置","功能设置","服务设置","历史记录","插件管理","更多设置","关于"])
        self.tree.expandAll()
        if current:self.tree.setCurrentItem(current)
        self.tree.blockSignals(False)

    def page(self,group,name):
        page, layout = make_page(header_title(group,name))
        page.content_layout = layout
        self.add_page(group,name,page)
        return layout

    def select_page(self,name,group=None):
        for (g,n),item in self.pages.items():
            if n==name and (group is None or group==g):
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return

    def check(self,layout,label,key,cfg):
        widget=Switch(label) if isinstance(layout,Card) else QCheckBox(label)
        widget.setChecked(bool(cfg.get(key,False)))
        self.bound_widgets.append((widget,(key,),False))
        widget.toggled.connect(lambda checked:self.setting(key,checked))
        if isinstance(layout,Card):layout.add(widget)
        else:layout.insertWidget(layout.count()-1,widget)
        return widget

    def combo(self,layout,label,key,options,cfg):
        widget=Choice() if isinstance(layout,Card) else QComboBox()
        widget.setAccessibleName(label)
        widget.setProperty("manggoTranslateOptions",key!="ui_font")
        for title,value in options:widget.addItem(title,value)
        if key in ("target","secondary_target"):
            from language_options import populate_box
            populate_box(widget,cfg)
        widget.setCurrentIndex(max(0,widget.findData(cfg.get(key))))
        self.bound_widgets.append((widget,(key,),options[0][1]))
        widget.currentIndexChanged.connect(lambda _:self.setting(key,widget.currentData()))
        if isinstance(layout,Card):layout.add(widget,label)
        else:
            form=QFormLayout();form.addRow(label,widget);layout.insertLayout(layout.count()-1,form)
        return widget

    def text_setting(self,layout,label,key,cfg,placeholder="",secret=False):
        edit=QLineEdit(cfg.get(key,""));edit.setAccessibleName(label)
        if secret:edit.setEchoMode(QLineEdit.EchoMode.Password)
        edit.setPlaceholderText(placeholder)
        self.bound_widgets.append((edit,(key,),""))
        edit.editingFinished.connect(lambda:self.setting(key,edit.text().strip()))
        if isinstance(layout,Card):layout.add(edit,label)
        else:
            form=QFormLayout();form.addRow(label,edit);layout.insertLayout(layout.count()-1,form)
        return edit

    def buttons(self,layout,actions):
        row=QHBoxLayout()
        for title,callback in actions:
            button=QPushButton(title);button.clicked.connect(callback);row.addWidget(button)
        row.addStretch()
        layout.insertLayout(layout.count()-1,row)

    def selected_sections(self):
        return [key for key,box in self.backup_sections.items() if box.isChecked()]

    def export_archive(self):
        filename,chosen=QFileDialog.getSaveFileName(self,"导出到文件","韩梅梅.mgbak","韩梅梅 备份 (*.mgbak);;Manggo 1.3.11 兼容 ZIP (*.zip)")
        if filename:
            try:
                if chosen.endswith("(*.zip)"):
                    from original_backup import create
                    notes=create(filename,self.preferences(),self.directory,self.selected_sections(),self.backups.data) or []
                    self.archive_status.setText("\n".join(["已导出所选的原版兼容内容",*notes]))
                else:
                    self.backups.create(filename,self.selected_sections())
                    self.archive_status.setText("备份已导出")
            except Exception as error:QMessageBox.warning(self,"导出失败",str(error))

    def import_archive(self):
        filename,_=QFileDialog.getOpenFileName(self,"导入文件","","Manggo 备份 (*.mgbak *.zip)")
        if filename:self.confirm_restore(filename)

    def confirm_restore(self,filename):
        from backup_tools import SECTIONS
        requested=self.selected_sections()
        try:
            package=self.backups.read(filename,requested)
            sections=[key for key in package if key in SECTIONS]
            labels="、".join(SECTIONS[k] for k in sections)
            question="用备份替换以下内容？"
            if package.get("compatibleSubset"):
                question="导入所选原版内容？基础设置和可识别服务按字段合并，所选的术语、历史或插件列表会被替换。"
            details="\n".join([question,labels,*package.get("serviceNotices",[])])
            if QMessageBox.question(self,"恢复备份",details)!=QMessageBox.StandardButton.Yes:return False
            self.backups.restore(filename,sections)
            self.load_terms();self.refresh_controls()
            from general_settings import apply_appearance
            apply_appearance(QApplication.instance(),self.preferences())
            self.archive_status.setText("\n".join(["已恢复　"+labels,*getattr(self.backups,"notices",[])]))
            return True
        except Exception as error:
            QMessageBox.warning(self,"恢复失败",str(error));return False

    def save_snapshot(self):
        try:
            path=self.backups.snapshot(self.selected_sections())
            self.archive_status.setText("已备份　"+path.name)
        except Exception as error:QMessageBox.warning(self,"备份失败",str(error))

    def browse_snapshots(self):
        window=QDialog(self);window.setWindowTitle("浏览备份");window.resize(510,330)
        layout=QVBoxLayout(window);items=QListWidget();layout.addWidget(items)
        paths=self.backups.snapshots();items.addItems([p.name for p in paths])
        restore=QPushButton("恢复所选备份");restore.setEnabled(bool(paths));layout.addWidget(restore)
        if paths:items.setCurrentRow(0)
        else:items.addItem("尚无本地备份")
        def apply():
            row=items.currentRow()
            if 0<=row<len(paths) and self.confirm_restore(paths[row]):window.accept()
        restore.clicked.connect(apply);window.exec()

    def refresh_controls(self):
        cfg=self.preferences()
        from toolbar_preferences import normalize
        self.toolbar_editor.order=normalize(cfg.get("screenshotToolbar"))
        self.toolbar_editor.render()
        for widget,keys,default in self.bound_widgets:
            value=cfg
            for key in keys:
                value=value.get(key,default) if isinstance(value,dict) else default
            with QSignalBlocker(widget):
                if isinstance(widget,QComboBox):
                    if keys[0] in ("target","secondary_target"):
                        from language_options import populate_box
                        populate_box(widget,cfg)
                    widget.setCurrentIndex(max(0,widget.findData(value)))
                    if group:=getattr(widget,"segment_buttons",None):group.button(widget.currentIndex()).setChecked(True)
                elif isinstance(widget,QCheckBox):widget.setChecked(bool(value))
                elif isinstance(widget,QSlider):
                    widget.setValue(value);widget.readout.setText(f"{widget.value()} px")
                elif isinstance(widget,QSpinBox):widget.setValue(value)
                else:widget.setText(value)

        if accent:=self.findChild(QPushButton,"accent-"+cfg.get("ui_accent","amber")):accent.setChecked(True)
        owner=self.parentWidget()
        if owner and hasattr(owner,"languages"):
            from language_options import populate_box
            for box in owner.languages:populate_box(box,cfg)

    def test_ocr(self):
        from PIL import Image, ImageDraw, ImageFont
        import subprocess
        from io import BytesIO
        language=self.ocr_language.currentData()
        self.probe_text="中文测试" if language=="chi_sim" else "LOCAL MODEL"
        image=Image.new("RGB",(480,105),"white")
        font_path=subprocess.check_output(["fc-match","-f","%{file}","Noto Sans CJK SC" if language=="chi_sim" else "DejaVu Sans"],text=True)
        ImageDraw.Draw(image).text((16,5),self.probe_text,fill="black",font=ImageFont.truetype(font_path,52))
        buffer=BytesIO();image.save(buffer,format="PNG")
        self.ocr_button.setEnabled(False);self.ocr_status.setText("正在识别测试图片…")
        self.ocr_process.start("tesseract",["stdin","stdout","--tessdata-dir",str(translate.MODELS/"tessdata"),"-l",language,"--psm","7"])
        self.ocr_process.write(buffer.getvalue());self.ocr_process.closeWriteChannel()

    def ocr_finished(self,code,_status):
        self.ocr_button.setEnabled(True)
        result=bytes(self.ocr_process.readAllStandardOutput()).decode(errors="replace").strip()
        details=bytes(self.ocr_process.readAllStandardError()).decode(errors="replace").strip()
        if not code and result.replace(" ","")==self.probe_text.replace(" ",""):
            self.ocr_status.setText("测试通过 · "+result)
        else:
            self.ocr_status.setText("测试失败 · "+(details if code else result or "未识别到文字"))

    def ocr_error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.ocr_button.setEnabled(True)
            self.ocr_status.setText("无法启动 Tesseract")

    def inspect(self):
        from information_pages import inspect_permissions
        inspect_permissions(self)

    def license(self):
        dialog=QDialog(self);dialog.setWindowTitle("开源许可")
        text=QPlainTextEdit(Path(__file__).with_name("LICENSE").read_text());text.setReadOnly(True)
        layout=QVBoxLayout(dialog);layout.addWidget(text);dialog.resize(680,420);dialog.exec()

def launch_settings(page=None):
    app=QApplication.instance() or QApplication(sys.argv)
    window=SettingsWindow()
    if page:window.select_page(page)
    window.exec()
