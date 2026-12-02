"""Direct Qt interaction checks with a disposable settings directory."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
import json
from PyQt6.QtCore import Qt, QTimer, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton, QSlider, QSpinBox, QCheckBox, QComboBox, QLineEdit, QDialogButtonBox, QFileDialog, QMessageBox
from settings_ui import SettingsWindow
import translate

def click(widget):
    QTest.mouseClick(widget,Qt.MouseButton.LeftButton,pos=widget.rect().center())
    QApplication.processEvents()

def main():
    app=QApplication(sys.argv)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        w=SettingsWindow(directory=path);w.show();QTest.qWait(120)
        def page(name,group=""):
            item=w.pages[group,name]
            w.tree.scrollToItem(item)
            app.processEvents()
            click_at=w.tree.visualItemRect(item).center()
            QTest.mouseClick(w.tree.viewport(),Qt.MouseButton.LeftButton,pos=click_at)
            app.processEvents()
            assert w.stack.currentIndex()==item.data(0,Qt.ItemDataRole.UserRole)
        def button(name):
            return next(b for b in w.findChildren(QPushButton) if b.text()==name and b.isVisible())
        page("截图","功能设置")
        QTest.mouseClick(w.save_captures,Qt.MouseButton.LeftButton,pos=QPoint(8,w.save_captures.height()//2));app.processEvents()
        assert w.preferences()["save_captures"] is True
        def choose(widget,index):
            from PyQt6.QtGui import QKeyEvent
            from PyQt6.QtCore import QEvent
            for _ in range(widget.count()):
                if widget.currentIndex()==index:break
                direction=Qt.Key.Key_Down if widget.currentIndex()<index else Qt.Key.Key_Up
                event=QKeyEvent(QEvent.Type.KeyPress,direction,Qt.KeyboardModifier.NoModifier)
                QApplication.sendEvent(widget,event)
            assert widget.currentIndex()==index
        page("常规设置")
        assert (w.width(),w.height())==(900,650)
        assert w.tree.geometry().getRect()==(0,0,212,650)
        assert w.stack.geometry().getRect()==(213,0,687,650)
        def named_combo(name):
            return next(widget for widget in w.findChildren(QComboBox) if widget.accessibleName()==name and widget.isVisible())
        click(button("深色"))
        assert app.palette().color(app.palette().ColorRole.Window).name()=="#292a2d"
        click(button("更大"));assert app.font().pointSizeF()>app.replica_default_font.pointSizeF()
        choose(named_combo("应用字体"),1);assert app.font().family()==named_combo("应用字体").currentData()
        click(next(b for b in w.findChildren(QPushButton) if b.accessibleName()=="应用主题 · 自动"))
        login=next(flag for flag in w.findChildren(QCheckBox) if flag.text()=="开机自启动")
        def check_login():
            QTest.mouseClick(login,Qt.MouseButton.LeftButton,pos=QPoint(8,login.height()//2));app.processEvents()
        check_login()
        from general_settings import login_file,tray_click
        from unittest.mock import Mock
        assert "--background" in login_file(path/"xdg").read_text()
        check_login();assert not login_file(path/"xdg").exists()
        choose(named_combo("单击托盘图标时"),1);fake=Mock();tray_click(fake,w.preferences());fake.present.assert_called_once()
        page("截图","功能设置")
        crosshair=w.findChild(QCheckBox,"screenshot.crosshair")
        assert not crosshair.isChecked()
        QTest.mouseClick(crosshair,Qt.MouseButton.LeftButton,pos=QPoint(8,crosshair.height()//2))
        formats=next(b for b in w.findChildren(QComboBox) if b.accessibleName()=="颜色格式")
        choose(formats,1)
        size=next(b for b in w.findChildren(QSlider) if b.accessibleName()=="阴影大小")
        size.triggerAction(QSlider.SliderAction.SliderSingleStepAdd)
        assert w.preferences()["screenshot"]=={"crosshair":True,"colorFormat":"rgb"}
        assert w.preferences()["screenshotEffects"]["shadowSize"]==17
        page("翻译","功能设置");choose(w.target,1)
        assert w.preferences()["target"]=="zh-CN"
        page("翻译","服务设置");choose(w.engine,1)
        assert w.preferences()["engine"]=="online"
        page("识别","功能设置")
        for index in range(3):
            choose(w.ocr_language,index)
            click(w.ocr_button)
            for _ in range(120):
                QTest.qWait(25)
                if w.ocr_button.isEnabled():break
            assert w.ocr_status.text().startswith("测试通过"),w.ocr_status.text()
        page("语音输入","功能设置")
        combos={x.accessibleName():x for x in w.findChildren(QComboBox) if x.isVisible()}
        choose(combos["识别语言"],1);choose(combos["粘贴上屏"],1)
        for edit in w.findChildren(QLineEdit):
            if edit.isVisible() and edit.accessibleName() in ("服务地址","模型名称","API 密钥"):
                from PyQt6.QtWidgets import QScrollArea
                w.stack.currentWidget().findChild(QScrollArea).ensureWidgetVisible(edit)
                edit.setFocus();app.processEvents()
                edit.setText({"服务地址":"http://localhost:37001/v1","模型名称":"synthetic","API 密钥":"test-only"}[edit.accessibleName()])
                from PyQt6.QtCore import QEvent
                from PyQt6.QtGui import QKeyEvent
                app.sendEvent(edit,QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Return,Qt.KeyboardModifier.NoModifier));app.processEvents()
        for toggle in w.findChildren(QCheckBox):
            if toggle.isVisible():QTest.mouseClick(toggle,Qt.MouseButton.LeftButton,pos=QPoint(8,toggle.height()//2))
        saved=w.preferences()
        assert saved["voice_language"]=="zh" and saved["voice_output"]=="copy"
        assert saved["voice_model"]=="synthetic" and saved["voice_polish"] and saved["voice_translate"]
        page("术语库","功能设置")
        def fill_term():
            dialog=app.activeModalWidget()
            source,target=dialog.findChildren(QLineEdit)
            source.setText("Replica");target.setText("复刻")
            click(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
        QTimer.singleShot(80,fill_term);click(button("添加术语"))
        assert w.terms.item(0,1).text()=="复刻"
        csvfile=str(path/"export.csv")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(csvfile,"")):click(button("导出 CSV"))
        assert "Replica,复刻" in Path(csvfile).read_text()
        Path(csvfile).write_text("原词,译词\nCat,猫\n")
        with patch.object(QFileDialog,"getOpenFileName",return_value=(csvfile,"")):click(button("导入 CSV"))
        with patch.object(translate,"CONFIG",path):
            assert translate.translate("Cat")=="猫"
        page("导入导出","更多设置")
        archive=str(path/"backup.mgbak")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(archive,"")):click(button("导出到文件"))
        assert Path(archive).is_file()
        w.setting("engine","local")
        with patch.object(QFileDialog,"getOpenFileName",return_value=(archive,"")),patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            click(button("导入文件"))
        assert w.preferences()["engine"]=="online" and w.engine.currentData()=="online"
        click(button("立即备份"));assert len(w.backups.snapshots())==1
        def restore_snapshot():
            popup=app.activeModalWidget()
            restore=next(b for b in popup.findChildren(QPushButton) if b.text()=="恢复所选备份")
            with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):click(restore)
        QTimer.singleShot(100,restore_snapshot);click(button("浏览备份"))
        page("权限","更多设置");click(button("重新检查"));assert "设置目录可写　是" in w.status.text()
        page("关于")
        QTimer.singleShot(80,lambda: app.activeModalWidget().accept());click(button("开源库与致谢"))
        w.close()
    print("PASS settings navigation, capture and language settings, glossary edit, CSV, translation, configuration archives, permissions, license")

if __name__=="__main__":main()
