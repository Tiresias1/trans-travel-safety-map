#!/usr/bin/env python3
"""Cascade stage 1: regenerate flagged records via the consolidated prompt.

Reads analysis/dossier_quality_sweep.json; for each THIN / STATS_MINUTIAE /
POSTURE_EXCLUDED record, regenerates summary + blind mirrors with the
consolidated prompt in tools/consolidate_record.py (PARENT-SCOPE, SIBLING
PARITY, STATUS ACCURACY rules), called through provider_models.call_v4
("mimo") -- credential adapter-only; the consolidate module is imported only
for its SYSTEM / build_user / validators. One attempt per record, no
retries; failures are recorded as gaps and skipped.

Gate per record: consolidate valid_summary + validate_output, then blind
leak gate (harness.find_identity_leaks on the rendered blind fields +
regex failsafe for the record/parent name and ISO code in blind text).
CASCADE-3 (2026-12-18, machinery-only checkpoint): CASCADE3=1 (with or
without `adm1`) targets exactly the CASCADE-2 remainders -- the
rejected/gap_no_json rec_ids in the CASCADE-2 results.jsonl files -- in
its own run dir + manifest, under the set-R identity gate, with:
rejected attempts persisted (generated fields + failing stage/problems),
one leak-repair reblind remediation pass for gate-only failures
(leak_repair_reblind.rewrite_field, one attempt per leaking blind field),
and the raised CASCADE_MAX_TOKENS generation call. Prompt/output fixes
live in tools/consolidate_record.py rule 4b.
CASCADE-4 (2026-12-19): scope = the justified retry subset of the
CASCADE-3 remainders only (cascade4-remainder-diagnosis.md): records
whose CASCADE-3 attempt was gap_no_json (stochastic parse failure;
category (a)) or stage2_length_collapse (now with the general numeric
length target in build_user; category (b)). True-leak gate failures
and stage-1 prose-validator failures are NOT retried. CASCADE4 takes
precedence over CASCADE3/CASCADE2; own run dir + manifest; the raised
24,000-token call and the one-attempt leak-repair lane are inherited.
CASCADE-6 (2026-12-25): downstream regeneration after off-topic
pruning + intake restoration. Scope = an explicit forced-inclusion
key list (research/cascade6-forced-inclusion.json, {kind, rec_id,
name, reasons}); CASCADE6=1 takes precedence over CASCADE5..2; own
run dir + manifest (dossier-quality-cascade[-adm1]-cascade6-20261225).
Unlike CASCADE2..5, CASCADE-6 ALSO re-derives blindSourceSummaries
from the record's CURRENT (post-screen) sources before writing -- the
cascade never wrote that field (consolidate_record derives it, but
its --apply merge drops it), so pruned/intake records kept stale
blind mirrors. Derivation mirrors consolidate_record's claim screen
(DEAD_SOURCE + source-relevance quarantine) and substitution prompt,
through the same provider lane (PM.call_v4_cascade, cost-accounted);
the extended blind gate then covers blindSourceSummaries (a
composite leaking field for leak_repair_reblind) and check_blind's
banned-vocab scan. Write is atomic with the 8 text fields + derived
blindSourceSummaries (displaySummary dropped).
CASCADE-7 (2026-12-26): the CASCADE-6 forced-inclusion lane generalized
(parameterized suffix/file/date/manifests; no hard-coded unit lists).
CASCADE7=1 takes precedence; reads research/cascade7-forced-inclusion.json,
own run dir + manifests (dossier-quality-cascade[-adm1]-cascade7-20261226).
Same gates/repair as CASCADE-6, plus the general unverifiable-source
quarantine in blind derivation (consolidate_record.relevant_claims +
_blind_source_claims here): keep=null AND on_topic=null sources stay in
visible sources[] but never derive blindSourceSummaries.
CASCADE-8 (2026-12-28): chronology grounding. Same generalized
forced-inclusion lane (CASCADE8=1 reads
research/cascade8-forced-inclusion.json; own run dir + manifests,
suffix cascade8-20261228) plus: the deterministic date-grounding gate
(consolidate_record.chronology_grounding_problems, wired into
pre_gate_problems as stage1_chronology), a bounded <=2-attempt
GROUNDING CORRECTION regeneration retry (stage1_chronology or a
high-confidence semantic-audit violation), and the cheap-model
chronology_audit_violations safety net (blocking only when a violation
quotes the conflicting source verbatim; low-confidence entries are
logged on the manifest entry and never block).

On pass, writes ONLY the eight text fields (+ drops displaySummary) to
data/countries.json or data/admin1.json under the shared .apply.lock,
read-modify-write; scores/bands/sources untouched. Resume-safe via
runs/dossier-quality-cascade-20261127/results.jsonl.

Manifest: research/dossier-quality-manifest.json (before/after char counts,
verdict, changes, regen cost/status).
"""
from __future__ import annotations

import fcntl
import html
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]  # /home/meme/kóði/kort
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
from cascade9_run_date import require_run_date  # noqa: E402
import harness as H  # noqa: E402
import provider_models as PM  # noqa: E402
import consolidate_record as CR  # noqa: E402  (prompt + validators only)
try:  # source-relevance gate (tools/source_relevance.py)
    import source_relevance as _SR  # noqa: E402
except Exception:  # never crash the cascade over the screen
    _SR = None

# ADM1 mode: `python3 dossier_quality_cascade.py adm1` regenerates flagged
# admin1 records from the ADM1 sweep aggregate into data/admin1.json,
# with its own run dir + manifest (country cascade untouched).
# argv[1] may be "adm1" (full) or "adm1:<rec_id>" (single record).
_ADM1 = len(sys.argv) > 1 and (sys.argv[1] == "adm1" or sys.argv[1].startswith("adm1:"))
ADM1 = _ADM1
# CASCADE-2 (2026-12-14): second pass over cascade-uncovered units only
# (status != "written" in the base manifest), under the fixed identity
# gate, with its own run dir + manifest so the adopted first-pass
# records are never overwritten. CASCADE2_MAX_USD (default 10) caps
# this pass's spend; on cap the pass stops and the remainder stays
# uncovered by name.
CASCADE2 = os.environ.get("CASCADE2") == "1"
CASCADE2_MAX_USD = Decimal(os.environ.get("CASCADE2_MAX_USD", "10"))
# CASCADE-3 (2026-12-18): scope = CASCADE-2 remainders (status
# rejected/gap_no_json in the CASCADE-2 results), own run dir + manifest.
# CASCADE3 takes precedence when both are set. CASCADE3_MAX_USD (default
# 10) caps spend the same way CASCADE2_MAX_USD caps CASCADE-2.
CASCADE3 = os.environ.get("CASCADE3") == "1"
CASCADE3_MAX_USD = Decimal(os.environ.get("CASCADE3_MAX_USD", "10"))
# CASCADE-4 (2026-12-19): scope = justified retry subset of the
# CASCADE-3 remainders (gap_no_json + length-collapse), derived at
# runtime from the CASCADE-3 results (no hard-coded unit lists).
# CASCADE4 takes precedence over CASCADE3/CASCADE2. CASCADE4_MAX_USD
# (default 10) caps spend the same way.
CASCADE4 = os.environ.get("CASCADE4") == "1"
CASCADE4_MAX_USD = Decimal(os.environ.get("CASCADE4_MAX_USD", "10"))
CASCADE3_RUN_ID = ("dossier-quality-cascade-adm1-cascade3-20261130" if _ADM1
                   else "dossier-quality-cascade-cascade3-20261130")
CASCADE3_RESULTS = HERE / "runs" / CASCADE3_RUN_ID / "results.jsonl"
CASCADE2_RUN_ID = ("dossier-quality-cascade-adm1-cascade2-20261130" if _ADM1
                   else "dossier-quality-cascade-cascade2-20261130")
CASCADE2_RESULTS = HERE / "runs" / CASCADE2_RUN_ID / "results.jsonl"
# Blind fields persisted on rejected attempts + eligible for leak repair.
BLIND_FIELDS = ("blindSummary", "blindTangential", "blindLocalsOnly",
                "blindOutOfScope")
# CASCADE-5 (2026-12-20): scope = latest-non-written records in classes
# CASCADE-5 machinery changed (see cascade5_scope derivation below).
# CASCADE5 takes precedence over CASCADE4/CASCADE3/CASCADE2. own run
# dir/manifest; inherited 24k call + repair lanes. CASCADE5_MAX_USD
# (default 10) caps spend the same way.
CASCADE5 = os.environ.get("CASCADE5") == "1"
CASCADE5_MAX_USD = Decimal(os.environ.get("CASCADE5_MAX_USD", "10"))
# CASCADE-6 (2026-12-25): forced-inclusion downstream regeneration.
# CASCADE6 takes precedence over CASCADE5/CASCADE4/CASCADE3/CASCADE2;
# scope is read from research/cascade6-forced-inclusion.json at runtime
# (no hard-coded unit lists in code). Own run dir/manifest; inherits
# the 24k cascade call, the stage1/1.5/length/blind gate chain and the
# one-attempt leak-repair lane, and additionally re-derives
# blindSourceSummaries from current sources (see derive_blind_source_summaries).
CASCADE6 = os.environ.get("CASCADE6") == "1"
CASCADE6_MAX_USD = Decimal(os.environ.get("CASCADE6_MAX_USD", "10"))
CASCADE6_FORCED = HERE / "research" / "cascade6-forced-inclusion.json"
# CASCADE-7 (2026-12-26): generalized forced-inclusion lane (same
# machinery as CASCADE-6: 24k call, blindSourceSummaries re-derivation
# with the unverifiable-source quarantine, check_blind+blind_gate+
# source-relevance gates, one-attempt leak repair). CASCADE7 takes
# precedence over CASCADE6..2; scope is read from
# research/cascade7-forced-inclusion.json at runtime (no hard-coded
# unit lists). Own run dir + manifests
# (dossier-quality-cascade[-adm1]-cascade7-20261226 /
# dossier-quality-manifest[-adm1]-cascade7.json). The forced-lane
# machinery below is parameterized by FORCED_SUFFIX / FORCED /
# FORCED_MAX_USD; CASCADE-6 keeps its legacy names and behavior.
CASCADE7 = os.environ.get("CASCADE7") == "1"
CASCADE7_MAX_USD = Decimal(os.environ.get(
    "CASCADE7_MAX_USD", os.environ.get("CASCADE6_MAX_USD", "10")))
CASCADE7_FORCED = HERE / "research" / "cascade7-forced-inclusion.json"
# CASCADE-8 (2026-12-28): chronology-grounding lane (forced-inclusion
# machinery of CASCADE-6/7 + the deterministic date gate, the bounded
# GROUNDING CORRECTION retry and the semantic chronology audit net).
# CASCADE8 takes precedence over CASCADE7..2; scope is read from
# research/cascade8-forced-inclusion.json at runtime.
CASCADE8 = os.environ.get("CASCADE8") == "1"
CASCADE8_MAX_USD = Decimal(os.environ.get(
    "CASCADE8_MAX_USD",
    os.environ.get("CASCADE7_MAX_USD", os.environ.get("CASCADE6_MAX_USD", "10"))))
CASCADE8_FORCED = HERE / "research" / "cascade8-forced-inclusion.json"
# CASCADE-9 (fail-closed semantic chronology audit lane): same generalized
# forced-lane machinery as CASCADE-8 (deterministic chronology gate +
# bounded grounding retry + semantic audit), with the audit/retry fail-open
# defects fixed: a blocking audit violation whose grounding retry fails
# (transport / unknown charge / no-JSON) can never write the pre-retry
# output, retry output is re-audited within the same attempt budget, a
# required audit that is malformed/transport/unknown-charge after one
# bounded retry is non-clean and never writes, the audit uses the bounded
# call_chronology_audit adapter (not the 24k generation lane), and ADM1
# audit verification includes chronology_parent_context(parent). CASCADE9
# takes precedence over CASCADE8..2; scope is read from
# research/cascade9-forced-inclusion.json at runtime (no hard-coded unit
# lists; Missouri appears only as a test/control fixture, never here).
# Own run dir/manifests/date; CASCADE-8 artifacts are untouched. The
# forced list itself is populated by a later adjudication stage -- this
# stage only defines the lane constants.
CASCADE9 = os.environ.get("CASCADE9") == "1"
CASCADE9_MAX_USD = Decimal(os.environ.get(
    "CASCADE9_MAX_USD",
    os.environ.get("CASCADE8_MAX_USD",
                   os.environ.get("CASCADE7_MAX_USD",
                                  os.environ.get("CASCADE6_MAX_USD", "10")))))
CASCADE9_FORCED = HERE / "research" / "cascade9-forced-inclusion.json"
# Active forced-inclusion lane (None when none of CASCADE6..9 is set).
# FORCED mirrors the CASCADE6 name for the lane.
FORCED_SUFFIX = ("cascade9" if CASCADE9 else
                 "cascade8" if CASCADE8 else
                 "cascade7" if CASCADE7 else
                 "cascade6" if CASCADE6 else None)
FORCED = (CASCADE9_FORCED if CASCADE9 else
          CASCADE8_FORCED if CASCADE8 else
          CASCADE7_FORCED if CASCADE7 else CASCADE6_FORCED)
FORCED_MAX_USD = (CASCADE9_MAX_USD if CASCADE9 else
                  CASCADE8_MAX_USD if CASCADE8 else
                  CASCADE7_MAX_USD if CASCADE7 else CASCADE6_MAX_USD)
# CASCADE-9 is the audit-required lane: a non-ok audit status (malformed /
# transport / unknown charge, after the bounded audit retry) blocks the
# write. Earlier forced lanes keep their historical advisory behaviour.
AUDIT_REQUIRED = CASCADE9
# Legacy CASCADE6_* aliases keep referring to the CASCADE-6 lane even
# under CASCADE7 (tests/imports), so they are NOT rebound to FORCED.
CASCADE6_FORCED = CASCADE6_FORCED
CASCADE4_RUN_ID = ("dossier-quality-cascade-adm1-cascade4-20261130" if _ADM1
                   else "dossier-quality-cascade-cascade4-20261130")
CASCADE4_RESULTS = HERE / "runs" / CASCADE4_RUN_ID / "results.jsonl"
# CASCADE-5 scope sources, latest-attempt-wins across generations.
CASCADE5_ADM1_CASCADE3 = HERE / "runs" / "dossier-quality-cascade-adm1-cascade3-20261130" / "results.jsonl"
CASCADE5_ADM1_CASCADE4 = HERE / "runs" / "dossier-quality-cascade-adm1-cascade4-20261130" / "results.jsonl"
CASCADE5_COUNTRY_CASCADE3 = HERE / "runs" / "dossier-quality-cascade-cascade3-20261130" / "results.jsonl"
# Stage-1 problem substrings that mark a CASCADE-5-eligible prose class.
_CASCADE5_PROBLEM_CLASSES = (
    ("blind vocabulary in visible text", "VIS_ANON"),
    ("claims the national framework does not govern", "NATIONAL_DISPLACED"),
    ("edit-narrative/pipeline jargon", "META_NARRATIVE"),
    ("claims the harm ended", "HISTORICAL_OVERREACH"),
)
_CASCADE5_BLIND_STAGES = ("blind_gate", "blind_gate_repair_failed",
                          "blind_gate_post_repair")
_RUN_DATES = {"cascade6": "20261225", "cascade7": "20261226",
              "cascade8": "20261228"}
def _run_id(suffix):
    _date = require_run_date() if suffix == "cascade9" else _RUN_DATES.get(suffix, "20261130")
    return (f"dossier-quality-cascade-adm1-{suffix}-{_date}" if _ADM1
            else f"dossier-quality-cascade-{suffix}-{_date}")
RUN_ID = (_run_id("cascade9") if CASCADE9 else
          _run_id("cascade8") if CASCADE8 else
          _run_id("cascade7") if CASCADE7 else
          _run_id("cascade6") if CASCADE6 else
          _run_id("cascade5") if CASCADE5 else
          _run_id("cascade4") if CASCADE4 else
          _run_id("cascade3") if CASCADE3 else
          _run_id("cascade2") if CASCADE2 else
          ("dossier-quality-cascade-adm1-20261130" if _ADM1
           else "dossier-quality-cascade-20261130"))
RUN_DIR = HERE / "runs" / RUN_ID
RESULTS = RUN_DIR / "results.jsonl"
LOCK = RUN_DIR / "writer.lock"
SWEEP_AGG = HERE / "analysis" / (
    "dossier_quality_sweep_adm1.json" if _ADM1
    else "dossier_quality_sweep.json")
def _manifest_name(suffix):
    return (f"dossier-quality-manifest-adm1-{suffix}.json" if _ADM1
            else f"dossier-quality-manifest-{suffix}.json")
MANIFEST = HERE / "research" / (
    _manifest_name("cascade9") if CASCADE9 else
    _manifest_name("cascade8") if CASCADE8 else
    _manifest_name("cascade7") if CASCADE7 else
    _manifest_name("cascade6") if CASCADE6 else
    _manifest_name("cascade5") if CASCADE5 else
    _manifest_name("cascade4") if CASCADE4 else
    _manifest_name("cascade3") if CASCADE3 else
    _manifest_name("cascade2") if CASCADE2 else
    ("dossier-quality-manifest-adm1.json" if _ADM1
     else "dossier-quality-manifest.json"))
BASE_MANIFEST = HERE / "research" / (
    "dossier-quality-manifest-adm1.json" if _ADM1
    else "dossier-quality-manifest.json")
FIELDS = ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes",
          "blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope")
VISIBLE_FIELDS = ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes")
FLAGGED = ("THIN", "STATS_MINUTIAE", "POSTURE_EXCLUDED")
# CASCADE-5 string-aware JSON extraction candidates for the incomplete/
# noisy classes (see parse_generation_json below).
_REQUIRED_FIELDS = FIELDS


