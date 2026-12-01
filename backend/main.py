
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware

from ai_engine import ask_jarvis

app = FastAPI(title="JARVIS AI Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str

@app.get("/")
def home():
    return {
        "success": True,
        "message": "JARVIS is online."
    }

@app.post("/chat")
def chat(request: ChatRequest):

    try:
        reply = ask_jarvis(request.message)

        return {
            "success": True,
            "assistant": "JARVIS",
            "reply": reply
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
