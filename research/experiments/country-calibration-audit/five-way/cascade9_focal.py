#!/usr/bin/env python3
"""Fail-closed offline CASCADE-9 focal render-diff computation.

Run after both regen lanes and before freeze/rerate. This tracked module pins
all render inputs to c7b7c06f, requires exact typed forced == written scope,
and transactionally writes the focal pair with the count marker last.
"""
from __future__ import annotations
import hashlib, importlib, json, math, os, re, subprocess, sys, tempfile
from collections import Counter
from pathlib import Path
from cascade9_run_date import iso_run_date, require_run_date, validate_run_date

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
FW_PREFIX = "research/experiments/country-calibration-audit/five-way/"
TMP_DIR = HERE / "analysis" / "cascade9-prep"
BASE = "c7b7c06f"
DATA_PATHS = ("data/countries.json", "data/admin1.json")
RERATE_SEED = 20261127
RERATE_REPEATS = 2
EXPECTED_BASELINE_MD5 = {
    "data/countries.json": "49755215faaa5637d663faf738802b38",
    "data/admin1.json": "d65b7832bc2ca5fc94f3b1882ec3154d",
}
FW_DEPENDENCIES = (
    "harness.py", "global_adm1_iterative.py", "single_rate_v4.py",
    "nh_ri_comparison.py", "frozen/single_rate_v4_manifest.json",
)
ROOT_DEPENDENCIES = (
    "tools/blind_pairwise.py",
    "research/outing-risk-taxonomy.md",
    "research/experiments/country-calibration-audit/anchors/synthetic_anchors.md",
    "research/experiments/country-calibration-audit/anchors/synthetic_anchors_v4.md",
)
BLIND = ("blindSummary", "blindSourceSummaries", "blindTangential",
         "blindLocalsOnly", "blindOutOfScope")
CATEGORIES = {"regenerated", "blind-only-own", "parent-framework-children", "other"}
LANE_VARS = tuple(f"{p}{n}" for p in ("RERATE", "CASCADE") for n in range(2, 10))
ENV_VARS = LANE_VARS + ("FOCAL6_PATH", "FOCAL7_PATH", "FOCAL8_PATH", "FOCAL9_PATH")

class PrepError(RuntimeError):
    pass

def require(condition, message):
    if not condition:
        raise PrepError(message)

def assert_clean_environment(environ=None):
    environ = os.environ if environ is None else environ
    conflicts = [k for k in ENV_VARS if environ.get(k) not in (None, "", "0")]
    require(not conflicts, "contaminated cascade/rerate/focal environment: "
            + ", ".join(conflicts))

def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git_bytes(root, commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=root)

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def encoded(doc) -> bytes:
    return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")

def prev_final(rec):
    for key in ("iterativeScore", "score"):
        value = rec.get(key)
        if (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value)):
            return float(value)
    return None

def regen_run_ids(run_date: str) -> dict[str, str]:
    validate_run_date(run_date)
    return {"country": f"dossier-quality-cascade-cascade9-{run_date}",
            "admin1": f"dossier-quality-cascade-adm1-cascade9-{run_date}"}

def rerate_run_ids(run_date: str) -> dict[str, str]:
    validate_run_date(run_date)
    return {"country": f"dossier-quality-rerate-cascade9-{run_date}",
            "admin1": f"dossier-quality-rerate-adm1-cascade9-{run_date}"}

def typed_label(kind: str, rec_id: str) -> str:
    return f"{kind}:{rec_id}"

def parse_typed_labels(values) -> set[tuple[str, str]]:
    require(isinstance(values, list), "typed ID field must be a list")
    result = set()
    for value in values:
        require(isinstance(value, str), "typed ID must be a string")
        kind, sep, rec_id = value.partition(":")
        require(sep == ":" and kind in ("country", "admin1") and rec_id,
                f"invalid typed ID: {value!r}")
        require((kind, rec_id) not in result, f"duplicate typed ID: {value}")
        result.add((kind, rec_id))
    return result

def manifest_paths(fw) -> dict[str, Path]:
    fw = Path(fw)
    return {"country": fw / "research/dossier-quality-manifest-cascade9.json",
            "admin1": fw / "research/dossier-quality-manifest-adm1-cascade9.json"}

def focal_paths(fw, tmp_dir=TMP_DIR) -> dict[str, Path]:
    return {"tmp": Path(tmp_dir) / "focal-cascade9.json",
            "tracked": Path(fw) / "research/focal-cascade9.json",
            "count": Path(tmp_dir) / "focal9-count.txt",
            "prep": Path(tmp_dir) / "cascade9-rerate-prep.json"}

def discover_render_dependencies(root=ROOT, fw=None) -> dict[str, Path]:
    """Discover every diversity batch plus explicit dossier/system render code."""
    root = Path(root)
    fw = Path(fw) if fw is not None else root / FW_PREFIX
    result = {FW_PREFIX + rel: fw / rel for rel in FW_DEPENDENCIES}
    result.update({rel: root / rel for rel in ROOT_DEPENDENCIES})
    diversity = fw / "frozen/diversity"
    require(diversity.is_dir(), f"missing render dependency directory: {diversity}")
    batches = sorted(diversity.glob("*.json"))
    require(batches, f"no frozen/diversity/*.json render batches in {diversity}")
    for path in batches:
        result[FW_PREFIX + "frozen/diversity/" + path.name] = path
    for logical, path in result.items():
        require(path.is_file(), f"missing render dependency {logical}: {path}")
    return result

