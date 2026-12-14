#!/usr/bin/env python3
"""Dossier-quality sweep (MiMo medium via provider_models.call_v4("mimo")).

Judges EVERY record in data/countries.json (~233) and EVERY admin1 record
with a blindSummary (~594): one call per record, no retries, resume-safe.
Prompt: the record's sources (urls + source summaries) + its dossier text
(blindSummary where present -- that is what raters see -- else summary).
Verdicts: THIN / STATS_MINUTIAE / POSTURE_EXCLUDED / OK, plus GAP for
transport/parse failures (provider errors = transport gaps, CONTINUE).

Artifacts: runs/dossier-quality-sweep-20261127/{results.jsonl,ledger.json,
writer.lock}; aggregate analysis/dossier_quality_sweep.json.
Credential read only by provider_models. No data writes. Sequential.
"""
from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness as H  # noqa: E402
import provider_models as PM  # noqa: E402

# ADM1 mode: `python3 dossier_quality_sweep.py adm1` sweeps all 3,241
# admin1 records into a separate run/aggregate (country run untouched).
# Boundary-aware: ADM1 jobs are keyed by record id with their own iso3;
# the ISO3 gate match in harness.find_identity_leaks is case-sensitive
# (uppercase code only), so English-word code collisions never flag.
_ADM1 = len(sys.argv) > 1 and (sys.argv[1] == "adm1" or sys.argv[1].startswith("adm1:"))
ADM1 = _ADM1
RUN_ID = ("dossier-quality-sweep-adm1-20261130" if _ADM1
          else "dossier-quality-sweep-20261130")
RUN_DIR = HERE / "runs" / RUN_ID
RESULTS = RUN_DIR / "results.jsonl"
LEDGER = RUN_DIR / "ledger.json"
LOCK = RUN_DIR / "writer.lock"
AGGREGATE = HERE / "analysis" / (
    "dossier_quality_sweep_adm1.json" if _ADM1
    else "dossier_quality_sweep.json")
MAX_USD = Decimal("15.00")

SYSTEM = """You are a dossier quality auditor for a trans-visitor travel-safety map.
You judge ONE jurisdiction record: does its dossier text faithfully cover the
operative subject matter in its source inventory?

The dossier text is the blinded text raters saw. The sources are summaries of
the underlying sources (url + summary). Judge coverage, not prose quality.

Verdicts (pick exactly ONE primary verdict; priority order if several apply:
POSTURE_EXCLUDED > THIN > STATS_MINUTIAE > OK):
a) POSTURE_EXCLUDED: the source inventory contains posture signals -- drafts,
consultations, stated government positions, proposed/enacted-but-unenforced
provisions, failed attempts, consultation-stage guidance -- that the dossier
OMITS. Posture signals are IN per current methodology (state them status-
labeled: draft / consultation / proposed / unenacted / in force); omitting
them is a defect. Name the posture signal.
b) THIN: the dossier omits substantive OPERATIVE subject matter present in
the sources -- e.g. a source's operative content covers a topic (schools,
custody, healthcare, policing/hate-crime recourse, documents, entry,
facilities) that the dossier does not reflect at all, or covers only a subset
of the sources' operative claims (England-style subset coverage). Quote the
missed matter. Only visitor-relevant operative matter counts: general LGB
history with no trans bearing, generic travel logistics applying to every
traveller, and a publication's own editorial framing are OUT-material --
their omission is NOT a defect and must not trigger THIN.
c) STATS_MINUTIAE: more than 25% of the dossier is statistics/figures (charge
counts, rates, counts by city/category) WITHOUT interpretation context
(definition, enforcement intensity, denominators, background rate), so a rater
cannot tell high from low. Quote the share (e.g. "~40% of dossier chars").
d) OK: subject-matter coverage is otherwise adequate.

General-rule defects (2026-11-30, map to the verdicts above; never judge
by any single country's names): a dossier is defective (THIN unless it is
purely a posture omission, then POSTURE_EXCLUDED) if ANY of these hold:
- DEVIATION SIGNAL: sources describe a subnational political act that was
  attempted/blocked/vetoed/overridden/struck down, and the dossier omits it
  or omits who blocked it / which way the division pushed (direction of
  preemption). Quote the missing blocker/direction.
- CROSS-DIVISION / PARENT CONTAMINATION: a source about one specific
  division is carried only in the parent dossier, or the parent dossier
  narrates a single division's operative fact as if country-wide (not as
  an extent-tagged example), or a division dossier restates the parent
  layer instead of its own operative facts.
- DOMINANT DIVISION: a reserved/parent-level matter that in practice is
  carried by one majority division is presented in that division's dossier
  without its parent-wide-in-law / carried-by-majority basis, or the
  division is exempted from / double-charged for parent policy.
- DEAD SOURCE / STATUTE PROSE / SEVERITY / ANTI-HISTORY: the dossier cites
  a source the inventory marks unretrievable, dumps raw statute fragments
  instead of plain-prose effect, softens a blanket/mandatory source rule
  into a discretionary one, or lets dated history crowd out present-day
  operative material from the same source (dated rules still in force are
  operative, not history).

Output ONLY a JSON object, no other text:
{"verdict": "THIN|STATS_MINUTIAE|POSTURE_EXCLUDED|OK",
 "evidence": ["short verbatim quotes supporting the verdict"],
 "missed_matter": "what was omitted (for THIN/POSTURE_EXCLUDED), else empty",
 "stats_share": "estimated share e.g. '~40%', for STATS_MINUTIAE else empty",
 "posture_signal": "the omitted posture signal, for POSTURE_EXCLUDED else empty",
 "confidence": "high|medium|low"}"""


