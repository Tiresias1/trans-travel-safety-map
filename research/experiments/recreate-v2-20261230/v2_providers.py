#!/usr/bin/env python3
"""V2 provider configuration module (recreate-v2-20261230, TASK B).

Registry of *verified callable* model lanes for the V2 recreation, plus
fail-closed credential handling and effort/token/usage accounting types.
Pure stdlib. Deterministic, offline: this module never reads key files and
performs no network I/O at import time.

Verified transport facts (transport-smoke/results-parent.json, probes
P01-P06, parent-run 2026-12-30; do not re-probe):
  P01 mistral-vibe/mistral-5-flash:low            WORKED   (pi-subagent)
  P02 mistral-vibe/mistral-5-flash:high           WORKED   (pi-subagent)
  P03 mistral-vibe/mistral-5-nano:high            WORKED   (pi-subagent)
  P04 deepseek-compactor/deepseek/deepseek-v4.1-flash-1214:high WORKED
  P05 meta/muse-ember-1.1:high                    WORKED
  P06 mistral/mistral-5-flash:high                DEGRADED (garbled reply
       text, "[object Object]" repetition) on the mistral/ endpoint path ->
       EXCLUDED permanently (preregistration Addendum C).

MODEL-ID PINNING DISCREPANCY (known, documented -- V2 pins the AGENTS.md /
probe-verified ids, NOT the legacy code pins):
  * Legacy five-way/provider_models.py pins "deepseek/deepseek-v4.1-flash-1017"
    (call_deepseek, SINGLE_MODELS["deepseek"]) while AGENTS.md (V1 ground
    truth, lines 103, 124, 127, 129, 133) and probe P04 use
    deepseek-v4.1-flash-1214. tools/blind_pairwise.py:1166 defaults yet a
    third variant, "deepseek/deepseek-v4.1-flash" (no date suffix).
    V2 registry pins -1214.
  * Legacy provider_models.py pins "meta/muse-ember" (SINGLE_MODELS["muse"])
    while AGENTS.md and probe P05 use "meta/muse-ember-1.1".
    V2 registry pins muse-ember-1.1.
  * UNKNOWN (marked, not invented): whether the pi-side dispatch prefix
    "deepseek-compactor" is valid as a raw openrouter.ai model id. Repo
    evidence supports "deepseek/deepseek-v4.1-flash-1017" on raw OpenRouter
    (provider_models.py) and lists the -1214 model under the "openrouter/"
    endpoint prefix (AGENTS.md:124-133). The -1214 id on raw OpenRouter is
    therefore UNVERIFIED until a paid probe confirms it; the openrouter
    helper below sends the model string exactly as given and fails closed
    on any provider error rather than silently substituting another id.

Key handling: openrouter-route lanes read the credential ONLY from the
OPENROUTER_KEY environment variable. No file path is ever read (legacy
tools read /tmp/.openrouter_key; this module must not). Missing key ->
CredentialError, fail closed, before any network activity.

Routes:
  * "pi-subagent" (mistral-vibe lanes, and the excluded mistral/ lane):
    agent-runtime-only endpoints. AGENTS.md (V1) states "Caution with
    mistral-vibe: use the MCP bridge (tools.mcp_pi.*), not direct tool
    calls", and no HTTPS endpoint or credential for these endpoints exists
    in repo evidence (06-seams.md Seam 6). No repo python tool can call
    them. call_lane() therefore raises NotImplementedRoute for these lanes
    instead of attempting HTTP or silently falling back to another lane.
  * "openrouter": chat/completions POST helper (urllib, stdlib only),
    mirroring the existing repo pattern in five-way/provider_models.py.
    NOT tested against the network; only validation/config logic is tested
    offline with fakes (test_v2_providers.py).
"""
from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping, Optional, Tuple

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_KEY_ENV = "OPENROUTER_KEY"
DEFAULT_TIMEOUT_S = 300

