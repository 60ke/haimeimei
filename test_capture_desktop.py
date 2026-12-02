"""One live desktop capture against a marked synthetic image; temp screenshots are deleted."""
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage,QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QLabel
from capture_tools import ScrollSession, ScrollMosaic

def verify():
    app=QApplication([])
    fixture=QLabel()
    fixture.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    fixture.setWindowTitle("Manggo Replica scroll verification")
    fixture.setFixedSize(240,220)
    # Rich rows make overlap unambiguous on an actual captured screen.
    document=Image.frombytes('RGB',(820,800),os.urandom(820*800*3))
    marker=(221,17,189)
    def render(y, x=0):
        viewport=Image.new('RGB',(240,220),marker)
        viewport.paste(document.crop((x,y,x+240,y+200)),(0,20))
        image=QImage(viewport.tobytes(),240,220,720,QImage.Format.Format_RGB888).copy()
        fixture.setPixmap(QPixmap.fromImage(image))
        QTest.qWait(300)
    render(0)
    fixture.show()
    QTest.qWait(400)
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        file=folder/'screen.png'
        subprocess.run(['spectacle','-b','-n','-f','-o',str(file)],check=True,timeout=20)
        with Image.open(file) as screen:
            rgb=screen.convert('RGB')
            width=rgb.width
            pixels=rgb.tobytes()
            index=pixels.rfind(bytes(marker)*240)
            assert index>=0 and index%3==0,'Synthetic fixture missing from capture'
            start=index//3
            x,y=start%width,start//width+1
            box=(x+20,y+10,x+220,y+180)
            initial=rgb.crop(box)
        assert initial.tobytes()==document.crop((20,10,220,180)).tobytes()
        session=ScrollSession(folder,box,initial)
        session.timer.stop()
        for offset in (90,173,290):
            render(offset)
            session.sample()
            session.process.wait(timeout=20)
            session.sample()
            assert session.result.height==offset+170,session.status.text()
        assert session.result.tobytes()==document.crop((20,10,220,470)).tobytes()
        # Reverse into an earlier viewport: size must not grow again.
        render(173)
        session.sample()
        session.process.wait(timeout=20)
        session.sample()
        assert session.result.tobytes()==document.crop((20,10,220,470)).tobytes()
        # Start a horizontal pass in the middle and extend in both directions.
        render(0,310)
        session.mosaic=ScrollMosaic(document.crop((330,10,530,180)))
        for position in (240,165,240,310,395):
            render(0,position)
            session.sample()
            session.process.wait(timeout=20)
            session.sample()
        assert session.result.tobytes()==document.crop((185,10,615,180)).tobytes(),session.status.text()
        session.accept()
    fixture.close()
    print('PASS real Spectacle frames, single screen region, signed vertical/horizontal shifts and reverse scrolling, both images match source pixel-for-pixel')

if __name__=='__main__':verify()
