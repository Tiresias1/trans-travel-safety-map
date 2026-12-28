#!/usr/bin/env python3
"""Six-model provider adapters for the five-way harness (execute only).

Each function has the harness caller contract:
call_X(system_text, user_text) -> {"raw_response": str,
"usage": {"cost_usd": str, "input_tokens": int, "output_tokens": int}}.

Generation settings are uniform across the panel: max_tokens 8000, reasoning
effort "low". One HTTP attempt per call (the harness never retries). The
credential comes from OPENROUTER_KEY env if set, else
/tmp/.openrouter_key, into process memory only (same precedence as
consolidate_record / review_link).
"""
from __future__ import annotations

import json
import os
import urllib.request
from decimal import Decimal
from pathlib import Path

URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_TOKENS = 8000
TIMEOUT_S = 300
KEY_FILE = Path("/tmp/.openrouter_key")


def _api_key() -> str:
    k = os.environ.get("OPENROUTER_KEY")
    if k:
        return k
    return KEY_FILE.read_text(encoding="utf-8").strip()


def has_credential() -> bool:
    """True when a provider credential is available (env or key file),
    without materialising or logging it. Paid lanes fail fast on False
    instead of issuing calls that surface as transport failures."""
    try:
        return bool(_api_key())
    except Exception:
        return False


# CASCADE-9 bounded semantic-audit adapter: a tiny JSON verdict does not
# need the 24,000-token generation lane (three CASCADE-8 audits truncated
# at exactly 24,000 output tokens and were recorded malformed). The audit
# lane exhausted both an 8,000-token low-effort ceiling (early adjudication)
# and a 12,000-token low-effort ceiling (refined positive control), so raising
# the ceiling alone is not a reliability fix. Reasoning tokens count toward
# max_tokens; this lane therefore uses minimal reasoning and a concise,
# output-bounded final-JSON prompt while retaining 12,000 as a hard ceiling,
# explicitly below the 24,000 generation lane and without raising the
# output-ceiling spend bound. Callers add one bounded retry on malformed/empty/
# truncated replies and fail closed on a required audit; a reply whose raw
# finish_reason is "length" (or whose output_tokens reach this ceiling
# with no finish_reason reported) is treated as truncated, never accepted
# as clean.
AUDIT_MAX_TOKENS = 12000
AUDIT_REASONING_EFFORT = "minimal"


def call_chronology_audit(model_key: str, system_text: str, user_text: str) -> dict:
    """Bounded modest-token adapter for the semantic chronology audit."""
    return _call(SINGLE_MODELS[model_key], system_text, user_text,
                 max_tokens=AUDIT_MAX_TOKENS, effort=AUDIT_REASONING_EFFORT)


# Alias kept discoverable for audit callers/tests.
call_audit = call_chronology_audit


def _call(model: str, system_text: str, user_text: str,
          max_tokens: int = MAX_TOKENS, effort: str = "low") -> dict:
    key = _api_key()
    if not key:
        raise RuntimeError("empty provider credential")
    body = json.dumps({
        "model": model,
        "max_tokens": max_tokens,
        "reasoning": {"effort": effort},
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
    })
    del key
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        raw = resp.read().decode("utf-8", "replace")
    doc = json.loads(raw)
    usage = doc.get("usage") or {}
    out = {"raw_response": raw, "usage": {}}
    choices = doc.get("choices") or []
    if choices and isinstance(choices[0], dict):
        # Surface the provider finish_reason so bounded lanes can reject
        # provider-truncated replies (finish_reason "length") instead of
        # accepting a parseable-but-cut-off reply as clean.
        out["finish_reason"] = choices[0].get("finish_reason")
    if isinstance(usage.get("cost"), (int, float)):
        out["usage"]["cost_usd"] = format(Decimal(str(usage["cost"])), "f")
    for src, dst in (("prompt_tokens", "input_tokens"),
                     ("completion_tokens", "output_tokens")):
        v = usage.get(src)
        if isinstance(v, int):
            out["usage"][dst] = v
    # Reasoning consumption explains ceiling exhaustion even when the visible
    # JSON is short; retain it as diagnostic metadata, not as an acceptance
    # signal. OpenRouter nests it under completion_tokens_details.
    details = usage.get("completion_tokens_details")
    if isinstance(details, dict) and isinstance(
            details.get("reasoning_tokens"), int):
        out["usage"]["reasoning_tokens"] = details["reasoning_tokens"]
    return out


def call_mimo(system_text: str, user_text: str) -> dict:
    return _call("xiaomi/mimo-v2.6-flash", system_text, user_text)


