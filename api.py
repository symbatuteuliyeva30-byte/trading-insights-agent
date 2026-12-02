"""
api.py - puts the agent online (part 4 of the Agent Builder Day guide).

One route: POST /run
  body:    {"input": "Summarise trading for the week starting 2020-11-23"}
  header:  x-api-key: <your AGENT_API_KEY>
  returns: {"output": "...", "verification": {...}}

Run locally:  uvicorn api:app --reload
"""

import os
import secrets

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from agent import run_agent

load_dotenv()

app = FastAPI(title="Trading Insights Agent", version="1.0.0")


class RunRequest(BaseModel):
    input: str


class RunResponse(BaseModel):
    output: str
    verification: dict | None = None


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/run", response_model=RunResponse)
async def run(request: RunRequest, x_api_key: str | None = Header(default=None)) -> RunResponse:
    expected = os.environ.get("AGENT_API_KEY")
    if not expected or not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    if not request.input.strip():
        raise HTTPException(status_code=400, detail="Input is empty")
    result = await run_agent(request.input)
    return RunResponse(**result)
