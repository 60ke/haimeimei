"""Edit the language list shared by the translation UI and language detection."""
from PyQt6.QtCore import Qt,QSignalBlocker
from PyQt6.QtWidgets import QAbstractItemView,QComboBox,QDialog,QDialogButtonBox,QHBoxLayout,QHeaderView,QLabel,QLineEdit,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout
from languages import DEFAULT_CODES,ENGLISH,LANGUAGES,REFERENCE_TAGS

NAMES={code:label for label,code in LANGUAGES if code!="auto"}

def caption(code,lang):
    if lang=="zh":return NAMES[code]
    if lang=="en":return ENGLISH[code]
    from ui_locale import CAPTIONS
    return CAPTIONS.get(lang,{}).get(NAMES[code],ENGLISH[code])

def enabled_codes(cfg):
    codes=cfg.get("enabled_languages")
    if not isinstance(codes,list):
        codes=list(DEFAULT_CODES)
        for key in ("source","target","secondary_target"):
            if cfg.get(key) in NAMES:codes.append(cfg[key])
    return list(dict.fromkeys(code for code in codes if isinstance(code,str) and code in NAMES)) or list(DEFAULT_CODES)

def populate_box(box,cfg):
    current=box.currentData()
    with QSignalBlocker(box):
        box.setProperty("manggoTranslateOptions",True)
        box.clear();box.addItem("自动","auto")
        for code in enabled_codes(cfg):box.addItem(NAMES[code],code)
        box.setCurrentIndex(max(0,box.findData(current)))

class LanguageTable(QTableWidget):
    def __init__(self,lang):
        super().__init__(0,2);self.lang=lang
        from ui_locale import render
        self.setHorizontalHeaderLabels([render("语言",lang),render("语言代码",lang)])
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().hide();self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    def populate(self,codes):
        self.setRowCount(len(codes))
        for row,code in enumerate(codes):
            name=QTableWidgetItem(caption(code,self.lang));name.setData(Qt.ItemDataRole.UserRole,code);self.setItem(row,0,name)
            self.setItem(row,1,QTableWidgetItem(REFERENCE_TAGS[code]))

class AddLanguages(QDialog):
    def __init__(self,codes,lang,parent):
        super().__init__(parent)
        from ui_locale import render
        self.setWindowTitle(render("添加语言",lang));self.resize(490,460)
        self.available=sorted((code for code in NAMES if code not in codes),key=lambda code:caption(code,lang).casefold())
        layout=QVBoxLayout(self)
        self.search=QLineEdit();self.search.setPlaceholderText(render("搜索语言",lang));layout.addWidget(self.search)
        self.table=LanguageTable(lang);self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);layout.addWidget(self.table)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.add_button=self.buttons.addButton(render("添加",lang),QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.accept);self.buttons.rejected.connect(self.reject);layout.addWidget(self.buttons)
        def filter_rows(text):
            words=text.casefold().split()
            def matches(code):
                query=" ".join((code,REFERENCE_TAGS[code],NAMES[code],ENGLISH[code],caption(code,lang))).casefold()
                return all(word in query for word in words)
            self.table.populate([code for code in self.available if matches(code)])
            if self.table.rowCount():self.table.selectRow(0)
            self.add_button.setEnabled(bool(self.table.selectedItems()))
        self.search.textChanged.connect(filter_rows)
        self.table.itemSelectionChanged.connect(lambda:self.add_button.setEnabled(bool(self.table.selectedItems())))
        self.table.doubleClicked.connect(lambda *_:self.accept());filter_rows("")
        from ui_locale import localize_dialog
        localize_dialog(self)
    def selected(self):
        rows=sorted(index.row() for index in self.table.selectionModel().selectedRows())
        return [self.table.item(row,0).data(Qt.ItemDataRole.UserRole) for row in rows]

class LanguageDialog(QDialog):
    def __init__(self,cfg,parent):
        from ui_locale import current_language,render
        super().__init__(parent);self.lang=current_language(cfg)
        self.setWindowTitle(render("启用的语言",self.lang));self.resize(510,490)
        self.codes=enabled_codes(cfg);layout=QVBoxLayout(self)
        self.table=LanguageTable(self.lang);layout.addWidget(self.table)
        row=QHBoxLayout();layout.addLayout(row)
        self.add_button=QPushButton(render("添加语言",self.lang));self.add_button.clicked.connect(self.add);row.addWidget(self.add_button)
        self.remove_button=QPushButton(render("移除",self.lang));self.remove_button.clicked.connect(self.remove);row.addWidget(self.remove_button)
        row.addStretch()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.refresh(0)
        from ui_locale import localize_dialog
        localize_dialog(self)
    def refresh(self,selected):
        self.table.populate(self.codes);self.table.selectRow(max(0,min(len(self.codes)-1,selected)))
        self.add_button.setEnabled(len(self.codes)<len(NAMES));self.remove_button.setEnabled(len(self.codes)>1)
    def add(self):
        dialog=AddLanguages(self.codes,self.lang,self)
        if dialog.exec():
            self.codes.extend(code for code in dialog.selected() if code not in self.codes)
            self.refresh(len(self.codes)-1)
    def remove(self):
        row=self.table.currentRow()
        if len(self.codes)>1 and row>=0:self.codes.pop(row);self.refresh(row)

def edit_languages(settings):
    dialog=LanguageDialog(settings.preferences(),settings)
    if not dialog.exec():return
    settings.setting("enabled_languages",dialog.codes)
    cfg=settings.preferences()
    for key in ('target','secondary_target'):
        if cfg.get(key) and cfg[key]!='auto' and cfg[key] not in dialog.codes:settings.setting(key,'auto')
    cfg=settings.preferences()
    for box in settings.findChildren(QComboBox):
        if box.accessibleName() in ('默认目标语言','备用目标语言'):populate_box(box,cfg)
    owner=settings.parentWidget()
    if owner and hasattr(owner,'languages'):
        for box in owner.languages:populate_box(box,cfg)
    from ui_locale import install_language
    from PyQt6.QtWidgets import QApplication
    install_language(QApplication.instance(),cfg)
