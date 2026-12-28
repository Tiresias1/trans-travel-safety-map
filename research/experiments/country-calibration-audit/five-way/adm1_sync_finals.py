#!/usr/bin/env python3
"""Sync ADM1 rerate finals into data/admin1.json.

Reads analysis/dossier_quality_rerate_adm1.json (+ the append aggregate
for leak-repair append-mode units, latest per_unit entry per focal),
and for every fully_rerated unit sets score = iterativeScore =
rerate_final and band = build_data.band_label(rerate_final), recording
scoreProvenance. Units not fully rerated keep their previous final
(uncovered by name in the report). No model calls. Scores only.
"""
from __future__ import annotations

import copy
import fcntl
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
from cascade9_run_date import require_run_date, iso_run_date  # noqa: E402
import cascade9_focal as C9F  # noqa: E402
import cascade9_freeze as C9Z  # noqa: E402
import cascade9_sync_guard as C9S  # noqa: E402
import harness as H  # noqa: E402
from build_data import band_label  # noqa: E402

# RERATE3=1 selects the CASCADE-3 aggregate/source; RERATE4=1, RERATE5=1,
# RERATE6=1, RERATE7=1, RERATE8=1 and RERATE9=1 (takes precedence, in
# that order) select the CASCADE-4/5/6/7/8/9 aggregate/source; defaults
# unchanged.
RERATE3 = os.environ.get("RERATE3") == "1"
RERATE4 = os.environ.get("RERATE4") == "1"
RERATE5 = os.environ.get("RERATE5") == "1"
RERATE6 = os.environ.get("RERATE6") == "1"
RERATE7 = os.environ.get("RERATE7") == "1"
RERATE8 = os.environ.get("RERATE8") == "1"
RERATE9 = os.environ.get("RERATE9") == "1"
CASCADE9_RUN_DATE = require_run_date() if RERATE9 else None
CASCADE9_RATED_AT = iso_run_date(CASCADE9_RUN_DATE) if RERATE9 else None
AGG = HERE / "analysis" / (
    "dossier_quality_rerate_adm1_cascade9.json" if RERATE9
    else "dossier_quality_rerate_adm1_cascade8.json" if RERATE8
    else "dossier_quality_rerate_adm1_cascade7.json" if RERATE7
    else "dossier_quality_rerate_adm1_cascade6.json" if RERATE6
    else "dossier_quality_rerate_adm1_cascade5.json" if RERATE5
    else "dossier_quality_rerate_adm1_cascade4.json" if RERATE4
    else "dossier_quality_rerate_adm1_cascade3.json" if RERATE3
    else "dossier_quality_rerate_adm1.json")
# CASCADE-7/8/9 focal scope (no hard-coded unit lists): only focals from
# the rerate focal file may have score/iterativeScore changed. RERATE8/9
# default to the tracked hermetic research/focal-cascade[89].json.
FOCAL7 = Path(os.environ.get("FOCAL7_PATH", "/tmp/wcape-forensics/focal-cascade7.json"))
FOCAL8 = Path(os.environ.get("FOCAL8_PATH", HERE / "research" / "focal-cascade8.json"))
FOCAL9 = Path(os.environ.get("FOCAL9_PATH", HERE / "research" / "focal-cascade9.json"))
def _focal_path():
    return FOCAL9 if RERATE9 else FOCAL8 if RERATE8 else FOCAL7
def _rerate_tag():
    return "RERATE9" if RERATE9 else "RERATE8" if RERATE8 else "RERATE7"
# Record-wise verification (RERATE7/8): focals may change only their score,
# iterativeScore, provenance/ratedAt and derived band; every other record
# may change only derived fields (band/ranks/spread/low-end flags,
# recomputed by tools/build_data.py). Any other diff -- sources, prose,
# blind payloads, identity fields -- is unexpected and aborts pre-write.
FOCAL_ALLOWED_FIELDS = {"score", "iterativeScore", "scoreProvenance", "ratedAt", "band"}
DERIVED_FIELDS = {"rank", "worldRank", "countryRank", "unitsInCountry",
                  "divisionSpread", "aggregationBlocked", "lowEndUncertain",
                  "floorBound", "rawEstimate", "band"}


def load_focal_ids(path, kind="admin1"):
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
AGG_APPEND = HERE / "analysis" / "dossier_quality_rerate_adm1_append.json"
RERATE9_ID = (f"dossier-quality-rerate-adm1-cascade9-{CASCADE9_RUN_DATE}"
              if RERATE9 else None)
