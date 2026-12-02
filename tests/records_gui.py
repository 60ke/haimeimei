"""Wayland UI smoke test, using isolated storage and Qt events scoped to the test window."""
import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from records import RecordStore,RecordsPage
from PyQt6.QtCore import QPoint,Qt,QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QPushButton,QCheckBox,QDialogButtonBox,QSpinBox
app=QApplication([])
def click(button):
    QTest.mouseClick(button,Qt.MouseButton.LeftButton)
def action(page,title):
    click(next(b for b in page.findChildren(QPushButton) if b.text()==title))
with tempfile.TemporaryDirectory() as tmp:
    store=RecordStore(tmp)
    assert store.max_entries()==1000
    store.set_enabled({'screenshot-recognition':True})
    store.add('cat','猫')
    store.add('','scanned',kind='ocr')
    page=RecordsPage(store)
    page.resize(800,380);page.show();QTest.qWait(100)
    page.query.setText('cat');QTest.qWait(30)
    assert page.table.rowCount()==1,(page.query.text(),page.table.rowCount(),store.rows())
    index=page.table.model().index(0,1)
    QTest.mouseClick(page.table.viewport(),Qt.MouseButton.LeftButton,pos=page.table.visualRect(index).center())
    action(page,'加入生词本')
    words=RecordsPage(store,True);words.resize(800,380);words.show();QTest.qWait(80)
    assert words.table.item(0,2).text()=='猫'
    def disable_history():
        dlg=app.activeModalWidget()
        dlg.findChild(QSpinBox).setValue(2)
        flag=next(w for w in dlg.findChildren(QCheckBox) if '输入翻译' in w.text())
        QTest.mouseClick(flag,Qt.MouseButton.LeftButton,pos=QPoint(8,flag.height()//2))
        click(dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save))
    QTimer.singleShot(100,disable_history);action(page,'记录设置')
    store.add('dog','狗')
    assert len(store.rows())==2
    assert store.max_entries()==2 and store.rows(kind='translation')[0][2]=='cat'
    store.add('one','一','selection-translation')
    store.add('two','二','image-translation')
    assert [r[2] for r in store.rows()]==['two','one'] and store.rows(vocabulary=True)
    store.add('ignored','x','screenshot')
    assert len(store.rows())==2 and not store.rows(kind='screenshot')
    page.query.clear()
    page.kind.setCurrentIndex(page.kind.findData('image-translation'))
    assert page.table.rowCount()==1 and page.table.item(0,2).text()=='二'
    words.table.selectRow(0);action(words,'删除所选')
    assert not RecordStore(tmp).rows(vocabulary=True)
    print('PASS search, store selected vocabulary, reload, disable history, delete saved word')
with tempfile.TemporaryDirectory() as tmp:
    store=RecordStore(tmp)
    with store.connection() as db:
        db.execute("INSERT INTO entries(vocabulary,kind,source,result) VALUES(0,'ocr','old input','old result')")
        db.execute("INSERT INTO options VALUES('ocr',1)")
    migrated=RecordStore(tmp)
    assert migrated.enabled()['screenshot-recognition'] and migrated.rows(kind='ocr')[0][1]=='screenshot-recognition'
    with migrated.connection() as db:
        db.executemany("INSERT INTO entries(vocabulary,kind,source,result) VALUES(0,'input-translation',?,'result')",((str(i),) for i in range(1005)))
    migrated.add('newest','translated','input-translation')
    assert len(migrated.rows())==1000 and migrated.rows()[0][2]=='newest'
    print('PASS original history flags, migration, UI type filters, 1000 default, 2-entry custom retention, vocabulary exemption')