def load_stable(path):
    import time as _t
    last = None
    for _ in range(30):
        try:
            m1 = path.stat().st_mtime
            doc = json.loads(path.read_text(encoding="utf-8"))
            if m1 == path.stat().st_mtime:
                return doc
            last = "mtime changed"
        except Exception as e:
            last = e
        _t.sleep(2)
    raise RuntimeError(f"unstable {path}: {last}")


def blind_gate(out, kind, rec, countries, admin1):
    problems = []
    name = str(rec.get("name") or "")
    iso = str(rec.get("iso3") or "")
    if kind == "country":
        parent_name, siblings = name, []
    else:
        parent_name = str((countries.get(iso) or {}).get("name") or "")
        siblings = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
    # Field->text map: CASCADE-6 also gates the derived
    # blindSourceSummaries (joined for the scan; per-item state-leak /
    # banned-vocab specifics are enforced by check_blind downstream).
    _texts = {kf: str(out.get(kf) or "")
              for kf in ("blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope")}
    _bss = out.get("blindSourceSummaries")
    if isinstance(_bss, list):
        _texts["blindSourceSummaries"] = "\n".join(str(x) for x in _bss)
    for kf, t in _texts.items():
        if not t:
            continue
        leaks = H.find_identity_leaks(t, name, parent_name, iso, siblings)
        if leaks:
            problems.append(f"{kf}: identity leaks {leaks}")
        # regex failsafe: real names / iso code must not appear in blind text.
        # Word-boundary matched like harness.find_identity_leaks (bare
        # substring + case-insensitive match false-flags THA inside
        # "that"/Thai, TUR inside "culture"/"Turkey", ROU inside
        # "through"/"route"; bare lowercase "tha/tur/rou" prose words
        # are not code leaks). ISO matched case-sensitively (exact
        # uppercase word) as in the harness gate; names case-insensitively.
        for token in {name, parent_name, iso}:
            if not token:
                continue
            flags = 0 if token == iso else re.I
            if re.search(rf"\b{re.escape(token)}\b", t, flags=flags):
                problems.append(f"{kf}: regex leak-gate hit {token!r}")
    return problems


def pre_gate_problems(out, rec, parent_summ=""):
    """Stages 1-2 of the cascade validator chain (valid_summary +
    validate_output + the CASCADE-8 chronology-grounding gate, then the
    summary-length-collapse guard), returned tagged with the failing
    stage. Empty list means the attempt is cleared for the blind gate
    (stage 3). `parent_summ` is the parent context text (prose + parent
    source inventory, see CR.chronology_parent_context) for ADM1 records."""
    problems = []
    for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
        if k in out and not CR.valid_summary(out[k]):
            problems.append(f"stage1_valid_summary:{k} invalid")
    CR.validate_output(out, problems)
    problems = [("stage1_validate_output:" + p if not p.startswith("stage1_")
                 else p) for p in problems]
    # CASCADE-8 deterministic chronology-grounding gate (general): flags
    # only unsupported full day-month-year dates in visible+blind fields;
    # years are advisory-only and never block here.
    problems += CR.chronology_grounding_problems(out, rec, parent_summ)
    if problems:
        return problems
    # Source-relevance gate (stage 1.5): a record still carrying a
    # zero-vocabulary-hit source with no authoritative on_topic=true
    # verdict (data/link_review/; keep=true OR context_only on_topic=true)
    # must not regenerate around it. Records whose sources are on-topic
    # (or have vocabulary hits) pass.
    if _SR is not None:
        rel = [f"stage1_source_relevance:{p}"
               for p in _SR.source_relevance_problems(rec)]
        if rel:
            return rel
    old_len = len(str(rec.get("summary") or ""))
    new_len = len(str(out.get("summary") or ""))
    if old_len >= 500 and new_len < 0.5 * old_len:
        return [f"stage2_length_collapse:summary length collapse "
                f"{new_len} < 0.5*{old_len}"]
    return []


def _load_check_blind():
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("cb_gate", ROOT / "tools" / "check_blind.py")
    _mod = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_mod)
    return _mod


def _banned_hits_in_text(text):
    """Surface forms check_blind BANNED-vocab would flag in one blind
    text (BANNED regex + bare-'state' leak), [] when clean. Mirrors
    tools/check_blind.check's per-field scan without its printing."""
    if not isinstance(text, str) or not text:
        return []
    cb = _load_check_blind()
    hits = {m.group(0) for m in cb.BANNED.finditer(text)}
    if cb._state_leak(text):
        hits.add("state")
    return sorted(hits, key=str.lower)


def check_blind_problems(out, kind, rec_id):
    """check_blind BANNED-vocab failures over the blind surface
    (blind fields + blindSourceSummaries), as problem strings.
    Empty list = clean. This gate is NEVER weakened: a record with
    any entry here must not be written."""
    import contextlib, io as _io
    cb = _load_check_blind()
    rec_d = {k: out.get(k) for k in (
        "summary", "tangentialFactors", "localsOnly", "outOfScopeNotes",
        "blindSummary", "blindTangential", "blindLocalsOnly",
        "blindOutOfScope", "blindSourceSummaries")}
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        ok = cb.check(rec_d, f"{kind}:{rec_id}")
    if ok:
        return []
    banned = [ln.strip() for ln in buf.getvalue().splitlines()
              if "BANNED" in ln]
    return [f"{ln} (check_blind)" for ln in banned] or [
        f"check_blind: banned-vocab hit"]


def _leaking_fields(out, kind, rec, countries, admin1):
    """Blind fields carrying identity leaks / regex failsafe hits OR
    check_blind banned-vocab hits. Returns {field: [problem strings]}.
    (CASCADE-6 root-cause fix: check_blind failures previously routed
    to leak repair keyed only on blind_gate identity leaks, yielding
    leaking_fields=[] no-ops and writes that still failed check_blind.)"""
    leaking = {}
    for p in blind_gate(out, kind, rec, countries, admin1):
        # leaks_repair_reblind rewrites ONE field; blindSourceSummaries
        # is a list field it handles natively (strict list-shape check).
        field = p.split(":", 1)[0]
        leaking.setdefault(field, []).append(p)
    for p in check_blind_problems(out, kind, rec.get("rec_id") or rec.get("name") or "?"):
        field = p.split(":", 1)[0]
        leaking.setdefault(field, []).append(p)
    return leaking


def gate_only_leak_repair(out, kind, rec, countries, admin1, add_cost):
    """One leak-repair remediation pass for a gate-only failure.

    Routes ONLY the leaking blind fields through the existing lane
    (leak_repair_reblind.rewrite_field: tolerant JSON parse, at most one
    bounded parse/missing-empty retry, at most one post-rewrite
    identity-leak feedback retry, length-sanity checked there; all
    attempts cost-accounted). `add_cost(Decimal)` accounts
    any returned usage cost (same pattern as the leak-repair lanes).
    Returns (new_out, repair_info) on a fully successful field rewrite,
    else (None, repair_info); the caller re-runs the FULL validator
    chain + gate on new_out and writes only if everything passes.
    Identifiers passed to the rewriter are the leaked surface forms
    (find_identity_leaks hits + focal/parent/ISO tokens), so the
    rewriting model is told exactly what to remove -- no prose is
    edited by hand here."""
    import leak_repair_reblind as LR  # noqa: E402 (same-dir lane module)
    leaking = _leaking_fields(out, kind, rec, countries, admin1)
    info = {"leaking_fields": sorted(leaking)}
    new_out = dict(out)
    for field in sorted(leaking):
        value = out.get(field)
        if field == "blindSourceSummaries":
            if not isinstance(value, list) or not value:
                info[field] = "missing/empty blind field; cannot repair"
                return None, info
        elif not isinstance(value, str) or not value.strip():
            info[field] = "missing/empty blind field; cannot repair"
            return None, info
        name = str(rec.get("name") or "")
        iso = str(rec.get("iso3") or "")
        if kind == "country":
            parent_name, siblings = name, []
        else:
            parent_name = str((countries.get(iso) or {}).get("name") or "")
            siblings = [str(r.get("name"))
                        for r in admin1.values() if r.get("iso3") == iso]
        _texts = value if isinstance(value, list) else [value]
        identifiers = []
        for _t in _texts:
            for _h in H.find_identity_leaks(str(_t), name, parent_name, iso,
                                            siblings):
                if _h not in identifiers:
                    identifiers.append(_h)
            for _h in _banned_hits_in_text(str(_t)):
                if _h not in identifiers:
                    identifiers.append(_h)
        for token in (name, parent_name, iso):
            _joined = "\n".join(str(_t) for _t in _texts)
            if token and re.search(rf"\b{re.escape(token)}\b", _joined,
                                   0 if token == iso else re.I):
                if token not in identifiers:
                    identifiers.append(token)
        def _still_leaking(text, _n=name, _p=parent_name, _i=iso, _s=siblings):
            hits = list(H.find_identity_leaks(text, _n, _p, _i, _s))
            for _h in _banned_hits_in_text(text):
                if _h not in hits:
                    hits.append(_h)
            # focal/parent names as bare regex hits (find_identity_leaks
            # terms may miss inflections the blind_gate regex catches)
            for _tok in (_n, _p):
                if _tok and re.search(rf"\b{re.escape(_tok)}\b", text, re.I):
                    _m = re.search(rf"\b{re.escape(_tok)}\b", text, re.I)
                    if _m.group(0) not in hits:
                        hits.append(_m.group(0))
            return hits
        r = LR.rewrite_field(field, value, identifiers,
                             identity_check=_still_leaking)
        if r.get("usage", {}).get("cost_usd"):
            add_cost(Decimal(str(r["usage"]["cost_usd"])))
        info[field] = {"status": r.get("status"),
                       "reason": r.get("reason"),
                       "identifiers": identifiers,
                       "usage": r.get("usage") or {}}
        if r.get("status") != "ok":
            return None, info
        new_out[field] = r["rewritten"][field]
    return new_out, info


def _blind_source_claims(rec):
    """Source-claim inventory for blindSourceSummaries derivation: the
    record's CURRENT sources, screened exactly like
    consolidate_record's derivation loop (DEAD_SOURCE drop +
    source-relevance quarantine for zero-hit sources with no
    on_topic=true verdict + unverifiable-source quarantine). Returns claim strings '[i] summary[:400]'
    in source order (i = index in the FULL sources list, matching
    consolidate_record's enumeration), capped at 400 chars per claim."""
    claims = []
    sources = rec.get("sources") or []
    keep_urls = set()
    unverifiable_urls = set()
    if _SR is not None:
        try:
            _verdicts = _SR.load_link_review_verdicts()
            keep_urls = _SR.keep_verdict_urls(_verdicts)
            unverifiable_urls = _SR.unverifiable_verdict_urls(_verdicts)
        except Exception:
            keep_urls = set()
            unverifiable_urls = set()
    for i, s in enumerate(sources):
        if not isinstance(s, dict) or not (s.get("summary") or s.get("title")):
            continue
        if CR.DEAD_SOURCE.search(str(s.get("summary") or s.get("title"))):
            continue
        # CASCADE-7: unverifiable sources (summary never verified
        # against the page) are quarantined from blind derivation;
        # they stay in the visible sources[] list.
        if _SR is not None and _SR.source_url(s) in unverifiable_urls:
            continue
        if _SR is not None and _SR.zero_hit_no_keep(s, keep_urls):
            continue
        claims.append(f"[{i}] {str(s.get('summary') or s.get('title'))[:400]}")
    return claims


_BLIND_SOURCE_SYSTEM = "You derive anonymised blind mirrors of source-claim summaries."
_BLIND_SOURCE_SUBSTITUTION = """Apply this fixed vocabulary to each claim summary below.
SUBSTITUTION TABLE for blind text:
- "territory"/"territories"/"dependency"/"island(s)"/"atoll"/"archipelago" -> "state/province(s)"
  (an INDEPENDENT COUNTRY self-refers as "the country");
- bare "states" meaning sub-divisions of the parent nation -> "state/provinces";
- "federal"/"federally" -> "national"/"nationally";
- "overseas"/"crown" (adjective)/"colonial" -> "historic-era" or anonymised;
- "kingdom"/"republic"/"commonwealth"/"empire" -> "the state" phrasing or "the country";
- oceans/seas/continents/regions ("Pacific","Atlantic","Caribbean","Europe","European",
  "Asia","African","Mediterranean","Balkans","Scandinavia","Latin America","the West",
  "northern/southern/eastern/western <region>") -> "the region"/"a neighbouring
  jurisdiction"/"the subregion";
- agency proper nouns: "Department of Justice"/"DOJ"/"attorney general" -> "the national
  justice department"; "SWS25" -> "an internal marking"; "Executive Order <n>" -> "an
  executive order"; FBI/TSA/CBP/ICE/BOP -> "a national law-enforcement agency" etc.;
- named comparison countries -> "a neighbouring jurisdiction";
- population figures ("11,000 people") -> "a small population"; mottos -> drop the clause.
Keep every fact, date, number, penalty. Same order, same count."""


def derive_blind_source_summaries(rec, add_cost):
    """Re-derive blindSourceSummaries from the record's CURRENT sources
    (CASCADE-6). Mirrors consolidate_record's derivation: batched (8
    claims/call) through the cascade provider lane (PM.call_v4_cascade,
    24k), strict same-count acceptance, every call cost-accounted via
    add_cost(Decimal). Returns (list_or_None, info); None means the
    record must NOT be written (stale mirrors are never shipped)."""
    claims = _blind_source_claims(rec)
    info = {"claims": len(claims)}
    if not claims:
        info["status"] = "no_screened_claims"
        return None, info
    merged = []
    for i in range(0, len(claims), 8):
        batch = claims[i:i + 8]
        # Bounded per-batch retry (general fix, 2026-12-26): a batch whose
        # reply parses with a wrong count/shape gets ONE retry with an
        # explicit expected-count reminder (both calls cost-accounted via
        # the same add_cost, at the moment each returns, before any
        # parsing can lose spend). Transport/unknown-charge still fail
        # immediately. Acceptance is unchanged (strict same-count).
        accepted = None
        for attempt in (1, 2):
            user = (f"{_BLIND_SOURCE_SUBSTITUTION}\n\nCLAIMS:\n"
                    + "\n".join(batch)
                    + '\n\nReturn ONLY JSON: {"claims": ["blind text for claim 0", ...]}'
                    + f" — exactly {len(batch)} claim(s), same length as the input list, in the same order.")
            if attempt == 2:
                user += (f" Your previous reply did not contain exactly {len(batch)} "
                         "non-empty claim strings. Return exactly that many.")
            try:
                res = PM.call_v4_cascade("mimo", _BLIND_SOURCE_SYSTEM, user)
            except Exception as ex:
                info["status"] = f"transport_failure:{type(ex).__name__}"
                info["reason"] = str(ex)[:300]
                return None, info
            usage = res.get("usage") or {}
            if usage.get("cost_usd") is None:
                info["status"] = "unknown_charge"
                return None, info
            add_cost(Decimal(str(usage["cost_usd"])))
            try:
                raw = json.loads(res["raw_response"])
                content = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                m = re.search(r"\{.*\}", content, re.S)
                parsed = json.loads(m.group(0)) if m else None
            except Exception:
                parsed = None
            nl = parsed.get("claims") if isinstance(parsed, dict) else None
            if (isinstance(nl, list) and len(nl) == len(batch)
                    and all(isinstance(x, str) and x.strip() for x in nl)):
                accepted = [str(x) for x in nl]
                break
            info["count_mismatch_attempts"] = info.get("count_mismatch_attempts", 0) + 1
        if accepted is None:
            info["status"] = "count_mismatch"
            info["batch"] = i // 8
            return None, info
        merged += accepted
    if len(merged) != len(claims):
        info["status"] = "count_mismatch"
        return None, info
    info["status"] = "ok"
    return merged, info


# ---- CASCADE-8/9 semantic chronology audit (cheap model, paid only when invoked) ----
# The deterministic gate (consolidate_record.chronology_grounding_problems)
# cannot see subject linkage or report-date semantics (the Missouri ordering/
# attribution class). This cheap-model audit is the safety net: it reads the
# visible prose against the numbered retained source inventory (record kept
# sources plus, for ADM1, the parent context the deterministic gate
# accepts -- chronology_parent_context(parent)) and returns JSON
# violations with verbatim quotes.
#
# CASCADE-9 precision refinement (early adjudication of the first audited
# records): blocking is reserved for kinds that imply a factual error
# (AUDIT_BLOCKING_KINDS) and still requires BOTH quotes verbatim. Dateline-
# class kinds (AUDIT_ADVISORY_KINDS) are precision/provenance concerns: over
# half of dateline-only date reuses in the dossier corpus are legitimate
# report-date attributions ("as of <date> in <outlet>", "reported on <date>",
# "last updated <date>"), so they are kept VISIBLE in the audit output as
# advisory entries for later evidence adjudication but never block. The
# prompt states the report-attribution and structured-"published" exceptions
# explicitly, caps the reply (most material first), and bounds evidence excerpts
# and the final JSON to reduce truncation. The adapter uses minimal reasoning
# because reasoning tokens share the output ceiling (provider_models.py).
# Paid calls happen ONLY when this function is explicitly invoked (regen lanes /
# an explicit --audit sweep), never on import or in offline tests.
_CHRONOLOGY_AUDIT_SYSTEM = (
    "You audit a trans-visitor travel-safety dossier for chronology grounding "
    "and attribution errors.")