FROZEN9 = (HERE / "runs" / RERATE9_ID / "frozen-presync.json"
           if RERATE9 else None)
PREP9 = Path(os.environ.get("CASCADE9_PREP_PATH", C9F.focal_paths(HERE)["prep"]))
COUNTRY_AGG9 = HERE / "analysis" / "dossier_quality_rerate_cascade9.json"


def _write_sync(admin1, per_unit, focal_ids):
    before = copy.deepcopy(admin1)
    synced, uncovered, missing = [], [], []
    for focal, pu in sorted(per_unit.items()):
        sid = pu.get("rec_id")
        rec = admin1.get(sid)
        if rec is None:
            missing.append(sid)
            continue
        if focal_ids is not None and sid not in focal_ids:
            continue
        if not pu.get("fully_rerated"):
            uncovered.append(sid)
            continue
        final_value = pu.get("rerate_final")
        if RERATE9:
            C9F.require_unit_domain(pu.get("seed_previous_final"),
                                    f"invalid ADM1 seed score: {sid}")
            C9F.require_unit_domain(final_value, f"invalid ADM1 final score: {sid}")
        final = float(final_value)
        rec["score"] = final
        rec["iterativeScore"] = final
        rec["band"] = band_label(final)
        if RERATE9:
            rec["ratedAt"] = CASCADE9_RATED_AT
        rec["scoreProvenance"] = {
            "source": (f"dossier-quality-rerate-adm1-cascade9-{CASCADE9_RUN_DATE}"
                       if RERATE9 else "dossier-quality-rerate-adm1-cascade8-20261228"
                       if RERATE8 else "dossier-quality-rerate-adm1-cascade7-20261226"
                       if RERATE7 else "dossier-quality-rerate-adm1-cascade6-20261226"
                       if RERATE6 else "dossier-quality-rerate-adm1-cascade5-20261130"
                       if RERATE5 else "dossier-quality-rerate-adm1-cascade4-20261130"
                       if RERATE4 else "dossier-quality-rerate-adm1-cascade3-20261130"
                       if RERATE3 else "dossier-quality-rerate-adm1-20261130"),
            "seed_previous_final": pu.get("seed_previous_final"),
            "rerate_final": final,
            "n_pairs_ok": pu.get("n_pairs_ok"),
            "n_pairs_completed": pu.get("n_pairs_completed"),
            "cost_usd": pu.get("cost_usd"),
        }
        synced.append(sid)
    if RERATE9 or RERATE8 or RERATE7:
        verify_recordwise(before, admin1, focal_ids or set())
    C9F.atomic_replace(Path(H.ADMIN1_PATH),
                       json.dumps(admin1, ensure_ascii=False, indent=1).encode("utf-8"))
    print(f"synced={len(synced)} uncovered_partial={len(uncovered)} "
          f"missing={len(missing)} of per_unit={len(per_unit)}", flush=True)
    if uncovered:
        print("uncovered:", ",".join(uncovered[:50]), flush=True)
    return 0


def _main_cascade9():
    # Both aggregates and both ordered input states are proved under the lock.
    with open(ROOT / "data" / ".apply.lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            verified = C9S.verify_joint_handoff(
                root=ROOT, fw=HERE, focal_path=FOCAL9, prep_path=PREP9,
                country_aggregate_path=COUNTRY_AGG9, admin1_aggregate_path=AGG,
                country_path=ROOT / "data" / "countries.json",
                admin1_path=Path(H.ADMIN1_PATH), run_date=CASCADE9_RUN_DATE,
                invoking_kind="admin1")
            validated = verified["admin1_finals"]
            per_unit = {f"region-{rid}": pu for rid, pu in validated.items()}
            admin1 = json.loads(verified["admin1_bytes"])
            return _write_sync(admin1, per_unit, set(validated))
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def main() -> int:
    if RERATE9:
        return _main_cascade9()
    per_unit = {}
    # Historical lanes retain append-only recovery when the primary is absent.
    if AGG.exists():
        per_unit.update(json.loads(AGG.read_text(encoding="utf-8")).get("per_unit", {}))
    if AGG_APPEND.exists():
        doc = json.loads(AGG_APPEND.read_text(encoding="utf-8"))
        per_unit.update(doc.get("per_unit", {}))
    focal_ids = load_focal_ids(_focal_path(), "admin1") if (RERATE8 or RERATE7) else None
    admin1 = H.load_admin1()
    return _write_sync(admin1, per_unit, focal_ids)

if __name__ == "__main__":
    sys.exit(main())
