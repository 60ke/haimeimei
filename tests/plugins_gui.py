"""Run with a native .mplugin archive. Uses temporary storage, never invokes plugin code."""
import sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from plugins_ui import *
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
app=QApplication([])
with tempfile.TemporaryDirectory() as tmp:
    catalog=PluginCatalog(tmp)
    page=PluginsPage(catalog);page.resize(740,410);page.show();QTest.qWait(100)
    def click(label):
        button=next(b for b in page.findChildren(QPushButton) if b.text()==label)
        QTest.mouseClick(button,Qt.MouseButton.LeftButton)
    with patch.object(QFileDialog,'getOpenFileName',return_value=(sys.argv[1],'')):
        click('安装插件')
    assert len(catalog.list())==1
    click('重新加载')
    row=page.tree.topLevelItem(0)
    assert row.text(0)==catalog.list()[0]['name']
    assert row.childCount()==len(catalog.list()[0]['services'])
    page.tree.setCurrentItem(row)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
        click('卸载')
    assert page.tree.topLevelItemCount()==0 and not PluginCatalog(tmp).list()
    print('PASS install, enumerate services, reload, uninstall via Wayland controls')
