"""Window-local presentation for the settings navigation and preference cards."""
from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPen
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QTreeWidget, QVBoxLayout, QWidget)


def colors():
    dark = QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128
    c=({"page":"#252526","nav":"#29292a","card":"#313133","line":"#444446",
             "ink":"#ededed","active":"#563724","accent":"#ffa05b","track":"#58585b"}
            if dark else {"page":"#f5f5f5","nav":"#fafafa","card":"#ffffff","line":"#e5e5e5",
             "ink":"#191919","active":"#f4e9e0","accent":"#bd5000","track":"#e4e4e4"})
    accent=QApplication.instance().property("manggoAccent")
    if accent:
        active=QColor(accent);base=QColor(c["page"]);mix=0.25 if dark else 0.085
        c["active"]=QColor.fromRgbF(*(base.getRgbF()[i]*(1-mix)+active.getRgbF()[i]*mix for i in range(3))).name()
        c["accent"]=active.lighter(165).name() if dark else active.name()
    return c


class Sidebar(QTreeWidget):
    def __init__(self):
        super().__init__()
        self.setHeaderHidden(False)
        self.header().setFixedHeight(109)
        self.header().setSectionsClickable(False)
        self.setHeaderLabel("")
        brand=QLabel(self.header());brand.setObjectName("brand")
        from branding import application_icon
        brand.setPixmap(application_icon().pixmap(44,44))
        brand.setAccessibleName("韩梅梅")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.setGeometry(74,44,44,44)
        self.setIndentation(28)
        self.setRootIsDecorated(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setIconSize(QSize(16,16))
        self.setVerticalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


def icon_for(name):
    from app_icons import navigation_icon
    return navigation_icon(name)


def dropdown_style(selector, palette):
    from pathlib import Path
    shade = 'light' if QColor(palette['ink']).lightness() > 128 else 'dark'
    arrow = Path(__file__).with_name('assets') / 'actions' / f'chevron-{shade}.svg'
    return (f'{selector}::drop-down {{subcontrol-origin: border; subcontrol-position: center right; '
            'width:24px; border:none; background:transparent;}'
            f'{selector}::down-arrow {{image:url("{arrow.as_posix()}"); width:12px; height:8px;}}')


def style(window):
    c=colors()
    window.setStyleSheet("""
        QDialog#settingsWindow { background:%(line)s; }
        QTreeWidget#settingsNav, QHeaderView::section {
            background:%(nav)s; color:%(ink)s; border:0; }
        QTreeWidget#settingsNav { padding: 0 10px; outline:0; }
        QTreeWidget#settingsNav::item { height:38px; margin:3px 0px; padding:0px 8px; }
        QTreeWidget#settingsNav::branch, QTreeWidget#settingsNav::branch:selected { image:none; background:%(nav)s; border:0; }
        QTreeWidget#settingsNav::item:selected { background:%(active)s; color:%(accent)s;
            border-radius:8px; font-weight:600; }
        QPushButton[servicePrimary="true"] {background:%(accent)s;color:white;border:0;border-radius:6px;padding:6px 10px;}
        QPushButton[servicePrimary="true"]:focus {border:1px solid %(ink)s;}
        QStackedWidget#pages, QWidget#preferencePage, QWidget#preferenceBody,
        QScrollArea#preferenceScroll {background:%(page)s; border:0; }
        QLabel#pageHeader {color:%(ink)s; background:%(page)s; border-bottom:1px solid %(line)s;
            padding-left:20px; font-weight:bold; font-size:16px;}
        QLabel#cardHeading {color:%(ink)s; font-weight:bold;}
        QFrame#preferenceCard {background:%(card)s; border:1px solid %(line)s; border-radius:13px;}
        QWidget#segments {background:%(page)s; border-radius:8px;}
        QPushButton[segment="true"] {background:transparent; border:0; padding:2px 7px; border-radius:5px;}
        QPushButton[segment="true"]:checked {background:%(card)s; color:%(ink)s;}

        QSlider#pixelSlider::groove:horizontal {height:5px; border-radius:2px; background:%(track)s;}
        QSlider#pixelSlider::sub-page:horizontal {background:%(accent)s; border-radius:2px;}
        QSlider#pixelSlider::handle:horizontal {width:14px; margin:-5px 0; border:1px solid %(accent)s; border-radius:8px; background:%(card)s;}
        QFrame#rowLine {background:%(line)s; border:0;}
        QFrame#preferenceCard QComboBox, QFrame#preferenceCard QSpinBox, QFrame#preferenceCard QLineEdit {
            background:%(card)s; color:%(ink)s; border:1px solid %(line)s; border-radius:7px;
            padding:3px 8px; min-height:28px;}
    """ % c + dropdown_style("QFrame#preferenceCard QComboBox",c))


Choice = QComboBox


class Switch(QCheckBox):
    def sizeHint(self):
        return QSize(max(100,self.fontMetrics().horizontalAdvance(self.text())+52),52)

    def hitButton(self,pos):
        return self.rect().contains(pos)

    def paintEvent(self,event):
        c=colors()
        qp=QPainter(self);qp.setRenderHint(QPainter.RenderHint.Antialiasing)
        qp.setPen(QColor(c["ink"]))
        qp.drawText(self.rect().adjusted(0,0,-42,0),Qt.AlignmentFlag.AlignVCenter,self.text())
        x,y=self.width()-32,(self.height()-18)/2
        qp.setPen(Qt.PenStyle.NoPen)
        qp.setBrush(QColor(c["accent"] if self.isChecked() else c["track"]))
        qp.drawRoundedRect(QRectF(x,y,32,18),9,9)
        qp.setBrush(QColor("white"))
        qp.drawEllipse(QRectF(x+(15 if self.isChecked() else 1),y+1,16,16))
        if self.hasFocus() and self.testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange):
            qp.setBrush(Qt.BrushStyle.NoBrush);qp.setPen(QColor(c["accent"]))
            qp.drawRoundedRect(QRectF(1,2,self.width()-2,self.height()-4),6,6)


