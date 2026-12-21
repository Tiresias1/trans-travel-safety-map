#!/usr/bin/env python3
"""Leak-lane blind repair (2026-11-28): genuine country dossier leaks only.

Scope (diagnosed genuine, gate-defined): DEU "German" (blindSourceSummaries),
AUT "Austria"/"Lower Austria" (blindSummary, blindLocalsOnly),
KAZ "Kazakhstan" (blindSummary petition-title quote),
ERI "Eritrean" (blindSummary). Overbreadth gate hits (USA "states",
ARE "are"/"emirates", PER "per", AND "and", island-state "islands") are
NOT re-blinded here; they are hand-verified and recorded in
research/leak-repair-manifest.json.

Per affected blind field: one model call (mimo via provider_models.call_v4,
one attempt, no retries) rewriting that blind field to remove jurisdiction
identifiers while preserving every sourced fact. A record's rewrites are
applied only if every affected field succeeds AND the rendered country
dossier then passes harness.find_identity_leaks (empty) and
harness.assert_user_text_clean. Original blind fields are preserved in
analysis/leak_repair_backup.json BEFORE data/countries.json is overwritten.
Scores are never touched. Sequential, single record at a time.
Credential is read only by provider_models; never echoed/logged.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness as H  # noqa: E402
import provider_models as PM  # noqa: E402

RUN_DIR = HERE / "runs" / "leak-repair-20261128"
BACKUP_PATH = HERE / "analysis" / "leak_repair_backup.json"
REWRITES_PATH = RUN_DIR / "reblinds.jsonl"

# iso3 -> {blind field: identifier(s) to remove}
SCOPE = {
    "DEU": {"blindSourceSummaries": ["German"]},
    "AUT": {"blindSummary": ["Lower Austria", "Austria"],
            "blindLocalsOnly": ["Lower Austria", "Austria"]},
    "KAZ": {"blindSummary": ["Kazakhstan"]},
    "ERI": {"blindSummary": ["Eritrean"]},
}

SYSTEM = """\
You are a blind-writer anonymising a research record for a blind comparative rating exercise. Your only job is to remove the named jurisdiction identifier(s) from the given blind text while preserving every fact that bears on risk to a transgender visitor.

