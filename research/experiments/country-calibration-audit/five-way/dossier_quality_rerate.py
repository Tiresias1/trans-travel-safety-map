#!/usr/bin/env python3
"""Cascade stage 2: parent-anchored II pairwise re-rate of changed units.

For each unit whose dossier was regenerated+written in cascade stage 1
(manifest status "written"), re-rate with the same harness/protocol as
uk_nations_fix.py: combined A/B anchored pairwise via nh_ri_comparison
COMBINED machinery + global_adm1_iterative DIRECTIVE, v4 system from
single_rate_v4, slot RNG seeded, model balancing via GA.pick_model_balanced
(least-used for focal over the 7 manifest models), one attempt per pairing,
no retries, resume-safe, single-writer, sequential.

Pairings per changed unit (schedule: repeat 1 all, then repeat 2):
  - admin1 focal: vs parent country dossier (render_country_dossier,
    include_regimes) + vs 2 nearest siblings within ISO3 by previous final
    score (tie-break sid). Partners frozen (never updated).
  - country focal: vs 3 nearest other countries by previous final score
    (tie-break ISO code). Partners frozen.
Repeats = 2, so 6 calls per changed unit (3 partners x 2).
Seed: previous final score (data iterativeScore else score) -- NOT a
0.75*parent reseed (drift finding: seed weight after 20 updates ~1.2%).
Update rule: GA.alpha_for_update from update 1 (0.20), focal only.

Does NOT write data scores (prior-rerate precedent: finals are synced by
the coordinator). Finals: analysis/dossier_quality_rerate.json +
research/dossier-quality-manifest.json (rerate pair counts + cost + finals).
Budget guard: stops at MAX_USD_RERATE (default $10) and reports partial.
Credential read only by provider_models.
"""
from __future__ import annotations

import json
import os
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
from cascade9_run_date import require_run_date  # noqa: E402
import cascade9_focal as C9F  # noqa: E402
import cascade9_freeze as C9Z  # noqa: E402
import global_adm1_iterative as GA  # noqa: E402
import harness as H  # noqa: E402
import provider_models as PM  # noqa: E402  ( noqa: F401 - adapter-only credential path)
import single_rate_v4 as V4  # noqa: E402

# ADM1 mode: `python3 dossier_quality_rerate.py adm1` re-rates ADM1 focals
# (parent + 2 nearest siblings, partners frozen) from the ADM1 cascade
# manifest, into its own run dir/aggregate. argv[1] may be "adm1" (full,
# priority-ordered) or "adm1:<rec_id>" (append mode for one unit).
_ADM1 = len(sys.argv) > 1 and (sys.argv[1] == "adm1" or sys.argv[1].startswith("adm1:"))
ADM1 = _ADM1
# RERATE2 (CASCADE-2, 2026-12-14): rate only the units newly written by
# the cascade-2 pass (from the cascade2 manifest), into their own run
# dir / aggregate, so the adopted first-pass aggregates are never
# overwritten. Seeds/partners: ADM1 from the frozen pre-sync snapshot
# (uncovered units' live finals still equal it -- verified); country
# from live previous finals. New pair-history starts fresh here.
RERATE2 = os.environ.get("RERATE2") == "1"
# RERATE3 (CASCADE-3, 2026-12-18): same pattern for the units newly
# written by the cascade-3 pass (from the cascade3 manifests), into
# their own run dirs / aggregates. RERATE3 takes precedence over
# RERATE2 when both are set.
RERATE3 = os.environ.get("RERATE3") == "1"
# RERATE4 (CASCADE-4, 2026-12-19): same pattern for the units newly
# written by the cascade-4 pass (from the cascade4 manifests), into
# their own run dirs / aggregates. RERATE4 takes precedence over
# RERATE3/RERATE2 when both are set.
RERATE4 = os.environ.get("RERATE4") == "1"
# RERATE5 (CASCADE-5, 2026-12-20): same pattern for cascade-5 writes.
# RERATE5 takes precedence over RERATE4/RERATE3/RERATE2 when set. Own
# run dir/aggregate/manifest, frozen-presync seeds/partners, fresh
# session cap, no partner recomputation, zero-transport-failure
# aggregate discipline (unchanged).
RERATE5 = os.environ.get("RERATE5") == "1"
# RERATE6 (CASCADE-6, 2026-12-26): rate the CASCADE-6 focal set from
# /tmp/wcape-forensics/focal-cascade6.json (rendered blind payload changed
# vs git HEAD baseline; scope from that file, no hard-coded unit lists),
# into fresh 20261226 run dirs / aggregates. Seeds/partners/priority from
# the frozen pre-sync snapshot in the run dir (countries AND admin1),
# never recomputed from live synced data. Transport failures are retried
# bounded (in-run) until zero; rejected (model) calls are not retried.
# RERATE6 takes precedence over RERATE5..2 when set.
RERATE6 = os.environ.get("RERATE6") == "1"
_FOCAL6 = Path("/tmp/wcape-forensics/focal-cascade6.json")
def _rerate6_focals():
    doc = json.loads(_FOCAL6.read_text(encoding="utf-8"))
    out = []
    for f in doc["focals"]:
        if _ADM1 and f["kind"] != "admin1": continue
        if not _ADM1 and f["kind"] != "country": continue
        out.append({"kind": f["kind"], "rec_id": f["rec_id"], "name": f.get("name"),
                    "status": "written", "sweep_confidence": "", "focal6_category": f.get("category")})
    return out