def make_page(title):
    page=QWidget();page.setObjectName("preferencePage")
    outer=QVBoxLayout(page);outer.setSpacing(0);outer.setContentsMargins(0,0,0,0)
    header=QLabel(title);header.setObjectName("pageHeader");header.setFixedHeight(37)
    outer.addWidget(header)
    scroll=QScrollArea();scroll.setObjectName("preferenceScroll")
    scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    # Keep the logical content width identical with or without a scrollbar.
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    outer.addWidget(scroll)
    body=QWidget();body.setObjectName("preferenceBody");scroll.setWidget(body)
    layout=QVBoxLayout(body);layout.setContentsMargins(24,18,24,16);layout.setSpacing(0)
    layout.addStretch(1)
    return page,layout


class Card:
    def __init__(self,layout,title):
        heading=QLabel(title);heading.setObjectName("cardHeading");heading.setFixedHeight(30)
        if layout.count()>1:layout.insertSpacing(layout.count()-1,18)
        layout.insertWidget(layout.count()-1,heading)
        box=QFrame();box.setObjectName("preferenceCard")
        self.rows=QVBoxLayout(box);self.rows.setSpacing(0);self.rows.setContentsMargins(16,0,16,0)
        layout.insertWidget(layout.count()-1,box)

    def add(self,control,label=None,description=None):
        if self.rows.count():
            line=QFrame();line.setObjectName("rowLine");line.setFixedHeight(1);self.rows.addWidget(line)
        if label is None:
            self.rows.addWidget(control)
            if isinstance(control,Switch):control.setMinimumHeight(52)
            return control
        row=QWidget();row.setMinimumHeight(max(52,control.minimumHeight()+2))
        group=QHBoxLayout(row);group.setContentsMargins(0,1,0,1);group.setSpacing(8)
        title=QLabel(label);title.setBuddy(control)
        if description:
            details=QVBoxLayout();details.setSpacing(2)
            details.addWidget(title)
            hint=QLabel(description);hint.setWordWrap(True);hint.setForegroundRole(QPalette.ColorRole.PlaceholderText)
            details.addWidget(hint);group.addLayout(details,1)
        else:
            group.addWidget(title);group.addStretch(1)
        width=control.property("rowWidth") or (max(148,control.sizeHint().width()+10) if control.objectName()=="segments" else 305)
        control.setFixedWidth(width)
        group.addWidget(control);self.rows.addWidget(row)
        return control

def pixel_slider(card,label,minimum,maximum,value,description=None):
    from PyQt6.QtWidgets import QSlider
    holder=QWidget()
    row=QHBoxLayout(holder);row.setContentsMargins(0,0,0,0);row.setSpacing(12)
    slider=QSlider(Qt.Orientation.Horizontal)
    slider.setObjectName("pixelSlider");slider.setAccessibleName(label)
    slider.setRange(minimum,maximum);slider.setValue(value)
    readout=QLabel();readout.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
    readout.setMinimumWidth(readout.fontMetrics().horizontalAdvance(f"{minimum}00 px"))
    slider.readout=readout
    slider.valueChanged.connect(lambda n:readout.setText(f"{n} px"))
    readout.setText(f"{slider.value()} px")
    row.addWidget(slider,1);row.addWidget(readout);card.add(holder,label,description)
    return slider


def segmented(card,combo,label,labels):
    holder=QWidget();holder.setObjectName("segments");holder.setAccessibleName(label)
    layout=QHBoxLayout(holder);layout.setContentsMargins(4,3,4,3);layout.setSpacing(1)
    holder.setFixedHeight(35)
    buttons=QButtonGroup(holder);buttons.setExclusive(True)
    for i,title in enumerate(labels):
        button=QPushButton(title);button.setProperty("segment",True);button.setCheckable(True)
        button.setChecked(i==combo.currentIndex());buttons.addButton(button,i)
        layout.addWidget(button)
    combo.setParent(holder);combo.hide()
    combo.segment_buttons=buttons
    buttons.idClicked.connect(combo.setCurrentIndex)
    combo.currentIndexChanged.connect(lambda i:buttons.button(i).setChecked(True))
    card.add(holder,label)
    return holder
