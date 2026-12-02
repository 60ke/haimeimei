"""Record synthesized speech through a private PipeWire sink, then run local Whisper."""
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from recorder import Recording
from translate import MODELS, run

app = QApplication([])
name = "manggo_fixture_" + uuid.uuid4().hex
module = subprocess.check_output(["pactl","load-module","module-null-sink","sink_name="+name],text=True).strip()
remap = None
try:
    remap = subprocess.check_output(["pactl","load-module","module-remap-source","source_name="+name+"_input","master="+name+".monitor"], text=True).strip()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","flite=text=Hello world. This is a voice input test.:voice=slt","-ar","16000",str(path/"say.wav")],check=True)
        dialog = Recording(path/"take.wav",name+"_input")
        dialog.show()
        QTest.qWait(450)
        assert dialog.stop.isEnabled()
        playback = subprocess.Popen(["paplay","--device="+name,str(path/"say.wav")])
        for _ in range(250):
            QTest.qWait(30)
            if playback.poll() is not None:break
        assert playback.wait(timeout=1)==0
        QTest.qWait(350)
        QTest.mouseClick(dialog.stop,Qt.MouseButton.LeftButton)
        assert dialog.result()==1 and not dialog.error
        run(["whisper-cli","-m",MODELS/"ggml-tiny.bin","-l","en","-f",path/"take.wav","-otxt","-of",path/"result"],capture_output=True,timeout=35)
        words=(path/"result.txt").read_text().lower()
        assert "hello" in words and "world" in words,words
        cancel=Recording(path/"cancel.wav",name+"_input")
        cancel.show();QTest.qWait(150)
        QTest.mouseClick(next(b for b in cancel.findChildren(QPushButton) if b.text()=="取消"),Qt.MouseButton.LeftButton)
        assert cancel.result()==0 and cancel.proc.state().value==0
        print("PASS virtual device recording, stop/cancel, transcription:",words.strip())
finally:
    if remap: subprocess.run(["pactl","unload-module",remap],check=True)
    subprocess.run(["pactl","unload-module",module],check=True)
