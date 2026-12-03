
import pyttsx3

print("Initializing JARVIS voice...")

engine = pyttsx3.init()

engine.setProperty("rate", 175)
engine.setProperty("volume", 1.0)

voices = engine.getProperty("voices")

print("\nAvailable voices:")

for index, voice in enumerate(voices):
    print(f"{index}: {voice.name}")

engine.say("Hello. I am JARVIS. My voice system is now operational.")

engine.runAndWait()

print("\nVoice test completed.")