def baseline_dependency_keys(root=ROOT, commit=BASE, dependency_lister=None):
    """List baseline diversity from git (or an offline injected lister)."""
    root = Path(root)
    keys = {FW_PREFIX + rel for rel in FW_DEPENDENCIES} | set(ROOT_DEPENDENCIES)
    if dependency_lister is None:
        output = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", commit, "--",
             FW_PREFIX + "frozen/diversity"], cwd=root)
        listed = output.decode("utf-8").splitlines()
    else:
        listed = list(dependency_lister(root, commit))
    diversity = {key for key in listed
                 if key.startswith(FW_PREFIX + "frozen/diversity/") and key.endswith(".json")}
    require(diversity, "baseline has no frozen/diversity/*.json batches")
    return keys | diversity


def load_dependency_bytes(root=ROOT, fw=None, commit=BASE, baseline_loader=None,
                          dependency_lister=None):
    root = Path(root)
    baseline_loader = baseline_loader or git_bytes
    paths = discover_render_dependencies(root, fw)
    baseline_keys = baseline_dependency_keys(root, commit, dependency_lister)
    require(set(paths) == baseline_keys,
            "current/baseline render dependency sets differ; missing="
            + str(sorted(baseline_keys - set(paths))) + " extra="
            + str(sorted(set(paths) - baseline_keys)))
    baseline = {key: baseline_loader(root, commit, key) for key in sorted(baseline_keys)}
    current = {key: path.read_bytes() for key, path in paths.items()}
    return paths, baseline, current

def dependency_hashes(byte_map: dict[str, bytes]) -> dict[str, str]:
    return {key: sha256_bytes(value) for key, value in sorted(byte_map.items())}

def verify_focal_dependencies(root=ROOT, fw=None, commit=BASE, baseline_loader=None,
                              dependency_lister=None):
    paths, baseline, current = load_dependency_bytes(
        root, fw, commit, baseline_loader, dependency_lister)
    changed = [key for key in paths if baseline[key] != current[key]]
    require(not changed, "render dependencies differ from pinned baseline: " + ", ".join(changed))
    hashes = dependency_hashes(current)
    return hashes, hashes.copy()

def verify_frozen_dependencies(frozen, root=ROOT, fw=None, commit=BASE, baseline_loader=None,
                               dependency_lister=None):
    paths, baseline, current = load_dependency_bytes(
        root, fw, commit, baseline_loader, dependency_lister)
    baseline_hashes = dependency_hashes(baseline)
    current_hashes = dependency_hashes(current)
    require(set(paths) == set(frozen.get("dependency_sha256", {}))
            == set(frozen.get("baseline_dependency_sha256", {})),
            "frozen render dependency set is incomplete or has extras")
    require(frozen.get("baseline_dependency_sha256") == baseline_hashes,
            "current baseline render dependency bytes differ from freeze")
    require(frozen.get("dependency_sha256") == current_hashes,
            "current render dependency bytes differ from post-regen freeze")
    require(frozen.get("dependency_sha256") == frozen.get("baseline_dependency_sha256"),
            "freeze did not pin baseline-identical render dependencies")
    return current_hashes

def load_data_pair(root=ROOT, commit=BASE, baseline_loader=None, expected_baseline_md5=None):
    root = Path(root)
    baseline_loader = baseline_loader or git_bytes
    if expected_baseline_md5 is None:
        expected_baseline_md5 = EXPECTED_BASELINE_MD5
    baseline_bytes = {p: baseline_loader(root, commit, p) for p in DATA_PATHS}
    baseline_md5 = {p: md5_bytes(b) for p, b in baseline_bytes.items()}
    require(baseline_md5 == expected_baseline_md5,
            f"baseline {commit} data bytes differ from verified pins: {baseline_md5}")
    working_bytes = {p: (root / p).read_bytes() for p in DATA_PATHS}
    base_c = json.loads(baseline_bytes["data/countries.json"])
    base_a = json.loads(baseline_bytes["data/admin1.json"])
    cur_c = json.loads(working_bytes["data/countries.json"])
    cur_a = json.loads(working_bytes["data/admin1.json"])
    require(all(isinstance(x, dict) for x in (base_c, base_a, cur_c, cur_a)),
            "country/ADM1 data must be JSON objects")
    return {"baseline_bytes": baseline_bytes, "working_bytes": working_bytes,
            "baseline_md5": baseline_md5,
            "working_md5": {p: md5_bytes(b) for p, b in working_bytes.items()},
            "baseline_sha256": {p: sha256_bytes(b) for p, b in baseline_bytes.items()},
            "working_sha256": {p: sha256_bytes(b) for p, b in working_bytes.items()},
            "base_c": base_c, "base_a": base_a, "cur_c": cur_c, "cur_a": cur_a}

def sibling_map(admin1):
    result = {}
    for rec in admin1.values():
        result.setdefault(str(rec.get("iso3")), []).append(str(rec.get("name")))
    return result