# Prompt and persistence bound for each model-emitted evidence excerpt.
# Verification still uses the complete emitted strings before storage truncation.
AUDIT_QUOTE_MAX_CHARS = 600
# Minimum normalized evidence length already used for source verification.
# Factual findings also reject clear date/name-only fragments below.
AUDIT_EVIDENCE_MIN_CHARS = 8
_CHRONOLOGY_AUDIT_PROMPT = """Audit the DOSSIER against the SOURCE INVENTORY the writer saw.
Report ONLY chronology / attribution violations: at most 8, most material
first (factual-error kinds before advisory dateline-class kinds).
Factual-error kinds:
- unsupported_date: the dossier states a date no source supports.
- date_contradicts_source: the dossier's date differs from the date a source states for that event.
- ordering_inverted: the chronology puts an alleged cause AFTER its effect, or moves a step under a later decision it does not answer (e.g. an appeal of one ruling described after a later ruling).
- attribution_drift: a step/statement is attributed to the wrong decision, actor or date.
Advisory kinds (precision/provenance concerns, reviewed separately):
- dateline_as_event_date: a source's leading publication dateline is asserted as an exact event date that the source body does not itself state.
- dateline_only_unattributed: a date supported only by a publication dateline, with no explicit report attribution in the dossier sentence.
NOT violations:
- A date explicitly attached to the report or outlet is a report-date attribution, not an event date: "as of 4 May 2021 in the Example Times", "reported on 8 January 2026", "last updated 12 March 2026", "according to the Example Times", "in a 2025 chapter". Do not report these.
- A date equal to the source's structured "published" value, when no retained source states a different event date, is not a violation.
- A leading parenthetical dateline in a source summary is the REPORT's publication date, never the date of the event it reports; flag only a dossier sentence that asserts such a dateline as an event date.
Rules:
- Do not use outside world knowledge as support; only the SOURCE INVENTORY counts.
- Report a violation only when you can quote the dossier VERBATIM in "quote" and, when a source bears on it, quote that source VERBATIM in "source_quote" with its 0-based "source_index" in the inventory below.
- Use the smallest COMPLETE relevant event/actor/date clause that proves each finding, never an isolated year, date, or fragment; each "quote" and "source_quote" is at most {audit_quote_max} characters. Do not repeat the source inventory or restate one finding; keep distinct findings separate.
- Return {"violations": []} when the dossier is clean.
- Emit the complete final JSON object ONCE within the output budget: no reasoning, explanations, notes, prose, or fences; never stop mid-object.
Return ONLY JSON: {"violations": [{"field": "summary|tangentialFactors|localsOnly|outOfScopeNotes", "quote": "<verbatim dossier sentence>", "source_index": <int or null>, "source_quote": "<verbatim source excerpt or empty>", "kind": "unsupported_date|date_contradicts_source|ordering_inverted|attribution_drift|dateline_as_event_date|dateline_only_unattributed"}]}""".replace(
    "{audit_quote_max}", str(AUDIT_QUOTE_MAX_CHARS))


def _audit_norm(text):
    t = html.unescape(str(text or ""))
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


# Kinds that imply a factual error and can block a write, but ONLY when both
# the dossier quote and the source quote verify verbatim (quote verification
# is unchanged for these kinds). Dateline-class kinds are advisory: they stay
# visible in the audit output for later evidence adjudication but never block.
AUDIT_BLOCKING_KINDS = frozenset({
    "unsupported_date", "date_contradicts_source",
    "ordering_inverted", "attribution_drift"})
AUDIT_ADVISORY_KINDS = frozenset({
    "dateline_as_event_date", "dateline_only_unattributed"})
AUDIT_SOURCE_REQUIRED_KINDS = frozenset({
    "date_contradicts_source", "ordering_inverted", "attribution_drift"})
_AUDIT_KINDS = AUDIT_BLOCKING_KINDS | AUDIT_ADVISORY_KINDS
_AUDIT_FIELDS = frozenset({
    "summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"})

# General linguistic closed classes for the finite-clause evidence screen.
# These are grammatical roles, not review fixtures or real-unit names.
_AUDIT_DETERMINERS = frozenset({
    "a", "an", "the", "this", "that", "these", "those", "some", "any",
    "all", "both", "each", "every", "either", "neither", "no", "another",
    "such", "what", "which", "whose", "my", "your", "his", "her", "its",
    "our", "their", "many", "few", "several", "much", "more", "most",
})
_AUDIT_PRONOUNS = frozenset({
    "i", "you", "he", "she", "it", "we", "they", "who", "whoever",
    "someone", "anyone", "everyone", "somebody", "anybody", "everybody",
    "nobody", "none", "there", "this", "that", "these", "those", "what",
    "which", "all", "both", "some",
})
_AUDIT_NAME_PARTICLES = frozenset({
    "de", "del", "della", "di", "da", "do", "das", "dos", "van", "von",
    "der", "den", "ter", "ten", "la", "le", "du", "des", "bin", "ben",
    "ib", "al", "el",
})
_AUDIT_PREPOSITIONS = frozenset({
    "about", "above", "across", "after", "against", "along", "among",
    "around", "as", "at", "before", "behind", "below", "beneath", "beside",
    "between", "beyond", "by", "despite", "down", "during", "except", "for",
    "from", "in", "inside", "into", "like", "near", "of", "off", "on",
    "onto", "out", "outside", "over", "past", "per", "since", "through",
    "throughout", "to", "toward", "towards", "under", "underneath", "until",
    "up", "upon", "via", "with", "within", "without",
})
_AUDIT_PARTICLES = frozenset({
    "away", "back", "down", "off", "on", "out", "over", "up", "apart",
    "together", "into", "onto",
})
_AUDIT_COORDINATORS = frozenset({
    "and", "but", "or", "so", "yet", "nor", "while", "because",
    "although", "though", "whereas",
})
_AUDIT_ADVERBS = frozenset({
    "not", "n't", "also", "immediately", "still", "then", "here", "quickly",
    "currently", "formerly", "previously", "later", "now", "today",
    "effectively", "finally", "initially", "subsequently", "therefore",
    "however", "thus", "rather", "just", "only", "even", "almost", "nearly",
    "always", "often", "sometimes", "usually", "really", "likely", "perhaps",
    "maybe", "never", "there", "when", "whenever", "where", "if",
})
_AUDIT_DATE_WORDS = frozenset({
    "present", "day", "today", "now", "date", "later", "onward", "onwards",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "mon", "tue", "tues", "wed", "thu", "thur", "thurs", "fri",
    "sat", "sun",
})
_AUDIT_MODALS = frozenset({
    "will", "would", "can", "could", "shall", "should", "may", "might",
    "must", "ought",
})
_AUDIT_BE_FORMS = frozenset({"am", "is", "are", "was", "were", "be", "been", "being"})
_AUDIT_HAVE_FORMS = frozenset({"have", "has", "had", "having"})
_AUDIT_DO_FORMS = frozenset({"do", "does", "did", "done"})
_AUDIT_AUXILIARIES = (_AUDIT_BE_FORMS | _AUDIT_HAVE_FORMS | _AUDIT_DO_FORMS
                      | _AUDIT_MODALS | frozenset({"need", "needs", "dare", "dares"}))
_AUDIT_CLAUSE_PUNCTUATION = frozenset({
    ".", ";", ":", ",", "!", "?", "(", ")", "[", "]", "{", "}", "\n",
})
_AUDIT_SINGULAR_S_HEADS = frozenset({
    "news", "physics", "politics", "species", "series", "means", "gas",
    "bias", "canvas", "class", "business",
})
_AUDIT_PLURAL_HEADS = frozenset({
    "people", "children", "men", "women", "feet", "teeth", "mice", "geese",
})

_AUDIT_BASE_VERBS = frozenset("""
apply effect take rule remain become deny allow hold make report state say
decide order appeal affirm reverse grant refuse start begin end pass publish
update meet convene go continue seem appear change occur happen follow ban
protect uphold vacate prohibit seek write accept accuse achieve act add
address administer adopt advise affect agree answer argue arrest arrive ask
assert assist attach attack avoid award bar believe belong block call carry
cause challenge charge claim clarify close commence commit compel comply
conclude conduct confirm confront consider consist contain contend contribute
control convict cover create declare decline defend define delay deliver
depend describe deserve determine develop die direct disable discourage discuss
dismiss display doubt enable enact enforce ensure enter establish examine exist
expand expect explain explore expose extend fail file finish focus force form
found guarantee handle hear help identify ignore imagine implement imply include
increase indicate influence inform initiate insist intend invalidate involve
issue join judge justify keep kill know lack launch lead learn leave legislate
limit link list locate look maintain manage mark matter mean measure mention
move need notify observe offer open oppose organize overrule overturn permit
persist place plan play point pose position possess postpone practise precede
prevent proceed proclaim produce profit promise promote prove provide punish
pursue raise reach react read realize receive recognize recommend record reduce
refer reflect regard register regulate reject relate relieve remember remove
represent request require rescind resolve respond restrict result retain retire
return reveal review revoke run satisfy serve set settle show sign stop subject
succeed suffer suggest support suppose suspend target tell tend test threaten
transmit treat try turn undermine understand undertake use vary violate wait
want warn weigh withdraw work write abandon abolish accompany accomplish account
acknowledge acquire adapt adjust admit advance advocate aid alert allocate alter
amplify analyse analyze announce anticipate approve arbitrate assemble assign
assume assure attain attempt attend attribute audit authorize balance blame book
boost bound brace break breathe brief browse build burst buy calculate cancel
capture care celebrate censor chase circulate cite climb clone coach collaborate
comb combat combine command comment commission communicate compare compete
compile complain complete complicate compose compound compromise compute conceal
concede concentrate concern condense condition confer confine confuse connect
conserve console consolidate construct consult consume contact contemplate contest
contrast convert convey cook cool cooperate coordinate copy correct correspond
corrupt counsel count crack craft crash crawl create credit cripple criticize
cross crowd crush cry cultivate curb curve damage dance deal debate decay deceive
deck decompose decrease dedicate deduce deepen defeat defy degrade delete
deliberate demonstrate depart depict deploy deplete depress derive desert design
destroy detail detect deviate devise devote diagnose dictate differentiate digest
diminish dip direct disappear disappoint disapprove discharge disclose discount
discover disease disguise dispatch display dispose dispute disrupt dissolve
distance distract distribute divide draft drag drain dramatize draw dream dress
drill drink drive drop drown dry dump duplicate endure engage engineer enhance
enjoy enlarge enlighten enlist enrich enroll entertain entitle equal equip erase
err escape estimate evacuate evaluate evaporate exchange excite exclude excuse
execute exercise exhaust exhibit expedite expel expend experiment expert explode
exploit export express extol extract facilitate fade fancy feed feel fence fetch
fight figure fill film filter finance find fire fit fix flag flame flash flee
flip float flood flow flower fold fool foot forbid forecast forget forgive fork
formulate forsake foster foul fragment frame free freeze frequent freshen
frighten fulfill furnish gain gamble gather gauge gaze generalize generate get
gift glance glow glue grab grade grasp graze grease grieve grind grip groan
guard guess guide hammer hand hang harass harm harmonize harvest hate haul haunt
have head heal heap heat hedge help herd hire hit hole hook hope hover hug
humble hunt hurry hurt illuminate illustrate imitate impact impede import impress
improve improvise incur indebt index induce indulge infer infect inhibit inject
injure innovate input inquire insert inspect inspire install instance instant
instruct insure integrate intend interest interfere interpret interrupt intervene
interview introduce invent invest invite involve iron isolate itch jam joke juggle
jump key kick kiss kneel knit label labor ladle lament land language lapse lash
late laugh launder lay leaf leak lean leap lecture lend length lessen let level
liberate license lick lie lift light like linen listen live load loan lock lodge
log loosen lose lot love lower loyal lubricate lunch lunge lure madden magic
magnify mail main major manage mandate maneuver manifest manipulate manner map
march market marry mash mask master match mate meander mediate medicate melt
memorize mend mention mentor merge merit mesmerize meter method metric migrate
mild militate mimic mine minister minor mint minute mirror mislead miss mist mix
mobilize mock model modernize modify mold moment monitor monopolize mount mourn
muddle mug multiply murder muscle museum mutate nail name narrate narrow nation
native naturalize navigate near neaten negotiate nest network neutralize nominate
note notice nourish novel nurture obey object oblige obtain occupy offend offset
oil omit open operate opine opt optimize orbit orient originate ornament oust
output outsource outweigh overflow owe own pace pack package pad page pain paint
pair pan panic paper park parse part participate partition paste patch patent
patrol pattern pause pave pay peel peer penalize pencil penetrate pension perceive
perform perish persuade pertain perturb peruse phone photograph phrase pick picture
piece pilot pinch pitch pivot plague plait plane plant plate plead please plight
plot plunge poison police polish politicize pollute ponder pool pop portend post
postulate pour practice pray preach precede precipitate predict prefer prefix
prepare prescribe present preserve press pretend prevail preview previous price
prick print prior prioritize prison privatize prize probe problem process procure
prod product profess profile program progress project proliferate prolong prompt
pronounce proof propagate propel property prophesy prosecute prospect protest
protrude provoke prune public pull pulp pulse pump punctuate purchase purge purify
purpose push put puzzle qualify quarrel query quest question queue quit quote race
radiate ram ranch randomize range rank rap rarefy rat rate ratio ready reap rear
reason rebut recall recite recollect recover recruit rectify recur recycle reed
refine reform refrain refresh refrigerate refund regenerate regret rehearse reign
rejoin relax release rely remark remedy remind remiss render renew renounce rent
repair repeat repel reply reproach reproduce request rescue research resemble
resent reserve resist resort resource respect rest restore restrain resume
retaliate retrieve retrospect revive revolve reward rhyme rid ride ring rip risk
ritual rival roam roast rob rock roll romanticize rotate rough round route routine
row rub rude ruin rumble rush sack sacrifice sadden safe sail salt salute salvage
sample sanction satisfy sate saturate save saw scale scan scare scatter scene
schedule scheme school scorch score scout scrap scrape scratch scream screen script
scrub search season seat second secrete section secure segregate seize select sell
send sense separate serene serial settle sever shave shed shelter shift shine ship
shiver shock shoe shoot shop shove shred shrink shrug shut side sigh sight signal
simplify simulate sing single sink sip site situate size sketch ski skill skim skip
slab slam slap slash sleet sleep slice slide slight slim slip slope slot slow smash
smell smile smoke smooth snack snail snap snatch sneeze soar sob soak soften solar
solve somersault sort sound soup source spare spark speak special specialize specify
spell spend spill spin spiral spirit spit splash split spoil sponsor spot spread
spring spur square squeeze stable stack staff stage stain stair stake stale stalk
stall stamp stand staple station stay steady steal steam steel steep steer stem step
stereotype stick stiffen sting stir stitch stock stoop store storm story stow strain
strap strategy straw stream strengthen stress stretch string strip stroke stroll
strong structure struggle study stuff stumble stun subdue submerge submit subscribe
substance subtract suck suffice suit sum summarize summon sun superimpose supersede
supplement suppress surge surmise surmount surround survey survive suspect sustain
swallow swear sweep swell swim swing switch symmetrize sympathize synchronize
synthesize system table tackle tag tail tale talk tame tangle tap task taste tax
teach team tear tease telephone temper tension tent term terminate testify text
thank thrash thread thrive throw thrust thumb thunder tick tickle tie tilt time tip
tire title toast toil tolerate tomato tone tool topple torch torment toss total
touch tour tow tower trace track trade trail train transfer transform translate
transport trap travel tremble trick trigger trim trip triumph troll trouble trot
trumpet trust tub tug tumble tune tunnel turbine tutor twist type typify ugly
ulcerate umbrage unanchor uncle undergo undo unplug unscrew unusual upgrade upper
upset urban urge utilize utter vacuum vague validate value vanish vassal veil veer
vendor veneer venture venue verb verify verse version vest veto vibrate vice victim
view virtual visualize vital vivify vocalize voice volition vote vow wade waft wag
wage waive wake walk wall wallow waltz wander warehouse war warm wash waste watch
water wave wax wean wear weave wed welcome wend west whale wharf wheat wheel whelp
whisper whistle white whole wholesale wicked widen wield wife wild win window wing
wink wipe wire wisdom wise wish wit witness wizard wobble woo word world worm worry
worse worship worst worth wound wrap wreck wrench wrestle wriggle wrong xerox yacht
yawn yearn yell yellow yelp yodel yield young zeal zero zone zoom
""".split())

