"""Presentation for history filtering, empty states and retention settings."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QDialog,QDialogButtonBox,QFrame,QHBoxLayout,QLabel,QScrollArea,QSpinBox,QVBoxLayout,QWidget)
from service_widgets import ServiceSwitch
from settings_style import colors

def empty_state():
    box=QWidget();layout=QVBoxLayout(box);layout.addStretch();layout.setSpacing(8)
    icon=QLabel();icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    icon.setPixmap(QIcon.fromTheme('view-history').pixmap(25,25));layout.addWidget(icon,alignment=Qt.AlignmentFlag.AlignCenter)
    primary=QLabel('暂无历史记录。');primary.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(primary)
    detail=QLabel('保存的翻译和其他活动记录将显示在这里。');detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
    detail.setStyleSheet('color:#777;');layout.addWidget(detail);layout.addStretch()
    return box,primary,detail

def settings_dialog(page,kinds):
    from ui_locale import localize_dialog
    dialog=QDialog(page);dialog.setWindowTitle('历史记录设置');dialog.resize(500,525);root=QVBoxLayout(dialog)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame);root.addWidget(scroll)
    content=QWidget();scroll.setWidget(content);layout=QVBoxLayout(content)
    layout.addWidget(QLabel('记录以下活动'))
    flags={}
    for key,enabled in page.store.enabled().items():
        line=QWidget();row=QHBoxLayout(line);caption=QVBoxLayout();caption.addWidget(QLabel(kinds[key]))
        if key in ('screenshot','screenshot-recognition','pin','image-translation','screenshot-translation'):
            note=QLabel('可将相关截图保存在本机。');note.setStyleSheet('color:#777;font-size:11px;');caption.addWidget(note)
        row.addLayout(caption,1);flag=ServiceSwitch();flag.setText(kinds[key]);flag.setAccessibleName(kinds[key])
        flag.setChecked(enabled);row.addWidget(flag);layout.addWidget(line);flags[key]=flag
    layout.addWidget(QLabel('存储'))
    limit=QSpinBox();limit.setRange(1,2147483647);limit.setValue(page.store.max_entries());limit.setAccessibleName('最大记录数')
    row=QHBoxLayout();row.addWidget(QLabel('最大记录数'),1);row.addWidget(limit);layout.addLayout(row)
    layout.addWidget(QLabel('超过上限时自动删除最旧的历史记录。'));layout.addStretch()
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);root.addWidget(buttons)
    localize_dialog(dialog)
    if dialog.exec():
        page.store.set_enabled({key:flag.isChecked() for key,flag in flags.items()},limit.value());page.refresh()
