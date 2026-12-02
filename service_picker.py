"""Pick an available service without modifying configuration until accepted."""
from app_icons import service_icon
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import QDialog,QDialogButtonBox,QListWidget,QListWidgetItem,QVBoxLayout

def choose(parent,title,items):
    dialog=QDialog(parent);dialog.setWindowTitle(title);dialog.resize(400,265)
    layout=QVBoxLayout(dialog);entries=QListWidget();layout.addWidget(entries)
    for name,key in items:
        entry=QListWidgetItem(service_icon(key),name);entry.setData(Qt.ItemDataRole.UserRole,key);entries.addItem(entry)
    entries.setCurrentRow(0)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
    entries.itemDoubleClicked.connect(lambda *_:dialog.accept());layout.addWidget(buttons)
    from ui_locale import localize_dialog
    localize_dialog(dialog)
    if dialog.exec() and entries.currentItem():return entries.currentItem().data(Qt.ItemDataRole.UserRole)



TRANSLATION_GROUPS = (
    ('传统机器翻译', (
        'deepl', 'deeplx', 'google', 'bing', 'caiyun', 'lingva', 'baidu',
        'youdao', 'niutrans', 'transmart', 'alibaba', 'tencent', 'volcengine',
    )),
    ('大模型翻译', (
        'openai', 'anthropic', 'gemini', 'aihubmix', 'siliconflow', 'qwen',
        'qwen-mt', 'deepseek', 'zhipu', 'kimi', 'mimo',
    )),
)


def choose_translation(parent, providers):
    from PyQt6.QtWidgets import QGridLayout, QLabel, QPushButton, QScrollArea, QWidget
    from settings_style import colors
    from ui_locale import localize_dialog

    dialog = QDialog(parent)
    dialog.setWindowTitle('选择服务')
    dialog.resize(620, 550)
    layout = QVBoxLayout(dialog)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    layout.addWidget(scroll)
    body = QWidget()
    sections = QVBoxLayout(body)
    sections.setSpacing(12)
    selected = None

    def select(key):
        nonlocal selected
        selected = key
        dialog.accept()

    palette = colors()
    body.setStyleSheet(
        'QPushButton {background:%(card)s;color:%(ink)s;border:1px solid %(line)s;'
        'border-radius:8px;padding:6px;} QPushButton:hover,QPushButton:focus '
        '{background:%(active)s;border-color:%(accent)s;}' % palette
    )
    for title, keys in TRANSLATION_GROUPS:
        heading = QLabel(title)
        heading.setStyleSheet('font-weight:600;')
        sections.addWidget(heading)
        grid = QGridLayout()
        grid.setSpacing(10)
        sections.addLayout(grid)
        for index, key in enumerate(keys):
            button = QPushButton(providers[key][0])
            button.setObjectName('provider-' + key)
            button.setIcon(service_icon(key))
            button.setIconSize(QSize(26,26))
            button.setMinimumHeight(76)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, key=key: select(key))
            grid.addWidget(button, index // 3, index % 3)
        for column in range(3):
            grid.setColumnStretch(column, 1)
    sections.addStretch()
    scroll.setWidget(body)
    cancel = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    cancel.rejected.connect(dialog.reject)
    layout.addWidget(cancel)
    localize_dialog(dialog)
    dialog.exec()
    return selected
