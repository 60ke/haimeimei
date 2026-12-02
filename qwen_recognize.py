import array
from pathlib import Path
import sys
import wave
import sherpa_onnx

folder=Path(sys.argv[1])
with wave.open(sys.argv[2]) as wav:
    if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(16000,1,2):
        raise ValueError('需要 16 kHz 单声道 PCM 输入')
    pcm=array.array('h',wav.readframes(wav.getnframes()))
recognizer=sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
    conv_frontend=str(folder/'conv_frontend.onnx'),encoder=str(folder/'encoder.int8.onnx'),
    decoder=str(folder/'decoder.int8.onnx'),tokenizer=str(folder/'tokenizer'),num_threads=4)
stream=recognizer.create_stream()
stream.accept_waveform(16000,[value/32768 for value in pcm])
recognizer.decode_stream(stream)
print(stream.result.text.rsplit("<asr_text>",1)[-1].strip())