Rules:
- Make the MINIMAL edit that removes the identifier(s): replace them with explicit generic placeholders ("this country", "the national language", "a province", "this country's people", a paraphrase of a quoted title without the country name, etc.). Preserve every other word, fact, number, date, law, court outcome and source attribution verbatim in substance. Do not add, infer, soften, intensify, or compress anything else. Aim for 95-105% of the input length.
- NO demonyms, country/province names, or other jurisdiction identifiers may survive anywhere in your output.
- Never reproduce any rating, score number, band label, or rank. Describe facts only.
- No meta-commentary. Return ONLY a JSON object with exactly the key(s) requested, each value the rewritten text. No prose, no markdown fences."""


def _atomic_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def _extract_json_object(content):
    r"""Robust reply extraction (CASCADE-5): strict parse first; then strip
    markdown fences + greedy \{.*\}; then a string-aware (escape-tracking)
    balanced-brace scan for the last closed object. Returns the object or
    None. Purely a parse aid — callers still gate the value fully."""
    import re as _re
    if not isinstance(content, str) or not content.strip():
        return None
    text = content.strip()
    candidates = [text]
    fenced = _re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    if fenced != text:
        candidates.append(fenced)
    m = _re.search(r"\{.*\}", text, _re.S)
    if m and m.group(0) not in candidates:
        candidates.append(m.group(0))
    for cand in candidates:
        try:
            obj = json.loads(cand)
        except Exception:
            continue
        if isinstance(obj, dict):
            return obj
    # string-aware balanced scan for the last closed object
    depth = start = 0
    in_str = esc = False
    last = None
    for i, ch in enumerate(text):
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
            depth -= 1
            if depth == 0:
                last = text[start:i + 1]
    if last:
        try:
            obj = json.loads(last)
            if isinstance(obj, dict):
                return obj
        except Exception:
            return None
    return None


def _pick_rewrite(parsed, field, value):
    """Text-field value from a parsed reply dict. Key-name tolerant:
    a single string value under a wrong key is accepted (value is still
    fully re-gated downstream by the caller). blindSourceSummaries keeps
    the strict list-shape check."""
    if field == "blindSourceSummaries":
        new = parsed.get(field)
        if isinstance(new, list) and len(new) == len(value) \
                and all(isinstance(x, str) and x.strip() for x in new):
            return new
        return None
    new = parsed.get(field)
    if isinstance(new, str) and new.strip():
        return new
    strs = [v for v in parsed.values() if isinstance(v, str) and v.strip()]
    if len(strs) == 1:
        return strs[0]
    return None


def _call_and_parse(field, user):
    """One provider call -> (status, reason, usage, new_value_or_None).
    status distinguishes parse/missing-empty (retryable by the caller)
    from transport/unknown-charge (never retried)."""
    try:
        res = PM.call_v4("mimo", SYSTEM, user)
    except Exception as e:
        return "transport_failure", f"{field}: {type(e).__name__}: {e}", {}, None
    usage = res.get("usage") or {}
    if "cost_usd" not in usage:
        return "stopped", f"{field}: unknown charge", usage, None
    try:
        raw = json.loads(res["raw_response"])
        content = ((raw.get("choices") or [{}])[0].get("message") or {}
                   ).get("content") or ""
    except Exception as e:
        return "parse", f"{field}: parse: {type(e).__name__}: {e}", usage, None
    return "parsed_raw", None, usage, content


def rewrite_field(field: str, value, identifiers: list[str],
                  identity_check=None) -> dict:
    """Rewrite one blind field to remove identifiers (CASCADE-5 hardened:
    robust JSON extraction, wrong-key tolerance, one bounded parse/
    missing-empty retry with an exact-key skeleton reminder, and — when
    identity_check (a callable text -> leaked surface forms) is supplied —
    one bounded feedback retry if the rewrite still leaks. All attempts'
    usage is summed into the returned usage.cost_usd. Returns
    {status, rewritten, usage, attempts?}."""
    total_cost = Decimal("0")
    last_usage = {}
    attempts = []

    def _acc(usage):
        nonlocal total_cost, last_usage
        last_usage = usage or {}
        if usage and usage.get("cost_usd"):
            total_cost += Decimal(str(usage["cost_usd"]))

    def _merged_usage():
        u = dict(last_usage)
        u["cost_usd"] = str(total_cost)
        return u

    def _user(feedback=None, skeleton=False):
        parts = [f"Rewrite this blind field to remove every occurrence of "
                 f"these jurisdiction identifiers: {json.dumps(identifiers)}. "
                 f"Preserve every other fact verbatim. Return a JSON object "
                 f"with exactly this key: {field}."]
        if feedback:
            parts.append(
                f"Your previous rewrite still contains these strings: "
                f"{json.dumps(feedback)}. Remove them case-insensitively, "
                f"including when used as ordinary geography words, and "
                f"substitute a non-identifying paraphrase.")
        if skeleton:
            parts.append(f"Return exactly {json.dumps({field: '<rewritten text>'})} "
                         f"with a non-empty string value under the key "
                         f"{json.dumps(field)}.")
        parts.append(json.dumps({field: value}, ensure_ascii=False))
        return "\n\n".join(parts)

    def _validate(new):
        if field == "blindSourceSummaries":
            src_len = sum(len(str(x)) for x in value)
            new_len = sum(len(x) for x in new)
        else:
            src_len = len(str(value))
            new_len = len(new)
        if src_len and not (0.4 * src_len <= new_len <= 2.0 * src_len):
            return (f"{field}: length sanity failed {new_len} vs "
                    f"source {src_len}")
        return None

    new = None
    for round_no in (1, 2):
        status, reason, usage, content = _call_and_parse(
            field, _user(skeleton=(round_no == 2)))
        _acc(usage)
        attempts.append({"round": round_no, "status": status})
        if status in ("transport_failure", "stopped"):
            out = {"status": status, "reason": reason, "usage": _merged_usage()}
            if len(attempts) > 1:
                out["attempts"] = attempts
            return out
        parsed = _extract_json_object(content) if status == "parsed_raw" else None
        picked = _pick_rewrite(parsed, field, value) if parsed is not None else None
        if picked is None:
            if round_no == 1:
                continue  # the one bounded parse/missing-empty retry
            out = {"status": "rejected",
                   "reason": f"{field}: missing/empty rewrite",
                   "usage": _merged_usage(), "attempts": attempts}
            return out
        new = picked
        break
    bad = _validate(new)
    if bad:
        return {"status": "rejected", "reason": bad,
                "usage": _merged_usage(), "attempts": attempts}
    if identity_check is not None:
        texts = new if field == "blindSourceSummaries" else [new]
        still = []
        for t in texts:
            for hit in (identity_check(t) or []):
                if hit not in still:
                    still.append(hit)
        if still:
            status, reason, usage, content = _call_and_parse(
                field, _user(feedback=still))
            _acc(usage)
            attempts.append({"round": 3, "status": status,
                             "still_leaking": still})
            if status in ("transport_failure", "stopped"):
                return {"status": status, "reason": reason,
                        "usage": _merged_usage(), "attempts": attempts}
            parsed = _extract_json_object(content) if status == "parsed_raw" else None
            picked = _pick_rewrite(parsed, field, value) if parsed is not None else None
            if picked is None:
                return {"status": "rejected",
                        "reason": f"{field}: missing/empty rewrite",
                        "usage": _merged_usage(), "attempts": attempts}
            bad = _validate(picked)
            if bad:
                return {"status": "rejected", "reason": bad,
                        "usage": _merged_usage(), "attempts": attempts}
            still2 = []
            for t in (picked if field == "blindSourceSummaries" else [picked]):
                for hit in (identity_check(t) or []):
                    if hit not in still2:
                        still2.append(hit)
            if still2:
                return {"status": "rejected",
                        "reason": f"{field}: still leaking after feedback retry "
                                  f"{still2}",
                        "usage": _merged_usage(), "attempts": attempts}
            new = picked
    out = {"status": "ok", "rewritten": {field: new},
           "usage": _merged_usage()}
    if len(attempts) > 1:
        out["attempts"] = attempts
    return out


def main() -> int:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    countries = H.load_countries()
    # Backup originals BEFORE any overwrite (only once).
    if not BACKUP_PATH.exists():
        backup = []
        for iso, fields in SCOPE.items():
            rec = countries.get(iso)
            if not isinstance(rec, dict):
                continue
            for field in fields:
                if rec.get(field) not in (None, "", []):
                    backup.append({"iso3": iso, "field": field,
                                   "original": rec.get(field)})
        _atomic_json(BACKUP_PATH, {"run_id": "leak-repair-20261128",
                                   "entries": backup})
    total = Decimal("0")
    outcomes = {}
    for iso, fields in SCOPE.items():
        rec = countries.get(iso)
        if not isinstance(rec, dict):
            outcomes[iso] = {"status": "missing_record"}
            print(f"  {iso} MISSING", flush=True)
            continue
        rewritten, failed = {}, None
        for field, identifiers in fields.items():
            r = rewrite_field(field, rec.get(field), identifiers)
            if r.get("usage", {}).get("cost_usd"):
                total += Decimal(r["usage"]["cost_usd"])
            if r["status"] != "ok":
                failed = r
                break
            rewritten.update(r["rewritten"])
        if failed is not None:
            outcomes[iso] = {"status": failed["status"],
                             "reason": failed.get("reason")}
            print(f"  {iso} status={failed['status']} "
                  f"{failed.get('reason')}", flush=True)
            continue
        # Apply tentatively, then gate-check the rendered dossier.
        saved = {f: rec.get(f) for f in rewritten}
        rec.update(rewritten)
        text = H.render_country_dossier(iso, countries, include_regimes=True)
        name = str(rec.get("name"))
        leaks = H.find_identity_leaks(text, name, name, iso, [])
        try:
            H.assert_user_text_clean(text, f"dossier:{iso}")
            clean_ok = True
        except Exception as e:
            clean_ok = False
            leaks = leaks + [f"user_text_not_clean: {e}"]
        if leaks or not clean_ok:
            rec.update(saved)  # roll back: never apply a leaky rewrite
            outcomes[iso] = {"status": "rejected",
                             "reason": f"post-rewrite gate leaks={leaks}"}
            print(f"  {iso} status=rejected gate leaks={leaks}", flush=True)
            continue
        outcomes[iso] = {"status": "ok", "fields": sorted(rewritten)}
        print(f"  {iso} status=ok fields={sorted(rewritten)}", flush=True)
    _atomic_json(Path(H.COUNTRIES_PATH), countries)
    with REWRITES_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": "leak-repair-20261128",
                             "outcomes": outcomes,
                             "total_usd": str(total)},
                            ensure_ascii=False) + "\n")
    print(f"done: {outcomes} exact cost {total} USD", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
