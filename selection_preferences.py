"""Settings backed by the running selection toolbar and its KWin positioner."""
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QHBoxLayout,QLabel,QLineEdit,QListWidget,QPushButton,QSpinBox,QWidget)

def allows(app,mode,listed):
    return (app in listed) if mode=='allow' else (app not in listed)

def populate(body,card,bar,settings,preview):
    from settings_style import Card,segmented,pixel_slider
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QSlider
    cfg=settings.preferences()
    display=QComboBox()
    for label,value in [('仅图标','icon'),('仅文字','text'),('图标与文字','both')]:display.addItem(label,value)
    display.setCurrentIndex(max(0,display.findData(cfg.get('selection_display','icon'))))
    def redisplay():
        settings.setting('selection_display',display.currentData());bar.apply_display(display.currentData());preview.update_options(settings.preferences())
    display.currentIndexChanged.connect(redisplay);segmented(card,display,'操作显示方式',['仅图标','仅文字','图标+文字'])
    for key,label in [('selection_dx','水平偏移'),('selection_dy','垂直偏移')]:
        hint=("正值向右移动，负值向左移动。" if key=="selection_dx" else "正值向下移动，负值向上移动。")
        slider=pixel_slider(card,label,-200,200,cfg.get(key,12),hint)
        settings.bound_widgets.append((slider,(key,),12))
        def update(value,k=key):
            settings.setting(k,value);preview.update_options(settings.preferences())
            if bar.monitor.state().value:bar.placement(True)
        slider.valueChanged.connect(update)
    filters=Card(body,'应用过滤')
    mode=QComboBox();mode.addItem('黑名单','deny');mode.addItem('白名单','allow')
    mode.setCurrentIndex(max(0,mode.findData(cfg.get('selection_filter','deny'))))
    mode.currentIndexChanged.connect(lambda:settings.setting('selection_filter',mode.currentData()))
    segmented(filters,mode,'过滤模式',['黑名单','白名单'])
    apps=QListWidget();apps.setMaximumHeight(70);apps.addItems(cfg.get('selection_apps',[]));filters.add(apps,'应用列表')
    available=QComboBox();available.setEditable(True);available.setAccessibleName('运行中的应用')
    from active_target import running_applications
    from gi.repository import GLib
    def reload():
        try:values=running_applications()
        except (GLib.Error,ValueError,OSError):values=[]
        available.clear();available.addItems(values)
    button=QPushButton('运行中的应用');button.clicked.connect(reload)
    picker=QWidget();pick=QHBoxLayout(picker);pick.addWidget(available,1);pick.addWidget(button);filters.add(picker)
    buttons=QHBoxLayout()
    def persist():settings.setting('selection_apps',[apps.item(i).text() for i in range(apps.count())])
    def add():
        value=available.currentText().strip()
        if value and value not in [apps.item(i).text() for i in range(apps.count())]:apps.addItem(value);persist()
    def remove():
        if apps.currentRow()>=0:apps.takeItem(apps.currentRow());persist()
    for label,slot in [('添加应用',add),('移除应用',remove)]:
        button=QPushButton(label);button.clicked.connect(slot);buttons.addWidget(button)
    holder=QWidget();holder.setLayout(buttons);filters.add(holder)
