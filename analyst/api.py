"""HTTP API: POST /ask {"question": "...", "history": [...]} and POST /feedback {"event_id": "...", "helpful": true}"""
import hmac
import os
import uuid
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from analyst import agent, semantic, usage
from analyst.config import DB_PATH, load_env, model_name
from analyst.limits import RateLimit
from analyst.llm import ModelError, OpenAIModel

app = FastAPI(title="Sales Data Governed Analyst: AI analyst for Footwear Retail and Wholesale",
              description="Ask a business question in plain English; get checked, read-only SQL and the answer.")


class PriorTurn(BaseModel):
    question: str = Field(min_length=1, max_length=agent.MAX_QUESTION)
    sql: str = Field(min_length=1, max_length=agent.MAX_HISTORY_SQL)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=agent.MAX_QUESTION)
    history: list[PriorTurn] = Field(default_factory=list, max_length=agent.MAX_HISTORY)   # earlier turns, oldest first
    session: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{1,64}$")             # groups a conversation in the log


class Feedback(BaseModel):
    event_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    helpful: bool
    reason: Literal[tuple(usage.REASONS)] | None = None
    comment: str = Field(default="", max_length=usage.MAX_COMMENT)


@lru_cache(maxsize=1)
def get_model():
    load_env()
    try:
        return OpenAIModel(model_name())
    except ModelError as exc:
        raise HTTPException(503, str(exc)) from exc


limiter = RateLimit(calls=30, seconds=60)
LOCAL_NAMES = {"localhost", "127.0.0.1", "::1"}


def guard(request: Request, authorization: str = Header(default="")) -> None:
    """A shared token (set SEQUELAGENT_API_TOKEN) or else local requests only, and a limit on how often the model can be called."""
    token = os.environ.get("SEQUELAGENT_API_TOKEN", "")
    if not token and request.url.hostname not in LOCAL_NAMES:
        raise HTTPException(403, "Set SEQUELAGENT_API_TOKEN to use the API from another address")
    if token and not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Missing or wrong token")
    if not limiter.allow():
        raise HTTPException(429, "Too many questions: wait a minute")


@app.get("/health")
def health():
    return {"ok": DB_PATH.exists()}


@app.get("/metrics")
def metrics():
    return semantic.layer()["metrics"]


@app.post("/ask", dependencies=[Depends(guard)])
def ask(body: Question, model=Depends(get_model)):
    try:
        answer = agent.ask(body.question, model, history=[agent.Turn(t.question, t.sql) for t in body.history])
    except ModelError as exc:
        raise HTTPException(502, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc
    event_id = usage.record(answer, body.session or uuid.uuid4().hex, "api", model.model)
    return answer.to_dict() | {"event_id": event_id}


@app.post("/feedback", dependencies=[Depends(guard)])
def feedback(body: Feedback):
    load_env()
    if not usage.rate(body.event_id, body.helpful, body.reason, body.comment):
        raise HTTPException(404, "No such question in the usage log")
    return {"saved": True}