# RERATE7 (CASCADE-7, 2026-12-26): same pattern for the CASCADE-7 focal
# set from research/focal-cascade7.json (rendered blind payload
# changed vs the c27c4211 pre-remediation LIVE baseline), fresh cascade7
# run dirs / aggregates, frozen-presync seeds/partners/priority from the
# pre-rerate working snapshot, zero-transport-failure discipline.
# RERATE7 takes precedence over RERATE6..2 when set.
RERATE7 = os.environ.get("RERATE7") == "1"
_FOCAL7 = HERE / "research" / "focal-cascade7.json"
def _rerate7_focals():
    doc = json.loads(_FOCAL7.read_text(encoding="utf-8"))
    out = []
    for f in doc["focals"]:
        if _ADM1 and f["kind"] != "admin1": continue
        if not _ADM1 and f["kind"] != "country": continue
        out.append({"kind": f["kind"], "rec_id": f["rec_id"], "name": f.get("name"),
                    "status": "written", "sweep_confidence": "", "focal7_category": f.get("category")})
    return out
# RERATE9 (CASCADE-9, explicit CASCADE9_RUN_DATE): same pattern for the focal
# set from research/focal-cascade9.json (rendered blind payload changed
# vs the c7b7c06f pre-regen baseline), fresh cascade9 run dirs /
# aggregates, frozen-presync seeds/partners/priority from the
# pre-rerate snapshot, zero-transport-failure discipline.
# RERATE9 takes precedence over RERATE8..2 when set.
RERATE9 = os.environ.get("RERATE9") == "1"
CASCADE9_RUN_DATE = require_run_date() if RERATE9 else None
_FOCAL9 = Path(os.environ.get("FOCAL9_PATH", HERE / "research" / "focal-cascade9.json"))
_PREP9 = Path(os.environ.get("CASCADE9_PREP_PATH", C9F.focal_paths(HERE)["prep"]))
def _rerate9_focals():
    doc = json.loads(_FOCAL9.read_text(encoding="utf-8"))
    out = []
    for f in doc["focals"]:
        if _ADM1 and f["kind"] != "admin1": continue
        if not _ADM1 and f["kind"] != "country": continue
        out.append({"kind": f["kind"], "rec_id": f["rec_id"], "name": f.get("name"),
                    "status": "written", "sweep_confidence": "", "focal9_category": f.get("category")})
    return out
# RERATE8 (CASCADE-8, 2026-12-28): same pattern for the CASCADE-8 focal
# set from research/focal-cascade8.json (rendered blind payload changed
# vs the 90dabf76 pre-regen baseline, incl. parent-framework children
# of the 8 regenerated countries), fresh cascade8 run dirs /
# aggregates, frozen-presync seeds/partners/priority from the
# pre-rerate snapshot, zero-transport-failure discipline.
# RERATE8 takes precedence over RERATE7..2 when set.
RERATE8 = os.environ.get("RERATE8") == "1"
_FOCAL8 = Path(os.environ.get("FOCAL8_PATH", HERE / "research" / "focal-cascade8.json"))
def _rerate8_focals():
    doc = json.loads(_FOCAL8.read_text(encoding="utf-8"))
    out = []
    for f in doc["focals"]:
        if _ADM1 and f["kind"] != "admin1": continue
        if not _ADM1 and f["kind"] != "country": continue
        out.append({"kind": f["kind"], "rec_id": f["rec_id"], "name": f.get("name"),
                    "status": "written", "sweep_confidence": "", "focal8_category": f.get("category")})
    return out
def _active_focals():
    return (_rerate9_focals() if RERATE9 else _rerate8_focals() if RERATE8
            else _rerate7_focals() if RERATE7 else _rerate6_focals())
_FOCAL_CAT = ("focal9_category" if RERATE9 else "focal8_category" if RERATE8
              else "focal7_category" if RERATE7 else "focal6_category")
def _rerate_id(suffix):
    return (f"dossier-quality-rerate-adm1-{suffix}-20261130" if _ADM1
            else f"dossier-quality-rerate-{suffix}-20261130")
def _rerate6_id():
    return ("dossier-quality-rerate-adm1-cascade6-20261226" if _ADM1
            else "dossier-quality-rerate-cascade6-20261226")
def _rerate7_id():
    return ("dossier-quality-rerate-adm1-cascade7-20261226" if _ADM1
            else "dossier-quality-rerate-cascade7-20261226")
def _rerate8_id():
    return ("dossier-quality-rerate-adm1-cascade8-20261228" if _ADM1
            else "dossier-quality-rerate-cascade8-20261228")
def _rerate9_id():
    return ("dossier-quality-rerate-adm1-cascade9-" + CASCADE9_RUN_DATE if _ADM1
            else "dossier-quality-rerate-cascade9-" + CASCADE9_RUN_DATE)
RUN_ID = (_rerate9_id() if RERATE9 else
          _rerate8_id() if RERATE8 else
          _rerate7_id() if RERATE7 else
          _rerate6_id() if RERATE6 else
          _rerate_id("cascade5") if RERATE5 else
          _rerate_id("cascade4") if RERATE4 else
          _rerate_id("cascade3") if RERATE3 else
          _rerate_id("cascade2") if RERATE2 else
          ("dossier-quality-rerate-adm1-20261130" if _ADM1
           else "dossier-quality-rerate-20261130"))
