import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from openai import APIError, OpenAI
from pydantic import BaseModel, Field

from . import db
from .agent import run_agent

logging.basicConfig(level=logging.INFO)
# Vercel only allows writing under /tmp
DB_PATH = os.getenv("DB_PATH") or ("/tmp/shop.db" if os.getenv("VERCEL") else "data/shop.db")
PAGE = Path(__file__).parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(app):
    db.seed(DB_PATH)
    yield


app = FastAPI(title="Data Analyst Agent", lifespan=lifespan)


@app.exception_handler(APIError)
def provider_error(request, error: APIError):
    message = {429: "The model's usage limit was reached. Wait a minute and try again.",
               401: "The API key was rejected. Check LLM_API_KEY.",
               404: "Model not found. Check CHAT_MODEL."}.get(
        getattr(error, "status_code", None),
        "The model service did not respond. Check the server logs and your settings.")
    return JSONResponse({"detail": message}, status_code=502)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(PAGE)


@app.get("/schema")
def database_overview():
    db.seed(DB_PATH)
    return db.overview(DB_PATH)


def get_llm():
    key, model = os.getenv("LLM_API_KEY"), os.getenv("CHAT_MODEL")
    if not (key and model):
        raise HTTPException(500, "Set LLM_API_KEY and CHAT_MODEL")
    return OpenAI(api_key=key, base_url=os.getenv("LLM_BASE_URL") or None), model


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


@app.post("/ask")
def ask(body: Question, llm=Depends(get_llm)):
    client, model = llm
    db.seed(DB_PATH)
    return run_agent(client, model, DB_PATH, body.question)
