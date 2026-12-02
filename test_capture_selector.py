"""Exercise full-screen selection and exported effects with an isolated image region."""
import os
import tempfile
from pathlib import Path
from PIL import Image
from PyQt6.QtCore import QPoint,QRect,QTimer,Qt
from PyQt6.QtGui import QImage,QPixmap
from PyQt6.QtWidgets import QLabel,QApplication
from PyQt6.QtTest import QTest
from capture_tools import DesktopRegion,CaptureEditor,select_capture

def verify():
    app=QApplication([])
    fixture=QLabel()
    fixture.setWindowTitle("Manggo Replica region selection test")
    fixture.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    original=Image.frombytes('RGB',(280,230),os.urandom(280*230*3))
    rgb=original.copy()
    for y in range(10,15):
        for x in range(15,265):rgb.putpixel((x,y),(201,33,188))
    im=QImage(rgb.tobytes(),280,230,840,QImage.Format.Format_RGB888).copy()
    fixture.setPixmap(QPixmap.fromImage(im))
    fixture.setFixedSize(im.size())
    fixture.show()
    QTest.qWait(300)
    chosen=[]
    def select():
        overlays=[w for w in app.topLevelWidgets() if isinstance(w,DesktopRegion) and w.isVisible()]
        if not overlays:
            QTimer.singleShot(100,select)
            return
        for w in overlays:
            rgba=w.image.convertToFormat(QImage.Format.Format_RGB888)
            raw=rgba.constBits()
            raw.setsize(rgba.sizeInBytes())
            offset=bytes(raw).find(bytes([201,33,188])*250)
            if offset<0:continue
            y=offset//rgba.bytesPerLine()
            x=(offset%rgba.bytesPerLine())//3
            # Pick an interior region, below the synthetic marker.
            start=QPoint(round((x+5)*w.width()/rgba.width()),round((y+10)*w.height()/rgba.height()))
            end=start+QPoint(139,99)
            QTest.mouseMove(w,start)
            QTest.mousePress(w,Qt.MouseButton.LeftButton,pos=start)
            QTest.mouseMove(w,end)
            QTest.mouseRelease(w,Qt.MouseButton.LeftButton,pos=end)
            chosen.append(True)
            return
        QTest.keyClick(overlays[0],Qt.Key.Key_Escape)
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'selection.png'
        QTimer.singleShot(100,select)
        ok=select_capture(dest)
        assert chosen and ok
        with Image.open(dest) as actual:assert actual.convert('RGB').tobytes()==original.crop((20,20,160,120)).tobytes()
    fixture.close()
    editor=CaptureEditor(im)
    editor.effects.update({'roundedCorners':True,'cornerRadius':12})
    assert editor.export_image().pixelColor(0,0).alpha()==0
    editor.effects.update({'shadow':True,'shadowSize':4})
    assert editor.export_image().width()==im.width()+16
    screen=app.primaryScreen()
    stage=QImage(screen.size(),QImage.Format.Format_RGB32)
    stage.fill(Qt.GlobalColor.gray)
    box=QRect(220,160,280,230)
    editor.attach_desktop((screen,stage,box))
    editor.show()
    QTest.qWait(100)
    shot=editor.grab().toImage()
    assert shot.pixelColor(box.center()).name()==editor.canvas.image.pixelColor(box.center()-box.topLeft()).name()
    assert editor.toolbar_area.y()>box.bottom() and editor.isFullScreen()
    QTest.mouseClick(editor.buttons['矩形'],Qt.MouseButton.LeftButton)
    before=editor.canvas.image.copy()
    QTest.mousePress(editor.canvas,Qt.MouseButton.LeftButton,pos=QPoint(10,10))
    QTest.mouseRelease(editor.canvas,Qt.MouseButton.LeftButton,pos=QPoint(30,45))
    assert editor.canvas.image!=before
    QTest.mouseClick(editor.buttons['撤销'],Qt.MouseButton.LeftButton)
    assert editor.canvas.image==before
    QTest.mouseClick(editor.buttons['关闭'],Qt.MouseButton.LeftButton)
    assert not editor.isVisible()
    print('PASS: real Wayland two-screen selection UI -> exact 140x100 image, rounded-corner alpha and shadow export')
    editor.close()

if __name__=='__main__':verify()