# General English irregular paradigms: base -> (simple past, past participle).
# The reverse index recognizes held-out forms without fitting review excerpts.
_AUDIT_IRREGULAR_VERBS = {
    "be": ("was/were", "been"), "have": ("had", "had"),
    "do": ("did", "done"), "say": ("said", "said"),
    "hold": ("held", "held"), "find": ("found", "found"),
    "come": ("came", "come"), "strike": ("struck", "struck/stricken"),
    "take": ("took", "taken"), "uphold": ("upheld", "upheld"),
    "become": ("became", "become"), "begin": ("began", "begun"),
    "go": ("went", "gone"), "meet": ("met", "met"),
    "make": ("made", "made"), "know": ("knew", "known"),
    "see": ("saw", "seen"), "give": ("gave", "given"),
    "get": ("got", "got/gotten"), "put": ("put", "put"),
    "set": ("set", "set"), "cut": ("cut", "cut"),
    "let": ("let", "let"), "read": ("read", "read"),
    "write": ("wrote", "written"), "break": ("broke", "broken"),
    "choose": ("chose", "chosen"), "drive": ("drove", "driven"),
    "fall": ("fell", "fallen"), "feel": ("felt", "felt"),
    "keep": ("kept", "kept"), "leave": ("left", "left"),
    "lose": ("lost", "lost"), "pay": ("paid", "paid"),
    "run": ("ran", "run"), "send": ("sent", "sent"),
    "sit": ("sat", "sat"), "stand": ("stood", "stood"),
    "tell": ("told", "told"), "think": ("thought", "thought"),
    "understand": ("understood", "understood"),
    "bring": ("brought", "brought"), "buy": ("bought", "bought"),
    "catch": ("caught", "caught"), "teach": ("taught", "taught"),
    "fight": ("fought", "fought"), "seek": ("sought", "sought"),
    "sell": ("sold", "sold"), "spend": ("spent", "spent"),
    "build": ("built", "built"), "draw": ("drew", "drawn"),
    "grow": ("grew", "grown"), "throw": ("threw", "thrown"),
    "fly": ("flew", "flown"), "hear": ("heard", "heard"),
    "hide": ("hid", "hidden"), "ride": ("rode", "ridden"),
    "rise": ("rose", "risen"), "shake": ("shook", "shaken"),
    "show": ("showed", "shown"), "sing": ("sang", "sung"),
    "sink": ("sank", "sunk"), "sleep": ("slept", "slept"),
    "speak": ("spoke", "spoken"), "steal": ("stole", "stolen"),
    "swear": ("swore", "sworn"), "swim": ("swam", "swum"),
    "tear": ("tore", "torn"), "wake": ("woke", "woken"),
    "wear": ("wore", "worn"), "win": ("won", "won"),
    "wind": ("wound", "wound"), "abide": ("abode/abided", "abided"),
    "arise": ("arose", "arisen"), "awake": ("awoke", "awoken"),
    "bear": ("bore", "borne"), "beat": ("beat", "beaten"),
    "bend": ("bent", "bent"), "bet": ("bet", "bet"),
    "bid": ("bid", "bid"), "bind": ("bound", "bound"),
    "bite": ("bit", "bitten"), "bleed": ("bled", "bled"),
    "blow": ("blew", "blown"), "breed": ("bred", "bred"),
    "broadcast": ("broadcast", "broadcast"), "burst": ("burst", "burst"),
    "cast": ("cast", "cast"), "cling": ("clung", "clung"),
    "creep": ("crept", "crept"), "deal": ("dealt", "dealt"),
    "dig": ("dug", "dug"), "dream": ("dreamt/dreamed", "dreamt/dreamed"),
    "dwell": ("dwelt", "dwelt"), "feed": ("fed", "fed"),
    "flee": ("fled", "fled"), "forbid": ("forbade", "forbidden"),
    "forget": ("forgot", "forgotten"), "forgive": ("forgave", "forgiven"),
    "forsake": ("forsook", "forsaken"), "freeze": ("froze", "frozen"),
    "grind": ("ground", "ground"), "hang": ("hung", "hung"),
    "hit": ("hit", "hit"), "hurt": ("hurt", "hurt"),
    "kneel": ("knelt", "knelt"), "lay": ("laid", "laid"),
    "lead": ("led", "led"), "lean": ("leant/leaned", "leant/leaned"),
    "leap": ("leapt/leaped", "leapt/leaped"),
    "learn": ("learnt/learned", "learnt/learned"),
    "light": ("lit", "lit"), "mean": ("meant", "meant"),
    "mistake": ("mistook", "mistaken"), "overcome": ("overcame", "overcome"),
    "overtake": ("overtook", "overtaken"), "prove": ("proved", "proven"),
    "quit": ("quit", "quit"), "rid": ("rid", "rid"),
    "ring": ("rang", "rung"), "saw": ("sawed", "sawn"),
    "sew": ("sewed", "sewn"), "shear": ("sheared", "shorn"),
    "shed": ("shed", "shed"), "shine": ("shone", "shone"),
    "shoot": ("shot", "shot"), "shrink": ("shrank", "shrunk"),
    "shut": ("shut", "shut"), "slide": ("slid", "slid"),
    "sling": ("slung", "slung"), "slink": ("slunk", "slunk"),
    "smell": ("smelt/smelled", "smelt/smelled"),
    "sow": ("sowed", "sown"), "speed": ("sped", "sped"),
    "spell": ("spelt/spelled", "spelt/spelled"),
    "spill": ("spilt/spilled", "spilt/spilled"), "spin": ("spun", "spun"),
    "spit": ("spat", "spat"), "split": ("split", "split"),
    "spoil": ("spoilt/spoiled", "spoilt/spoiled"),
    "spread": ("spread", "spread"), "spring": ("sprang", "sprung"),
    "stick": ("stuck", "stuck"), "sting": ("stung", "stung"),
    "stink": ("stank", "stunk"), "stride": ("strode", "stridden"),
    "string": ("strung", "strung"), "strive": ("strove", "striven"),
    "sweep": ("swept", "swept"), "swing": ("swung", "swung"),
    "thrive": ("throve/thrived", "thrived"), "tread": ("trod", "trodden"),
    "undergo": ("underwent", "undergone"), "underlie": ("underlay", "underlain"),
    "undertake": ("undertook", "undertaken"), "upset": ("upset", "upset"),
    "waylay": ("waylaid", "waylaid"), "wed": ("wed", "wed"),
    "withhold": ("withheld", "withheld"), "withstand": ("withstood", "withstood"),
    "wring": ("wrung", "wrung"),
}
_AUDIT_IRREGULAR_REVERSE = {}
for _base, (_past, _participle) in _AUDIT_IRREGULAR_VERBS.items():
    for _form, _label in ((_past, "simple_past"),
                          (_participle, "past_participle")):
        for _variant in _form.split("/"):
            _AUDIT_IRREGULAR_REVERSE.setdefault(_variant, []).append(
                (_label, _base))


# Audit-local calendar recognition is deliberately independent of the
# deterministic gate's advisory year cutoff. Keep its 1800 historical lower
# bound, but recognize clear future contradictions such as 2040 through 2199;
# arbitrary four-digit identifiers outside that calendar range are not years.
_AUDIT_YEAR_MIN = 1800
_AUDIT_YEAR_MAX = 2199
_AUDIT_YEAR_RE = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_AUDIT_DECADE_RE = re.compile(r"(?<!\d)(\d{4})'?s\b", re.I)

# Month-name + year (no day), for month-precision date keys in audit quotes.
_AUDIT_MONTH_YEAR_RE = re.compile(
    r"\b(" + CR._MON_RE + r")\.?,?\s+(\d{4})(?!\d)", re.I)
_AUDIT_FULL_DATE_PATTERNS = (
    CR._DATE_DMY, CR._DATE_MDY, CR._DATE_ISO, CR._DATE_NUM,
    CR._URL_YMD, CR._URL_YMONTHD, CR._URL_YYYYMMDD,
)
_AUDIT_RANGE_DATE_PATTERNS = (
    CR._DATE_DMY, CR._DATE_MDY, CR._DATE_ISO, CR._DATE_NUM,
)
_AUDIT_DATE_TOKEN = "(?:" + "|".join(
    ["(?:" + p.pattern + ")" for p in _AUDIT_RANGE_DATE_PATTERNS]
    + ["(?:" + CR._MON_RE + r")\.?,?\s+\d{4}", r"(?<!\d)\d{4}(?!\d)"]
) + ")"
_AUDIT_OPEN_RANGE_RE = re.compile(
    r"(?P<start>" + _AUDIT_DATE_TOKEN + r")"
    r"(?:\s*(?:up\s+to|to|through|until|and|-)\s*|\s+)"
    r"(?P<end>today|now|date|present(?:[ -]day)?|onwards?|later)\b",
    re.I)
_AUDIT_CLOSED_RANGE_RE = re.compile(
    r"(?P<start>" + _AUDIT_DATE_TOKEN + r")"
    r"\s*(?:to|through|until|and|-)\s*"
    r"(?P<end>" + _AUDIT_DATE_TOKEN + r")",
    re.I)
# Explicit report-date attribution phrasing in a dossier sentence.
_AUDIT_ATTRIBUTION_RE = re.compile(
    r"\b(as of|reported (?:on|in)|last updated?|according to|"
    r"published (?:on|in)|in (?:a|an) \d{4} (?:chapter|report|article|study))\b",
    re.I)


def _audit_verb_parses(word):
    """Return (form, base, known-base) possibilities for one word.

    Forms are base, third_person, simple_past, present_participle, and
    past_participle (plus present for finite be). Regular suffixes are
    productive; irregular forms come from the general paradigm table. A
    participle is never by itself a finite predicate.
    """
    w = str(word or "").strip().lower()
    if not w or not re.search(r"[^\W\d_]", w, flags=re.UNICODE):
        return []
    parses = []

    def add(form, base, known=None):
        if not base:
            return
        if known is None:
            known = base in _AUDIT_BASE_VERBS or base in _AUDIT_IRREGULAR_VERBS
        item = (form, base, bool(known))
        if item not in parses:
            parses.append(item)

    if w in _AUDIT_BASE_VERBS or w in _AUDIT_IRREGULAR_VERBS:
        add("base", w, True)
    for form, base in _AUDIT_IRREGULAR_REVERSE.get(w, ()):
        add(form, base, True)
    if w in ("am", "is", "are"):
        add("present", "be", True)
    if w == "has":
        add("third_person", "have", True)
    if w == "does":
        add("third_person", "do", True)

    # Productive regular third-person present inflection.
    third_bases = []
    if w.endswith("ies") and len(w) > 4:
        third_bases.append(w[:-3] + "y")
    elif w.endswith("es") and len(w) > 3:
        third_bases.extend((w[:-2], w[:-1]))
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 2:
        third_bases.append(w[:-1])
    for base in third_bases:
        add("third_person", base)

    # Productive regular simple-past/past-participle inflection. The two
    # readings remain intentionally ambiguous without an auxiliary.
    past_bases = []
    if w.endswith("ied") and len(w) > 4:
        past_bases.append(w[:-3] + "y")
    elif w.endswith("ed") and len(w) > 3:
        stem = w[:-2]
        past_bases.extend((stem, stem + "e"))
        if len(stem) > 2 and stem[-1] == stem[-2]:
            past_bases.append(stem[:-1])
    for base in past_bases:
        add("simple_past", base)
        add("past_participle", base)

    # Productive present-participle inflection; finite be/have is required
    # by the clause parser before this form can prove a predicate.
    if w.endswith("ing") and len(w) > 4:
        stem = w[:-3]
        ing_bases = [stem, stem + "e"]
        if len(stem) > 2 and stem[-1] == stem[-2]:
            ing_bases.append(stem[:-1])
        for base in ing_bases:
            add("present_participle", base)
    return parses


def _audit_verb_forms(word):
    """Return the possible linguistic form labels for *word*."""
    return frozenset(form for form, _base, _known in _audit_verb_parses(word))


def _audit_mask_evidence_dates(text):
    """Replace date/range adjuncts with DATE tokens, preserving word order."""
    t = CR._chrono_norm_text(html.unescape(str(text or "")))
    t = re.sub(r"<[^>]+>", " ", t).strip()
    if not t:
        return ""
    remainder = t
    for pattern in (_AUDIT_OPEN_RANGE_RE, _AUDIT_CLOSED_RANGE_RE):
        remainder = pattern.sub(" DATE ", remainder)
    date_patterns = (
        *_AUDIT_FULL_DATE_PATTERNS,
        CR._FRAG_DMY, CR._FRAG_MDY, CR._RANGE_MDY, CR._RANGE_DMY,
        CR._REL_NEXT, CR._REL_PREV, CR._CHRISTMAS, CR._NEW_YEARS,
        CR._ORDINAL_DAY, _AUDIT_DECADE_RE, _AUDIT_YEAR_RE,
        _AUDIT_MONTH_YEAR_RE,
    )
    for pattern in date_patterns:
        remainder = pattern.sub(" DATE ", remainder)

    def mask_month(match):
        # May is also a modal. Date-bearing May phrases have already been
        # masked above; leaving the bare word lets "the court may apply"
        # parse normally while bare May still fails for lack of a clause.
        if match.group(0).lower().rstrip(".") == "may":
            return match.group(0)
        return " DATE "

    remainder = re.sub(
        r"\b(?:" + CR._MON_RE + r")\.?(?!\w)", mask_month,
        remainder, flags=re.I)
    remainder = re.sub(
        r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
        r"mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)\b",
        " DATE ", remainder, flags=re.I)
    return re.sub(r"\s+", " ", remainder).strip()


def _audit_tokenize_masked(masked):
    raw = re.findall(
        r"DATE|[^\W\d_]+(?:[-'][^\W\d_]+)*|\d+|[^\w\s]",
        str(masked or ""), flags=re.I | re.UNICODE)
    return ["DATE" if token.upper() == "DATE" else token.lower()
            for token in raw]


def _audit_coerce_tokens(tokens):
    if isinstance(tokens, str):
        return _audit_tokenize_masked(_audit_mask_evidence_dates(tokens))
    result = []
    for token in tokens:
        if isinstance(token, (tuple, list)):
            token = " ".join(str(part) for part in token)
        value = str(token).strip().lower()
        if value:
            result.append("DATE" if value.upper() == "DATE" else value)
    return result


def _audit_np_head(token):
    if token in _AUDIT_PRONOUNS:
        return True
    if token == "DATE" or not re.search(r"[^\W\d_]", token, flags=re.UNICODE):
        return False
    if (token in _AUDIT_DETERMINERS or token in _AUDIT_NAME_PARTICLES
            or token in _AUDIT_PREPOSITIONS or token in _AUDIT_PARTICLES
            or token in _AUDIT_COORDINATORS or token in _AUDIT_AUXILIARIES
            or token in _AUDIT_DATE_WORDS or token in _AUDIT_ADVERBS
            or token in _AUDIT_CLAUSE_PUNCTUATION):
        return False
    return True


def _audit_np_token(token):
    return (_audit_np_head(token) or token in _AUDIT_DETERMINERS
            or token in _AUDIT_NAME_PARTICLES)


def _audit_np_prefix(tokens, start, limit):
    heads = []
    i = start
    while i < limit and _audit_np_token(tokens[i]):
        if _audit_np_head(tokens[i]):
            heads.append(tokens[i])
        i += 1
    return i, heads


def _audit_subject_prefix_ok(prefix):
    if not prefix:
        return True
    if prefix[-1] in (_AUDIT_PREPOSITIONS | _AUDIT_DETERMINERS
                      | _AUDIT_NAME_PARTICLES | _AUDIT_AUXILIARIES
                      | _AUDIT_MODALS | _AUDIT_COORDINATORS):
        return False
    for token in prefix:
        if token in _AUDIT_COORDINATORS or token in _AUDIT_AUXILIARIES:
            return False
        if any(form == "simple_past"
               for form, _base, _known in _audit_verb_parses(token)):
            return False
    return True


def _audit_adverbial_sequence(tokens):
    """Whether tokens are date/adverb/prepositional adjuncts only."""
    i = 0
    seen = False
    while i < len(tokens):
        token = tokens[i]
        if (token == "DATE" or token in _AUDIT_ADVERBS
                or token in _AUDIT_DATE_WORDS):
            seen = True
            i += 1
            continue
        if token in _AUDIT_PREPOSITIONS or token in _AUDIT_PARTICLES:
            seen = True
            i += 1
            while i < len(tokens) and tokens[i] in _AUDIT_ADVERBS:
                i += 1
            if i < len(tokens) and (tokens[i] == "DATE"
                                    or tokens[i] in _AUDIT_DATE_WORDS
                                    or _audit_np_token(tokens[i])):
                i += 1
                while i < len(tokens) and (tokens[i] == "DATE"
                                           or tokens[i] in _AUDIT_DATE_WORDS
                                           or _audit_np_token(tokens[i])):
                    i += 1
            elif token not in _AUDIT_PARTICLES:
                return False
            continue
        return False
    return seen


def _audit_subject_agreement(heads, np_tokens):
    head = heads[-1]
    if head == "i":
        return "i"
    if head in ("you", "we", "they", "these", "those", "both"):
        return "plural"
    if head in ("he", "she", "it", "this", "that", "someone", "anyone",
                "everyone", "somebody", "anybody", "everybody", "nobody"):
        return "singular"
    if head in ("who", "whoever", "none", "there", "what", "which", "some"):
        return "unknown"
    if head in ("all",):
        return "plural"
    if any(token in ("these", "those", "many", "few", "several", "both")
           for token in np_tokens):
        return "plural"
    if any(token in ("a", "an", "each", "every", "either", "neither")
           for token in np_tokens):
        return "singular"
    if head in _AUDIT_PLURAL_HEADS:
        return "plural"
    if (len(head) > 3 and head.endswith("s")
            and head not in _AUDIT_SINGULAR_S_HEADS):
        return "plural"
    return "singular"


def _audit_subject_before(tokens, predicate):
    """Find a nominal/pronoun subject and its clear agreement, if any."""
    for start in range(predicate):
        if not _audit_np_token(tokens[start]):
            continue
        end, heads = _audit_np_prefix(tokens, start, predicate)
        if not heads:
            continue
        if end < predicate and not _audit_adverbial_sequence(tokens[end:predicate]):
            continue
        if not _audit_subject_prefix_ok(tokens[:start]):
            continue
        return _audit_subject_agreement(heads, tokens[start:end])
    return None


def _audit_skip_adverbs(tokens, index):
    while index < len(tokens) and tokens[index] in _AUDIT_ADVERBS:
        index += 1
    return index


def _audit_real_complement(tokens, index):
    """A non-date lexical/pronominal complement, not just grammar words."""
    for token in tokens[index:]:
        if token in _AUDIT_PRONOUNS:
            return True
        if _audit_np_head(token):
            return True
    return False


def _audit_participles(tokens, index):
    if index >= len(tokens):
        return []
    return [item for item in _audit_verb_parses(tokens[index])
            if item[0] in ("present_participle", "past_participle")]