# Domain bound for a single cheap-lane call. A verified cheap-lane call
# costing more than this is implausible and is rejected by validate_result
# (fail closed) instead of being recorded as a normal charge.
MAX_PLAUSIBLE_CALL_COST_USD = Decimal("1.00")

# Thinking-effort suffixes observed in repo/AGENTS.md evidence. ":floor" and
# ":batch" are endpoint route modifiers (AGENTS.md), not thinking efforts.
KNOWN_THINKING_SUFFIXES = frozenset(
    {"minimal", "low", "medium", "high", "xhigh", "max"})


class ProviderConfigError(RuntimeError):
    """Base class for V2 provider configuration failures."""


class CredentialError(ProviderConfigError):
    """Required credential is absent. Fail closed: no call is attempted."""


class NotImplementedRoute(ProviderConfigError):
    """Lane route has no standalone-python transport.

    Raised for pi-subagent (agent-runtime) lanes: they are reachable only
    through the MCP bridge (tools.mcp_pi.*) per AGENTS.md; no HTTPS endpoint
    or credential exists in repo evidence, so a plain python HTTP adapter
    is impossible without new endpoint credentials (06-seams.md Seam 6).
    """


class ResultValidationError(ProviderConfigError):
    """A CallResult failed fail-closed validation (e.g. unknown charge)."""


@dataclass(frozen=True)
class Lane:
    """One verified (or explicitly excluded) model lane.

    model is the EXACT model id string as dispatched in the verified
    transport probe (endpoint prefix included, thinking suffix excluded;
    the suffix lives in thinking_allowed).
    """

    lane_id: str
    provider_route: str          # "pi-subagent" | "openrouter"
    model: str                   # exact id as dispatched
    thinking_allowed: Tuple[str, ...]  # probe-verified thinking suffixes
    status: str                  # "verified" | "excluded"
    notes: str = ""


# ---------------------------------------------------------------------------
# Registry of verified callable lanes (transport-smoke results-parent.json).
# ---------------------------------------------------------------------------

LANES: Tuple[Lane, ...] = (
    Lane(
        lane_id="mistral-vibe-flash-low",
        provider_route="pi-subagent",
        model="mistral-vibe/mistral-5-flash",
        thinking_allowed=("low",),
        status="verified",
        notes=(
            "Probe P01 WORKED (parent-run 2026-12-30T00:58Z). MCP-bridge "
            "only (AGENTS.md: use tools.mcp_pi.*, not direct calls); cost "
            "not surfaced (mistral-vibe credits) -- unknown-cost honesty "
            "required. AGENTS.md also lists :max for this model; NOT "
            "probe-verified."),
    ),
    Lane(
        lane_id="mistral-vibe-flash-high",
        provider_route="pi-subagent",
        model="mistral-vibe/mistral-5-flash",
        thinking_allowed=("high",),
        status="verified",
        notes=(
            "Probe P02 WORKED (full 10-dossier audit completed in smoke "
            "batch). Bulk workhorse per preregistration Addendum C "
            "(low->high tiers on mistral-vibe credits). MCP-bridge only."),
    ),
    Lane(
        lane_id="mistral-vibe-nano-high",
        provider_route="pi-subagent",
        model="mistral-vibe/mistral-5-nano",
        thinking_allowed=("high",),
        status="verified",
        notes=(
            "Probe P03 WORKED. AGENTS.md lists :low and :max tiers for "
            "mistral-5-nano; only :high is probe-verified."),
    ),
    Lane(
        lane_id="deepseek-v4.1-flash-1214-high",
        provider_route="openrouter",
        model="deepseek/deepseek-v4.1-flash-1214",
        thinking_allowed=("high",),
        status="verified",
        notes=(
            "Probe P04 WORKED as dispatched via pi-subagent with endpoint "
            "prefix 'deepseek-compactor' (model string "
            "'deepseek-compactor/deepseek/deepseek-v4.1-flash-1214'). "
            "Paid raw-OpenRouter probes 2026-12-31 (Addendum G): the "
            "compactor-prefixed id returns HTTP 400 'not a valid model "
            "ID' on openrouter.ai; the raw id "
            "'deepseek/deepseek-v4.1-flash-1214' WORKED at effort=high "
            "(connectivity + full-format rating probe, sane cost/tokens). "
            "The lane therefore pins the raw openrouter.ai id (the same "
            "underlying model); the pi-subagent dispatch string keeps its "
            "prefix (see parse_dispatched_model). Legacy repo code pins "
            "deepseek/deepseek-v4.1-flash-1017 (provider_models.py) -- "
            "V2 pins -1214. Key: OPENROUTER_KEY env only."),
    ),
    Lane(
        lane_id="meta-muse-ember-1.1-high",
        provider_route="openrouter",
        model="meta/muse-ember-1.1",
        thinking_allowed=("high",),
        status="verified",
        notes=(
            "Probe P05 WORKED. Legacy repo code pins 'meta/muse-ember' "
            "without the -1.1 suffix (provider_models.py SINGLE_MODELS) -- "
            "V2 pins muse-ember-1.1 per AGENTS.md and the probe. Repo "
            "evidence supports 'meta/...' ids on openrouter.ai "
            "(provider_models.py sends 'meta/muse-ember' there). Key: "
            "OPENROUTER_KEY env only."),
    ),
    Lane(
        lane_id="mistral-endpoint-flash-high",
        provider_route="pi-subagent",
        model="mistral/mistral-5-flash",
        thinking_allowed=("high",),
        status="excluded",
        notes=(
            "EXCLUDED PERMANENTLY. Probe P06 DEGRADED: reply completed but "
            "text garbled ('[object Object]' repetition) -- transport/"
            "rendering anomaly on the 'mistral/' endpoint path (NOT the "
            "'mistral-vibe/' path). Preregistration Addendum C excludes "
            "this endpoint. Do not route any V2 lane through mistral/."),
    ),
)

