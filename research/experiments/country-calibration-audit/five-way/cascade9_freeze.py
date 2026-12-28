#!/usr/bin/env python3
"""Transactional single-phase CASCADE-9 pre-rerate freeze builder.

Invocation order is regen -> focal -> freeze -> rerate/sync/build.  Freeze
records all post-regen data and render-dependency hashes, exact typed scope,
and ready metadata; RERATE9 proves live inputs byte-identical before launch.
"""
from __future__ import annotations
import hashlib, json, math, os, sys
from pathlib import Path
import cascade9_focal as F
from cascade9_run_date import iso_run_date, require_run_date, validate_run_date

ROOT = F.ROOT
TMP_DIR = F.TMP_DIR
BASE = F.BASE
COUNTRY_SYNC_FIELDS = ("score", "iterativeScore", "scoreProvenance", "ratedAt", "band")
WORKING_SERIALIZATION = "canonical-json-v1"


def paths(fw, tmp_dir=TMP_DIR, run_date=None):
    run_date = require_run_date() if run_date is None else validate_run_date(run_date)
    ids = F.rerate_run_ids(run_date)
    p = F.focal_paths(fw, tmp_dir)
    return {
        "country_frozen": Path(fw) / "runs" / ids["country"] / "frozen-presync.json",
        "adm1_frozen": Path(fw) / "runs" / ids["admin1"] / "frozen-presync.json",
        "tmp_focal": p["tmp"], "tracked_focal": p["tracked"],
        "count": p["count"], "prep": p["prep"],
        "country_manifest": F.manifest_paths(fw)["country"],
        "adm1_frozen_manifest": F.manifest_paths(fw)["admin1"],
    }


def assert_no_rerate(fw, run_date):
    for name in ("dossier_quality_rerate_cascade9.json",
                 "dossier_quality_rerate_adm1_cascade9.json"):
        path = Path(fw) / "analysis" / name
        F.require(not path.exists(), f"rerate aggregate already exists: {path}")
    for run_id in F.rerate_run_ids(run_date).values():
        run_dir = Path(fw) / "runs" / run_id
        if run_dir.exists():
            F.require(run_dir.is_dir() and not any(run_dir.iterdir()),
                      f"freeze requires absent/empty rerate run dir: {run_dir}")


def frozen_score_maps(countries, admin1):
    country_map = {rid: F.prev_final(rec) for rid, rec in countries.items()}
    admin1_map = {rid: {"iso3": rec.get("iso3"), "name": rec.get("name"),
                        "prev_final": F.prev_final(rec)} for rid, rec in admin1.items()}
    F.require(len(country_map) == 233 and len(admin1_map) == 3241,
              "frozen maps must contain 233/3241 records")
    F.require(all(isinstance(v, float) and math.isfinite(v) for v in country_map.values()),
              "non-numeric frozen country seed")
    F.require(all(isinstance(v.get("prev_final"), float)
                  and math.isfinite(v["prev_final"]) for v in admin1_map.values()),
              "non-numeric frozen ADM1 seed")
    return country_map, admin1_map


def validate_frozen_maps(frozen):
    countries = frozen.get("countries")
    admin1 = frozen.get("admin1")
    F.require(isinstance(countries, dict) and len(countries) == 233,
              "frozen country map must contain exactly 233 records")
    F.require(isinstance(admin1, dict) and len(admin1) == 3241,
              "frozen ADM1 map must contain exactly 3241 records")
    for rid, value in countries.items():
        F.require(isinstance(rid, str) and rid
                  and isinstance(value, (int, float)) and not isinstance(value, bool)
                  and math.isfinite(value), f"invalid frozen country seed: {rid}")
    for rid, ent in admin1.items():
        F.require(isinstance(rid, str) and rid and isinstance(ent, dict),
                  f"invalid frozen ADM1 entry: {rid}")
        F.require(isinstance(ent.get("iso3"), str) and ent["iso3"]
                  and isinstance(ent.get("name"), str) and ent["name"],
                  f"invalid frozen ADM1 identity: {rid}")
        value = ent.get("prev_final")
        F.require(isinstance(value, (int, float)) and not isinstance(value, bool)
                  and math.isfinite(value), f"invalid frozen ADM1 seed: {rid}")

