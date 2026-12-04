
import json
import queue
import sys
from pathlib import Path

import sounddevice as sd
from vosk import Model, KaldiRecognizer


# ---------------------------------------
# CONFIGURATION
# ---------------------------------------

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1

# Smaller blocks provide more responsive partial results.
BLOCK_SIZE = 4000

# Prevent unlimited audio queue growth.
AUDIO_QUEUE_SIZE = 50

audio_queue = queue.Queue(maxsize=AUDIO_QUEUE_SIZE)


# ---------------------------------------
# LOAD SPEECH RECOGNITION MODEL
# ---------------------------------------

print("Loading JARVIS speech recognition model...")

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Vosk model not found: {MODEL_PATH}"
    )

model = Model(str(MODEL_PATH))

print("Speech recognition model loaded.")


# ---------------------------------------
# AUDIO CALLBACK
# ---------------------------------------

def audio_callback(indata, frames, time_info, status):
    """
    Capture microphone audio and send it to
    the recognition queue.
    """

    if status:
        print("\nAudio status:", status)

    audio_data = bytes(indata)

    try:
        audio_queue.put_nowait(audio_data)

    except queue.Full:
        # Remove the oldest block if processing falls behind.
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            pass

        try:
            audio_queue.put_nowait(audio_data)
        except queue.Full:
            pass


# ---------------------------------------
# QUEUE MANAGEMENT
# ---------------------------------------

def clear_audio_queue():

    while True:
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            break


# ---------------------------------------
# DISPLAY RECOGNITION RESULTS
# ---------------------------------------

def display_final_result(result):

    recognized_text = result.get("text", "").strip()

    if not recognized_text:
        return

    print("\r" + " " * 100 + "\r", end="")

    print(f"\nYou: {recognized_text}")

    words = result.get("result", [])

    if words:
        confidences = [
            word.get("conf", 0)
            for word in words
        ]

        average_confidence = sum(confidences) / len(confidences)

        print(
            f"Average word confidence: "
            f"{average_confidence:.2f}"
        )

        uncertain_words = [
            word["word"]
            for word in words
            if word.get("conf", 1) < 0.60
        ]

        if uncertain_words:
            print(
                "Words needing attention:",
                ", ".join(uncertain_words)
            )


# ---------------------------------------
# SPEECH RECOGNITION
# ---------------------------------------

def listen():

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)

    recognizer.SetWords(True)
    recognizer.SetPartialWords(True)

    print("\nJARVIS is listening...")
    print("Speak normally and pause between sentences.")
    print("Press CTRL+C to stop.\n")

    last_partial = ""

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

                audio_data = audio_queue.get()

                if recognizer.AcceptWaveform(audio_data):

                    result = json.loads(
                        recognizer.Result()
                    )

                    display_final_result(result)

                    last_partial = ""

                else:

                    partial_result = json.loads(
                        recognizer.PartialResult()
                    )

                    partial_text = partial_result.get(
                        "partial", ""
                    ).strip()

                    if partial_text and partial_text != last_partial:

                        print(
                            f"\rListening: {partial_text}",
                            end="",
                            flush=True
                        )

                        last_partial = partial_text

    except KeyboardInterrupt:

        print("\n\nJARVIS stopped listening.")

    except Exception as error:

        print("\nSpeech recognition error:", error)

    finally:

        # Process any remaining recognized speech.
        try:
            final_result = json.loads(
                recognizer.FinalResult()
            )

            display_final_result(final_result)

        except Exception as error:
            print("Final recognition error:", error)

        clear_audio_queue()

        print("\nRecognition session ended.")


# ---------------------------------------
# RUN
# ---------------------------------------

if __name__ == "__main__":
    listen()