_LANES_BY_ID = {lane.lane_id: lane for lane in LANES}


def get_lane(lane_id: str) -> Lane:
    """Look up a lane by id; fail closed on unknown ids."""
    try:
        return _LANES_BY_ID[lane_id]
    except KeyError:
        raise ProviderConfigError(f"unknown lane_id: {lane_id!r}") from None


def verified_lanes() -> Tuple[Lane, ...]:
    return tuple(lane for lane in LANES if lane.status == "verified")


def excluded_lanes() -> Tuple[Lane, ...]:
    return tuple(lane for lane in LANES if lane.status == "excluded")


# ---------------------------------------------------------------------------
# Effort suffix parsing
# ---------------------------------------------------------------------------

def parse_dispatched_model(dispatched: str) -> Tuple[str, Optional[str]]:
    """Split a dispatched model string into (model_id, thinking_suffix).

    "mistral-vibe/mistral-5-flash:low" -> ("mistral-vibe/mistral-5-flash",
    "low"). A trailing ":<suffix>" is treated as a thinking effort only when
    the suffix is in KNOWN_THINKING_SUFFIXES; otherwise the string is
    returned whole with suffix None. Empty model ids fail closed.
    """
    if not isinstance(dispatched, str) or not dispatched.strip():
        raise ProviderConfigError(
            f"empty dispatched model string: {dispatched!r}")
    s = dispatched.strip()
    if ":" in s:
        base, _, suffix = s.rpartition(":")
        if base and suffix in KNOWN_THINKING_SUFFIXES:
            return base, suffix
    return s, None


# ---------------------------------------------------------------------------
# Key handling -- env only, fail closed, never a file path
# ---------------------------------------------------------------------------

def openrouter_key(environ: Optional[Mapping[str, str]] = None) -> str:
    """Return the OpenRouter credential from OPENROUTER_KEY env ONLY.

    Deliberately does NOT fall back to any file path (legacy tools read
    /tmp/.openrouter_key; V2 must not). Raises CredentialError when absent
    or empty -- fail closed before any network activity.
    """
    env = os.environ if environ is None else environ
    key = env.get(OPENROUTER_KEY_ENV)
    if not key or not key.strip():
        raise CredentialError(
            f"no OpenRouter credential: set {OPENROUTER_KEY_ENV} in the "
            "environment (V2 reads env only; no key file is read)")
    return key.strip()


