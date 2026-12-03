
import sounddevice as sd
import numpy as np
import time

DEVICE = 1
SAMPLE_RATE = 16000
CHANNELS = 1

def record_audio(duration, instruction):
    print(f"\n{instruction}")
    time.sleep(1)

    audio = sd.rec(
        int(duration * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype="int16",
        device=DEVICE
    )

    sd.wait()
    return audio.flatten().astype(np.float32)

def analyze_audio(audio, label):
    peak = np.max(np.abs(audio))
    rms = np.sqrt(np.mean(audio ** 2))
    clipping = np.mean(np.abs(audio) >= 32700) * 100

    print(f"\n{label}")
    print(f"Peak level: {peak:.0f}")
    print(f"RMS level: {rms:.2f}")
    print(f"Clipping: {clipping:.4f}%")

print("===================================")
print("      JARVIS MICROPHONE TEST")
print("===================================")

print("\nSelected microphone:")
print(sd.query_devices(DEVICE))

# First measure background noise.
silence = record_audio(
    3,
    "Remain completely silent for 3 seconds..."
)

# Then measure normal speaking volume.
speech = record_audio(
    5,
    "Speak normally for 5 seconds. Say: "
    "'Hello JARVIS, I am testing my microphone recognition accuracy.'"
)

analyze_audio(silence, "BACKGROUND NOISE")
analyze_audio(speech, "NORMAL SPEECH")

print("\nMicrophone analysis completed.")
