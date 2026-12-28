#!/usr/bin/env python3
"""Joint read-only CASCADE-9 dual-lane sync verification.

Active invocation is country then ADM1 under `set -euo pipefail`; both rerates
must exit zero before either sync. Every sync takes data/.apply.lock and
verifies both aggregates and both input states before its own atomic replace.
If the country replace succeeds and the ADM1 replace fails, rerun only the ADM1
command: this guard proves the exact approved post-country state and the still
frozen ADM1 input. If country is still frozen, rerun country then ADM1. The
two file replacements are not one atomic transaction; process death can leave
the approved intermediate state, never an unverified partial document.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import cascade9_focal as C9F
import cascade9_freeze as C9Z
from cascade9_run_date import iso_run_date, validate_run_date
from build_data import band_label


def apply_country_finals(doc, finals, run_id: str, run_date: str):
    """Return the one approved country transition, without writing it."""
    validate_run_date(run_date)
    updated = copy.deepcopy(doc)
    for rid, pu in finals.items():
        C9F.require(isinstance(pu, dict) and pu.get("kind") == "country"
                    and pu.get("rec_id") == rid, f"invalid country final: {rid}")
        expected = pu.get("n_pairs_expected")
        C9F.require(isinstance(expected, int) and not isinstance(expected, bool) and expected >= 0
                    and pu.get("n_pairs_completed") == expected
                    and pu.get("n_pairs_ok") == expected
                    and pu.get("fully_rerated") is True,
                    f"country final lacks complete successful coverage: {rid}")
        rec = updated.get(rid)
        C9F.require(isinstance(rec, dict), f"country focal missing from live input: {rid}")
        C9F.require(rec.get("name") == pu.get("name"),
                    f"country aggregate/live name mismatch: {rid}")
        seed = pu.get("seed_previous_final")
        final = pu.get("rerate_final")
        C9F.require_unit_domain(seed, f"invalid country seed score: {rid}")
        C9F.require_unit_domain(final, f"invalid country final score: {rid}")
        rec["score"] = final
        rec["iterativeScore"] = final
        rec["band"] = band_label(final)
        rec["ratedAt"] = iso_run_date(run_date)
        rec["scoreProvenance"] = (
            f"Cascade-9 rerate ({run_id}): "
            f"seed {seed:.6f} -> "
            f"final {final:.6f}, "
            f"n_pairs_ok {pu.get('n_pairs_ok')}/{pu.get('n_pairs_completed')}; "
            f"see CASCADE-9 amendment in all-countries-rerun-report.md")
    return updated


def _require_file(path, description):
    path = Path(path)
    C9F.require(path.is_file(), f"missing {description}: {path}")
    return path


def _require_input_bytes(data: bytes, frozen, logical_path: str):
    C9F.require(C9F.md5_bytes(data) == frozen.get("working_md5", {}).get(logical_path)
                and C9F.sha256_bytes(data) == frozen.get("working_sha256", {}).get(logical_path),
                f"live input differs from frozen post-regen state: {logical_path}")


def _restore_country_input(current_bytes: bytes, frozen, focal):
    """Reverse only approved fields, then prove the original frozen bytes."""
    current = json.loads(current_bytes)
    C9F.require(isinstance(current, dict), "country live input must be an object")
    restored = copy.deepcopy(current)
    fields_by_id = frozen.get("country_sync_fields")
    C9F.require(isinstance(fields_by_id, dict), "frozen country transition fields are missing")
    for rid, fields in fields_by_id.items():
        C9F.require(isinstance(restored.get(rid), dict),
                    f"country focal missing during transition verification: {rid}")
        for field, original in fields.items():
            if original["present"]:
                restored[rid][field] = copy.deepcopy(original["value"])
            else:
                restored[rid].pop(field, None)
    reconstructed = C9F.encoded(restored)
    _require_input_bytes(reconstructed, frozen, "data/countries.json")
    return restored, reconstructed


def _verify_baseline_and_dependencies(root, fw, frozen, commit, baseline_loader,
                                      expected_baseline_md5, dependency_lister):
    baseline_loader = baseline_loader or C9F.git_bytes
    expected_baseline_md5 = (C9F.EXPECTED_BASELINE_MD5 if expected_baseline_md5 is None
                             else expected_baseline_md5)
    baseline_md5, baseline_sha256 = {}, {}
    for logical in C9F.DATA_PATHS:
        data = baseline_loader(root, commit, logical)
        baseline_md5[logical] = C9F.md5_bytes(data)
        baseline_sha256[logical] = C9F.sha256_bytes(data)
    C9F.require(baseline_md5 == expected_baseline_md5
                and baseline_md5 == frozen.get("baseline_md5")
                and baseline_sha256 == frozen.get("baseline_sha256"),
                "baseline data identity differs at sync")
    C9F.verify_frozen_dependencies(frozen, root, fw, commit, baseline_loader,
                                   dependency_lister)


def verify_joint_handoff(root=C9F.ROOT, fw=None, focal_path=None, prep_path=None,
                         country_aggregate_path=None, admin1_aggregate_path=None,
                         country_path=None, admin1_path=None, run_date=None,
                         invoking_kind=None, commit=C9F.BASE, baseline_loader=None,
                         expected_baseline_md5=None, dependency_lister=None):
    """Validate both lanes and the exact ordered input state; perform no writes."""
    root = Path(root)
    fw = Path(fw) if fw is not None else root / C9F.FW_PREFIX
    validate_run_date(run_date)
    C9F.require(invoking_kind in ("country", "admin1"),
                "invoking kind must be country or admin1")
    ids = C9F.rerate_run_ids(run_date)
    focal_path = Path(focal_path) if focal_path is not None else fw / "research/focal-cascade9.json"
    prep_path = Path(prep_path) if prep_path is not None else C9F.focal_paths(fw)["prep"]
    country_frozen = fw / "runs" / ids["country"] / "frozen-presync.json"
    adm1_frozen = fw / "runs" / ids["admin1"] / "frozen-presync.json"
    country_aggregate_path = (Path(country_aggregate_path) if country_aggregate_path is not None
                              else fw / "analysis/dossier_quality_rerate_cascade9.json")
    admin1_aggregate_path = (Path(admin1_aggregate_path) if admin1_aggregate_path is not None
                             else fw / "analysis/dossier_quality_rerate_adm1_cascade9.json")
    country_path = Path(country_path) if country_path is not None else root / "data/countries.json"
    admin1_path = Path(admin1_path) if admin1_path is not None else root / "data/admin1.json"
    prep, frozen, focal = C9Z.validate_rerate_prep(
        _require_file(prep_path, "final prep commit marker"),
        _require_file(country_frozen, "country frozen snapshot"),
        _require_file(adm1_frozen, "ADM1 frozen snapshot"),
        _require_file(focal_path, "focal file"), run_date, commit)
    _verify_baseline_and_dependencies(root, fw, frozen, commit, baseline_loader,
                                      expected_baseline_md5, dependency_lister)
    focal_bytes = focal_path.read_bytes()
    frozen_bytes = country_frozen.read_bytes()
    identity = C9F.cascade9_identity(frozen, focal_bytes, frozen_bytes, prep_path.read_bytes())
    country_agg = json.loads(_require_file(
        country_aggregate_path, "country rerate aggregate").read_text(encoding="utf-8"))
    admin1_agg = json.loads(_require_file(
        admin1_aggregate_path, "ADM1 rerate aggregate").read_text(encoding="utf-8"))
    country_finals = C9F.validate_aggregate(
        country_agg, focal, "country", ids["country"], run_date, frozen, identity)
    admin1_finals = C9F.validate_aggregate(
        admin1_agg, focal, "admin1", ids["admin1"], run_date, frozen, identity)

    country_bytes = _require_file(country_path, "country live input").read_bytes()
    admin1_bytes = _require_file(admin1_path, "ADM1 live input").read_bytes()
    _require_input_bytes(admin1_bytes, frozen, "data/admin1.json")
    admin1_doc = json.loads(admin1_bytes)
    country_initial = (C9F.md5_bytes(country_bytes) == frozen["working_md5"]["data/countries.json"]
                       and C9F.sha256_bytes(country_bytes)
                       == frozen["working_sha256"]["data/countries.json"])
    if invoking_kind == "admin1" and country_initial and country_finals:
        C9F.require(False, "out-of-order CASCADE-9 handoff: country sync must commit first")
    if invoking_kind == "country":
        _require_input_bytes(country_bytes, frozen, "data/countries.json")
        initial_country = json.loads(country_bytes)
    else:
        initial_country, reconstructed = _restore_country_input(country_bytes, frozen, focal)
    expected_country = apply_country_finals(initial_country, country_finals,
                                            ids["country"], run_date)
    expected_country_bytes = C9F.encoded(expected_country)
    if invoking_kind == "admin1":
        C9F.require(country_bytes == expected_country_bytes,
                    "country live input is not the exact approved post-country state")
    current_country = json.loads(country_bytes)
    for kind, doc in (("country", current_country), ("admin1", admin1_doc)):
        for (focal_kind, rid), name in C9F.focal_typed_ids(focal, kind).items():
            C9F.require(isinstance(doc.get(rid), dict) and doc[rid].get("name") == name,
                        f"live focal identity/name mismatch: {kind}:{rid}")
    current_maps = C9Z.frozen_score_maps(initial_country, admin1_doc)
    C9F.require(current_maps == (frozen.get("countries"), frozen.get("admin1")),
                "frozen numeric/identity maps differ from verified pre-sync input")
    return {"country_finals": country_finals, "admin1_finals": admin1_finals,
            "focal": focal, "frozen": frozen, "prep": prep,
            "country_bytes": country_bytes, "admin1_bytes": admin1_bytes,
            "expected_country_bytes": expected_country_bytes}
