"""Send one editing chord through this workstation's existing Toshy output."""
import sys
import time
from contextlib import closing
from evdev import InputDevice, ecodes, list_devices

def send(key):
    for path in list_devices():
        with closing(InputDevice(path)) as device:
            if device.name != 'XWayKeyz (virtual) Keyboard':
                continue
            held=[]
            try:
                for code in (ecodes.KEY_LEFTCTRL,key):
                    device.write(ecodes.EV_KEY,code,1);device.syn();held.append(code);time.sleep(.035)
            finally:
                for code in reversed(held):
                    device.write(ecodes.EV_KEY,code,0);device.syn()
            return
    raise RuntimeError('Toshy 虚拟键盘未运行')

if __name__=='__main__':
    send({'select':ecodes.KEY_A,'paste':ecodes.KEY_V}[sys.argv[1]])
