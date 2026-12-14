import numpy as np
import soundfile as sf

audio, rate = sf.read("pending.wav")
assert len(audio) == 8 * rate
audio, rate = sf.read("stem.wav")
assert abs(len(audio) / rate - 4) < 0.04
assert np.max(np.abs(audio[:rate//2])) > .001
assert np.max(np.abs(audio[rate+1024:2*rate-1024])) < .00001
for extension in ["wav", "mp3"]:
    audio, rate = sf.read("mix." + extension)
    assert abs(len(audio) / rate - 4 / .95) < .06
print("Verified pending settings, track silence, mix length and tempo.")
