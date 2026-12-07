
import json
import math
import queue
import re
import time
from array import array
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

# Separate V5 history from previous V4.1 tests.
SESSION_ID = "jarvis-voice-session-v5"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1

BLOCK_SIZE = 4000

# Maximum time allowed without detecting speech.
CONVERSATION_IDLE_TIMEOUT = 20

# Time allowed to capture the initial command.
COMMAND_TIMEOUT = 20

# Minimum RMS level considered speech activity.
# Your previous microphone tests showed background
# RMS around 15 and speech RMS around 447.
VOICE_ACTIVITY_THRESHOLD = 80

AUDIO_GUARD_TIME = 0.4

WAKE_PHRASES = [
    "hey jarvis",
    "hey jobs"
]

WAKE_GRAMMAR = WAKE_PHRASES

AUDIO_QUEUE_SIZE = 20

audio_queue = queue.Queue(maxsize=AUDIO_QUEUE_SIZE)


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

        # Remove the oldest audio to keep the queue fresh.
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            pass

        try:
            audio_queue.put_nowait(audio_data)
        except queue.Full:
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


def discard_audio_for(duration, engine=None):

    """
    Discard microphone audio for a specified period.

    This helps prevent JARVIS's own speaker output
    from becoming input to the next command recognizer.
    """

    deadline = time.monotonic() + duration

    while time.monotonic() < deadline:

        if engine is not None:
            engine.iterate()

        get_audio(timeout=0.02)

    clear_audio_queue()


def has_voice_activity(audio_data):

    """
    Estimate audio RMS to distinguish speech from
    ordinary background microphone noise.
    """

    samples = array("h")
    samples.frombytes(audio_data)

    if not samples:
        return False

    square_sum = sum(
        sample * sample
        for sample in samples
    )

    rms = math.sqrt(square_sum / len(samples))

    return rms >= VOICE_ACTIVITY_THRESHOLD


# ==========================================
# SPEECH RECOGNITION
# ==========================================

def create_wake_recognizer(model):

    return KaldiRecognizer(
        model,
        SAMPLE_RATE,
        json.dumps(WAKE_GRAMMAR)
    )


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
# TEXT-TO-SPEECH INITIALIZATION
# ==========================================

def initialize_voice():

    engine = pyttsx3.init()

    engine.setProperty("rate", 175)
    engine.setProperty("volume", 1.0)

    voices = engine.getProperty("voices")

    if voices:
        engine.setProperty("voice", voices[0].id)

    # External event loop allows microphone monitoring
    # while JARVIS is speaking.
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

            result = json.loads(
                recognizer.Result()
            )

            recognized = result.get("text", "").strip()

            if recognized:
                print("\nRecognized:", recognized)

            if contains_wake_phrase(recognized):

                print("\nJARVIS WAKE WORD DETECTED!")

                return True


# ==========================================
# COMMAND CAPTURE
# ==========================================

def listen_for_command(
    model,
    engine,
    timeout=COMMAND_TIMEOUT,
    prompt="[ACTIVE] Listening for your command..."
):

    recognizer = create_command_recognizer(model)

    print(f"\n{prompt}")

    # The deadline resets when speech activity is detected.
    # This means the timeout measures silence, rather
    # than limiting the total length of your question.
    deadline = time.monotonic() + timeout

    last_partial = ""

    while time.monotonic() < deadline:

        engine.iterate()

        audio_data = get_audio(timeout=0.05)

        if audio_data is None:
            continue

        if has_voice_activity(audio_data):

            deadline = time.monotonic() + timeout

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(
                recognizer.Result()
            )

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

    final_result = json.loads(
        recognizer.FinalResult()
    )

    return final_result.get("text", "").strip() or None


# ==========================================
# SPEAK WITH INTERRUPTION SUPPORT
# ==========================================

def speak(
    engine,
    model,
    message,
    allow_interruption=True
):

    if not message:
        return False

    print("\nJARVIS:", message)

    recognizer = create_wake_recognizer(model)

    engine.say(message)

    while engine.isBusy():

        engine.iterate()

        # ----------------------------------
        # NON-INTERRUPTIBLE SPEECH
        # ----------------------------------

        if not allow_interruption:

            # Drain microphone audio while speaking.
            get_audio(timeout=0.02)

            continue

        # ----------------------------------
        # INTERRUPTIBLE SPEECH
        # ----------------------------------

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

                discard_audio_for(
                    AUDIO_GUARD_TIME,
                    engine
                )

                return True

    engine.iterate()

    discard_audio_for(
        AUDIO_GUARD_TIME,
        engine
    )

    return False


# ==========================================
# COMMAND HELPERS
# ==========================================

# These commands end the current conversation
# and return JARVIS to wake-word standby.

END_CONVERSATION_COMMANDS = [
    "goodbye jarvis",
    "stop listening",
    "go to sleep",
    "return to standby"
]

# These commands shut down the entire voice assistant.

SHUTDOWN_COMMANDS = [
    "shutdown jarvis",
    "exit jarvis",
    "quit jarvis"
]



def normalize_command(command):
    """
    Normalize speech transcripts while preserving the original
    meaning as much as possible.
    """
    import re

    text = command.lower().strip()

    # Remove punctuation.
    text = re.sub(r"[^\w\s]", "", text)

    # Normalize common Vosk transcription variations.
    text = re.sub(r"\bgood\s+bye\b", "goodbye", text)
    text = re.sub(r"\bshut\s+down\b", "shutdown", text)

    # Normalize whitespace.
    text = re.sub(r"\s+", " ", text).strip()

    return text


