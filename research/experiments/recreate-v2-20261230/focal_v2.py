#!/usr/bin/env python3
"""Deterministic V2 focal/anchor pairing generator (stdlib-only, offline, $0).

Implements reports/11-focal-anchor-design.md §3 (focal generation) and §5
(inherited/estimated ADM1 parent-anchor pairings). Fail-closed: any argument,
input, or write violation exits nonzero and writes NOTHING. The output is
written transactionally (temp file + fsync + read-back verification + atomic
rename); a pre-existing --out file is never clobbered by a failed run. No
network, no third-party imports, no hardcoded input hashes: input sha256
values are computed from the CLI-supplied files at run time.

Input record shapes (both supported):
  * dict-of-dicts   {record_id: record}           (the data/*.json shape)
  * list-of-dicts   [ {..., "id": record_id}, ... ]
Countries are keyed by iso3; ADM1 records are keyed by their region id and
carry an "iso3" parent pointer. Any other container shape fails closed.

Validation (fail closed; the FIRST violation wins; visit order is fixed and
documented here so the surfaced error is deterministic):
  1. CLI args: --run-date strict YYYYMMDD and a real calendar date
     (semantics mirror cascade9_run_date.validate_run_date; stdlib-only
     reimplementation, no import coupling), --repeats >= 1, distinct input
     file basenames.
  2. Both files read, sha256'd, JSON-parsed, shape-normalized.
  3. ADM1 records visited in ascending focal_id order; per record, fields in
     this order: seed score -> blindSummary -> sources (Addendum A) ->
     blindSourceSummaries -> estimated flag -> iso3 -> parent coverage.
  4. Country records visited in ascending iso3 order; same field order minus
     the ADM1-specific checks. ADM1 is validated first because it carries the
     V2-specific estimated/parent-anchor semantics and the bulk of the focal
     frame; parent coverage uses the country key set loaded in step 2.
Field rules:
  * Seed score: "iterativeScore" if present and not null, else "score"; must
    be a finite number in [0,1]. bool rejected; non-numbers rejected;
    out-of-range REJECTED, never clamped. An invalid iterativeScore does not
    silently fall back to score.
  * blindSummary: non-empty string.
  * sources (Addendum A): a list whose every item is a dict {url, summary}
    with non-empty string url and summary. A bare string (or any non-dict)
    FAILS with an "Addendum A violation" error. An empty list is allowed
    (quarantined records may have no sources).
  * blindSourceSummaries: a list of non-empty strings with length exactly
    len(sources) (parallel 1:1).
  * estimated (ADM1 only): if present must be a bool (default False).
    Estimated records are parent-anchor focals and are EXCLUDED from sibling
    candidate pools (spec §5: they never enter focal-vs-sibling pairings as
    evidence-bearing dossiers). The flag is meaningless for countries.
  * iso3 (ADM1 only): non-empty string; must exist as a country record key
    (countries must cover ADM1 parents).

Pairing shapes (dossier_quality_rerate.py focal shape; candidate ordering
mirrors global_adm1_iterative.candidates_for / candidate_k_for). SPEC-11 §3
CLARIFICATION (orchestrator ruling, recorded in reports/13-focal-v2.md): the
atomic emitted unit is one (focal, partner, repeat) triple — the same unit
the canonical rerate runner schedules per paid call — NOT a focal element
carrying a partner list. Partner candidate sets:
  * country focal (every country in input): up to 3 nearest OTHER countries
    by |seed score difference|, tie-break iso3 ascending (capped at the
    number available, mirroring candidate_k_for's cap-at-n-1). A country
    focal with zero possible partners (single-country input) fails closed.
  * ADM1 dossier focal (not estimated): [parent iso3] + up to 2 nearest
    non-estimated siblings by |seed score difference|, tie-break focal_id
    ascending (capped at available siblings). The parent is always present.
  * ADM1 estimated focal: [parent iso3] only; kind "admin1-parent-anchor",
    pairing_kind "parent-anchor", estimated true. render_parent_anchor_dossier
    is the runtime render; this tool only emits the pairing.
Each candidate partner yields repeats elements (repeat 1..R), emitted in
the deterministic pre-sort order listed above.

RNG consumption order (single random.Random(seed) instance; also documented
in reports/13-focal-v2.md). Elements are emitted in this exact order:
  (1) country focals, ascending iso3;
  (2) ADM1 dossier focals, ascending focal_id;
  (3) ADM1 parent-anchor (estimated) focals, ascending focal_id;
and within each focal: repeat 1..R ascending (outer loop), then partners in
deterministic pre-sort order (inner loop): country nearest by (|score diff|,
iso3 asc); ADM1 dossier [parent iso3] + siblings by (|score diff|, focal_id
asc); parent-anchor [parent iso3]. Exactly ONE RNG call occurs per emitted
element: rng.shuffle([focal_id, partner_id]) on a fresh 2-element list, and
a_is_focal = (shuffled[0] == focal_id) preassigns the A/B slot for that
paid call. The future runner must NOT reshuffle slots (A_region = focal_id
if a_is_focal else partner_id). Model assignment is NOT done here (runtime
pick_model_balanced, least-used per focal). Same inputs + same seed =>
byte-identical output; a different seed changes only a_is_focal
assignments, never partner sets, emission order, or counts.

Output JSON (top-level field order is significant; _count_marker is
constructed last so it is the last field in the file text, and this is
verified by read-back after writing):
  {
    "tool": "focal_v2.py",
    "run_date": "YYYYMMDD",
    "seed": int, "repeats": int,
    "inputs": {basename: sha256},         # countries basename first
    "counts": {"countries": n, "adm1_dossier": n, "adm1_estimated": n,
               "pairings": n},
    "pairings": [                          # one element per (focal,
      {                                    #   partner, repeat) triple =
        "focal_id": str,                   #   one scheduled paid call
        "kind": "country" | "admin1" | "admin1-parent-anchor",
        "pairing_kind": "country" | "admin1" | "parent-anchor",
        "focal_iso3": str,                 # ADM1 kinds only
        "partner_id": str,                 # singular; never == focal_id
        "a_is_focal": bool,                # preassigned A/B slot
        "seed_score_focal": float,
        "estimated": bool,
        "repeat": int                      # 1..repeats
      }, ... ],
    "_count_marker": <len(pairings)>       # constructed LAST; equals
  }                                        # counts.pairings
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

TOOL = "focal_v2.py"
DEFAULT_SEED = 20261230
DEFAULT_REPEATS = 2
COUNTRY_PARTNER_K = 3
ADM1_SIBLING_K = 2
_RUN_DATE_RE = re.compile(r"^[0-9]{8}$")


class FocalError(RuntimeError):
    """Any validation/IO failure; the run fails closed (nothing written)."""


def require(condition, message):
    if not condition:
        raise FocalError(message)


def validate_run_date(value):
    """Strict YYYYMMDD + real calendar date (cascade9_run_date semantics)."""
    require(isinstance(value, str) and _RUN_DATE_RE.fullmatch(value),
            f"--run-date must be exactly YYYYMMDD, got {value!r}")
    try:
        datetime.strptime(value, "%Y%m%d")
    except ValueError as exc:
        raise FocalError(
            f"--run-date is not a valid calendar date: {value!r}") from exc
    return value


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _nonempty_string(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def load_records(path, kind):
    """Read + shape-normalize a record file.

    Returns (records, sha256_hex, basename) where records maps
    record_id -> record dict. Supported shapes: dict-of-dicts
    {id: record} or a list of dicts each carrying a non-empty string
    "id". Anything else fails closed.
    """
    p = Path(path)
    require(p.is_file(), f"--{kind} input is not a file: {path}")
    raw = p.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FocalError(f"--{kind} input is not valid JSON: {path}: {exc}") from exc
    if isinstance(doc, dict):
        items = list(doc.items())
    elif isinstance(doc, list):
        items = []
        for i, rec in enumerate(doc):
            require(isinstance(rec, dict),
                    f"--{kind} list item {i} is not a dict: {path}")
            rid = rec.get("id")
            require(_nonempty_string(rid),
                    f"--{kind} list item {i} lacks a non-empty string 'id': {path}")
            items.append((rid, rec))
    else:
        raise FocalError(
            f"--{kind} input must be a dict-of-dicts or a list of records "
            f"with 'id' keys: {path}")
    records = {}
    for rid, rec in items:
        require(_nonempty_string(rid),
                f"--{kind} record id must be a non-empty string: {rid!r}")
        require(isinstance(rec, dict),
                f"--{kind} record {rid!r} is not a dict")
        require(rid not in records, f"--{kind} duplicate record id: {rid!r}")
        records[rid] = rec
    require(records, f"--{kind} input contains no records: {path}")
    return records, sha256_bytes(raw), p.name


def seed_score_of(rec, rid, kind) -> float:
    """Seed score: iterativeScore else score; finite in [0,1].

    bool rejected; out-of-range rejected (NEVER clamped); an invalid
    iterativeScore never silently falls back to score.
    """
    value, field = None, None
    for key in ("iterativeScore", "score"):
        if key in rec and rec[key] is not None:
            value, field = rec[key], key
            break
    require(field is not None,
            f"{kind} record {rid!r} has no seed score "
            f"(neither 'iterativeScore' nor 'score')")
    require(not isinstance(value, bool),
            f"{kind} record {rid!r} seed score ({field}) must be a number, "
            f"not a bool: {value!r}")
    require(isinstance(value, (int, float)),
            f"{kind} record {rid!r} seed score ({field}) must be a number: "
            f"{value!r}")
    require(math.isfinite(value),
            f"{kind} record {rid!r} seed score ({field}) is not finite: "
            f"{value!r}")
    require(0.0 <= value <= 1.0,
            f"{kind} record {rid!r} seed score ({field}) out of [0,1] "
            f"(rejected, never clamped): {value!r}")
    return float(value)


def validate_common_fields(rec, rid, kind) -> float:
    """Per-record field order: seed score -> blindSummary -> sources
    (Addendum A) -> blindSourceSummaries. Returns the seed score."""
    score = seed_score_of(rec, rid, kind)
    require(_nonempty_string(rec.get("blindSummary")),
            f"{kind} record {rid!r} blindSummary must be a non-empty string")
    sources = rec.get("sources")
    require(isinstance(sources, list),
            f"{kind} record {rid!r} sources must be a list")
    for i, item in enumerate(sources):
        require(isinstance(item, dict),
                f"Addendum A violation: {kind} record {rid!r} sources[{i}] "
                f"is not a dict (V2 requires all-dict {{url, summary}}; bare "
                f"strings fail): {item!r:.100}")
        require(_nonempty_string(item.get("url")),
                f"{kind} record {rid!r} sources[{i}].url must be a non-empty "
                f"string")
        require(_nonempty_string(item.get("summary")),
                f"Addendum A violation: {kind} record {rid!r} sources[{i}]"
                f".summary must be a non-empty string")
    bss = rec.get("blindSourceSummaries")
    require(isinstance(bss, list),
            f"{kind} record {rid!r} blindSourceSummaries must be a list "
            f"parallel to sources")
    require(len(bss) == len(sources),
            f"{kind} record {rid!r} blindSourceSummaries length {len(bss)} "
            f"!= sources length {len(sources)} (must be parallel 1:1)")
    for i, item in enumerate(bss):
        require(_nonempty_string(item),
                f"{kind} record {rid!r} blindSourceSummaries[{i}] must be a "
                f"non-empty string")
    return score


def validate_admin1_record(rec, rid, country_ids):
    """ADM1 record: common fields, then estimated flag -> iso3 -> parent
    coverage (in that order). Returns (score, iso3, estimated)."""
    score = validate_common_fields(rec, rid, "admin1")
    estimated = rec.get("estimated", False)
    require(isinstance(estimated, bool),
            f"admin1 record {rid!r} estimated flag must be a bool, got "
            f"{estimated!r}")
    iso3 = rec.get("iso3")
    require(_nonempty_string(iso3),
            f"admin1 record {rid!r} iso3 must be a non-empty string")
    require(iso3 in country_ids,
            f"admin1 record {rid!r} iso3 {iso3!r} has no parent country "
            f"record (countries must cover ADM1 parents)")
    return score, iso3, estimated


def build_pairings(country_ids, cscores, adm1_ids, ascores, aiso3,
                   aestimated, seed, repeats):
    """Emit one element per (focal, partner, repeat) triple, in the
    documented emission/RNG-consumption order."""
    rng = random.Random(seed)
    pairings = []
    groups = {}
    for sid in adm1_ids:
        groups.setdefault(aiso3[sid], []).append(sid)

    def emit(focal_id, kind, pairing_kind, partners_pre, score_focal,
             focal_iso3=None, estimated=False):
        require(partners_pre, f"{kind} focal {focal_id!r} has no partners")
        for repeat in range(1, repeats + 1):
            for partner_id in partners_pre:  # deterministic pre-sort order
                require(partner_id != focal_id,
                        f"{kind} focal {focal_id!r} self-pairing forbidden")
                slots = [focal_id, partner_id]
                rng.shuffle(slots)  # exactly one RNG call per emitted element
                entry = {"focal_id": focal_id, "kind": kind,
                         "pairing_kind": pairing_kind}
                if focal_iso3 is not None:
                    entry["focal_iso3"] = focal_iso3
                entry["partner_id"] = partner_id
                entry["a_is_focal"] = slots[0] == focal_id
                entry["seed_score_focal"] = score_focal
                entry["estimated"] = estimated
                entry["repeat"] = repeat
                pairings.append(entry)

    # 1. country focals, ascending iso3; up to 3 nearest other countries.
    for cid in country_ids:
        others = [o for o in country_ids if o != cid]
        others.sort(key=lambda o: (abs(cscores[o] - cscores[cid]), o))
        emit(cid, "country", "country", others[:COUNTRY_PARTNER_K],
             cscores[cid])

    # 2. ADM1 dossier focals, ascending focal_id; parent + up to 2 nearest
    #    non-estimated siblings (estimated records never enter
    #    focal-vs-sibling pairings, spec §5).
    for sid in adm1_ids:
        if aestimated[sid]:
            continue
        iso = aiso3[sid]
        sibs = [s for s in groups[iso] if s != sid and not aestimated[s]]
        sibs.sort(key=lambda s: (abs(ascores[s] - ascores[sid]), s))
        emit(sid, "admin1", "admin1", [iso] + sibs[:ADM1_SIBLING_K],
             ascores[sid], focal_iso3=iso)

    # 3. ADM1 parent-anchor focals (estimated), ascending focal_id.
    for sid in adm1_ids:
        if not aestimated[sid]:
            continue
        iso = aiso3[sid]
        emit(sid, "admin1-parent-anchor", "parent-anchor", [iso],
             ascores[sid], focal_iso3=iso, estimated=True)
    return pairings


def build_document(run_date, seed, repeats, inputs, counts, pairings):
    # Field order is significant: _count_marker is constructed LAST so it is
    # the last field in the file text (verified by read-back after write).
    return {
        "tool": TOOL,
        "run_date": run_date,
        "seed": seed,
        "repeats": repeats,
        "inputs": inputs,
        "counts": counts,
        "pairings": pairings,
        "_count_marker": len(pairings),
    }


def encode(doc) -> bytes:
    return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")


def verify_output(raw: bytes, n_pairings: int):
    """Read-back verification: _count_marker is the last top-level field in
    the file text and all count views agree."""
    text = raw.decode("utf-8")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FocalError(f"output read-back is not valid JSON: {exc}") from exc
    keys = list(doc.keys())
    require(keys and keys[-1] == "_count_marker",
            "output read-back: _count_marker is not the last top-level field")
    require(text.rindex('"_count_marker"') > text.rindex('"pairings"'),
            "output read-back: _count_marker does not appear last in text")
    require(doc.get("_count_marker") == n_pairings
            == len(doc.get("pairings", []))
            == doc.get("counts", {}).get("pairings"),
            "output read-back: _count_marker / len(pairings) / "
            "counts.pairings mismatch")


def transactional_write(path, data: bytes, n_pairings: int):
    """Temp file + fsync + read-back verify + atomic rename.

    A pre-existing destination is backed up and restored if post-rename
    verification fails, so a failed run never clobbers it. Validation
    failures never reach this function at all.
    """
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
        verify_output(staged, n_pairings)
        os.replace(stage, path)
        committed = True
        final = path.read_bytes()
        require(final == data, "final output byte verification failed")
        verify_output(final, n_pairings)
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
                raise FocalError(
                    f"write to {path} failed ({exc}); rollback also failed: "
                    f"{rollback_exc}") from exc
        raise FocalError(f"transactional write failed for {path}: {exc}") from exc
    finally:
        stage.unlink(missing_ok=True)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog=TOOL,
        description="Deterministic V2 focal/anchor pairing generator "
                    "(stdlib-only, offline, fail-closed).")
    parser.add_argument("--countries", required=True,
                        help="path to the countries record file")
    parser.add_argument("--admin1", required=True,
                        help="path to the ADM1 record file")
    parser.add_argument("--run-date", required=True, dest="run_date",
                        help="explicit run date, exactly YYYYMMDD")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"RNG seed (default {DEFAULT_SEED})")
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS,
                        help=f"pairing copies per focal (default "
                             f"{DEFAULT_REPEATS})")
    parser.add_argument("--out", required=True, help="output JSON path")
    return parser.parse_args(argv)


def run(args):
    run_date = validate_run_date(args.run_date)
    require(isinstance(args.repeats, int) and args.repeats >= 1,
            f"--repeats must be an int >= 1, got {args.repeats!r}")
    countries, sha_c, base_c = load_records(args.countries, "countries")
    admin1, sha_a, base_a = load_records(args.admin1, "admin1")
    require(base_c != base_a,
            f"input file basenames must be distinct (both are {base_c!r})")

    # Validation visit order (documented in the module docstring): ADM1
    # records first in ascending focal_id order, then countries in
    # ascending iso3 order. First violation wins; nothing is written.
    country_ids = set(countries)
    ascores, aiso3, aestimated = {}, {}, {}
    for sid in sorted(admin1):
        score, iso3, est = validate_admin1_record(admin1[sid], sid, country_ids)
        ascores[sid], aiso3[sid], aestimated[sid] = score, iso3, est
    cscores = {}
    for cid in sorted(countries):
        cscores[cid] = validate_common_fields(countries[cid], cid, "country")

    country_order = sorted(countries)
    adm1_order = sorted(admin1)
    pairings = build_pairings(country_order, cscores, adm1_order, ascores,
                              aiso3, aestimated, args.seed, args.repeats)
    n_dossier = sum(1 for sid in adm1_order if not aestimated[sid])
    n_estimated = sum(1 for sid in adm1_order if aestimated[sid])
    counts = {"countries": len(country_order), "adm1_dossier": n_dossier,
              "adm1_estimated": n_estimated, "pairings": len(pairings)}
    inputs = {base_c: sha_c, base_a: sha_a}
    doc = build_document(run_date, args.seed, args.repeats, inputs, counts,
                         pairings)
    require(doc["_count_marker"] == counts["pairings"] == len(pairings),
            "internal count mismatch before write")
    transactional_write(args.out, encode(doc), len(pairings))
    return doc


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        doc = run(args)
    except FocalError as exc:
        print(f"{TOOL}: FAIL CLOSED (nothing written): {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:  # ValueError covers JSONDecodeError
        print(f"{TOOL}: FAIL CLOSED (nothing written): {exc}", file=sys.stderr)
        return 1
    c = doc["counts"]
    print(f"{TOOL}: wrote {args.out} run_date={doc['run_date']} "
          f"seed={doc['seed']} repeats={doc['repeats']} "
          f"countries={c['countries']} adm1_dossier={c['adm1_dossier']} "
          f"adm1_estimated={c['adm1_estimated']} pairings={c['pairings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
