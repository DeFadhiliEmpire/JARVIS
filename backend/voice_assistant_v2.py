
import json
import queue
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyttsx3
import requests
import sounddevice as sd

from vosk import Model, KaldiRecognizer


# =======================================
# CONFIGURATION
# =======================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "vosk-model-small-en-us-0.15"

API_URL = "http://127.0.0.1:8000/chat"
SESSION_ID = "jarvis-voice-session"

SAMPLE_RATE = 16000
CHANNELS = 1
MICROPHONE_DEVICE = 1
BLOCK_SIZE = 4000

# Initial voice activity threshold.
# We will calibrate this after testing.
VAD_THRESHOLD = 120

# Require two consecutive audio blocks to detect speech.
VAD_REQUIRED_BLOCKS = 2

audio_queue = queue.Queue(maxsize=100)


# =======================================
# LOAD VOSK
# =======================================

print("Loading JARVIS speech recognition...")

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Vosk model not found: {MODEL_PATH}"
    )

model = Model(str(MODEL_PATH))

print("Speech recognition ready.")


# =======================================
# MICROPHONE CALLBACK
# =======================================

def audio_callback(indata, frames, time_info, status):

    if status:
        print("\nMicrophone status:", status)

    audio_data = bytes(indata)

    try:
        audio_queue.put_nowait(audio_data)

    except queue.Full:
        # Remove the oldest audio block.
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            pass

        try:
            audio_queue.put_nowait(audio_data)
        except queue.Full:
            pass


# =======================================
# AUDIO ANALYSIS
# =======================================

def calculate_rms(audio_data):

    samples = np.frombuffer(
        audio_data,
        dtype=np.int16
    ).astype(np.float32)

    if len(samples) == 0:
        return 0

    return float(
        np.sqrt(np.mean(samples ** 2))
    )


def clear_audio_queue():

    while True:
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            break


# =======================================
# BACKEND COMMUNICATION
# =======================================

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


# =======================================
# SPEECH RECOGNITION
# =======================================

def create_recognizer():

    recognizer = KaldiRecognizer(
        model,
        SAMPLE_RATE
    )

    recognizer.SetWords(True)
    recognizer.SetPartialWords(True)

    return recognizer


# =======================================
# MAIN VOICE ASSISTANT
# =======================================

def start_voice_assistant():

    global audio_queue

    recognizer = create_recognizer()

    # Keep backend requests away from the audio loop.
    executor = ThreadPoolExecutor(max_workers=1)

    active_future = None
    pending_commands = deque()

    last_partial = ""

    speaking = False
    running = True

    # Used to detect speech while JARVIS is speaking.
    speech_candidate = deque(maxlen=VAD_REQUIRED_BLOCKS)
    consecutive_voice_blocks = 0

    # ===================================
    # INITIALIZE SPEECH ENGINE
    # ===================================

    print("Initializing JARVIS voice...")

    engine = pyttsx3.init()

    engine.setProperty("rate", 175)
    engine.setProperty("volume", 1.0)

    voices = engine.getProperty("voices")

    if voices:
        engine.setProperty("voice", voices[0].id)

    # Use an external event loop.
    # This lets the main thread control playback.
    engine.startLoop(False)

    print("JARVIS voice ready.")

    # ===================================
    # SPEECH RECOGNITION HELPER
    # ===================================

    def recognize_audio(audio_data):

        nonlocal last_partial

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(
                recognizer.Result()
            )

            text = result.get("text", "").strip()

            last_partial = ""

            if text:
                return text

        else:

            partial = json.loads(
                recognizer.PartialResult()
            )

            partial_text = partial.get(
                "partial", ""
            ).strip()

            if partial_text and partial_text != last_partial:

                print(
                    f"\rListening: {partial_text}",
                    end="",
                    flush=True
                )

                last_partial = partial_text

        return None

    # ===================================
    # HANDLE RECOGNIZED COMMANDS
    # ===================================

    def handle_command(command):

        nonlocal running

        command = command.strip()

        if not command:
            return

        print("\n\nYOU:", command)

        exit_commands = [
            "goodbye jarvis",
            "stop listening",
            "exit jarvis",
            "shutdown jarvis"
        ]

        if command.lower() in exit_commands:

            print("Shutting down JARVIS...")

            running = False
            return

        pending_commands.append(command)

    # ===================================
    # START MICROPHONE
    # ===================================

    clear_audio_queue()

    print("\n================================")
    print("      JARVIS VOICE MODE V2")
    print("================================")

    print("Listening for your commands...")
    print("You can interrupt JARVIS while it speaks.")
    print("Say 'Goodbye JARVIS' to exit.\n")

    stream = None

    try:

        stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SIZE,
            device=MICROPHONE_DEVICE,
            dtype="int16",
            channels=CHANNELS,
            callback=audio_callback
        )

        stream.start()

        # ===================================
        # MAIN EVENT LOOP
        # ===================================

        while running:

            # Keep the speech engine responsive.
            engine.iterate()

            # Check whether speech playback finished.
            if speaking and not engine.isBusy():

                speaking = False

                print("\nJARVIS finished speaking.")

                recognizer.Reset()
                last_partial = ""

                speech_candidate.clear()
                consecutive_voice_blocks = 0

            # ===================================
            # CHECK BACKEND RESPONSE
            # ===================================

            if active_future is not None:

                if active_future.done():

                    try:
                        reply = active_future.result()

                    except Exception as error:
                        print("\nResponse error:", error)
                        reply = "I encountered an unexpected error."

                    active_future = None

                    if reply:

                        print("\nJARVIS:", reply)

                        engine.say(reply)

                        speaking = True

            # ===================================
            # PROCESS PENDING COMMANDS
            # ===================================

            if (
                not speaking
                and active_future is None
                and pending_commands
            ):

                command = pending_commands.popleft()

                print("\nJARVIS is thinking...")

                active_future = executor.submit(
                    ask_jarvis,
                    command
                )

            # ===================================
            # RECEIVE MICROPHONE AUDIO
            # ===================================

            try:

                audio_data = audio_queue.get(
                    timeout=0.01
                )

            except queue.Empty:
                continue

            # ===================================
            # INTERRUPT DETECTION
            # ===================================

            if speaking:

                rms = calculate_rms(audio_data)

                print(f"\rMic level while JARVIS speaks: {rms:.0f}", end="", flush=True)

                speech_candidate.append(audio_data)

                if rms >= VAD_THRESHOLD:

                    consecutive_voice_blocks += 1

                else:

                    consecutive_voice_blocks = 0
                    speech_candidate.clear()

                if consecutive_voice_blocks >= VAD_REQUIRED_BLOCKS:

                    print(
                        "\n\nYOU started speaking. "
                        "Interrupting JARVIS..."
                    )

                    # Stop speech on the same thread
                    # that controls the speech engine.
                    engine.stop()

                    speaking = False

                    recognizer.Reset()
                    last_partial = ""

                    # Replay the buffered user audio.
                    buffered_audio = list(
                        speech_candidate
                    )

                    speech_candidate.clear()
                    consecutive_voice_blocks = 0

                    for chunk in buffered_audio:

                        command = recognize_audio(chunk)

                        if command:
                            handle_command(command)

                        if not running:
                            break

            else:

                # Normal microphone recognition.
                command = recognize_audio(audio_data)

                if command:
                    handle_command(command)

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
            engine.endLoop()
        except Exception:
            pass

        executor.shutdown(
            wait=False,
            cancel_futures=True
        )

        clear_audio_queue()

        print("JARVIS voice session ended.")


# =======================================
# RUN
# =======================================

if __name__ == "__main__":
    start_voice_assistant()
