
import sounddevice as sd
import numpy as np

SAMPLE_RATE = 16000
DURATION = 5
MICROPHONE_DEVICE = 1

print("JARVIS microphone test")
print("Speak something after recording starts...")

try:
    recording = sd.rec(
        int(DURATION * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="int16",
        device=MICROPHONE_DEVICE
    )

    sd.wait()

    audio = np.array(recording)

    print("\nRecording completed.")
    print("Audio shape:", audio.shape)
    print("Maximum audio level:", np.max(np.abs(audio)))
    print("Microphone test successful.")

except Exception as error:
    print("Microphone test failed:", error)
