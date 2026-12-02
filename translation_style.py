"""Style the native translation widgets after Translator sets its central widget."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


def apply_translation_style(window):
    body = window.takeCentralWidget()
    layout = body.layout()
    header = layout.itemAt(0).layout()
    header.setSpacing(4)

    # Keep the existing widgets, signals and keyboard focus order when grouping them.
    layout.removeWidget(window.source)
    editing = layout.takeAt(1).layout()
    languages = layout.takeAt(1).layout()
    body.setObjectName("translationCard")
    body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    outer = QWidget()
    outer.setAutoFillBackground(True)
    shell = QVBoxLayout(outer)
    shell.setContentsMargins(24, 24, 24, 24)
    shell.addWidget(body)
    window.setCentralWidget(outer)
    layout.setContentsMargins(12, 6, 12, 12)
    layout.setSpacing(0)
    layout.setAlignment(Qt.AlignmentFlag.AlignTop)

    editor = QFrame()
    editor.setObjectName("translationEditor")
    editor.setFixedHeight(138)
    stack = QVBoxLayout(editor)
    stack.setSpacing(0)
    stack.setContentsMargins(8, 5, 10, 8)
    window.source.setObjectName("translationSource")
    window.source.setMinimumHeight(0)
    stack.addWidget(window.source, 1)
    editing.setParent(None)
    editing.setSpacing(4)
    stack.addLayout(editing)
    layout.insertSpacing(1, 6)
    layout.insertWidget(2, editor)
    languages.setParent(None)
    language_bar = QFrame()
    language_bar.setObjectName("translationLanguages")
    language_bar.setFixedHeight(42)
    languages.setContentsMargins(6, 4, 6, 4)
    languages.setSpacing(4)
    language_bar.setLayout(languages)
    layout.insertSpacing(3, 8)
    layout.insertWidget(4, language_bar)
    layout.insertSpacing(5, 8)
    disclosure = window.disclosure
    disclosure.setObjectName("translationSummary")
    disclosure.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    disclosure.setFixedHeight(30)
    engine_label = QLabel(disclosure.text().rstrip(" ▾"))
    engine_label.setObjectName("translationEngineLabel")
    disclosure.setText("")
    summary_row = QHBoxLayout(disclosure)
    summary_row.setContentsMargins(8, 0, 12, 0)
    for widget in (QLabel("▥"), engine_label, QLabel("⌄")):
        widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        summary_row.addWidget(widget, int(widget is engine_label))
    window.submit.setObjectName("translationSubmit")
    apply_colors(body)

def apply_colors(body):
    from settings_style import colors, dropdown_style
    c=colors()
    sheet="""
        QWidget#translationCard { background: #f5f5f5; border-radius: 12px; color: #232323; }
        QWidget#translationCard QPushButton:flat { color: #565656; background: transparent; border: none; border-radius: 5px; }
        QWidget#translationCard QPushButton:flat:hover, QWidget#translationCard QPushButton:checked { background: #e1e1e1; }
        QFrame#translationEditor, QFrame#translationLanguages { background: white; border: 1px solid #dcdcdc; border-radius: 8px; }
        QPlainTextEdit#translationSource { background: white; color: #252525; border: none; padding: 2px; }
        QWidget#translationCard QPushButton#translationSubmit { color: #392e10; background: #e6a57c; border-radius: 6px; }
        QWidget#translationCard QPushButton#translationSubmit:hover { background: #df9669; }
        QFrame#translationLanguages QComboBox { background: white; color: #333; border: 1px solid transparent; border-radius: 5px; padding: 2px 24px 2px 5px; }
        QToolButton#translationSummary { background: #e5e5e5; color: #393939; border: none; border-radius: 7px; padding: 3px 8px; }
        QLabel#translationEngineLabel { color: #161616; font-weight: 600; }
        QToolButton#translationSummary:hover { background: #e2e2e2; }
    """
    for literal,key in (("#f5f5f5","page"),("#232323","ink"),("#565656","ink"),("#e1e1e1","track"),
                        ("#dcdcdc","line"),("#252525","ink"),("#e6a57c","active"),("#392e10","ink"),
                        ("#df9669","track"),("#333","ink"),("#e5e5e5","track"),("#393939","ink"),
                        ("#161616","ink"),("#e2e2e2","active"),("white","card")):
        sheet=sheet.replace(literal,c[key])
    selector="QFrame#translationLanguages QComboBox"
    sheet+=dropdown_style(selector,c)
    sheet+=f"{selector}:focus {{border-color:{c['accent']};}}"
    body.setStyleSheet(sheet)