def validate_data_restrictions(base_c, base_a, cur_c, cur_a):
    require(len(base_c) == len(cur_c) == 233, "country count must be exactly 233")
    require(len(base_a) == len(cur_a) == 3241, "ADM1 count must be exactly 3241")
    require(set(base_c) == set(cur_c), "country key set differs")
    require(set(base_a) == set(cur_a), "ADM1 key set differs")
    name_changes = ([typed_label("country", k) for k in cur_c
                     if base_c[k].get("name") != cur_c[k].get("name")]
                    + [typed_label("admin1", k) for k in cur_a
                       if base_a[k].get("name") != cur_a[k].get("name")])
    require(not name_changes, f"name changes widen candidate scope: {name_changes[:20]}")
    require(all(isinstance(r.get("name"), str) and r.get("name")
                for r in list(cur_c.values()) + list(cur_a.values())),
            "every working record needs a nonempty name")
    parent_changes = [k for k in cur_a if base_a[k].get("iso3") != cur_a[k].get("iso3")]
    require(not parent_changes, f"ADM1 parent changes widen scope: {parent_changes[:20]}")
    sibs_b, sibs_c = sibling_map(base_a), sibling_map(cur_a)
    require(set(sibs_b) == set(sibs_c), "sibling parent-key sets differ")
    sibling_changes = [iso for iso in sibs_b if set(sibs_b[iso]) != set(sibs_c[iso])]
    require(not sibling_changes, f"sibling name sets differ: {sibling_changes[:20]}")
    score_diff = ([typed_label("country", k) for k in cur_c
                   if any(base_c[k].get(f) != cur_c[k].get(f)
                          for f in ("score", "iterativeScore"))]
                  + [typed_label("admin1", k) for k in cur_a
                     if any(base_a[k].get(f) != cur_a[k].get(f)
                            for f in ("score", "iterativeScore"))])
    require(not score_diff, f"score changes before focal/sync: {score_diff[:20]}")
    return {"name_changes": name_changes, "sibling_changes": sibling_changes,
            "score_changes": score_diff}

def load_manifests_and_forced(fw, run_date: str, countries: dict, admin1: dict):
    """Require both manifests and exact typed written == adjudicated forced."""
    validate_run_date(run_date)
    paths = manifest_paths(fw)
    expected = regen_run_ids(run_date)
    working = {"country": countries, "admin1": admin1}
    docs, written = {}, set()
    for kind, path in paths.items():
        require(path.is_file(), f"missing mandatory {kind} manifest: {path}")
        doc = read_json(path)
        require(isinstance(doc, dict) and doc.get("run_id") == expected[kind],
                f"wrong {kind} CASCADE-9 manifest run_id: {doc.get('run_id')}")
        require("rerate_run_id" not in doc and "rerate_uncovered" not in doc,
                f"rerate already touched manifest {path}")
        records = doc.get("records")
        require(isinstance(records, list), f"manifest records not a list: {path}")
        docs[kind] = doc
        seen = set()
        for rec in records:
            require(isinstance(rec, dict), f"non-object manifest record in {path}")
            rid, name = rec.get("rec_id"), rec.get("name")
            require(rec.get("kind") == kind and isinstance(rid, str) and rid,
                    f"wrong kind/rec_id in {path}: {rec}")
            require(rid not in seen, f"duplicate rec_id {rid} in {path}")
            seen.add(rid)
            require(isinstance(name, str) and name, f"missing name for {kind}:{rid}")
            require(rid in working[kind], f"manifest {kind}:{rid} missing from working data")
            require(working[kind][rid].get("name") == name,
                    f"manifest/working name mismatch for {kind}:{rid}")
            require(isinstance(rec.get("status"), str) and rec.get("status"),
                    f"missing status for {kind}:{rid}")
            require("rerate" not in rec and "focal9_category" not in rec
                    and "rerate_tier" not in rec,
                    f"rerate-appended record {kind}:{rid}; focal must run before rerate")
            if rec.get("status") == "written":
                written.add((kind, rid))
    forced_path = Path(fw) / "research/cascade9-forced-inclusion.json"
    require(forced_path.is_file(), f"missing adjudicated forced list: {forced_path}")
    forced_doc = read_json(forced_path)
    entries = forced_doc.get("entries") if isinstance(forced_doc, dict) else None
    require(isinstance(entries, list) and entries,
            "forced list is empty; perform clean close-out instead of focal/rerate")
    forced = {}
    for entry in entries:
        require(isinstance(entry, dict), "non-object forced entry")
        kind, rid, name = entry.get("kind"), entry.get("rec_id"), entry.get("name")
        require(kind in ("country", "admin1") and isinstance(rid, str) and rid,
                f"invalid forced identity: {entry}")
        require(isinstance(name, str) and name and isinstance(entry.get("reasons"), list),
                f"missing forced name/reasons for {kind}:{rid}")
        require((kind, rid) not in forced, f"duplicate forced entry {kind}:{rid}")
        require(rid in working[kind], f"forced {kind}:{rid} missing from working data")
        require(working[kind][rid].get("name") == name,
                f"forced/working name mismatch for {kind}:{rid}")
        matches = [r for r in docs[kind]["records"] if r.get("rec_id") == rid]
        require(len(matches) == 1, f"forced {kind}:{rid} absent from manifest")
        require(matches[0].get("status") == "written",
                f"forced {kind}:{rid} was not written")
        require(matches[0].get("name") == name,
                f"forced/manifest name mismatch for {kind}:{rid}")
        forced[(kind, rid)] = entry
    missing = sorted(forced.keys() - written)
    extra = sorted(written - forced.keys())
    require(not missing and not extra,
            f"typed written/forced scope mismatch; missing={missing}, extra={extra}")
    return written, docs, forced

