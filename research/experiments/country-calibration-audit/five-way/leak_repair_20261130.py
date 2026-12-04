#!/usr/bin/env python3
"""Leak-repair lane for the all-countries rerun (2026-12-03).

Repairs the 11 gap_leak-excluded units (COK, AND, VGB, TCA, SLB, FLK,
USA, ARE, NRU, FRO, PER). Diagnosis: AND/ARE/PER hits are ISO3-code
collisions with English function words, cleared by the case-sensitive
ISO match in harness.find_identity_leaks. "islands"/"states"/"emirates"
are generic common nouns repaired by model re-blinding of each affected
segment (blind fields in data/countries.json plus the blindDiversity
segment in frozen/diversity/*.json). NRU user_text_not_clean is an
external index's numeric values (-0.10, 4.88) in blindTangential,
removed by one model rewrite preserving rank/standing facts.
One model call per affected segment (mimo, one attempt, no retries),
reusing leak_repair_reblind.rewrite_field. A unit's rewrites apply only
if the rendered dossier then passes find_identity_leaks (empty) and
assert_user_text_clean; otherwise rolled back. Originals backed up to
analysis/leak_repair_backup_20261130.json BEFORE overwrite. Scores
never touched. Sequential. Credential read only by provider_models.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness as H  # noqa: E402
import leak_repair_reblind as LR  # noqa: E402
import provider_models as PM  # noqa: E402

RUN_DIR = HERE / "runs" / "leak-repair-20261130"
BACKUP_PATH = HERE / "analysis" / "leak_repair_backup_20261130.json"
REWRITES_PATH = RUN_DIR / "reblinds.jsonl"
RUN_ID = "leak-repair-20261130"
TARGETS = ["COK", "AND", "VGB", "TCA", "SLB", "FLK", "USA", "ARE",
           "NRU", "FRO", "PER"]
BLIND_FIELDS = ["blindSummary", "blindTangential", "blindLocalsOnly",
                "blindOutOfScope"]
NRU_SYSTEM = """\
You are a blind-writer for a blind comparative rating exercise. Remove the named numeric index values from the blind text while preserving every risk fact.