RUN_DIR = HERE / "runs" / RUN_ID
def _rerate_agg(suffix):
    return (f"dossier_quality_rerate_adm1_{suffix}.json" if _ADM1
            else f"dossier_quality_rerate_{suffix}.json")
AGGREGATE = HERE / "analysis" / (
    _rerate_agg("cascade9") if RERATE9 else
    _rerate_agg("cascade8") if RERATE8 else
    _rerate_agg("cascade7") if RERATE7 else
    _rerate_agg("cascade6") if RERATE6 else
    _rerate_agg("cascade5") if RERATE5 else
    _rerate_agg("cascade4") if RERATE4 else
    _rerate_agg("cascade3") if RERATE3 else
    _rerate_agg("cascade2") if RERATE2 else
    ("dossier_quality_rerate_adm1.json" if _ADM1
     else "dossier_quality_rerate_broader.json"))
# only-rec_id (append) mode never overwrites AGGREGATE: its per-call finals
# accumulate in this separate file instead (leak-repair-20261128 guardrail).
AGGREGATE_APPEND = HERE / "analysis" / (
    "dossier_quality_rerate_adm1_append.json" if _ADM1
    else "dossier_quality_rerate_append.json")
def _rerate_manifest(suffix):
    return (f"dossier-quality-manifest-adm1-{suffix}.json" if _ADM1
            else f"dossier-quality-manifest-{suffix}.json")
MANIFEST = HERE / "research" / (
    _rerate_manifest("cascade9") if RERATE9 else
    _rerate_manifest("cascade8") if RERATE8 else
    _rerate_manifest("cascade7") if RERATE7 else
    _rerate_manifest("cascade6") if RERATE6 else
    _rerate_manifest("cascade5") if RERATE5 else
    _rerate_manifest("cascade4") if RERATE4 else
    _rerate_manifest("cascade3") if RERATE3 else
    _rerate_manifest("cascade2") if RERATE2 else
    ("dossier-quality-manifest-adm1.json" if _ADM1
     else "dossier-quality-manifest.json"))
SEED = C9F.RERATE_SEED
REPEATS = C9F.RERATE_REPEATS
MAX_USD_RERATE = Decimal("10.00")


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


def prev_final(rec):
    for k in ("iterativeScore", "score"):
        v = rec.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def _fatal_cascade9_status(status):
    """Stopped/failed outcomes are explicit terminal failures, never coverage."""
    return (isinstance(status, str) and (status in {"stopped", "failed", "failure"}
            or status.startswith("stopped_") or status.endswith("_failed")))


def admin1_dossier(sid, rec, admin1, countries):
    base = H.render_admin1_dossier(sid, rec.get("iso3"), admin1, countries)
    if rec.get("blindSummary"):
        assert GA.build_dossier(base, "UNUSED", True) == base
        return base
    # Canonical GA construction (global_adm1_iterative): neutralize the
    # summary with the PARENT name + sibling names + score values, so
    # parent identity never survives into the rendered dossier. (An
    # empty parent_name here left "in Albania"-class leaks in every
    # no-blindSummary record's rendered text.)
    iso = str(rec.get("iso3"))
    parent = countries.get(iso) or {}
    parent_name = str(parent.get("name") or "")
    sibs = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
    score_vals = [rec.get("score"), rec.get("iterativeScore"),
                  parent.get("score"), parent.get("iterativeScore")]
    return GA.build_dossier(base, H.neutralize(str(rec.get("summary") or ""), str(rec.get("name")),
                                              iso, parent_name, score_vals, sibs), False)


