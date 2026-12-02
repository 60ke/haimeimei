"""Measure the selected PipeWire source for three seconds without storing audio."""
import array
import math
from PyQt6.QtCore import QProcess,QTimer
from PyQt6.QtWidgets import QHBoxLayout,QLabel,QProgressBar,QPushButton,QWidget

def attach(settings,layout):
    container=QWidget()
    row=QHBoxLayout(container);row.setContentsMargins(0,0,0,0)
    button=QPushButton('测试麦克风')
    meter=QProgressBar();meter.setRange(0,100);meter.setAccessibleName('麦克风输入电平')
    status=QLabel()
    row.addWidget(button);row.addWidget(meter,1);row.addWidget(status)
    layout.add(container,'麦克风测试')
    recorder=QProcess(button)
    timer=QTimer(button);timer.setSingleShot(True)
    timer.timeout.connect(recorder.terminate)
    peak=0
    def read():
        nonlocal peak
        data=bytes(recorder.readAllStandardOutput())
        if len(data)<2:return
        pcm=array.array('h',data[:len(data)//2*2])
        level=math.sqrt(sum(sample*sample for sample in pcm)/len(pcm))
        peak=max(peak,level)
        meter.setValue(round(min(100,level*100/8192)))
    def stop(*_):
        timer.stop();button.setText('测试麦克风')
        detail=bytes(recorder.readAllStandardError()).decode(errors='replace').strip()
        status.setText('检测到声音' if peak>10 else detail[-80:] or '未检测到声音')
    def activate():
        nonlocal peak
        if recorder.state()!=QProcess.ProcessState.NotRunning:
            recorder.terminate();return
        peak=0;meter.setValue(0)
        args=['--raw','--rate','16000','--channels','1','--format','s16']
        source=settings.preferences().get('microphone','')
        if source:args+=['--target',source]
        recorder.start('pw-record',args+['-'])
        button.setText('停止测试');status.setText('正在监听…');timer.start(3000)
    recorder.readyReadStandardOutput.connect(read)
    recorder.finished.connect(stop)
    recorder.errorOccurred.connect(lambda err:stop() if err==QProcess.ProcessError.FailedToStart else None)
    button.clicked.connect(activate)
