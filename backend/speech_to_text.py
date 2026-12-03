
import json
import queue
import sounddevice as sd
from vosk import Model, KaldiRecognizer


# ---------------------------------------
# CONFIGURATION
# ---------------------------------------

MODEL_PATH = "models/vosk-model-small-en-us-0.15"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1

# Audio data queue
audio_queue = queue.Queue()


# ---------------------------------------
# LOAD SPEECH RECOGNITION MODEL
# ---------------------------------------

print("Loading JARVIS speech recognition model...")

model = Model(MODEL_PATH)

print("Speech recognition model loaded.")


# ---------------------------------------
# AUDIO CALLBACK
# ---------------------------------------

def audio_callback(indata, frames, time, status):
    """
    Receives audio chunks from the microphone
    and places them in a queue for recognition.
    """

    if status:
        print("Audio status:", status)

    audio_queue.put(bytes(indata))


# ---------------------------------------
# SPEECH RECOGNITION
# ---------------------------------------

def listen():

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)

    print("\nJARVIS is listening...")
    print("Speak clearly. Press CTRL+C to stop.\n")

    try:

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=8000,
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

                    recognized_text = result.get("text", "").strip()

                    if recognized_text:
                        print("You:", recognized_text)

    except KeyboardInterrupt:
        print("\nJARVIS stopped listening.")

    except Exception as error:
        print("Speech recognition error:", error)


# ---------------------------------------
# RUN
# ---------------------------------------

if __name__ == "__main__":
    listen()