def make_country_sync_fields(countries, focal):
    """Preserve every original field that the approved country sync may replace."""
    return {rid: {field: {"present": field in countries[rid],
                           "value": copy_value(countries[rid].get(field))}
                  for field in COUNTRY_SYNC_FIELDS}
            for rid in focal["country"]}


def copy_value(value):
    # JSON values are copied through their canonical representation to avoid
    # aliasing mutable provenance/band values into the frozen marker.
    return json.loads(json.dumps(value, ensure_ascii=False))


def validate_country_sync_fields(frozen, focal):
    fields = frozen.get("country_sync_fields")
    F.require(frozen.get("working_serialization") == WORKING_SERIALIZATION,
              "frozen country input serialization identity is missing")
    F.require(isinstance(fields, dict) and set(fields) == set(focal["country"]),
              "frozen country sync-field map does exactly not match focal coverage")
    for rid, entry in fields.items():
        F.require(isinstance(entry, dict) and set(entry) == set(COUNTRY_SYNC_FIELDS),
                  f"invalid frozen country sync fields: {rid}")
        for field, original in entry.items():
            F.require(isinstance(original, dict)
                      and set(original) == {"present", "value"}
                      and isinstance(original.get("present"), bool),
                      f"invalid frozen original field: {rid}:{field}")
            F.require(original["present"] or original["value"] is None,
                      f"absent frozen field has a value: {rid}:{field}")
        numeric = [entry[field]["value"] for field in ("iterativeScore", "score")
                   if entry[field]["present"]
                   and isinstance(entry[field]["value"], (int, float))
                   and not isinstance(entry[field]["value"], bool)
                   and math.isfinite(entry[field]["value"])]
        F.require(numeric and float(numeric[0]) == float(frozen["countries"][rid]),
                  f"frozen country sync fields/seed mismatch: {rid}")


