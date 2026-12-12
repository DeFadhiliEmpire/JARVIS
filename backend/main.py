
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import requests
from desktop_controller import handle_desktop_command

from database import (
    initialize_database,
    save_message,
    get_conversation_history,
    get_all_sessions
)

from research_agent import research_topic
from ai_engine import ask_jarvis
from project_ai import answer_project_question
from project_awareness import AUTHORIZED_PROJECTS


app = FastAPI(
    title="JARVIS",
    description="Personal AI Desktop Assistant",
    version="1.1.0"
)

initialize_database()


# ============================================================
# REQUEST MODELS
# ============================================================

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


class ProjectQuestionRequest(BaseModel):

    question: str = Field(
        min_length=3,
        max_length=1000
    )

    project_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=50
    )

    max_files: int = Field(
        default=3,
        ge=1,
        le=5
    )


# ============================================================
# HOME
# ============================================================

@app.get("/")
def home():

    return {
        "success": True,
        "assistant": "JARVIS",
        "status": "online",
        "version": "1.1.0"
    }


# ============================================================
# HEALTH CHECK
# ============================================================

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


# ============================================================
# NORMAL CHAT
# ============================================================


# ============================================================
# NORMAL CHAT + DESKTOP CONTROL
# ============================================================

@app.post("/chat")
def chat(request: ChatRequest):

    try:

        # Retrieve previous conversation.
        history = get_conversation_history(
            request.session_id,
            limit=10
        )

        # ----------------------------------------------------
        # STEP 1: CHECK FOR AN APPROVED DESKTOP ACTION
        # ----------------------------------------------------

        desktop_result = handle_desktop_command(
         request.message,
         session_id=request.session_id,
       )

        if desktop_result is not None:

            # The desktop controller has already attempted
            # the requested operation.
            reply = desktop_result["message"]

            # ------------------------------------------------
            # STEP 2: SAVE CONVERSATION
            # ------------------------------------------------

            save_message(
                request.session_id,
                "user",
                request.message
            )

            save_message(
                request.session_id,
                "assistant",
                reply
            )

            # ------------------------------------------------
            # STEP 3: RETURN ACTION RESULT
            # ------------------------------------------------

            return {
                "success": True,
                "assistant": "JARVIS",
                "mode": "desktop_control",
                "session_id": request.session_id,
                "reply": reply,
                "action": {
                    "type": desktop_result["action"],
                    "success": desktop_result["success"],
                    "application": desktop_result["application"],
                    "details": desktop_result["details"]
                }
            }

        # ----------------------------------------------------
        # STEP 4: NORMAL AI CONVERSATION
        # ----------------------------------------------------

        reply = ask_jarvis(
            request.message,
            history=history
        )

        save_message(
            request.session_id,
            "user",
            request.message
        )

        save_message(
            request.session_id,
            "assistant",
            reply
        )

        return {
            "success": True,
            "assistant": "JARVIS",
            "mode": "chat",
            "session_id": request.session_id,
            "reply": reply
        }

    except RuntimeError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    except Exception as error:

        print(f"Chat error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An unexpected chat error occurred."
        )



# ============================================================
# PROJECT-AWARE QUESTIONS
# ============================================================

@app.post("/project-question")
def project_question(request: ProjectQuestionRequest):

    try:

        # Validate explicitly requested project.
        if (
            request.project_name is not None
            and request.project_name not in AUTHORIZED_PROJECTS
        ):

            raise HTTPException(
                status_code=400,
                detail="This project is not authorized."
            )

        # Retrieve project context and generate an
        # evidence-based answer using the local AI model.
        result = answer_project_question(
            question=request.question,
            project_name=request.project_name,
            max_files=request.max_files
        )

        # A failed retrieval or answer must not be
        # presented as a successful project analysis.
        if not result.get("success", False):

            return result

        return {
            "success": True,
            "assistant": "JARVIS",
            "mode": "project_awareness",
            **result
        }

    except HTTPException:

        raise

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except RuntimeError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

    except Exception as error:

        print(f"Project AI error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An unexpected project analysis error occurred."
        )


# ============================================================
# CONVERSATION SESSIONS
# ============================================================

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


# ============================================================
# WEB RESEARCH
# ============================================================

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
    
    