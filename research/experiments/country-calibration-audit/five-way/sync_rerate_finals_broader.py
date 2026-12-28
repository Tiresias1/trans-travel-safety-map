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
import copy, fcntl, json, os, sys
from datetime import date
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from build_data import band_label  # noqa: E402
# RERATE3=1 selects the CASCADE-3 country aggregate/provenance; RERATE4=1,
# RERATE5=1, RERATE6=1, RERATE7=1, RERATE8=1 and RERATE9=1 (takes
# precedence, in that order) select the CASCADE-4/5/6/7/8/9
# aggregate/provenance.
RERATE3 = os.environ.get("RERATE3") == "1"
RERATE4 = os.environ.get("RERATE4") == "1"
RERATE5 = os.environ.get("RERATE5") == "1"
RERATE6 = os.environ.get("RERATE6") == "1"
RERATE7 = os.environ.get("RERATE7") == "1"
RERATE8 = os.environ.get("RERATE8") == "1"
RERATE9 = os.environ.get("RERATE9") == "1"
AGG = HERE / "analysis" / (
    "dossier_quality_rerate_cascade9.json" if RERATE9
    else "dossier_quality_rerate_cascade8.json" if RERATE8
    else "dossier_quality_rerate_cascade7.json" if RERATE7
    else "dossier_quality_rerate_cascade6.json" if RERATE6
    else "dossier_quality_rerate_cascade5.json" if RERATE5
    else "dossier_quality_rerate_cascade4.json" if RERATE4
    else "dossier_quality_rerate_cascade3.json" if RERATE3
    else "dossier_quality_rerate_broader.json")
# CASCADE-7/8/9 focal scope (no hard-coded unit lists): the rerate focal
# file defines the only records whose score/iterativeScore may change.
# RERATE8/9 default to the tracked hermetic research/focal-cascade[89].json.
FOCAL7 = Path(os.environ.get("FOCAL7_PATH", "/tmp/wcape-forensics/focal-cascade7.json"))
FOCAL8 = Path(os.environ.get("FOCAL8_PATH", HERE / "research" / "focal-cascade8.json"))
FOCAL9 = Path(os.environ.get("FOCAL9_PATH", HERE / "research" / "focal-cascade9.json"))
def _focal_path():
    return FOCAL9 if RERATE9 else FOCAL8 if RERATE8 else FOCAL7
def _rerate_tag():
    return "RERATE9" if RERATE9 else "RERATE8" if RERATE8 else "RERATE7"
TODAY = date.today().isoformat()
# Record-wise verification (RERATE7/8): focals may change only their score,
# iterativeScore, provenance/ratedAt and derived band; every other record
# may change only derived fields (recomputed by tools/build_data.py).
# Any other diff -- sources, prose, blind payloads, identity fields -- is
# unexpected and aborts the sync before anything is written.
FOCAL_ALLOWED_FIELDS = {"score", "iterativeScore", "scoreProvenance", "ratedAt", "band"}
DERIVED_FIELDS = {"rank", "worldRank", "countryRank", "unitsInCountry",
                  "divisionSpread", "aggregationBlocked", "lowEndUncertain",
                  "floorBound", "rawEstimate", "band"}

def load_focal_ids(path, kind):
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"{_rerate_tag()} requires focal file at {path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {f["rec_id"] for f in doc["focals"] if f.get("kind") == kind}

def find_unexpected_changes(before, after, focal_ids):
    unexpected = []
    if set(before) != set(after):
        unexpected.append(("<records>", "<key set>"))
    for rec_id, rec_before in before.items():
        rec_after = after.get(rec_id)
        if rec_after is None:
            continue
        allowed = (FOCAL_ALLOWED_FIELDS | DERIVED_FIELDS if rec_id in focal_ids
                   else DERIVED_FIELDS)
        for field in set(rec_before) | set(rec_after):
            if field in allowed:
                continue
            if rec_before.get(field) != rec_after.get(field):
                unexpected.append((rec_id, field))
    return unexpected

def verify_recordwise(before, after, focal_ids):
    unexpected = find_unexpected_changes(before, after, focal_ids)
    if unexpected:
        raise SystemExit(f"{_rerate_tag()} sync verification failed, unexpected={len(unexpected)}: "
                         f"{unexpected[:20]}")
    return {"unexpected": 0}

def sync(kind, path, finals, focal_ids=None):
    doc = json.loads(path.read_text(encoding="utf-8"))
    before = copy.deepcopy(doc)
    n = 0
    for rec_id, pu in finals.items():
        if pu.get("kind") != kind or not pu.get("fully_rerated"):
            continue
        rec = doc.get(rec_id)
        if rec is None:
            continue
        if focal_ids is not None and rec_id not in focal_ids:
            continue
        rec["score"] = pu["rerate_final"]
        rec["iterativeScore"] = pu["rerate_final"]
        if RERATE9 or RERATE8 or RERATE7:
            # Derived band must track the new score, or build_data.py
            # rejects the crossed focals as band mismatches (admin1 sync
            # already sets band; country sync previously left it stale).
            rec["band"] = band_label(pu["rerate_final"])
        rec["ratedAt"] = TODAY
        if RERATE9:
            rec["scoreProvenance"] = (
                f"Cascade-9 rerate (dossier-quality-rerate-cascade9-20261229): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-9 amendment in all-countries-rerun-report.md")
        elif RERATE8:
            rec["scoreProvenance"] = (
                f"Cascade-8 rerate (dossier-quality-rerate-cascade8-20261228): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-8 amendment in all-countries-rerun-report.md")
        elif RERATE7:
            rec["scoreProvenance"] = (
                f"Cascade-7 rerate (dossier-quality-rerate-cascade7-20261226): "
                f"seed {pu.get('seed_previous_final'):.6f} -> "
                f"final {pu['rerate_final']:.6f}, "
                f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
                f"see CASCADE-7 amendment in all-countries-rerun-report.md")
        elif RERATE6:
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
    if RERATE9 or RERATE8 or RERATE7:
        verify_recordwise(before, doc, focal_ids or set())
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    return n

def main():
    agg = json.loads(AGG.read_text(encoding="utf-8"))
    finals = {}
    for region, pu in agg.get("per_unit", {}).items():
        finals[pu["rec_id"]] = pu
    # append-mode per-unit records (only-rec_id calls) also count
    for call in agg.get("calls", []) if isinstance(agg.get("calls"), list) else []:
        for region, pu in (call.get("per_unit") or {}).items():
            finals[pu["rec_id"]] = pu
    _fp = _focal_path()
    focal_country = load_focal_ids(_fp, "country") if (RERATE9 or RERATE8 or RERATE7) else None
    focal_admin1 = load_focal_ids(_fp, "admin1") if (RERATE9 or RERATE8 or RERATE7) else None
    with open(ROOT / "data" / ".apply.lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            nc = sync("country", ROOT / "data" / "countries.json", finals, focal_country)
            na = sync("admin1", ROOT / "data" / "admin1.json", finals, focal_admin1)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)
    print(f"synced countries={nc} admin1={na}")

if __name__ == "__main__":
    main()