def _audit_agreement_allows(agreement, form):
    if agreement == "unknown":
        return True
    if form == "base":
        return agreement in ("plural", "i")
    if form == "third_person":
        return agreement == "singular"
    return True


def _audit_be_agreement(agreement, token):
    if agreement == "unknown":
        return True
    if token == "am":
        return agreement == "i"
    if token == "is":
        return agreement == "singular"
    if token == "are":
        return agreement == "plural"
    if token == "was":
        return agreement in ("singular", "i")
    if token == "were":
        return agreement == "plural"
    return False


def _audit_have_agreement(agreement, token):
    if token == "had":
        return True
    return _audit_agreement_allows(
        agreement, "third_person" if token == "has" else "base")


def _audit_do_agreement(agreement, token):
    if token == "did":
        return True
    return _audit_agreement_allows(
        agreement, "third_person" if token == "does" else "base")


def _audit_be_complement(tokens, index):
    index = _audit_skip_adverbs(tokens, index)
    if index >= len(tokens):
        return False
    participles = _audit_participles(tokens, index)
    if participles:
        # Perfect/progressive/passive chains need a lexical participle or a
        # real copula complement; "is being"/"has been" alone are incomplete.
        if any(base == "be" for _form, base, _known in participles):
            return _audit_be_complement(tokens, index + 1)
        return True
    return _audit_real_complement(tokens, index)


def _audit_have_phrase(tokens, index):
    index = _audit_skip_adverbs(tokens, index + 1)
    participles = _audit_participles(tokens, index)
    if not participles:
        return False
    if any(base == "be" for _form, base, _known in participles):
        return _audit_be_complement(tokens, index + 1)
    return True


def _audit_base_at(tokens, index):
    if index >= len(tokens):
        return []
    return [item for item in _audit_verb_parses(tokens[index])
            if item[0] == "base" and item[2]]


def _audit_modal_phrase(tokens, index):
    index = _audit_skip_adverbs(tokens, index + 1)
    if index < len(tokens) and tokens[index] == "to" and tokens[index - 1] == "ought":
        index += 1
    bases = _audit_base_at(tokens, index)
    if not bases:
        return False
    base = bases[0][1]
    if base == "be":
        return _audit_be_complement(tokens, index + 1)
    if base == "have":
        following = _audit_skip_adverbs(tokens, index + 1)
        participles = _audit_participles(tokens, following)
        if participles:
            if any(b == "be" for _form, b, _known in participles):
                return _audit_be_complement(tokens, following + 1)
            return True
        return _audit_real_complement(tokens, index + 1)
    if base == "do":
        return _audit_real_complement(tokens, index + 1)
    return True


def _audit_aux_lexical_fallback(tokens, index, agreement, kind):
    if not _audit_real_complement(tokens, index + 1):
        return False
    token = tokens[index]
    if kind == "have":
        return _audit_have_agreement(agreement, token)
    return _audit_do_agreement(agreement, token)


def _audit_lexical_predicate(tokens, index, agreement):
    for form, base, known in _audit_verb_parses(tokens[index]):
        if base in ("be", "have", "do") or base in _AUDIT_MODALS:
            continue
        if form == "simple_past":
            # Unknown regular -ed needs clausal complement structure; known
            # paradigms can be intransitive (held/found/came/struck/applied).
            if known or _audit_real_complement(tokens, index + 1):
                return True
        elif form == "third_person":
            if (_audit_agreement_allows(agreement, form)
                    and (known or _audit_real_complement(tokens, index + 1))):
                return True
        elif form == "base":
            if known and _audit_agreement_allows(agreement, form):
                return True
    return False


def _audit_segment_has_finite_clause(tokens):
    for index, token in enumerate(tokens):
        agreement = _audit_subject_before(tokens, index)
        if agreement is None:
            continue
        if token in _AUDIT_MODALS:
            if _audit_modal_phrase(tokens, index):
                return True
            continue
        if token in ("am", "is", "are", "was", "were"):
            if (_audit_be_agreement(agreement, token)
                    and _audit_be_complement(tokens, index + 1)):
                return True
            continue
        if token in ("have", "has", "had"):
            if not _audit_have_agreement(agreement, token):
                continue
            if (_audit_have_phrase(tokens, index)
                    or _audit_aux_lexical_fallback(
                        tokens, index, agreement, "have")):
                return True
            continue
        if token in ("do", "does", "did"):
            if not _audit_do_agreement(agreement, token):
                continue
            following = _audit_skip_adverbs(tokens, index + 1)
            if (_audit_base_at(tokens, following)
                    or _audit_aux_lexical_fallback(
                        tokens, index, agreement, "do")):
                return True
            continue
        if _audit_lexical_predicate(tokens, index, agreement):
            return True
    return False


def _audit_clause_segments(tokens):
    segments = []
    segment = []
    for token in tokens:
        if (token in _AUDIT_CLAUSE_PUNCTUATION
                or token in _AUDIT_COORDINATORS):
            if segment:
                segments.append(segment)
                segment = []
        else:
            segment.append(token)
    if segment:
        segments.append(segment)
    return segments


def _audit_has_finite_clause(tokens):
    """Whether any coordinated/punctuated segment has a finite clause.

    A nominal/pronoun subject is mandatory. Lexical predicates require an
    agreeing present or simple-past form; modal, perfect, progressive/passive,
    and copula constructions require their complete auxiliary/complement
    structure. Dates, determiners, pronouns, particles, and auxiliaries never
    supply the predicate by themselves.
    """
    tokens = _audit_coerce_tokens(tokens)
    return any(_audit_segment_has_finite_clause(segment)
               for segment in _audit_clause_segments(tokens))


def _audit_evidence_fragment(text):
    """Return True for normalized-empty or structurally inadequate evidence.

    This is a conservative finite-clause heuristic, not a full POS parser.
    Regular -ed can be simple past or a reduced-relative participle, and -s
    can be a verb or plural noun; clause position and agreement reduce but do
    not eliminate those ambiguities. Unknown irregular/base forms can still
    false-reject, and unusual noun/verb homographs can false-accept. Subject-
    less excerpts are intentionally outside the complete-clause contract.
    """
    t = CR._chrono_norm_text(html.unescape(str(text or "")))
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # Normalized-empty failure is deliberately before date masking/parsing.
    if not t:
        return True
    masked = _audit_mask_evidence_dates(t)
    tokens = _audit_tokenize_masked(masked)
    if not tokens:
        return True
    segments = _audit_clause_segments(tokens)
    # The one documented subject-less construction is a sentence/clause-
    # initial effective-date label, not a general adjective/noun + date rule.
    if any(len(segment) == 2 and segment[0] == "effective"
           and segment[1] == "DATE" for segment in segments):
        return False
    return not any(_audit_segment_has_finite_clause(segment)
                   for segment in segments)


def _audit_year_sensible(year):
    return _AUDIT_YEAR_MIN <= int(year) <= _AUDIT_YEAR_MAX


def _audit_date_start_bound(key):
    y, mo, day = key
    return (int(y), int(mo or 1), int(day or 1))


def _audit_date_end_bound(key):
    # Day 31 is a conservative upper bound for month/year precision; exact
    # full-date keys retain their actual validated day.
    y, mo, day = key
    return (int(y), int(mo or 12), int(day or 31))


def _audit_closed_range_ambiguous(start, end):
    """Whether endpoint precision/order leaves a closed range ambiguous."""
    if start == end:
        return False
    s_lo = _audit_date_start_bound(start)
    s_hi = _audit_date_end_bound(start)
    e_lo = _audit_date_start_bound(end)
    e_hi = _audit_date_end_bound(end)
    # Only a provably ordered pair gets forward interval semantics. Definite
    # reversals and precision-indeterminate orderings remain unknown.
    return not (s_hi <= e_lo and s_lo <= e_hi)


def _audit_date_point(text):
    """Parse one range endpoint at its stated full/month/year precision."""
    full = {k for k in CR._chrono_full_dates(text)
            if _audit_year_sensible(k[0])}
    if full:
        return sorted(full, key=repr)[0]
    m = _AUDIT_MONTH_YEAR_RE.search(text)
    if m:
        year = int(m.group(2))
        month = CR._chrono_month(m.group(1))
        if month and _audit_year_sensible(year):
            return (year, month, None)
    m = _AUDIT_YEAR_RE.search(text)
    if m and _audit_year_sensible(m.group(1)):
        return (int(m.group(1)), None, None)
    return None


def _audit_span_covered(span, outer_spans):
    return any(span[0] >= outer[0] and span[1] <= outer[1]
               for outer in outer_spans)


def _audit_date_keys(text):
    """Return all independent date mentions with precision/range semantics.

    Point keys are (y, m, d), with None for coarser precision. Closed ranges
    are ((start_key), (end_key)); open ranges have a None end. Spans already
    consumed by a fuller date or range are not duplicated as coarser keys, but
    independent month/year dates remain present even when a full date also
    occurs in the same quote. Used only for dedup and advisory consistency.
    """
    t = CR._chrono_norm_text(str(text or ""))
    keys = set()
    occupied = []
    for m in _AUDIT_OPEN_RANGE_RE.finditer(t):
        start = _audit_date_point(m.group("start"))
        if start is not None:
            keys.add((start, None))
            occupied.append(m.span())
    for m in _AUDIT_CLOSED_RANGE_RE.finditer(t):
        start = _audit_date_point(m.group("start"))
        end = _audit_date_point(m.group("end"))
        if start is not None and end is not None:
            # Preserve both valid endpoints in their original order. Range
            # ambiguity is handled at interval comparison, not by erasure.
            keys.add((start, end))
            occupied.append(m.span())
    for pattern in _AUDIT_FULL_DATE_PATTERNS:
        for m in pattern.finditer(t):
            if _audit_span_covered(m.span(), occupied):
                continue
            full = {k for k in CR._chrono_full_dates(m.group(0))
                    if _audit_year_sensible(k[0])}
            if full:
                keys.update(full)
                occupied.append(m.span())
    for m in _AUDIT_MONTH_YEAR_RE.finditer(t):
        if _audit_span_covered(m.span(), occupied):
            continue
        year = int(m.group(2))
        month = CR._chrono_month(m.group(1))
        if month and _audit_year_sensible(year):
            keys.add((year, month, None))
            occupied.append(m.span())
    for m in _AUDIT_YEAR_RE.finditer(t):
        if _audit_span_covered(m.span(), occupied):
            continue
        year = int(m.group(1))
        if _audit_year_sensible(year):
            keys.add((year, None, None))
    return keys


def _audit_date_key_interval(key):
    if isinstance(key[0], tuple):
        start, end = key
        if end is not None and _audit_closed_range_ambiguous(start, end):
            return None, None  # unknown closed interval, not forward-open
        return (_audit_date_start_bound(start),
                None if end is None else _audit_date_end_bound(end))
    return _audit_date_start_bound(key), _audit_date_end_bound(key)


def _audit_date_keys_overlap(left, right):
    """True for equal, precision-overlapping, or range-intersecting keys.

    Open ranges extend conservatively forward; only evidence entirely before
    their start is clearly disjoint. Thus ambiguous/open evidence does not
    cause a false advisory rejection.
    """
    for lkey in left:
        lstart, lend = _audit_date_key_interval(lkey)
        for rkey in right:
            rstart, rend = _audit_date_key_interval(rkey)
            # An ambiguous/reversed closed range cannot prove disjointness.
            if lstart is None or rstart is None:
                return True
            if lend is None and rend is None:
                return True
            if lend is None:
                if rend is not None and rend < lstart:
                    continue
                return True
            if rend is None:
                if lend < rstart:
                    continue
                return True
            if lstart <= rend and rstart <= lend:
                return True
    return False


def _audit_dates_covered_by(keys, published_keys):
    """True when every point key is covered at equal/finer precision.

    Ranges are not annotated as matching a single structured publication date.
    """
    if not keys:
        return False
    for k in keys:
        if isinstance(k[0], tuple):
            return False
        y, mo, d = k
        if d is not None:
            if k not in published_keys:
                return False
        elif mo is not None:
            if not any(py == y and pm == mo
                       for py, pm, _pd in published_keys):
                return False
        elif not any(py == y for py, _pm, _pd in published_keys):
            return False
    return True


def _chronology_inventory(rec, parent_ctx=""):
    """The numbered source inventory the audit verifies against: the
    writer-visible kept sources (same screen as build_user:
    relevant_claims kept sources, full claims) for the record, plus --
    for ADM1 records -- the parent context the deterministic gate and
    writer context accept (chronology_parent_context(parent): parent
    prose + parent source inventory) appended as further numbered
    entries, so an audit source_quote citing parent-supported text
    verifies exactly as a record-source quote does. `parent_ctx` is
    the parent-context *text* (or, defensively, a parent record dict);
    empty for country records."""
    if isinstance(parent_ctx, dict):
        parent_ctx = CR.chronology_parent_context(parent_ctx)
    kept, _dropped = CR.relevant_claims(rec or {})
    lines, texts = [], []

    def _add(label, body, verify_text):
        lines.append(f"[{len(lines)}] {label} {body}".rstrip())
        texts.append(verify_text)

    for s in kept:
        if isinstance(s, dict):
            claim = s.get("summary") or s.get("title") or ""
            _add(f"({s.get('url','')}; published "
                 f"{s.get('published') or 'unknown'})", claim,
                 " ".join(str(s.get(f) or "") for f in
                          ("url", "published", "title", "summary")))
        else:
            _add("", str(s), str(s))
    if parent_ctx:
        _add("(parent context)", str(parent_ctx), str(parent_ctx))
    return lines, texts


def audit_status_category(info):
    """Coarse category of an audit info dict's recorded status:
    'ok' | 'malformed_reply' | 'transport_failure' | 'unknown_charge'.
    Used by fail-closed callers (CASCADE9 lane, chronology sweep) so a
    non-ok audit is never silently read as clean."""
    st = str((info or {}).get("status") or "")
    if st == "ok":
        return "ok"
    if st.startswith("transport_failure"):
        return "transport_failure"
    if st == "unknown_charge":
        return "unknown_charge"
    if st:
        return "malformed_reply"
    return "malformed_reply"