def build_user(kind, rec_id, rec):
    lines = [f"RECORD KIND: {kind}", f"RECORD ID: {rec_id}",
             f"NAME: {rec.get('name')}", f"ISO3: {rec.get('iso3') or rec_id}"]
    dossier = rec.get("blindSummary") or rec.get("summary") or ""
    lines.append(f"DOSSIER FIELD JUDGED: {'blindSummary' if rec.get('blindSummary') else 'summary'} "
                 f"({len(dossier)} chars)")
    lines.append("SOURCES (url + source summary):")
    for i, s in enumerate(rec.get("sources") or [], 1):
        if isinstance(s, dict):
            lines.append(f"  [{i}] {s.get('url','')} :: {str(s.get('summary') or s.get('title') or '')[:2500]}")
        else:
            lines.append(f"  [{i}] {str(s)[:2500]}")
    lines.append("DOSSIER TEXT:")
    lines.append(dossier[:9000])
    return "\n".join(lines)


def parse_result(res):
    raw = json.loads(res["raw_response"])
    msg = (raw.get("choices") or [{}])[0].get("message") or {}
    content = msg.get("content") or ""
    # extract JSON object
    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"no JSON in model output: {content[:200]}")
    return json.loads(content[start:end + 1]), content


def load_stable(path):
    # Other lanes may be writing data files concurrently; read a stable snapshot.
    import time as _t
    last = None
    for _ in range(30):
        try:
            m1 = path.stat().st_mtime
            doc = json.loads(path.read_text(encoding="utf-8"))
            m2 = path.stat().st_mtime
            if m1 == m2:
                return doc
            last = "mtime changed during read"
        except Exception as e:
            last = e
        _t.sleep(2)
    raise RuntimeError(f"could not load stable snapshot of {path}: {last}")