def preflight_output_timing(fw, tmp_dir=TMP_DIR, run_date=None):
    """Reject every stale focal/freeze/rerate output before rendering/writing."""
    if run_date is not None:
        validate_run_date(run_date)
        run_ids = rerate_run_ids(run_date)
    else:
        run_ids = {"country": "country", "admin1": "admin1"}
    p = focal_paths(fw, tmp_dir)
    for key in ("tmp", "tracked", "count", "prep"):
        require(not p[key].exists(), f"stale CASCADE-9 focal/prep artifact: {p[key]}")
    for name in ("dossier_quality_rerate_cascade9.json",
                 "dossier_quality_rerate_adm1_cascade9.json"):
        path = Path(fw) / "analysis" / name
        require(not path.exists(), f"rerate aggregate already exists: {path}")
    for run_id in run_ids.values():
        run_dir = Path(fw) / "runs" / run_id
        if run_dir.exists():
            require(run_dir.is_dir() and not any(run_dir.iterdir()),
                    f"focal requires an absent/empty rerate run dir: {run_dir}")

def count_text(focal) -> bytes:
    text = (f"FOCAL9 total={focal['total']} country={focal['n_country']} "
            f"adm1={focal['n_admin1']}\n")
    text += "".join(f"{key}={value}\n" for key, value in
                    sorted(focal["counts_by_category"].items()))
    return text.encode("utf-8")

def _stage(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    stage = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        stage.unlink(missing_ok=True)
        raise
    return stage

def transactional_write(outputs, replace_func=None):
    """Stage all outputs, commit in order, and roll back on any failure."""
    replace_func = replace_func or os.replace
    items = [(Path(path), data) for path, data in outputs]
    require(len({path for path, _ in items}) == len(items), "output paths must be distinct")
    for path, _ in items:
        require(not path.exists(), f"refusing to overwrite output: {path}")
    staged, committed = [], []
    try:
        for path, data in items:
            staged.append((_stage(path, data), path, data))
        for stage, path, data in staged:
            require(not path.exists(), f"output appeared during transaction: {path}")
            # Include the destination before calling: failure may be raised
            # after replacement, and rollback must still remove it.
            committed.append(path)
            replace_func(stage, path)
            require(path.read_bytes() == data, f"byte verification failed: {path}")
    except Exception as exc:
        rollback_errors = []
        for path in reversed(committed):
            try:
                path.unlink(missing_ok=True)
            except Exception as rollback_exc:
                rollback_errors.append(f"{path}: {rollback_exc}")
        for stage, _, _ in staged:
            stage.unlink(missing_ok=True)
        detail = f"transaction rolled back after {exc}"
        if rollback_errors:
            detail += "; rollback errors=" + "; ".join(rollback_errors)
        raise PrepError(detail) from exc
    finally:
        for stage, _, _ in staged:
            stage.unlink(missing_ok=True)

def atomic_replace(path, data: bytes, replace_func=None):
    """Atomically replace an existing file and restore it on any failure."""
    path = Path(path)
    replace_func = replace_func or os.replace
    original = path.read_bytes()
    stage = _stage(path, data)
    replaced = False
    try:
        # Mark before calling: an injected/IO failure may happen after the
        # destination was replaced but before the call returns.
        replaced = True
        replace_func(stage, path)
        require(path.read_bytes() == data, f"byte verification failed: {path}")
    except Exception as exc:
        if replaced:
            restore = _stage(path, original)
            try:
                os.replace(restore, path)
            finally:
                restore.unlink(missing_ok=True)
        stage.unlink(missing_ok=True)
        raise PrepError(f"atomic replace rolled back for {path}: {exc}") from exc
    finally:
        stage.unlink(missing_ok=True)

def install_render_caches(H):
    original_neutralize = H.neutralize
    neutralize_cache = {}
    def cached_neutralize(text, rec_name, iso3, parent_name, score_values=(),
                          sibling_names=(), division_repl="this division"):
        key = (text, rec_name, iso3, parent_name, tuple(score_values),
               tuple(sibling_names), division_repl)
        if key not in neutralize_cache:
            neutralize_cache[key] = original_neutralize(
                text, rec_name, iso3, parent_name, score_values, sibling_names, division_repl)
        return neutralize_cache[key]
    H.neutralize = cached_neutralize
    pattern_cache = {}
    def cached_replace_terms(text, terms, repl):
        for term in terms:
            if not term:
                continue
            pattern = pattern_cache.get(term)
            if pattern is None:
                pattern = re.compile(rf"\b{re.escape(term)}\b", re.I)
                pattern_cache[term] = pattern
            text = pattern.sub(repl, text)
        return text
    H._replace_terms = cached_replace_terms
    return cached_neutralize

def _parent_framework(rendered: str) -> str:
    """Extract the actual rendered parent component, not raw parent fields."""
    marker = "\n\n### DIVISION EVIDENCE\n"
    require(marker in rendered, "rendered ADM1 dossier lacks division marker")
    return rendered.split(marker, 1)[0]

def focal_typed_ids(doc, kind=None) -> dict[tuple[str, str], str]:
    focals = doc.get("focals") if isinstance(doc, dict) else None
    require(isinstance(focals, list), "focal focals must be a list")
    result = {}
    for item in focals:
        require(isinstance(item, dict), "non-object focal entry")
        kind_value, rid = item.get("kind"), item.get("rec_id")
        name = item.get("name")
        require(kind_value in ("country", "admin1") and isinstance(rid, str) and rid
                and isinstance(name, str) and name, f"invalid focal identity: {item}")
        key = (kind_value, rid)
        require(key not in result, f"duplicate focal {kind_value}:{rid}")
        if kind is None or kind_value == kind:
            result[key] = name
    return result

def cascade9_identity(frozen, focal_bytes: bytes, frozen_bytes: bytes,
                     prep_bytes: bytes) -> dict:
    """Bind an aggregate to the exact approved freeze and its input bytes."""
    require(isinstance(frozen, dict), "frozen identity must be an object")
    return {"baseline": frozen.get("baseline"),
            "focal_sha256": sha256_bytes(focal_bytes),
            "frozen_sha256": sha256_bytes(frozen_bytes),
            "prep_sha256": sha256_bytes(prep_bytes),
            "input_md5": frozen.get("working_md5"),
            "input_sha256": frozen.get("working_sha256")}

def _finite_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))

