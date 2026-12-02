"""Interactive PipeWire recorder. Cancel discards the take."""
import json, signal, subprocess, time
from PyQt6.QtCore import QProcess, QTimer
from PyQt6.QtWidgets import QApplication,QDialog,QHBoxLayout,QVBoxLayout,QLabel,QPushButton

def devices():
    items=[("系统默认","")]
    try:
        raw=subprocess.check_output(["pactl","-f","json","list","sources"],timeout=2)
        for source in json.loads(raw):
            if not source["name"].endswith(".monitor"):
                items.append((source.get("description") or source["name"],source["name"]))
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return items

class Recording(QDialog):
    def __init__(self,path,microphone="",parent=None):
        super().__init__(parent)
        self.setWindowTitle("语音输入")
        self.setFixedWidth(300)
        box=QVBoxLayout(self)
        self.status=QLabel("正在连接麦克风…")
        box.addWidget(self.status)
        row=QHBoxLayout()
        cancel=QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.stop=QPushButton("完成录音")
        self.stop.clicked.connect(self.accept)
        self.stop.setEnabled(False)
        row.addWidget(cancel);row.addWidget(self.stop)
        box.addLayout(row)
        self.started=time.monotonic()
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        self.proc=QProcess(self)
        self.proc.started.connect(self.recording)
        self.proc.errorOccurred.connect(self.failed)
        self.proc.finished.connect(self.finished_recording)
        self.stopping=False
        self.error=""
        args=["--rate","16000","--channels","1","--format","s16"]
        if microphone:args+=["--target",microphone]
        self.proc.start("pw-record",args+[str(path)])

    def recording(self):
        self.started=time.monotonic()
        self.stop.setEnabled(True);self.timer.start(200);self.tick()

    def tick(self):
        secs=int(time.monotonic()-self.started)
        self.status.setText(f"正在录音   {secs//60:02d}:{secs%60:02d}")

    def failed(self,*_):
        if not self.stopping:
            self.error=self.proc.errorString()
            self.reject()

    def finished_recording(self,*_):
        if not self.stopping:
            self.error=bytes(self.proc.readAllStandardError()).decode(errors="replace") or "录音设备已停止"
            self.reject()

    def done(self,result):
        import os
        self.stopping=True
        self.timer.stop()
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            pid=self.proc.processId()
            if pid:
                try:os.kill(pid,signal.SIGINT)
                except ProcessLookupError:pass
            if not self.proc.waitForFinished(2000):
                self.proc.kill();self.proc.waitForFinished(500)
        super().done(result)

def record(path,microphone="",controlled=False):
    app=QApplication.instance() or QApplication([])
    dialog=Recording(path,microphone)
    if controlled:
        import os
        from PyQt6.QtCore import QSocketNotifier
        pipe=QSocketNotifier(0,QSocketNotifier.Type.Read,dialog)
        def stop(*_):
            message=os.read(0,1024)
            pipe.setEnabled(False)
            if not message:
                dialog.reject()
            elif dialog.stop.isEnabled():
                dialog.accept()
            else:
                dialog.proc.started.connect(dialog.accept)
        pipe.activated.connect(stop)
    result=dialog.exec()
    if dialog.error:raise RuntimeError(dialog.error)
    return result==QDialog.DialogCode.Accepted