def get_command_action(command):
    """
    Identify local voice-control commands.

    Only explicit phrases trigger standby or shutdown.
    This prevents ordinary questions from accidentally
    closing the assistant.
    """
    normalized = normalize_command(command)

    # Handle common Vosk misrecognition of "Jarvis" as "jobs".
    words = normalized.split()

    if words and words[-1] == "jobs":
        words[-1] = "jarvis"

    normalized = " ".join(words)

    END_COMMANDS = {
        "goodbye jarvis",
        "goodbye",
        "stop listening",
        "go to sleep",
        "return to standby",
    }

    SHUTDOWN_COMMANDS = {
        "shutdown jarvis",
        "shutdown",
        "exit jarvis",
        "quit jarvis",
    }

    if normalized in END_COMMANDS:
        return "standby"

    if normalized in SHUTDOWN_COMMANDS:
        return "shutdown"

    return None


def acknowledge_and_listen(model, engine):

    speak(
        engine,
        model,
        "Yes, I'm listening.",
        allow_interruption=False
    )

    discard_audio_for(
        AUDIO_GUARD_TIME,
        engine
    )

    return listen_for_command(
        model,
        engine,
        timeout=COMMAND_TIMEOUT
    )


# ==========================================
# V5 NATURAL CONVERSATION
# ==========================================

def run_conversation(model, engine, first_command):

    """
    Keeps JARVIS in an active conversation after
    the initial wake word.

    The user can ask follow-up questions without
    repeating Hey JARVIS.
    """

    command = first_command

    print("\n[V5] Natural conversation started.")

    while True:

        if not command:

            speak(
                engine,
                model,
                "I didn't hear a command. "
                "Returning to standby.",
                allow_interruption=False
            )

            return "standby"

        print("\nYOU:", command)

        action = get_command_action(command)

        # ----------------------------------
        # END CURRENT CONVERSATION
        # ----------------------------------

        if action == "standby":

            speak(
                engine,
                model,
                "Alright. I'll return to standby. "
                "Say Hey JARVIS whenever you need me.",
                allow_interruption=False
            )

            return "standby"

        # ----------------------------------
        # SHUT DOWN JARVIS
        # ----------------------------------

        if action == "shutdown":

            speak(
                engine,
                model,
                "Goodbye. JARVIS is shutting down.",
                allow_interruption=False
            )

            return "shutdown"

        # ----------------------------------
        # PROCESS USER REQUEST
        # ----------------------------------

        print("\nJARVIS is thinking...")

        # Discard audio captured while the backend
        # was processing the previous request.
        clear_audio_queue()

        reply = ask_jarvis(command)

        # ----------------------------------
        # SPEAK RESPONSE
        # ----------------------------------

        interrupted = speak(
            engine,
            model,
            reply,
            allow_interruption=True
        )

        # ----------------------------------
        # HANDLE INTERRUPTION
        # ----------------------------------

        if interrupted:

            print(
                "\nJARVIS has stopped speaking. "
                "Waiting for your new command..."
            )

            command = acknowledge_and_listen(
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

                return "standby"

            # Process the new command in this
            # same conversation.
            continue

        # ----------------------------------
        # V5: FOLLOW-UP LISTENING
        # ----------------------------------

        print(
            "\n[CONVERSATION ACTIVE] "
            "You can ask another question without "
            "saying Hey JARVIS."
        )

        command = listen_for_command(
            model,
            engine,
            timeout=CONVERSATION_IDLE_TIMEOUT,
            prompt="[CONVERSATION] Listening for your follow-up..."
        )

        # If no speech is detected within the idle
        # timeout, the conversation ends.
        if not command:

            speak(
                engine,
                model,
                "I'll return to standby now. "
                "Say Hey JARVIS whenever you need me.",
                allow_interruption=False
            )

            return "standby"

        # The next loop iteration processes the
        # follow-up without requiring a wake word.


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

    engine = None
    stream = None

    try:

        engine = initialize_voice()

        print("JARVIS voice ready.")

        print("\n================================")
        print("      JARVIS VOICE MODE V5")
        print("================================")

        print("Wake word: Hey JARVIS")
        print("Follow-ups: No wake word required")
        print("Conversation idle timeout: 20 seconds")
        print("Interruption: Say Hey JARVIS while speaking")
        print("End conversation: Goodbye JARVIS")
        print("Shutdown: Shutdown JARVIS")
        print("Microphone: Laptop microphone")
        print("Output: Windows default audio device")
        print("Press Ctrl+C to stop.\n")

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

        # ==================================
        # MAIN STATE LOOP
        # ==================================

        while True:

            # ----------------------------------
            # STATE 1: STANDBY
            # ----------------------------------

            wait_for_wake_word(model, engine)

            clear_audio_queue()

            # ----------------------------------
            # STATE 2: ACKNOWLEDGE AND LISTEN
            # ----------------------------------

            command = acknowledge_and_listen(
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

                continue

            # ----------------------------------
            # STATE 3: NATURAL CONVERSATION
            # ----------------------------------

            result = run_conversation(
                model,
                engine,
                command
            )

            if result == "shutdown":
                break

            # Otherwise return to standby and wait
            # for the next wake phrase.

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

        if engine is not None:

            try:
                stop_speaking(engine)
                engine.endLoop()

            except Exception:
                pass

        clear_audio_queue()

        print("JARVIS voice session ended.")


if __name__ == "__main__":
    start_voice_assistant()