def main():
    # ADM1 mode: argv[1]=="adm1" (full) or "adm1:<rec_id>" (smoke).
    # Country mode (default): argv[1] is an optional single ISO3 smoke id.
    only = None
    if ADM1:
        if sys.argv[1].startswith("adm1:"):
            only = sys.argv[1].split(":", 1)[1] or None
    elif len(sys.argv) > 1:
        only = sys.argv[1]
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(__import__("os").getpid()))
    countries = load_stable(H.COUNTRIES_PATH)
    admin1 = load_stable(H.ADMIN1_PATH)
    jobs = []  # (kind, rec_id, rec)
    if ADM1:
        for sid in sorted(admin1):
            jobs.append(("admin1", sid, admin1[sid]))
    else:
        for iso in sorted(countries):
            jobs.append(("country", iso, countries[iso]))
    if only:
        jobs = [j for j in jobs if j[1] == only]
    done = set()
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    done.add(json.loads(line)["rec_id"])
                except Exception:
                    pass
    total = Decimal("0")
    counts = {}
    existing = []
    if RESULTS.exists():
        existing = [json.loads(l) for l in RESULTS.read_text(encoding="utf-8").splitlines() if l.strip()]
        for e in existing:
            total += Decimal(str(e.get("cost_usd") or "0"))
            counts[e.get("verdict", "GAP")] = counts.get(e.get("verdict", "GAP"), 0) + 1
    print(f"jobs={len(jobs)} done={len(done)} prior_cost={total}", flush=True)
    stopped = None
    with RESULTS.open("a", encoding="utf-8") as out:
        for idx, (kind, rec_id, rec) in enumerate(jobs, 1):
            if rec_id in done:
                continue
            if total >= MAX_USD:
                stopped = f"MAX_USD {MAX_USD} reached at {total}"
                print(stopped, flush=True)
                break
            user = build_user(kind, rec_id, rec)
            entry = {"kind": kind, "rec_id": rec_id, "name": rec.get("name"),
                     "iso3": rec.get("iso3") or rec_id, "idx": idx}
            try:
                res = PM.call_v4("mimo", SYSTEM, user)
                usage = res.get("usage") or {}
                cost = usage.get("cost_usd")
                if cost is None:
                    entry.update({"verdict": "GAP", "status": "stopped_unknown_charge",
                                  "usage": usage})
                else:
                    total += Decimal(str(cost))
                    entry["cost_usd"] = str(cost)
                    entry["usage"] = usage
                    try:
                        parsed, content = parse_result(res)
                        v = str(parsed.get("verdict") or "").upper()
                        if v not in ("THIN", "STATS_MINUTIAE", "POSTURE_EXCLUDED", "OK"):
                            entry.update({"verdict": "GAP", "status": "bad_verdict",
                                          "parsed": parsed, "content": content[:500]})
                        else:
                            entry.update({"verdict": v, "status": "ok", "parsed": parsed})
                    except Exception as e:
                        entry.update({"verdict": "GAP", "status": f"parse_error: {type(e).__name__}: {e}"})
            except Exception as e:
                entry.update({"verdict": "GAP", "status": f"transport_failure: {type(e).__name__}: {e}"})
            counts[entry["verdict"]] = counts.get(entry["verdict"], 0) + 1
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
            out.flush()
            if idx % 10 == 0 or idx <= 3:
                print(f"  {idx}/{len(jobs)} {kind}:{rec_id} -> {entry['verdict']} cost={entry.get('cost_usd')} total={total}", flush=True)
            LEDGER.write_text(json.dumps({"run_id": RUN_ID, "total_usd": str(total),
                                          "counts": counts, "done": sum(counts.values()),
                                          "stopped": stopped}, indent=1), encoding="utf-8")
    # aggregate: recompute counts from rows (the running `counts` counter
    # double-counted on resume -- prior rows were tallied into `counts` at
    # startup AND re-tallied per processed job -- which produced the
    # 20261130 off-by-ones, e.g. GAP 7 claimed vs 6 rows in
    # dossier_quality_sweep.json; historical aggregate left untouched).
    rows = [json.loads(l) for l in RESULTS.read_text(encoding="utf-8").splitlines() if l.strip()]
    counts = {}
    for _r in rows:
        _v = _r.get("verdict", "GAP")
        counts[_v] = counts.get(_v, 0) + 1
    agg = {"run_id": RUN_ID, "total_usd": str(total), "counts": counts,
           "n_records": len(rows), "stopped": stopped, "records": rows}
    AGGREGATE.write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE n={len(rows)} counts={counts} total_usd={total} stopped={stopped}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
