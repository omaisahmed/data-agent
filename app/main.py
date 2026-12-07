import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from openai import OpenAI
from pydantic import BaseModel, Field

from . import db
from .agent import run_agent

logging.basicConfig(level=logging.INFO)
DB_PATH = os.getenv("DB_PATH", "data/shop.db")


@asynccontextmanager
async def lifespan(app):
    db.seed(DB_PATH)
    yield


app = FastAPI(title="Data Analyst Agent", lifespan=lifespan)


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
    return run_agent(client, model, DB_PATH, body.question)
