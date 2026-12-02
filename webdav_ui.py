"""WebDAV settings and backup actions for the import/export tab."""
import json
from pathlib import Path
from PyQt6.QtCore import QObject,QThread,pyqtSignal
from PyQt6.QtWidgets import QDialog,QDialogButtonBox,QFormLayout,QInputDialog,QLineEdit,QMessageBox
from backup_tools import atomic_write
from webdav_backup import WebDAV

class Job(QThread):
    finished_value=pyqtSignal(object)
    failed=pyqtSignal(str)
    def __init__(self,task):
        super().__init__();self.task=task
    def run(self):
        try:self.finished_value.emit(self.task())
        except Exception as exc:self.failed.emit(str(exc))

_jobs=set()

class WebDAVControls(QObject):
    def __init__(self,settings,layout):
        super().__init__(settings)
        self.settings=settings;self.job=None
        for label,handler in [("配置 WebDAV",self.configure),("测试连接",self.test),
            ("上传备份",self.upload),("浏览远端备份",self.browse)]:
            from PyQt6.QtWidgets import QPushButton
            btn=QPushButton(label);btn.clicked.connect(handler)
            layout.addWidget(btn)

    @property
    def path(self):return self.settings.directory/"webdav.json"
    def config(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}
    def configure(self):
        dlg=QDialog(self.settings);dlg.setWindowTitle("WebDAV 配置")
        form=QFormLayout(dlg);config=self.config();fields={}
        for key,label in [("url","目录地址"),("username","用户名"),("password","密码")]:
            fields[key]=QLineEdit(config.get(key,""));fields[key].setAccessibleName(label)
            if key=="password":fields[key].setEchoMode(QLineEdit.EchoMode.Password)
            form.addRow(label,fields[key])
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        def save():
            values={k:f.text() for k,f in fields.items()}
            try:
                WebDAV(**values)
                atomic_write(self.path,json.dumps(values).encode())
            except (ValueError,OSError) as exc:QMessageBox.warning(dlg,"配置失败",str(exc));return
            dlg.accept()
        buttons.accepted.connect(save);buttons.rejected.connect(dlg.reject);form.addRow(buttons);dlg.exec()

    def perform(self,operation,callback):
        if self.job and self.job.isRunning():
            self.settings.archive_status.setText("WebDAV 操作进行中");return
        config=self.config()
        if not config.get("url"):
            self.settings.archive_status.setText("请先配置 WebDAV 目录地址");return
        job=Job(lambda:operation(WebDAV(**config)));self.job=job
        _jobs.add(job)
        job.finished.connect(lambda:_jobs.discard(job))
        job.finished_value.connect(callback)
        job.failed.connect(self.settings.archive_status.setText)
        self.settings.archive_status.setText("正在连接 WebDAV…");job.start()

    def test(self):
        self.perform(lambda client:len(client.list()),lambda count:self.settings.archive_status.setText(f"连接成功 · {count} 个备份"))

    def upload(self):
        sections=self.settings.selected_sections()
        def transfer(client):
            path=self.settings.backups.snapshot(sections)
            client.upload(path)
            return path.name
        self.perform(transfer,lambda name:self.settings.archive_status.setText("已上传　"+name))

    def browse(self):
        def select(names):
            if not names:
                self.settings.archive_status.setText("远端目录中没有备份");return
            name,ok=QInputDialog.getItem(self.settings,"远端备份","选择要恢复的备份",names,0,False)
            if not ok:return
            def restore(path):
                try:self.settings.confirm_restore(path)
                finally:path.unlink(missing_ok=True)
            self.perform(lambda client:client.download(name,self.settings.backups.directory),restore)
        self.perform(lambda client:client.list(),select)