def has_openrouter_credential(
        environ: Optional[Mapping[str, str]] = None) -> bool:
    """True when OPENROUTER_KEY is set, without materialising or logging it."""
    env = os.environ if environ is None else environ
    key = env.get(OPENROUTER_KEY_ENV)
    return bool(key and key.strip())


# ---------------------------------------------------------------------------
# Effort/token/usage accounting types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CallSpec:
    """One planned model call."""

    model: str
    effort: Optional[str]      # thinking effort, or None when not allowed
    max_tokens: int
    system: str
    user: str


@dataclass(frozen=True)
class CallResult:
    """One completed (or failed) model call, with usage accounting.

    cost_usd is a Decimal; None means the charge is UNKNOWN and
    validate_result rejects the result ('unknown charge', fail closed).
    """

    raw_content: str
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    cost_usd: Optional[Decimal]
    status: str
    finish_reason: Optional[str] = None
    reasoning_tokens: Optional[int] = None


def validate_result(result: CallResult,
                    max_cost_usd: Decimal = MAX_PLAUSIBLE_CALL_COST_USD
                    ) -> None:
    """Fail-closed validation of a CallResult. Raises ResultValidationError.

    Rejects:
      * missing cost_usd (None) -- 'unknown charge'; unknown-cost results are
        never accepted as clean (preregistration Addendum C: unknown-cost
        honesty required);
      * non-Decimal / non-finite / negative cost;
      * cost above max_cost_usd (default $1.00 per call -- domain bound for
        the verified cheap lanes; pass a larger bound explicitly for lanes
        where that is genuinely applicable);
      * negative or non-int token counts;
      * empty status.
    """
    if not isinstance(result, CallResult):
        raise ResultValidationError(
            f"expected CallResult, got {type(result).__name__}")
    if not result.status or not str(result.status).strip():
        raise ResultValidationError("result missing status")
    if result.cost_usd is None:
        raise ResultValidationError(
            "unknown charge: result missing cost_usd (fail closed)")
    if not isinstance(result.cost_usd, Decimal):
        raise ResultValidationError(
            "cost_usd must be a Decimal, got "
            f"{type(result.cost_usd).__name__}")
    if not result.cost_usd.is_finite():
        raise ResultValidationError(
            f"cost_usd must be finite, got {result.cost_usd}")
    if result.cost_usd < 0:
        raise ResultValidationError(f"cost_usd negative: {result.cost_usd}")
    if result.cost_usd > max_cost_usd:
        raise ResultValidationError(
            f"cost_usd {result.cost_usd} exceeds per-call bound "
            f"{max_cost_usd}")
    for name in ("input_tokens", "output_tokens", "reasoning_tokens"):
        value = getattr(result, name)
        if value is not None and (not isinstance(value, int)
                                  or isinstance(value, bool) or value < 0):
            raise ResultValidationError(
                f"{name} must be a non-negative int, got {value!r}")
    if not isinstance(result.raw_content, str):
        raise ResultValidationError("raw_content must be a str")


# ---------------------------------------------------------------------------
# Call dispatch
# ---------------------------------------------------------------------------

def spec_for_lane(lane_id: str, effort: Optional[str], max_tokens: int,
                  system: str, user: str) -> CallSpec:
    """Build a CallSpec from a registry lane, enforcing lane constraints.

    Fails closed on excluded lanes, on thinking efforts the lane has not
    verified, and on non-positive max_tokens.
    """
    lane = get_lane(lane_id)
    if lane.status != "verified":
        raise ProviderConfigError(
            f"lane {lane_id!r} is {lane.status}: {lane.notes}")
    if effort is not None and effort not in lane.thinking_allowed:
        raise ProviderConfigError(
            f"lane {lane_id!r} has no verified thinking effort {effort!r} "
            f"(verified: {lane.thinking_allowed})")
    if (not isinstance(max_tokens, int) or isinstance(max_tokens, bool)
            or max_tokens <= 0):
        raise ProviderConfigError(
            f"max_tokens must be a positive int, got {max_tokens!r}")
    return CallSpec(model=lane.model, effort=effort, max_tokens=max_tokens,
                    system=system, user=user)