def _accept_chronology_audit(entries, source_texts, prose_text,
                             published_date_keys=(), invalid_evidence=None):
    """Validate and accept an audit reply without weakening quote checks.

    `blocking` is True ONLY for a factual-error kind (AUDIT_BLOCKING_KINDS)
    with adequate evidence and complete-full-string verbatim dossier and source
    quotes. Dateline-class kinds remain visible, advisory, and nonblocking.
    Unknown kinds and malformed entry/field/quote/kind schema invalidate the
    attempt rather than becoming nonblocking bypasses.

    Source-required factual kinds need a present string source_quote that
    normalizes to nonempty adequate evidence. The sole empty-source residual is
    an EXPLICIT literal empty string on unsupported_date: it remains visible,
    unverified, and nonblocking when its dossier evidence is adequate. Missing,
    null, numeric, mistyped, whitespace-only, tag-only, and otherwise
    normalized-empty source evidence do not qualify for that residual.

    source_index must be a JSON integer (booleans/floats/containers/strings are
    invalid) and in range. Null is accepted only for the unsupported-date
    literal-empty residual. Verification uses only that indexed source; wrong
    attribution cannot be promoted by coercion or an any-source fallback.

    Factual dossier/source fragment failures invalidate the attempt
    independently of quote_verbatim. Long, structurally adequate but nonverbatim
    accusations retain their existing visible/nonblocking behavior. Advisory
    excerpts are not subjected to the factual fragment screen. A narrow
    advisory dateline consistency check instead rejects verbatim dossier and
    source evidence with disjoint normalized date keys as advisory_date_mismatch
    for both advisory kinds; equal or precision-overlapping dates remain visible.

    Deterministic duplicate/restatement control remains conservative: candidates
    must share kind, EXACT normalized dossier quote, normalized date keys, and
    source_index. Every entry is verified independently before dedup; the first
    entry remains the `duplicate_of` primary and no entry is dropped.

    `published_date_keys` is an optional set of (y, m, d) keys from retained
    sources' structured `published` fields, used only for advisory annotation.
    """
    norm_sources = [_audit_norm(t) for t in source_texts]
    norm_prose = _audit_norm(prose_text)
    published_keys = set(published_date_keys or ())
    out = []
    dedup_groups = {}

    def note_invalid(field, kind, reasons):
        if invalid_evidence is not None and reasons:
            invalid_evidence.append({
                "field": field, "kind": kind, "reasons": list(reasons)})

    for e in entries:
        if not isinstance(e, dict):
            note_invalid("summary", "", ["entry_schema"])
            continue
        raw_kind = e.get("kind")
        kind = raw_kind if isinstance(raw_kind, str) else ""
        raw_field = e.get("field", "summary")
        field = raw_field if isinstance(raw_field, str) and raw_field else "summary"
        invalid_reasons = []
        if not isinstance(raw_field, str) or raw_field not in _AUDIT_FIELDS:
            invalid_reasons.append("field_schema")
        if not isinstance(raw_kind, str) or not raw_kind.strip():
            invalid_reasons.append("kind_schema")
        elif raw_kind not in _AUDIT_KINDS:
            invalid_reasons.append("unknown_kind")
        quote = e.get("quote")
        if not isinstance(quote, str) or not quote.strip():
            invalid_reasons.append("dossier_quote_schema")
            note_invalid(field, kind, invalid_reasons)
            continue
        source_present = "source_quote" in e
        raw_sq = e.get("source_quote")
        sq = raw_sq if isinstance(raw_sq, str) else ""
        unsupported_empty_residual = bool(
            kind == "unsupported_date" and source_present and raw_sq == "")
        raw_idx = e.get("source_index")
        idx = raw_idx if type(raw_idx) is int else None  # JSON int, not bool
        if "source_index" not in e:
            invalid_reasons.append("source_index_schema")
        elif type(raw_idx) is int:
            if not 0 <= raw_idx < len(norm_sources):
                invalid_reasons.append("source_index_range")
        elif raw_idx is None and unsupported_empty_residual:
            idx = None  # the documented unsupported-date null/empty residual
        else:
            invalid_reasons.append("source_index_schema")
        nq, nsq = _audit_norm(quote), _audit_norm(sq)
        factual = kind in AUDIT_BLOCKING_KINDS
        quote_fragment = bool(factual and (
            len(nq) < AUDIT_EVIDENCE_MIN_CHARS
            or _audit_evidence_fragment(quote)))
        source_fragment = bool(
            factual and isinstance(raw_sq, str)
            and not unsupported_empty_residual
            and (not nsq or len(nsq) < AUDIT_EVIDENCE_MIN_CHARS
                 or _audit_evidence_fragment(sq)))
        if quote_fragment:
            invalid_reasons.append("dossier_quote_fragment")
        if source_fragment:
            invalid_reasons.append("source_quote_fragment")
        if factual and (not source_present or not isinstance(raw_sq, str)):
            invalid_reasons.append("source_quote_schema")

        # Keep raw full-string verification separate from adequacy so the
        # narrow advisory consistency check can recognize a short exact date.
        # Attribution is exclusively the declared in-range inventory index;
        # neither coercion nor an any-source fallback can promote a mismatch.
        source_full_string = bool(
            nsq and idx is not None and 0 <= idx < len(norm_sources)
            and nsq in norm_sources[idx])
        source_verbatim = bool(
            len(nsq) >= AUDIT_EVIDENCE_MIN_CHARS and source_full_string)
        quote_verbatim = bool(nq) and nq in norm_prose
        quote_verified = quote_verbatim and not quote_fragment
        source_verified = source_verbatim and not source_fragment
        dates = _audit_date_keys(quote)
        if (kind in AUDIT_ADVISORY_KINDS and quote_verbatim
                and source_full_string):
            source_dates = _audit_date_keys(sq)
            if (dates and source_dates
                    and not _audit_date_keys_overlap(dates, source_dates)):
                invalid_reasons.append("advisory_date_mismatch")

        evidence_invalid = bool(invalid_reasons)
        note_invalid(field, kind, invalid_reasons)
        blocking = bool(factual and source_verified and quote_verified
                        and not evidence_invalid)
        rec = {"field": field,
               "quote": quote.strip()[:AUDIT_QUOTE_MAX_CHARS],
               "source_index": idx, "kind": kind,
               "source_quote": (sq.strip()[:AUDIT_QUOTE_MAX_CHARS]
                                if sq else ""),
               "source_quote_verified": source_verified,
               "quote_verified": quote_verified,
               "blocking": blocking}
        if evidence_invalid:
            rec["evidence_invalid"] = invalid_reasons
        if kind in AUDIT_ADVISORY_KINDS:
            rec["advisory"] = True
            if dates and _AUDIT_ATTRIBUTION_RE.search(quote):
                rec["advisory_reason"] = "report_date_attribution"
            elif _audit_dates_covered_by(dates, published_keys):
                rec["advisory_reason"] = "matches_structured_published"
            else:
                rec["advisory_reason"] = "dateline_only_unsupported_precision"
        out.append(rec)
        if dates:
            key = (kind, nq, tuple(sorted(dates, key=repr)), idx)
            dedup_groups.setdefault(key, []).append(len(out) - 1)
    # Dedup only after every entry has independent verification/eligibility.
    # Keep the first verified blocking member as the group's single blocking
    # representative; an unverified primary must never hide a later verified
    # member, and additional verified restatements must not inflate counts.
    for indexes in dedup_groups.values():
        if len(indexes) < 2:
            continue
        primary = indexes[0]
        blocking_member = next(
            (i for i in indexes if out[i]["blocking"]), None)
        for i in indexes[1:]:
            out[i]["duplicate_of"] = primary
            if i != blocking_member:
                out[i]["blocking"] = False
    return out


def chronology_audit_violations(out, rec, add_cost, info=None,
                                parent_ctx=""):
    """CASCADE semantic chronology audit (cheap model, PAID).

    One PM.call_chronology_audit ("mimo", bounded 12,000-token
    minimal-reasoning adapter -- NOT the 24,000-token generation lane) call
    over the record's visible prose and the numbered source inventory
    (record kept sources plus, for ADM1, the chronology_parent_context(parent)
    text appended as a further numbered
    entry -- matching the deterministic gate/writer context as closely as
    the audit inventory can). Both 8,000 and 12,000 low-effort ceilings were
    observed exhausted, so minimal reasoning plus concise, output-bounded
    final-JSON instructions address truncation without raising the hard
    ceiling. Returns accepted violation dicts (each with `blocking`;
    dateline-class kinds are advisory and never block).
    `add_cost(Decimal)` is called immediately after each provider call
    returns (before any parsing, same as the other paid lanes); every
    attempt's cost is accounted, including malformed replies. One bounded
    retry on a malformed/empty/TRUNCATED audit reply only (never on a
    transport failure or unknown charge, where the charge state is
    unknown). A reply is treated as truncated when the raw provider
    finish_reason is "length", or -- when no finish_reason is reported --
    when usage output_tokens reach the adapter ceiling; a parseable but
    provider-truncated reply is NEVER accepted as clean. `info` always
    records `audit_status` (ok / malformed_reply / transport_failure /
    unknown_charge), the last attempt's `status`/`usage`/`finish_reason`,
    `attempts`, and COST total for the audit. Non-ok outcomes return []
    (never crash); whether a non-ok audit blocks a write is the CALLER's
    decision -- audit-required lanes (CASCADE9) MUST treat any non-ok
    audit_status as non-clean (fail closed), and the chronology sweep
    reports/exits nonzero on it. Callers route blocking violations to the
    bounded grounding retry; advisory and low-confidence entries are logged
    and never block."""
    if info is None:
        info = {}
    kept_lines, source_texts = _chronology_inventory(rec, parent_ctx)
    # Structured `published` date keys of the writer-visible kept sources,
    # used only to annotate advisory dateline-class entries whose asserted
    # date equals a structured published date (annotation, never a gate).
    published_keys = set()
    kept_sources, _dropped = CR.relevant_claims(rec or {})
    for s in kept_sources:
        if isinstance(s, dict):
            published_keys |= CR._chrono_full_dates(
                str(s.get("published") or ""))
    prose = _audit_norm(CR._chrono_norm_text(" \n ".join(
        str(out.get(k) or "") for k in VISIBLE_FIELDS)))
    user = (f"{_CHRONOLOGY_AUDIT_PROMPT}\n\nDOSSIER PROSE:\n{prose}\n\n"
            f"SOURCE INVENTORY:\n" + "\n".join(kept_lines))
    total_cost = Decimal("0")
    usages = []
    attempts = 0
    # Bounded: initial attempt + ONE retry on malformed/empty only.
    for attempt in (1, 2):
        attempts = attempt
        try:
            res = PM.call_chronology_audit("mimo",
                                           _CHRONOLOGY_AUDIT_SYSTEM, user)
        except Exception as ex:
            info.update(status=f"transport_failure:{type(ex).__name__}",
                        audit_status="transport_failure",
                        attempts=attempts,
                        cost_usd=str(total_cost),
                        reason=str(ex)[:300])
            return []
        usage = res.get("usage") or {}
        usages.append(usage)
        if usage.get("cost_usd") is None:
            info.update(status="unknown_charge",
                        audit_status="unknown_charge",
                        attempts=attempts,
                        cost_usd=str(total_cost), usage=usage)
            return []
        add_cost(Decimal(str(usage["cost_usd"])))  # before parsing
        total_cost += Decimal(str(usage["cost_usd"]))
        parsed = None
        finish_reason = None
        try:
            raw = json.loads(res["raw_response"])
            choice0 = (raw.get("choices") or [{}])[0]
            if isinstance(choice0, dict):
                finish_reason = choice0.get("finish_reason")
                content = (choice0.get("message") or {}).get("content") or ""
            else:
                content = ""
        except Exception:
            content = ""
        if finish_reason is None:
            finish_reason = res.get("finish_reason")
        # Provider truncation: never accept a parseable-but-cut-off reply as
        # clean. Primary signal is the raw finish_reason; when the provider
        # reports none, fall back to usage output_tokens at the ceiling.
        out_tokens = usage.get("output_tokens")
        truncated = (finish_reason == "length") or (
            finish_reason is None and isinstance(out_tokens, int)
            and out_tokens >= PM.AUDIT_MAX_TOKENS)
        if content:
            try:
                parsed = json.loads(content)
            except Exception:
                m = re.search(r"\{.*\}", content, re.S)
                if m:
                    try:
                        parsed = json.loads(m.group(0))
                    except Exception:
                        parsed = None
        if (not truncated and isinstance(parsed, dict)
                and isinstance(parsed.get("violations"), list)):
            invalid_evidence = []
            violations = _accept_chronology_audit(
                parsed["violations"], source_texts, prose, published_keys,
                invalid_evidence)
            if invalid_evidence:
                # Invalid evidence or schema is a malformed AUDIT ATTEMPT,
                # never an ok/clean result. Use the same single bounded retry
                # and cost accounting as other malformed/truncated replies.
                info.update(status="malformed_reply:evidence_invalid",
                            usage=usage, evidence_invalid=invalid_evidence)
                if finish_reason is not None:
                    info["finish_reason"] = finish_reason
                info.pop("truncated", None)
                if attempt == 2:
                    info.update(audit_status="malformed_reply",
                                attempts=attempts,
                                cost_usd=str(total_cost))
                    return []
                continue
            info["usage"] = usage
            info.update(status="ok", audit_status="ok",
                        attempts=attempts, cost_usd=str(total_cost))
            # A successful bounded retry supersedes earlier truncation
            # metadata; persisting it would misrepresent a clean final reply.
            info.pop("finish_reason", None)
            info.pop("truncated", None)
            info.pop("evidence_invalid", None)
            info["n_violations"] = len(violations)
            info["n_blocking"] = sum(1 for v in violations if v.get("blocking"))
            info["n_advisory"] = sum(
                1 for v in violations if v.get("advisory"))
            if attempts > 1:
                info["retried"] = True
            return violations
        # malformed/empty/truncated reply: one bounded retry, then non-clean.
        info.update(status=("malformed_reply:truncated" if truncated
                            else "malformed_reply"), usage=usage)
        if finish_reason is not None:
            info["finish_reason"] = finish_reason
        if truncated:
            info["truncated"] = True
        if attempt == 2:
            info.update(audit_status="malformed_reply",
                        attempts=attempts, cost_usd=str(total_cost))
            return []
    info.update(audit_status="malformed_reply", attempts=attempts,
                cost_usd=str(total_cost))
    return []


def build_grounding_correction(problems, violations=()):
    """The GROUNDING CORRECTION feedback block appended to the user prompt for
    the bounded grounding retry: lists the flagged dates (with the nearest
    source date where the deterministic gate found one) and any blocking audit
    violation quotes."""
    lines = ["GROUNDING CORRECTION — the previous answer contained dates or "
             "chronology claims not grounded in the source inventory:"]
    for p in (problems or []):
        if "stage1_chronology:" in str(p):
            lines.append("  - " + str(p))
    for v in (violations or []):
        if not isinstance(v, dict) or not v.get("blocking"):
            continue
        lines.append(
            f"  - {v.get('kind')}: dossier quote '{v.get('quote')}' vs "
            f"source quote '{v.get('source_quote')}'")
    lines.append(
        "For each flagged date: cite the source that states it (with that "
        "source's exact date), reduce the date to the precision the source "
        "gives, or drop the date. Never turn a publication dateline into an "
        "event date, never assert a causality or ordering a source does not "
        "state, and attach each procedural step to the decision it answers. "
        "Keep every other claim; output ONLY the complete JSON object.")
    return "\n".join(lines)


def chronology_retry_call(user, grounding_block, e, total):
    """CASCADE-8 bounded grounding retry: ONE feedback generation call with the
    GROUNDING CORRECTION block appended to the user prompt, cost-accounted
    immediately (same pattern as no_json_retry_call / leak_repair_cost_usd).
    Returns (out_or_None, content, total). The caller re-runs the full chain
    on out; there is never a second feedback retry (cap = 2 attempts total)."""
    retry_user = user + "\n\n" + grounding_block
    try:
        res = PM.call_v4_cascade("mimo", CR.SYSTEM, retry_user)
    except Exception as ex:
        e["chronology_retry_error"] = f"{type(ex).__name__}: {ex}"
        e["chronology_retry_status"] = "gap_transport_retry_failed"
        return None, "", total
    usage = res.get("usage") or {}
    cost = usage.get("cost_usd")
    if cost is None:
        e["chronology_retry_status"] = "unknown_charge"
        return None, "", total
    total += Decimal(str(cost))
    delta = Decimal(str(cost))
    e["cost_usd"] = str(Decimal(str(e.get("cost_usd", "0"))) + delta)
    e["chronology_retry_cost_usd"] = str(
        Decimal(str(e.get("chronology_retry_cost_usd", "0"))) + delta)
    e["chronology_retry_usage"] = usage
    try:
        raw = json.loads(res["raw_response"])
        content = ((raw.get("choices") or [{}])[0].get("message") or {}
                   ).get("content") or ""
    except Exception as ex:
        e["chronology_retry_error"] = f"{type(ex).__name__}: {ex}"
        e["chronology_retry_status"] = "gap_transport_retry_failed"
        return None, "", total
    out = parse_generation_json(content)
    e["chronology_retry_status"] = "ok" if out is not None else "no_json"
    return out, content, total


def grounding_retry_call(user, rec, parent_summ, problems, violations, e, total):
    """One bounded grounding regeneration attempt (feedback block built from
    the flagged stage1_chronology problems and/or blocking audit violations).
    Returns (out_or_None, content, total); never writes."""
    block = build_grounding_correction(problems, violations)
    return chronology_retry_call(user, block, e, total)


def persist_rejected(e, out, stage, problems):
    """Persist a rejected attempt: generated blind fields (when present)
    + failing stage/problems, so gate-only failures can be remediated/
    audited later (CASCADE-2 discarded this text). CASCADE-5 (2026-12-20)
    also persists the generated VISIBLE fields additively (summary,
    tangentialFactors, localsOnly, outOfScopeNotes): stage-1 prose failures
    were undiagnosable CASCADE-2..4-era because only the problem strings,
    not the triggering visible text, survived. Additive keys only --
    written-record/manifest consumers are unaffected. CASCADE-6 also
    persists blindSourceSummaries when present."""
    e["status"] = "rejected"
    e["stage"] = stage
    e["problems"] = problems
    persisted = {k: out.get(k) for k in BLIND_FIELDS if out.get(k) is not None}
    if out.get("blindSourceSummaries") is not None:
        persisted["blindSourceSummaries"] = out.get("blindSourceSummaries")
    if persisted:
        e["rejected_blind_fields"] = persisted
    visible = {k: out.get(k) for k in VISIBLE_FIELDS if out.get(k) is not None}
    if visible:
        e["rejected_visible_fields"] = visible
    return e


def _balanced_objects(text):
    """String-aware (escape-tracking) scan for closed {...} objects.
    Yields candidate substrings for each top-level closed object, in
    order. Truncated/mid-string content yields nothing."""
    depth = start = 0
    in_str = esc = False
    out = []
    for i, ch in enumerate(text or ""):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            if depth:
                depth -= 1
                if depth == 0:
                    out.append(text[start:i + 1])
    return out


