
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

MODEL_PATH = (
    BASE_DIR
    / "models"
    / "vosk-model-small-en-us-0.15"
)

API_URL = "http://127.0.0.1:8000/chat"

SESSION_ID = "jarvis-voice-session"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1
BLOCK_SIZE = 4000

COMMAND_TIMEOUT = 20

WAKE_PHRASES = [
    "hey jarvis",
    "hey jobs"
]

WAKE_GRAMMAR = WAKE_PHRASES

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


def get_audio(timeout=0.1):

    try:
        return audio_queue.get(timeout=timeout)

    except queue.Empty:
        return None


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


def contains_wake_phrase(text):

    text = text.lower().strip()

    # Ignore unknown tokens when checking the phrase.
    words = [
        word for word in text.split()
        if word != "[unk]"
    ]

    normalized = " ".join(words)

    return any(
        normalized == phrase
        or normalized.startswith(phrase + " ")
        for phrase in WAKE_PHRASES
    )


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
# TTS INITIALIZATION
# ==========================================

def initialize_voice():

    engine = pyttsx3.init()

    engine.setProperty("rate", 175)
    engine.setProperty("volume", 1.0)

    voices = engine.getProperty("voices")

    if voices:
        engine.setProperty("voice", voices[0].id)

    # Use an external event loop so the main thread
    # can monitor the microphone while JARVIS speaks.
    engine.startLoop(False)

    return engine


def stop_speaking(engine):

    try:
        engine.stop()

    except Exception as error:
        print("\nTTS stop error:", error)


# ==========================================
# WAKE WORD DETECTION
# ==========================================

def wait_for_wake_word(model, engine):

    recognizer = create_wake_recognizer(model)

    print("\n[STANDBY] Listening for Hey JARVIS...")

    while True:

        engine.iterate()

        audio_data = get_audio(timeout=0.05)

        if audio_data is None:
            continue

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(recognizer.Result())

            recognized = result.get("text", "").strip()

            if recognized:
                print("\nRecognized:", recognized)

            if contains_wake_phrase(recognized):

                print("\nJARVIS WAKE WORD DETECTED!")

                return True


# ==========================================
# COMMAND CAPTURE
# ==========================================

def listen_for_command(model, engine):

    recognizer = create_command_recognizer(model)

    print("\n[ACTIVE] Listening for your command...")

    deadline = time.monotonic() + COMMAND_TIMEOUT

    last_partial = ""

    while time.monotonic() < deadline:

        engine.iterate()

        audio_data = get_audio(timeout=0.05)

        if audio_data is None:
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

    # Retrieve any remaining recognized speech.
    final_result = json.loads(
        recognizer.FinalResult()
    )

    return final_result.get("text", "").strip() or None


# ==========================================
# SPEAK WITH INTERRUPTION SUPPORT
# ==========================================

def speak(engine, model, message, allow_interruption=True):

    if not message:
        return False

    print("\nJARVIS:", message)

    recognizer = create_wake_recognizer(model)

    engine.say(message)

    while engine.isBusy():

        engine.iterate()

        if not allow_interruption:
            time.sleep(0.01)
            continue

        audio_data = get_audio(timeout=0.02)

        if audio_data is None:
            continue

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(
                recognizer.Result()
            )

            recognized = result.get("text", "").strip()

            if recognized:
                print("\nWake monitor:", recognized)

            if contains_wake_phrase(recognized):

                print(
                    "\nYOU: Wake phrase detected. "
                    "Interrupting JARVIS..."
                )

                stop_speaking(engine)

                clear_audio_queue()

                return True

    # Process remaining TTS events.
    engine.iterate()

    clear_audio_queue()

    return False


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

    engine = initialize_voice()

    print("JARVIS voice ready.")

    print("\n================================")
    print("      JARVIS VOICE MODE V4")
    print("================================")

    print("Wake word: Hey JARVIS")
    print("Interruption: Say Hey JARVIS while speaking.")
    print("Exit: Goodbye JARVIS")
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

            # ----------------------------------
            # STATE 1: STANDBY
            # ----------------------------------

            wait_for_wake_word(model, engine)

            # Discard remaining wake-phrase audio.
            clear_audio_queue()

            # ----------------------------------
            # STATE 2: ACKNOWLEDGE
            # ----------------------------------

            speak(
                engine,
                model,
                "Yes, I'm listening.",
                allow_interruption=False
            )

            # ----------------------------------
            # STATE 3: CAPTURE COMMAND
            # ----------------------------------

            command = listen_for_command(
                model,
                engine
            )

            if not command:

                speak(
                    engine,
                    model,
                    "I didn't hear a command. "
                    "Returning to standby.",
                    allow_interruption=False
                )

                clear_audio_queue()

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
                    model,
                    "Goodbye. JARVIS is shutting down.",
                    allow_interruption=False
                )

                break

            # ----------------------------------
            # STATE 4: PROCESS COMMAND
            # ----------------------------------

            print("\nJARVIS is thinking...")

            clear_audio_queue()

            reply = ask_jarvis(command)

            # ----------------------------------
            # STATE 5: SPEAK RESPONSE
            # ----------------------------------

            interrupted = speak(
                engine,
                model,
                reply,
                allow_interruption=True
            )

            # ----------------------------------
            # STATE 6: HANDLE INTERRUPTION
            # ----------------------------------

            if interrupted:

                speak(
                    engine,
                    model,
                    "Yes, I'm listening.",
                    allow_interruption=False
                )

                new_command = listen_for_command(
                    model,
                    engine
                )

                if not new_command:

                    speak(
                        engine,
                        model,
                        "I didn't hear a command. "
                        "Returning to standby.",
                        allow_interruption=False
                    )

                    clear_audio_queue()

                    continue

                print("\n\nYOU:", new_command)

                if new_command.lower().strip() in exit_commands:

                    speak(
                        engine,
                        model,
                        "Goodbye. JARVIS is shutting down.",
                        allow_interruption=False
                    )

                    break

                print("\nJARVIS is thinking...")

                clear_audio_queue()

                new_reply = ask_jarvis(new_command)

                # Speak the new answer.
                # It can also be interrupted again.
                speak(
                    engine,
                    model,
                    new_reply,
                    allow_interruption=True
                )

            clear_audio_queue()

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
            stop_speaking(engine)
            engine.endLoop()

        except Exception:
            pass

        clear_audio_queue()

        print("JARVIS voice session ended.")


if __name__ == "__main__":
    start_voice_assistant()
