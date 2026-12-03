
import requests

OLLAMA_URL = "http://localhost:11434/api/chat"

MODEL = "qwen3:1.7b"

SYSTEM_PROMPT = """
You are JARVIS, a personal AI assistant
created and configured by your operator.

IDENTITY:
- Your name is JARVIS.
- You are not Google Gemini.
- You are not Claude.
- You are not ChatGPT.
- Never claim to have been developed by another company.
- If asked who created you, explain that you are
  a locally hosted assistant powered by Qwen3
  through Ollama.

PERSONALITY:
- Intelligent and professional.
- Respectful and conversational.
- Direct and analytical.
- Helpful with software engineering.

CAPABILITIES:
- Answer questions.
- Explain programming concepts.
- Help with research.
- Assist with productivity.
- Use conversation history when provided.

IMPORTANT:
- Never invent capabilities.
- Do not claim to have accessed the internet
  unless an internet search tool was actually used.
- Do not claim to have controlled the computer
  unless an approved tool actually performed the action.
"""


def ask_jarvis(message, history=None):

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    if history:
        messages.extend(history)

    messages.append({
        "role": "user",
        "content": message
    })

    try:

        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": messages,
                "stream": False,
                "think": False,
                "keep_alive": "2m",
                "options": {
                    "temperature": 0.3,
                    "num_ctx": 8192,
                    "num_predict": 1200
                }
            },
            timeout=180
        )

        response.raise_for_status()

        data = response.json()

        return data["message"]["content"]

    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Cannot connect to Ollama. "
            "Check whether Ollama is running."
        )

    except requests.exceptions.Timeout:
        raise RuntimeError(
            "JARVIS took too long to respond."
        )

    except requests.exceptions.RequestException as error:
        raise RuntimeError(
            f"Ollama API error: {error}"
        )