def call_deepseek(system_text: str, user_text: str) -> dict:
    return _call("deepseek/deepseek-v4.1-flash-1017", system_text, user_text)


def call_qwen(system_text: str, user_text: str) -> dict:
    # 16000: qwen's reasoning exhausts 8000 on these prompts with empty
    # content (documented amendment 2026-11-09); other models stay at 8000.
    return _call("qwen/qwen3.8-flash", system_text, user_text, max_tokens=16000)


def call_glm(system_text: str, user_text: str) -> dict:
    return _call("z-ai/glm-5.3-flash", system_text, user_text)


def call_haiku(system_text: str, user_text: str) -> dict:
    return _call("anthropic/claude-haiku-5.5", system_text, user_text)


def call_luna(system_text: str, user_text: str) -> dict:
    return _call("openai/gpt-6-luna", system_text, user_text)


def call_mimo_medium(system_text: str, user_text: str) -> dict:
    """MiMo V2.6 Flash at thinking effort medium (phase-2 anchored raters)."""
    key = _api_key()
    body = json.dumps({
        "model": "xiaomi/mimo-v2.6-flash",
        "max_tokens": MAX_TOKENS,
        "reasoning": {"effort": "medium"},
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
    })
    del key
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        raw = resp.read().decode("utf-8", "replace")
    doc = json.loads(raw)
    usage = doc.get("usage") or {}
    out = {"raw_response": raw, "usage": {}}
    if isinstance(usage.get("cost"), (int, float)):
        out["usage"]["cost_usd"] = format(Decimal(str(usage["cost"])), "f")
    for src, dst in (("prompt_tokens", "input_tokens"),
                     ("completion_tokens", "output_tokens")):
        v = usage.get(src)
        if isinstance(v, int):
            out["usage"][dst] = v
    return out


# ---- medium-effort family for the anchored single-rating instrument ----

SINGLE_MODELS = {
    "mimo": "xiaomi/mimo-v2.6-flash",
    "deepseek": "deepseek/deepseek-v4.1-flash-1017",
    "qwen": "qwen/qwen3.8-flash",
    "glm": "z-ai/glm-5.3-flash",
    "haiku": "anthropic/claude-haiku-5.5",
    "luna": "openai/gpt-6-luna",
    "muse": "meta/muse-ember",
}


def call_single(model_key: str, system_text: str, user_text: str) -> dict:
    return _call(SINGLE_MODELS[model_key], system_text, user_text,
                 max_tokens=8000, effort="medium")


def call_v3(model_key: str, system_text: str, user_text: str) -> dict:
    """Structured-worksheet provider call for the v3 instrument.

    The v3 output contains a required factor matrix and anchor comparisons,
    so give every model enough room to complete the JSON instead of ending
    mid-reasoning (Qwen's v1/v2 failure mode).
    """
    return _call(SINGLE_MODELS[model_key], system_text, user_text,
                 max_tokens=16000, effort="medium")

# CASCADE-3 (2026-12-18): the cascade generation lane observed six
# gap_no_json truncations at exactly the call_v3/call_v4 16,000 output-token
# cap (4 ADM1 + MDA/PSE country; cascade2-remainder-diagnosis.md). The
# cascade writer therefore uses 24,000 max_tokens: tools/consolidate_record.py
# call_llm escalates the SAME lane model (xiaomi/mimo-v2.6-flash, its MODEL
# default) up to a 24,000 ceiling on empty-content retries, which is the
# strongest in-repo evidence that value is accepted for this model. No other
# lane is changed (call_v3/call_v4 stay at 16,000). If a future provider
# rejects 24,000, the failure surfaces as gap_transport on that record and
# this constant is the single place to lower.
CASCADE_MAX_TOKENS = 24000


def call_v4_cascade(model_key: str, system_text: str, user_text: str) -> dict:
    """Cascade generation call: call_v4 settings with CASCADE_MAX_TOKENS."""
    return _call(SINGLE_MODELS[model_key], system_text, user_text,
                 max_tokens=CASCADE_MAX_TOKENS, effort="medium")


def call_v4(model_key: str, system_text: str, user_text: str) -> dict:
    """Provider wrapper for the v4 structured instrument.

    Keep the v4 adapter explicitly named so v3 artifacts cannot silently call
    the newer settings and vice versa. It intentionally shares the v3 call
    configuration.
    """
    return call_v3(model_key, system_text, user_text)



def call_v5(model_key: str, system_text: str, user_text: str, effort: str = "medium") -> dict:
    """Provider call for the Gemini-anchor v5 comparison instrument."""
    return _call(SINGLE_MODELS[model_key], system_text, user_text,
                 max_tokens=16000, effort=effort)
