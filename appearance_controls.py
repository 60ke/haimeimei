"""Appearance selectors used by the settings window."""
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QButtonGroup,QHBoxLayout,QPushButton,QWidget

ACCENTS = {
    "blue":("蓝色","#1447e6"),"purple":("紫色","#8200db"),"fuchsia":("品红","#a800b7"),
    "rose":("玫红","#c70036"),"amber":("琥珀色","#bd5000"),"green":("绿色","#008236"),
    "cyan":("青色","#007595"),"stone":("石色","#1c1917"),
}

class ThemeButton(QPushButton):
    def __init__(self,label,key):
        super().__init__(label)
        self.key=key;self.setCheckable(True);self.setFixedSize(101,94)
        self.setAccessibleName("应用主题 · "+label)
    def paintEvent(self,event):
        from settings_style import colors
        c=colors();p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.isChecked() or self.underMouse():
            p.setBrush(QColor(c["page"]));p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),7,7)
        def paint_preview(dark):
            bg,side,line=(("#191919","#252525","#585858") if dark else ("#fff","#f5f5f5","#d1d1d1"))
            p.setPen(QPen(QColor(c["line"]),1));p.setBrush(QColor(bg));p.drawRoundedRect(QRectF(4,4,93,61),6,6)
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(side));p.drawRect(14,16,72,10);p.drawRect(14,27,19,34)
            p.setBrush(QColor(line))
            for x in [19,24,29]:p.drawEllipse(QRectF(x,19,3,3))
            for x,y,w in [(18,32,11),(18,39,10),(18,46,10),(39,33,28),(39,40,41),(39,47,34)]:p.drawRoundedRect(QRectF(x,y,w,3),1,1)
            p.setBrush(QColor(c["accent"]));p.drawRoundedRect(QRectF(66,56,15,5),2,2)
        paint_preview(self.key=="dark")
        if self.key=="system":
            p.save();p.setClipRect(50,4,48,62);paint_preview(True);p.restore()
        if self.isChecked() or self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(c["accent"]),2));p.drawRoundedRect(QRectF(4,4,93,61),6,6)
        p.setPen(QColor(c["ink"]));p.drawText(self.rect().adjusted(0,65,0,0),Qt.AlignmentFlag.AlignCenter,self.text())

def theme_selector(card,combo):
    container=QWidget();container.setFixedHeight(114);container.setProperty("rowWidth",345)
    layout=QHBoxLayout(container);layout.setContentsMargins(0,6,0,6);layout.setSpacing(14)
    group=QButtonGroup(container);group.setExclusive(True)
    for key,label in [('light','浅色'),('dark','深色'),('system','自动')]:
        button=ThemeButton(label,key);idx=combo.findData(key);group.addButton(button,idx)
        button.setChecked(idx==combo.currentIndex());layout.addWidget(button)
    combo.segment_buttons=group
    group.idClicked.connect(combo.setCurrentIndex)
    combo.currentIndexChanged.connect(lambda i:group.button(i).setChecked(True))
    combo.setParent(container);combo.hide();card.add(container,'应用主题')

def accent_selector(card,settings,cfg,changed):
    holder=QWidget();layout=QHBoxLayout(holder);layout.setContentsMargins(0,0,0,0);layout.setSpacing(8)
    layout.addStretch();group=QButtonGroup(holder);group.setExclusive(True)
    for idx,(key,(label,color)) in enumerate(ACCENTS.items()):
        b=QPushButton();b.setFixedSize(26,26);b.setCheckable(True)
        b.setObjectName("accent-"+key);b.setAccessibleName(label);b.setToolTip(label)
        b.setStyleSheet(f"QPushButton {{background:{color};color:white;border-radius:7px;border:1px solid transparent;}} QPushButton:focus {{border:2px solid #937458;}}")
        b.toggled.connect(lambda on,button=b:button.setText('✓' if on else ''))
        b.setChecked(key==cfg.get("ui_accent","amber"));group.addButton(b,idx);layout.addWidget(b)
        b.clicked.connect(lambda _,k=key:(settings.setting("ui_accent",k),changed()))
    card.add(holder,'强调色')
