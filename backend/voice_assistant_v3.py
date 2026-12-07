
import json
import queue
import time
from pathlib import Path

import pyttsx3
import requests
import sounddevice as sd

from vosk import Model, KaldiRecognizer


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"

API_URL = "http://127.0.0.1:8000/chat"

SESSION_ID = "jarvis-voice-session"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1
BLOCK_SIZE = 4000

COMMAND_TIMEOUT = 20

WAKE_GRAMMAR = [
    "hey jarvis",
    "hey jobs",
    "[unk]"
]

audio_queue = queue.Queue(maxsize=100)


# ==========================================
# AUDIO INPUT
# ==========================================

def audio_callback(indata, frames, time_info, status):
    if status:
        print("\nMicrophone status:", status)

    audio_data = bytes(indata)

    try:
        audio_queue.put_nowait(audio_data)

    except queue.Full:
        try:
            audio_queue.get_nowait()
            audio_queue.put_nowait(audio_data)
        except queue.Empty:
            pass


def clear_audio_queue():
    while True:
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            break


# ==========================================
# SPEECH RECOGNITION
# ==========================================

def create_wake_recognizer(model):
    recognizer = KaldiRecognizer(
        model,
        SAMPLE_RATE,
        json.dumps(WAKE_GRAMMAR)
    )

    return recognizer


def create_command_recognizer(model):
    recognizer = KaldiRecognizer(
        model,
        SAMPLE_RATE
    )

    recognizer.SetWords(True)
    recognizer.SetPartialWords(True)

    return recognizer


# ==========================================
# TEXT TO SPEECH
# ==========================================

def speak(engine, message):
    if not message:
        return

    print("\nJARVIS:", message)

    engine.say(message)
    engine.runAndWait()

    # Discard audio captured while JARVIS was speaking.
    clear_audio_queue()


# ==========================================
# BACKEND COMMUNICATION
# ==========================================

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
            "Please check that my server is running."
        )

    except requests.exceptions.Timeout:
        return "My response is taking too long."

    except requests.exceptions.RequestException as error:
        print("\nAPI error:", error)
        return "I encountered a communication error."


# ==========================================
# WAKE WORD LISTENING
# ==========================================

def wait_for_wake_word(model):

    recognizer = create_wake_recognizer(model)

    print("\n[STANDBY] Listening for Hey JARVIS...")

    while True:

        try:
            audio_data = audio_queue.get(timeout=1)

        except queue.Empty:
            continue

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(recognizer.Result())

            recognized = result.get("text", "").strip().lower()

            if recognized:
                print("\nRecognized:", recognized)

            if (
                recognized == "hey jarvis"
                or recognized == "hey jobs"
                or recognized.startswith("hey jarvis ")
                or recognized.startswith("hey jobs ")
            ):
                print("\nJARVIS WAKE WORD DETECTED!")

                return


# ==========================================
# COMMAND LISTENING
# ==========================================

def listen_for_command(model):

    recognizer = create_command_recognizer(model)

    print("\n[ACTIVE] Listening for your command...")

    deadline = time.monotonic() + COMMAND_TIMEOUT

    last_partial = ""

    while time.monotonic() < deadline:

        try:
            audio_data = audio_queue.get(timeout=0.5)

        except queue.Empty:
            continue

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(recognizer.Result())

            command = result.get("text", "").strip()

            if command:
                return command

        else:

            partial = json.loads(
                recognizer.PartialResult()
            )

            partial_text = partial.get("partial", "").strip()

            if partial_text and partial_text != last_partial:

                print(
                    f"\rListening: {partial_text}",
                    end="",
                    flush=True
                )

                last_partial = partial_text

    # Flush any remaining recognized speech.
    final_result = json.loads(recognizer.FinalResult())

    final_command = final_result.get("text", "").strip()

    if final_command:
        return final_command

    return None


# ==========================================
# MAIN VOICE ASSISTANT
# ==========================================

def start_voice_assistant():

    print("Loading JARVIS speech recognition...")

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Vosk model not found: {MODEL_PATH}"
        )

    model = Model(str(MODEL_PATH))

    print("Speech recognition ready.")

    print("Initializing JARVIS voice...")

    engine = pyttsx3.init()

    engine.setProperty("rate", 175)
    engine.setProperty("volume", 1.0)

    voices = engine.getProperty("voices")

    if voices:
        engine.setProperty("voice", voices[0].id)

    print("JARVIS voice ready.")

    print("\n================================")
    print("      JARVIS VOICE MODE V3")
    print("================================")

    print("Wake word: Hey JARVIS")
    print("Say 'Goodbye JARVIS' to exit.")
    print("Press Ctrl+C to stop.\n")

    stream = None

    try:

        clear_audio_queue()

        stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SIZE,
            device=MICROPHONE_DEVICE,
            dtype="int16",
            channels=CHANNELS,
            callback=audio_callback
        )

        stream.start()

        while True:

            # STATE 1: STANDBY
            wait_for_wake_word(model)

            # STATE 2: WAKE ACKNOWLEDGEMENT
            clear_audio_queue()

            speak(
                engine,
                "Yes, I'm listening."
            )

            # STATE 3: COMMAND CAPTURE
            command = listen_for_command(model)

            if not command:

                speak(
                    engine,
                    "I didn't hear a command. "
                    "Returning to standby."
                )

                continue

            print("\n\nYOU:", command)

            normalized_command = command.lower().strip()

            exit_commands = [
                "goodbye jarvis",
                "stop listening",
                "exit jarvis",
                "shutdown jarvis"
            ]

            if normalized_command in exit_commands:

                speak(
                    engine,
                    "Goodbye. JARVIS is shutting down."
                )

                break

            # STATE 4: PROCESS COMMAND
            print("\nJARVIS is thinking...")

            clear_audio_queue()

            reply = ask_jarvis(command)

            # STATE 5: SPEAK RESPONSE
            speak(engine, reply)

            # STATE 6: RETURN TO STANDBY
            print("\nJARVIS is returning to standby...")

    except KeyboardInterrupt:

        print("\nJARVIS stopped by keyboard.")

    except Exception as error:

        print("\nVoice assistant error:", error)

    finally:

        print("\nClosing JARVIS voice session...")

        if stream is not None:

            try:
                stream.stop()
                stream.close()

            except Exception:
                pass

        try:
            engine.stop()

        except Exception:
            pass

        clear_audio_queue()

        print("JARVIS voice session ended.")


if __name__ == "__main__":
    start_voice_assistant()