def validate_focal(doc, frozen, commit=BASE, run_date=None):
    mandatory = {"run_date", "ratedAt", "run_ids", "total", "n_country", "n_admin1",
                 "country", "admin1", "regenerated", "parent_framework_children",
                 "counts", "counts_by_category", "candidate_counts", "sanity", "method",
                 "baseline", "baseline_md5", "working_md5", "baseline_sha256",
                 "working_sha256", "dependency_sha256", "baseline_dependency_sha256",
                 "focals", "regen_set"}
    F.require(mandatory <= set(doc), f"focal schema missing keys: {sorted(mandatory - set(doc))}")
    if run_date is not None:
        validate_run_date(run_date)
        F.require(doc["run_date"] == run_date and doc["ratedAt"] == iso_run_date(run_date),
                  "focal run_date/ratedAt mismatch")
        F.require(doc["run_ids"] == {"regen": F.regen_run_ids(run_date),
                                     "rerate": F.rerate_run_ids(run_date)},
                  "focal run IDs mismatch")
    F.require(doc["baseline"] == commit, "focal baseline mismatch")
    for field in ("baseline_md5", "working_md5", "baseline_sha256", "working_sha256",
                  "dependency_sha256", "baseline_dependency_sha256"):
        F.require(doc.get(field) == frozen.get(field), f"focal/frozen {field} mismatch")
    focals = doc["focals"]
    F.require(isinstance(focals, list), "focal focals is not a list")
    F.require(doc["total"] == len(focals) == doc["n_country"] + doc["n_admin1"],
              "focal total/count mismatch")
    F.require(doc["counts"] == {"country": doc["n_country"], "adm1": doc["n_admin1"]},
              "focal counts object mismatch")
    seen, categories = set(), {}
    for item in focals:
        F.require(isinstance(item, dict), "non-object focal entry")
        for field in ("kind", "key", "rec_id", "name", "category", "reason"):
            F.require(isinstance(item.get(field), str) and item[field],
                      f"focal missing mandatory {field}: {item.get('rec_id')}")
        kind, rid = item["kind"], item["rec_id"]
        F.require(kind in ("country", "admin1"), f"invalid focal kind: {kind}")
        F.require(item["key"] == rid, f"focal key/rec_id mismatch: {rid}")
        F.require(item["category"] in F.CATEGORIES and item["reason"],
                  f"invalid focal category: {rid}")
        if item.get("regen") is True:
            F.require(item["category"] == "regenerated", f"regenerated focal miscategorized: {rid}")
        if item["category"] == "regenerated":
            F.require(item.get("regen") is True, f"regenerated category without regen flag: {rid}")
        if item["category"] == "parent-framework-children":
            F.require(kind == "admin1" and item.get("parent_framework_changed") is True,
                      f"invalid parent-framework category: {rid}")
        if item["category"] == "blind-only-own":
            F.require(item.get("own_blind_changed") is True
                      or item.get("own_summary_fallback_changed") is True,
                      f"invalid blind-only-own category: {rid}")
        F.require((kind, rid) not in seen, f"duplicate focal {kind}:{rid}")
        seen.add((kind, rid))
        key = f"{kind}:{item['category']}"
        categories[key] = categories.get(key, 0) + 1
        if kind == "country":
            value = frozen["countries"].get(rid)
            F.require(isinstance(value, (int, float)) and not isinstance(value, bool)
                      and math.isfinite(value), f"country focal seed absent from freeze: {rid}")
        else:
            ent = frozen["admin1"].get(rid)
            F.require(isinstance(ent, dict), f"ADM1 focal absent from freeze: {rid}")
            value = ent.get("prev_final")
            F.require(isinstance(value, (int, float)) and not isinstance(value, bool)
                      and math.isfinite(value), f"ADM1 focal seed absent from freeze: {rid}")
            F.require(ent.get("name") == item["name"], f"ADM1 focal/frozen name mismatch: {rid}")
    countries = sorted(rid for kind, rid in seen if kind == "country")
    admin1 = sorted(rid for kind, rid in seen if kind == "admin1")
    F.require(doc["country"] == countries and doc["admin1"] == admin1, "focal ID lists mismatch")
    F.require(len(countries) == doc["n_country"] and len(admin1) == doc["n_admin1"],
              "focal kind counts mismatch")
    categories = dict(sorted(categories.items()))
    F.require(doc["counts_by_category"] == categories, "focal counts_by_category mismatch")
    F.require(sum(categories.values()) == len(focals), "category total mismatch")
    regenerated = sorted(F.typed_label(item["kind"], item["rec_id"])
                         for item in focals if item.get("regen") is True)
    F.require(doc["regen_set"] == doc["regenerated"] == regenerated,
              "typed regen_set/regenerated/details mismatch")
    F.require(F.parse_typed_labels(doc["regen_set"]) ==
              {(item["kind"], item["rec_id"]) for item in focals if item.get("regen") is True},
              "regenerated scope is not typed")
    pfc = sorted(item["rec_id"] for item in focals
                 if item["category"] == "parent-framework-children")
    F.require(doc["parent_framework_children"] == pfc, "parent-framework child list mismatch")
    for key in ("regen_missing", "own_blind_missing", "name_changes",
                "sibling_changes", "score_changes"):
        F.require(doc["sanity"].get(key) == [], f"focal sanity {key} is not empty")
    F.require(isinstance(doc["candidate_counts"], dict), "candidate_counts missing")
    return {"countries": countries, "admin1": admin1, "counts_by_category": categories}

def validate_frozen_marker(frozen_path, focal_path, run_date: str, commit=BASE):
    """Validate ready/run-date/focal identity without reading live data."""
    validate_run_date(run_date)
    frozen_path, focal_path = Path(frozen_path), Path(focal_path)
    F.require(frozen_path.is_file(), f"missing frozen presync snapshot: {frozen_path}")
    F.require(focal_path.is_file(), f"missing focal file: {focal_path}")
    frozen = F.read_json(frozen_path)
    focal_bytes = focal_path.read_bytes()
    focal = json.loads(focal_bytes)
    F.require(isinstance(frozen, dict) and frozen.get("status") == "ready-for-rerate",
              "frozen snapshot is not ready-for-rerate")
    F.require(frozen.get("run_date") == run_date
              and frozen.get("ratedAt") == iso_run_date(run_date),
              "frozen run_date/ratedAt mismatch")
    F.require(frozen.get("baseline") == commit, "frozen baseline identity mismatch")
    F.require(frozen.get("run_ids") == {"regen": F.regen_run_ids(run_date),
                                        "rerate": F.rerate_run_ids(run_date)},
              "frozen run IDs mismatch")
    F.require(frozen.get("focal_sha256") == hashlib.sha256(focal_bytes).hexdigest(),
              "focal SHA-256 differs from frozen marker")
    validate_frozen_maps(frozen)
    summary = validate_focal(focal, frozen, commit, run_date)
    F.require(frozen.get("focal_ids") == summary, "frozen focal ID/count summary mismatch")
    F.require(frozen.get("focal_cascade9") == summary["counts_by_category"],
              "frozen focal category counts mismatch")
    F.require(frozen.get("focal_total") == focal["total"], "frozen focal total mismatch")
    validate_country_sync_fields(frozen, focal)
    return frozen, focal


