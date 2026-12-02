"""Monitor left-button press timestamps on pointer devices while the double-click filter is active."""
import os
import struct
import time
from pathlib import Path
from PyQt6.QtCore import QObject,QSocketNotifier
from PyQt6.QtWidgets import QApplication

EVENT=struct.Struct('@llHHi')
class PointerClicks(QObject):
    def __init__(self,parent):
        super().__init__(parent)
        self.handles={}
        self.last=self.double=0.0

    def enable(self,enabled):
        self.close()
        if not enabled:return
        for path in set(p.resolve() for p in Path('/dev/input/by-path').glob('*-event-mouse')):
            try:fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
            except OSError:continue
            notifier=QSocketNotifier(fd,QSocketNotifier.Type.Read,self)
            notifier.activated.connect(lambda *args,f=fd:self.events(f))
            self.handles[fd]=notifier

    def events(self,fd):
        try:chunk=os.read(fd,EVENT.size*128)
        except BlockingIOError:return
        except OSError:chunk=b''
        if not chunk:
            if fd in self.handles:
                self.handles.pop(fd).deleteLater();os.close(fd)
            return
        for _,__,kind,code,value in EVENT.iter_unpack(chunk):
            if (kind,code,value)==(1,272,1):
                now=time.monotonic()
                if now-self.last<=QApplication.doubleClickInterval()/1000:self.double=now
                self.last=now

    def recent_double(self):
        return time.monotonic()-self.double<=QApplication.doubleClickInterval()/1000

    def close(self):
        for fd,watcher in self.handles.items():
            watcher.setEnabled(False);watcher.deleteLater();os.close(fd)
        self.handles.clear()