def _unit_domain_number(value):
    return _finite_number(value) and 0.0 <= value <= 1.0

def require_unit_domain(value, message):
    """Reject, rather than alter, numbers outside the rating/map-score domain."""
    require(_unit_domain_number(value),
            f"{message}: expected a finite JSON number in [0,1]")

def expected_rerate_coverage(focal_doc, frozen, kind: str) -> dict:
    """Recompute frozen focal regions, seeds, partners, and ordered coverage."""
    require(kind in ("country", "admin1"), f"invalid rerate kind: {kind}")
    require(isinstance(frozen, dict), "frozen snapshot must be an object")
    result = {}
    for (focal_kind, rid), name in focal_typed_ids(focal_doc, kind).items():
        if kind == "country":
            seed = frozen.get("countries", {}).get(rid)
            require_unit_domain(seed, f"country focal seed absent from freeze: {rid}")
            others = sorted((abs(value - seed), code)
                            for code, value in frozen["countries"].items() if code != rid)
            partners = [code for _, code in others[:3]]
            region = rid
        else:
            ent = frozen.get("admin1", {}).get(rid)
            require(isinstance(ent, dict), f"ADM1 focal absent from freeze: {rid}")
            require(ent.get("name") == name, f"ADM1 focal/frozen name mismatch: {rid}")
            seed = ent.get("prev_final")
            require_unit_domain(seed, f"ADM1 focal seed absent from freeze: {rid}")
            iso = ent.get("iso3")
            require(isinstance(iso, str) and iso in frozen.get("countries", {}),
                    f"ADM1 focal parent absent from freeze: {rid}")
            siblings = sorted((abs(other["prev_final"] - seed), sid)
                              for sid, other in frozen["admin1"].items()
                              if sid != rid and other.get("iso3") == iso)
            partners = [f"{iso}:country"] + [
                "{}:{}".format(sid, frozen["admin1"][sid]["name"]) for _, sid in siblings[:2]]
            region = f"{rid}:{name}"
        result[rid] = {"kind": kind, "rec_id": rid, "name": name,
                       "region": region, "seed": float(seed), "partners": partners}
    return result

def _alpha_for_update(update_number: int) -> float:
    # Keep in lockstep with global_adm1_iterative.alpha_for_update.
    if update_number <= 20:
        return 0.20
    if update_number <= 25:
        return 0.08
    return 0.05