def validate_rerate_prep(prep_path, country_frozen_path, adm1_frozen_path,
                         focal_path, run_date: str, commit=BASE):
    """Require the marker-last commit and bind it to both exact snapshots."""
    validate_run_date(run_date)
    prep_path = Path(prep_path)
    country_frozen_path, adm1_frozen_path = Path(country_frozen_path), Path(adm1_frozen_path)
    focal_path = Path(focal_path)
    F.require(prep_path.is_file(), f"missing final rerate prep commit marker: {prep_path}")
    prep = F.read_json(prep_path)
    F.require(isinstance(prep, dict) and prep.get("cascade") == 9
              and prep.get("status") == "ready-for-rerate",
              "rerate prep marker is not a ready CASCADE-9 commit")
    F.require(prep.get("run_date") == run_date
              and prep.get("ratedAt") == iso_run_date(run_date)
              and prep.get("baseline") == commit, "rerate prep marker date/baseline mismatch")
    expected_run_ids = {"regen": F.regen_run_ids(run_date), "rerate": F.rerate_run_ids(run_date)}
    F.require(prep.get("run_ids") == expected_run_ids, "rerate prep marker run IDs mismatch")
    frozen_c, focal = validate_frozen_marker(country_frozen_path, focal_path, run_date, commit)
    frozen_a, focal_a = validate_frozen_marker(adm1_frozen_path, focal_path, run_date, commit)
    country_bytes, adm1_bytes = country_frozen_path.read_bytes(), adm1_frozen_path.read_bytes()
    F.require(country_bytes == adm1_bytes and frozen_c == frozen_a and focal == focal_a,
              "country/ADM1 ready snapshots are not byte-identical")
    snapshots = prep.get("frozen_snapshots")
    F.require(isinstance(snapshots, dict)
              and snapshots.get("country") == str(country_frozen_path)
              and snapshots.get("admin1") == str(adm1_frozen_path),
              "rerate prep marker snapshot paths mismatch")
    digest = hashlib.sha256(country_bytes).hexdigest()
    F.require(prep.get("frozen_sha256") == {"country": digest, "admin1": digest},
              "rerate prep marker does not bind both exact frozen snapshots")
    for prep_field, frozen_field in (("baseline_md5", "baseline_md5"),
                                     ("post_regen_md5", "working_md5"),
                                     ("baseline_sha256", "baseline_sha256"),
                                     ("post_regen_sha256", "working_sha256"),
                                     ("dependency_sha256", "dependency_sha256"),
                                     ("baseline_dependency_sha256", "baseline_dependency_sha256")):
        F.require(prep.get(prep_field) == frozen_c.get(frozen_field),
                  f"rerate prep marker {prep_field} mismatch")
    F.require(prep.get("run_ids") == frozen_c.get("run_ids")
              and prep.get("forced_ids") == frozen_c.get("forced_ids")
              and prep.get("regenerated") == focal.get("regen_set"),
              "rerate prep marker run/scope identity mismatch")
    focal_bytes = focal_path.read_bytes()
    focal_identity = prep.get("focal")
    F.require(isinstance(focal_identity, dict), "rerate prep marker focal identity is missing")
    for field, expected in (("total", focal["total"]), ("country", focal["n_country"]),
                            ("admin1", focal["n_admin1"]),
                            ("counts_by_category", focal["counts_by_category"]),
                            ("sha256", hashlib.sha256(focal_bytes).hexdigest())):
        F.require(focal_identity.get(field) == expected,
                  f"rerate prep marker focal {field} mismatch")
    files = focal_identity.get("files")
    F.require(isinstance(files, list) and len(files) == 2
              and str(focal_path) in files, "rerate prep marker focal files mismatch")
    for name in files:
        path = Path(name)
        F.require(path.is_file() and path.read_bytes() == focal_bytes,
                  f"rerate prep marker focal copy is missing/stale: {path}")
    return prep, frozen_c, focal


