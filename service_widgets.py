"""Compact switches and icon actions shared by service cards."""
from PyQt6.QtCore import Qt,QRectF,QSize
from PyQt6.QtGui import QColor,QIcon,QPainter,QPen
from PyQt6.QtWidgets import QApplication,QCheckBox,QLabel,QPushButton,QStyle,QStyleOptionButton,QStylePainter
from settings_style import colors

class ServiceSwitch(QCheckBox):
    def __init__(self):
        super().__init__("启用");self.setFixedSize(34,24);self.setToolTip("启用")
    def hitButton(self,point):return self.rect().contains(point)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);c=colors()
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(c["accent"] if self.isChecked() else c["track"]))
        p.drawRoundedRect(QRectF(1,4,32,16),8,8)
        p.setBrush(QColor("white"));p.drawEllipse(QRectF(18 if self.isChecked() else 3,6,12,12))
        if self.hasFocus() and self.testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange):
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(c["accent"]),1));p.drawRoundedRect(self.rect().adjusted(0,1,-1,-1),4,4)

class CardAction(QPushButton):
    def __init__(self,title):
        super().__init__(title);self.setFixedSize(28,26);self.setFlat(True);self.setAccessibleName(title);self.setToolTip(title)
        name={"编辑":"document-edit","删除":"edit-delete"}[title]
        icon=QIcon.fromTheme(name+"-symbolic")
        self.setIcon(icon if not icon.isNull() else QIcon.fromTheme(name));self.setIconSize(QSize(15,15))
    def paintEvent(self,event):
        if self.icon().isNull():return super().paintEvent(event)
        opt=QStyleOptionButton();self.initStyleOption(opt);opt.text=""
        paint=QStylePainter(self);paint.drawControl(QStyle.ControlElement.CE_PushButton,opt)

def icon_label(name):
    result=QLabel();ico=QIcon.fromTheme(name+"-symbolic")
    if ico.isNull():ico=QIcon.fromTheme(name)
    if not ico.isNull():result.setPixmap(ico.pixmap(18,18))
    return result

class ServiceMark(QLabel):
    def __init__(self,kind):
        super().__init__()
        from app_icons import service_icon
        self.mark=service_icon(kind)
        self.setFixedSize(22,22)

    def paintEvent(self,event):
        painter=QPainter(self)
        self.mark.paint(painter,self.rect())

def primary(button):
    button.setProperty("servicePrimary",True)

def localize(widget):
    app=QApplication.instance();chrome=getattr(app,"manggo_chrome",None)
    if chrome:
        from PyQt6.QtWidgets import QWidget
        for child in [widget,*widget.findChildren(QWidget)]:chrome.apply(child)

class ServiceGrip(QPushButton):
    def __init__(self,panel,key):
        super().__init__("⠿");self.panel=panel;self.key=key;self.origin=None
        self.setFixedSize(21,26);self.setFlat(True);self.setAccessibleName("调整服务顺序")
        self.setToolTip("拖动排序，或按 Alt+↑ / Alt+↓")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.origin=event.position().toPoint()
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.origin is None or not event.buttons()&Qt.MouseButton.LeftButton:
            return super().mouseMoveEvent(event)
        if (event.position().toPoint()-self.origin).manhattanLength()<QApplication.startDragDistance():return
        from PyQt6.QtCore import QMimeData
        from PyQt6.QtGui import QDrag
        self.origin=None;self.setDown(False);drag=QDrag(self);data=QMimeData()
        data.setData(self.panel.drag_format,self.key.encode());drag.setMimeData(data)
        drag.exec(Qt.DropAction.MoveAction)
    def mouseReleaseEvent(self,event):
        self.origin=None;super().mouseReleaseEvent(event)
    def keyPressEvent(self,event):
        if event.modifiers()==Qt.KeyboardModifier.AltModifier and event.key() in (Qt.Key.Key_Up,Qt.Key.Key_Down):
            _,rows=self.panel.model();keys=[key for key,_ in rows];index=keys.index(self.key)
            target=index+(-1 if event.key()==Qt.Key.Key_Up else 1)
            if 0<=target<len(keys):self.panel.move(self.key,keys[target])
            event.accept();return
        super().keyPressEvent(event)
