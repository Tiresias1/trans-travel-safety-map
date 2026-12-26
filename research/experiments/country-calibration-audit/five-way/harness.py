#!/usr/bin/env python3
"""Offline five-way comparison harness for the country-calibration audit.

One call rates FIVE blinded dossiers at once and answers with one strict JSON
object holding five {slot, score, why} entries. Two schedule modes:

  * country mode  — five countries drawn once per call from five overlapping
    percentile bands of the current scores in data/countries.json (bands
    [0,30] [20,50] [35,65] [50,80] [70,100]; one country per band; no
    country twice inside one call); US-locked mode forces ISO3 USA into its
    own band's slot in every call. Each dossier carries the blinded
    SUBNATIONAL-REGIMES paragraph from frozen/diversity/ (field
    `blindDiversity`; the plain `diversity` text never enters a prompt) and
    the prompt instructs that where local regimes vary the country's rating
    reflects the mean local regime in addition to the national picture.
  * admin1 mode   — five divisions of ONE country, identities withheld; each
    division dossier carries the parent's blind national framework text
    (blindSummary/blindTangential/blindLocalsOnly/blindSourceSummaries,
    the sources capped at 8), NEVER the parent's score and NEVER the diversity
    paragraph. The pre-committed parent-rating variant (ANALYSIS_PLAN.md) adds
    ONE marked block carrying the parent national rating to the user prompt,
    with the shared parent-framework context and once per prompt — the only
    place an existing score may appear, and only when the leak gate's
    allow_parent_rating explicitly names that value.

Rubric consistency: the production rating rules (RATING_RULES), the scale
blocks and the taxonomy reference are reused verbatim from
tools/blind_pairwise.py, so the rubric stays r2026-11-13-consistent. Only the
five-way framing, the mean-local-regime instruction, the five-way output
contract and the shuffle are added. Existing scores never enter a prompt
except the parent-rating variant's single marked block.

Offline guarantees (this file, by construction):
  * no network code, no credentials, no provider call implementation;
  * the runner is disabled by default — without an explicit --execute AND an
    injected --provider module:function adapter, `run` refuses before touching
    the filesystem;
  * schedule builders write only under this experiment's frozen/ directory;
  * tests write only to temporary directories.

Accounting (execute path only): exact Decimal cost accumulation from the
adapter's provider usage (`usage.cost_usd`), a locally enforced MAX_USD guard,
stop on unknown charge, ONE shared lock file, and every attempt persisted to
runs/<run-id>/ with the raw response preserved verbatim. Failures never retry.

Usage:
    python3 harness.py schedule-country --n-calls 10 --seed 20261119
    python3 harness.py schedule-country --n-calls 10 --seed 20261119 --no-us-lock
    python3 harness.py schedule-admin1 --iso3 USA --n-calls 5 --seed 20261119
    python3 harness.py verify --schedule frozen/schedule_country.json
    python3 harness.py run --schedule frozen/schedule_country.json --run-id r1
        # refuses (exit 2) unless --execute and --provider pkg.mod:func are given
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import random
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.dont_write_bytecode = True   # never write tools/__pycache__

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXP = "research/experiments/country-calibration-audit/five-way"

# All paths are module globals so tests can repoint them at temporary fixtures.
COUNTRIES_PATH = ROOT / "data" / "countries.json"
ADMIN1_PATH = ROOT / "data" / "admin1.json"
TAXONOMY_PATH = ROOT / "research" / "outing-risk-taxonomy.md"
FROZEN_DIR = HERE / "frozen"
DIVERSITY_DIR = FROZEN_DIR / "diversity"
RUNS_DIR = HERE / "runs"
LOCK_PATH = HERE / "accounting.lock"

sys.path.insert(0, str(ROOT / "tools"))
import blind_pairwise as BP  # noqa: E402  (constants only; no I/O at import time)

# Production rubric pieces, reused verbatim (r2026-11-13).
RATING_RULES = BP.RATING_RULES
RUBRIC_VERSION = BP.RUBRIC_VERSION
REQUIRED_BLIND = BP.REQUIRED_BLIND
TERRITORY_ISOS = BP.TERRITORY_ISOS

# Diagnostic prompt hooks in tools/blind_pairwise.py change the rating rules'
# wording. The five-way harness must build the production rules as-is, so it
# refuses to run while any of them is set.
FORBIDDEN_ENV = ("STRIP_RULE_10B", "REVERT_ENDPOINT", "RESTORE_ARCHIVED_WORDING")

# Stratification: five closed percentile bands, in draw order.
BANDS = ((0, 30), (20, 50), (35, 65), (50, 80), (70, 100))
US_ISO3 = "USA"
SLOT_COUNT = 5

# Parent national framework shown with every ADM1 dossier (design enumeration;
# blindOutOfScope and every score/identity field are deliberately excluded).
PARENT_FRAMEWORK_FIELDS = ("blindSummary", "blindTangential", "blindLocalsOnly")
PARENT_FRAMEWORK_SOURCES_CAP = 8

# Division dossier content: the blind mirrors only. name / summary /
# modelContext / outOfScopeNotes are unblinded identity-carrying fields and
# never enter a prompt.
ADM1_DIVISION_FIELDS = ("blindSummary", "blindSourceSummaries", "blindTangential",
                        "blindLocalsOnly", "blindOutOfScope")

SCHEDULE_KINDS = ("country", "admin1")
SCHEDULE_VERSION = 1
RESPONSE_KEYS = frozenset({"results"})
ENTRY_KEYS = frozenset({"slot", "score", "why"})
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_USD = Decimal("10.00")        # locally enforced guard (see README)
LOCK_HOLDER_PREFIX = "five-way:"


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #

class HarnessError(Exception):
    """Fail-closed input, frozen-artifact or state error."""


class RunnerDisabled(HarnessError):
    """The runner refused: no --execute (or no provider adapter)."""


class LockHeld(HarnessError):
    """The ONE shared accounting lock is held by another holder."""


class UnknownCharge(HarnessError):
    """Provider usage cannot be priced exactly — stop the run."""


class BudgetExceeded(HarnessError):
    """The local USD guard has been reached — stop the run."""


class OutputRejected(HarnessError):
    """The model response violates the five-way output contract — stop."""


class StopRun(HarnessError):
    """Execution stop (e.g. the provider adapter failed). Never retried."""


# --------------------------------------------------------------------------- #
# Small utilities
# --------------------------------------------------------------------------- #

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean(value) -> str:
    """Strip HTML tags and collapse whitespace (production dossier cleaner)."""
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fmt_decimal(value: Decimal) -> str:
    """Plain (non-scientific) exact decimal string for persisted accounting."""
    return format(value, "f")


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def write_json(path: Path, doc) -> None:
    atomic_write(path, (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def check_diag_env() -> None:
    on = [v for v in FORBIDDEN_ENV if os.environ.get(v)]
    if on:
        raise HarnessError(
            f"diagnostic prompt hook(s) set ({', '.join(on)}); the five-way harness "
            "always builds the production r2026-11-13 rules — unset them and re-run")


def _require_int(value, name: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise HarnessError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return value


# --------------------------------------------------------------------------- #
# Inputs (read-only)
# --------------------------------------------------------------------------- #

def load_countries() -> dict:
    if not Path(COUNTRIES_PATH).is_file():
        raise HarnessError(f"missing {COUNTRIES_PATH}")
    try:
        doc = json.loads(Path(COUNTRIES_PATH).read_text(encoding="utf-8"))
    except ValueError as e:
        raise HarnessError(f"{COUNTRIES_PATH} is not valid JSON: {e}")
    if not isinstance(doc, dict) or not doc:
        raise HarnessError(f"{COUNTRIES_PATH} must be a non-empty object")
    return doc


def load_admin1() -> dict:
    if not Path(ADMIN1_PATH).is_file():
        raise HarnessError(f"missing {ADMIN1_PATH}")
    try:
        doc = json.loads(Path(ADMIN1_PATH).read_text(encoding="utf-8"))
    except ValueError as e:
        raise HarnessError(f"{ADMIN1_PATH} is not valid JSON: {e}")
    if not isinstance(doc, dict) or not doc:
        raise HarnessError(f"{ADMIN1_PATH} must be a non-empty object")
    return doc


def load_taxonomy() -> str:
    if not Path(TAXONOMY_PATH).is_file():
        raise HarnessError(f"missing {TAXONOMY_PATH}")
    return Path(TAXONOMY_PATH).read_text(encoding="utf-8")


def _load_diversity_dir() -> dict:
    """Merge every frozen/diversity/*.json batch into {ISO3: record}.

    Each batch file is an object keyed by ISO3 whose values carry at least a
    non-empty `blindDiversity` string. The plain `diversity` field (and any
    other field) is ignored here — only blinded text is ever read.
    """
    if not Path(DIVERSITY_DIR).is_dir():
        raise HarnessError(
            f"missing diversity directory {DIVERSITY_DIR}; frozen/diversity/ must "
            "hold the blinded SUBNATIONAL-REGIMES batches (field blindDiversity)")
    merged: dict[str, str] = {}
    files = sorted(Path(DIVERSITY_DIR).glob("*.json"))
    if not files:
        raise HarnessError(f"{DIVERSITY_DIR} contains no *.json diversity batches")
    for path in files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise HarnessError(f"{path} is not valid JSON: {e}")
        if not isinstance(doc, dict):
            raise HarnessError(f"{path} must be an object keyed by ISO3")
        for key, rec in doc.items():
            if not isinstance(rec, dict):
                raise HarnessError(f"{path}: entry {key!r} is not an object")
            blind = rec.get("blindDiversity")
            if not isinstance(blind, str) or not blind.strip():
                raise HarnessError(f"{path}: entry {key!r} has no non-empty blindDiversity")
            iso3 = str(key).upper()
            if iso3 in merged and merged[iso3] != clean(blind):
                raise HarnessError(f"conflicting blindDiversity for {iso3} in {path}")
            merged[iso3] = clean(blind)
    return merged


def load_diversity(iso3: str) -> str:
    """The blinded subnational-regimes paragraph for one country (fail closed)."""
    merged = _load_diversity_dir()
    if iso3 not in merged:
        raise HarnessError(
            f"no blindDiversity paragraph for {iso3} under {DIVERSITY_DIR}; "
            "populate frozen/diversity/ before building the schedule")
    return merged[iso3]


# --------------------------------------------------------------------------- #
# Percentile bands and eligibility
# --------------------------------------------------------------------------- #

def percentile_ranks(countries: dict) -> dict[str, float]:
    """Average-rank percentile over every record in data/countries.json.

    p = 100 * avg_rank / (n - 1) with ranks zero-based; tied scores share the
    average rank. Inclusive endpoints: the lowest record sits at 0.0 and the
    highest at 100.0 (when unique). Band membership uses lo <= p <= hi.
    """
    scored = []
    for iso3, rec in countries.items():
        raw = (rec or {}).get("score")
        if isinstance(raw, bool) or raw is None or str(raw).strip() == "":
            raise HarnessError(f"{iso3}: missing numeric score for stratification")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise HarnessError(f"{iso3}: non-numeric score {raw!r}")
        if not math.isfinite(value):
            raise HarnessError(f"{iso3}: non-finite score {raw!r}")
        scored.append((iso3, value))
    n = len(scored)
    if n < 2:
        raise HarnessError("need at least two scored records to form percentile bands")
    scored.sort(key=lambda kv: kv[1])
    ranks: dict[str, float] = {}
    i = 0
    while i < n:
        j = i
        while j < n and scored[j][1] == scored[i][1]:
            j += 1
        avg_rank = (i + (j - 1)) / 2.0
        pct = 100.0 * avg_rank / (n - 1)
        for k in range(i, j):
            ranks[scored[k][0]] = pct
        i = j
    return ranks


def _has_field(rec: dict, field: str) -> bool:
    value = rec.get(field)
    if isinstance(value, list):
        return bool(value) and all(str(x).strip() for x in value)
    return bool(str(value or "").strip())


def eligible_countries(countries: dict) -> list[str]:
    """Blind-complete, non-territory ISO3s, sorted (production parity)."""
    out = []
    for iso3 in sorted(countries):
        if iso3 in TERRITORY_ISOS:
            continue
        rec = countries[iso3]
        required = [f for f in REQUIRED_BLIND
                    if not (f == "blindOutOfScope"
                            and not str(rec.get("outOfScopeNotes", "")).strip())]
        if all(_has_field(rec, f) for f in required):
            out.append(iso3)
    if not out:
        raise HarnessError("no eligible countries (blind fields missing?)")
    return out


def eligible_divisions(admin1: dict, iso3: str) -> list[str]:
    """Scored, blind-complete division record ids of ONE parent, sorted."""
    out = []
    for rid in sorted(admin1):
        rec = admin1[rid]
        if rec.get("iso3") != iso3:
            continue
        score = rec.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            continue
        required = [f for f in REQUIRED_BLIND
                    if not (f == "blindOutOfScope"
                            and not str(rec.get("outOfScopeNotes", "")).strip())]
        if all(_has_field(rec, f) for f in required):
            out.append(rid)
    return out


def bands_containing(pct: float) -> list[int]:
    return [b for b, (lo, hi) in enumerate(BANDS) if lo <= pct <= hi]


def _draw_call(rng: random.Random, eligible: list[str],
               pcts: dict[str, float], locked_iso) -> tuple[list, dict]:
    """One call: one country per band without overlap, then shuffle to slots.

    Returns (selection in band order, slot_map display-slot 1..5 -> entry).
    Locked mode (locked_iso, default USA): the locked country occupies the
    FIRST band whose range contains its percentile; the other four bands each
    draw one country excluding it.
    """
    selected: dict[int, str] = {}
    if locked_iso is True:               # legacy positional bool == USA lock
        locked_iso = US_ISO3
    elif not locked_iso:
        locked_iso = None
    if locked_iso:
        if locked_iso not in eligible:
            raise HarnessError(f"locked mode requires {locked_iso} in the eligible pool")
        hits = bands_containing(pcts[locked_iso])
        if not hits:
            raise HarnessError(f"{locked_iso} percentile {pcts[locked_iso]:.4f} falls in no band")
        selected[hits[0]] = locked_iso
    for band, (lo, hi) in enumerate(BANDS):
        if band in selected:
            continue
        pool = [iso for iso in eligible
                if lo <= pcts[iso] <= hi and iso not in selected.values()]
        if not pool:
            raise HarnessError(
                f"band [{lo},{hi}] has no eligible country left "
                f"(selected so far: {sorted(selected.values())})")
        pool.sort()
        selected[band] = rng.choice(pool)
    selection = [{"band": list(BANDS[b]), "iso3": selected[b],
                  "forced_usa": locked_iso == US_ISO3 and selected[b] == US_ISO3,
                  "forced_lock": bool(locked_iso) and selected[b] == locked_iso}
                 for b in range(len(BANDS))]
    entries = [dict(e) for e in selection]
    rng.shuffle(entries)
    slot_map = {str(s): entries[s - 1] for s in range(1, SLOT_COUNT + 1)}
    return selection, slot_map


# --------------------------------------------------------------------------- #
# System prompts (production rubric reused verbatim)
# --------------------------------------------------------------------------- #

def _production_scale(taxonomy: str, admin1: bool) -> str:
    """The exact production `## The scale` block, cut from the production
    system prompt so wording can never drift from tools/blind_pairwise.py."""
    if admin1:
        dummy = {"name": "?", "score": 0.0, "sources": []}
        full = BP.build_admin1_system_prompt(taxonomy, dummy, "ZZZ", {})
    else:
        full = BP.build_system_prompt(taxonomy)
    start = full.index("## The scale")
    end = full.index(RATING_RULES, start)
    return full[start:end].rstrip()


def _taxonomy_section(taxonomy: str) -> str:
    return ("---\n\n# Reference documentation: the outing-risk taxonomy\n\n"
            + taxonomy.strip() + "\n")


FIVE_WAY_OUTPUT_FORMAT = """\
## Output format

Reply with **only** a single JSON object, no prose before or after it:

{"results": [
  {"slot": 1, "score": <float 0.0-1.0>, "why": "<= 40 words, the decisive differences"},
  {"slot": 2, "score": <float 0.0-1.0>, "why": "<= 40 words, the decisive differences"},
  {"slot": 3, "score": <float 0.0-1.0>, "why": "<= 40 words, the decisive differences"},
  {"slot": 4, "score": <float 0.0-1.0>, "why": "<= 40 words, the decisive differences"},
  {"slot": 5, "score": <float 0.0-1.0>, "why": "<= 40 words, the decisive differences"}
]}

The object has exactly one key, "results", holding exactly five entries — one per
dossier, with `slot` matching the dossier number (1-5) and every slot appearing
exactly once. All scores are on the same 0.00-1.00 scale described above,
**higher is safer**; give two decimal places. Rate each dossier on its own merits
against the scale — do not force a difference, and do not let the order of
presentation or the other dossiers influence a rating.
"""


ANCHORS_PATH = HERE.parent / "anchors" / "synthetic_anchors.md"


def load_calibration_anchors() -> str:
    text = ANCHORS_PATH.read_text(encoding="utf-8").strip()
    return ("\n---\n\n# Calibration anchors (fictional reference vignettes)\n\n"
            "The following are FICTIONAL calibration anchors: synthetic jurisdictions "
            "constructed to sit at labeled points of the scale. Use them to calibrate "
            "your own readings and stay consistent with them; they are reference "
            "points, not evidence about any real place.\n\n" + text + "\n")


LOCAL_REGIME_CLAUSE = (
    "Where local regimes vary within a jurisdiction, the country's rating should reflect the\n"
    "mean local regime in addition to the national picture, proportional to how likely trans\n"
    "visitors are to visit them. Each dossier carries a blinded SUBNATIONAL REGIMES\n"
    "paragraph; weigh it so that the rating reflects the local regime impacts in addition to\n"
    "the national picture.")


def build_country_system(taxonomy: str | None = None,
                         local_regime: bool = True,
                         calibration_anchors: bool = False) -> str:
    check_diag_env()
    taxonomy = load_taxonomy() if taxonomy is None else taxonomy
    scale = _production_scale(taxonomy, admin1=False)
    clause = LOCAL_REGIME_CLAUSE if local_regime else ""
    anchors = (load_calibration_anchors() + "\n\n") \
        if calibration_anchors else ""
    return f"""\
You are an expert assessor of travel risk for transgender people. You will be given five
anonymised research dossiers, numbered 1 to 5. Each describes one jurisdiction. You do not
know which jurisdictions they are, and you must not try to guess: your rating must follow
from the documented facts alone.

Your task: rate **each** dossier on the scale below, independently, as the risk faced by a
**transgender visitor** to that jurisdiction if they are discovered or outed there.

{scale}

{RATING_RULES}

## Five-way comparison

Rate all five dossiers in a single response, one entry per dossier.

{clause}

{_taxonomy_section(taxonomy)}
---

{anchors}{FIVE_WAY_OUTPUT_FORMAT}"""


def build_admin1_system(taxonomy: str | None = None,
                        calibration_anchors: bool = False) -> str:
    check_diag_env()
    taxonomy = load_taxonomy() if taxonomy is None else taxonomy
    scale = _production_scale(taxonomy, admin1=True)
    return f"""\
You are an expert assessor of travel risk for transgender people. You will be given five
anonymised dossiers, numbered 1 to 5. Each describes one first-level administrative
division of the SAME country. Identities are withheld: you are not told which country or
which divisions these are, and you must not try to guess. No existing score for any
jurisdiction is provided — derive every number from the documented facts and the scale
description alone.

Your task: rate **each** dossier on the scale below, independently, as the risk faced by a
**transgender visitor** there if they are discovered or outed there.

{scale}

{RATING_RULES}

## Five-way comparison

Rate all five dossiers in a single response, one entry per dossier.

Where local regimes vary within a division, the division's rating should reflect the mean
local regime in addition to the national picture. Each dossier carries the same blinded
national-framework context plus that division's own evidence; weigh local-regime variation
so that the division's rating reflects the mean local regime in addition to the national
picture.

{_taxonomy_section(taxonomy)}
---

{(load_calibration_anchors() + chr(10) + chr(10)) if calibration_anchors else ""}{FIVE_WAY_OUTPUT_FORMAT}"""


# --------------------------------------------------------------------------- #
# Dossiers and user prompts (identity-stripped)
# --------------------------------------------------------------------------- #

def render_country_dossier(iso3: str, countries: dict,
                           include_regimes: bool = True) -> str:
    """Blinded country dossier: blind mirrors + the blinded regimes paragraph.

    Never includes: name, ISO3, score, band, rank, `comparisons`, `sources`
    URLs, `summary` (unblinded) or any other non-blind field.
    """
    rec = countries.get(iso3)
    if not isinstance(rec, dict):
        raise HarnessError(f"no country record for {iso3}")
    parts = [f"### ASSESSMENT\n{clean(rec.get('blindSummary'))}"]
    if include_regimes:
        parts.append(f"### SUBNATIONAL REGIMES\n{load_diversity(iso3)}")
    ss = rec.get("blindSourceSummaries")
    if isinstance(ss, list) and ss:
        items = "\n".join(f"- {clean(x)}" for x in ss if str(x).strip())
        if items:
            parts.append(f"### SOURCE EVIDENCE\n{items}")
    if _has_field(rec, "blindTangential"):
        parts.append("### SECONDARY / SITUATIONAL FACTORS\n"
                     + clean(rec.get("blindTangential")))
    if _has_field(rec, "blindLocalsOnly"):
        parts.append("### AFFECTS RESIDENTS MORE THAN VISITORS\n"
                     + clean(rec.get("blindLocalsOnly")))
    if _has_field(rec, "blindOutOfScope"):
        parts.append("### DELIBERATELY NOT COUNTED\n" + clean(rec.get("blindOutOfScope")))
    return "\n\n".join(parts)


# --------------------------------------------------------------------------- #
# Fail-closed prompt leak gate (2026-11-08): no rendered user prompt may carry
# score references or numeric score-like values. System rubric text is exempt.
# The pre-committed parent-rating variant gets ONE narrowly exempted marked
# block — and only via assert_user_text_clean's allow_parent_rating.
# --------------------------------------------------------------------------- #

LEAK_PATTERNS = (
    re.compile(r"\bnational score\b", re.I),
    re.compile(r"\bsub-?national score\b", re.I),
    # Exempt external-index values carrying an explicit denominator
    # ("-8.75 out of 25", "6.4/10"): external indices' own sub-scores are
    # facts, not the map's score (PIPELINE_INVARIANTS \u00a74); a map score
    # never carries a denominator. GUARD: exemption extra conditions in
    # assert_user_text_clean (see _has_external_denominator) -- value >1
    # required, so 0-1 map-score shapes (incl. "0.45/10") still fail here.
    re.compile(r"\bscores?\b[^.]{0,40}\b\d+\.\d+\b"),
    # Reversed form ("0.42 score"): restricted to the map-score range
    # [0,1] — a decimal outside that range ("4.1 protective-law score",
    # "1.9 incidents") is an external index/count, never the map score.
    re.compile(r"\b[01]\.\d+\b(?!\s+out of\s+\d+)[^.]{0,30}\bscores?\b"),
    # bare two-decimal 0.xx-style values are score-shaped. Exempt: explicit
    # percentages and rate figures carrying a denominator ("per 100,000",
    # "per a small population") — the rubric REQUIRES denominators for rates.
    re.compile(r"\b0\.\d\d\b(?!(?:\s+\S+){0,4}\s+per\b)(?!\s*(?:percent|per\s*cent|%))"),
)


# The ONE marked block that may carry an existing score in a prompt (the
# parent-rating variant). Exact rendering, no other wording: the marker line
# with the declared value followed by one neutral line repeating it.
PARENT_RATING_MARKER = "### PARENT RATING (provided): "
PARENT_RATING_LINE = ("The jurisdiction's national rating under the same rubric "
                      "is {value} (higher is safer).")
PARENT_RATING_VALUE_RE = re.compile(r"[0-9]+\.[0-9]+")


def _require_parent_rating_value(value) -> str:
    """The declared parent rating: a plain decimal string (fail closed)."""
    if not isinstance(value, str) or not PARENT_RATING_VALUE_RE.fullmatch(value):
        raise HarnessError(
            f"parent_rating must be a plain decimal string, got {value!r}")
    return value


def parent_rating_block(value: str) -> str:
    """The ONE marked parent-rating block (marker line + one neutral line)."""
    _require_parent_rating_value(value)
    return (PARENT_RATING_MARKER + value + "\n"
            + PARENT_RATING_LINE.format(value=value))


def _external_denominator_match(pat, m) -> bool:
    """Guarded exemption for the 'scores ... <value>' pattern only: the
    match carries an explicit external denominator ('/N' or 'out of N')
    AND its value is >1. The map safety score lives in [0,1], so a genuine
    map-score leak can never satisfy either condition; bare shapes and
    0-1 values with a denominator (e.g. '0.45/10') remain failures."""
    if not pat.pattern.startswith(r"\bscores?\b"):
        return False
    nums = re.findall(r"-?\d+\.\d+", m.group(0))
    if not nums or float(nums[-1]) <= 1:
        return False
    rest = m.string[m.end():m.end() + 30]
    return bool(re.match(r"\s+out of\s+\d+", rest) or re.match(r"/\d", rest))


def assert_user_text_clean(user_text: str, context: str = "user prompt",
                           allow_parent_rating=None) -> None:
    """Fail-closed leak gate over a rendered user prompt.

    Without `allow_parent_rating` the whole text is scanned strictly with
    LEAK_PATTERNS (unchanged behaviour) and a marked parent-rating block is
    never exempt. With `allow_parent_rating` (a plain decimal string) exactly
    ONE marked block for that value is allowed: it must render exactly and
    carry exactly that value and nothing else score-like; the remainder is
    then scanned strictly with the same LEAK_PATTERNS.
    """
    if allow_parent_rating is None:
        if PARENT_RATING_MARKER in user_text:
            raise HarnessError(
                f"prompt leak gate ({context}): marked parent-rating block present "
                "without allow_parent_rating — the block is never exempt implicitly")
    else:
        value = _require_parent_rating_value(allow_parent_rating)
        block = parent_rating_block(value)
        if user_text.count(PARENT_RATING_MARKER) != 1:
            raise HarnessError(
                f"prompt leak gate ({context}): expected exactly one marked "
                f"parent-rating block, found {user_text.count(PARENT_RATING_MARKER)} "
                "markers")
        start = user_text.index(PARENT_RATING_MARKER)
        line1_end = user_text.find("\n", start)
        if line1_end == -1:
            raise HarnessError(
                f"prompt leak gate ({context}): marked parent-rating block is "
                "truncated (no neutral line follows the marker line)")
        line2_end = user_text.find("\n", line1_end + 1)
        region = user_text[start:line2_end if line2_end != -1 else len(user_text)]
        # The marked block carries exactly the declared value and nothing else
        # score-like (once in the marker line, once in the neutral line).
        tokens = re.findall(r"\d+\.\d+", region)
        if tokens != [value, value]:
            raise HarnessError(
                f"prompt leak gate ({context}): marked block must contain exactly "
                f"{value!r} and nothing else score-like, got {tokens}")
        for pat in LEAK_PATTERNS:
            for m in pat.finditer(region):
                if m.group(0) != value:
                    raise HarnessError(
                        f"prompt leak gate ({context}): marked block carries "
                        f"score-like text {m.group(0)!r} beyond the declared value "
                        f"{value!r}")
        if region != block:
            raise HarnessError(
                f"prompt leak gate ({context}): marked block wording must match "
                f"exactly, got {region!r}")
        user_text = user_text.replace(block, "", 1)   # strip; remainder is strict
    for pat in LEAK_PATTERNS:
        for m in pat.finditer(user_text):
            if _external_denominator_match(pat, m):
                continue
            raise HarnessError(
                f"prompt leak gate ({context}): score-bearing text at "
                f"{user_text[max(0, m.start()-60):m.end()+40]!r}")


def build_country_user(slot_map: dict, countries: dict,
                       include_regimes: bool = True) -> str:
    blocks = []
    for slot in range(1, SLOT_COUNT + 1):
        iso3 = slot_map[str(slot)]["iso3"]
        blocks.append(f"## DOSSIER {slot}\n\n"
                      + render_country_dossier(iso3, countries,
                                               include_regimes=include_regimes))
    user_text = ("Rate the five dossiers below.\n\n" + "\n\n".join(blocks)
                 + "\n\nReply with only the JSON object described in the output format.")
    assert_user_text_clean(user_text, "country")
    return user_text


# --------------------------------------------------------------------------- #
# Shared identity neutralizer (canonical home; global_adm1_iterative aliases
# it). Regex replacement is ONLY a post-hoc failsafe: the primary blinding
# mechanism is model-based rewriting (blind_rewrite.py). This neutralizer
# guarantees that an unneutralized blind field can never reach a prompt
# verbatim — render_admin1_dossier runs every blind field it renders
# through it. Term lists are built programmatically from the record and
# parent names plus the small manual exception tables below (demonyms and
# institutions are irregular in English, so they cannot be derived by
# suffix rules alone).
# --------------------------------------------------------------------------- #

# Generic admin-division words that are not distinctive name tokens.
# "national" and "states" were added 2026-11-30 (see below): ordinary
# prose vocabulary in blind dossiers, which false-flagged every record
# under a parent/sibling carrying them (PNG "National Capital District",
# GRL "Northeast Greenland National Park", USA "United States").
# Directional/generic division words (north, south, ...) were already
# here for the same reason; "national"/"states" are that class.
# "saint" likewise: saint-name divisions are identified by the full
# name / distinctive partner token ("Saint Mary", "Mary"), while bare
# "Saint" is carried by many legitimate sibling/parent names (JAM/BRB/
# KNA/ATG/DMA/SEN parishes, "Saint Kitts and Nevis").
# "trans" likewise: the subject vocabulary itself ("trans visitors"),
# carried as an identity token only via KEN sibling "Trans Nzoia";
# the full sibling name and "Nzoia" still flag a true leak.
# Proven false-positive carriers: in the 20261130 ADM1 cascade these
# four tokens alone were the sole identity-leak problem on 36 records
# (trans 30, national 19, Saint 14, states 16 records touched). Exact
# focal names, distinctive tokens and ISO3 codes are unaffected.
_NAME_STOP = frozenset({"province", "region", "district", "autonomous",
                        "north", "south", "east", "west", "central", "new",
                        "state", "city", "county", "prefecture", "governorate",
                        "territory", "division", "proper", "island", "capital",
                        "national", "states", "saint", "trans",
                        # CASCADE-3 set R (cascade2-remainder-diagnosis.md):
                        # plural/adjectival gaps (islands/territories vs
                        # stopped singulars; southern/northern/western/
                        # eastern vs stopped north/south/east/west) plus
                        # division-type/landscape words in constant subject
                        # use. `united` and set-D singletons deliberately
                        # NOT added. Tokens are matched lower-cased against
                        # _name_tokens (>=4-letter, case-preserved surface),
                        # so plurals/adjectivals must be listed explicitly.
                        # Full focal/parent names are added as terms
                        # independently of _NAME_STOP, so exact-name
                        # matching is unaffected.
                        "municipality", "islands", "territories",
                        "centre", "administrative", "federal", "republic",
                        "highlands", "rural", "point", "cross",
                        "southern", "northern", "western", "eastern",
                        "other", "oblast"})

# Constant renderer chrome (ADM1 template) stripped before leak gating:
# the header literally contains "NATIONAL" and the DATA STATUS block
# "national-level" in every dossier, so neither can be jurisdiction
# identity. Whitespace-collapsed forms (find_identity_leaks runs on
# clean()ed text). Mirrors the exact-string strips previously duplicated
# in dossier_quality_rerate.py / leak_repair_adm1_20261130.py.
_GATE_CHROME = (
    "### PARENT NATIONAL FRAMEWORK (shared context for every dossier \u2014 no score is given)",
    "### DATA STATUS This division's assessment is a flagged estimate "
    "from national-level knowledge of its distinct legal system, not a "
    "dedicated research dossier. Rate what it supports; do not treat "
    "thin data as either safety or danger.",
)

# Manual demonym/adjective exceptions: base name token -> adjective forms.
# Keys are lower-cased name tokens; values are the forms that must never
# survive blinding. Derived programmatically for all other names (see
# division_identity_terms) and supplemented here for irregular cases.
_DEMONYM_EXCEPTIONS = {
    "scotland": ("Scottish", "Scots"),
    "wales": ("Welsh",),
    "england": ("English",),
    "ireland": ("Irish",),
    "kingdom": ("British",),
    "britain": ("British",),
    "united": ("British",),
    "america": ("American",),
    "states": ("American",),
    "france": ("French",),
    "spain": ("Spanish",),
    "germany": ("German",),
    "italy": ("Italian",),
    "portugal": ("Portuguese",),
    "netherlands": ("Dutch",),
    "belgium": ("Belgian",),
    "switzerland": ("Swiss",),
    "austria": ("Austrian",),
    "poland": ("Polish",),
    "russia": ("Russian",),
    "ukraine": ("Ukrainian",),
    "turkey": ("Turkish",),
    "turkiye": ("Turkish",),
    "china": ("Chinese",),
    "india": ("Indian",),
    "pakistan": ("Pakistani",),
    "bangladesh": ("Bangladeshi",),
    "japan": ("Japanese",),
    "korea": ("Korean",),
    "thailand": ("Thai",),
    "vietnam": ("Vietnamese",),
    "indonesia": ("Indonesian",),
    "malaysia": ("Malaysian",),
    "singapore": ("Singaporean",),
    "philippines": ("Filipino",),
    "australia": ("Australian",),
    "canada": ("Canadian",),
    "mexico": ("Mexican",),
    "brazil": ("Brazilian",),
    "argentina": ("Argentine",),
    "chile": ("Chilean",),
    "peru": ("Peruvian",),
    "colombia": ("Colombian",),
    "egypt": ("Egyptian",),
    "nigeria": ("Nigerian",),
    "kenya": ("Kenyan",),
    "ethiopia": ("Ethiopian",),
    "south": ("South African",),
    "africa": ("South African", "African"),
    "israel": ("Israeli",),
    "saudi": ("Saudi",),
    "arabia": ("Saudi",),
    "iran": ("Iranian",),
    "iraq": ("Iraqi",),
    "afghanistan": ("Afghan",),
    "myanmar": ("Burmese",),
    "burma": ("Burmese",),
    "cambodia": ("Cambodian",),
    "laos": ("Lao",),
    "mongolia": ("Mongolian",),
    "nepal": ("Nepali",),
    "bhutan": ("Bhutanese",),
    "sri": ("Sri Lankan",),
    "lanka": ("Sri Lankan",),
    "new": ("New Zealander",),
    "zealand": ("New Zealander",),
    "iceland": ("Icelandic",),
    "denmark": ("Danish",),
    "norway": ("Norwegian",),
    "sweden": ("Swedish",),
    "finland": ("Finnish",),
    "greece": ("Greek",),
    "romania": ("Romanian",),
    "bulgaria": ("Bulgarian",),
    "croatia": ("Croatian",),
    "serbia": ("Serbian",),
    "hungary": ("Hungarian",),
    "czech": ("Czech",),
    "slovakia": ("Slovak",),
    "lithuania": ("Lithuanian",),
    "latvia": ("Latvian",),
    "estonia": ("Estonian",),
}

# Manual institution exceptions: exact phrases that identify a record or
# its parent even when every name token alone is generic. Keys are the
# record-name (lower-cased) or parent-name fragments they apply to.
_INSTITUTION_EXCEPTIONS = {
    "scotland": ("Scottish Parliament", "Court of Session", "Police Scotland",
                 "Scottish Prison Service", "Scottish Government",
                 "Crown Office and Procurator Fiscal Service",
                 "NHS Scotland", "National Health Service Scotland"),
    "wales": ("Welsh Parliament", "Senedd", "Welsh Government"),
    "england": ("NHS England", "Health and Care Professions Council"),
    "northern ireland": ("Northern Ireland Assembly", "Police Service of Northern Ireland"),
    "united kingdom": ("Scottish Parliament", "Court of Session", "Police Scotland",
                       "Scottish Prison Service", "Scottish Government",
                       "Crown Office and Procurator Fiscal Service", "NHS Scotland",
                       "Welsh Parliament", "Senedd", "Welsh Government",
                       "NHS England", "British Transport Police",
                       "Equality and Human Rights Commission"),
    "united states": ("United States Congress", "Federal Bureau of Investigation"),
}

_GENERIC_INSTITUTION_SUFFIXES = ("Parliament", "Assembly", "Government",
                                 "Police Service", "Prison Service",
                                 "Court of Session", "High Court", "Supreme Court",
                                 "National Health Service")


def _name_tokens(name: str) -> list[str]:
    """Distinctive >=4-letter tokens of a name, minus stopwords."""
    out = []
    for tok in re.findall(r"[A-Za-zÀ-ɿ]{4,}", str(name or "")):
        if tok.lower() in _NAME_STOP:
            continue
        if tok not in out:
            out.append(tok)
    return out


def _derived_demonyms(tokens) -> list[str]:
    """Candidate adjective forms for tokens without a manual exception.

    Deliberately over-generates (failsafe flagging may over-match); the
    neutralizer only replaces tokens that actually appear in the text.
    """
    out = []
    for tok in tokens:
        low = tok.lower()
        if low in _DEMONYM_EXCEPTIONS:
            out.extend(_DEMONYM_EXCEPTIONS[low])
            continue
        base = tok.rstrip("y")
        for cand in (tok + "n", tok + "an", tok + "ian", tok + "ese",
                     base + "ian", base + "ese", base + "ite"):
            if cand not in out:
                out.append(cand)
    return out


def division_identity_terms(rec_name: str, parent_name: str = "",
                            sibling_names=()) -> list[str]:
    """Canonical identity terms for a division: full names, distinctive
    tokens, demonym/adjective forms, and institution phrases. Longest
    first so phrases are replaced before their component tokens."""
    terms: set[str] = set()
    names = [rec_name] + [str(s) for s in (sibling_names or ())]
    for name in names:
        if not name:
            continue
        terms.add(str(name))
        tokens = _name_tokens(name)
        terms.update(tokens)
        terms.update(_derived_demonyms(tokens))
        for suffix in _GENERIC_INSTITUTION_SUFFIXES:
            terms.add(f"{name} {suffix}")
        low_name = str(name).lower()
        for key, insts in _INSTITUTION_EXCEPTIONS.items():
            if key in low_name or key in str(parent_name or "").lower():
                terms.update(insts)
    # angle: parent demonyms also fingerprint divisions of that parent
    # country (e.g. "Scottish" under United Kingdom) via the exceptions
    # keyed on the parent name.
    p_tokens = _name_tokens(parent_name or "")
    terms.update(_derived_demonyms(p_tokens))
    low_parent = str(parent_name or "").lower()
    for key, insts in _INSTITUTION_EXCEPTIONS.items():
        if key in low_parent:
            terms.update(insts)
    terms.discard("")
    return sorted(terms, key=lambda t: (-len(t), t.lower()))


def country_identity_terms(parent_name: str, iso3: str) -> list[str]:
    """Canonical identity terms for the parent country."""
    terms: set[str] = set()
    if parent_name:
        terms.add(str(parent_name))
        tokens = _name_tokens(parent_name)
        terms.update(tokens)
        terms.update(_derived_demonyms(tokens))
        for suffix in _GENERIC_INSTITUTION_SUFFIXES:
            terms.add(f"{parent_name} {suffix}")
    if iso3:
        terms.add(str(iso3))
    low_parent = str(parent_name or "").lower()
    for key, insts in _INSTITUTION_EXCEPTIONS.items():
        if key in low_parent:
            terms.update(insts)
    terms.discard("")
    return sorted(terms, key=lambda t: (-len(t), t.lower()))


def _replace_terms(text: str, terms, repl: str) -> str:
    for term in terms:
        if not term:
            continue
        text = re.sub(rf"\b{re.escape(term)}\b", repl, text, flags=re.I)
    return text


def neutralize(text: str, rec_name: str, iso3: str, parent_name: str,
               score_values=(), sibling_names=(), division_repl: str = "this division") -> str:
    """Shared name/score neutralizer (post-hoc failsafe, not the primary
    blinding transform — see blind_rewrite.py for the model-based writer).

    Replaces division identity terms (names, tokens, demonyms, institutions)
    with `division_repl`, parent country terms / ISO3 with "this country",
    removes score-like numbers and score-referencing phrases. HTML is
    cleaned first. Canonical single-render rule: callers must render each
    fact exactly once — blindSummary is a blinded rewrite of summary, not
    additional evidence, so a dossier must not contain both.
    """
    t = clean(text)
    if not t:
        return ""
    t = _replace_terms(t, division_identity_terms(rec_name, parent_name,
                                                  sibling_names),
                       division_repl)
    t = _replace_terms(t, country_identity_terms(parent_name, iso3),
                       "this country")
    for v in score_values:
        if v is not None:
            t = re.sub(rf"\b{re.escape(str(v))}\b", "", t)
    t = re.sub(r"\b[01]\.\d+\b", "", t)
    t = re.sub(r"\bnational score\b", "national assessment", t, flags=re.I)
    t = re.sub(r"\bnational level\b", "national assessment", t, flags=re.I)
    t = re.sub(r"\bnational picture\b", "national assessment", t, flags=re.I)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .,;")
    return t


def find_identity_leaks(text: str, rec_name: str, parent_name: str,
                        iso3: str, sibling_names=()) -> list[str]:
    """Regex leak-gate failsafe: identity terms present in `text`.

    Returns the sorted set of matched terms (empty when clean). The gate
    is a flag, never a transform: residual hits are listed for a
    model/manual pass, not regex-fixed away.
    """
    t = clean(text)
    if not t:
        return []
    for _chrome in _GATE_CHROME:
        t = t.replace(_chrome, "")
    terms = (division_identity_terms(rec_name, parent_name, sibling_names)
             + country_identity_terms(parent_name, iso3))
    hits = set()
    for term in terms:
        if not term:
            continue
        # The ISO3 code is matched case-sensitively (exact uppercase): codes
        # can collide with English function words (AND "and", ARE "are",
        # PER "per"), and a genuine code leak in blind text appears as the
        # uppercase code, never as the lowercase common word.
        flags = 0 if (iso3 and term == iso3) else re.I
        m = re.search(rf"\b{re.escape(term)}\b", t, flags=flags)
        if m:
            hits.add(m.group(0))
    # matched surface forms may differ in case from the canonical term
    return sorted(hits, key=str.lower)


def render_admin1_dossier(record_id: str, parent_iso: str,
                          admin1: dict, countries: dict) -> str:
    """Blinded division dossier with the parent's blind national framework.

    The framework is exactly the four design-enumerated fields, sources capped
    at 8; the diversity paragraph, the parent's score/identity and the
    division's own name/summary/modelContext never appear. Every blind
    field rendered here is passed through the shared neutralize() first,
    so an unneutralized blind field can never reach a prompt verbatim
    (failsafe; primary blinding is the model-based rewrite in
    blind_rewrite.py). Canonical single-render rule: this dossier is the
    ONE rendering of the division's facts (blindSummary is a blinded
    rewrite of summary, not additional evidence) — callers must not
    append summary-derived local evidence for records that have a
    blindSummary; see global_adm1_iterative.build_context.
    """
    rec = admin1.get(record_id)
    if not isinstance(rec, dict) or rec.get("iso3") != parent_iso:
        raise HarnessError(f"no division record {record_id!r} under {parent_iso}")
    parent = countries.get(parent_iso)
    if not isinstance(parent, dict):
        raise HarnessError(f"no parent country record for {parent_iso}")
    parent_name = str(parent.get("name") or "")
    rec_name = str(rec.get("name") or "")
    sibling_names = [str(r.get("name") or "") for r in admin1.values()
                     if isinstance(r, dict) and r.get("iso3") == parent_iso
                     and str(r.get("name") or "")]
    score_vals = [rec.get("score"), rec.get("iterativeScore"),
                  parent.get("score"), parent.get("iterativeScore")]

    def _neut_division(value) -> str:
        return neutralize(value, rec_name, parent_iso, parent_name,
                          score_vals, sibling_names)

    def _neut_parent(value) -> str:
        # Parent framework mentions of any sibling division are replaced
        # with a generic division reference, not "this division".
        return neutralize(value, parent_name, parent_iso, parent_name,
                          score_vals, sibling_names,
                          division_repl="a division of this country")

    framework = []
    for field in PARENT_FRAMEWORK_FIELDS:
        if _has_field(parent, field):
            label = {"blindSummary": "ASSESSMENT",
                     "blindTangential": "SECONDARY / SITUATIONAL FACTORS",
                     "blindLocalsOnly": "AFFECTS RESIDENTS MORE THAN VISITORS"}[field]
            framework.append(f"{label}\n{_neut_parent(parent.get(field))}")
    ss = parent.get("blindSourceSummaries")
    if isinstance(ss, list) and ss:
        items = [_neut_parent(x) for x in ss[:PARENT_FRAMEWORK_SOURCES_CAP]
                 if str(x).strip()]
        items = [x for x in items if x]
        if items:
            framework.append("SOURCE EVIDENCE (first "
                             f"{PARENT_FRAMEWORK_SOURCES_CAP})\n"
                             + "\n".join(f"- {x}" for x in items))

    parts = ["### PARENT NATIONAL FRAMEWORK "
             "(shared context for every dossier — no score is given)\n\n"
             + "\n\n".join(framework)]
    evidence = [f"### DIVISION EVIDENCE\n{_neut_division(rec.get('blindSummary'))}"]
    ss = rec.get("blindSourceSummaries")
    if isinstance(ss, list) and ss:
        items = "\n".join(f"- {_neut_division(x)}" for x in ss if str(x).strip())
        items = "\n".join(line for line in items.splitlines() if line != "- ")
        if items.strip("\n- "):
            evidence.append(f"### SOURCE EVIDENCE\n{items}")
    for field, label in (("blindTangential", "### SECONDARY / SITUATIONAL FACTORS"),
                         ("blindLocalsOnly", "### AFFECTS RESIDENTS MORE THAN VISITORS"),
                         ("blindOutOfScope", "### DELIBERATELY NOT COUNTED")):
        if _has_field(rec, field):
            evidence.append(f"{label}\n{_neut_division(rec.get(field))}")
    if rec.get("estimated"):
        evidence.append("### DATA STATUS\nThis division's assessment is a flagged "
                        "estimate from national-level knowledge of its distinct legal "
                        "system, not a dedicated research dossier. Rate what it "
                        "supports; do not treat thin data as either safety or danger.")
    parts.extend(evidence)
    return "\n\n".join(parts)


def render_parent_anchor_dossier(parent_iso: str, admin1: dict, countries: dict) -> str:
    """Parent-anchor dossier in the identical ADM1 template.

    Used as the partner-only reference in parent-anchor pairings: the same
    PARENT NATIONAL FRAMEWORK block as every division dossier, then the
    parent's own blind evidence neutralized as the "division" evidence
    (rec_name = parent name, so parent-local facts render exactly once and
    no parent identity or score survives neutralize()). A division with no
    local differentiator renders the same shape, so the pairing asks only
    whether the focal division differs from the national regime. The
    parent's score is never shown in the dossier and the anchor is never
    updated by callers (partner-only).
    """
    parent = countries.get(parent_iso)
    if not isinstance(parent, dict):
        raise HarnessError(f"no parent country record for {parent_iso}")
    parent_name = str(parent.get("name") or "")
    sibling_names = [str(r.get("name") or "") for r in admin1.values()
                     if isinstance(r, dict) and r.get("iso3") == parent_iso
                     and str(r.get("name") or "")]
    score_vals = [parent.get("score"), parent.get("iterativeScore")]

    def _neut_parent(value) -> str:
        return neutralize(value, parent_name, parent_iso, parent_name,
                          score_vals, sibling_names,
                          division_repl="a division of this country")

    def _neut_evidence(value) -> str:
        return neutralize(value, parent_name, parent_iso, parent_name,
                          score_vals, sibling_names)

    framework = []
    for field in PARENT_FRAMEWORK_FIELDS:
        if _has_field(parent, field):
            label = {"blindSummary": "ASSESSMENT",
                     "blindTangential": "SECONDARY / SITUATIONAL FACTORS",
                     "blindLocalsOnly": "AFFECTS RESIDENTS MORE THAN VISITORS"}[field]
            framework.append(f"{label}\n{_neut_parent(parent.get(field))}")
    ss = parent.get("blindSourceSummaries")
    if isinstance(ss, list) and ss:
        items = [_neut_parent(x) for x in ss[:PARENT_FRAMEWORK_SOURCES_CAP]
                 if str(x).strip()]
        items = [x for x in items if x]
        if items:
            framework.append("SOURCE EVIDENCE (first "
                             f"{PARENT_FRAMEWORK_SOURCES_CAP})\n"
                             + "\n".join(f"- {x}" for x in items))
    parts = ["### PARENT NATIONAL FRAMEWORK "
             "(shared context for every dossier — no score is given)\n\n"
             + "\n\n".join(framework)]
    evidence = [f"### DIVISION EVIDENCE\n{_neut_evidence(parent.get('blindSummary'))}"]
    ss = parent.get("blindSourceSummaries")
    if isinstance(ss, list) and ss:
        items = "\n".join(f"- {_neut_evidence(x)}" for x in ss if str(x).strip())
        items = "\n".join(line for line in items.splitlines() if line != "- ")
        if items.strip("\n- "):
            evidence.append(f"### SOURCE EVIDENCE\n{items}")
    for field, label in (("blindTangential", "### SECONDARY / SITUATIONAL FACTORS"),
                         ("blindLocalsOnly", "### AFFECTS RESIDENTS MORE THAN VISITORS"),
                         ("blindOutOfScope", "### DELIBERATELY NOT COUNTED")):
        if _has_field(parent, field):
            evidence.append(f"{label}\n{_neut_evidence(parent.get(field))}")
    parts.extend(evidence)
    return "\n\n".join(parts)


def build_admin1_user(slot_map: dict, parent_iso: str,
                      admin1: dict, countries: dict,
                      parent_rating=None) -> str:
    blocks = []
    for slot in range(1, SLOT_COUNT + 1):
        rid = slot_map[str(slot)]["record_id"]
        blocks.append(f"## DOSSIER {slot}\n\n"
                      + render_admin1_dossier(rid, parent_iso, admin1, countries))
    preamble = "Rate the five dossiers below."
    if parent_rating is not None:
        # ONE marked block, with the shared parent-framework context and once
        # per prompt (never per dossier): the only place a score may appear.
        preamble += "\n\n" + parent_rating_block(parent_rating)
    user_text = (preamble + "\n\n" + "\n\n".join(blocks)
                 + "\n\nReply with only the JSON object described in the output format.")
    assert_user_text_clean(user_text, "admin1", allow_parent_rating=parent_rating)
    return user_text


# --------------------------------------------------------------------------- #
# Schedule builders (write only under frozen/)
# --------------------------------------------------------------------------- #

def country_schedule_path(locked_iso="USA", ablation_no_local: bool = False,
                          calibration_anchors: bool = False) -> Path:
    suffix = "_nolocal" if ablation_no_local else ""
    if calibration_anchors:
        suffix += "_anchored"
    if locked_iso and locked_iso != US_ISO3:
        return Path(FROZEN_DIR) / f"schedule_country_{str(locked_iso).upper()}{suffix}.json"
    return Path(FROZEN_DIR) / ("schedule_country%s.json" % suffix)


def admin1_schedule_path(iso3: str, parent_rating=None,
                         calibration_anchors: bool = False) -> Path:
    """frozen/schedule_admin1_<ISO3>.json — or the *_scored variant when a
    parent rating is declared (a distinct artifact; the plain schedule of the
    no-rating wave is never overwritten); *_anchored marks the calibration-
    anchor variant."""
    suffix = "_scored" if parent_rating is not None else ""
    if calibration_anchors:
        suffix += "_anchored"
    return Path(FROZEN_DIR) / f"schedule_admin1_{str(iso3).upper()}{suffix}.json"


def _source_pins(kinds: tuple[str, ...]) -> dict[str, str]:
    pins = {"research/outing-risk-taxonomy.md": sha256_file(TAXONOMY_PATH),
            "tools/blind_pairwise.py": sha256_file(Path(BP.__file__)),
            "data/countries.json": sha256_file(COUNTRIES_PATH)}
    if "admin1" in kinds:
        pins["data/admin1.json"] = sha256_file(ADMIN1_PATH)
    return pins


def _source_paths() -> dict[str, Path]:
    return {"research/outing-risk-taxonomy.md": TAXONOMY_PATH,
            "tools/blind_pairwise.py": Path(BP.__file__),
            "data/countries.json": Path(COUNTRIES_PATH),
            "data/admin1.json": Path(ADMIN1_PATH)}


def _rng_metadata(seed: int) -> dict:
    return {"module": "random.Random", "algorithm": "MT19937",
            "seed": seed, "python": sys.version.split()[0]}


def _validate_schedule_args(n_calls, seed) -> tuple[int, int]:
    return _require_int(n_calls, "n_calls"), _require_int(seed, "seed", minimum=0)


def make_country_schedule(n_calls, seed, locked_iso="USA",
                          us_locked: bool = None,
                          ablation_no_local: bool = False,
                          calibration_anchors: bool = False) -> dict:
    """Build (and write) the frozen country schedule.

    Stratified five-country draws (one per overlapping percentile band, no
    repeat inside a call; locked mode forces `locked_iso` (default USA) into
    its own band's slot), dossiers shuffled into display slots, per-call slot
    map + system/user message hashes recorded. `us_locked=False` (legacy CLI
    `--no-us-lock`) means no locked country at all. Fails closed before
    writing anything.
    """
    if us_locked is not None:            # legacy argument compatibility
        locked_iso = US_ISO3 if us_locked else None
    locked_iso = US_ISO3 if locked_iso == "USA" else locked_iso
    check_diag_env()
    n_calls, seed = _validate_schedule_args(n_calls, seed)
    countries = load_countries()
    taxonomy = load_taxonomy()
    pcts = percentile_ranks(countries)
    eligible = eligible_countries(countries)
    rng = random.Random(seed)
    system_text = build_country_system(taxonomy,
                                       local_regime=not ablation_no_local,
                                       calibration_anchors=calibration_anchors)

    calls, diversity_shas = [], {}
    for idx in range(1, n_calls + 1):
        selection, slot_map = _draw_call(rng, eligible, pcts, locked_iso)
        for entry in selection:
            iso3 = entry["iso3"]
            if iso3 not in diversity_shas:
                diversity_shas[iso3] = sha256_text(load_diversity(iso3))
        user_text = build_country_user(slot_map, countries,
                                       include_regimes=not ablation_no_local)
        calls.append({"call": idx, "selection": selection, "slot_map": slot_map,
                      "system_sha256": sha256_text(system_text),
                      "user_sha256": sha256_text(user_text)})

    doc = {"kind": "country", "version": SCHEDULE_VERSION, "seed": seed,
           "rng": _rng_metadata(seed), "n_calls": n_calls,
           "locked_iso": locked_iso,
           "ablation_no_local": bool(ablation_no_local),
           "calibration_anchors": bool(calibration_anchors),
           "us_locked": bool(locked_iso == US_ISO3),
           "bands": [list(b) for b in BANDS],
           "percentile_method": "average-rank over all records in data/countries.json: "
                                "p = 100 * avg_rank / (n - 1), zero-based ranks, tied "
                                "scores share the average rank; band membership is "
                                "lo <= p <= hi (closed intervals)",
           "rubric_version": RUBRIC_VERSION,
           "sources": _source_pins(("country",)),
           "diversity_blind_sha256": diversity_shas,
           "calls": calls}
    write_json(country_schedule_path(locked_iso, ablation_no_local,
                                     calibration_anchors), doc)
    return doc


def make_country_schedule_covering(seed,
                                   calibration_anchors: bool = False) -> dict:
    """Full-coverage country schedule: every eligible country appears in
    exactly one five-country panel. Countries are sorted by percentile and
    dealt into five equal strata (quintiles); each call takes one country per
    stratum, so every panel spans the scale and coverage is exact
    (ceil(n/5) calls; the two grid-fill slots at n=233 are pre-declared
    duplicates). Deterministic under the seed.
    """
    check_diag_env()
    seed = _validate_schedule_args(1, seed)[1]
    countries = load_countries()
    taxonomy = load_taxonomy()
    pcts = percentile_ranks(countries)
    eligible = sorted(eligible_countries(countries), key=lambda i: (pcts[i], i))
    rng = random.Random(seed ^ 0xC0FE)
    n = len(eligible)
    n_calls = (n + SLOT_COUNT - 1) // SLOT_COUNT
    strata: list[list[str]] = [[] for _ in range(SLOT_COUNT)]
    for pos, iso in enumerate(eligible):
        strata[pos % SLOT_COUNT].append(iso)   # round-robin over pct-sorted list
    for s in strata:
        rng.shuffle(s)
    system_text = build_country_system(taxonomy,
                                       calibration_anchors=calibration_anchors)
    calls, diversity_shas = [], {}
    used = set()
    for idx in range(1, n_calls + 1):
        entries = []
        for band in range(SLOT_COUNT):
            s = strata[band]
            iso = s[idx - 1] if idx <= len(s) else s[(idx - 1) % len(s)]
            entries.append({"band": None, "iso3": iso,
                            "forced_usa": False, "forced_lock": False,
                            "duplicate_draw": iso in used})
            used.add(iso)
        rng.shuffle(entries)
        slot_map = {str(s2): entries[s2 - 1] for s2 in range(1, SLOT_COUNT + 1)}
        for e in entries:
            if e["iso3"] not in diversity_shas:
                diversity_shas[e["iso3"]] = sha256_text(load_diversity(e["iso3"]))
        user_text = build_country_user(slot_map, countries)
        calls.append({"call": idx, "selection": entries, "slot_map": slot_map,
                      "system_sha256": sha256_text(system_text),
                      "user_sha256": sha256_text(user_text)})
    doc = {"kind": "country", "version": SCHEDULE_VERSION, "seed": seed,
           "rng": _rng_metadata(seed), "n_calls": n_calls,
           "locked_iso": None, "us_locked": False,
           "coverage_mode": "all-eligible-countries-once",
           "ablation_no_local": False,
           "calibration_anchors": bool(calibration_anchors),
           "bands": [list(b) for b in BANDS],
           "rubric_version": RUBRIC_VERSION,
           "sources": _source_pins(("country",)),
           "diversity_blind_sha256": diversity_shas,
           "calls": calls}
    suffix = "_anchored" if calibration_anchors else ""
    write_json(Path(FROZEN_DIR) / f"schedule_country_all{suffix}.json", doc)
    return doc


def make_country_schedule_bag(bag, repeats, seed,
                              calibration_anchors: bool = True) -> dict:
    """Grab-bag consistency schedule: every call contains one bag country
    (round-robin) plus four stratified random partners (one per percentile
    quartile). n_calls = repeats x len(bag), so each bag country appears in
    exactly `repeats` calls. Deterministic under the seed.
    """
    check_diag_env()
    repeats, seed = _validate_schedule_args(repeats, seed)
    countries = load_countries()
    taxonomy = load_taxonomy()
    pcts = percentile_ranks(countries)
    eligible = sorted(eligible_countries(countries))
    bag = [b.upper() for b in bag]
    for b in bag:
        if b not in eligible:
            raise HarnessError(f"bag country {b} not eligible")
    rng = random.Random(seed ^ 0xBA6)
    strata: list[list[str]] = [[] for _ in range(4)]
    for iso in eligible:
        strata[min(3, int(pcts[iso] // 25))].append(iso)
    for s in strata:
        s.sort()
        rng.shuffle(s)
    n_calls = repeats * len(bag)
    system_text = build_country_system(taxonomy,
                                       calibration_anchors=calibration_anchors)
    calls, diversity_shas = [], {}
    for idx in range(1, n_calls + 1):
        focus = bag[(idx - 1) % len(bag)]
        partners = []
        for q in range(4):
            pool = [i for i in strata[q] if i != focus and i not in partners]
            partners.append(rng.choice(pool))
        entries = [{"band": None, "iso3": focus, "forced_usa": False,
                    "forced_lock": False, "duplicate_draw": False,
                    "bag_focus": True}] + [
                   {"band": None, "iso3": i, "forced_usa": False,
                    "forced_lock": False, "duplicate_draw": False,
                    "bag_focus": False} for i in partners]
        rng.shuffle(entries)
        slot_map = {str(s2): entries[s2 - 1] for s2 in range(1, SLOT_COUNT + 1)}
        for e in entries:
            if e["iso3"] not in diversity_shas:
                diversity_shas[e["iso3"]] = sha256_text(load_diversity(e["iso3"]))
        user_text = build_country_user(slot_map, countries)
        calls.append({"call": idx, "selection": entries, "slot_map": slot_map,
                      "system_sha256": sha256_text(system_text),
                      "user_sha256": sha256_text(user_text)})
    doc = {"kind": "country", "version": SCHEDULE_VERSION, "seed": seed,
           "rng": _rng_metadata(seed), "n_calls": n_calls,
           "locked_iso": None, "us_locked": False,
           "coverage_mode": "grab-bag-consistency",
           "bag": bag, "repeats": repeats,
           "ablation_no_local": False,
           "calibration_anchors": bool(calibration_anchors),
           "bands": [list(b) for b in BANDS],
           "rubric_version": RUBRIC_VERSION,
           "sources": _source_pins(("country",)),
           "diversity_blind_sha256": diversity_shas,
           "calls": calls}
    write_json(Path(FROZEN_DIR) / "schedule_country_bag.json", doc)
    return doc


def make_admin1_schedule(iso3, n_calls, seed, parent_rating=None,
                         calibration_anchors: bool = False) -> dict:
    """Build (and write) frozen/schedule_admin1_<ISO3>.json.

    Five divisions of ONE country drawn per call (no repeat inside a call),
    identities withheld in the prompts, per-call slot map + message hashes.
    With `parent_rating` (a plain decimal string) every user prompt carries ONE
    marked parent-rating block and the schedule is written to the *_scored
    variant; the draws are byte-identical to the no-rating schedule under the
    same seed. Fails closed before writing anything.
    """
    check_diag_env()
    iso3 = str(iso3).upper().strip()
    if not re.fullmatch(r"[A-Z]{3}", iso3):
        raise HarnessError(f"iso3 must be three letters, got {iso3!r}")
    n_calls, seed = _validate_schedule_args(n_calls, seed)
    if parent_rating is not None:
        _require_parent_rating_value(parent_rating)
    countries = load_countries()
    admin1 = load_admin1()
    taxonomy = load_taxonomy()
    if iso3 not in countries:
        raise HarnessError(f"no country record for {iso3}")
    pool = eligible_divisions(admin1, iso3)
    if len(pool) < SLOT_COUNT:
        raise HarnessError(
            f"{iso3} has {len(pool)} eligible divisions; five-way needs at least "
            f"{SLOT_COUNT} (scored + blind-complete records only)")
    rng = random.Random(seed)
    system_text = build_admin1_system(taxonomy,
                                      calibration_anchors=calibration_anchors)

    calls = []
    for idx in range(1, n_calls + 1):
        drawn = rng.sample(pool, SLOT_COUNT)
        entries = [{"record_id": rid} for rid in drawn]
        rng.shuffle(entries)
        slot_map = {str(s): entries[s - 1] for s in range(1, SLOT_COUNT + 1)}
        user_text = build_admin1_user(slot_map, iso3, admin1, countries,
                                      parent_rating=parent_rating)
        calls.append({"call": idx, "selection": [e["record_id"] for e in entries],
                      "slot_map": slot_map,
                      "system_sha256": sha256_text(system_text),
                      "user_sha256": sha256_text(user_text)})

    doc = {"kind": "admin1", "version": SCHEDULE_VERSION, "seed": seed,
           "rng": _rng_metadata(seed), "n_calls": n_calls, "iso3": iso3,
           "parent_rating": parent_rating,
           "calibration_anchors": bool(calibration_anchors),
           "us_locked": False,
           "percentile_method": "not applicable (one country's divisions; "
                                "simple random draws without replacement inside a call)",
           "rubric_version": RUBRIC_VERSION,
           "sources": _source_pins(("admin1",)),
           "calls": calls}
    write_json(admin1_schedule_path(iso3, parent_rating,
                                    calibration_anchors), doc)
    return doc


# --------------------------------------------------------------------------- #
# Schedule gates (read-only)
# --------------------------------------------------------------------------- #

def load_schedule(path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise HarnessError(f"missing schedule {p}")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise HarnessError(f"{p} is not valid JSON: {e}")
    if not isinstance(doc, dict):
        raise HarnessError(f"{p}: schedule must be a JSON object")
    return doc


def validate_schedule_doc(doc: dict) -> None:
    if doc.get("version") != SCHEDULE_VERSION:
        raise HarnessError(f"schedule version {doc.get('version')!r} != {SCHEDULE_VERSION}")
    kind = doc.get("kind")
    if kind not in SCHEDULE_KINDS:
        raise HarnessError(f"unknown schedule kind {kind!r}")
    if kind == "country":
        if doc.get("parent_rating") is not None:
            raise HarnessError("country schedules never carry a parent_rating")
    elif doc.get("parent_rating") is not None:
        _require_parent_rating_value(doc["parent_rating"])
    if isinstance(doc.get("seed"), bool) or not isinstance(doc.get("seed"), int):
        raise HarnessError("schedule seed missing or not an integer")
    n_calls = doc.get("n_calls")
    if isinstance(n_calls, bool) or not isinstance(n_calls, int) or n_calls < 1:
        raise HarnessError("schedule n_calls invalid")
    calls = doc.get("calls")
    if not isinstance(calls, list) or len(calls) != n_calls:
        raise HarnessError("schedule calls list missing or length mismatch")
    if doc.get("rubric_version") != RUBRIC_VERSION:
        raise HarnessError(f"schedule rubric {doc.get('rubric_version')!r} != "
                           f"current {RUBRIC_VERSION!r}")
    if not isinstance(doc.get("sources"), dict) or not doc["sources"]:
        raise HarnessError("schedule source pins missing")
    for label, want in doc["sources"].items():
        if not isinstance(want, str) or not SHA_RE.match(want):
            raise HarnessError(f"bad source pin for {label!r}")
    slots_expected = {str(s) for s in range(1, SLOT_COUNT + 1)}
    for pos, call in enumerate(calls, start=1):
        if call.get("call") != pos:
            raise HarnessError(f"call {pos}: index mismatch")
        if not isinstance(call.get("system_sha256"), str) or \
                not SHA_RE.match(call["system_sha256"]):
            raise HarnessError(f"call {pos}: bad system_sha256")
        if not isinstance(call.get("user_sha256"), str) or \
                not SHA_RE.match(call["user_sha256"]):
            raise HarnessError(f"call {pos}: bad user_sha256")
        slot_map = call.get("slot_map")
        if not isinstance(slot_map, dict) or set(slot_map) != slots_expected:
            raise HarnessError(f"call {pos}: slot_map keys must be exactly "
                               f"{sorted(slots_expected)}")
        if kind == "country":
            isos = [slot_map[s].get("iso3") for s in sorted(slots_expected)
                    if isinstance(slot_map[s], dict)]
            if len(isos) != SLOT_COUNT or len(set(isos)) != SLOT_COUNT \
                    or not all(isinstance(i, str) for i in isos):
                raise HarnessError(f"call {pos}: five distinct ISO3s required")
            if doc.get("us_locked") and US_ISO3 not in isos:
                raise HarnessError(f"call {pos}: US-locked schedule missing {US_ISO3}")
        else:
            rids = [slot_map[s].get("record_id") for s in sorted(slots_expected)
                    if isinstance(slot_map[s], dict)]
            if len(rids) != SLOT_COUNT or len(set(rids)) != SLOT_COUNT \
                    or not all(isinstance(i, str) for i in rids):
                raise HarnessError(f"call {pos}: five distinct record ids required")
        selection = call.get("selection")
        if not isinstance(selection, list) or len(selection) != SLOT_COUNT:
            raise HarnessError(f"call {pos}: selection must list five draws")


def verify_schedule_sources(doc: dict) -> None:
    paths = _source_paths()
    for label, want in doc["sources"].items():
        if label not in paths:
            raise HarnessError(f"unknown source pin {label!r}")
        path = paths[label]
        if not Path(path).is_file():
            raise HarnessError(f"pinned source missing: {path}")
        got = sha256_file(path)
        if got != want:
            raise HarnessError(
                f"source drift: {label} sha256 {got} != pinned {want}; "
                "rebuild the schedule against the current bytes")


def rebuild_messages(doc: dict) -> list[tuple[str, str]]:
    """Re-derive (system, user) for every call from the recorded slot map."""
    kind = doc["kind"]
    taxonomy = load_taxonomy()
    if kind == "country":
        countries = load_countries()
        no_local = bool(doc.get("ablation_no_local"))
        system_text = build_country_system(
            taxonomy, local_regime=not no_local,
            calibration_anchors=bool(doc.get("calibration_anchors")))
        return [(system_text, build_country_user(c["slot_map"], countries,
                                                 include_regimes=not no_local))
                for c in doc["calls"]]
    admin1 = load_admin1()
    countries = load_countries()
    parent_iso = doc.get("iso3")
    if not isinstance(parent_iso, str):
        raise HarnessError("admin1 schedule missing iso3")
    system_text = build_admin1_system(
        taxonomy, calibration_anchors=bool(doc.get("calibration_anchors")))
    parent_rating = doc.get("parent_rating")
    return [(system_text,
             build_admin1_user(c["slot_map"], parent_iso, admin1, countries,
                               parent_rating=parent_rating))
            for c in doc["calls"]]


def verify_schedule_hashes(doc: dict) -> list[str]:
    problems = []
    try:
        rebuilt = rebuild_messages(doc)
    except HarnessError as e:
        return [str(e)]
    for call, (system_text, user_text) in zip(doc["calls"], rebuilt):
        if sha256_text(system_text) != call["system_sha256"]:
            problems.append(f"call {call['call']}: system message hash mismatch")
        if sha256_text(user_text) != call["user_sha256"]:
            problems.append(f"call {call['call']}: user message hash mismatch")
    return problems


def run_schedule_gates(path) -> dict:
    """All static (no-write, no-network) gates; returns the schedule doc."""
    doc = load_schedule(path)
    validate_schedule_doc(doc)
    verify_schedule_sources(doc)
    problems = verify_schedule_hashes(doc)
    if problems:
        raise HarnessError("schedule message verification failed: "
                           + "; ".join(problems[:4]))
    return doc


# --------------------------------------------------------------------------- #
# Output contract
# --------------------------------------------------------------------------- #

class _NonJsonConstant(Exception):
    pass


def _reject_constant(name: str):
    raise _NonJsonConstant(name)


def parse_five_way_response(text) -> list[dict]:
    """Strict JSON: {"results": [5 x {slot, score, why}]}, slots 1..5 once each,
    scores finite floats in [0, 1]. Any violation raises OutputRejected."""
    if not isinstance(text, str) or not text.strip():
        raise OutputRejected("response is empty or not a string")
    try:
        doc = json.loads(text.strip(), parse_constant=_reject_constant)
    except _NonJsonConstant as e:
        raise OutputRejected(f"non-JSON constant {str(e)!r} in response")
    except ValueError as e:
        raise OutputRejected(f"response is not one strict JSON object: {e}")
    if not isinstance(doc, dict):
        raise OutputRejected(f"top level must be a JSON object, got {type(doc).__name__}")
    if "choices" in doc:
        # Provider envelope (e.g. an OpenAI-style chat completion body): unwrap
        # the assistant message strictly. The raw envelope is what gets
        # preserved; the parse target is the message content.
        try:
            content = doc["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise OutputRejected(f"provider envelope has no assistant content: {e}")
        if not isinstance(content, str) or not content.strip():
            raise OutputRejected("provider envelope has empty assistant content")
        try:
            doc = json.loads(content.strip(), parse_constant=_reject_constant)
        except _NonJsonConstant as e:
            raise OutputRejected(f"non-JSON constant {str(e)!r} in response")
        except ValueError as e:
            raise OutputRejected(f"assistant content is not one strict JSON object: {e}")
        if not isinstance(doc, dict):
            raise OutputRejected(
                f"assistant content must be a JSON object, got {type(doc).__name__}")
    if set(doc) != RESPONSE_KEYS:
        raise OutputRejected(f"top-level keys must be exactly {{'results'}}, got {sorted(doc)}")
    results = doc["results"]
    if not isinstance(results, list):
        raise OutputRejected("'results' must be a list of five entries")
    if len(results) != SLOT_COUNT:
        raise OutputRejected(f"'results' must hold exactly {SLOT_COUNT} entries, "
                             f"got {len(results)}")
    entries: dict[int, dict] = {}
    for pos, entry in enumerate(results):
        if not isinstance(entry, dict):
            raise OutputRejected(f"entry {pos}: must be a JSON object")
        if set(entry) != ENTRY_KEYS:
            raise OutputRejected(f"entry {pos}: keys must be exactly "
                                 f"{sorted(ENTRY_KEYS)}, got {sorted(entry)}")
        slot = entry["slot"]
        if type(slot) is not int or not 1 <= slot <= SLOT_COUNT:
            raise OutputRejected(f"entry {pos}: slot must be an integer 1..{SLOT_COUNT}, "
                                 f"got {slot!r}")
        if slot in entries:
            raise OutputRejected(f"duplicate slot {slot}")
        score = entry["score"]
        if type(score) not in (int, float):
            raise OutputRejected(f"slot {slot}: score must be a JSON number, "
                                 f"got {score!r}")
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise OutputRejected(f"slot {slot}: score {score!r} outside [0, 1]")
        why = entry["why"]
        if not isinstance(why, str) or not why.strip():
            raise OutputRejected(f"slot {slot}: 'why' must be a non-empty string")
        entries[slot] = entry
    if sorted(entries) != list(range(1, SLOT_COUNT + 1)):
        raise OutputRejected(f"slots must cover 1..{SLOT_COUNT} exactly once, "
                             f"got {sorted(entries)}")
    return [entries[s] for s in range(1, SLOT_COUNT + 1)]


# --------------------------------------------------------------------------- #
# Accounting: ONE shared lock + exact Decimal ledger
# --------------------------------------------------------------------------- #

def acquire_lock(path, holder: str) -> Path:
    """Atomic O_EXCL create of the ONE shared accounting lock.

    Held BEFORE any ledger or runs/<run-id> state is read and through dispatch.
    Contention refuses before any call; this code never deletes a lock it did
    not acquire.
    """
    path = Path(path)
    payload = json.dumps({"holder": holder, "pid": os.getpid(),
                          "runner": "five-way-harness", "acquired_at": utcnow()},
                         indent=1) + "\n"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        try:
            existing = path.read_text(encoding="utf-8").strip()[:300]
        except OSError:
            existing = "<unreadable>"
        raise LockHeld(f"shared accounting lock is held: {path} ({existing}); "
                       "contention refuses before any call — a human must inspect "
                       "and remove it, this runner never deletes a foreign lock")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(payload)
    return path


def release_lock(path, holder: str) -> None:
    """Remove ONLY a lock whose payload names this holder and pid."""
    path = Path(path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return                                   # unreadable/not ours: never delete
    if doc.get("holder") == holder and doc.get("pid") == os.getpid():
        try:
            path.unlink()
        except OSError:
            pass


def classify_usage(usage) -> tuple[Decimal, int | None, int | None]:
    """Exact cost + optional token counts from provider usage.

    Unknown/malformed charge information raises UnknownCharge — the run stops;
    there is no retry selected by outcome.
    """
    if not isinstance(usage, dict):
        raise UnknownCharge(f"usage missing or not an object: {usage!r}")
    if "cost_usd" not in usage:
        raise UnknownCharge("usage.cost_usd missing — charge unknown, stopping")
    raw = usage["cost_usd"]
    try:
        if isinstance(raw, bool):
            raise InvalidOperation
        if isinstance(raw, float):
            cost = Decimal(str(raw))
        elif isinstance(raw, int):
            cost = Decimal(raw)
        elif isinstance(raw, str):
            cost = Decimal(raw.strip())
        else:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        raise UnknownCharge(f"usage.cost_usd is not an exact decimal: {raw!r}")
    if not cost.is_finite() or cost < 0:
        raise UnknownCharge(f"usage.cost_usd not a finite non-negative decimal: {raw!r}")
    tokens: list[int | None] = []
    for key in ("input_tokens", "output_tokens"):
        value = usage.get(key)
        if value is None:
            tokens.append(None)
        elif isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise UnknownCharge(f"usage.{key} must be a non-negative integer, "
                                f"got {value!r}")
        else:
            tokens.append(value)
    return cost, tokens[0], tokens[1]


class Ledger:
    """Exact-Decimal run ledger. The caller must hold the shared lock."""

    def __init__(self, path, max_usd: Decimal = MAX_USD):
        self.path = Path(path)
        self.max_usd = Decimal(max_usd)
        if self.path.is_file():
            try:
                doc = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError as e:
                raise HarnessError(f"corrupt ledger {self.path}: {e}")
            if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
                raise HarnessError(f"corrupt ledger {self.path}: bad shape")
            self.doc = doc
        else:
            self.doc = {"entries": [], "total_usd": "0",
                        "input_tokens": 0, "output_tokens": 0}

    @property
    def total(self) -> Decimal:
        return Decimal(self.doc["total_usd"])

    def check_budget(self) -> None:
        if self.total >= self.max_usd:
            raise BudgetExceeded(
                f"local USD guard: recorded cost {self.total} >= max {self.max_usd} "
                "— stopping before the next call (guard is enforced locally only)")

    def add_usage(self, usage, call: int) -> Decimal:
        cost, in_tok, out_tok = classify_usage(usage)
        entry = {"call": call, "at": utcnow(), "cost_usd": fmt_decimal(cost),
                 "input_tokens": in_tok, "output_tokens": out_tok}
        entries = self.doc["entries"] + [entry]
        total = sum((Decimal(e["cost_usd"]) for e in entries), Decimal("0"))
        in_sum = sum(e["input_tokens"] or 0 for e in entries)
        out_sum = sum(e["output_tokens"] or 0 for e in entries)
        new_doc = {"entries": entries, "total_usd": fmt_decimal(total),
                   "input_tokens": in_sum, "output_tokens": out_sum}
        write_json(self.path, new_doc)           # exact before visible
        self.doc = new_doc
        return cost


# --------------------------------------------------------------------------- #
# Runner (disabled by default; caller is injected — no network code here)
# --------------------------------------------------------------------------- #

def _attempt_path(run_dir: Path, call: int) -> Path:
    return run_dir / f"attempt-{call:04d}.json"


def _result_path(run_dir: Path, call: int) -> Path:
    return run_dir / f"result-{call:04d}.json"


def execute_schedule(path, run_id, caller, *, runs_dir=None, lock_path=None,
                     max_usd=None, call_subset=None) -> dict:
    """Dispatch calls of a frozen schedule through an injected adapter.

    `call_subset` (optional set of call numbers) limits which cells THIS
    invocation dispatches — used for transparent continuations after a
    failed draw. The schedule itself stays the frozen full document and all
    gates still verify in full; a subset never alters, renumbers or re-draws
    any cell.

    `caller(system_text, user_text)` must return
    {"raw_response": str, "usage": {"cost_usd": ..., "input_tokens": ...,
    "output_tokens": ...}}. There is exactly one attempt per call — a rejected
    score, an unknown charge, a budget stop or an adapter failure ends the run
    without retry. Raw responses are preserved verbatim under runs/<run-id>/.

    Static gates (run_id, schedule schema, source pins, message hashes) run
    BEFORE the shared lock; ledger and run state are touched only under it.
    """
    runs_dir = RUNS_DIR if runs_dir is None else Path(runs_dir)
    lock_path = LOCK_PATH if lock_path is None else Path(lock_path)
    max_usd = MAX_USD if max_usd is None else Decimal(max_usd)

    # ---- static gates: no writes, no network, no credentials ---------------
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise HarnessError(f"invalid run id {run_id!r}")
    doc = run_schedule_gates(path)

    # ---- ONE shared lock before any ledger/run-dir state -------------------
    holder = LOCK_HOLDER_PREFIX + run_id
    acquire_lock(lock_path, holder)
    try:
        run_dir = runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        ledger = Ledger(run_dir / "ledger.json", max_usd)
        messages = rebuild_messages(doc)
        completed = 0
        for call, (system_text, user_text) in zip(doc["calls"], messages):
            call_no = call["call"]
            if call_subset is not None and call_no not in call_subset:
                continue
            ledger.check_budget()
            try:
                res = caller(system_text, user_text)
            except Exception as e:               # adapter failure: stop, never retry
                write_json(_attempt_path(run_dir, call_no),
                           {"run_id": run_id, "call": call_no, "at": utcnow(),
                            "status": "error", "error": repr(e)})
                write_json(_result_path(run_dir, call_no),
                           {"call": call_no, "status": "stopped",
                            "reason": f"provider adapter failed: {e!r}"})
                raise StopRun(f"call {call_no}: provider adapter failed: {e!r}")
            if not isinstance(res, dict) or not isinstance(res.get("raw_response"), str):
                write_json(_attempt_path(run_dir, call_no),
                           {"run_id": run_id, "call": call_no, "at": utcnow(),
                            "status": "error", "adapter_result": repr(res)[:2000]})
                raise StopRun(f"call {call_no}: provider adapter returned a "
                              "malformed result (no raw_response string)")
            usage = res.get("usage")
            # Raw response preserved verbatim before any interpretation.
            write_json(_attempt_path(run_dir, call_no),
                       {"run_id": run_id, "call": call_no, "at": utcnow(),
                        "system_sha256": call["system_sha256"],
                        "user_sha256": call["user_sha256"],
                        "raw_response": res["raw_response"],
                        "usage": usage if isinstance(usage, dict) else repr(usage)})
            try:
                cost = ledger.add_usage(usage, call_no)
            except UnknownCharge as e:
                write_json(_result_path(run_dir, call_no),
                           {"call": call_no, "status": "stopped",
                            "reason": str(e)})
                raise UnknownCharge(f"call {call_no}: {e}")
            if ledger.total >= ledger.max_usd:
                write_json(_result_path(run_dir, call_no),
                           {"call": call_no, "status": "stopped", "cost_usd": fmt_decimal(cost),
                            "reason": f"local USD guard reached ({ledger.total} >= "
                                      f"{ledger.max_usd})"})
                raise BudgetExceeded(
                    f"local USD guard reached after call {call_no}: "
                    f"{ledger.total} >= {ledger.max_usd} (local-only guard)")
            try:
                parsed = parse_five_way_response(res["raw_response"])
            except OutputRejected as e:
                write_json(_result_path(run_dir, call_no),
                           {"call": call_no, "status": "rejected",
                            "cost_usd": fmt_decimal(cost), "reason": str(e)})
                raise OutputRejected(f"call {call_no}: {e}")
            write_json(_result_path(run_dir, call_no),
                       {"call": call_no, "status": "ok", "cost_usd": fmt_decimal(cost),
                        "parsed": parsed})
            completed += 1
        return {"run_id": run_id, "calls_completed": completed,
                "total_usd": fmt_decimal(ledger.total), "max_usd": str(max_usd)}
    finally:
        release_lock(lock_path, holder)


def load_provider(spec: str):
    """Resolve a `module:function` adapter (execute path only)."""
    if not isinstance(spec, str) or ":" not in spec:
        raise RunnerDisabled("--provider must look like 'package.module:function'")
    mod_name, _, attr = spec.partition(":")
    try:
        module = importlib.import_module(mod_name)
        func = getattr(module, attr)
    except (ImportError, AttributeError) as e:
        raise RunnerDisabled(f"cannot load provider adapter {spec!r}: {e}")
    if not callable(func):
        raise RunnerDisabled(f"provider adapter {spec!r} is not callable")
    return func


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_call_subset(spec: str) -> frozenset[int]:
    """'17-20' or '17,18,19,20' -> frozenset of positive call numbers."""
    out: set[int] = set()
    try:
        parts = str(spec).split(",")
    except Exception as e:
        raise HarnessError(f"invalid --calls spec: {e!r}")
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, _, hi = part.partition("-")
            try:
                lo_i, hi_i = int(lo.strip()), int(hi.strip())
            except ValueError:
                raise HarnessError(f"invalid --calls range {part!r}")
            lo_i = _require_int(lo_i, "calls range start", minimum=1)
            hi_i = _require_int(hi_i, "calls range end", minimum=1)
            if hi_i < lo_i:
                raise RunnerDisabled(f"invalid --calls range {part!r}")
            out.update(range(lo_i, hi_i + 1))
        else:
            try:
                n = int(part)
            except ValueError:
                raise HarnessError(f"invalid --calls entry {part!r}")
            out.add(_require_int(n, "calls entry", minimum=1))
    if not out:
        raise RunnerDisabled("--calls selected no cells")
    return frozenset(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="harness.py",
        description="Offline five-way comparison harness (no network, no credentials; "
                    "the runner is disabled by default)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("schedule-country", help="write frozen/schedule_country.json")
    p.add_argument("--n-calls", type=int, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--no-us-lock", action="store_true",
                   help="do not force any locked country into every call")
    p.add_argument("--locked", default="USA",
                   help="ISO3 forced into every call (default USA)")

    p = sub.add_parser("schedule-country-all",
                       help="write frozen/schedule_country_all.json (every "
                            "country exactly once, stratified panels)")
    p.add_argument("--seed", type=int, required=True)

    p = sub.add_parser("schedule-country-bag",
                       help="write frozen/schedule_country_bag.json "
                            "(grab-bag consistency schedule)")
    p.add_argument("--bag", nargs="+", required=True)
    p.add_argument("--repeats", type=int, required=True)
    p.add_argument("--seed", type=int, required=True)

    p = sub.add_parser("schedule-admin1",
                       help="write frozen/schedule_admin1_<ISO3>.json")
    p.add_argument("--iso3", required=True)
    p.add_argument("--n-calls", type=int, required=True)
    p.add_argument("--seed", type=int, required=True)

    p = sub.add_parser("verify", help="read-only: re-verify source pins and "
                                      "message hashes of a frozen schedule")
    p.add_argument("--schedule", required=True)

    p = sub.add_parser("run", help="dispatch a schedule (refuses without --execute)")
    p.add_argument("--schedule", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--execute", action="store_true",
                   help="actually dispatch; absent => refusal before any write")
    p.add_argument("--provider", default=None,
                   help="with --execute: adapter as package.module:function")
    p.add_argument("--calls", default=None,
                   help="with --execute: dispatch only these cells, e.g. "
                        "'17-20' or '17,18,19,20' (transparent continuation "
                        "after a failed draw; the frozen schedule is still "
                        "verified in full and no cell is renumbered)")

    args = parser.parse_args(argv)
    try:
        if args.command == "schedule-country":
            locked = None if args.no_us_lock else args.locked
            doc = make_country_schedule(args.n_calls, args.seed,
                                        locked_iso=locked)
            print(f"wrote {country_schedule_path(doc.get('locked_iso'))}: "
                  f"{doc['n_calls']} calls, seed {doc['seed']}, "
                  f"locked_iso={doc.get('locked_iso')}")
            return 0
        if args.command == "schedule-country-all":
            doc = make_country_schedule_covering(args.seed)
            print(f"wrote schedule_country_all.json: {doc['n_calls']} calls, "
                  f"{len(doc['diversity_blind_sha256'])} countries covered")
            return 0
        if args.command == "schedule-country-bag":
            doc = make_country_schedule_bag(args.bag, args.repeats, args.seed)
            print(f"wrote schedule_country_bag.json: {doc['n_calls']} calls, "
                  f"bag {doc['bag']}, repeats {doc['repeats']}")
            return 0
        if args.command == "schedule-admin1":
            doc = make_admin1_schedule(args.iso3, args.n_calls, args.seed)
            print(f"wrote {admin1_schedule_path(doc['iso3'], doc.get('parent_rating'))}: "
                  f"{doc['n_calls']} calls, seed {doc['seed']}, parent {doc['iso3']}")
            return 0
        if args.command == "verify":
            run_schedule_gates(args.schedule)
            print(f"ok: {args.schedule} — schema, source pins and message hashes "
                  "all verify (read-only run)")
            return 0
        if args.command == "run":
            if not args.execute:
                raise RunnerDisabled(
                    "refused: the runner is disabled by default. Without --execute "
                    "no schedule is read, nothing is written, no network or "
                    "credentials are touched.")
            if not args.provider:
                raise RunnerDisabled(
                    "refused: --execute requires an explicit adapter via "
                    "--provider package.module:function (this harness ships no "
                    "network or credential code)")
            caller = load_provider(args.provider)
            subset = parse_call_subset(args.calls) if args.calls else None
            summary = execute_schedule(args.schedule, args.run_id, caller,
                                       call_subset=subset)
            print(f"run {summary['run_id']}: {summary['calls_completed']} calls, "
                  f"exact cost {summary['total_usd']} USD "
                  f"(guard {summary['max_usd']})")
            return 0
        raise RunnerDisabled(f"unknown command {args.command!r}")
    except RunnerDisabled as e:
        print(str(e), file=sys.stderr)
        return 2
    except HarnessError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())