def validate_frozen_for_rerate(root=ROOT, fw=None, frozen_path=None, focal_path=None,
                               run_date=None, commit=BASE, baseline_loader=None,
                               expected_baseline_md5=F.EXPECTED_BASELINE_MD5,
                               dependency_lister=None, prep_path=None):
    """Prove the commit marker and all live input/dependency bytes match freeze."""
    root = Path(root)
    fw = Path(fw) if fw is not None else root / F.FW_PREFIX
    run_date = require_run_date() if run_date is None else validate_run_date(run_date)
    ids = F.rerate_run_ids(run_date)
    country_frozen = fw / "runs" / ids["country"] / "frozen-presync.json"
    adm1_frozen = fw / "runs" / ids["admin1"] / "frozen-presync.json"
    F.require(Path(frozen_path) in (country_frozen, adm1_frozen),
              "frozen path does not match the explicit run date/lane")
    prep_path = Path(prep_path) if prep_path is not None else F.focal_paths(fw)["prep"]
    prep, frozen, focal = validate_rerate_prep(
        prep_path, country_frozen, adm1_frozen, focal_path, run_date, commit)
    data = F.load_data_pair(root, commit, baseline_loader, expected_baseline_md5)
    for field in ("baseline_md5", "working_md5", "baseline_sha256", "working_sha256"):
        F.require(data[field] == frozen.get(field), f"live data {field} differs from freeze")
    F.validate_data_restrictions(data["base_c"], data["base_a"],
                                 data["cur_c"], data["cur_a"])
    F.verify_frozen_dependencies(frozen, root, fw, commit, baseline_loader,
                                 dependency_lister)
    base_maps = frozen_score_maps(data["base_c"], data["base_a"])
    current_maps = frozen_score_maps(data["cur_c"], data["cur_a"])
    F.require(base_maps == current_maps, "baseline/current numeric maps differ after freeze")
    F.require(frozen.get("countries") == current_maps[0]
              and frozen.get("admin1") == current_maps[1],
              "frozen numeric/identity maps differ from byte-identical live data")
    return frozen, focal, data

