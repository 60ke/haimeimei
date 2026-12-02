"""Independent screenshot editor and scroll capture. SPDX-License-Identifier: GPL-3.0-or-later"""
import csv
import io
import json
import math
import os
import sys
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime

from PIL import Image, ImageChops, ImageStat, ImageFilter
from PyQt6.QtCore import Qt, QObject, QEventLoop, pyqtSlot, QSize, QPoint, QPointF, QRect, QRectF, QTimer, QProcess
from PyQt6.QtGui import (QIcon, QRegion, QColor, QFont, QImage, QKeySequence,
                         QPainter, QPainterPath, QPen, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QColorDialog,
    QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox,
    QPushButton, QPlainTextEdit, QMenu, QWidgetAction, QGraphicsScene, QGraphicsView, QScrollArea, QSpinBox, QToolButton, QVBoxLayout, QWidget)

TOOLS = ["选区", "矩形", "椭圆", "线条", "箭头", "画笔", "高亮", "文字", "数字标注", "马赛克", "裁剪"]

class Canvas(QWidget):
    def __init__(self, image):
        super().__init__()
        self.image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if self.image.isNull():
            raise ValueError("无法读取图片")
        from translate import prefs
        style=prefs().get("annotationStyle",{})
        self.tool = "选区"
        self.color = QColor(style.get("annotationColor","#8a0194"))
        self.stroke = max(1,min(32,int(style.get("strokeWidth",3))))
        self.font_size = max(8,min(128,int(style.get("fontSize",22))))
        self.block_size = max(2,min(64,int(style.get("mosaicBlockSize",12))))
        self.fill = bool(style.get("fillEnabled",False))
        self.fill_color = QColor(style.get("fillColor","#8a0194"))
        self.number = 1
        self.before, self.after, self.points = [], [], []
        self.text_boxes=[]
        self.show_text=False
        self.selection = QRect()
        self.setFixedSize(self.image.size())

    def snapshot(self):
        self.before.append((self.image.copy(), self.number))
        budget = 0
        for n, (im, _) in enumerate(reversed(self.before)):
            budget += im.sizeInBytes()
            if budget > 192 * 1024 * 1024 and n:
                self.before = self.before[-n:]
                break
        self.after.clear()

    def restore(self, source, target):
        if source:
            target.append((self.image, self.number))
            self.image, self.number = source.pop()
            self.setFixedSize(self.image.size())
            self.points.clear()
            self.selection = QRect()
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawImage(0, 0, self.image)
        if self.show_text:
            p.setPen(QPen(QColor("#3575bd"),1))
            p.setBrush(QColor(75,145,225,50))
            for x,y,width,height,word in self.text_boxes:
                p.drawRect(QRect(x,y,width,height))
        if self.points:
            self.render_mark(p, preview=True)
        elif self.selection.isValid():
            p.setPen(QPen(Qt.GlobalColor.blue, 1, Qt.PenStyle.DashLine))
            p.drawRect(self.selection)

    def render_mark(self, p, preview=False, text=""):
        first, last = self.points[0], self.points[-1]
        rect = QRectF(first, last).normalized()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(self.color, self.stroke, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if self.fill and self.tool in ("矩形","椭圆"):
            p.setBrush(self.fill_color)
        if self.tool == "矩形":
            p.drawRect(rect)
        elif self.tool == "椭圆":
            p.drawEllipse(rect)
        elif self.tool in ("箭头", "线条"):
            p.drawLine(first, last)
            if self.tool == "箭头":
                angle = math.atan2(last.y()-first.y(), last.x()-first.x())
                for offset in (-.55, .55):
                    length = self.stroke * 4
                    p.drawLine(last, last-QPointF(math.cos(angle+offset)*length, math.sin(angle+offset)*length))
        elif self.tool == "画笔":
            if len(self.points)==1:p.drawPoint(first)
            else:p.drawPolyline(QPolygonF(self.points))
        elif self.tool == "高亮":
            color = QColor(self.color)
            color.setAlpha(85)
            p.fillRect(rect, color)
        elif self.tool in ("选区", "裁剪") or (self.tool=="马赛克" and preview):
            p.setPen(QPen(Qt.GlobalColor.blue, 1, Qt.PenStyle.DashLine))
            p.drawRect(rect)
        elif self.tool == "数字标注":
            p.setBrush(self.color)
            radius = max(10, self.stroke*3)
            p.drawEllipse(first, radius, radius)
            p.setPen(Qt.GlobalColor.white)
            p.drawText(QRectF(first.x()-radius,first.y()-radius,radius*2,radius*2),
                       Qt.AlignmentFlag.AlignCenter,str(self.number))
        elif self.tool == "文字":
            font=QFont("Sans Serif")
            font.setPixelSize(self.font_size)
            p.setFont(font)
            p.drawText(first,text)

    def mousePressEvent(self, event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.points=[event.position()]
            self.update()

    def mouseMoveEvent(self,event):
        if self.points:
            self.points.append(event.position())
            self.update()

    def mouseReleaseEvent(self,event):
        if not self.points or event.button()!=Qt.MouseButton.LeftButton:return
        self.points.append(event.position())
        rect=QRectF(self.points[0],self.points[-1]).normalized().toAlignedRect().intersected(self.image.rect())
        text=""
        if self.tool=="文字":
            text,ok=QInputDialog.getText(self,"文字","输入文字")
            if not ok or not text:
                self.points.clear()
                self.update()
                return
        if self.tool=="选区":
            self.selection=rect
        elif self.tool in ("裁剪","马赛克") and rect.isEmpty():
            pass
        else:
            self.snapshot()
            if self.tool=="裁剪":
                self.image=self.image.copy(rect)
                self.setFixedSize(self.image.size())
            elif self.tool=="马赛克":
                patch=self.image.copy(rect).scaled(max(1,rect.width()//self.block_size),max(1,rect.height()//self.block_size))
                p=QPainter(self.image)
                p.drawImage(rect,patch)
                p.end()
            else:
                p=QPainter(self.image)
                self.render_mark(p,text=text)
                p.end()
                if self.tool=="数字标注":self.number+=1
            self.selection=QRect()
        self.points.clear()
        self.update()

    def output(self):
        return self.image.copy(self.selection) if self.selection.isValid() else self.image

class CaptureEditor(QDialog):
    def __init__(self,image):
        super().__init__()
        self.setWindowTitle("截图")
        from translate import prefs
        self.options=prefs()
        self.effects=dict(self.options.get("screenshotEffects",{}))
        self.canvas=Canvas(image)
        layout=QVBoxLayout(self)
        scroll=QScrollArea()
        scroll.setWidget(self.canvas)
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(scroll)
        toolbar_widget=QWidget()
        row=QHBoxLayout(toolbar_widget)
        row.setContentsMargins(4,2,4,2)
        row.setSpacing(2)
        self.buttons={}
        def add(label,icon_name,glyph,callback=None):
            button=QToolButton()
            button.setText(label)
            button.setAccessibleName(label)
            button.setToolTip(label)
            icon=QIcon.fromTheme(icon_name)
            if icon.isNull():
                pixmap=QPixmap(24,24)
                pixmap.fill(Qt.GlobalColor.transparent)
                p=QPainter(pixmap)
                p.setFont(QFont("Sans Serif",14))
                p.setPen(self.palette().text().color())
                p.drawText(pixmap.rect(),Qt.AlignmentFlag.AlignCenter,glyph)
                p.end()
                icon=QIcon(pixmap)
            button.setIcon(icon)
            button.setIconSize(QSize(18,18))
            button.setFixedSize(30,30)
            button.setAutoRaise(True)
            if callback:button.clicked.connect(callback)
            self.buttons[label]=button
            row.addWidget(button)
            return button
        group=QButtonGroup(self)
        annotations=[
            ("选区","edit-select","⌖"),("矩形","draw-rectangle","□"),
            ("椭圆","draw-ellipse","○"),("线条","draw-line","╱"),
            ("箭头","draw-arrow","↗"),("画笔","draw-freehand","✎"),
            ("高亮","draw-highlight","▧"),("文字","draw-text","T"),
            ("数字标注","format-list-ordered","①"),("马赛克","pixelart-trace","▦"),
            ("裁剪","transform-crop","⌗")]
        for tool,icon,glyph in annotations:
            button=add(tool,icon,glyph,lambda _,kind=tool:setattr(self.canvas,"tool",kind))
            button.setCheckable(True)
            button.setChecked(tool==self.canvas.tool)
            group.addButton(button)
        add("撤销","edit-undo","↶",lambda:self.canvas.restore(self.canvas.before,self.canvas.after))
        add("重做","edit-redo","↷",lambda:self.canvas.restore(self.canvas.after,self.canvas.before))
        add("滚动截图","view-list-text","↕",self.start_scroll)
        self.ops={}
        for label,key,icon,glyph in [
            ("识别文字","ocr","edit-select-text","T"),("识别二维码和条形码","barcode","view-barcode-qr","▥"),
            ("翻译全文","translate","applications-education-language","译"),("原图翻译","overlay","image","图"),
            ("AI 看图","ai","document-preview","AI")]:
            self.ops[key]=add(label,icon,glyph,lambda checked=False,operation=key:self.analyze_image(operation))
        add("贴图","window-pin","⚑",self.pin)
        add("保存图片","document-save","⇓",self.save)
        add("复制图片","edit-copy","▣",self.copy)
        self.original_button=add("原图","image-x-generic","原",lambda:self.show_version(False))
        self.translated_button=add("译图","document-preview","译",lambda:self.show_version(True))
        self.text_button=add("显示文字层","view-visible","文")
        self.text_button.setCheckable(True)
        self.text_button.toggled.connect(self.toggle_text)
        for button in (self.original_button,self.translated_button,self.text_button):
            button.setEnabled(False)
        more=add("更多","view-more-symbolic","⋯")
        more.setMenu(self.style_menu())
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        add("关闭","window-close","×",self.reject)
        for label,shortcut in {"撤销":"Ctrl+Z","重做":"Ctrl+Shift+Z","保存图片":"Ctrl+S","复制图片":"Ctrl+C"}.items():
            self.buttons[label].setShortcut(QKeySequence(shortcut))
        from toolbar_preferences import apply_toolbar
        apply_toolbar(self.buttons,row,self.options.get("screenshotToolbar"))
        toolbar_area=QScrollArea()
        self.toolbar_area=toolbar_area
        toolbar_area.setWidget(toolbar_widget)
        toolbar_area.setFrameShape(QScrollArea.Shape.NoFrame)
        toolbar_area.setFixedHeight(50)
        toolbar_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(toolbar_area)
        self.result_text=QPlainTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.hide()
        layout.addWidget(self.result_text)
        self.job=QProcess(self)
        self.job.finished.connect(self.analysis_finished)
        self.temp=None
        self.original=None
        self.translated=None
        self.pins=[]
        self.desktop_context=None
        self.resize(850,520)

    def attach_desktop(self,context):
        """Keep the selected content and toolbar anchored to the captured output."""
        screen,background,rect=context
        self.desktop_context=context
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        old=QWidget(self)
        old.setLayout(self.layout())
        old.hide()
        original_scroll=old.findChild(QScrollArea)
        original_scroll.takeWidget()
        scene=QGraphicsScene(self)
        proxy=scene.addWidget(self.canvas)
        proxy.setPos(0,0)
        scale=rect.width()/self.canvas.image.width()
        proxy.setScale(scale)
        scene.setSceneRect(QRectF(0,0,rect.width(),rect.height()))
        viewport=QGraphicsView(scene,self)
        viewport.setFrameShape(QGraphicsView.Shape.NoFrame)
        viewport.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        viewport.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        viewport.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        viewport.setGeometry(rect)
        viewport.show()
        self.canvas.show()
        viewport.setFocusProxy(self.canvas)
        self.toolbar_area.setParent(self)
        room=screen.geometry().size()
        width=min(self.toolbar_area.widget().sizeHint().width()+8,room.width()-12)
        height=44
        x=min(max(6,rect.right()-width+1),room.width()-width-6)
        y=rect.bottom()+6
        if y+height>room.height()-4:
            y=max(4,rect.top()-height-6)
        self.toolbar_area.setGeometry(x,y,width,height)
        self.toolbar_area.setStyleSheet("QScrollArea {background:palette(window); border:1px solid palette(mid); border-radius:6px}")
        self.toolbar_area.show()
        self.result_text.setParent(self)
        text_height=min(130,room.height()//3)
        text_y=y+height+4 if y+height+text_height+4<room.height() else max(0,y-text_height-4)
        self.result_text.setGeometry(x,text_y,width,text_height)
        self.result_text.hide()
        self.setWindowState(Qt.WindowState.WindowFullScreen)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.desktop_context:
            _,background,rect=self.desktop_context
            p=QPainter(self)
            p.drawImage(self.rect(),background)
            p.fillRect(self.rect(),QColor(0,0,0,78))
            p.setPen(QPen(QColor("#46a0ff"),2))
            p.drawRect(rect.adjusted(-1,-1,1,1))

    def start_scroll(self):
        box=None
        initial=None
        if self.desktop_context:
            screen,background,rect=self.desktop_context
            origin=screen.geometry().topLeft()-screen.virtualGeometry().topLeft()
            sx=background.width()/screen.geometry().width()
            sy=background.height()/screen.geometry().height()
            x=round((origin.x()+rect.x())*sx)
            y=round((origin.y()+rect.y())*sy)
            width=round(rect.width()*sx)
            height=round(rect.height()*sy)
            box=(x,y,x+width,y+height)
            pixels=background.copy(round(rect.x()*sx),round(rect.y()*sy),width,height)
            rgba=pixels.convertToFormat(QImage.Format.Format_RGBA8888)
            raw=rgba.constBits()
            raw.setsize(rgba.sizeInBytes())
            initial=Image.frombytes("RGBA",(width,height),bytes(raw)).convert("RGB")
        self.hide()
        try:continuous_capture(box,initial)
        finally:self.show()

    def style_menu(self):
        menu=QMenu(self)
        menu.addAction("描边颜色",self.pick_color)
        fill=menu.addAction("填充")
        fill.setCheckable(True)
        fill.setChecked(self.canvas.fill)
        fill.toggled.connect(lambda enabled:setattr(self.canvas,"fill",enabled))
        def pick_fill():
            color=QColorDialog.getColor(self.canvas.fill_color,self)
            if color.isValid():self.canvas.fill_color=color
        menu.addAction("填充颜色",pick_fill)
        for label,key,minimum,maximum in [
            ("线宽","stroke",1,32),("字号","font_size",8,128),("马赛克块","block_size",2,64)]:
            widget=QWidget()
            box=QHBoxLayout(widget)
            box.addWidget(QLabel(label))
            value=QSpinBox()
            value.setRange(minimum,maximum)
            value.setValue(getattr(self.canvas,key))
            value.valueChanged.connect(lambda number,setting=key:setattr(self.canvas,setting,number))
            box.addWidget(value)
            action=QWidgetAction(menu)
            action.setDefaultWidget(widget)
            menu.addAction(action)
        if self.options.get("screenshot",{}).get("showEffectControls",True):
            menu.addSeparator()
            for label,key in [("圆角","roundedCorners"),("阴影","shadow")]:
                action=menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(bool(self.effects.get(key,False)))
                action.toggled.connect(lambda enabled,field=key:self.effects.update({field:enabled}))
            for label,key,default in [("圆角半径","cornerRadius",12),("阴影尺寸","shadowSize",16)]:
                widget=QWidget()
                box=QHBoxLayout(widget)
                box.addWidget(QLabel(label))
                size=QSpinBox()
                size.setRange(0,128)
                size.setValue(self.effects.get(key,default))
                size.valueChanged.connect(lambda number,field=key:self.effects.update({field:number}))
                box.addWidget(size)
                action=QWidgetAction(menu)
                action.setDefaultWidget(widget)
                menu.addAction(action)
        return menu

    def export_image(self):
        image=self.canvas.output()
        if self.effects.get("roundedCorners"):
            radius=float(self.effects.get("cornerRadius",12))
            clipped=QImage(image.size(),QImage.Format.Format_ARGB32_Premultiplied)
            clipped.fill(Qt.GlobalColor.transparent)
            painter=QPainter(clipped)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path=QPainterPath()
            path.addRoundedRect(QRectF(image.rect()),radius,radius)
            painter.setClipPath(path)
            painter.drawImage(0,0,image)
            painter.end()
            image=clipped
        if self.effects.get("shadow"):
            size=max(1,min(128,int(self.effects.get("shadowSize",16))))
            rgba=image.convertToFormat(QImage.Format.Format_RGBA8888)
            raw=rgba.constBits()
            raw.setsize(rgba.sizeInBytes())
            src=Image.frombytes("RGBA",(rgba.width(),rgba.height()),bytes(raw))
            background=Image.new("RGBA",(src.width+size*4,src.height+size*4))
            alpha=Image.new("L",background.size,0)
            alpha.paste(src.getchannel("A").point(lambda p:p//2),(size*2,size*2+size//3))
            background.putalpha(alpha.filter(ImageFilter.GaussianBlur(size/2)))
            background.alpha_composite(src,(size*2,size*2))
            image=QImage(background.tobytes(),background.width,background.height,
                         background.width*4,QImage.Format.Format_RGBA8888).copy()
        return image

    def show_version(self,translated):
        image=self.translated if translated else self.original
        if image is not None:
            self.canvas.image=image.copy()
            self.canvas.setFixedSize(image.size())
            self.canvas.selection=QRect()
            self.canvas.update()

    def toggle_text(self,enabled):
        self.canvas.show_text=enabled
        self.canvas.update()
        self.result_text.setVisible(enabled)

    def analyze_image(self,key):
        if self.job.state()!=QProcess.ProcessState.NotRunning:return
        if key=="ai":
            from capture_api import vision_services
            services=vision_services()
            if not services:
                QMessageBox.information(self,"AI 看图","请先在翻译服务中添加支持图片输入的视觉模型。")
                return
            labels=[s['name']+' · '+s['model']+' ('+s['id']+')' for s in services]
            label,ok=QInputDialog.getItem(self,"AI 看图","将当前选区发送到此模型",labels,0,False)
            if not ok:return
            question,ok=QInputDialog.getText(self,"AI 看图","你想了解图中的什么？")
            if not ok or not question.strip():return
            request=dict(service_id=services[labels.index(label)]['id'],question=question)
        self.temp=tempfile.TemporaryDirectory()
        self.sent=self.canvas.output().copy()
        self.sent_offset=self.canvas.selection.topLeft() if self.canvas.selection.isValid() else QPointF(0,0)
        path=Path(self.temp.name)/"selected.png"
        if not self.sent.save(str(path)):
            self.temp.cleanup()
            QMessageBox.warning(self,"截图","无法读取当前图像")
            return
        self.operation=key
        for button in self.ops.values():button.setEnabled(False)
        self.job.start(sys.executable,[str(Path(__file__).resolve()),key,str(path)])
        if key=="ai":
            self.job.write(json.dumps(request).encode());self.job.closeWriteChannel()

    def analysis_finished(self,code,status):
        for button in self.ops.values():button.setEnabled(True)
        result=bytes(self.job.readAllStandardOutput()).decode(errors="replace").strip()
        try:
            if code:
                reason=bytes(self.job.readAllStandardError()).decode(errors="replace").strip()
                QMessageBox.warning(self,"截图",reason[-300:] or "处理失败")
                return
            if self.operation=="overlay":
                image=QImage(str(Path(self.temp.name)/"translated.png"))
                if image.isNull():raise ValueError("未生成译图")
                self.original=self.sent
                self.translated=image
                self.show_version(True)
                self.original_button.setEnabled(True)
                self.translated_button.setEnabled(True)
            if result:
                data=json.loads(result)
                self.canvas.text_boxes=[(x+int(self.sent_offset.x()),y+int(self.sent_offset.y()),w,h,word)
                                        for x,y,w,h,word in data["words"]]
                self.canvas.update()
                self.result_text.setPlainText(data["text"])
                self.text_button.setEnabled(True)
                self.text_button.setChecked(True)
                if self.operation=="ocr":
                    if self.options.get("ocr_auto_copy"):
                        from copy_notification import automatic_copy
                        automatic_copy(self.options,QApplication.clipboard().setText,data["text"])
                    self.result_text.setVisible(self.options.get("ocr_panel", True))
        finally:
            self.temp.cleanup()
            self.temp=None

    def changeEvent(self,event):
        from PyQt6.QtCore import QEvent
        super().changeEvent(event)
        if (event.type()==QEvent.Type.ActivationChange and not self.isActiveWindow()
                and self.options.get('ocr_close_on_blur') and getattr(self,'operation',None)=='ocr'
                and self.text_button.isEnabled()):
            QTimer.singleShot(0,self.close_if_inactive)

    def close_if_inactive(self):
        if self.isVisible() and not self.isActiveWindow() and QApplication.activeModalWidget() in (None,self) and not QApplication.activePopupWidget():
            self.reject()

    def done(self,code):
        if self.job.state()!=QProcess.ProcessState.NotRunning:
            self.job.kill()
            self.job.waitForFinished()
        super().done(code)

    def default_destination(self, directory=None):
        options=self.options.get("imageExport",{})
        folder=Path(directory or options.get("directory") or Path.home()/"Pictures").expanduser()
        ext=str(options.get("format","png")).lower()
        if ext not in ("png","jpg","jpeg","webp"):ext="png"
        pattern=str(options.get("filenameTemplate") or "截图-%Y%m%d-%H%M%S")
        # Filenames always stay in the explicitly chosen export directory.
        name=Path(datetime.now().strftime(pattern)).name.strip()
        if not name or name in (".",".."):name="截图"
        candidate=folder/(name+"."+ext)
        count=1
        while candidate.exists():
            candidate=folder/(name+"-"+str(count)+"."+ext)
            count+=1
        return candidate

    def copy(self):
        from translate import run,DATA
        options=self.options.get("imageExport",{})
        try:
            if options.get("asFile",False):
                folder=DATA/"clipboard-files"
                folder.mkdir(parents=True,mode=0o700,exist_ok=True)
                image=self.default_destination(folder)
                if not self.export_image().save(str(image)):raise OSError("无法生成图片")
                run(["wl-copy","--type","text/uri-list"],input=(image.as_uri()+"\r\n").encode())
            else:
                # A clipboard owner must survive this capture window closing.
                with tempfile.TemporaryDirectory() as tmp:
                    image=Path(tmp)/"selection.png"
                    if not self.export_image().save(str(image)):raise OSError("无法生成图片")
                    with image.open("rb") as stream:
                        run(["wl-copy","--type","image/png"],stdin=stream)
        except (OSError,subprocess.SubprocessError) as error:
            QMessageBox.warning(self,"复制图片",str(error))
            return
        if options.get("closeAfter",False):self.accept()

    def save(self):
        options=self.options.get("imageExport",{})
        path=self.default_destination()
        if not options.get("quickSave",False):
            filename,_=QFileDialog.getSaveFileName(self,"保存图片",str(path),
                "图片 (*.png *.jpg *.jpeg *.webp)")
            if not filename:return
            path=Path(filename)
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            if not self.export_image().save(str(path)):raise OSError("图片保存失败")
        except OSError as error:
            QMessageBox.warning(self,"保存图片",str(error))
            return
        if options.get("closeAfter",False):self.accept()

    def pick_color(self):
        color=QColorDialog.getColor(self.canvas.color,self)
        if color.isValid():self.canvas.color=color

    def pin(self):
        label=QLabel(None,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint)
        label.setWindowTitle("贴图")
        image=self.export_image()
        from records import RecordStore
        RecordStore().add_image(image,"pin")
        label.setPixmap(QPixmap.fromImage(image))
        label.show()
        self.pins.append(label)

def pin_capture(path):
    app = QApplication.instance() or QApplication([])
    label = QLabel(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
    label.setWindowTitle("贴图")
    from records import RecordStore
    RecordStore().add_image(path,"pin")
    label.setPixmap(QPixmap(str(path)))
    label.show()
    return app.exec()

def edit_capture(path):
    app=QApplication.instance() or QApplication([])
    editor=CaptureEditor(QImage(str(path)))
    editor.exec()
    if any(p.isVisible() for p in editor.pins):app.exec()

def overlap_score(previous,current):
    """Score downward continuation between two equal-size RGB viewports."""
    h=current.height
    if h<24:return None
    a=previous.resize((48,h)).convert("L")
    b=current.resize((48,h)).convert("L")
    minimum=max(16,h//5)
    band=min(24,minimum)
    head=b.crop((0,0,48,band))
    def distance(x,y):
        return ImageStat.Stat(ImageChops.difference(x,y)).mean[0]
    offsets=sorted((distance(a.crop((0,start,48,start+band)),head),start)
                   for start in range(1,h-minimum+1))
    matches=[]
    for initial,start in offsets[:24]:
        if initial>12:break
        error=distance(a.crop((0,start,48,h)),b.crop((0,0,48,h-start)))
        matches.append((error,start))
    matches.sort()
    if not matches or matches[0][0]>8:return None
    if len(matches)>1 and matches[1][0]-matches[0][0]<.25:return None
    return matches[0]

class ScrollMosaic:
    def __init__(self,initial):
        self.image=initial.convert("RGB")
        self.previous=self.image
        self.x=self.y=self.left=self.top=0
        self.horizontal=None

    def add(self,incoming):
        current=incoming.convert("RGB")
        previous=self.previous
        if previous.size!=current.size:raise ValueError("截取区域尺寸发生变化")
        if ImageChops.difference(previous,current).getbbox() is None:return
        # Try a horizontal translation by rotating coordinates, and a negative
        # translation by exchanging the two comparison frames.
        moves=[]
        sideways=Image.Transpose.TRANSPOSE
        for old,new,horizontal in [(previous,current,False),
                                   (previous.transpose(sideways),current.transpose(sideways),True)]:
            if self.horizontal is not None and self.horizontal!=horizontal:continue
            for first,second,sign in ((old,new,1),(new,old,-1)):
                match=overlap_score(first,second)
                if match:
                    error,step=match
                    moves.append((error,step*sign if horizontal else 0,0 if horizontal else step*sign))
        moves.sort()
        if not moves or (len(moves)>1 and moves[1][0]-moves[0][0]<.25):
            raise ValueError("未找到唯一重叠区域，请减小滚动幅度")
        _,dx,dy=moves[0]
        x,y=self.x+dx,self.y+dy
        left=min(x,self.left)
        top=min(y,self.top)
        right=max(x+current.width,self.left+self.image.width)
        bottom=max(y+current.height,self.top+self.image.height)
        if (right-left)*(bottom-top)>100_000_000:raise ValueError("长截图超过像素上限")
        # Moving backwards through previously captured material must not append
        # duplicate pixels. Preserve the earliest copy of any overlap.
        if (right-left,bottom-top)!=self.image.size:
            out=Image.new("RGB",(right-left,bottom-top))
            out.paste(current,(x-left,y-top))
            out.paste(self.image,(self.left-left,self.top-top))
            self.image=out
        self.x,self.y,self.left,self.top=x,y,left,top
        self.previous=current
        self.horizontal=bool(dx)

def append_frame(previous,current):
    """Vertical continuation for callers holding only an accumulated image."""
    if previous.width!=current.width or previous.height<current.height:
        raise ValueError("截取区域尺寸发生变化")
    tail=previous.crop((0,previous.height-current.height,previous.width,previous.height))
    if ImageChops.difference(tail.convert("RGB"),current.convert("RGB")).getbbox() is None:return previous
    mosaic=ScrollMosaic(tail)
    mosaic.image=previous
    mosaic.y=previous.height-current.height
    mosaic.add(current)
    return mosaic.image

class RegionPicker(QLabel):
    def __init__(self,image):
        super().__init__()
        self.original=image
        self.start=None
        self.area=QRect()
        self.setPixmap(QPixmap.fromImage(image))
        self.setScaledContents(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def mousePressEvent(self,event):
        self.start=event.position().toPoint()
        self.area=QRect()

    def mouseMoveEvent(self,event):
        if self.start is not None:
            self.area=QRect(self.start,event.position().toPoint()).normalized().intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self,event):
        self.mouseMoveEvent(event)
        self.start=None

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.area.isValid():
            p=QPainter(self)
            p.setPen(QPen(QColor("#2687ff"),3))
            p.drawRect(self.area.adjusted(1,1,-1,-1))

    def pixel_box(self):
        if self.area.width()<8 or self.area.height()<8:return None
        sx=self.original.width()/self.width()
        sy=self.original.height()/self.height()
        return (round(self.area.left()*sx),round(self.area.top()*sy),
                round((self.area.right()+1)*sx),round((self.area.bottom()+1)*sy))

def choose_region(image):
    dlg=QDialog()
    dlg.setWindowTitle("滚动截图 · 选择滚动内容区域")
    layout=QVBoxLayout(dlg)
    picker=RegionPicker(image)
    screen=QApplication.primaryScreen().availableGeometry().size()
    display=image.size().scaled(screen*.75,Qt.AspectRatioMode.KeepAspectRatio)
    picker.setFixedSize(display)
    layout.addWidget(picker)
    start=QPushButton("开始连续取图")
    start.clicked.connect(lambda:dlg.accept() if picker.pixel_box() else None)
    layout.addWidget(start)
    return picker.pixel_box() if dlg.exec()==QDialog.DialogCode.Accepted else None

class ScrollSession(QDialog):
    """Use one region on the desktop, sampling each time its content settles."""
    def __init__(self,folder,box,initial):
        super().__init__()
        self.setWindowTitle("滚动截图")
        self.folder=folder
        self.box=box
        self.mosaic=ScrollMosaic(initial)
        self.process=None
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        layout=QVBoxLayout(self)
        self.preview=QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedSize(160,90)
        layout.addWidget(self.preview)
        self.refresh_preview()
        self.status=QLabel("请将预览移出选区，在原窗口上下或左右滚动。")
        layout.addWidget(self.status)
        finish=QPushButton("结束并编辑")
        finish.clicked.connect(self.accept)
        layout.addWidget(finish)
        self.timer=QTimer(self)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self.sample)
        self.timer.start()

    @property
    def result(self):
        return self.mosaic.image

    def refresh_preview(self):
        thumb=self.result.copy()
        thumb.thumbnail((160,90))
        image=QImage(thumb.tobytes(),thumb.width,thumb.height,thumb.width*3,QImage.Format.Format_RGB888)
        self.preview.setPixmap(QPixmap.fromImage(image))

    def sample(self):
        path=self.folder/'frame.png'
        if self.process is None:
            path.unlink(missing_ok=True)
            self.process=subprocess.Popen(['spectacle','-b','-n','-f','-o',str(path)],
                                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return
        code=self.process.poll()
        if code is None:return
        self.process=None
        try:
            if code or not path.exists():raise ValueError("桌面截图失败")
            with Image.open(path) as frame:
                if self.box[2]>frame.width or self.box[3]>frame.height:raise ValueError("屏幕布局已改变")
                self.mosaic.add(frame.crop(self.box))
            self.refresh_preview()
            self.status.setText(f"已拼接 {self.result.width} × {self.result.height} 像素")
        except (OSError,ValueError) as error:
            self.status.setText(str(error))

    def done(self,result):
        self.timer.stop()
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        super().done(result)

def continuous_capture(box=None,initial=None,*,destination=None):
    app=QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        if box is None:
            first=folder/'first.png'
            subprocess.run(['spectacle','-b','-n','-f','-o',str(first)],check=True,timeout=30)
            box=choose_region(QImage(str(first)))
            if not box:return
            with Image.open(first) as frame:initial=frame.crop(box).convert('RGB')
        session=ScrollSession(folder,box,initial)
        if session.exec()!=QDialog.DialogCode.Accepted:return
        if destination is not None:
            session.result.save(destination)
            return True
        output=folder/'long.png'
        session.result.save(output)
        edit_capture(output)



class DesktopRegion(QWidget):
    """Full-screen drag selector for a single output of a desktop snapshot."""
    def __init__(self,screen,image,options,windows,finish):
        super().__init__(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("选区截图")
        self.screen_geometry=screen.geometry()
        self.setScreen(screen)
        self.image=image
        self.options=options
        self.windows=windows
        self.finish=finish
        self.cursor_point=None
        self.pressed=None
        self.rect_sel=QRect()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())

    def image_point(self,pos):
        return QPointF(pos.x()*self.image.width()/self.width(),
                       pos.y()*self.image.height()/self.height()).toPoint()

    def image_selection(self):
        start=self.image_point(self.rect_sel.topLeft())
        end=self.image_point(self.rect_sel.bottomRight()+QPoint(1,1))
        return QRect(start,end-QPoint(1,1)).intersected(self.image.rect())

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.RightButton:
            self.finish(None)
        elif event.button()==Qt.MouseButton.LeftButton:
            self.pressed=event.position().toPoint()

    def mouseMoveEvent(self,event):
        self.cursor_point=event.position().toPoint()
        if self.pressed is not None:
            self.rect_sel=QRect(self.pressed,self.cursor_point).normalized().intersected(self.rect())
        else:
            self.rect_sel=QRect()
            if self.options.get('windowDetection',True):
                point=self.screen_geometry.topLeft()+self.cursor_point
                for frame in self.windows:
                    if frame.contains(point):
                        self.rect_sel=frame.translated(-self.screen_geometry.topLeft()).intersected(self.rect())
                        break
        self.update()

    def mouseReleaseEvent(self,event):
        if self.pressed is None:return
        end=event.position().toPoint()
        if (end-self.pressed).manhattanLength()>3:
            self.rect_sel=QRect(self.pressed,end).normalized().intersected(self.rect())
        self.pressed=None
        if self.rect_sel.width()>2 and self.rect_sel.height()>2:
            self.finish(self.image.copy(self.image_selection()))
        else:self.update()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.finish(None)
        else:super().keyPressEvent(event)

    def paintEvent(self,event):
        p=QPainter(self)
        p.drawImage(self.rect(),self.image)
        area=self.rect_sel
        p.save()
        if area.isValid():p.setClipRegion(QRegion(self.rect()).subtracted(QRegion(area)))
        p.fillRect(self.rect(),QColor(0,0,0,72))
        p.restore()
        accent=QColor("#48a1fe")
        if area.isValid():
            p.setPen(QPen(accent,2))
            p.drawRect(area.adjusted(1,1,-1,-1))
            if self.options.get('resizeHandles',True):
                for point in [area.topLeft(),area.topRight(),area.bottomLeft(),area.bottomRight()]:
                    p.fillRect(QRect(point-QPoint(2,2),QSize(5,5)),Qt.GlobalColor.white)
            if self.options.get('sizeHint',True):
                size=self.image_selection().size()
                self.badge(p,area.left(),max(0,area.top()-26),f"{size.width()} × {size.height()}")
        if self.options.get('showHints',True):
            self.badge(p,16,16,"拖动选择区域 · Esc 取消")
        pos=self.cursor_point
        if pos is None:return
        if self.options.get('crosshair',False):
            p.setPen(QPen(accent,1))
            p.drawLine(0,pos.y(),self.width(),pos.y())
            p.drawLine(pos.x(),0,pos.x(),self.height())
        if self.options.get('magnifier',True):
            pix=self.image_point(pos)
            sx=max(0,min(pos.x()+20,self.width()-110))
            sy=max(0,min(pos.y()+20,self.height()-110))
            p.drawImage(QRect(sx,sy,96,72),self.image,QRect(pix-QPoint(12,9),QSize(24,18)))
            p.setPen(Qt.GlobalColor.black)
            p.drawRect(QRect(sx,sy,96,72))
            p.setPen(accent)
            p.drawRect(QRect(sx+46,sy+34,4,4))
            value=self.image.pixelColor(pix) if self.image.rect().contains(pix) else QColor("black")
            label=value.name().upper() if self.options.get('colorFormat','hex')=='hex' else f"{value.red()}, {value.green()}, {value.blue()}"
            self.badge(p,sx,sy+73,label)

    @staticmethod
    def badge(p,x,y,text):
        width=p.fontMetrics().horizontalAdvance(text)+16
        p.fillRect(QRect(x,y,width,24),QColor(40,40,40,220))
        p.setPen(Qt.GlobalColor.white)
        p.drawText(QRect(x,y,width,24),Qt.AlignmentFlag.AlignCenter,text)

def visible_window_frames():
    """Read composited window geometry only; discard the one-shot KWin script."""
    from PyQt6.QtDBus import QDBusConnection
    class Receiver(QObject):
        frames=[]
        @pyqtSlot(str)
        def Geometry(self,payload):
            self.frames=[QRect(*coords) for coords in json.loads(payload)]
            loop.quit()
    sink=Receiver()
    bus=QDBusConnection.sessionBus()
    address=f"io.github.ManggoReplica.Capture.p{os.getpid()}"
    if not bus.registerService(address):return []
    name=f'manggo-replica-window-selection-{os.getpid()}'
    args=['gdbus','call','--session','--dest','org.kde.KWin','--object-path','/Scripting','--method']
    loop=QEventLoop()
    try:
        if not bus.registerObject('/Capture',sink,QDBusConnection.RegisterOption.ExportAllSlots):return []
        with tempfile.NamedTemporaryFile('w',suffix='.js') as script:
            script.write('let frames=[]; for(const w of workspace.stackingOrder.slice().reverse()){'
                'if(!w.normalWindow || w.minimized || !w.onAllDesktops && w.desktops.indexOf(workspace.currentDesktop)<0)continue;'
                'let r=w.frameGeometry;frames.push([r.x,r.y,r.width,r.height].map(Math.round));}'
                'callDBus('+json.dumps(address)+',"/Capture","local.Receiver","Geometry",JSON.stringify(frames));')
            script.flush()
            subprocess.run(args+['org.kde.kwin.Scripting.loadScript',script.name,name],check=True,capture_output=True,timeout=2)
            subprocess.run(args+['org.kde.kwin.Scripting.start'],check=True,capture_output=True,timeout=2)
            QTimer.singleShot(500,loop.quit)
            loop.exec()
        return sink.frames
    except (subprocess.SubprocessError,OSError):return []
    finally:
        subprocess.run(args+['org.kde.kwin.Scripting.unloadScript',name],capture_output=True,timeout=2)
        bus.unregisterObject('/Capture')
        bus.unregisterService(address)

def select_capture(path,selection_context=None):
    """Save a selected region, returning False on cancellation."""
    from translate import prefs
    app=QApplication.instance() or QApplication([])
    options=prefs().get('screenshot',{})
    frames=visible_window_frames() if options.get('windowDetection',True) else []
    with tempfile.TemporaryDirectory() as tmp:
        full=Path(tmp)/'desktop.png'
        subprocess.run(['spectacle','-b','-n','-f','-o',str(full)],check=True,timeout=30)
        image=QImage(str(full))
        if image.isNull():raise ValueError("桌面截图失败")
        screens=app.screens()
        virtual=screens[0].virtualGeometry()
        # With mixed output scales Qt's abstract screen geometry may not map
        # linearly to KWin's composite screenshot. Delegate that case to KDE.
        if len({s.devicePixelRatio() for s in screens})>1:
            subprocess.run(['spectacle','-b','-n','-r','-o',str(path)],check=True)
            return Path(path).exists()
        sx=image.width()/virtual.width()
        sy=image.height()/virtual.height()
        if abs(sx-sy)>.05:
            subprocess.run(['spectacle','-b','-n','-r','-o',str(path)],check=True)
            return Path(path).exists()
        chosen=[]
        windows=[]
        loop=QEventLoop()
        def finish(region):
            if region is not None:chosen.append(region)
            loop.quit()
        for screen in screens:
            geom=screen.geometry().translated(-virtual.topLeft())
            crop=QRect(round(geom.x()*sx),round(geom.y()*sy),round(geom.width()*sx),round(geom.height()*sy))
            view=DesktopRegion(screen,image.copy(crop),options,frames,finish)
            if selection_context is not None:
                def detailed_finish(region,source=view,output=screen):
                    if region is not None:
                        selection_context.append((output,source.image,QRect(source.rect_sel)))
                    finish(region)
                view.finish=detailed_finish
            windows.append(view)
            view.showFullScreen()
        loop.exec()
        for view in windows:view.close()
        if not chosen:return False
        if not chosen[0].save(str(path),"PNG"):raise OSError("无法写入截图")
        return True

def capture_and_edit(operation=None):
    from translate import prefs,DATA
    app=QApplication.instance() or QApplication([])
    context=[]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"selection.png"
        if not select_capture(path,context):return
        from records import RecordStore
        RecordStore().add_image(path,"screenshot")
        if prefs().get("save_captures"):
            import shutil
            folder=DATA/"captures"
            folder.mkdir(mode=0o700,parents=True,exist_ok=True)
            shutil.copyfile(path,folder/(datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".png"))
        editor=CaptureEditor(QImage(str(path)))
        if context:editor.attach_desktop(context[0])
        if operation:QTimer.singleShot(0,lambda:editor.analyze_image(operation))
        editor.exec()
        if any(pin.isVisible() for pin in editor.pins):app.exec()

if __name__=="__main__":
    from translate import recognize,run,translate,overlay
    action,image=sys.argv[1],Path(sys.argv[2])
    try:
        if action=="ai":
            from capture_api import analyze
            print(json.dumps({"text":analyze(image,**json.load(sys.stdin)),"words":[]}))
        elif action=="barcode":
            found=run(["ZXingReader","-bytes",image],capture_output=True)
            print(json.dumps({"text":found.stdout.decode(errors="replace"),"words":[]}))
        elif action=="overlay":
            overlay(image,image.with_name("translated.png"))
        else:
            from service_regions import recognize_pair
            text,positions=recognize_pair(image)
            words=[]
            for row in csv.DictReader(io.StringIO(positions),delimiter="\t"):
                if row.get("level")=="5" and row.get("text","").strip():
                    words.append([int(row[name]) for name in ("left","top","width","height")]+[row["text"]])
            from records import RecordStore
            if action=="translate":
                result=translate(text)
                RecordStore().add(text,result,"screenshot-translation")
            else:
                result=text
                RecordStore().add("",text,"screenshot-recognition")
            print(json.dumps({"text":result,"words":words}))
    except Exception as error:
        print(str(error),file=sys.stderr)
        sys.exit(1)