def call_lane(spec: CallSpec, lane_id: str,
              environ: Optional[Mapping[str, str]] = None) -> CallResult:
    """Dispatch a CallSpec through its lane's route.

    pi-subagent lanes raise NotImplementedRoute (MCP-bridge requirement;
    no silent fallback to any other lane or endpoint). openrouter lanes
    go through call_openrouter.
    """
    lane = get_lane(lane_id)
    if lane.status != "verified":
        raise ProviderConfigError(
            f"lane {lane_id!r} is {lane.status}: {lane.notes}")
    if lane.provider_route == "pi-subagent":
        raise NotImplementedRoute(
            f"lane {lane_id!r} ({lane.model}) is an agent-runtime endpoint "
            "reachable only via the MCP bridge (tools.mcp_pi.*) per "
            "AGENTS.md; no HTTPS endpoint or credential exists in repo "
            "evidence, so standalone python cannot call it (06-seams.md "
            "Seam 6). No fallback lane is substituted.")
    if lane.provider_route == "openrouter":
        return call_openrouter(spec, environ=environ)
    raise ProviderConfigError(
        f"lane {lane_id!r} has unknown provider_route "
        f"{lane.provider_route!r}")


def call_openrouter(spec: CallSpec,
                    environ: Optional[Mapping[str, str]] = None,
                    timeout_s: int = DEFAULT_TIMEOUT_S,
                    url: str = OPENROUTER_URL) -> CallResult:
    """Minimal stdlib (urllib) OpenRouter chat/completions POST helper.

    Mirrors the existing repo pattern (five-way/provider_models.py _call):
    one HTTP attempt, no retry, Bearer credential from OPENROUTER_KEY env
    only, usage.cost parsed into a Decimal. The model string is sent
    exactly as given in spec.model -- no silent substitution. NOT exercised
    against the network by the V2 test suite (offline fakes only).
    """
    key = openrouter_key(environ)  # fail closed before any network I/O
    body = {
        "model": spec.model,
        "max_tokens": spec.max_tokens,
        "messages": [
            {"role": "system", "content": spec.system},
            {"role": "user", "content": spec.user},
        ],
    }
    if spec.effort is not None:
        body["reasoning"] = {"effort": spec.effort}
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        })
    del key
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8", "replace")
    doc = json.loads(raw)
    usage = doc.get("usage") or {}
    cost_usd: Optional[Decimal] = None
    if isinstance(usage.get("cost"), (int, float)):
        try:
            cost_usd = Decimal(str(usage["cost"]))
        except InvalidOperation:
            cost_usd = None
    input_tokens = usage.get("prompt_tokens")
    output_tokens = usage.get("completion_tokens")
    reasoning_tokens = None
    details = usage.get("completion_tokens_details")
    if isinstance(details, dict) and isinstance(
            details.get("reasoning_tokens"), int):
        reasoning_tokens = details["reasoning_tokens"]
    finish_reason = None
    content = ""
    choices = doc.get("choices") or []
    if choices and isinstance(choices[0], dict):
        finish_reason = choices[0].get("finish_reason")
        message = choices[0].get("message") or {}
        if isinstance(message, dict) and isinstance(
                message.get("content"), str):
            content = message["content"]
    status = "ok" if content else "empty_content"
    if finish_reason == "length":
        status = "truncated"
    return CallResult(
        raw_content=content,
        input_tokens=input_tokens if isinstance(input_tokens, int) else None,
        output_tokens=(output_tokens if isinstance(output_tokens, int)
                       else None),
        cost_usd=cost_usd,
        status=status,
        finish_reason=finish_reason,
        reasoning_tokens=reasoning_tokens,
    )
