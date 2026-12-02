"""RecordStore.add(source, result, kind='translation', vocabulary=False) persists a result.
RecordsPage(store, vocabulary=False) embeds in Settings; RecordsDialog wraps it for standalone use.
Use a new RecordStore in each worker process; methods use short, scoped transactions.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QHBoxLayout, QHeaderView, QLabel, QSpinBox, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

KINDS = {
    'input-translation':'输入翻译', 'selection-translation':'划词翻译',
    'screenshot-translation':'截图翻译', 'image-translation':'原图翻译',
    'screenshot-recognition':'截图识别', 'screenshot':'截图', 'pin':'贴图', 'voice':'语音输入',
}
ALIASES = {'translation':'input-translation', 'ocr':'screenshot-recognition'}
DEFAULTS = {key:key not in ('screenshot-recognition','screenshot','pin') for key in KINDS}
DEFAULT_LIMIT = 1000


class RecordStore:
    def __init__(self, directory=None):
        folder = Path(directory or Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))/'manggo-replica')
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = folder/'records.sqlite3'
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS entries (
                    id INTEGER PRIMARY KEY, vocabulary INTEGER NOT NULL,
                    kind TEXT NOT NULL, source TEXT NOT NULL, result TEXT NOT NULL,
                    time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS images (entry_id INTEGER PRIMARY KEY, png BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS original_history_meta(entry_id INTEGER PRIMARY KEY,original_id TEXT NOT NULL,
                    source_language TEXT NOT NULL,target_language TEXT NOT NULL,metadata TEXT NOT NULL,created_at INTEGER NOT NULL);
                CREATE TRIGGER IF NOT EXISTS purge_original_meta AFTER DELETE ON entries
                    BEGIN DELETE FROM original_history_meta WHERE entry_id=OLD.id; END;
                CREATE TRIGGER IF NOT EXISTS purge_image AFTER DELETE ON entries BEGIN DELETE FROM images WHERE entry_id=OLD.id; END;
                CREATE UNIQUE INDEX IF NOT EXISTS saved_words
                    ON entries(source,result) WHERE vocabulary=1;
                CREATE TABLE IF NOT EXISTS retention (id INTEGER PRIMARY KEY CHECK(id=1), maximum INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS options (kind TEXT PRIMARY KEY, enabled INTEGER NOT NULL);
            """)
            for old,new in ALIASES.items():
                db.execute('UPDATE entries SET kind=? WHERE kind=?',(new,old))
                db.execute('INSERT OR IGNORE INTO options SELECT ?,enabled FROM options WHERE kind=?',(new,old))
                db.execute('DELETE FROM options WHERE kind=?',(old,))
            self._prune(db)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=8)
        try:
            with db:
                yield db
        finally:
            db.close()

    def enabled(self):
        with self.connection() as db:
            overrides = dict(db.execute('SELECT kind, enabled FROM options'))
        return {kind: bool(overrides.get(kind, DEFAULTS[kind])) for kind in KINDS}

    def set_enabled(self, options, max_entries=None):
        with self.connection() as db:
            db.executemany('INSERT OR REPLACE INTO options VALUES (?,?)',
                           [(ALIASES.get(k,k),v) for k,v in options.items()])
            if max_entries is not None:
                if type(max_entries) is not int or max_entries<1:
                    raise ValueError('历史条数必须为正整数')
                db.execute('INSERT OR REPLACE INTO retention VALUES(1,?)',(max_entries,))
                self._prune(db)

    def _prune(self,db):
        db.execute('''DELETE FROM entries WHERE vocabulary=0 AND id<=(
            SELECT id FROM entries WHERE vocabulary=0 ORDER BY id DESC LIMIT 1 OFFSET
            COALESCE((SELECT maximum FROM retention WHERE id=1),?))''',(DEFAULT_LIMIT,))

    def max_entries(self):
        with self.connection() as db:
            row=db.execute('SELECT maximum FROM retention WHERE id=1').fetchone()
        return row[0] if row else DEFAULT_LIMIT

    def add(self, source, result, kind='input-translation', vocabulary=False):
        kind=ALIASES.get(kind,kind)
        if kind not in KINDS:
            raise ValueError('Unknown record type')
        if not (source.strip() or result.strip()):
            return
        with self.connection() as db:
            db.execute("""INSERT OR IGNORE INTO entries(vocabulary,kind,source,result)
                       SELECT ?,?,?,? WHERE ? OR COALESCE((SELECT enabled FROM options WHERE kind=?),?)""",
                       (vocabulary,kind,source,result,vocabulary,kind,DEFAULTS[kind]))
            if not vocabulary:self._prune(db)

    def add_image(self, image, kind):
        if kind not in ('screenshot','pin'):raise ValueError('无效的图像记录类别')
        if not self.enabled()[kind]:return
        from PyQt6.QtCore import QBuffer,QIODevice
        from PyQt6.QtGui import QImage
        if not isinstance(image,QImage):image=QImage(str(image))
        if image.isNull():raise ValueError('截图已失效')
        buffer=QBuffer();buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer,'PNG'):raise OSError('无法保存截图记录')
        with self.connection() as db:
            row=db.execute("""INSERT INTO entries(vocabulary,kind,source,result)
                SELECT 0,?,'',? WHERE COALESCE((SELECT enabled FROM options WHERE kind=?),0)""",
                (kind,f'{image.width()} × {image.height()}',kind))
            if row.rowcount:
                db.execute('INSERT INTO images VALUES(?,?)',(row.lastrowid,bytes(buffer.data())))
                self._prune(db)

    def image(self,ident):
        with self.connection() as db:
            row=db.execute('SELECT png FROM images WHERE entry_id=?',(ident,)).fetchone()
            return row[0] if row else None

    def rows(self, vocabulary=False, kind='', query=''):
        kind=ALIASES.get(kind,kind)
        with self.connection() as db:
            return db.execute("""SELECT id,kind,source,result,datetime(time,'localtime') FROM entries
                WHERE vocabulary=? AND (?='' OR kind=?) AND
                (instr(lower(source),lower(?))>0 OR instr(lower(result),lower(?))>0 OR ?='')
                ORDER BY id DESC""", (vocabulary,kind,kind,query,query,query)).fetchall()

    def remove(self, vocabulary, record_id=None):
        with self.connection() as db:
            db.execute('DELETE FROM entries WHERE vocabulary=? AND (? IS NULL OR id=?)',
                       (vocabulary,record_id,record_id))


