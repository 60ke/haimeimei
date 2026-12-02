"""Give the controlled test window a real Wayland seat serial for native popups."""
import os
import subprocess
from pathlib import Path
from PyQt6.QtTest import QTest

def seat_event(window):
    if os.environ.get('QT_QPA_PLATFORM')!='wayland':
        return
    window.raise_()
    window.activateWindow()
    QTest.qWait(180)
    if not window.isActiveWindow():
        raise RuntimeError('Wayland test window did not take focus')
    if os.environ.get("MANGGO_TEST_X11_DISPLAY") == os.environ.get("DISPLAY") and os.environ.get("MANGGO_TEST_X11_DISPLAY"):
        import ctypes
        lib=ctypes.CDLL("libX11.so.6")
        lib.XOpenDisplay.restype=ctypes.c_void_p
        display=ctypes.c_void_p(lib.XOpenDisplay(None))
        xtest=ctypes.CDLL("libXtst.so.6")
        for down in (1,0):xtest.XTestFakeKeyEvent(display,50,down,0)
        lib.XSync(display,False)
        lib.XCloseDisplay(display)
        QTest.qWait(130)
        return
    program = """
import time
from evdev import UInput,ecodes
with UInput({ecodes.EV_KEY:[ecodes.KEY_LEFTSHIFT]},name='Manggo popup verification') as device:
    time.sleep(.3)
    for state in (1,0):
        device.write(ecodes.EV_KEY,ecodes.KEY_LEFTSHIFT,state)
        device.syn()
        time.sleep(.06)
"""
    subprocess.run([Path.home()/'.config/toshy/.venv/bin/python','-c',program],check=True)
    QTest.qWait(130)
