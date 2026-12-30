#!/usr/bin/env python3
"""Research-wave task-manifest generator (V2 scaffold) — deterministic, fail-closed.

Recreate-v2-20261230 TASK E deliverable 2. Stdlib only. Generates the
per-jurisdiction research task manifest consumed by the staged-research
wave runner: ONE task object per sampled jurisdiction, carrying the
Addendum-B research requirements and the V2 output contract.

MANIFEST GENERATOR ONLY: this tool performs no fetching, no model calls,
and invents no jurisdiction facts. Every descriptive field is copied
verbatim from the frozen sampling frame (--sample); name and score are
deliberately NOT copied into task objects (firewall: no V1 facts in
research briefs — band/stratum are frame strata labels, required by the
tasking, and carry no V1 prose).

Input: evaluation/sample.json shape (frozen frame):
  top-level: seed (int), selections: {countries, adm1_dossier,
                                      adm1_inherited}
  countries[] item keys:      iso3, name, band, score, sources_count,
                              source_tertile, stratum, deterministic_include
                              (null or a list of reason tags)
  adm1_dossier[] item keys:   id, iso3, name, band, score, sources_count,
                              source_tertile, stratum, parent_research_backed
  adm1_inherited[] item keys: id, iso3, name, band, score, stratum,
                              parent_band, parent_score, deterministic_include
For ADM1 items iso3 is the PARENT country code. Any missing or mistyped
field fails closed (nothing is written).

Output document:
  {tool, seed, sample_sha256, counts: {countries, adm1_dossier,
   adm1_inherited, tasks}, tasks: [...], _count_marker}
Task order is deterministic: kinds in fixed order (countries, then
adm1_dossier, then adm1_inherited), each preserving the frame's own list
order (the frame is frozen, so its order is part of its identity).
Written transactionally (temp + fsync + read-back verify + atomic
rename, with rollback), mirroring focal_v2.py.

Thin-data waiver (prereg Addendum B item 1): a country task whose frame
source_tertile is 1 (thinnest source-count third) carries min_sources 6
with thin_data_waiver=true; all other country tasks carry min_sources 8.
ADM1 tasks (dossier and inherited) carry min_sources 6.

Exit codes: 0 success; 1 fail-closed (nothing written).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True   # keep the experiment directory clean

TOOL = "research_wave_v2.py"

COUNTRY_KEYS = ("iso3", "name", "band", "score", "sources_count",
                "source_tertile", "stratum", "deterministic_include")
DOSSIER_KEYS = ("id", "iso3", "name", "band", "score", "sources_count",
                "source_tertile", "stratum", "parent_research_backed")
INHERITED_KEYS = ("id", "iso3", "name", "band", "score", "stratum",
                  "parent_band", "parent_score", "deterministic_include")

KIND_ORDER = (("countries", "country", COUNTRY_KEYS),
              ("adm1_dossier", "adm1-dossier", DOSSIER_KEYS),
              ("adm1_inherited", "adm1-inherited", INHERITED_KEYS))

REQUIRED_OUTPUT_FIELDS = ("blindSummary", "sources", "blindSourceSummaries",
                          "entry_border_checklist", "search_log",
                          "contradiction_disclosure")

COUNTRY_MIN_SOURCES = 8
COUNTRY_WAIVER_MIN_SOURCES = 6
ADM1_MIN_SOURCES = 6
THIN_TERTILE = 1


class WaveError(RuntimeError):
    """Any validation/refusal failure; the run fails closed."""


def require(condition, message):
    if not condition:
        raise WaveError(message)


def _nonempty_string(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_number(value, what, lo=None, hi=None):
    require(not isinstance(value, bool) and isinstance(value, (int, float)),
            f"{what} must be a number, got {value!r}")
    require(math.isfinite(value), f"{what} must be finite, got {value!r}")
    if lo is not None:
        require(value >= lo, f"{what} below {lo}: {value!r}")
    if hi is not None:
        require(value <= hi, f"{what} above {hi}: {value!r}")


def _require_int(value, what, lo=None, hi=None):
    require(isinstance(value, int) and not isinstance(value, bool),
            f"{what} must be an int, got {value!r}")
    if lo is not None:
        require(value >= lo, f"{what} below {lo}: {value!r}")
    if hi is not None:
        require(value <= hi, f"{what} above {hi}: {value!r}")


def validate_item(el, keys, what):
    """Fail closed on any missing/mistyped frame field (shape only; the
    values themselves are never reinterpreted or invented)."""
    require(isinstance(el, dict), f"{what} item is not a dict: {el!r:.80}")
    for key in keys:
        require(key in el, f"{what} item missing required key {key!r}: "
                           f"{json.dumps(el)[:120]}")
    idkey = "iso3" if "iso3" in keys and "id" not in keys else "id"
    require(_nonempty_string(el[idkey]),
            f"{what} item {idkey} must be a non-empty string")
    require(_nonempty_string(el["iso3"]),
            f"{what} item iso3 must be a non-empty string")
    require(_nonempty_string(el["name"]),
            f"{what} item name must be a non-empty string")
    require(_nonempty_string(el["band"]),
            f"{what} item band must be a non-empty string")
    require(_nonempty_string(el["stratum"]),
            f"{what} item stratum must be a non-empty string")
    _require_number(el["score"], f"{what} item score", 0.0, 1.0)
    if "sources_count" in keys:
        _require_int(el["sources_count"], f"{what} item sources_count", 0)
    if "source_tertile" in keys:
        _require_int(el["source_tertile"], f"{what} item source_tertile", 1, 3)
    if "deterministic_include" in keys:
        # The frozen frame uses null for "not a deterministic include" and
        # a list of reason tags otherwise; both shapes are accepted.
        di = el["deterministic_include"]
        require(di is None or (isinstance(di, list)
                               and all(_nonempty_string(x) for x in di)),
                f"{what} item deterministic_include must be null or a list "
                f"of non-empty strings, got {di!r:.80}")
    if "parent_research_backed" in keys:
        require(isinstance(el["parent_research_backed"], bool),
                f"{what} item parent_research_backed must be a bool")
    if "parent_band" in keys:
        pb = el["parent_band"]
        require(pb is None or _nonempty_string(pb),
                f"{what} item parent_band must be null or a non-empty string")
    if "parent_score" in keys:
        ps = el["parent_score"]
        require(ps is None or (not isinstance(ps, bool)
                               and isinstance(ps, (int, float))
                               and math.isfinite(ps)),
                f"{what} item parent_score must be null or a finite number")

# --------------------------------------------------------------------------- #
# Task construction (Addendum B requirements + V2 output contract)
# --------------------------------------------------------------------------- #

def build_requirements(min_sources, thin_data_waiver):
    """Addendum B research requirements (preregistration, pilot-derived)."""
    return {
        "min_operative_sources": min_sources,
        "thin_data_waiver": thin_data_waiver,
        "source_type_diversity": {
            "official_or_primary": ">=1 where one exists (government, court, "
                                   "legislature, official advisory)",
            "independent_or_ngo": ">=1",
            "secondary_compilations_alone_insufficient": True,
        },
        "entry_border_checklist_required": True,
        "absence_claims_need_search_log": True,
        "contradiction_materiality_filter": True,
        "firewall_no_v1_facts": True,
    }


def build_output_contract(min_sources):
    """V2 output contract (Addendum A source format + Addendum B evidence)."""
    return {
        "required_fields": list(REQUIRED_OUTPUT_FIELDS),
        "min_sources": min_sources,
        "sources_all_dict_url_summary": True,
        "blindSourceSummaries_parallel": True,
        "entry_border_checklist_required": True,
        "absence_claims_need_search_log": True,
        "contradiction_materiality_filter": True,
        "firewall_no_v1_facts": True,
    }


def build_task(el, kind):
    """One task object per sampled jurisdiction. Only frame strata labels
    (band/stratum) and ids are copied; name and score are NOT (firewall)."""
    if kind == "country":
        rec_id = el["iso3"]
        waiver = el["source_tertile"] == THIN_TERTILE
        min_sources = (COUNTRY_WAIVER_MIN_SOURCES if waiver
                       else COUNTRY_MIN_SOURCES)
        task_id = "country:" + rec_id
    else:
        rec_id = el["id"]
        waiver = False
        min_sources = ADM1_MIN_SOURCES
        task_id = kind + ":" + rec_id
    return {
        "task_id": task_id,
        "kind": kind,
        "rec_id": rec_id,
        "iso3": el["iso3"],          # parent country code for ADM1 kinds
        "band": el["band"],
        "stratum": el["stratum"],
        "requirements": build_requirements(min_sources, waiver),
        "output_contract": build_output_contract(min_sources),
    }


# --------------------------------------------------------------------------- #
# Sample loading + validation
# --------------------------------------------------------------------------- #

def load_sample(path):
    p = Path(path)
    require(p.is_file(), f"--sample input is not a file: {path}")
    raw = p.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WaveError(f"--sample input is not valid JSON: {path}: {exc}") from exc
    require(isinstance(doc, dict), "sample must be a JSON object")
    seed = doc.get("seed")
    _require_int(seed, "sample seed")
    selections = doc.get("selections")
    require(isinstance(selections, dict),
            "sample missing 'selections' object")
    tasks = []
    counts = {}
    seen_ids = set()
    for list_key, kind, keys in KIND_ORDER:
        items = selections.get(list_key)
        require(isinstance(items, list),
                f"sample selections.{list_key} must be a list")
        counts[list_key] = len(items)
        for i, el in enumerate(items):
            what = f"selections.{list_key}[{i}]"
            validate_item(el, keys, what)
            task = build_task(el, kind)
            require(task["task_id"] not in seen_ids,
                    f"duplicate task_id across the frame: {task['task_id']!r}")
            seen_ids.add(task["task_id"])
            tasks.append(task)
    counts["tasks"] = len(tasks)
    return doc, seed, tasks, counts, sha256_bytes(raw)


# --------------------------------------------------------------------------- #
# Transactional write (mirror of focal_v2.py)
# --------------------------------------------------------------------------- #

def encode(doc) -> bytes:
    return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")


def verify_output(raw: bytes, n_tasks: int):
    """Read-back verification: _count_marker is the last top-level field
    and all count views agree."""
    text = raw.decode("utf-8")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WaveError(f"output read-back is not valid JSON: {exc}") from exc
    keys = list(doc.keys())
    require(keys and keys[-1] == "_count_marker",
            "output read-back: _count_marker is not the last top-level field")
    require(text.rindex('"_count_marker"') > text.rindex('"tasks"'),
            "output read-back: _count_marker does not appear last in text")
    require(doc.get("_count_marker") == n_tasks
            == len(doc.get("tasks", []))
            == doc.get("counts", {}).get("tasks"),
            "output read-back: _count_marker / len(tasks) / counts.tasks "
            "mismatch")


def transactional_write(path, data: bytes, n_tasks: int):
    """Temp file + fsync + read-back verify + atomic rename, with rollback
    of a pre-existing destination on post-rename verification failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    original = path.read_bytes() if existed else None
    fd, tmpname = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                   dir=path.parent)
    stage = Path(tmpname)
    committed = False
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        staged = stage.read_bytes()
        require(staged == data, "staged output byte verification failed")
        verify_output(staged, n_tasks)
        os.replace(stage, path)
        committed = True
        final = path.read_bytes()
        require(final == data, "final output byte verification failed")
        verify_output(final, n_tasks)
    except Exception as exc:
        if committed:
            try:
                if existed:
                    rfd, rname = tempfile.mkstemp(
                        prefix=f".{path.name}.rollback.", suffix=".tmp",
                        dir=path.parent)
                    with os.fdopen(rfd, "wb") as handle:
                        handle.write(original)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(rname, path)
                    Path(rname).unlink(missing_ok=True)
                else:
                    path.unlink(missing_ok=True)
            except Exception as rollback_exc:
                raise WaveError(
                    f"write to {path} failed ({exc}); rollback also failed: "
                    f"{rollback_exc}") from exc
        raise WaveError(f"transactional write failed for {path}: {exc}") from exc
    finally:
        stage.unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog=TOOL,
        description="Deterministic V2 research-wave task-manifest generator "
                    "(stdlib-only, offline, fail-closed; manifest generator "
                    "only — no fetching, no model calls).")
    parser.add_argument("--sample", required=True,
                        help="path to the frozen evaluation/sample.json frame")
    parser.add_argument("--out", required=True,
                        help="output manifest JSON path")
    parser.add_argument("--seed", type=int, default=None,
                        help="RNG seed recorded in the manifest (default: "
                             "the sample frame's own seed)")
    return parser.parse_args(argv)


def run(args):
    _doc, sample_seed, tasks, counts, sample_sha = load_sample(args.sample)
    seed = args.seed if args.seed is not None else sample_seed
    _require_int(seed, "--seed")
    doc = {
        "tool": TOOL,
        "seed": seed,
        "sample_sha256": sample_sha,
        "counts": counts,
        "tasks": tasks,
        "_count_marker": len(tasks),
    }
    require(doc["_count_marker"] == counts["tasks"] == len(tasks),
            "internal count mismatch before write")
    transactional_write(args.out, encode(doc), len(tasks))
    return doc


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        doc = run(args)
    except WaveError as exc:
        print(f"{TOOL}: FAIL CLOSED (nothing written): {exc}",
              file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"{TOOL}: FAIL CLOSED (nothing written): {exc}",
              file=sys.stderr)
        return 1
    c = doc["counts"]
    print(f"{TOOL}: wrote {args.out} seed={doc['seed']} "
          f"countries={c['countries']} adm1_dossier={c['adm1_dossier']} "
          f"adm1_inherited={c['adm1_inherited']} tasks={c['tasks']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