def validate_aggregate(agg, focal_doc, kind: str, run_id: str, run_date: str,
                       frozen, identity):
    """Derive acceptance from actual ordered OK pairs and frozen coverage."""
    validate_run_date(run_date)
    require(kind in ("country", "admin1"), f"invalid aggregate kind: {kind}")
    require(run_id == rerate_run_ids(run_date)[kind], "aggregate run ID/date mismatch")
    require(isinstance(agg, dict), "rerate aggregate must be an object")
    require(agg.get("run_id") == run_id,
            f"wrong {kind} aggregate run_id: {agg.get('run_id')} != {run_id}")
    require(agg.get("run_date") == run_date, "aggregate/frozen run_date mismatch")
    require(agg.get("seed") == RERATE_SEED and agg.get("repeats") == RERATE_REPEATS,
            "aggregate seed/repeats differ from frozen rerate semantics")
    require("stopped" in agg and agg.get("stopped") is None, "rerate stopped is not None")
    require(isinstance(agg.get("transport_failure"), int)
            and not isinstance(agg.get("transport_failure"), bool)
            and agg.get("transport_failure") == 0, "transport_failure must be integer zero")
    require(agg.get("rerate_uncovered") == [], "rerate_uncovered must be empty")
    require(not agg.get("calls"), "CASCADE-9 aggregate must not contain append calls")
    require(isinstance(identity, dict) and isinstance(frozen, dict),
            "frozen aggregate identity is required")
    require(identity.get("baseline") == frozen.get("baseline")
            and identity.get("input_md5") == frozen.get("working_md5")
            and identity.get("input_sha256") == frozen.get("working_sha256"),
            "aggregate identity does not match the frozen input")
    for field in ("baseline", "focal_sha256", "frozen_sha256", "prep_sha256",
                  "input_md5", "input_sha256"):
        require(agg.get(field) == identity.get(field) and identity.get(field) is not None,
                f"aggregate {field} does not match the exact freeze/input identity")
    for field in ("focal_sha256", "frozen_sha256", "prep_sha256"):
        require(isinstance(identity.get(field), str)
                and re.fullmatch(r"[0-9a-f]{64}", identity[field]),
                f"invalid aggregate identity hash: {field}")
    per_unit = agg.get("per_unit")
    require(isinstance(per_unit, dict), "aggregate per_unit must be an object")
    expected = expected_rerate_coverage(focal_doc, frozen, kind)
    actual = {}
    for region, pu in per_unit.items():
        require(isinstance(pu, dict), f"non-object per_unit entry: {region}")
        pu_kind, rid = pu.get("kind"), pu.get("rec_id")
        require(pu_kind == kind and isinstance(rid, str) and rid,
                f"out-of-scope/wrong-kind per_unit entry: {region}")
        require(rid not in actual, f"duplicate per_unit rec_id: {kind}:{rid}")
        actual[rid] = (region, pu)
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    require(not missing and not extra,
            f"aggregate/focal coverage mismatch; missing={missing}, extra={extra}")
    iterations = agg.get("iterations")
    require(isinstance(iterations, list), "aggregate iterations must be a list")
    regions = {coverage["region"]: rid for rid, coverage in expected.items()}
    require(len(regions) == len(expected), "duplicate expected focal region")
    grouped = {rid: [] for rid in expected}
    iteration_numbers = set()
    for entry in iterations:
        require(isinstance(entry, dict), "non-object aggregate iteration")
        number = entry.get("iteration")
        require(isinstance(number, int) and not isinstance(number, bool) and number > 0
                and number not in iteration_numbers, "invalid/duplicate aggregate iteration number")
        iteration_numbers.add(number)
        region = entry.get("focal")
        require(region in regions, f"out-of-scope iteration focal: {region}")
        grouped[regions[region]].append(entry)
    require(sorted(iteration_numbers) == list(range(1, len(iterations) + 1)),
            "fresh CASCADE-9 aggregate iteration numbers are not contiguous")
    for rid, coverage in expected.items():
        region, pu = actual[rid]
        require(region == coverage["region"] and pu.get("name") == coverage["name"],
                f"aggregate focal identity/name mismatch: {kind}:{rid}")
        seed = pu.get("seed_previous_final")
        require_unit_domain(seed, f"invalid aggregate seed: {kind}:{rid}")
        require(float(seed) == coverage["seed"],
                f"aggregate/frozen seed mismatch: {kind}:{rid}")
        entries = sorted(grouped[rid], key=lambda entry: entry["iteration"])
        sequence = [(partner, repeat) for repeat in range(1, RERATE_REPEATS + 1)
                    for partner in coverage["partners"]]
        require(len(entries) == len(sequence), f"partial actual pair coverage: {kind}:{rid}")
        score = coverage["seed"]
        for update_number, (entry, (partner, repeat)) in enumerate(zip(entries, sequence), 1):
            require(entry.get("status") == "ok",
                    f"non-OK rating in supposedly complete coverage: {kind}:{rid}")
            require(entry.get("partner") == partner and entry.get("repeat") == repeat,
                    f"frozen partner/order mismatch: {kind}:{rid}")
            require(entry.get("focal") == coverage["region"], "iteration focal identity mismatch")
            a_region, b_region = entry.get("A_region"), entry.get("B_region")
            require({a_region, b_region} == {coverage["region"], partner}
                    and a_region != b_region, "iteration A/B regions do not match the scheduled pair")
            a_rating, b_rating = entry.get("A_rating"), entry.get("B_rating")
            require_unit_domain(a_rating,
                                f"invalid A_rating: {kind}:{rid}:update {update_number}")
            require_unit_domain(b_rating,
                                f"invalid B_rating: {kind}:{rid}:update {update_number}")
            rating = a_rating if a_region == coverage["region"] else b_rating
            alpha = _alpha_for_update(update_number)
            new_score = (1 - alpha) * score + alpha * rating
            require_unit_domain(new_score,
                                f"invalid derived replay score: {kind}:{rid}:update {update_number}")
            update = entry.get("update")
            require(isinstance(update, dict), "OK pair lacks its sequential update")
            require_unit_domain(update.get("old_score"),
                                f"invalid replay old_score: {kind}:{rid}:update {update_number}")
            require_unit_domain(update.get("new_score"),
                                f"invalid replay new_score: {kind}:{rid}:update {update_number}")
            require(update.get("region") == coverage["region"]
                    and update.get("update_number") == update_number
                    and update.get("alpha") == alpha and update.get("rating") == rating
                    and update.get("old_score") == score
                    and update.get("new_score") == new_score,
                    f"sequential ordered-alpha update mismatch: {kind}:{rid}")
            score = new_score
        expected_count = len(sequence)
        require(pu.get("n_pairs_expected") == expected_count
                and pu.get("n_pairs_completed") == expected_count
                and pu.get("n_pairs_ok") == expected_count
                and pu.get("fully_rerated") is True,
                f"successful pair counts do not prove complete coverage: {kind}:{rid}")
        final = pu.get("rerate_final")
        require_unit_domain(final, f"invalid aggregate final score: {kind}:{rid}")
        require(final == score,
                f"aggregate final is not derived from actual OK ratings: {kind}:{rid}")
    return {rid: actual[rid][1] for rid in expected}

