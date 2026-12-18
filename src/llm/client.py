"""Step 10: one small LLM client for the whole project.

- Provider is chosen in .env:  LLM_PROVIDER=ollama (default, free, local) or claude (needs ANTHROPIC_API_KEY)
- Output is FORCED into a JSON schema and then VALIDATED with pydantic. Invalid output = error, never guessed.
- Every call is logged to agent.llm_calls (tokens, time, cost, success).
"""
import json
import os
import time
from typing import TypeVar

import httpx
import psycopg
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("LLM_MODEL") or {"ollama": "llama3.1:8b", "claude": "claude-haiku-5-5"}[PROVIDER]

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


def _log(purpose, prompt_version, in_tok, out_tok, ms, ok, error=None):
    try:
        with psycopg.connect(DATABASE_URL) as conn:
            conn.execute(
                """insert into agent.llm_calls (purpose, provider, model, prompt_version, input_tokens,
                   output_tokens, duration_ms, ok, error) values (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (purpose, PROVIDER, MODEL, prompt_version, in_tok, out_tok, ms, ok, error))
    except psycopg.Error:
        pass                                   # logging must never break the actual work


def _ollama(system: str, user: str, schema: dict) -> tuple[str, int, int]:
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=180, json={
        "model": MODEL,
        "stream": False,
        "format": schema,                      # Ollama constrains the output to this JSON schema
        "options": {"temperature": 0},         # same input -> same answer (important for evaluation)
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    })
    r.raise_for_status()
    d = r.json()
    return d["message"]["content"], d.get("prompt_eval_count"), d.get("eval_count")


def _claude(system: str, user: str, schema: dict) -> tuple[str, int, int]:
    key = os.environ["ANTHROPIC_API_KEY"]
    r = httpx.post("https://api.anthropic.com/v1/messages", timeout=120,
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                   json={"model": MODEL, "max_tokens": 600, "temperature": 0, "system": system,
                         "messages": [{"role": "user", "content":
                                       f"{user}\n\nAnswer with JSON only, matching this schema:\n"
                                       f"{json.dumps(schema)}"}]})
    r.raise_for_status()
    d = r.json()
    text = "".join(b.get("text", "") for b in d["content"])
    text = text.strip().removeprefix("```json").removesuffix("```").strip()
    return text, d["usage"]["input_tokens"], d["usage"]["output_tokens"]


def chat_json(system: str, user: str, model_cls: type[T], purpose: str, prompt_version: str) -> T:
    """Ask the LLM, force + validate structured output, log the call."""
    schema = model_cls.model_json_schema()
    start = time.monotonic()
    in_tok = out_tok = None
    try:
        call = _ollama if PROVIDER == "ollama" else _claude
        text, in_tok, out_tok = call(system, user, schema)
        result = model_cls.model_validate_json(text)        # <- pydantic checks every field
    except (httpx.HTTPError, ValidationError, KeyError, json.JSONDecodeError) as err:
        _log(purpose, prompt_version, in_tok, out_tok, int((time.monotonic() - start) * 1000),
             False, f"{type(err).__name__}: {str(err)[:300]}")
        raise LLMError(f"{type(err).__name__}: {str(err)[:200]}") from err
    _log(purpose, prompt_version, in_tok, out_tok, int((time.monotonic() - start) * 1000), True)
    return result
