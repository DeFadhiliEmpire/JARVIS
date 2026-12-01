
import requests

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3:1.7b"

SYSTEM_PROMPT = """
You are JARVIS, a personal desktop AI assistant.

Your personality:
- Intelligent, professional and respectful.
- Clear and concise.
- Helpful with programming and technology.
- Address the user as your operator.

You assist with research, learning, coding,
productivity and desktop tasks.

Never claim to have performed an action
unless it was actually completed.
"""

def ask_jarvis(message, history=None):

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    if history:
        messages.extend(history)

    messages.append({
        "role": "user",
        "content": message
    })

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL,
            "messages": messages,
            "stream": False
        },
        timeout=180
    )

    response.raise_for_status()

    data = response.json()

    return data["message"]["content"]