def run(root=ROOT, fw=None, tmp_dir=TMP_DIR, commit=BASE, baseline_loader=None,
        expected_baseline_md5=EXPECTED_BASELINE_MD5, harness=None, ga=None,
        environ=None, run_date=None, replace_func=None, dependency_lister=None):
    """Compute and transactionally write focal outputs; no writes on preflight failure."""
    root = Path(root)
    fw = Path(fw) if fw is not None else root / FW_PREFIX
    tmp_dir = Path(tmp_dir)
    environ = os.environ if environ is None else environ
    run_date = require_run_date(environ) if run_date is None else validate_run_date(run_date)
    if environ.get("CASCADE9_RUN_DATE") is not None:
        require(environ.get("CASCADE9_RUN_DATE") == run_date,
                "explicit run_date differs from CASCADE9_RUN_DATE")
    assert_clean_environment(environ)
    preflight_output_timing(fw, tmp_dir, run_date)
    data = load_data_pair(root, commit, baseline_loader, expected_baseline_md5)
    base_c, base_a = data["base_c"], data["base_a"]
    cur_c, cur_a = data["cur_c"], data["cur_a"]
    sanity = validate_data_restrictions(base_c, base_a, cur_c, cur_a)
    dependency_sha256, baseline_dependency_sha256 = verify_focal_dependencies(
        root, fw, commit, baseline_loader, dependency_lister)
    reg, manifest_docs, forced = load_manifests_and_forced(fw, run_date, cur_c, cur_a)
    if harness is None or ga is None:
        sys.path.insert(0, str(fw))
        harness = harness or importlib.import_module("harness")
        ga = ga or importlib.import_module("global_adm1_iterative")
    H, GA = harness, ga
    cached_neutralize = install_render_caches(H)
    def adm1_dossier(sid, rec, admin1, countries, sibs=None, base=None):
        if base is None:
            base = H.render_admin1_dossier(sid, rec.get("iso3"), admin1, countries)
        if rec.get("blindSummary"):
            return base
        iso = str(rec.get("iso3"))
        parent = countries.get(iso) or {}
        if sibs is None:
            sibs = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
        score_vals = [rec.get("score"), rec.get("iterativeScore"),
                      parent.get("score"), parent.get("iterativeScore")]
        return GA.build_dossier(base, cached_neutralize(
            str(rec.get("summary") or ""), str(rec.get("name")), iso,
            str(parent.get("name") or ""), score_vals, sibs), False)
    co_own = sorted(k for k in cur_c if base_c[k] != cur_c[k])
    ao_own = sorted(k for k in cur_a if base_a[k] != cur_a[k])
    changed_countries = set(co_own)
    children = sorted(k for k, rec in cur_a.items() if rec.get("iso3") in changed_countries)
    cand_a = sorted(set(ao_own) | set(children))
    details = []
    for iso in sorted(cur_c):
        before = H.render_country_dossier(iso, base_c, include_regimes=True)
        current = H.render_country_dossier(iso, cur_c, include_regimes=True)
        if before != current:
            own = any(base_c[iso].get(f) != cur_c[iso].get(f) for f in BLIND)
            details.append({"kind": "country", "key": iso, "rec_id": iso,
                            "name": cur_c[iso]["name"], "own_blind_changed": own,
                            "regen": ("country", iso) in reg,
                            "len_b": len(before), "len_c": len(current),
                            "sha_b": sha256_bytes(before.encode())[:12],
                            "sha_c": sha256_bytes(current.encode())[:12]})

    sibs_b, sibs_c = sibling_map(base_a), sibling_map(cur_a)
    for sid in cand_a:
        iso = cur_a[sid].get("iso3")
        before_h = H.render_admin1_dossier(sid, iso, base_a, base_c)
        current_h = H.render_admin1_dossier(sid, iso, cur_a, cur_c)
        before_r = adm1_dossier(sid, base_a[sid], base_a, base_c,
                                sibs=sibs_b[str(iso)], base=before_h)
        current_r = adm1_dossier(sid, cur_a[sid], cur_a, cur_c,
                                 sibs=sibs_c[str(iso)], base=current_h)
        if before_r != current_r or before_h != current_h:
            own = any(base_a[sid].get(f) != cur_a[sid].get(f) for f in BLIND)
            own_summary_fallback = ((not cur_a[sid].get("blindSummary"))
                                    and base_a[sid].get("summary") != cur_a[sid].get("summary"))
            details.append({
                "kind": "admin1", "key": sid, "rec_id": sid, "name": cur_a[sid]["name"],
                "iso3": iso, "own_blind_changed": own,
                "own_summary_fallback_changed": own_summary_fallback,
                "parent_framework_changed": (_parent_framework(before_h)
                                               != _parent_framework(current_h)),
                "parent_any_changed": iso in co_own,
                "regen": ("admin1", sid) in reg,
                "harness_diff": before_h != current_h, "rerate_diff": before_r != current_r,
                "len_b": len(before_r), "len_c": len(current_r)})
    cats = Counter()
    for detail in details:
        if detail["regen"]:
            category = "regenerated"
        elif detail.get("own_blind_changed") or detail.get("own_summary_fallback_changed"):
            category = "blind-only-own"
        elif detail["kind"] == "admin1" and detail.get("parent_framework_changed"):
            category = "parent-framework-children"
        else:
            category = "other"
        require(category in CATEGORIES, f"invalid category {category}")
        detail["category"] = category
        detail["reason"] = category
        cats[(detail["kind"], category)] += 1
    focal_ids = {(d["kind"], d["rec_id"]) for d in details}
    require(len(focal_ids) == len(details), "duplicate typed focal rec_id")
    missing_regen = sorted(reg - focal_ids)
    own_blind_ids = {
        ("country", iso) for iso in co_own
        if any(base_c[iso].get(f) != cur_c[iso].get(f) for f in BLIND)
    } | {
        ("admin1", sid) for sid in ao_own
        if any(base_a[sid].get(f) != cur_a[sid].get(f) for f in BLIND)
    }
    missing_own_blind = sorted(own_blind_ids - focal_ids)
    require(not missing_regen, f"regenerated written records missing from focals: {missing_regen}")
    require(not missing_own_blind, f"own blind changes missing from focals: {missing_own_blind}")
    for detail in details:
        for field in ("kind", "key", "rec_id", "name", "category", "reason"):
            require(isinstance(detail.get(field), str) and detail[field],
                    f"focal {detail.get('rec_id')} missing mandatory {field}")
        require(detail["key"] == detail["rec_id"], "focal key/rec_id mismatch")
        working = cur_c if detail["kind"] == "country" else cur_a
        require(working[detail["rec_id"]]["name"] == detail["name"],
                "focal/working name mismatch")
    country_n = sum(d["kind"] == "country" for d in details)
    adm1_n = sum(d["kind"] == "admin1" for d in details)
    counts_by_category = {f"{kind}:{cat}": n for (kind, cat), n in sorted(cats.items())}
    regenerated = sorted(typed_label(kind, rid) for kind, rid in reg)
    out = {
        "run_date": run_date, "ratedAt": iso_run_date(run_date),
        "run_ids": {"regen": regen_run_ids(run_date), "rerate": rerate_run_ids(run_date)},
        "total": len(details), "n_country": country_n, "n_admin1": adm1_n,
        "country": sorted(rid for kind, rid in focal_ids if kind == "country"),
        "admin1": sorted(rid for kind, rid in focal_ids if kind == "admin1"),
        "regenerated": regenerated, "regen_set": regenerated,
        "parent_framework_children": sorted(
            d["rec_id"] for d in details if d["category"] == "parent-framework-children"),
        "counts": {"country": country_n, "adm1": adm1_n},
        "counts_by_category": counts_by_category,
        "candidate_counts": {"country_own_any": len(co_own), "admin1_own_any": len(ao_own),
                             "children_of_changed_countries": len(children),
                             "admin1_candidates": len(cand_a)},
        "sanity": {"regen_missing": missing_regen, "own_blind_missing": missing_own_blind,
                   **sanity},
        "working_md5": data["working_md5"], "baseline_md5": data["baseline_md5"],
        "working_sha256": data["working_sha256"], "baseline_sha256": data["baseline_sha256"],
        "dependency_sha256": dependency_sha256,
        "baseline_dependency_sha256": baseline_dependency_sha256,
        "method": (f"render-diff all countries + candidate admin1 only vs {commit} baseline; "
                   "all render dependencies baseline-byte-pinned; exact typed forced==written; "
                   "parent category uses the actual rendered parent-framework component"),
        "baseline": commit, "focals": details,
    }
    require(out["total"] == country_n + adm1_n == len(out["focals"]), "focal count mismatch")
    require(sum(counts_by_category.values()) == len(details), "category count mismatch")
    rendered = encoded(out)
    paths = focal_paths(fw, tmp_dir)
    transactional_write([(paths["tmp"], rendered), (paths["tracked"], rendered),
                         (paths["count"], count_text(out))], replace_func=replace_func)
    print(f"FOCAL9 TOTAL={len(details)} country={country_n} adm1={adm1_n}", flush=True)
    return out

def main():
    try:
        run()
    except (PrepError, AssertionError, KeyError, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"CASCADE-9 focal preflight/computation failed: {exc}") from exc

if __name__ == "__main__":
    main()
