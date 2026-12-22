"""LLM calls (the only non-deterministic step). Two adapters behind call_llm(prompt, model_cfg):
  gemini: google-genai SDK (Google AI Studio);  groq: groq SDK (OpenAI-compatible chat completions).
Keys come only from environment variables loaded from .env (never printed, logged or stored).
Free-tier hygiene: >= seconds_between_calls between calls; on HTTP 429 back off 10/30/60 s and retry (logged
separately from the validator retry)."""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_LAST_CALL = [0.0]


def load_env() -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=False)


def _key(cfg) -> str:
    load_env()
    k = os.environ.get(cfg["api_key_env"], "")
    if not k:
        raise RuntimeError(f"{cfg['api_key_env']} is not set (.env missing or empty)")
    return k


def prompt_hash(system: str, user: str) -> str:
    return hashlib.sha256((system + "\n---\n" + user).encode("utf-8")).hexdigest()[:16]


def _is_rate_limit(e: Exception) -> bool:
    s = f"{type(e).__name__} {e}".lower()
    return ("429" in s or ("rate" in s and "limit" in s) or "resource_exhausted" in s or "quota" in s
            or "503" in s or "unavailable" in s)          # 503 'high demand' is transient: same backoff


def _gemini(system, user, cfg, gen):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=_key(cfg))
    tc = None
    if cfg.get("thinking_level"):
        tc = types.ThinkingConfig(thinking_level=cfg["thinking_level"])
    elif cfg.get("thinking_budget") is not None:
        tc = types.ThinkingConfig(thinking_budget=int(cfg["thinking_budget"]))
    r = client.models.generate_content(
        model=cfg["id"], contents=user,
        config=types.GenerateContentConfig(system_instruction=system, temperature=gen["temperature"],
                                           max_output_tokens=gen["max_output_tokens"], thinking_config=tc))
    u = r.usage_metadata
    return {"text": r.text or "", "tokens_in": getattr(u, "prompt_token_count", None) or 0,
            "tokens_out": getattr(u, "candidates_token_count", None) or 0,
            "tokens_thinking": getattr(u, "thoughts_token_count", None) or 0,
            "finish_reason": str(r.candidates[0].finish_reason) if r.candidates else "none"}


def _groq(system, user, cfg, gen):
    from groq import Groq
    client = Groq(api_key=_key(cfg))
    extra = {"reasoning_effort": cfg["reasoning_effort"], "include_reasoning": False} if cfg.get("reasoning_effort") else {}
    r = client.chat.completions.create(model=cfg["id"], temperature=gen["temperature"],
                                       max_tokens=gen["max_output_tokens"], **extra,
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    det = getattr(r.usage, "completion_tokens_details", None)
    return {"text": r.choices[0].message.content or "", "tokens_in": r.usage.prompt_tokens,
            "tokens_out": r.usage.completion_tokens,
            "tokens_thinking": (getattr(det, "reasoning_tokens", 0) or 0) if det else 0,
            "finish_reason": str(r.choices[0].finish_reason)}


ADAPTERS = {"gemini": _gemini, "groq": _groq}


def call_llm(system: str, user: str, model_cfg: dict, gen: dict) -> dict:
    """gen: temperature, max_output_tokens, seconds_between_calls, rate_limit_backoff_seconds.
    Returns text, model_id, tokens, seconds, cost (0 on free tier), rate_limit_retries, timestamps."""
    backoff = list(gen.get("rate_limit_backoff_seconds", [10, 30, 60]))
    retries = []
    while True:
        wait = gen.get("seconds_between_calls", 4) - (time.time() - _LAST_CALL[0])
        if wait > 0:
            time.sleep(wait)
        t0 = time.time()
        _LAST_CALL[0] = t0
        try:
            out = ADAPTERS[model_cfg["provider"]](system, user, model_cfg, gen)
            break
        except Exception as e:  # noqa: BLE001
            if _is_rate_limit(e) and backoff:
                b = backoff.pop(0)
                retries.append({"error": type(e).__name__, "backoff_s": b})
                time.sleep(b)
                continue
            raise
    out.update(model_id=model_cfg["id"], provider=model_cfg["provider"], temperature=gen["temperature"],
               thinking_budget=model_cfg.get("thinking_budget"), thinking_level=model_cfg.get("thinking_level"),
               reasoning_effort=model_cfg.get("reasoning_effort"),
               seconds=round(time.time() - t0, 3), cost=0.0,
               prompt_hash=prompt_hash(system, user), called_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
               rate_limit_retries=retries)
    return out


def list_models(provider: str, api_key_env: str) -> list[str]:
    cfg = {"api_key_env": api_key_env}
    if provider == "gemini":
        from google import genai
        client = genai.Client(api_key=_key(cfg))
        return sorted(m.name.replace("models/", "") for m in client.models.list())
    from groq import Groq
    return sorted(m.id for m in Groq(api_key=_key(cfg)).models.list().data)
