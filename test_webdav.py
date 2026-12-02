"""Use a synthetic local DAV fixture and an isolated GUI settings directory."""
import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
from unittest.mock import patch
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import QApplication,QPushButton,QLineEdit,QDialogButtonBox,QInputDialog,QMessageBox
from PyQt6.QtTest import QTest
from settings_ui import SettingsWindow
from webdav_backup import WebDAV

files={}
class Server(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def authorized(self):
        if self.headers.get("Authorization")!="Basic "+base64.b64encode(b"user:test-password").decode():
            self.send_error(401);return False
        return True
    def do_PROPFIND(self):
        if not self.authorized():return
        entries=''.join('<d:response><d:href>/dir/'+k+'</d:href></d:response>' for k in files)
        self.send_response(207);self.end_headers()
        self.wfile.write(('<d:multistatus xmlns:d="DAV:">'+entries+'<d:response><d:href>https://evil.invalid/x.mgbak</d:href></d:response></d:multistatus>').encode())
    def do_PUT(self):
        if not self.authorized():return
        name=self.path.removeprefix("/dir/")
        assert self.headers["If-None-Match"]=="*"
        files[name]=self.rfile.read(int(self.headers['Content-Length']));self.send_response(201);self.end_headers()
    def do_GET(self):
        if not self.authorized():return
        self.send_response(200);self.end_headers();self.wfile.write(files[self.path.removeprefix("/dir/")])

def main():
    server=ThreadingHTTPServer(("127.0.0.1",0),Server);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    app=QApplication([])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);w=SettingsWindow(directory=path);w.show();w.select_page("导入导出");QTest.qWait(100)
            def click(label,container=w):
                b=next(b for b in container.findChildren(QPushButton) if b.isVisible() and b.text()==label)
                QTest.mouseClick(b,Qt.MouseButton.LeftButton,pos=b.rect().center())
            def wait(text):
                for _ in range(120):
                    if text in w.archive_status.text():return
                    QTest.qWait(30)
                raise AssertionError((text,w.archive_status.text()))
            url=f'http://127.0.0.1:{server.server_port}/dir'
            def configure():
                dlg=app.activeModalWidget()
                for edit in dlg.findChildren(QLineEdit):
                    edit.setText({"目录地址":url,"用户名":"user","密码":"test-password"}[edit.accessibleName()])
                box=dlg.findChild(QDialogButtonBox);box.button(QDialogButtonBox.StandardButton.Save).click()
            QTimer.singleShot(60,configure);click("配置 WebDAV")
            assert path.joinpath("webdav.json").stat().st_mode&0o077==0
            click("测试连接");wait("连接成功 · 0")
            w.setting("target","en");click("上传备份");wait("已上传");assert len(files)==1
            w.setting("target","zh-CN")
            with patch.object(QInputDialog,"getItem",return_value=(next(iter(files)),True)),patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
                click("浏览远端备份");wait("已恢复")
            assert w.preferences()["target"]=="en"
            assert len(WebDAV(url,"user","test-password").list())==1
            secret=json.loads(w.webdav.path.read_text());secret["password"]="invalid";w.webdav.path.write_text(json.dumps(secret))
            click("测试连接");wait("401")
            w.close()
    finally:server.shutdown();server.server_close()
    print("PASS loopback DAV configuration, credential mode, list, upload, GUI restore, foreign href filter and visible 401")
if __name__=="__main__":main()
