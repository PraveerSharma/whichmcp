"""Thin SubQ Savant client.

Uses the OpenAI SDK against SubQ's compatible endpoint. Details follow docs.subq.ai:
- Model `subq-savant-1.4`, base URL https://api.subq.ai/v1, 4M-token window shared by input and output.
- Temperature is fixed at 1, so we never send it.
- Use `max_tokens`, never `max_completion_tokens`. Keep it above 16K, since reasoning tokens count toward it.
- 429 responses carry no Retry-After header, so we back off with jitter ourselves.
- `content: null` with finish_reason "length" means reasoning used up the budget.
"""
from __future__ import annotations

import json
import os
import random
import sys
import time

BASE_URL = os.environ.get("SUBQ_BASE_URL", "https://api.subq.ai/v1")
MODEL = os.environ.get("SUBQ_MODEL", "subq-savant-1.4")


class SavantError(RuntimeError):
    pass


def have_key() -> bool:
    return bool(os.environ.get("SUBQ_API_KEY"))


def complete(system: str, user: str, schema: dict | None = None, max_tokens: int = 64_000,
             reasoning_effort: str = "high", retries: int = 6, cache_key: str | None = None) -> dict:
    """One Savant request. Returns {"text", "usage", "finish_reason", "seconds"}."""
    from openai import APIStatusError, OpenAI

    client = OpenAI(api_key=os.environ["SUBQ_API_KEY"], base_url=BASE_URL, timeout=1800, max_retries=0)
    kwargs = dict(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        stream=True,
        stream_options={"include_usage": True},
    )
    if schema:
        kwargs["response_format"] = {"type": "json_schema",
                                     "json_schema": {"name": "answer", "schema": schema, "strict": True}}
    if cache_key:
        kwargs["extra_body"] = {"prompt_cache_key": cache_key}

    for attempt in range(retries):
        t0 = time.time()
        try:
            stream = client.chat.completions.create(**kwargs)
            text, usage, finish, first = [], None, None, None
            for chunk in stream:
                if chunk.usage:
                    usage = chunk.usage.model_dump()
                for ch in chunk.choices or []:
                    if ch.delta and ch.delta.content:
                        if first is None:
                            first = time.time() - t0
                            print(f"[savant] first token after {first:.1f}s", file=sys.stderr)
                        text.append(ch.delta.content)
                    if ch.finish_reason:
                        finish = ch.finish_reason
            out = "".join(text)
            if not out and finish == "length":
                raise SavantError("reasoning used the whole max_tokens budget; raise max_tokens "
                                  "or use reasoning_effort=low")
            return {"text": out, "usage": usage, "finish_reason": finish,
                    "seconds": round(time.time() - t0, 1), "ttft": first}
        except APIStatusError as e:
            body = getattr(e, "body", None) or {}
            code = (body.get("error") or {}).get("code") if isinstance(body, dict) else None
            if e.status_code == 429 or code in ("rate_limit_exceeded", "model_rejected_request"):
                wait = min(90, 2 ** attempt * 5) + random.uniform(0, 3)
                print(f"[savant] {e.status_code} {code}; retrying in {wait:.0f}s", file=sys.stderr)
                time.sleep(wait)
                continue
            if code == "context_length_exceeded":
                raise SavantError("prompt + max_tokens is over 4M tokens; rebuild the corpus with a "
                                  "smaller --budget") from e
            raise
    raise SavantError("gave up after repeated 429s")


def parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)