def freeze(root=ROOT, fw=None, tmp_dir=TMP_DIR, commit=BASE, baseline_loader=None,
           expected_baseline_md5=F.EXPECTED_BASELINE_MD5, environ=None,
           run_date=None, replace_func=None, dependency_lister=None):
    """Freeze once after focal; every assertion passes before the first write."""
    root = Path(root)
    fw = Path(fw) if fw is not None else root / F.FW_PREFIX
    tmp_dir = Path(tmp_dir)
    environ = os.environ if environ is None else environ
    run_date = require_run_date(environ) if run_date is None else validate_run_date(run_date)
    if environ.get("CASCADE9_RUN_DATE") is not None:
        F.require(environ.get("CASCADE9_RUN_DATE") == run_date,
                  "explicit run_date differs from CASCADE9_RUN_DATE")
    F.assert_clean_environment(environ)
    p = paths(fw, tmp_dir, run_date)
    assert_no_rerate(fw, run_date)
    F.require(p["tmp_focal"].is_file() and p["tracked_focal"].is_file(),
              "both focal outputs are required; freeze runs after focal")
    F.require(p["count"].is_file(), "focal count marker is required before freeze")
    F.require(not p["country_frozen"].exists() and not p["adm1_frozen"].exists(),
              "frozen snapshot already exists; refusing to overwrite")
    F.require(not p["prep"].exists(), f"prep artifact already exists: {p['prep']}")
    F.require(p["country_manifest"].is_file() and p["adm1_frozen_manifest"].is_file(),
              "both CASCADE-9 regen manifests are required (records:[] is a valid empty lane)")
    data = F.load_data_pair(root, commit, baseline_loader, expected_baseline_md5)
    base_c, base_a = data["base_c"], data["base_a"]
    cur_c, cur_a = data["cur_c"], data["cur_a"]
    F.validate_data_restrictions(base_c, base_a, cur_c, cur_a)
    dependency_sha256, baseline_dependency_sha256 = F.verify_focal_dependencies(
        root, fw, commit, baseline_loader, dependency_lister)
    reg, docs, forced = F.load_manifests_and_forced(fw, run_date, cur_c, cur_a)
    focal_bytes = p["tmp_focal"].read_bytes()
    F.require(p["tracked_focal"].read_bytes() == focal_bytes,
              "tmp and tracked focal outputs are not byte-identical")
    focal = json.loads(focal_bytes)
    country_map, admin1_map = frozen_score_maps(cur_c, cur_a)
    base_country_map, base_admin1_map = frozen_score_maps(base_c, base_a)
    F.require(country_map == base_country_map and admin1_map == base_admin1_map,
              "working frozen maps differ from pinned baseline")
    F.require(F.encoded(cur_c) == data["working_bytes"]["data/countries.json"],
              "country input must use canonical-json-v1 for approved transition verification")
    doc = {
        "source": "post-regen CASCADE-9 byte-pinned working data and render dependencies",
        "status": "ready-for-rerate", "run_date": run_date,
        "ratedAt": iso_run_date(run_date), "baseline": commit,
        "run_ids": {"regen": F.regen_run_ids(run_date), "rerate": F.rerate_run_ids(run_date)},
        "baseline_md5": data["baseline_md5"], "working_md5": data["working_md5"],
        "baseline_sha256": data["baseline_sha256"], "working_sha256": data["working_sha256"],
        "dependency_sha256": dependency_sha256,
        "baseline_dependency_sha256": baseline_dependency_sha256,
        "countries": country_map, "admin1": admin1_map,
        "forced_ids": sorted(F.typed_label(kind, rid) for kind, rid in forced),
        "focal_cascade9": {}, "focal_ids": {},
    }
    validate_frozen_maps(doc)
    summary = validate_focal(focal, doc, commit, run_date)
    F.require(F.parse_typed_labels(focal["regen_set"]) == reg,
              "focal regenerated set does not exactly match typed manifests/forced scope")
    for kind, rid in reg:
        F.require(rid in (country_map if kind == "country" else admin1_map),
                  f"forced {kind}:{rid} missing from frozen maps")
    for item in focal["focals"]:
        working = cur_c if item["kind"] == "country" else cur_a
        F.require(working[item["rec_id"]]["name"] == item["name"],
                  "focal/working name mismatch at freeze")
    doc["focal_cascade9"] = summary["counts_by_category"]
    doc["focal_ids"] = summary
    doc["focal_total"] = focal["total"]
    doc["focal_sha256"] = hashlib.sha256(focal_bytes).hexdigest()
    doc["working_serialization"] = WORKING_SERIALIZATION
    doc["country_sync_fields"] = make_country_sync_fields(cur_c, focal)
    validate_country_sync_fields(doc, focal)
    F.require(p["count"].read_bytes() == F.count_text(focal),
              "focal count marker does not match focal JSON")
    rendered = F.encoded(doc)
    frozen_digest = hashlib.sha256(rendered).hexdigest()
    prep = {
        "cascade": 9, "status": "ready-for-rerate", "run_date": run_date,
        "ratedAt": iso_run_date(run_date), "baseline": commit,
        "run_ids": doc["run_ids"], "baseline_md5": data["baseline_md5"],
        "post_regen_md5": data["working_md5"],
        "baseline_sha256": data["baseline_sha256"],
        "post_regen_sha256": data["working_sha256"],
        "dependency_sha256": dependency_sha256,
        "baseline_dependency_sha256": baseline_dependency_sha256,
        "regenerated": sorted(F.typed_label(kind, rid) for kind, rid in reg),
        "forced_ids": doc["forced_ids"],
        "focal": {"total": focal["total"], "country": focal["n_country"],
                  "admin1": focal["n_admin1"],
                  "counts_by_category": doc["focal_cascade9"],
                  "sha256": doc["focal_sha256"],
                  "files": [str(p["tmp_focal"]), str(p["tracked_focal"])]},
        "frozen_snapshots": {"country": str(p["country_frozen"]),
                             "admin1": str(p["adm1_frozen"])},
        "frozen_sha256": {"country": frozen_digest, "admin1": frozen_digest},
        "seed_partner_rule": "numeric seeds/partners are frozen-only; live bytes must equal freeze",
    }

    # Ready snapshots are written only after all validation; prep marker is last.
    F.transactional_write([(p["country_frozen"], rendered),
                           (p["adm1_frozen"], rendered),
                           (p["prep"], F.encoded(prep))], replace_func=replace_func)
    print(f"froze 233 countries + 3241 ADM1 for {focal['total']} focals; ready for RERATE9", flush=True)
    return doc


def main():
    try:
        freeze()
    except (F.PrepError, AssertionError, KeyError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"CASCADE-9 freeze failed: {exc}") from exc


if __name__ == "__main__":
    main()