def _preflight_cascade9():
    """Complete every CASCADE-9 input/stale assertion before launch writes."""
    if len(sys.argv) > 1 and sys.argv[1] != "adm1":
        raise SystemExit("RERATE9 does not permit append/only-rec_id mode")
    kind = "admin1" if ADM1 else "country"
    ids = C9F.rerate_run_ids(CASCADE9_RUN_DATE)
    C9F.require(RUN_ID == ids[kind], "RERATE9 run ID/date mismatch")
    C9F.require(RUN_DIR.is_dir(), f"missing freeze run directory: {RUN_DIR}")
    entries = list(RUN_DIR.iterdir())
    C9F.require(len(entries) == 1 and entries[0].name == "frozen-presync.json"
                and entries[0].is_file(),
                f"fresh RERATE9 run dir may contain only frozen-presync.json: {entries}")
    C9F.require(not AGGREGATE.exists(), f"stale RERATE9 aggregate: {AGGREGATE}")
    frozen_path = RUN_DIR / "frozen-presync.json"
    other_kind = "country" if kind == "admin1" else "admin1"
    other_frozen = HERE / "runs" / ids[other_kind] / "frozen-presync.json"
    C9F.require(other_frozen.is_file()
                and other_frozen.read_bytes() == frozen_path.read_bytes(),
                "country/ADM1 frozen snapshots are missing or not byte-identical")
    frozen, focal, data = C9Z.validate_frozen_for_rerate(
        root=ROOT, fw=HERE, frozen_path=frozen_path,
        focal_path=_FOCAL9, run_date=CASCADE9_RUN_DATE, prep_path=_PREP9)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected_manifest_id = C9F.regen_run_ids(CASCADE9_RUN_DATE)[kind]
    C9F.require(manifest.get("run_id") == expected_manifest_id,
                "RERATE9 manifest run ID/date mismatch")
    C9F.require("rerate_run_id" not in manifest and "rerate_uncovered" not in manifest,
                "RERATE9 manifest was already touched")
    records = manifest.get("records")
    C9F.require(isinstance(records, list), "RERATE9 manifest records must be a list")
    working = data["cur_a"] if ADM1 else data["cur_c"]
    written = set()
    seen = set()
    for rec in records:
        C9F.require(isinstance(rec, dict) and rec.get("kind") == kind,
                    "wrong-kind RERATE9 manifest entry")
        rid = rec.get("rec_id")
        C9F.require(isinstance(rid, str) and rid and rid not in seen,
                    "missing/duplicate RERATE9 manifest rec_id")
        seen.add(rid)
        C9F.require(rid in working and working[rid].get("name") == rec.get("name"),
                    f"manifest/working identity mismatch: {kind}:{rid}")
        C9F.require("rerate" not in rec and "rerate_tier" not in rec
                    and "focal9_category" not in rec,
                    f"rerate-contaminated manifest entry: {kind}:{rid}")
        if rec.get("status") == "written":
            written.add((kind, rid))
    forced = {key for key in C9F.parse_typed_labels(frozen.get("forced_ids")) if key[0] == kind}
    regenerated = {key for key in C9F.parse_typed_labels(focal.get("regen_set")) if key[0] == kind}
    C9F.require(written == forced == regenerated,
                f"RERATE9 typed written/forced/regenerated mismatch: {written}, {forced}, {regenerated}")
    expected_focals = C9F.focal_typed_ids(focal, kind)
    active = _active_focals()
    active_keys = {(entry["kind"], entry["rec_id"]) for entry in active}
    C9F.require(len(active) == len(active_keys) and active_keys == set(expected_focals),
                "active RERATE9 focal scope mismatch")
    for entry in active:
        C9F.require(expected_focals[(entry["kind"], entry["rec_id"])] == entry.get("name"),
                    "active focal/name mismatch")
    return frozen, focal, data


def _launch_cascade9():
    # Revalidate immediately before the first mkdir/lock/write/provider call.
    _preflight_cascade9()
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    with (RUN_DIR / "writer.lock").open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))


