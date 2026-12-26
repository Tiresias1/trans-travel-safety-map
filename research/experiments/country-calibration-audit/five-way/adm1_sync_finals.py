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

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import harness as H  # noqa: E402
from build_data import band_label  # noqa: E402

# RERATE3=1 selects the CASCADE-3 aggregate/source; RERATE4=1, RERATE5=1
# and RERATE6=1 (takes precedence, in that order) select the CASCADE-4/5/6
# aggregate/source; defaults unchanged.
RERATE3 = os.environ.get("RERATE3") == "1"
RERATE4 = os.environ.get("RERATE4") == "1"
RERATE5 = os.environ.get("RERATE5") == "1"
RERATE6 = os.environ.get("RERATE6") == "1"
AGG = HERE / "analysis" / (
    "dossier_quality_rerate_adm1_cascade6.json" if RERATE6
    else "dossier_quality_rerate_adm1_cascade5.json" if RERATE5
    else "dossier_quality_rerate_adm1_cascade4.json" if RERATE4
    else "dossier_quality_rerate_adm1_cascade3.json" if RERATE3
    else "dossier_quality_rerate_adm1.json")
AGG_APPEND = HERE / "analysis" / "dossier_quality_rerate_adm1_append.json"


def main() -> int:
    per_unit = {}
    if AGG.exists():
        per_unit.update(json.loads(AGG.read_text(encoding="utf-8")).get("per_unit", {}))
    if AGG_APPEND.exists():
        doc = json.loads(AGG_APPEND.read_text(encoding="utf-8"))
        per_unit.update(doc.get("per_unit", {}))
    admin1 = H.load_admin1()
    synced, uncovered, missing = [], [], []
    for focal, pu in sorted(per_unit.items()):
        sid = pu.get("rec_id")
        rec = admin1.get(sid)
        if rec is None:
            missing.append(sid)
            continue
        if not pu.get("fully_rerated"):
            uncovered.append(sid)
            continue
        final = float(pu["rerate_final"])
        rec["score"] = final
        rec["iterativeScore"] = final
        rec["band"] = band_label(final)
        rec["scoreProvenance"] = {
            "source": ("dossier-quality-rerate-adm1-cascade6-20261226"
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
    tmp = Path(H.ADMIN1_PATH).with_suffix(".tmp")
    tmp.write_text(json.dumps(admin1, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(Path(H.ADMIN1_PATH))
    print(f"synced={len(synced)} uncovered_partial={len(uncovered)} "
          f"missing={len(missing)} of per_unit={len(per_unit)}", flush=True)
    if uncovered:
        print("uncovered:", ",".join(uncovered[:50]), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
