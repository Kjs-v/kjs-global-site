"""One small door to any LLM provider. Koko calls `chat()`; it doesn't know or care
which company answers. Switch with LLM_PROVIDER / LLM_MODEL in .env (backlog D4)."""

import asyncio
import json
import logging
from typing import NamedTuple

import httpx

from app.core.config import settings
from app.core.config.ini import cfg

log = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    pass


# The whole call, not each step: nginx gives up after 60 s, and a visitor who sees an error resubmits
# (a duplicate lead). After koko.ini timeout_seconds (25) we answer "please use the form / WhatsApp" instead.


def _http_timeout() -> httpx.Timeout:
    return httpx.Timeout(cfg().koko.http_timeout_seconds, connect=5)


async def chat(system: str, messages: list[dict], max_tokens: int | None = None) -> str:
    max_tokens = max_tokens or cfg().koko.max_tokens  # config/koko.ini
    provider = settings.LLM_PROVIDER
    if provider == "groq":
        call = _openai_compatible(
            "https://api.groq.com/openai/v1/chat/completions",
            settings.GROQ_API_KEY,
            system,
            messages,
            max_tokens,
        )
    elif provider == "anthropic":
        call = _anthropic(system, messages, max_tokens)
    else:
        raise LLMUnavailable(f"LLM provider '{provider}' is not configured")
    try:
        return await asyncio.wait_for(call, cfg().koko.timeout_seconds)
    except asyncio.TimeoutError as e:
        log.warning("llm.call_failed", extra={"provider": provider, "reason": "total timeout"})
        raise LLMUnavailable("timeout") from e


async def _openai_compatible(url: str, key: str, system: str, messages: list[dict], max_tokens: int) -> str:
    if not key:
        raise LLMUnavailable("missing API key")
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "system", "content": system}, *messages],
        "max_tokens": max_tokens,
        "temperature": cfg().koko.temperature,
    }
    try:
        async with httpx.AsyncClient(timeout=_http_timeout()) as client:
            r = await client.post(url, json=payload, headers={"Authorization": f"Bearer {key}"})
        r.raise_for_status()
        return (r.json()["choices"][0]["message"]["content"] or "").strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as e:  # ValueError: not JSON
        log.warning("llm.call_failed", extra={"provider": settings.LLM_PROVIDER, "reason": str(e)[:300]})
        raise LLMUnavailable(str(e)) from e


async def _anthropic(system: str, messages: list[dict], max_tokens: int) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise LLMUnavailable("missing API key")
    try:
        async with httpx.AsyncClient(timeout=_http_timeout()) as client:
            r = await client.post(
                "https://api.anthropic.com/v1/messages",
                json={
                    "model": settings.LLM_MODEL,
                    "system": system,
                    "messages": messages,
                    "max_tokens": max_tokens,
                },
                headers={"x-api-key": settings.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"},
            )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"]).strip()
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
        log.warning("llm.call_failed", extra={"provider": "anthropic", "reason": str(e)[:300]})
        raise LLMUnavailable(str(e)) from e


# ---------- Picking an action (KJS Bot, services/bot_ai.py) ----------


class Picked(NamedTuple):
    """What the AI answered: actions of the list it was given ([(name, values)]), or plain `text`. The caller checks
    both: a model can invent an action or leave out a value. Neither: it wrote an action Groq could not read."""

    text: str
    calls: list[tuple[str, dict]]
    tokens: int


async def pick(
    system: str,
    messages: list[dict],
    tools: list[dict],
    *,
    key: str,
    model: str,
    max_tokens: int,
    timeout_seconds: float,
) -> Picked:
    """One question to Groq with a list of actions ({name, description, parameters}).
    Its own key and limits, never Koko's. Raises LLMUnavailable when there is no usable answer."""
    if not key:
        raise LLMUnavailable("missing API key")
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, *messages],
        "max_tokens": max_tokens,
        "temperature": 0,  # the same question gives the same action
    }
    if tools:
        payload["tools"] = [{"type": "function", "function": t} for t in tools]
        payload["tool_choice"] = "auto"
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = (
            "low"  # these models think first; picking from a short list needs little
        )
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds, connect=5)) as client:
            r = await asyncio.wait_for(
                client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {key}"},
                ),
                timeout_seconds,
            )
        if r.status_code == 400 and "failed_generation" in (r.json().get("error") or {}):
            log.warning("llm.pick_unreadable")  # an invented action or a broken value: the AI itself is up
            return Picked("", [], 0)
        r.raise_for_status()
        data = r.json()
        message = data["choices"][0]["message"]
        tokens = int((data.get("usage") or {}).get("total_tokens") or 0)
        calls = []
        for call in message.get("tool_calls") or []:
            args = json.loads(call["function"].get("arguments") or "{}")
            calls.append((str(call["function"]["name"]), args if isinstance(args, dict) else {}))
        return Picked("" if calls else (message.get("content") or "").strip(), calls, tokens)
    except (
        asyncio.TimeoutError,
        httpx.HTTPError,
        KeyError,
        IndexError,
        ValueError,
        TypeError,
        AttributeError,
    ) as e:
        # The status only: an error answer can repeat what the person typed, which must not reach the logs
        status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
        log.warning("llm.pick_failed", extra={"reason": type(e).__name__, "status": status})
        raise LLMUnavailable(type(e).__name__) from e
