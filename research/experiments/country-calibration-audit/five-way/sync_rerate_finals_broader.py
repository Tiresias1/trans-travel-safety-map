#!/usr/bin/env python3
"""Sync rerate finals into data scores (broader-rerun-20261130).

Reads analysis/dossier_quality_rerate_broader.json per_unit finals; for each
fully_rerated unit, sets score = iterativeScore = rerate_final (seed was the
previous final, alpha decay 0.20/0.08/0.05 per GA.alpha_for_update, focal-only
updates, parent anchors partner-only and never updated). Records whose rerate
is incomplete or leaky (gap_leak excluded in the rerate run) keep their
previous score and are listed as uncovered. Updates scoreProvenance/ratedAt.
Then tools/build_data.py recomputes bands/ranks/meta. Sequential, locked RMW.
"""
import fcntl, json, os, sys
from datetime import date
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
# RERATE3=1 selects the CASCADE-3 country aggregate/provenance; RERATE4=1,
# RERATE5=1 and RERATE6=1 (takes precedence, in that order) select the
# CASCADE-4/5/6 aggregate/provenance.
RERATE3 = os.environ.get("RERATE3") == "1"
RERATE4 = os.environ.get("RERATE4") == "1"
RERATE5 = os.environ.get("RERATE5") == "1"
RERATE6 = os.environ.get("RERATE6") == "1"
AGG = HERE / "analysis" / (
    "dossier_quality_rerate_cascade6.json" if RERATE6
    else "dossier_quality_rerate_cascade5.json" if RERATE5
    else "dossier_quality_rerate_cascade4.json" if RERATE4
    else "dossier_quality_rerate_cascade3.json" if RERATE3
    else "dossier_quality_rerate_broader.json")
TODAY = date.today().isoformat()

def sync(kind, path, finals):
    doc = json.loads(path.read_text())
    n = 0
    for rec_id, pu in finals.items():
        if pu.get("kind") != kind or not pu.get("fully_rerated"):
            continue
        rec = doc.get(rec_id)
        if rec is None:
            continue
        rec["score"] = pu["rerate_final"]
        rec["iterativeScore"] = pu["rerate_final"]
        rec["ratedAt"] = TODAY
        if RERATE6:
            rec["scoreProvenance"] = (
                f"Cascade-6 rerate (dossier-quality-rerate-cascade6-20261226): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-6 amendment in all-countries-rerun-report.md")
        elif RERATE5:
            rec["scoreProvenance"] = (
                f"Cascade-5 rerate (dossier-quality-rerate-cascade5-20261130): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-5 amendment in all-countries-rerun-report.md")
        elif RERATE4:
            rec["scoreProvenance"] = (
                f"Cascade-4 rerate (dossier-quality-rerate-cascade4-20261130): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-4 amendment in all-countries-rerun-report.md")
        elif RERATE3:
            rec["scoreProvenance"] = (
                f"Cascade-3 rerate (dossier-quality-rerate-cascade3-20261130): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see cascade-3 amendment in all-countries-rerun-report.md")
        else:
            rec["scoreProvenance"] = (
                "Broader rerun pairwise re-rate (dossier-quality-rerate-20261130): "
                "rebuilt dossier under general 2026-11-30 rules, focal-only "
                "decaying-average updates seeded at previous final; see "
                "broader-rerun-report.md")
        n += 1
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    tmp.replace(path)
    return n

def main():
    agg = json.loads(AGG.read_text())
    finals = {}
    for region, pu in agg.get("per_unit", {}).items():
        finals[pu["rec_id"]] = pu
    # append-mode per-unit records (only-rec_id calls) also count
    for call in agg.get("calls", []) if isinstance(agg.get("calls"), list) else []:
        for region, pu in (call.get("per_unit") or {}).items():
            finals[pu["rec_id"]] = pu
    with open(ROOT / "data" / ".apply.lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            nc = sync("country", ROOT / "data" / "countries.json", finals)
            na = sync("admin1", ROOT / "data" / "admin1.json", finals)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)
    print(f"synced countries={nc} admin1={na}")

if __name__ == "__main__":
    main()