Rules:
- Make the MINIMAL edit removing the named numeric values: keep the fact of the ranking, the rank position, and the comparative standing (e.g. below top-ranked jurisdictions), but state none of the named numeric index scores. Use words only ("well below", "far below").
- Preserve every other word, fact, number, date, law, court outcome and source attribution verbatim in substance. Do not add, infer, soften, intensify, or compress anything else. Aim for 95-105% of the input length.
- No score-like numeric values (decimals) may survive in your output.
- No meta-commentary. Return ONLY a JSON object with exactly the key requested, its value the rewritten text. No prose, no markdown fences."""


def _atomic_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def rewrite_numbers(field: str, value: str, numbers: list[str]) -> dict:
    """One attempt, no retries (NRU numeric-index repair)."""
    user = (f"Rewrite this blind field to remove every occurrence of these "
            f"numeric index values: {json.dumps(numbers)}. Preserve the "
            f"ranking fact, rank position and comparative standing verbatim. "
            f"Return a JSON object with exactly this key: {field}.\n\n"
            + json.dumps({field: value}, ensure_ascii=False))
    try:
        res = PM.call_v4("mimo", NRU_SYSTEM, user)
    except Exception as e:
        return {"status": "transport_failure",
                "reason": f"{field}: {type(e).__name__}: {e}", "usage": {}}
    usage = res.get("usage") or {}
    if "cost_usd" not in usage:
        return {"status": "stopped", "reason": f"{field}: unknown charge",
                "usage": usage}
    try:
        raw = json.loads(res["raw_response"])
        content = ((raw.get("choices") or [{}])[0].get("message") or {}
                   ).get("content") or ""
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("reply is not a JSON object")
    except Exception as e:
        return {"status": "rejected",
                "reason": f"{field}: parse: {type(e).__name__}: {e}",
                "usage": usage}
    new = parsed.get(field)
    if not isinstance(new, str) or not new.strip():
        return {"status": "rejected",
                "reason": f"{field}: missing/empty rewrite", "usage": usage}
    if not (0.4 * len(value) <= len(new) <= 2.0 * len(value)):
        return {"status": "rejected",
                "reason": f"{field}: length sanity failed "
                          f"{len(new)} vs source {len(value)}",
                "usage": usage}
    try:
        H.assert_user_text_clean(new, f"dossier:{field}")
    except Exception as e:
        return {"status": "rejected",
                "reason": f"{field}: still not clean: {e}", "usage": usage}
    return {"status": "ok", "rewritten": {field: new}, "usage": usage}


def diversity_location(iso: str):
    for path in sorted(H.DIVERSITY_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(doc, dict) and iso in doc:
            return path, doc
    raise RuntimeError(f"no diversity batch for {iso}")


def segment_leaks(text, name: str, iso: str) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return []
    return H.find_identity_leaks(text, name, name, iso, [])


def main() -> int:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    countries = H.load_countries()
    if not BACKUP_PATH.exists():
        backup = []
        for iso in TARGETS:
            rec = countries.get(iso)
            if not isinstance(rec, dict):
                continue
            for field in BLIND_FIELDS + ["blindSourceSummaries"]:
                if rec.get(field) not in (None, "", []):
                    backup.append({"iso3": iso, "field": field,
                                   "original": rec.get(field)})
            path, doc = diversity_location(iso)
            backup.append({"iso3": iso, "field": "blindDiversity",
                           "batch": path.name,
                           "original": doc[iso].get("blindDiversity")})
        _atomic_json(BACKUP_PATH, {"run_id": RUN_ID, "entries": backup})
    total = Decimal("0")
    outcomes = {}
    for iso in TARGETS:
        rec = countries.get(iso)
        if not isinstance(rec, dict):
            outcomes[iso] = {"status": "missing_record"}
            print(f"  {iso} MISSING", flush=True)
            continue
        name = str(rec.get("name"))
        country_rewrites: dict = {}
        diversity_rewrite = None
        failed = None
        segments = []
        for field in BLIND_FIELDS:
            v = rec.get(field)
            leaks = segment_leaks(v, name, iso) if isinstance(v, str) else []
            if leaks:
                segments.append((field, v, leaks))
        ss = rec.get("blindSourceSummaries")
        if isinstance(ss, list) and ss:
            ss_leaks = set()
            for x in ss:
                ss_leaks.update(segment_leaks(x, name, iso))
            if ss_leaks:
                segments.append(("blindSourceSummaries", ss, sorted(ss_leaks)))
        path, doc = diversity_location(iso)
        div = doc[iso].get("blindDiversity")
        div_leaks = segment_leaks(div, name, iso)
        if div_leaks:
            segments.append(("diversity", div, div_leaks))
        nru_numbers = []
        if iso == "NRU":
            v = rec.get("blindTangential")
            if isinstance(v, str):
                try:
                    H.assert_user_text_clean(v, f"dossier:{iso}")
                except Exception:
                    nru_numbers = ["-0.10", "4.88"]
        if not segments and not nru_numbers:
            text = H.render_country_dossier(iso, countries, include_regimes=True)
            leaks = H.find_identity_leaks(text, name, name, iso, [])
            try:
                H.assert_user_text_clean(text, f"dossier:{iso}")
                clean_ok = True
            except Exception as e:
                clean_ok = False
                leaks = leaks + [f"user_text_not_clean: {e}"]
            if leaks or not clean_ok:
                outcomes[iso] = {"status": "not_repaired",
                                 "reason": f"no segment identified; leaks={leaks}"}
                print(f"  {iso} status=not_repaired leaks={leaks}", flush=True)
            else:
                outcomes[iso] = {"status": "ok_no_rewrite_needed",
                                 "reason": "gate hits cleared by ISO-case fix"}
                print(f"  {iso} status=ok_no_rewrite_needed", flush=True)
            continue
        for label, value, leaks in segments:
            r = LR.rewrite_field(label, value, leaks)
            if r.get("usage", {}).get("cost_usd"):
                total += Decimal(r["usage"]["cost_usd"])
            if r["status"] != "ok":
                failed = r
                break
            if label == "diversity":
                diversity_rewrite = r["rewritten"]["diversity"]
            else:
                country_rewrites.update(r["rewritten"])
        if failed is None and nru_numbers:
            r = rewrite_numbers("blindTangential",
                                rec.get("blindTangential"), nru_numbers)
            if r.get("usage", {}).get("cost_usd"):
                total += Decimal(r["usage"]["cost_usd"])
            if r["status"] != "ok":
                failed = r
            else:
                country_rewrites.update(r["rewritten"])
        if failed is not None:
            outcomes[iso] = {"status": failed["status"],
                             "reason": failed.get("reason")}
            print(f"  {iso} status={failed['status']} "
                  f"{failed.get('reason')}", flush=True)
            continue
        saved_country = {f: rec.get(f) for f in country_rewrites}
        saved_div = doc[iso].get("blindDiversity")
        rec.update(country_rewrites)
        if diversity_rewrite is not None:
            doc[iso]["blindDiversity"] = diversity_rewrite
            _atomic_json(path, doc)
        text = H.render_country_dossier(iso, countries, include_regimes=True)
        leaks = H.find_identity_leaks(text, name, name, iso, [])
        try:
            H.assert_user_text_clean(text, f"dossier:{iso}")
            clean_ok = True
        except Exception as e:
            clean_ok = False
            leaks = leaks + [f"user_text_not_clean: {e}"]
        if leaks or not clean_ok:
            rec.update(saved_country)
            if diversity_rewrite is not None:
                doc[iso]["blindDiversity"] = saved_div
                _atomic_json(path, doc)
            outcomes[iso] = {"status": "rejected",
                             "reason": f"post-rewrite gate leaks={leaks}"}
            print(f"  {iso} status=rejected gate leaks={leaks}", flush=True)
            continue
        outcomes[iso] = {"status": "ok", "fields": sorted(country_rewrites),
                         "diversity": diversity_rewrite is not None}
        print(f"  {iso} status=ok fields={sorted(country_rewrites)} "
              f"diversity={diversity_rewrite is not None}", flush=True)
    _atomic_json(Path(H.COUNTRIES_PATH), countries)
    with REWRITES_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": RUN_ID, "outcomes": outcomes,
                             "total_usd": str(total)}, ensure_ascii=False) + "\n")
    print(f"done: {outcomes} exact cost {total} USD", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
