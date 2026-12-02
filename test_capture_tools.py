#!/usr/bin/python3
"""Exercise actual Wayland editor actions using a synthetic image."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QPushButton,QToolButton

from capture_tools import CaptureEditor,RegionPicker,append_frame

class CaptureChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_controls(self):
        image=QImage(420,280,QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.white)
        p=QPainter(image)
        for x in range(0,420,3):
            p.setPen(QColor(x%255,80,200))
            p.drawLine(x,0,x,280)
        p.end()
        editor=CaptureEditor(image)
        editor.show()
        QTest.qWait(150)
        canvas=editor.canvas
        def click(label,cls):
            b=editor.buttons[label]
            QTest.mouseClick(b,Qt.MouseButton.LeftButton)
        def draw(tool):
            click(tool,QToolButton)
            QTest.mousePress(canvas,Qt.MouseButton.LeftButton,pos=QPoint(24,40))
            QTest.mouseMove(canvas,QPoint(120,75))
            QTest.mouseRelease(canvas,Qt.MouseButton.LeftButton,pos=QPoint(150,100))
        for tool in ['矩形','椭圆','线条','箭头','画笔','高亮','数字标注','马赛克','文字']:
            before=canvas.image.copy()
            with patch('capture_tools.QInputDialog.getText',return_value=('文字测试', True)):
                draw(tool)
            self.assertNotEqual(before,canvas.image,tool)
            after=canvas.image.copy()
            click('撤销',QPushButton)
            self.assertEqual(before,canvas.image)
            click('重做',QPushButton)
            self.assertEqual(after,canvas.image)
            click('撤销',QPushButton)
        draw('选区')
        self.assertEqual(canvas.output().width(),126)
        draw('裁剪')
        self.assertEqual(canvas.image.width(),126)
        click('贴图',QPushButton)
        self.assertTrue(editor.pins[0].isVisible())
        editor.pins[0].close()
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/'out.png')
            with patch('capture_tools.QFileDialog.getSaveFileName',return_value=(path,'PNG')):
                click('保存图片',QPushButton)
            self.assertEqual(QImage(path).size(),canvas.image.size())
        click('关闭',QPushButton)
        self.assertFalse(editor.isVisible())

    def test_stitch_and_picker(self):
        rgb=Image.frombytes('RGB',(170,900),os.urandom(170*900*3))
        result=rgb.crop((0,0,170,400))
        for offset in (150,365,500):
            result=append_frame(result,rgb.crop((0,offset,170,offset+400)))
        self.assertEqual(rgb.tobytes(),result.tobytes())
        self.assertIs(result,append_frame(result,rgb.crop((0,500,170,900))))
        im=QImage(400,300,QImage.Format.Format_RGB32)
        im.fill(Qt.GlobalColor.white)
        picker=RegionPicker(im)
        picker.setFixedSize(200,150)
        picker.show()
        QTest.mousePress(picker,Qt.MouseButton.LeftButton,pos=QPoint(20,20))
        QTest.mouseRelease(picker,Qt.MouseButton.LeftButton,pos=QPoint(49,59))
        self.assertEqual(picker.pixel_box(),(40,40,100,120))
        picker.close()

if __name__=='__main__':unittest.main()