def _try_parse_object(cand):
    """Bounded safe repairs for a CLOSED object candidate, in order:
    strict json.loads; json.loads(strict=False) (raw control chars in
    strings); trailing-comma removal then strict=False retry. Returns
    the parsed dict or None. No repair invents missing keys."""
    for loader in (lambda s: json.loads(s),
                   lambda s: json.loads(s, strict=False)):
        try:
            obj = loader(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    repaired = re.sub(r",\s*([}\]])", r"\1", cand)
    if repaired != cand:
        for loader in (lambda s: json.loads(s),
                       lambda s: json.loads(s, strict=False)):
            try:
                obj = loader(repaired)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
    return None


def parse_generation_json(content):
    """Parse a generation reply into a dossier dict, CASCADE-5 hardened.

    Tries strict JSON first (whole content, then greedy {.*}), then the
    string-aware balanced scan with bounded safe repairs (strict=False,
    trailing-comma removal) for closed objects. Acceptance is STRICT:
    the parsed dict must carry all eight required fields as strings;
    truncated/mid-string/missing-key/tool-echo content returns None
    (caller records gap_no_json and, under CASCADE-5, may make the one
    bounded no-JSON generation retry). Full stage1->stage2->gate
    validation still runs downstream on any returned dict."""
    if not isinstance(content, str) or not content.strip():
        return None
    candidates = []
    text = content.strip()
    candidates.append(text)
    m = re.search(r"\{.*\}", text, re.S)
    if m and m.group(0) != text:
        candidates.append(m.group(0))
    for cand in candidates:
        try:
            obj = json.loads(cand)
        except Exception:
            obj = None
        if isinstance(obj, dict) and all(
                isinstance(obj.get(k), str) for k in _REQUIRED_FIELDS):
            return obj
    for cand in _balanced_objects(text):
        obj = _try_parse_object(cand)
        if obj is not None and all(
                isinstance(obj.get(k), str) for k in _REQUIRED_FIELDS):
            return obj
    return None


def _is_vis_anon_only(problems):
    """True iff every stage-1 problem is a VIS_ANON (blind vocabulary in
    visible text) failure — the only shape routed to the deanon repair
    lane. Mixed problems never route."""
    if not problems:
        return False
    return all("blind vocabulary in visible text" in str(p) for p in problems)


def _deanon_provider(system, user, usage_sink=None):
    """Injected provider for fix_record_deanon (CASCADE-5 review fix):
    one bounded PM.call_v4_cascade call, content parsed to a dict, usage
    (incl. cost_usd) returned so the caller cost-accounts every call.
    Raises on transport/parse failure (caller records it distinctly).
    Final safety review (P1-2): the usage sink is updated IMMEDIATELY
    after the (paid) provider call returns, BEFORE any raw_response/
    JSON/content parsing -- a parse failure can therefore never let
    spend escape the caller's total/cap accounting."""
    res = PM.call_v4_cascade("mimo", system, user)
    usage = res.get("usage") or {}
    if usage_sink is not None:
        usage_sink.update(usage)
    raw = json.loads(res["raw_response"])
    content = ((raw.get("choices") or [{}])[0].get("message") or {}
               ).get("content") or ""
    # deanon replies carry only the visible keys: accept the strict/
    # greedy object parse here (full re-validation happens downstream).
    try:
        parsed = json.loads(content)
    except Exception:
        m = re.search(r"\{.*\}", content, re.S)
        parsed = json.loads(m.group(0)) if m else None
    if not isinstance(parsed, dict):
        raise ValueError("deanon provider: no JSON object in reply")
    if not all(isinstance(parsed.get(k), str)
               for k in VISIBLE_FIELDS if k in parsed):
        raise ValueError("deanon provider: non-string visible values")
    return parsed, usage


def no_json_retry_call(user, e, total):
    """CASCADE-5 bounded no-JSON retry (review fix): one extra generation
    attempt with the no-tool-call contract. Returns (out_or_None,
    content, total). On transport/parse exception the error is persisted
    on e distinctly (no_json_retry_error/status) -- never silently
    swallowed into an ordinary gap_no_json."""
    retry_user = (user + "\n\nReturn only the complete "
                  "JSON object. Do not call any tool "
                  "and emit no tool-call markup.")
    try:
        res2 = PM.call_v4_cascade("mimo", CR.SYSTEM, retry_user)
    except Exception as ex:
        e["no_json_retry_error"] = f"{type(ex).__name__}: {ex}"
        e["no_json_retry_status"] = "gap_transport_retry_failed"
        return None, "", total
    usage2 = res2.get("usage") or {}
    cost2 = usage2.get("cost_usd")
    if cost2 is not None:
        total += Decimal(str(cost2))
        e["cost_usd"] = str(Decimal(str(e.get("cost_usd", "0")))
                            + Decimal(str(cost2)))
        e["retry_usage"] = usage2
    try:
        raw2 = json.loads(res2["raw_response"])
        content2 = ((raw2.get("choices") or [{}])[0].get("message")
                    or {}).get("content") or ""
    except Exception as ex:
        e["no_json_retry_error"] = f"{type(ex).__name__}: {ex}"
        e["no_json_retry_status"] = "gap_transport_retry_failed"
        return None, "", total
    return parse_generation_json(content2), content2, total


def vis_anon_repair(out, kind, rec, countries, add_cost):
    """Deanon repair lane ported from tools/consolidate_record.py: when
    EVERY stage-1 problem is VIS_ANON, rewrite the visible fields via
    tools/fix_blind_vocab_llm.fix_record_deanon (model rewrite, digits/
    length guards there) with the REAL parent name (never the fixer's
    itself-VIS_ANON default), then let the caller re-run the FULL
    validator chain. Returns (new_out, info) on a usable rewrite else
    (None, info). Mixed problems never reach here (routing is the
    caller's _is_vis_anon_only gate). COST-ACCOUNTED (review fix): the
    fixer runs through the injected _deanon_provider (PM.call_v4_cascade),
    and every call's usage cost is passed to add_cost and recorded in
    info -- the lane remains one bounded call."""
    import fix_blind_vocab_llm as FV  # noqa: E402 (tools/ on sys.path)
    iso = str(rec.get("iso3") or "")
    if kind == "country":
        parent_name = str(rec.get("name") or "")
    else:
        parent_name = str((countries.get(iso) or {}).get("name") or "")
    info = {"vis_anon_repair": True, "parent_name": parent_name}
    _usage = {}

    def _provider(system, user):
        # closure passes the vis_anon_repair _usage sink into the provider
        # so usage is recorded before any parsing (P1-2); fix_record_deanon
        # also updates usage_out from the returned usage on success.
        return _deanon_provider(system, user, usage_sink=_usage)
    try:
        changes, problems = FV.fix_record_deanon(
            out, iso, parent_name=parent_name or None,
            provider=_provider, usage_out=_usage)
    except Exception as ex:
        # single add_cost call site below covers BOTH success and failure
        # exactly once (provider may have sunk usage before raising).
        if _usage.get("cost_usd"):
            add_cost(Decimal(str(_usage["cost_usd"])))
            info["usage"] = _usage
        info["status"] = "transport_failure"
        info["reason"] = f"{type(ex).__name__}: {ex}"
        return None, info
    if _usage:
        info["usage"] = _usage
        if _usage.get("cost_usd"):
            add_cost(Decimal(str(_usage["cost_usd"]))) 
    info["problems"] = problems
    if problems:
        info["status"] = "rejected"
        return None, info
    if not changes:
        info["status"] = "no_changes"
        return None, info
    new_out = dict(out)
    new_out.update(changes)
    info["status"] = "ok"
    info["changed_fields"] = sorted(changes)
    return new_out, info


def _cascade5_classify(entry):
    """CASCADE-5 eligibility class of a latest-persisted entry, or None.
    Only classes CASCADE-5 machinery actually changed are eligible:
    gap_no_json; stage-1 VIS_ANON-only / NATIONAL_DISPLACED /
    META_NARRATIVE / HISTORICAL_OVERREACH; blind_gate /
    blind_gate_repair_failed / blind_gate_post_repair."""
    status = entry.get("status")
    if status == "gap_no_json":
        return "gap_no_json"
    if status != "rejected":
        return None
    stage = entry.get("stage")
    problems = entry.get("problems") or []
    if stage in _CASCADE5_BLIND_STAGES or any(
            "identity leaks" in str(p) or "regex leak-gate" in str(p)
            for p in problems):
        return "blind_gate"
    if _is_vis_anon_only(problems):
        return "VIS_ANON"
    for substr, label in _CASCADE5_PROBLEM_CLASSES:
        if any(substr in str(p) for p in problems):
            return label
    return None


def cascade5_scope(adm1_c3=(), adm1_c4=(), country_c3=()):
    """Runtime-derived CASCADE-5 scope (no hard-coded unit names).

    Latest status per rec_id across CASCADE-3 ADM1, CASCADE-4 ADM1 and
    CASCADE-3 country results (latest attempt wins; a rec_id written in
    CASCADE-4 is excluded even if rejected in CASCADE-3). Includes only
    latest-non-written records whose failure class CASCADE-5 machinery
    changed (see _cascade5_classify). Returns
    {rec_id: entry-with-_cascade5_class}."""
    latest = {}
    for path in adm1_c3:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                latest[e["rec_id"]] = e
    for path in country_c3:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                latest[e["rec_id"]] = e
    for path in adm1_c4:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)  # latest attempt wins
                latest[e["rec_id"]] = e
    scoped = {}
    for rid, e in latest.items():
        if e.get("status") == "written":
            continue
        cls = _cascade5_classify(e)
        if cls is None:
            continue
        entry = dict(e)
        entry["_cascade5_class"] = cls
        scoped[rid] = entry
    return scoped


