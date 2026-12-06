
import json
import queue
from pathlib import Path

import sounddevice as sd
from vosk import Model, KaldiRecognizer

# Configuration
BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"

SAMPLE_RATE = 16000
BLOCK_SIZE = 4000
MICROPHONE_DEVICE = 1
CHANNELS = 1

audio_queue = queue.Queue(maxsize=100)

# Vosk will focus on these wake-word phrases.
# "hey jobs" is included because your model has previously
# confused "JARVIS" with "jobs".
WAKE_GRAMMAR = [
    "hey jarvis",
    "hey jobs",
    "[unk]"
]


def audio_callback(indata, frames, time_info, status):
    if status:
        print("\nMicrophone status:", status)

    try:
        audio_queue.put_nowait(bytes(indata))
    except queue.Full:
        try:
            audio_queue.get_nowait()
            audio_queue.put_nowait(bytes(indata))
        except queue.Empty:
            pass


def main():
    print("Loading Vosk model...")

    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Model not found: {MODEL_PATH}")

    model = Model(str(MODEL_PATH))

    recognizer = KaldiRecognizer(
        model,
        SAMPLE_RATE,
        json.dumps(WAKE_GRAMMAR)
    )

    print("\n================================")
    print("      JARVIS WAKE-WORD TEST")
    print("================================")
    print("Say: Hey JARVIS")
    print("Press Ctrl+C to stop.\n")

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SIZE,
            device=MICROPHONE_DEVICE,
            dtype="int16",
            channels=CHANNELS,
            callback=audio_callback
        ):
            while True:
                try:
                    audio_data = audio_queue.get(timeout=1)
                except queue.Empty:
                    continue

                if recognizer.AcceptWaveform(audio_data):
                    result = json.loads(recognizer.Result())
                    recognized = result.get("text", "").strip()

                    if recognized:
                        print(f"\nRecognized: {recognized}")

                        if recognized in ("hey jarvis", "hey jobs"):
                            print("\nJARVIS WAKE WORD DETECTED!")

    except KeyboardInterrupt:
        print("\nWake-word test stopped.")


if __name__ == "__main__":
    main()
