import wave, numpy as np
w = wave.open(r"out/vo/test.wav")
n = w.getnframes(); sr = w.getframerate()
a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32)/32768
print("dur", round(n/sr,2), "sr", sr, "ch", w.getnchannels())
print("rms", round(float(np.sqrt((a**2).mean())),4), "peak", round(float(np.abs(a).max()),3))
