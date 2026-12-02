"""Scrollable two-card provider editor shared by translation, recognition and speech."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox,QFormLayout,QFrame,QHBoxLayout,QLabel,QLineEdit,QPushButton,
                             QScrollArea,QSpinBox,QStackedWidget,QVBoxLayout,QWidget)
from service_options import OptionEditor,bounds
from settings_style import colors

def build(d,providers):
    c=colors()
    d.setObjectName('providerEditor')
    d.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    d.resize(620,586)
    main=QVBoxLayout(d);main.setContentsMargins(0,0,0,0);main.setSpacing(0)
    d.heading=QLabel();d.heading.setObjectName('providerHeading');d.heading.setFixedHeight(36);main.addWidget(d.heading)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame)
    content=QWidget();content.setObjectName('providerContent')
    body=QVBoxLayout(content);body.setContentsMargins(20,12,16,16);body.setSpacing(8)
    main.addWidget(scroll,1);scroll.setWidget(content);d.scroll=scroll
    def card(title):
        label=QLabel(title);label.setObjectName('providerSection');body.addWidget(label)
        frame=QFrame();frame.setObjectName('providerSectionFrame');body.addWidget(frame)
        layout=QVBoxLayout(frame);layout.setContentsMargins(20,20,20,20);layout.setSpacing(8)
        return label,layout
    def field(layout,title,widget):
        label=QLabel(title);label.setBuddy(widget);layout.addWidget(label)
        layout.addWidget(widget);widget.setAccessibleName(title)
        return label
    _,general=card('通用')
    d.selector=QComboBox();d.selector_label=field(general,'已保存服务',d.selector)
    d.kind=QComboBox()
    for code,(name,_) in providers.items():
        if d.supports(code):d.kind.addItem(name,code)
    field(general,'内置服务',d.kind)
    general.addSpacing(12)
    d.name=QLineEdit();field(general,'服务名称',d.name)
    general.addSpacing(12)
    d.timeout=QSpinBox();d.timeout.setRange(*bounds('', 'timeoutMs'));d.timeout.setValue(30000)
    field(general,'超时（毫秒）',d.timeout)
    d.vendor_heading,settings=card('')
    d.endpoint_stack=QStackedWidget()
    d.endpoint=QLineEdit()
    d.endpoint_stack.addWidget(d.endpoint)
    d.deepl_endpoint=QComboBox()
    d.deepl_endpoint.setEditable(True)
    d.deepl_endpoint.addItems(['https://api-free.deepl.com','https://api.deepl.com'])
    d.deepl_endpoint.setAccessibleName('DeepL API 地址')
    d.endpoint_stack.addWidget(d.deepl_endpoint)
    field(settings,'API 地址',d.endpoint_stack)
    d.endpoint_stack.setFixedHeight(d.deepl_endpoint.sizeHint().height()+8)
    d.deepl_endpoint.currentTextChanged.connect(d.endpoint.setText)
    d.endpoint.textChanged.connect(d.deepl_endpoint.setEditText)
    d.token=QLineEdit();d.token.setEchoMode(QLineEdit.EchoMode.Password);d.token_label=field(settings,'API 密钥',d.token)
    d.second_secret=QLineEdit();d.second_secret.setEchoMode(QLineEdit.EchoMode.Password)
    d.second_secret_label=field(settings,'API Secret',d.second_secret)
    d.model=QLineEdit();d.model_label=field(settings,'模型名称',d.model)
    d.advanced=QPushButton('高级设置');d.advanced.setCheckable(True);d.advanced.setChecked(True);settings.addWidget(d.advanced)
    d.options=OptionEditor();d.option_area=d.options;settings.addWidget(d.options);d.advanced.toggled.connect(d.options.setVisible)
    body.addStretch()
    d.status=QLabel();d.status.setWordWrap(True);d.status.setContentsMargins(22,0,22,0);main.addWidget(d.status)
    foot=QFrame();foot.setObjectName('providerFooter');main.addWidget(foot)
    row=QHBoxLayout(foot);row.setContentsMargins(18,12,18,14);row.setSpacing(8)
    def button(name,slot):
        b=QPushButton(name);b.clicked.connect(slot);row.addWidget(b);return b
    button('返回',d.back)
    button('测试连接',d.check)
    d.balance_button=button('查询余额',d.balance_check)
    d.delete_button=button('删除',d.remove)
    row.addStretch();button('取消',d.reject)
    save=button('保存',d.save);save.setObjectName('providerSave')
    d.setStyleSheet('''
      QDialog#providerEditor { background:%(card)s; color:%(ink)s; border:1px solid %(line)s; border-radius:12px; }
      QScrollArea, QWidget#providerContent, QFrame#providerFooter { background:%(card)s; border:0; }
      QLabel#providerHeading { font-weight:700; font-size:17px; padding:0px 20px; border-bottom:1px solid %(line)s; }
      QLabel#providerSection { font-weight:650; padding:7px 0; }
      QFrame#providerSectionFrame { background:%(card)s; border:1px solid %(line)s; border-radius:12px; }
      QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox { background:%(card)s; color:%(ink)s; border:1px solid %(line)s; border-radius:6px; padding:4px 8px; min-height:24px; }
      QPushButton { color:%(ink)s; background:%(card)s; border:1px solid %(line)s; border-radius:6px; min-height:24px; padding:3px 8px; }
      QPushButton:hover { background:%(active)s; }
      QPushButton#providerSave {background:%(accent)s; color:white; border:0;}
      QPushButton:disabled {color:%(track)s;}
    '''%c)
