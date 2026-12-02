"""Exercise capture result actions against known images; isolate clipboard tests."""
import io
import json
import os
import tempfile
from unittest.mock import patch
from pathlib import Path
from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage,QPainter,QFont
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from capture_tools import CaptureEditor
from translate import run

def click(editor,key):
    QTest.mouseClick(editor.buttons[key], Qt.MouseButton.LeftButton)

def await_job(editor):
    for _ in range(500):
        QTest.qWait(20)
        if editor.job.state().value==0:break
    assert editor.job.exitCode()==0

def verify():
    app=QApplication([])
    image=QImage(550,100,QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    painter=QPainter(image)
    painter.setFont(QFont("DejaVu Sans",32))
    painter.drawText(20,65,"Hello world")
    painter.end()
    editor=CaptureEditor(image)
    editor.show()
    QTest.qWait(100)
    ref=next(i for i in json.loads(Path(__file__).with_name('reference-settings.json').read_text()) if i['page']=='截图')
    labels=[name for role,name in ref['controls'] if role=='button']
    assert list(editor.buttons)==labels[labels.index('选区'):labels.index('关闭')+1]
    for key in ['识别文字','翻译全文','原图翻译']:
        click(editor,key)
        await_job(editor)
        if key=='识别文字':
            assert 'Hello' in editor.result_text.toPlainText()
            assert editor.canvas.show_text and editor.canvas.text_boxes
        if key=='翻译全文':assert '世界' in editor.result_text.toPlainText()
        if key=='原图翻译':
            assert editor.translated is not None
            click(editor,'原图')
            assert editor.canvas.image==editor.original
            click(editor,'译图')
            assert editor.canvas.image==editor.translated
    editor.close()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'qr.png'
        run(['ZXingWriter','QRCode','replica-controls-123',path],capture_output=True)
        editor=CaptureEditor(QImage(str(path)))
        editor.show()
        QTest.qWait(60)
        click(editor,'识别二维码和条形码')
        await_job(editor)
        assert editor.result_text.toPlainText().strip()=='replica-controls-123'
        if os.environ.get('WAYLAND_DISPLAY')=='capture-verification':
            click(editor,'复制图片')
            content=run(['wl-paste','--type','image/png'],capture_output=True,timeout=5)
            with Image.open(io.BytesIO(content.stdout)) as before,Image.open(path) as after:
                assert before.convert('RGB').tobytes()==after.convert('RGB').tobytes()
            editor.options["imageExport"]={"asFile":True,"closeAfter":True}
            with patch('translate.DATA',Path(tmp)):
                click(editor,'复制图片')
                uri=run(['wl-paste','--type','text/uri-list'],capture_output=True,timeout=5)
                assert uri.stdout.decode().strip().startswith((Path(tmp)/'clipboard-files').as_uri())
                assert not editor.isVisible()
            print('PASS: clipboard contains exact QR image, then test image file URI and close-after-copy')
        editor.options["imageExport"]={"format":"png","filenameTemplate":"test-shot","directory":tmp,"quickSave":True,"closeAfter":True}
        editor.show()
        click(editor,'保存图片')
        assert not editor.isVisible() and (Path(tmp)/'test-shot.png').is_file()
        editor.show()
        click(editor,'保存图片')
        assert (Path(tmp)/'test-shot-1.png').is_file()
        editor.close()
    print('PASS: 26 original toolbar labels and sequence, UI OCR/text boxes, translation, overlay, original/translation switching and barcode decoding.')

if __name__=='__main__':verify()