def apply_write(kind, rec_id, out):
    with open(ROOT / "data" / ".apply.lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            if kind == "country":
                pth = ROOT / "data" / "countries.json"
                D = load_stable(pth)
                tgt = D[rec_id]
            else:
                pth = ROOT / "data" / "admin1.json"
                D = load_stable(pth)
                tgt = D[rec_id]
            for k in FIELDS:
                if out.get(k) is not None:
                    tgt[k] = out[k]
            # CASCADE-6: atomically write the re-derived blind mirror
            # with its dossier (never the stale pre-regen list).
            if out.get("blindSourceSummaries") is not None:
                tgt["blindSourceSummaries"] = out["blindSourceSummaries"]
            tgt.pop("displaySummary", None)
            tmp = pth.with_suffix(".tmp")
            tmp.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(pth)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def process_record(rec, kind, rec_id, entry_sweep, countries, admin1, total):
    """Generate, gate, repair and write ONE record (the cascade write-loop
    body). Returns (e, total). CASCADE-8 additions: the bounded grounding
    retry on stage1_chronology problems and high-confidence semantic-audit
    violations (one feedback generation call carrying the GROUNDING
    CORRECTION block; max 2 attempts total) and the semantic chronology audit
    net on forced lanes (blocking only when a violation quotes the conflict
    source verbatim; low-confidence entries are logged and never block)."""
    before = {k: len(str(rec.get(k) or "")) for k in FIELDS}
    before_fields = {k: rec.get(k) for k in FIELDS}
    parent_summ = ""
    parent_ctx = ""
    if kind == "admin1":
        _parent_rec = countries.get(rec.get("iso3"))
        parent_summ = str((_parent_rec or {}).get("summary") or "")
        parent_ctx = CR.chronology_parent_context(_parent_rec)
    user = CR.build_user(rec, parent_summ)
    e = {"kind": kind, "rec_id": rec_id, "name": rec.get("name"),
         "sweep_verdict": entry_sweep.get("verdict"),
         "sweep_confidence": (entry_sweep.get("parsed") or {}).get("confidence"),
         "before_chars": before, "before_fields": before_fields}
    try:
        # CASCADE-3+ uses the raised-token cascade call (24,000);
        # CASCADE-2/base lanes keep call_v4 (16,000) unchanged.
        res = (PM.call_v4_cascade("mimo", CR.SYSTEM, user)
               if (FORCED_SUFFIX or CASCADE3 or CASCADE4 or CASCADE5) else PM.call_v4("mimo", CR.SYSTEM, user))
        usage = res.get("usage") or {}
        cost = usage.get("cost_usd")
        if cost is None:
            e.update({"status": "gap_unknown_charge", "usage": usage})
        else:
            total += Decimal(str(cost)); e["cost_usd"] = str(cost); e["usage"] = usage
            raw = json.loads(res["raw_response"])
            content = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            if FORCED_SUFFIX or CASCADE5:
                out = parse_generation_json(content)
            else:
                out = None
                try:
                    m = re.search(r"\{.*\}", content, re.S)
                    out = json.loads(m.group(0)) if m else None
                except json.JSONDecodeError:
                    # prose braces / trailing commas: last well-formed balanced object
                    cand = None; depth = start = 0
                    for i, ch in enumerate(content):
                        if ch == '{':
                            if depth == 0: start = i
                            depth += 1
                        elif ch == '}':
                            depth -= 1
                            if depth == 0 and start is not None: cand = content[start:i+1]
                    if cand:
                        try: out = json.loads(cand)
                        except json.JSONDecodeError: out = None
            if out is None and (FORCED_SUFFIX or CASCADE5) and total < FORCED_MAX_USD:
                # CASCADE-5 bounded no-JSON retry (max 2 generation
                # attempts total, ONLY when no JSON object was
                # parsed): tool-echo/truncation class. Cost-
                # accounted; no retry loop for other failure
                # classes. Truncated content still fails strict
                # acceptance if the retry also yields no object.
                out_r, content_r, total = no_json_retry_call(
                    user, e, total)
                if out_r is not None:
                    out = out_r
                elif content_r:
                    content = content_r
            if out is None:
                if e.get("no_json_retry_error"):
                    e.update({"status": "gap_transport_retry_failed",
                              "content_head": content[:500],
                              "content_tail": content[-500:]})
                else:
                    e.update({"status": "gap_no_json", "content_head": content[:500], "content_tail": content[-500:]})
            else:
                # Stage-tagged chain (semantics identical to the
                # CASCADE-2 short-circuit order): stage1
                # valid_summary/validate_output, stage2 length
                # collapse, stage3 blind_gate.
                problems = pre_gate_problems(out, rec, parent_ctx)
                stage = "pre_gate"
                bss_derived = None
                _cascade_lane = bool(FORCED_SUFFIX or CASCADE3 or CASCADE4
                                     or CASCADE5)
                chronology_retried = False
                if (problems and stage == "pre_gate" and _cascade_lane
                        and any(str(p).startswith("stage1_chronology:")
                                for p in problems)):
                    # CASCADE-8 bounded grounding retry (<=2 attempts total):
                    # one feedback generation with the GROUNDING CORRECTION
                    # block listing the flagged dates + nearest source date,
                    # then the full chain re-runs on the new candidate. A
                    # still-failing retry flows to persist_rejected as a gap
                    # (no partial write, record text left untouched).
                    out_r, content_r, total = grounding_retry_call(
                        user, rec, parent_ctx, problems, [], e, total)
                    chronology_retried = True
                    e.setdefault("chronology_retry", {})["trigger"] = \
                        "stage1_chronology"
                    if out_r is not None:
                        out = out_r
                        problems = pre_gate_problems(out, rec, parent_ctx)
                        stage = "pre_gate"
                    elif content_r:
                        content = content_r
                if not problems and FORCED_SUFFIX:
                    # CASCADE-8 semantic chronology audit net (the Missouri
                    # ordering/attribution class the deterministic gate cannot
                    # see). Blocking ONLY when a violation quotes the
                    # conflicting source verbatim and the dossier quote is
                    # verbatim in the prose; anything else is logged on the
                    # manifest entry and never blocks a write.
                    # CASCADE-9 fail-closed hardening: (a) the audit
                    # inventory includes chronology_parent_context(parent)
                    # for ADM1; (b) a blocking violation routes to the
                    # bounded grounding retry, and if that retry returns
                    # None (transport / unknown charge / no-JSON) the
                    # record is rejected with problems+stage set so the
                    # ORIGINAL (just-flagged) output can never reach
                    # apply_write; (c) retry output is RE-AUDITED within
                    # the same bounded total-attempt budget -- still
                    # blocking => reject with no write; (d) in an
                    # audit-required lane (AUDIT_REQUIRED / CASCADE9) a
                    # non-ok audit (malformed/transport/unknown charge
                    # after the bounded audit retry) is non-clean and
                    # never writes.
                    audit_info = {}

                    def _aacc(_c, _e=e):
                        nonlocal total
                        total += _c
                        _e["chronology_audit_cost_usd"] = str(
                            Decimal(_e.get("chronology_audit_cost_usd", "0"))
                            + _c)
                    violations = chronology_audit_violations(
                        out, rec, _aacc, audit_info, parent_ctx)
                    e["chronology_audit"] = audit_info
                    if violations:
                        e["chronology_audit_violations"] = violations
                    blocking = [v for v in violations if v.get("blocking")]
                    if AUDIT_REQUIRED and audit_status_category(
                            audit_info) != "ok":
                        problems = [
                            "stage1_chronology_audit:"
                            f"audit_nonclean:{audit_status_category(audit_info)}"]
                        stage = "chronology_audit"
                    elif blocking:
                        if not chronology_retried:
                            out_r, content_r, total = grounding_retry_call(
                                user, rec, parent_ctx, [], blocking, e, total)
                            chronology_retried = True
                            e.setdefault("chronology_retry", {})["trigger"] = \
                                "chronology_audit"
                            if out_r is None:
                                # Fail closed: the retry failed (transport,
                                # unknown charge, or no-JSON). The
                                # pre-retry output was just called blocking
                                # by a verified audit; it must NEVER reach
                                # apply_write. Non-empty problems + stage
                                # route it to persist_rejected below.
                                problems = [
                                    "stage1_chronology_audit:"
                                    f"retry_failed:{e.get('chronology_retry_status', 'no_output')}"
                                ] + [
                                    f"stage1_chronology_audit:{v.get('kind')}: "
                                    f"dossier quote '{v.get('quote')}' vs source "
                                    f"quote '{v.get('source_quote')}'"
                                    for v in blocking]
                                stage = "chronology_audit"
                                if content_r:
                                    content = content_r
                            else:
                                out = out_r
                                problems = pre_gate_problems(
                                    out, rec, parent_ctx)
                                stage = "pre_gate"
                                if not problems:
                                    # Re-audit the retry output within the
                                    # same bounded total-attempt budget
                                    # (retry budget is now spent): still
                                    # blocking, or a non-ok required
                                    # audit, rejects with no write.
                                    reaudit_info = {}
                                    reaudit = chronology_audit_violations(
                                        out, rec, _aacc, reaudit_info,
                                        parent_ctx)
                                    e["chronology_audit_reaudit"] = reaudit_info
                                    if reaudit:
                                        e.setdefault(
                                            "chronology_audit_violations",
                                            []).extend(reaudit)
                                    re_blocking = [v for v in reaudit
                                                   if v.get("blocking")]
                                    if re_blocking:
                                        problems = [
                                            f"stage1_chronology_audit:{v.get('kind')}: "
                                            f"dossier quote '{v.get('quote')}' vs source "
                                            f"quote '{v.get('source_quote')}'"
                                            for v in re_blocking]
                                        stage = "chronology_audit"
                                    elif AUDIT_REQUIRED and \
                                            audit_status_category(
                                                reaudit_info) != "ok":
                                        problems = [
                                            "stage1_chronology_audit:"
                                            f"audit_nonclean:{audit_status_category(reaudit_info)}"]
                                        stage = "chronology_audit"
                        else:
                            # retry budget spent: a blocking audit finding
                            # after the deterministic retry is a gap, never a
                            # write of an ungrounded chronology.
                            problems = [
                                f"stage1_chronology_audit:{v.get('kind')}: "
                                f"dossier quote '{v.get('quote')}' vs source "
                                f"quote '{v.get('source_quote')}'"
                                for v in blocking]
                            stage = "chronology_audit"
                if FORCED_SUFFIX and not problems:
                    # CASCADE-6: re-derive blindSourceSummaries
                    # from the CURRENT post-screen sources and
                    # gate it together with the dossier. Derive
                    # failure = reject (never write stale mirrors).
                    def _dacc(_c, _e=e):
                        nonlocal total
                        total += _c
                        _e["blind_source_derive_cost_usd"] = str(
                            Decimal(_e.get("blind_source_derive_cost_usd", "0")) + _c)
                    bss_derived, bss_info = derive_blind_source_summaries(rec, _dacc)
                    e["blind_source_derive"] = bss_info
                    if bss_derived is None:
                        problems = [f"stage_blind_source_derive:{bss_info.get('status')}"]
                        stage = "blind_source_derive"
                    else:
                        out = dict(out)
                        out["blindSourceSummaries"] = bss_derived
                if not problems:
                    problems = blind_gate(out, kind, rec,
                                          countries, admin1)
                    stage = "blind_gate"
                if FORCED_SUFFIX and not problems:
                    # check_blind banned-vocab scan over the full
                    # blind surface (incl. blindSourceSummaries):
                    # a hit routes to the SAME one-attempt leak
                    # repair lane below (stage blind_gate), whose
                    # re-gate re-runs this scan (check_blind_problems).
                    problems = check_blind_problems(out, kind, rec_id)
                    if problems:
                        stage = "blind_gate"
                remediated = None  # leak-lane remediation marker only
                vis_anon_remediated = None  # distinct marker (review fix)
                if problems and stage == "pre_gate" and CASCADE5 and _is_vis_anon_only(problems):
                    # VIS_ANON-only deanon lane (CASCADE-5): model
                    # rewrite via fix_record_deanon, then re-run the
                    # FULL chain. Mixed problems never route here.
                    def _vacc(_c, _e=e):
                        nonlocal total
                        total += _c
                        _e["vis_anon_repair_cost_usd"] = str(
                            Decimal(_e.get("vis_anon_repair_cost_usd", "0"))
                            + _c)
                    fixed_v, info_v = vis_anon_repair(
                        out, kind, rec, countries, _vacc)
                    e["vis_anon_repair"] = info_v
                    if fixed_v is not None:
                        problems2 = pre_gate_problems(fixed_v, rec, parent_ctx)
                        if not problems2:
                            problems2 = blind_gate(
                                fixed_v, kind, rec, countries, admin1)
                        if not problems2:
                            problems2 = check_blind_problems(
                                fixed_v, kind, rec_id)
                        if not problems2:
                            vis_anon_remediated = fixed_v
                            problems = []
                            out = fixed_v
                        else:
                            problems = problems2
                            stage = "vis_anon_post_repair"
                    else:
                        stage = "vis_anon_repair_failed"
                if problems and stage == "blind_gate" and (FORCED_SUFFIX or CASCADE3 or CASCADE4 or CASCADE5):
                    # Gate-only failure: one existing-lane leak
                    # repair pass over the leaking blind fields,
                    # then re-run the FULL chain + gate. True
                    # leaks still reject if remediation fails.
                    def _acc(_c, _e=e):
                        nonlocal total
                        total += _c
                        _e["leak_repair_cost_usd"] = str(
                            Decimal(_e.get("leak_repair_cost_usd", "0"))
                            + _c)
                    fixed, info = gate_only_leak_repair(
                        out, kind, rec, countries, admin1, _acc)
                    e["leak_repair"] = info
                    if fixed is not None:
                        problems2 = pre_gate_problems(fixed, rec, parent_ctx)
                        if not problems2:
                            problems2 = blind_gate(
                                fixed, kind, rec, countries, admin1)
                        if not problems2:
                            problems2 = check_blind_problems(
                                fixed, kind, rec_id)
                        if not problems2:
                            remediated = fixed
                            problems = []
                            out = fixed
                        else:
                            problems = problems2
                            stage = "blind_gate_post_repair"
                    else:
                        stage = "blind_gate_repair_failed"
                if problems:
                    # Persist the generated blind fields + failing
                    # stage/problems (additive; written-record
                    # consumers unaffected). CASCADE-2 discarded
                    # this text.
                    persist_rejected(e, out, stage, problems)
                else:
                    apply_write(kind, rec_id, out)
                    # refresh local snapshot for subsequent blind gates
                    _snap_fields = FIELDS + (("blindSourceSummaries",) if FORCED_SUFFIX else ())
                    if kind == "country":
                        countries[rec_id].update({k: out.get(k) for k in _snap_fields if out.get(k) is not None})
                    else:
                        admin1[rec_id].update({k: out.get(k) for k in _snap_fields if out.get(k) is not None})
                    e.update({"status": "written",
                              "after_chars": {k: len(str(out.get(k) or "")) for k in FIELDS},
                              "changes": f"regenerated {sum(1 for k in FIELDS if out.get(k))} fields"})
                    if FORCED_SUFFIX:
                        e["blind_source_summaries_n"] = len(out.get("blindSourceSummaries") or [])
                        e["blind_source_summaries_claims"] = len(_blind_source_claims(rec))
                    if remediated is not None:
                        e["leak_repair_remediated"] = True
                    if vis_anon_remediated is not None:
                        e["vis_anon_repair_remediated"] = True
    except Exception as ex:
        e.update({"status": f"gap_transport: {type(ex).__name__}: {ex}"})
    return e, total


def main():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(__import__("os").getpid()))
    sweep = json.loads(SWEEP_AGG.read_text(encoding="utf-8"))
    flagged = [r for r in sweep["records"] if r.get("verdict") in FLAGGED]
    # Country mode: countries (ADM0) only. ADM1 mode: admin1 only.
    flagged = [r for r in flagged
               if r.get("kind") == ("admin1" if ADM1 else "country")]
    # Forced inclusions (England-fix redo): purge subjects whose dossier
    # cited a dead source must be re-consolidated even if their verdict is
    # OK/GAP — their text is stale/broken, not merely thin.
    purge_path = HERE / "research" / "dead-purge.json"
    if purge_path.exists() and not ADM1:
        flagged_ids = {(r["kind"], r["rec_id"]) for r in flagged}
        for p in json.loads(purge_path.read_text(encoding="utf-8")):
            if "countries" not in str(p.get("file", "")):
                continue  # all-countries run: ADM1 deferred
            kind = "country"
            if (kind, p["rec_id"]) not in flagged_ids:
                flagged.append({"kind": kind, "rec_id": p["rec_id"],
                                "name": p.get("name"), "verdict": "OK",
                                "parsed": {"forced_purge": True}})
                flagged_ids.add((kind, p["rec_id"]))
    mech_path = HERE / "research" / "mechanical-flags-20261130.json"
    if mech_path.exists() and not ADM1:
        flagged_ids = {(r["kind"], r["rec_id"]) for r in flagged}
        for mp in json.loads(mech_path.read_text(encoding="utf-8")):
            if "countries" not in str(mp.get("file", "")):
                continue  # all-countries run: ADM1 deferred
            kind = "country"
            if (kind, mp["rec_id"]) not in flagged_ids:
                flagged.append({"kind": kind, "rec_id": mp["rec_id"],
                                "name": mp.get("name"), "verdict": "THIN",
                                "parsed": {"forced_mechanical": mp.get("reasons", [])}})
                flagged_ids.add((kind, mp["rec_id"]))
    # Bottom-up: alphabetical by record id.
    flagged.sort(key=lambda r: str(r.get("rec_id")))
    if ADM1:
        only = sys.argv[1].split(":", 1)[1] if sys.argv[1].startswith("adm1:") else None
    else:
        only = sys.argv[1] if len(sys.argv) > 1 else None
    if only:
        flagged = [r for r in flagged if r["rec_id"] == only]
    if FORCED_SUFFIX:
        # Scope: explicit forced-inclusion key list (generalized
        # forced lane: CASCADE-6 / CASCADE-7)
        # downstream regeneration). Records are synthesized from the
        # list itself (kind/name/verdict/reasons), filtered to this
        # mode's kind; sweep verdicts are advisory only here (most of
        # the set is sweep-OK -- stale prose/blind, not thin).
        _forced_doc = json.loads(FORCED.read_text(encoding="utf-8"))
        _forced = _forced_doc.get("entries") if isinstance(_forced_doc, dict) else _forced_doc
        _kind = "admin1" if ADM1 else "country"
        flagged = [{"kind": str(e.get("kind") or _kind),
                    "rec_id": e["rec_id"], "name": e.get("name"),
                    "verdict": e.get("sweep_verdict") or f"FORCED_{FORCED_SUFFIX.upper()}",
                    "parsed": {"forced_inclusion_reasons": e.get("reasons") or []}}
                   for e in _forced if str(e.get("kind") or _kind) == _kind]
        flagged.sort(key=lambda r: str(r.get("rec_id")))
        print(f"{FORCED_SUFFIX} scope: forced={len(_forced)} flagged={len(flagged)}", flush=True)
    elif CASCADE5:
        # Scope: runtime-derived (cascade5_scope) latest-non-written
        # records in machinery-changed classes only; CASCADE-4 writes
        # excluded by latest-wins. No hard-coded unit names.
        remainder = cascade5_scope(
            adm1_c3=[CASCADE5_ADM1_CASCADE3],
            adm1_c4=[CASCADE5_ADM1_CASCADE4],
            country_c3=[CASCADE5_COUNTRY_CASCADE3])
        _kind = "admin1" if ADM1 else "country"
        remainder = {rid: e for rid, e in remainder.items()
                     if str(e.get("kind") or _kind) == _kind}
        by_id = {r["rec_id"]: r for r in flagged}
        sweep_by_id = {r["rec_id"]: r for r in sweep["records"]}
        scoped = []
        for _rid, _e in sorted(remainder.items()):
            if _rid in by_id:
                scoped.append(by_id[_rid])
            elif _rid in sweep_by_id:
                scoped.append(sweep_by_id[_rid])
            else:
                scoped.append({"kind": _kind, "rec_id": _rid,
                               "name": _e.get("name"),
                               "verdict": _e.get("sweep_verdict"),
                               "parsed": {"confidence":
                                          _e.get("sweep_confidence")}})
        flagged = scoped
        print(f"cascade5 scope: eligible_remainders={len(remainder)} "
              f"flagged={len(flagged)}", flush=True)
    elif CASCADE4:
        # Scope: justified CASCADE-4 retry subset of the CASCADE-3
        # remainders, derived at runtime from the CASCADE-3 results
        # (no hard-coded unit lists): status gap_no_json, or rejected
        # at stage2_length_collapse. True-leak gate failures and
        # stage-1 prose-validator failures are excluded by design
        # (cascade4-remainder-diagnosis.md).
        remainder = {}
        for _l in CASCADE3_RESULTS.read_text(
                encoding="utf-8").splitlines():
            if not _l.strip():
                continue
            _e = json.loads(_l)
            if _e.get("status") == "gap_no_json" or (
                    _e.get("status") == "rejected"
                    and any("length_collapse" in str(_p)
                            for _p in (_e.get("problems") or []))):
                remainder[_e["rec_id"]] = _e
        by_id = {r["rec_id"]: r for r in flagged}
        sweep_by_id = {r["rec_id"]: r for r in sweep["records"]}
        _kind = "admin1" if ADM1 else "country"
        scoped = []
        for _rid, _e in sorted(remainder.items()):
            if _rid in by_id:
                scoped.append(by_id[_rid])
            elif _rid in sweep_by_id:
                scoped.append(sweep_by_id[_rid])
            else:
                scoped.append({"kind": _kind, "rec_id": _rid,
                               "name": _e.get("name"),
                               "verdict": _e.get("sweep_verdict"),
                               "parsed": {"confidence":
                                          _e.get("sweep_confidence")}})
        flagged = scoped
        print(f"cascade4 scope: cascade3_retry_subset={len(remainder)} "
              f"flagged={len(flagged)}", flush=True)
    elif CASCADE3:
        # Scope derived from the persisted CASCADE-2 results (no
        # hard-coded unit lists): every rejected/gap_no_json rec_id.
        # Sweep entries normally supply kind/verdict; CAM-2 country units
        # that entered via forced/purge lanes (verdict OK in the sweep)
        # are synthesized from their CASCADE-2 result entries.
        remainder = {}
        for _l in CASCADE2_RESULTS.read_text(
                encoding="utf-8").splitlines():
            if not _l.strip():
                continue
            _e = json.loads(_l)
            if _e.get("status") in ("rejected", "gap_no_json"):
                remainder[_e["rec_id"]] = _e
        by_id = {r["rec_id"]: r for r in flagged}
        # Sweep lookup across ALL records (not just flagged) for verdicts.
        sweep_by_id = {r["rec_id"]: r for r in sweep["records"]}
        _kind = "admin1" if ADM1 else "country"
        scoped = []
        for _rid, _e in sorted(remainder.items()):
            if _rid in by_id:
                scoped.append(by_id[_rid])
            elif _rid in sweep_by_id:
                scoped.append(sweep_by_id[_rid])
            else:
                scoped.append({"kind": _kind, "rec_id": _rid,
                               "name": _e.get("name"),
                               "verdict": _e.get("sweep_verdict"),
                               "parsed": {"confidence":
                                          _e.get("sweep_confidence")}})
        flagged = scoped
        print(f"cascade3 scope: cascade2_remainders={len(remainder)} "
              f"flagged={len(flagged)}", flush=True)
    elif CASCADE2:
        base = json.loads(BASE_MANIFEST.read_text(encoding="utf-8"))
        uncovered = {m["rec_id"] for m in base.get("records", [])
                     if m.get("status") != "written"}
        flagged = [r for r in flagged if r["rec_id"] in uncovered]
        print(f"cascade2 scope: uncovered={len(uncovered)} flagged={len(flagged)}", flush=True)
    done = set()
    prior_total = Decimal("0")
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            if not l.strip():
                continue
            _e = json.loads(l); done.add(_e["rec_id"])
            if _e.get("cost_usd"):
                prior_total += Decimal(str(_e["cost_usd"]))
    countries = load_stable(H.COUNTRIES_PATH)
    admin1 = load_stable(H.ADMIN1_PATH)
    manifest = {"run_id": RUN_ID, "records": []}
    if MANIFEST.exists():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            pass
    man_done = {m["rec_id"] for m in manifest.get("records", [])}
    total = prior_total
    stopped_at_cap = None
    print(f"flagged={len(flagged)} done={len(done)}", flush=True)
    with RESULTS.open("a", encoding="utf-8") as fh:
        for entry_sweep in flagged:
            kind, rec_id = entry_sweep["kind"], entry_sweep["rec_id"]
            if rec_id in done:
                continue
            if FORCED_SUFFIX and total >= FORCED_MAX_USD:
                stopped_at_cap = (f"{FORCED_SUFFIX.upper()}_MAX_USD {FORCED_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE5 and total >= CASCADE5_MAX_USD:
                stopped_at_cap = (f"CASCADE5_MAX_USD {CASCADE5_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE4 and not CASCADE5 and total >= CASCADE4_MAX_USD:
                stopped_at_cap = (f"CASCADE4_MAX_USD {CASCADE4_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE3 and not CASCADE4 and not CASCADE5 and total >= CASCADE3_MAX_USD:
                stopped_at_cap = (f"CASCADE3_MAX_USD {CASCADE3_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE2 and not CASCADE3 and not CASCADE4 and not CASCADE5 and total >= CASCADE2_MAX_USD:
                stopped_at_cap = (f"CASCADE2_MAX_USD {CASCADE2_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            _store = admin1 if kind == "admin1" else countries
            rec = _store.get(rec_id)
            if rec is None:
                e = {"kind": kind, "rec_id": rec_id,
                     "status": "gap_missing_record"}
                fh.write(json.dumps(e, ensure_ascii=False) + "\n"); fh.flush()
                if rec_id not in man_done:
                    manifest["records"].append(e); man_done.add(rec_id)
                    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"  {kind}:{rec_id} -> gap_missing_record", flush=True)
                continue
            e, total = process_record(rec, kind, rec_id, entry_sweep,
                                      countries, admin1, total)
            fh.write(json.dumps(e, ensure_ascii=False) + "\n"); fh.flush()
            if rec_id not in man_done:
                manifest["records"].append(e); man_done.add(rec_id)
                MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {kind}:{rec_id} {e.get('name')} -> {e['status']} cost={e.get('cost_usd')} total={total}", flush=True)
    if FORCED_SUFFIX:
        manifest[f"{FORCED_SUFFIX}_max_usd"] = str(FORCED_MAX_USD)
        manifest[f"{FORCED_SUFFIX}_total_usd"] = str(total)
        manifest[f"{FORCED_SUFFIX}_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE5 and not FORCED_SUFFIX:
        manifest["cascade5_max_usd"] = str(CASCADE5_MAX_USD)
        manifest["cascade5_total_usd"] = str(total)
        manifest["cascade5_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE4 and not CASCADE5 and not FORCED_SUFFIX:
        manifest["cascade4_max_usd"] = str(CASCADE4_MAX_USD)
        manifest["cascade4_total_usd"] = str(total)
        manifest["cascade4_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE3 and not CASCADE4 and not CASCADE5 and not FORCED_SUFFIX:
        manifest["cascade3_max_usd"] = str(CASCADE3_MAX_USD)
        manifest["cascade3_total_usd"] = str(total)
        manifest["cascade3_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE2 and not CASCADE3 and not CASCADE4 and not CASCADE5 and not FORCED_SUFFIX:
        manifest["cascade2_max_usd"] = str(CASCADE2_MAX_USD)
        manifest["cascade2_total_usd"] = str(total)
        manifest["cascade2_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE total_regen_usd={total}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