class RecordsPage(QWidget):
    def __init__(self, store, vocabulary=False, parent=None):
        super().__init__(parent)
        self.store, self.vocabulary = store, vocabulary
        layout = QVBoxLayout(self)
        if not vocabulary:layout.setContentsMargins(24,18,24,16)
        bar = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.setProperty('manggoTranslateOptions',True)
        self.kind.setAccessibleName('全部记录')
        self.kind.addItem('全部记录', '')
        for key, name in KINDS.items():
            self.kind.addItem(name, key)
        if not vocabulary:
            bar.addWidget(self.kind)
        self.query = QLineEdit()
        self.query.setPlaceholderText('搜索原文或译文' if vocabulary else '搜索历史记录')
        bar.addWidget(self.query)
        def action(title, callback, target=bar):
            button = QPushButton(title)
            button.clicked.connect(callback)
            target.addWidget(button)
            return button
        if not vocabulary:
            action('记录设置', self.settings)
            self.clear_button=action('清空历史记录', self.clear)
            self.clear_button.setStyleSheet('QPushButton {color:#c34042;} QPushButton:disabled {color:#cc9696;}')
        else:
            action('在线同步',self.online_sync)
            action('删除所选', self.delete)
        layout.addLayout(bar)
        from history_cards import HistoryCards
        self.table = QTableWidget(0,4) if vocabulary else HistoryCards(self)
        self.table.setHorizontalHeaderLabels(['类型','原文','结果','时间'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        if vocabulary:self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        if not vocabulary:
            self.table.setAlternatingRowColors(False)
            self.table.verticalHeader().setVisible(False)
            from history_controls import empty_state
            self.empty,self.empty_title,self.empty_detail=empty_state();layout.addWidget(self.empty,1)
            self.record_actions=QWidget();actions=QHBoxLayout(self.record_actions);actions.setContentsMargins(0,0,0,0);actions.addStretch()
            action('加入生词本',self.save_word,actions);action('删除所选',self.delete,actions);layout.addWidget(self.record_actions)
            self.preview=QLabel();self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.preview.hide();layout.addWidget(self.preview)
            self.table.itemSelectionChanged.connect(self.preview_selected)
        if vocabulary:
            from wordbook import attach
            attach(self,layout)
        self.query.textChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def preview_selected(self):
        from PyQt6.QtGui import QPixmap
        row=self.table.currentRow()
        data=None
        if row>=0 and self.table.item(row,0):
            data=self.store.image(self.table.item(row,0).data(Qt.ItemDataRole.UserRole))
        if data:
            pixmap=QPixmap();pixmap.loadFromData(data,'PNG')
            self.preview.setPixmap(pixmap.scaled(600,160,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.preview.setVisible(bool(data))
        self.record_actions.setVisible(row>=0)

    def showEvent(self, event):
        self.refresh()
        if self.vocabulary:self.refresh_plugins()
        super().showEvent(event)

    def online_sync(self):
        from vocabulary_sync_ui import SyncDialog
        SyncDialog(self).exec()
        self.refresh()

    def refresh(self):
        rows = self.store.rows(self.vocabulary,self.kind.currentData(),self.query.text())
        self.table.setRowCount(len(rows))
        if not self.vocabulary:
            from languages import REFERENCE_TAGS
            from language_options import NAMES
            aliases={tag:code for code,tag in REFERENCE_TAGS.items()}
            def language(tag):
                code=aliases.get(tag,tag);return self.table.caption(NAMES.get(code,tag))
            with self.store.connection() as db:
                self.table.pairs={ident:language(source)+" → "+language(target) for ident,source,target in
                    db.execute("SELECT entry_id,source_language,target_language FROM original_history_meta WHERE source_language<>'' AND target_language<>''")}
            filtered=bool(self.kind.currentData() or self.query.text())
            self.empty.setVisible(not rows);self.table.setVisible(bool(rows))
            from ui_locale import render
            from PyQt6.QtWidgets import QApplication
            language=getattr(getattr(QApplication.instance(),"manggo_chrome",None),"language","zh")
            text="没有匹配的历史记录。" if filtered else "暂无历史记录。"
            self.empty_title.setText(render(text,language));self.empty_detail.setVisible(not filtered)
            if rows:self.clear_button.setEnabled(True)
            elif filtered:
                with self.store.connection() as db:
                    self.clear_button.setEnabled(bool(db.execute("SELECT EXISTS(SELECT 1 FROM entries WHERE vocabulary=0)").fetchone()[0]))
            else:self.clear_button.setEnabled(False)
            self.record_actions.setVisible(bool(rows) and self.table.currentRow()>=0)
        for i,(rid,kind,src,dst,time) in enumerate(rows):
            for j,value in enumerate([KINDS[kind],src,dst,time]):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole,rid)
                self.table.setItem(i,j,item)
            if not self.vocabulary and (rid in self.table.expanded or self.table.rowHeight(i)!=125):self.table.measure(i)

    def open_record(self,row):
        from PyQt6.QtWidgets import QPlainTextEdit
        owner=self.parentWidget()
        while owner and not all(hasattr(owner,attr) for attr in ("present","source","result","disclosure")):owner=owner.parentWidget()
        rid=self.table.item(row,0).data(Qt.ItemDataRole.UserRole)
        source=self.table.item(row,1).text();result=self.table.item(row,2).text()
        kind=next((key for key,name in KINDS.items() if name==self.table.item(row,0).text()),"input-translation")
        from PyQt6.QtCore import QProcess
        if owner and owner.worker.state()==QProcess.ProcessState.NotRunning and kind in ("input-translation","selection-translation","screenshot-translation","image-translation"):
            if getattr(owner,"additional_results",None):owner.additional_results.reset()
            owner.present(kind);owner.source.setPlainText(source);owner.result.setPlainText(result);owner.disclosure.setChecked(True)
            return
        dialog=QDialog(self);dialog.setWindowTitle(self.table.caption(KINDS[kind]));dialog.resize(570,390);layout=QVBoxLayout(dialog)
        image=self.store.image(rid)
        if image:
            from PyQt6.QtGui import QPixmap
            pm=QPixmap();pm.loadFromData(image);pic=QLabel();pic.setPixmap(pm.scaled(540,250,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));layout.addWidget(pic)
        if source or result:
            body=QPlainTextEdit("\n\n".join(x for x in (source,result) if x));body.setReadOnly(True);layout.addWidget(body)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        from ui_locale import localize_dialog
        localize_dialog(dialog);dialog.exec()

    def clear(self):
        if QMessageBox.question(self,'清空历史记录','确定清空全部历史记录？') == QMessageBox.StandardButton.Yes:
            self.store.remove(False)
            self.refresh()

    def delete(self):
        row=self.table.currentRow()
        if row>=0:
            self.store.remove(self.vocabulary,self.table.item(row,0).data(Qt.ItemDataRole.UserRole))
            self.refresh()

    def save_word(self):
        row=self.table.currentRow()
        if row>=0:
            self.store.add(self.table.item(row,1).text(),self.table.item(row,2).text(),vocabulary=True)

    def settings(self):
        from history_controls import settings_dialog
        settings_dialog(self,KINDS)


class RecordsDialog(QDialog):
    def __init__(self, store, vocabulary=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle('生词本' if vocabulary else '历史记录')
        self.resize(800,450)
        QVBoxLayout(self).addWidget(RecordsPage(store,vocabulary,self))
