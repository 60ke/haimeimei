import sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtGui import QImage,QColor
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from records import RecordStore,RecordsPage
from backup_tools import Backups
app=QApplication([])
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    store=RecordStore(root/'data')
    image=QImage(41,25,QImage.Format.Format_RGB32)
    image.fill(QColor('#4e9822'))
    store.add_image(image,'screenshot')
    assert not store.rows()
    store.set_enabled({'screenshot':True,'pin':True},1)
    store.add_image(image,'screenshot')
    old=store.rows()[0][0]
    store.add_image(image,'pin')
    assert not store.image(old)
    page=RecordsPage(store)
    page.show();QTest.qWait(80)
    QTest.mouseClick(page.table.viewport(),Qt.MouseButton.LeftButton,pos=page.table.visualRect(page.table.model().index(0,0)).center())
    assert page.preview.isVisible() and page.preview.pixmap().toImage().pixelColor(0,0)==QColor('#4e9822')
    saved=root/'saved.zip'
    b=Backups(root/'config',root/'data')
    b.create(saved,['history'])
    page.delete()
    assert not store.rows()
    b.restore(saved,['history'])
    assert QImage.fromData(store.image(store.rows()[0][0])).size()==image.size()
    print('PASS image history permissions, retention, GUI thumbnail, deletion and restored PNG')
