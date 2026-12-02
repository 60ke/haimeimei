"""Provider connections and recoverable revisions for the local vocabulary."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import (QDialog,QHBoxLayout,QInputDialog,QLabel,QMessageBox,
                             QPushButton,QVBoxLayout,QWidget)
from vocabulary_sync import PROVIDERS,connections,remember,remotes


class SyncDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('生词库在线同步')
        self.resize(680,330)
        self.layout_=QVBoxLayout(self)
        self.rows=QWidget()
        self.layout_.addWidget(self.rows)
        self.status=QLabel()
        self.status.setWordWrap(True)
        self.layout_.addWidget(self.status)
        self.job=QProcess(self)
        self.job.finished.connect(self.done_job)
        self.refresh()

    def refresh(self):
        previous=self.rows
        self.rows=QWidget()
        self.layout_.replaceWidget(previous,self.rows)
        previous.hide();previous.deleteLater()
        layout=QVBoxLayout(self.rows)
        cfg=connections()
        for key,title in PROVIDERS.items():
            row=QHBoxLayout();layout.addLayout(row)
            row.addWidget(QLabel(title))
            row.addWidget(QLabel(cfg.get(key,'未连接')),1)
            actions=[('同步','sync'),('历史版本','history'),('断开连接','disconnect')] if key in cfg else [('连接','connect')]
            for label,action in actions:
                b=QPushButton(label)
                b.clicked.connect(lambda checked=False,k=key,a=action:self.action(k,a))
                row.addWidget(b)

    def action(self,key,action):
        value=''
        if action=='disconnect':
            remember(key,None);self.refresh();self.status.setText('已断开本机连接');return
        if action=='connect':
            if key=='gist':
                mode,ok=QInputDialog.getItem(self,'连接 GitHub Gist','使用 gh 已登录的 GitHub 账号',['连接已有私密 Gist','新建私密 Gist'],0,False)
                if not ok:return
                if mode=='新建私密 Gist':
                    self.launch(key,'create','')
                    return
                value,ok=QInputDialog.getText(self,'连接 GitHub Gist','私密 Gist ID（使用 gh 已登录账号，需要 gist 权限）')
            else:
                try:options=remotes(key)
                except Exception as error:self.status.setText(str(error));return
                options=[r+':' for r in options]+['配置新的 rclone 连接…']
                hint='选择连接，并在冒号后填写桶名和可选目录' if key=='s3' else '选择连接，可在冒号后填写目录'
                value,ok=QInputDialog.getItem(self,'连接 '+PROVIDERS[key],hint,options,0,True)
                if ok and value==options[-1]:
                    executable=shutil.which('rclone') or str(Path.home()/'.local/bin/rclone')
                    subprocess.Popen(['konsole','-e',executable,'config'])
                    self.status.setText('完成授权后，再次点击连接并选择刚配置的远端。');return
            if not ok or not value.strip():return
        self.launch(key,action,value.strip())

    def launch(self,key,action,value):
        self.rows.setEnabled(False);self.status.setText('正在访问远端…')
        self.active=(key,action)
        self.job.start(sys.executable,[str(Path(__file__).with_name('vocabulary_sync.py')),action,key,value])

    def done_job(self,code,status):
        self.rows.setEnabled(True)
        if code:
            self.status.setText(bytes(self.job.readAllStandardError()).decode().strip());return
        result=bytes(self.job.readAllStandardOutput()).decode().strip()
        key,action=self.active
        self.refresh()
        if action=='history':
            versions=json.loads(result)
            if not versions:self.status.setText('暂无同步版本');return
            labels=[date+' · '+v[6:18]+' · '+v[19:25] for v,date in versions]
            chosen,ok=QInputDialog.getItem(self,'历史版本','选择需要恢复的版本',labels,0,False)
            self.status.clear()
            if ok and QMessageBox.question(self,'恢复生词库','将该版本设为当前生词库并同步到远端？')==QMessageBox.StandardButton.Yes:
                self.launch(key,'restore',versions[labels.index(chosen)][0])
        else:self.status.setText(result)

    def reject(self):
        if self.job.state()==QProcess.ProcessState.NotRunning:super().reject()
