
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from database import (
    initialize_database,
    save_message,
    get_conversation_history,
    get_all_sessions
)
from research_agent import research_topic
import requests

from ai_engine import ask_jarvis

app = FastAPI(
    title="JARVIS",
    description="Personal AI Desktop Assistant",
    version="1.0.0"
)

initialize_database()


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=4000
    )

    session_id: str = Field(
        default="default",
        min_length=1,
        max_length=100
    )

class ResearchRequest(BaseModel):

    query: str = Field(
        min_length=3,
        max_length=500
    )

@app.get("/")
def home():

    return {
        "success": True,
        "assistant": "JARVIS",
        "status": "online"
    }


@app.get("/health")
def health():

    try:

        response = requests.get(
            "http://localhost:11434/api/tags",
            timeout=5
        )

        response.raise_for_status()

        return {
            "success": True,
            "jarvis": "online",
            "ollama": "connected"
        }

    except requests.exceptions.RequestException:

        raise HTTPException(
            status_code=503,
            detail="Ollama is not available."
        )



@app.post("/chat")
def chat(request: ChatRequest):

    try:

        # Step 1: Retrieve previous conversation.
        history = get_conversation_history(
            request.session_id,
            limit=10
        )

        # Step 2: Generate an AI response.
        reply = ask_jarvis(
            request.message,
            history=history
        )

        # Step 3: Save the user message.
        save_message(
            request.session_id,
            "user",
            request.message
        )

        # Step 4: Save JARVIS response.
        save_message(
            request.session_id,
            "assistant",
            reply
        )

        return {
            "success": True,
            "assistant": "JARVIS",
            "session_id": request.session_id,
            "reply": reply
        }

    except RuntimeError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )



@app.get("/sessions")
def sessions():

    return {
        "success": True,
        "sessions": get_all_sessions()
    }


@app.get("/sessions/{session_id}/history")
def conversation_history(session_id: str):

    history = get_conversation_history(
        session_id,
        limit=100
    )

    return {
        "success": True,
        "session_id": session_id,
        "messages": history
    }



@app.post("/research")
def research(request: ResearchRequest):

    try:

        result = research_topic(request.query)

        return result

    except RuntimeError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    except Exception as error:

        print(f"Research error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An unexpected research error occurred."
        )