def main():
    if RERATE9:
        _preflight_cascade9()
    else:
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        (RUN_DIR / "writer.lock").write_text(str(__import__("os").getpid()))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    # Frozen pre-sync snapshot (a5c1a7a6^ scores): seeds, priority order
    # and partner selection MUST come from here, never from live data.
    # Live data now holds synced rerate finals, which would recompute
    # different nearest siblings on resume and re-rate synced units
    # with non-frozen partners (2026-12-07 follow-up incident).
    if RERATE9 or RERATE8 or RERATE7 or RERATE6:
        # Focal scope replaces manifest-written scope; the cascade6/7/8/9
        # manifest file is only the merge target for rerate fields/
        # rerate_uncovered (must exist; created by the freeze step from
        # the cascade manifests plus focal-only entries if absent).
        manifest.setdefault("records", [])
        _by_id = {m["rec_id"]: m for m in manifest["records"]}
        for _fm in _active_focals():
            if _fm["rec_id"] in _by_id:
                _by_id[_fm["rec_id"]][_FOCAL_CAT] = _fm.get(_FOCAL_CAT)
            else:
                _m = dict(_fm); manifest["records"].append(_m); _by_id[_fm["rec_id"]] = _m
    _frozen = None
    _fp = RUN_DIR / "frozen-presync.json"
    if RERATE9 or RERATE8 or RERATE7 or RERATE6:
        if not _fp.exists():
            raise SystemExit(f"{'RERATE9' if RERATE9 else 'RERATE8' if RERATE8 else 'RERATE7' if RERATE7 else 'RERATE6'} requires frozen presync snapshot at {_fp}")
        _frozen = json.loads(_fp.read_text(encoding="utf-8"))
    elif ADM1:
        if not _fp.exists() and (RERATE2 or RERATE3 or RERATE4 or RERATE5):
            _fp = (HERE / "runs" / "dossier-quality-rerate-adm1-20261130"
                   / "frozen-presync.json")
        if _fp.exists():
            _frozen = json.loads(_fp.read_text(encoding="utf-8"))
    def _frozen_seed(rid):
        ent = (_frozen or {}).get("admin1", {}).get(rid)
        return ent.get("prev_final") if ent else None
    def _frozen_country_seed(iso):
        if not _frozen: return None
        ent = (_frozen.get("countries") or {}).get(iso)
        return ent.get("prev_final") if isinstance(ent, dict) else ent
    if RERATE9:
        _focal_keys = {(f["kind"], f["rec_id"]) for f in _active_focals()}
        changed = [m for m in manifest.get("records", [])
                   if (m.get("kind"), m.get("rec_id")) in _focal_keys]
        _changed_keys = {(m.get("kind"), m.get("rec_id")) for m in changed}
        C9F.require(len(changed) == len(_changed_keys) and _changed_keys == _focal_keys,
                    "RERATE9 changed scope is not exactly the typed focal scope")
    elif RERATE8 or RERATE7 or RERATE6:
        # Focal lanes: scope is the focal file, not manifest status.
        # A repaired record can still carry a stale cascade-manifest
        # status ("rejected") while its data payload was gated-clean
        # and written by the repair lane (CASCADE-7 IND + 4 ADM1);
        # filtering on manifest status would silently drop focals and
        # falsely satisfy rerate_uncovered==[]. Include every focal
        # entry appended above / present in the manifest.
        _focal_ids = {f["rec_id"] for f in _active_focals()}
        changed = [m for m in manifest.get("records", [])
                   if m.get("status") == "written" or m["rec_id"] in _focal_ids]
    else:
        changed = [m for m in manifest.get("records", []) if m.get("status") == "written"]
    # Tiered rerating (supervisor decision): HIGH-confidence flags first,
    # then MEDIUM (budget guard may stop coverage; uncovered are reported).
    def _tier(m):
        return 0 if str(m.get("sweep_confidence") or "").lower() == "high" else 1
    if ADM1:
        # Priority under the $10 cap: units whose previous final is
        # farthest from equilibrium (parent final) first, then tier.
        _countries_for_priority = load_stable(H.COUNTRIES_PATH)
        _admin1_for_priority = load_stable(H.ADMIN1_PATH)
        def _dist(m):
            rec = _admin1_for_priority.get(m["rec_id"]) or {}
            seed = _frozen_seed(m["rec_id"]) if _frozen else prev_final(rec)
            if _frozen:
                pfinal = _frozen_country_seed(str(rec.get("iso3")))
            else:
                parent = _countries_for_priority.get(rec.get("iso3")) or {}
                pfinal = prev_final(parent)
            if seed is None or pfinal is None:
                return 0.0
            return abs(seed - pfinal)
        changed.sort(key=lambda m: (-_dist(m), _tier(m), m["kind"], str(m.get("name"))))
    else:
        changed.sort(key=lambda m: (_tier(m), m["kind"], str(m.get("name"))))
    for m in changed:
        m["rerate_tier"] = "high" if _tier(m) == 0 else "medium"
        if ADM1:
            m["rerate_tier"] = "farthest-from-equilibrium"
    if ADM1:
        only = sys.argv[1].split(":", 1)[1] if sys.argv[1].startswith("adm1:") else None
    else:
        only = sys.argv[1] if len(sys.argv) > 1 else None
    if only:
        changed = [m for m in changed if m["rec_id"] == only]
        if not changed:
            # Leak-repair lane: a repaired unit that was never a manifest
            # focal (e.g. TCA cascade-rejected / SLB not in manifest) is
            # scheduled from its live dossier in data/countries.json, seeded
            # at its previous final. The synthesized entry is scheduling
            # only; it is never written back to the manifest records.
            if not ADM1 and only in H.load_countries():
                changed = [{"kind": "country", "rec_id": only,
                            "status": "written", "rerate_tier": "medium",
                            "synthesized_for_leak_repair": True}]
            elif ADM1 and only in H.load_admin1():
                changed = [{"kind": "admin1", "rec_id": only,
                            "status": "written", "rerate_tier": "farthest-from-equilibrium",
                            "synthesized_for_leak_repair": True}]
            else:
                raise SystemExit(f"only rec_id {only} not in {'admin1' if ADM1 else 'countries'}")
    # v4 system + directive, models
    sys_texts = set()
    for key in ("countries", "admin1"):
        for c in V4.build(key):
            sys_texts.add(c["_system"])
    if len(sys_texts) != 1:
        raise RuntimeError("v4 system differs between cells")
    base_system = sys_texts.pop()
    system = base_system + GA.DIRECTIVE
    fman = json.loads((HERE / "frozen" / "single_rate_v4_manifest.json").read_text(encoding="utf-8"))
    models = list(fman["models"].keys())
    if len(models) != 7:
        raise RuntimeError(f"expected 7 models, got {models}")
    countries = load_stable(H.COUNTRIES_PATH)
    admin1 = load_stable(H.ADMIN1_PATH)

    # Build focal/partner dossiers + schedule
    units = {}   # focal_region -> dict
    excluded = {}  # region -> leaks (gap_leak, recorded)
    dossiers = {}
    name_of = {}
    schedule = []  # (focal_region, partner_region, repeat)
    for m in changed:
        kind, rec_id = m["kind"], m["rec_id"]
        if kind == "country":
            rec = countries.get(rec_id)
            if rec is None:
                continue
            focal = rec_id
            seed = _frozen_country_seed(rec_id) if _frozen else prev_final(rec)
            if seed is None:
                continue
            dossiers[focal] = H.render_country_dossier(rec_id, countries, include_regimes=True)
            name_of[focal] = str(rec.get("name"))
            if _frozen:
                # Frozen country partners: 3 nearest by pre-sync final.
                others = sorted(((_frozen_country_seed(code), code) for code in countries
                                 if code != rec_id and _frozen_country_seed(code) is not None),
                                key=lambda t: (abs(t[0] - seed), t[1]))
            else:
                others = sorted(((prev_final(r), code) for code, r in countries.items() if code != rec_id and prev_final(r) is not None),
                                key=lambda t: (abs(t[0] - seed), t[1]))
            partners = [code for _, code in others[:3]]
            for p in partners:
                dossiers[p] = H.render_country_dossier(p, countries, include_regimes=True)
                name_of[p] = str(countries[p].get("name"))
        else:
            rec = admin1.get(rec_id)
            if rec is None:
                continue
            focal = f"{rec_id}:{rec.get('name')}"
            seed = _frozen_seed(rec_id) if _frozen else prev_final(rec)
            if seed is None:
                continue
            iso = str(rec.get("iso3"))
            dossiers[focal] = admin1_dossier(rec_id, rec, admin1, countries)
            name_of[focal] = str(rec.get("name"))
            parent_region = f"{iso}:country"
            dossiers[parent_region] = H.render_country_dossier(iso, countries, include_regimes=True)
            name_of[parent_region] = f"{countries.get(iso, {}).get('name')} (country-format reference)"
            partners = [parent_region]
            if _frozen:
                # Frozen partners: nearest siblings by pre-sync final.
                sibs = sorted(((_frozen_seed(sid), sid) for sid, r in admin1.items()
                               if r.get("iso3") == iso and sid != rec_id
                               and _frozen_seed(sid) is not None),
                              key=lambda t: (abs(t[0] - seed), t[1]))
            else:
                sibs = sorted(((prev_final(r), sid) for sid, r in admin1.items()
                               if r.get("iso3") == iso and sid != rec_id and prev_final(r) is not None),
                              key=lambda t: (abs(t[0] - seed), t[1]))
            for _, sid in sibs[:2]:
                preg = f"{sid}:{admin1[sid].get('name')}"
                dossiers[preg] = admin1_dossier(sid, admin1[sid], admin1, countries)
                name_of[preg] = str(admin1[sid].get("name"))
                partners.append(preg)
        units[focal] = {"kind": kind, "rec_id": rec_id, "seed": seed, "partners": partners}
        for rep in range(1, REPEATS + 1):
            for p in partners:
                schedule.append((focal, p, rep))
    # Preflight: leak gate on every dossier (skip-and-record, never rated).
    # The constant ADM1 template header ("PARENT NATIONAL FRAMEWORK")
    # collides with the sibling token "national" (PNG/GRL parents) and
    # is renderer chrome, not dossier content; strip that exact line
    # before gating (no-op for country dossiers, which lack the line).
    _CHROME = [
        ("PARENT NATIONAL FRAMEWORK (shared context for every "
         "dossier \u2014 no score is given)"),
        ("### DATA STATUS\nThis division's assessment is a flagged "
         "estimate from national-level knowledge of its distinct legal "
         "system, not a dedicated research dossier. Rate what it "
         "supports; do not treat thin data as either safety or danger."),
    ]
    for region, text in dossiers.items():
        for _chrome in _CHROME:
            text = text.replace(_chrome, "")
        # identify record for leak check
        if region in countries and ":" not in region:
            rec_name = str(countries[region].get("name")); parent_name = rec_name; iso = region; sibs = []
        elif region.endswith(":country"):
            iso = region.split(":")[0]; rec_name = str(countries.get(iso, {}).get("name")); parent_name = rec_name
            sibs = []
        else:
            sid = region.split(":")[0]; rec = admin1.get(sid, {})
            rec_name = str(rec.get("name")); iso = str(rec.get("iso3"))
            parent_name = str((countries.get(iso) or {}).get("name") or "")
            sibs = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
        leaks = H.find_identity_leaks(text, rec_name, parent_name, iso, sibs)
        if leaks:
            # Skip-and-record (not fail-closed): a leaky dossier must never
            # reach a rater; the unit is recorded as gap_leak and re-blinded
            # in a follow-up repair lane, then rerated.
            excluded.setdefault(region, leaks)
            continue
        try:
            H.assert_user_text_clean(text, f"dossier:{region}")
        except Exception as e:
            excluded.setdefault(region, ["user_text_not_clean"])
            print(f"gap_user_text: {region}: {str(e)[:120]}", flush=True)
            continue
    units = {f: u for f, u in units.items() if f not in excluded}
    schedule = [(f, p, r) for (f, p, r) in schedule
                if f not in excluded and p not in excluded]
    if excluded:
        print(f"gap_leak_excluded={json.dumps(excluded)}", flush=True)
    print(f"changed_units={len(units)} schedule_calls={len(schedule)} "
          f"system_sha={V4.sha(system)} seed={SEED}", flush=True)

    if RERATE9:
        _launch_cascade9()
    pair_history = RUN_DIR / "pair-history.json"
    scores = {f: u["seed"] for f, u in units.items()}
    update_counts = {f: 0 for f in units}
    model_usage = {f: Counter() for f in units}
    iterations = []
    total = Decimal("0")
    slot_rng = random.Random(SEED + 7)
    model_rng = random.Random(SEED + 99)
    if pair_history.exists():
        hist = json.loads(pair_history.read_text(encoding="utf-8"))
        if hist.get("seed") != SEED:
            raise SystemExit("pair-history seed mismatch")
        iterations = hist["iterations"]; scores = dict(hist["running_scores"])
        update_counts = dict(hist["update_counts"])
        slot_rng = GA._rng_state_from_json(hist["slot_rng_state"])
        model_rng = GA._rng_state_from_json(hist["model_rng_state"])
        # Append mode: preserve every prior region's model usage, and seed
        # any focal that was gap-excluded in the original run (hence absent
        # from history, e.g. DEU) from its previous final in data.
        model_usage = {r: Counter(c) for r, c in hist["model_usage"].items()}
        for r, u in units.items():
            model_usage.setdefault(r, Counter())
            scores.setdefault(r, u["seed"])
            update_counts.setdefault(r, 0)
        seeds_all = dict(hist.get("seeds", {}))
        seeds_all.update({f: u["seed"] for f, u in units.items()})
        total = Decimal(hist.get("total_usd", "0"))
        print(f"resuming: {len(iterations)} done, "
              f"{len(schedule) if only else len(schedule)-len(iterations)} remaining", flush=True)

    # only-rec_id is append mode: the current schedule holds just this
    # unit's pairings, appended after the prior run's iterations. Iteration
    # numbers continue from len(iterations)+1; RNG state resumes from
    # pair-history and is never reset.
    base_iter = len(iterations)
    # Schedule only (focal, partner, repeat) triples not already attempted:
    # append mode must not re-rate a partial unit's completed pairs, and a
    # stripped transport_failure entry must be re-scheduled on rerun.
    # (Transport failures never applied a score update, so stripping
    # their history entries cannot corrupt finals.)
    done_triples = {(e["focal"], e["partner"], e["repeat"])
                    for e in iterations}
    schedule = [s for s in schedule if s not in done_triples]
    planned_total = base_iter + len(schedule) if only else len(schedule)
    remaining = schedule

    def write_hist():
        pair_history.write_text(json.dumps({
            "run_id": RUN_ID, "seed": SEED, "n_calls_planned": planned_total,
            "system_sha256": V4.sha(system), "base_system_sha256": V4.sha(base_system),
            "seeds": seeds_all if pair_history.exists() and only else {f: u["seed"] for f, u in units.items()},
            "running_scores": scores, "update_counts": update_counts,
            "model_usage": {r: dict(c) for r, c in model_usage.items()},
            "slot_rng_state": GA._rng_state_to_json(slot_rng),
            "model_rng_state": GA._rng_state_to_json(model_rng),
            "total_usd": str(total), "iterations": iterations}, indent=1, ensure_ascii=False), encoding="utf-8")

    # Fresh-cap resume: the $10 budget applies to this invocation's
    # spend (total loaded from pair-history is the prior cumulative),
    # so a resumed run may spend another MAX_USD_RERATE beyond it.
    session_start_total = total
    stopped = None
    for offset, (focal, partner, rep) in enumerate(remaining):
        iteration = base_iter + offset + 1
        if total - session_start_total >= MAX_USD_RERATE:
            stopped = (f"MAX_USD_RERATE {MAX_USD_RERATE} (fresh cap) reached "
                       f"at session spend {total - session_start_total}, "
                       f"cumulative {total}")
            print(stopped, flush=True); break
        slots = [focal, partner]; slot_rng.shuffle(slots)
        a_region, b_region = slots
        model_key = GA.pick_model_balanced(model_rng, focal, model_usage, models)
        for r in (a_region, b_region):
            if r in units:
                model_usage[r][model_key] += 1
        user_text = GA.combined_user(dossiers, a_region, b_region)
        result = GA._do_one(RUN_DIR, iteration, model_key, a_region, b_region, system, user_text)
        if RERATE9 or RERATE8 or RERATE7 or RERATE6:
            # Bounded transport retry (RERATE6/7/8/9 discipline: zero transport
            # failures in the adopted aggregate). Retry the same pairing
            # with a fresh balanced model pick, up to 5 attempts total;
            # transport failures never applied an update, so retrying
            # cannot corrupt finals. Rejected/stopped are NOT retried.
            _tries = 1
            while result.get("status") == "transport_failure" and _tries < 5:
                _tries += 1
                _mk = GA.pick_model_balanced(model_rng, focal, model_usage, models)
                for r in (a_region, b_region):
                    if r in units: model_usage[r][_mk] += 1
                print(f"  transport_retry iteration={iteration} attempt={_tries} model={_mk}", flush=True)
                _r = GA._do_one(RUN_DIR, iteration, _mk, a_region, b_region, system, user_text)
                if "cost_usd" in _r: total += Decimal(_r["cost_usd"])
                if _r.get("status") != "transport_failure":
                    result = _r; model_key = _mk; break
                result = _r
        entry = {"iteration": iteration, "repeat": rep, "focal": focal, "partner": partner,
                 "model": model_key, "A_region": a_region, "B_region": b_region,
                 "status": result["status"]}
        if "cost_usd" in result:
            entry["cost_usd"] = result["cost_usd"]; total += Decimal(result["cost_usd"])
        if result["status"] == "ok":
            entry["A_rating"] = result["A_rating"]; entry["B_rating"] = result["B_rating"]
            rating = result["A_rating"] if a_region == focal else result["B_rating"]
            update_counts[focal] += 1
            alpha = GA.alpha_for_update(update_counts[focal])
            old = scores[focal]; new = (1 - alpha) * old + alpha * rating
            entry["update"] = {"region": focal, "update_number": update_counts[focal],
                               "alpha": alpha, "rating": rating, "old_score": old, "new_score": new}
            scores[focal] = new
        iterations.append(entry); write_hist()
        print(f"  {iteration}/{planned_total} focal={name_of[focal]} vs {name_of[partner]} "
              f"rep={rep} status={result['status']} score={scores[focal]:.4f} total={total}", flush=True)
        if RERATE9 and _fatal_cascade9_status(result.get("status")):
          stopped = (f"{result['status']} at iteration {iteration}: "
                     f"{focal} vs {partner}; rating explicitly failed")
          print(stopped, flush=True)
          break

    # Per-unit summary + manifest/aggregate (finals NOT synced to data scores)
    per_unit = {}
    tier_of = {m["rec_id"]: m.get("rerate_tier", "medium") for m in changed}
    for focal, u in units.items():
        its = [e for e in iterations if e["focal"] == focal]
        cost = sum(Decimal(str(e.get("cost_usd", "0"))) for e in its)
        n_ok = sum(1 for e in its if e["status"] == "ok")
        expected_pairs = REPEATS * len(u["partners"])
        fully = (len(its) == expected_pairs and n_ok == expected_pairs
                 if RERATE9 else len(its) >= expected_pairs)
        per_unit[focal] = {"kind": u["kind"], "rec_id": u["rec_id"], "name": name_of[focal],
                           "tier": tier_of.get(u["rec_id"], "medium"),
                           "seed_previous_final": u["seed"], "rerate_final": scores[focal],
                           "n_pairs_completed": len(its), "n_pairs_ok": n_ok,
                           "fully_rerated": fully, "cost_usd": str(cost)}
        if RERATE9:
            per_unit[focal].update({"n_pairs_expected": expected_pairs,
                                    "status": "ok" if fully else "failed",
                                    "failed_pairs": len(its) - n_ok})
    uncovered = [pu for pu in per_unit.values() if not pu["fully_rerated"]]
    if RERATE9 or RERATE8 or RERATE7 or RERATE6:
        # Gap-leak excluded / seed-missing focals are uncovered too (they
        # never enter `units`); report by rec_id so rerate_uncovered==[]
        # is a meaningful postcondition, not a silent drop.
        _covered = {pu["rec_id"] for pu in per_unit.values()}
        for _m in changed:
            if _m["rec_id"] not in _covered:
                uncovered.append({"kind": _m["kind"], "rec_id": _m["rec_id"],
                                  "name": _m.get("name"), "tier": _m.get("rerate_tier", "medium"),
                                  "seed_previous_final": None, "rerate_final": None,
                                  "n_pairs_completed": 0, "n_pairs_ok": 0, "fully_rerated": False,
                                  "status": "failed", "failed_pairs": 0,
                                  "cost_usd": "0", "reason": "excluded_or_seed_missing"})
    if only:
        # Append mode: never overwrite the original aggregate. Accumulate
        # per-call finals (run-id suffix per record, rated units only) in
        # the append file; prior pair-history iterations stay in place.
        append_doc = {"run_id": RUN_ID, "seed": SEED, "repeats": REPEATS,
                      "calls": [], "per_unit": {}}
        if AGGREGATE_APPEND.exists():
            append_doc = json.loads(AGGREGATE_APPEND.read_text(encoding="utf-8"))
        call_rec = {"run_id": f"{RUN_ID}-leak-repair-{only}", "rec_id": only,
                    "created": datetime.now(timezone.utc).isoformat(),
                    "stopped": stopped, "total_usd": str(total),
                    "n_iterations_added": sum(
                        1 for e in iterations if e["focal"] in units),
                    "per_unit": per_unit}
        append_doc.setdefault("calls", []).append(call_rec)
        append_doc.setdefault("per_unit", {}).update(per_unit)
        append_doc["total_usd"] = str(total)
        append_doc["updated"] = datetime.now(timezone.utc).isoformat()
        AGGREGATE_APPEND.write_text(json.dumps(append_doc, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        aggregate_doc = {"run_id": RUN_ID, "created": datetime.now(timezone.utc).isoformat(),
                         "seed": SEED, "repeats": REPEATS, "stopped": stopped,
                         "total_usd": str(total), "per_unit": per_unit,
                         "rerate_uncovered": uncovered,
                         "transport_failure": sum(1 for e in iterations if e.get("status") == "transport_failure"),
                         "iterations": iterations}
        if RERATE9:
            aggregate_doc["run_date"] = CASCADE9_RUN_DATE
            aggregate_doc.update(C9F.cascade9_identity(
                _frozen, _FOCAL9.read_bytes(), _fp.read_bytes(), _PREP9.read_bytes()))
        AGGREGATE.write_text(json.dumps(aggregate_doc, indent=1, ensure_ascii=False), encoding="utf-8")
    # merge into manifest
    by_rec = {m["rec_id"]: m for m in manifest.get("records", [])}
    for focal, pu in per_unit.items():
        if pu["rec_id"] in by_rec:
            by_rec[pu["rec_id"]]["rerate"] = pu
    manifest["rerate_run_id"] = RUN_ID
    manifest["rerate_total_usd"] = str(total)
    manifest["rerate_stopped"] = stopped
    if only:
        # Merge uncovered: keep prior units' entries, replace this unit's.
        done_recs = {pu["rec_id"] for pu in per_unit.values()}
        prior = [u for u in manifest.get("rerate_uncovered", [])
                 if u.get("rec_id") not in done_recs]
        manifest["rerate_uncovered"] = prior + uncovered
    else:
        manifest["rerate_uncovered"] = uncovered
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE rerate_finals={ {f: round(scores[f],4) for f in units} } total={total} stopped={stopped}", flush=True)
    if RERATE9 and (stopped is not None or uncovered
                    or any(not pu["fully_rerated"] for pu in per_unit.values())):
        print("CASCADE-9 rerate failed: complete successful coverage is required", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
