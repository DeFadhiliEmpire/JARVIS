
import json
import queue
from pathlib import Path

import requests
import sounddevice as sd
import pyttsx3

from vosk import Model, KaldiRecognizer


# =========================================
# CONFIGURATION
# =========================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"

API_URL = "http://127.0.0.1:8000/chat"

SESSION_ID = "jarvis-voice-session"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1

audio_queue = queue.Queue()


# =========================================
# INITIALIZE SPEECH RECOGNITION
# =========================================

print("Loading JARVIS speech recognition...")

model = Model(str(MODEL_PATH))

recognizer = KaldiRecognizer(model, SAMPLE_RATE)

print("Speech recognition ready.")


# =========================================
# INITIALIZE TEXT TO SPEECH
# =========================================

print("Initializing JARVIS voice...")

engine = pyttsx3.init()

engine.setProperty("rate", 175)
engine.setProperty("volume", 1.0)

voices = engine.getProperty("voices")

# Select Microsoft David.
if voices:
    engine.setProperty("voice", voices[0].id)


def speak(text):
    """Convert JARVIS's response into spoken audio."""

    print("\nJARVIS:", text)

    engine.say(text)
    engine.runAndWait()


# =========================================
# MICROPHONE CALLBACK
# =========================================

def audio_callback(indata, frames, time, status):

    if status:
        print("Microphone status:", status)

    audio_queue.put(bytes(indata))


def clear_audio_queue():

    while not audio_queue.empty():

        try:
            audio_queue.get_nowait()

        except queue.Empty:
            break


# =========================================
# SEND MESSAGE TO JARVIS API
# =========================================

def ask_jarvis(message):

    payload = {
        "message": message,
        "session_id": SESSION_ID
    }

    try:

        response = requests.post(
            API_URL,
            json=payload,
            timeout=180
        )

        response.raise_for_status()

        result = response.json()

        if result.get("success"):
            return result.get("reply", "")

        return "I could not process your request."

    except requests.exceptions.ConnectionError:

        return (
            "I cannot connect to my backend. "
            "Please make sure my server is running."
        )

    except requests.exceptions.Timeout:

        return (
            "My response is taking too long. "
            "Please try again."
        )

    except requests.exceptions.RequestException as error:

        print("API error:", error)

        return "I encountered a communication error."


# =========================================
# COMMAND PROCESSING
# =========================================

def process_command(command):

    command = command.strip().lower()

    if not command:
        return False

    print("\nYOU:", command)

    exit_commands = [
        "goodbye jarvis",
        "stop listening",
        "exit jarvis",
        "shutdown jarvis"
    ]

    if command in exit_commands:

        speak("Goodbye. I will be here when you need me.")
        return True

    # Send recognized speech to the existing chat API.
    reply = ask_jarvis(command)

    if reply:
        speak(reply)

    return False


# =========================================
# MAIN VOICE ASSISTANT
# =========================================

def start_voice_assistant():

    print("\n================================")
    print("       JARVIS VOICE MODE")
    print("================================")

    print("Listening for your commands...")
    print("Say 'Goodbye JARVIS' to exit.\n")

    try:

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=8000,
            device=MICROPHONE_DEVICE,
            dtype="int16",
            channels=CHANNELS,
            callback=audio_callback
        ) as stream:

            while True:

                audio_data = audio_queue.get()

                if recognizer.AcceptWaveform(audio_data):

                    result = json.loads(
                        recognizer.Result()
                    )

                    command = result.get("text", "").strip()

                    if not command:
                        continue

                    # Pause microphone capture while JARVIS
                    # processes and speaks its response.
                    stream.stop()

                    should_exit = process_command(command)

                    if should_exit:
                        break

                    # Discard audio captured before resuming.
                    clear_audio_queue()

                    recognizer.Reset()

                    stream.start()

    except KeyboardInterrupt:

        print("\nJARVIS voice mode stopped.")

    except Exception as error:

        print("\nVoice assistant error:", error)

    finally:

        engine.stop()

        print("JARVIS voice session ended.")


# =========================================
# APPLICATION ENTRY POINT
# =========================================

if __name__ == "__main__":

    start_voice_assistant()
