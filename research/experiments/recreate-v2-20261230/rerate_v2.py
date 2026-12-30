#!/usr/bin/env python3
"""V2 adaptive rerate runner (spec-11 section 4) — deterministic, fail-closed.

Recreate-v2-20261230 TASK E deliverable 1. Stdlib + existing five-way
imports only (harness / global_adm1_iterative / single_rate_v4 /
nh_ri_comparison, reused verbatim) + focal_v2 gate semantics + the
v2_providers lane registry. Offline and $0 unless a transport is injected
or the default VP.call_lane route is used with a credential in the env;
tests inject fakes only.

Consumes a focal_v2.py atomic pairing file (one element per
(focal, partner, repeat) triple = one scheduled call, A/B slot preassigned
by a_is_focal — NEVER reshuffled) and runs the adaptive rerate wave:
one call per pairing, focal-only alpha updates (GA.alpha_for_update from
update 1), partner scores never updated, least-used-per-focal lane
assignment (GA.pick_model_balanced, model_rng = Random(seed + 99)),
Decimal-only cost accounting, session budget cap checked BEFORE each
call, unknown charge stops the wave immediately, no retries.

REGION-KEY SCHEME (one internal scheme, documented per tasking):
  country:{iso3}        country dossier, rendered with
                        H.render_country_dossier(iso, countries,
                        include_regimes=False). Used for country focals,
                        country partners, and the PARENT partner of
                        kind=admin1 pairings (mirror of
                        dossier_quality_rerate.py, which renders the
                        parent as a country dossier).
  adm1:{sid}            ADM1 division dossier, rendered with
                        H.render_admin1_dossier(sid, iso, admin1,
                        countries). Used for ADM1 focals (dossier and
                        estimated) and sibling partners.
  parent-anchor:{iso3}  parent-anchor dossier, rendered with
                        H.render_parent_anchor_dossier(iso, admin1,
                        countries) (identical ADM1 template). Used ONLY
                        for the partner of kind=admin1-parent-anchor
                        pairings.
The three prefixes are disjoint, so a country iso3, an ADM1 sid and a
parent pseudo-region can never collide as dictionary keys (tests prove
this). partner_id -> key mapping is unambiguous and fail-closed:
  kind=country:            partner_id must be a staged country key.
  kind=admin1:             partner is the parent iff partner_id ==
                           focal_iso3 (and is a staged country); partner
                           is a sibling iff partner_id is a staged ADM1
                           record of the same iso3. Exactly one must
                           hold; both (sid == parent iso3) or neither
                           fails closed.
  kind=admin1-parent-anchor: partner_id must equal focal_iso3 (staged
                           country); the focal (estimated record) is
                           rendered via render_admin1_dossier (the
                           renderer adds the DATA STATUS block) and the
                           parent partner via render_parent_anchor_
                           dossier — mirroring global_adm1_iterative's
                           parent-anchor arm. (Interpretation note: the
                           task phrase "parent-anchor focals via
                           render_parent_anchor_dossier" is read as
                           "parent-anchor pairings use
                           render_parent_anchor_dossier for the parent
                           side"; rendering the estimated focal with
                           render_parent_anchor_dossier(focal_iso3)
                           would make A and B identical parent text.)

INCLUDE_REGIMES=FALSE DEVIATION (documented per tasking): V2 staged
records have no blindDiversity, and harness.load_diversity reads the
FROZEN V1 diversity batches. Rendering country dossiers with
include_regimes=True would (a) leak V1 content into V2 prompts
(firewall) and (b) fail closed on missing diversity. Every country
dossier in this runner therefore uses include_regimes=False. V4.build(
"countries") internally calls render_country_dossier with the
include_regimes=True default to build cell user texts that this runner
DISCARDS (only the shared _system text is used); to keep the V1
diversity read out of the process entirely, the runner scope-forces
include_regimes=False for the duration of the V4.build calls (see
_v2_country_render_scope). No gate is weakened: find_identity_leaks,
assert_user_text_clean, the Addendum-A record gates and
VP.validate_result all run unchanged on every dossier and combined user
text. KNOWN LIMITATION (flagged for re-decision before scale): V2 has no
diversity paragraph yet, so LOCAL_REGIME_CLAUSE stays in the system text
while no dossier carries a SUBNATIONAL REGIMES block.

SYSTEM TEXT: built exactly like dossier_quality_rerate.py — V4.build
cells for both region sets must share ONE system text (fail closed
otherwise), then system = base_system + GA.DIRECTIVE. H.ANCHORS_PATH is
repointed at --anchors and V4.ANCHORS_PATH / V4.ANCHOR_IDS are recomputed
from the --anchors file (exactly 50 unique ### 0.xx-A..E headings,
fail closed otherwise) BEFORE any system build or parse, so no V1 anchor
text or V1 anchor-ID set is ever used. H.COUNTRIES_PATH / H.ADMIN1_PATH
are repointed at the CLI staged files before V4.build so no live V1 data
file is read. system + base_system sha256 are recorded in the manifest,
pair-history, aggregate and every attempt file.

GATES: every rendered dossier is gated with H.find_identity_leaks (a
flag, never a regex fix) + H.assert_user_text_clean; every combined user
text is gated the same way after stripping the four constant NHRI
instruction chrome blocks (COMBINED_INSTRUCTION / MID_INSTRUCTION /
QUESTION_TAIL / SUFFIX — constant prompt chrome that contains the
score-shaped string "0.00-1.00" and would trip LEAK_PATTERNS on every
call; the chrome carries no jurisdiction facts, and the dossier content
inside the combined text is gated both per-dossier and in the
chrome-stripped remainder, which also catches cross-dossier identity
leaks). ADM1-template renderer chrome (PARENT NATIONAL FRAMEWORK header,
DATA STATUS block) is stripped before gating exactly as
dossier_quality_rerate.py does. Any hit => that region is recorded in
excluded{region: [hits]} and every pairing touching it is dropped; the
focal becomes uncovered (never rated leaky). Exclusions are reported in
the dry-run plan, manifest and aggregate — never silently dropped.

LANES: --lanes comma list; default = the 5 verified registry lanes
(VP.verified_lanes(), excluded lane not included). UNKNOWN lane ids fail
closed at startup before anything is written. EXCLUDED lanes and
pi-subagent lanes pass startup validation but fail closed AT CALL TIME:
VP.spec_for_lane raises ProviderConfigError for excluded lanes and
VP.call_lane raises NotImplementedRoute for pi-subagent lanes (MCP-bridge
only, 06-seams Seam 6); both surface as a transport_failure entry for
that iteration — no provider call is made and NO fallback lane is ever
substituted. (Reading chosen to satisfy the task's test-11 contract:
"excluded lane / pi-subagent lane in execute => transport_failure
recorded, no fallback lane substituted"; the wave still exits 2 with the
affected focals uncovered.) Effort = lane.thinking_allowed[0]; max_tokens
= --max-tokens (default 16000, mirroring provider_models.call_v4).

BUDGET: --max-usd is REQUIRED (no default) and must be a finite positive
Decimal. Preregistration section 7 is still an unfilled placeholder, so
the runner takes the cap explicitly from the caller — the caller must
copy the approved caps from prereg section 7 once filled; no paid lane
can start by accident because the cap flag has no default. The cap is
checked BEFORE each call against THIS invocation's spend
(total - session_start >= cap => stop; uncovered = remaining). Because
the check is pre-call, spend can exceed the cap by at most one call.
Decimal accounting only. Resume starts a fresh session cap (mirror of
dossier_quality_rerate's fresh-cap resume).

PERSISTENCE (only under --outdir; the runner never writes to any input
path and fails closed if --outdir resolves to the repo data/ directory
or inside it):
  wave-manifest.json   written BEFORE the first call: inputs sha256 by
                       basename (countries/admin1/focal/anchors/taxonomy/
                       harness.py/rerate_v2.py/v2_providers.py — distinct
                       basenames required), plus sha256 of the other
                       imported five-way modules, run_id/run_date/seed/
                       repeats-from-focal/lane snapshot/max_tokens/
                       max_usd/system+base sha/pairings counts/excluded.
  attempt-iterNNNN.json / result-iterNNNN.json / content-iterNNNN.txt
                       per call (labels carry region keys only — no
                       identity names beyond the ids already present in
                       the focal file; raw response preserved verbatim).
  pair-history.json    rewritten after EVERY attempted call: running
                       scores, update_counts, model_usage, model_rng
                       state (GA._rng_state_to_json), total_usd,
                       iterations.
  writer.lock          exclusive-create single-writer lock; fail if held.
  aggregate.json       written at end of an execute run.
RESUME: if pair-history.json exists it must match run_id, seed, run_date,
repeats, the full inputs sha map, module shas, lanes, max_tokens and
system sha256 — any mismatch fails closed (nothing written). Completed
iteration indices (contiguous prefix required) are skipped; every
recorded iteration counts as attempted (one attempt per pairing, ever —
no retries, canonical rerate discipline). RNG state, scores, usage and
totals resume exactly, so a resumed wave behaves identically to a single
run.
DRY-RUN: builds everything (validation, system, renders, all gates,
schedule, simulated lane assignment), prints the schedule summary and
writes ONLY <outdir>/dryrun-plan.json (no pair-history, no attempt
files, no lock; safe to run concurrently with a live wave in the same
outdir because it never touches wave state). Exits 0 iff the plan built
and was written; the plan carries predicted_exit_code computed by the
same rule as execute (assuming every scheduled call returns ok).
EXIT CODES: 0 iff rerate_uncovered is empty AND stopped is null AND every
focal is fully_rerated (dry-run: 0 iff the plan is valid and written);
2 for everything else — completed-but-incomplete/stopped waves, argparse
usage errors, and fail-closed validation/refusal (nothing written).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import os
import random
import re
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.dont_write_bytecode = True   # keep the experiment directory clean

HERE = Path(__file__).resolve().parent
FIVE_WAY = HERE.parent / "country-calibration-audit" / "five-way"
for _p in (str(FIVE_WAY), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import focal_v2 as F2          # noqa: E402  (gate semantics reused, cited)
import harness as H            # noqa: E402  (five-way render/prompt library)
import global_adm1_iterative as GA   # noqa: E402
import single_rate_v4 as V4    # noqa: E402
import nh_ri_comparison as NHRI  # noqa: E402
import v2_providers as VP      # noqa: E402

ROOT = FIVE_WAY.parents[3]
TOOL = "rerate_v2.py"
DEFAULT_SEED = 20261230
DEFAULT_MAX_TOKENS = 16000
MODEL_RNG_OFFSET = 99
ANCHOR_HEADING_RE = re.compile(r"^### (0\.\d+-[A-E])$", re.M)
REQUIRED_ANCHOR_COUNT = 50

COUNTRY_PREFIX = "country:"
ADM1_PREFIX = "adm1:"
PARENT_ANCHOR_PREFIX = "parent-anchor:"

FOCAL_KINDS = ("country", "admin1", "admin1-parent-anchor")
KIND_TO_PAIRING_KIND = {"country": "country", "admin1": "admin1",
                        "admin1-parent-anchor": "parent-anchor"}

# Renderer chrome stripped before gating, mirroring
# dossier_quality_rerate.py's _CHROME exactly (the ADM1 template header
# and DATA STATUS block are constant renderer text, not dossier content).
GATE_CHROME_RAW = (
    "PARENT NATIONAL FRAMEWORK (shared context for every dossier \u2014 no score is given)",
    "### DATA STATUS\nThis division's assessment is a flagged estimate "
    "from national-level knowledge of its distinct legal system, not a "
    "dedicated research dossier. Rate what it supports; do not treat "
    "thin data as either safety or danger.",
)

# Constant NHRI instruction chrome stripped before gating a combined user
# text (see module docstring: the chrome contains "0.00-1.00", which
# trips LEAK_PATTERNS; it is constant prompt text with no jurisdiction
# facts). Fail closed if any block is missing (unexpected prompt shape).
NHRI_CHROME = (NHRI.COMBINED_INSTRUCTION, NHRI.MID_INSTRUCTION,
               NHRI.QUESTION_TAIL, NHRI.SUFFIX)


class RerateError(RuntimeError):
    """Any validation/refusal failure; the run fails closed."""


def require(condition, message):
    if not condition:
        raise RerateError(message)


def _nonempty_string(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def fmt_decimal(value: Decimal) -> str:
    return format(value, "f")



# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog=TOOL,
        description="V2 adaptive rerate runner (spec-11 section 4; "
                    "deterministic, fail-closed).")
    parser.add_argument("--countries", required=True,
                        help="path to the V2 staged countries record file")
    parser.add_argument("--admin1", required=True,
                        help="path to the V2 staged ADM1 record file")
    parser.add_argument("--focal", required=True,
                        help="path to the focal_v2 atomic pairing file")
    parser.add_argument("--anchors", required=True,
                        help="path to the V2 synthetic anchors file")
    parser.add_argument("--run-id", required=True, dest="run_id",
                        help="run identifier (harness RUN_ID_RE shape)")
    parser.add_argument("--run-date", required=True, dest="run_date",
                        help="explicit run date, exactly YYYYMMDD")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"RNG seed (default {DEFAULT_SEED})")
    parser.add_argument("--max-usd", required=True, dest="max_usd",
                        help="REQUIRED session budget cap in USD (finite "
                             "positive Decimal; no default — copy the "
                             "approved cap from preregistration section 7 "
                             "once filled)")
    parser.add_argument("--outdir", required=True,
                        help="output directory (never the repo data dir)")
    parser.add_argument("--lanes", default=None,
                        help="comma-separated lane ids (default: the 5 "
                             "verified registry lanes)")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                        dest="max_tokens",
                        help=f"per-call max_tokens (default "
                             f"{DEFAULT_MAX_TOKENS}, mirroring call_v4)")
    parser.add_argument("--dry-run", action="store_true", dest="dry_run",
                        help="build + gate + print the schedule; write only "
                             "dryrun-plan.json; make no calls")
    return parser.parse_args(argv)


def parse_max_usd(raw) -> Decimal:
    require(_nonempty_string(raw), "--max-usd must be a non-empty decimal string")
    try:
        value = Decimal(raw.strip())
    except InvalidOperation as exc:
        raise RerateError(f"--max-usd is not a decimal: {raw!r}") from exc
    require(value.is_finite(), f"--max-usd must be finite, got {raw!r}")
    require(value > 0, f"--max-usd must be positive, got {raw!r}")
    return value


def parse_lanes(raw):
    if raw is None:
        return [lane.lane_id for lane in VP.verified_lanes()]
    ids = [part.strip() for part in str(raw).split(",")]
    require(all(ids) and ids, "--lanes must be a non-empty comma list")
    require(len(set(ids)) == len(ids), f"--lanes contains duplicates: {ids}")
    for lane_id in ids:
        try:
            VP.get_lane(lane_id)
        except VP.ProviderConfigError as exc:
            raise RerateError(f"--lanes unknown lane id: {exc}") from exc
    return ids


def check_outdir_safe(outdir: Path):
    data_dir = (ROOT / "data").resolve()
    resolved = outdir.resolve()
    require(resolved != data_dir and data_dir not in resolved.parents,
            f"--outdir must not be the repo data directory or inside it: "
            f"{resolved}")


# --------------------------------------------------------------------------- #
# Input loading + validation (fail closed; first violation wins)
# --------------------------------------------------------------------------- #

def load_json(path, what):
    p = Path(path)
    require(p.is_file(), f"--{what} input is not a file: {path}")
    raw = p.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RerateError(f"--{what} input is not valid JSON: {path}: {exc}") from exc
    return doc, sha256_bytes(raw), p.name


def load_anchors(path):
    """Validate the V2 anchors file: exactly 50 unique ### 0.xx-A..E heads."""
    p = Path(path)
    require(p.is_file(), f"--anchors input is not a file: {path}")
    raw = p.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RerateError(f"--anchors input is not UTF-8: {path}: {exc}") from exc
    ids = ANCHOR_HEADING_RE.findall(text)
    require(len(ids) == REQUIRED_ANCHOR_COUNT,
            f"--anchors must parse to exactly {REQUIRED_ANCHOR_COUNT} "
            f"'### 0.xx-A..E' headings, found {len(ids)}: {path}")
    require(len(set(ids)) == len(ids),
            f"--anchors has duplicate heading ids: {path}")
    return tuple(ids), sha256_bytes(raw), p.name


def load_focal_file(path):
    """Validate the focal_v2 atomic shape (spec-11 section 3 Option B)."""
    doc, sha, basename = load_json(path, "focal")
    require(isinstance(doc, dict), "focal file must be a JSON object")
    pairings = doc.get("pairings")
    require(isinstance(pairings, list) and pairings,
            "focal file 'pairings' must be a non-empty list")
    counts = doc.get("counts")
    require(isinstance(counts, dict), "focal file missing 'counts' object")
    require(doc.get("_count_marker") == len(pairings) == counts.get("pairings"),
            "focal file count mismatch: counts.pairings == _count_marker == "
            "len(pairings) required (atomic Option B shape)")
    repeats = doc.get("repeats")
    require(isinstance(repeats, int) and not isinstance(repeats, bool)
            and repeats >= 1,
            f"focal file 'repeats' must be an int >= 1, got {repeats!r}")
    seen = set()
    for i, el in enumerate(pairings):
        require(isinstance(el, dict), f"focal pairings[{i}] is not a dict")
        fid, pid = el.get("focal_id"), el.get("partner_id")
        kind, pk = el.get("kind"), el.get("pairing_kind")
        require(_nonempty_string(fid), f"focal pairings[{i}] focal_id must be a non-empty string")
        require(_nonempty_string(pid), f"focal pairings[{i}] partner_id must be a non-empty string")
        require(pid != fid, f"focal pairings[{i}] self-pairing forbidden: {fid!r}")
        require(kind in FOCAL_KINDS, f"focal pairings[{i}] bad kind: {kind!r}")
        require(pk == KIND_TO_PAIRING_KIND[kind],
                f"focal pairings[{i}] pairing_kind {pk!r} does not match kind {kind!r}")
        require(isinstance(el.get("a_is_focal"), bool),
                f"focal pairings[{i}] a_is_focal must be a bool")
        rep = el.get("repeat")
        require(isinstance(rep, int) and not isinstance(rep, bool)
                and 1 <= rep <= repeats,
                f"focal pairings[{i}] repeat must be an int in 1..{repeats}, got {rep!r}")
        ssf = el.get("seed_score_focal")
        require(not isinstance(ssf, bool) and isinstance(ssf, (int, float))
                and math.isfinite(ssf) and 0.0 <= ssf <= 1.0,
                f"focal pairings[{i}] seed_score_focal must be finite in [0,1], got {ssf!r}")
        require(isinstance(el.get("estimated"), bool),
                f"focal pairings[{i}] estimated must be a bool")
        if kind != "country":
            require(_nonempty_string(el.get("focal_iso3")),
                    f"focal pairings[{i}] focal_iso3 must be a non-empty string for ADM1 kinds")
        key = (fid, kind, pid, rep)
        require(key not in seen,
                f"focal pairings[{i}] duplicate (focal_id, kind, partner_id, repeat): {key}")
        seen.add(key)
    return doc, pairings, repeats, sha, basename


def validate_staged(countries, admin1):
    """focal_v2 gate semantics on ALL staged records (ADM1 first, then
    countries — focal_v2's documented visit order). Returns score maps."""
    country_ids = set(countries)
    ascores, aiso3, aestimated = {}, {}, {}
    for sid in sorted(admin1):
        score, iso3, est = F2.validate_admin1_record(admin1[sid], sid, country_ids)
        ascores[sid], aiso3[sid], aestimated[sid] = score, iso3, est
    cscores = {}
    for cid in sorted(countries):
        cscores[cid] = F2.validate_common_fields(countries[cid], cid, "country")
    return cscores, ascores, aiso3, aestimated



# --------------------------------------------------------------------------- #
# Pairing resolution (region-key scheme; see module docstring)
# --------------------------------------------------------------------------- #

def resolve_schedule(pairings, countries, admin1, cscores, ascores, aiso3,
                     aestimated):
    focals = {}     # focal_key -> {kind, rec_id, iso3, seed}
    schedule = []
    for el in pairings:
        kind, fid, pid = el["kind"], el["focal_id"], el["partner_id"]
        if kind == "country":
            require(fid in countries,
                    f"country focal {fid!r} missing from staged countries")
            require(pid in countries,
                    f"country partner {pid!r} missing from staged countries")
            focal_key = COUNTRY_PREFIX + fid
            partner_key = COUNTRY_PREFIX + pid
            finfo = {"kind": kind, "rec_id": fid, "iso3": fid,
                     "seed": cscores[fid]}
        else:
            require(fid in admin1,
                    f"admin1 focal {fid!r} missing from staged admin1")
            iso = aiso3[fid]
            require(el.get("focal_iso3") == iso,
                    f"admin1 focal {fid!r} focal_iso3 {el.get('focal_iso3')!r} "
                    f"!= staged iso3 {iso!r}")
            require(iso in countries,
                    f"admin1 focal {fid!r} parent {iso!r} missing from staged countries")
            est = aestimated[fid]
            require(el.get("estimated") == est,
                    f"admin1 focal {fid!r} estimated flag mismatch with staged record")
            if kind == "admin1":
                require(not est, f"kind=admin1 focal {fid!r} must not be estimated")
            else:
                require(est, f"kind=admin1-parent-anchor focal {fid!r} must be estimated")
            focal_key = ADM1_PREFIX + fid
            finfo = {"kind": kind, "rec_id": fid, "iso3": iso,
                     "seed": ascores[fid]}
            if kind == "admin1-parent-anchor":
                require(pid == iso,
                        f"parent-anchor focal {fid!r} partner_id {pid!r} must equal "
                        f"the parent iso3 {iso!r}")
                require(pid in countries,
                        f"parent-anchor partner {pid!r} missing from staged countries")
                partner_key = PARENT_ANCHOR_PREFIX + iso
            else:
                parent_candidate = (pid == iso) and (pid in countries)
                sibling_candidate = (pid in admin1 and pid != fid
                                     and aiso3.get(pid) == iso)
                require(parent_candidate != sibling_candidate,
                        f"admin1 focal {fid!r} partner_id {pid!r} is "
                        f"{'ambiguous (both parent iso3 and sibling sid)' if parent_candidate and sibling_candidate else 'unresolvable (neither parent nor sibling)'}")
                partner_key = (COUNTRY_PREFIX + pid) if parent_candidate \
                    else (ADM1_PREFIX + pid)
        if focal_key in focals:
            require(focals[focal_key] == finfo,
                    f"conflicting definitions for focal {focal_key!r}")
        else:
            focals[focal_key] = finfo
        a_key = focal_key if el["a_is_focal"] else partner_key
        b_key = partner_key if el["a_is_focal"] else focal_key
        schedule.append({"focal_key": focal_key, "partner_key": partner_key,
                         "a_key": a_key, "b_key": b_key,
                         "a_is_focal": el["a_is_focal"], "kind": kind,
                         "pairing_kind": el["pairing_kind"],
                         "rec_id": finfo["rec_id"], "repeat": el["repeat"]})
    return focals, schedule


# --------------------------------------------------------------------------- #
# Harness configuration + system build
# --------------------------------------------------------------------------- #

def configure_harness(countries_path, admin1_path, anchors_path, anchor_ids):
    """Point every harness/V4 path at the CLI staged files BEFORE any
    system build or parse, so no live V1 data file is read."""
    H.COUNTRIES_PATH = Path(countries_path)
    H.ADMIN1_PATH = Path(admin1_path)
    H.ANCHORS_PATH = Path(anchors_path)
    V4.ANCHORS_PATH = Path(anchors_path)
    V4.ANCHOR_IDS = tuple(anchor_ids)


@contextlib.contextmanager
def _v2_country_render_scope():
    """Scoped include_regimes=False deviation (see module docstring).

    V4.build("countries") renders every country cell with
    render_country_dossier's include_regimes=True default, which reads the
    frozen V1 diversity batches via H.load_diversity. V2 staged records
    have no blindDiversity and V1 content must never enter V2. The cell
    user texts are discarded (only the shared _system text is used), so we
    scope-force include_regimes=False for the duration of the V4.build
    calls. No gate is weakened.
    """
    original = H.render_country_dossier

    def forced(iso3, countries, include_regimes=False):
        return original(iso3, countries, include_regimes=False)

    H.render_country_dossier = forced
    try:
        yield
    finally:
        H.render_country_dossier = original


def build_system():
    """V4.build cells + GA.DIRECTIVE, exactly as dossier_quality_rerate.

    Returns (system, base_system, cell_counts). Fail closed unless every
    produced cell shares ONE system text.
    """
    systems_by_key, cell_counts = {}, {}
    with _v2_country_render_scope():
        for key in ("countries", "admin1"):
            cells = V4.build(key)
            cell_counts[key] = len(cells)
            systems_by_key[key] = {c["_system"] for c in cells}
    all_systems = set()
    for syst in systems_by_key.values():
        all_systems |= syst
    require(all_systems,
            "V4.build produced no cells; cannot derive the shared v4 system text")
    require(len(all_systems) == 1,
            "v4 system text differs between cells")
    for key, syst in systems_by_key.items():
        if syst:
            require(syst == all_systems,
                    f"v4 system text differs for {key} cells")
    base_system = next(iter(all_systems))
    return base_system + GA.DIRECTIVE, base_system, cell_counts



# --------------------------------------------------------------------------- #
# Dossier rendering + gates
# --------------------------------------------------------------------------- #

def region_meta(key, countries, admin1):
    """(rec_name, parent_name, iso3, sibling_names) for leak gating."""
    if key.startswith(COUNTRY_PREFIX):
        iso = key[len(COUNTRY_PREFIX):]
        name = str(countries[iso].get("name") or "")
        return name, name, iso, []
    if key.startswith(PARENT_ANCHOR_PREFIX):
        iso = key[len(PARENT_ANCHOR_PREFIX):]
        name = str(countries[iso].get("name") or "")
        sibs = [str(r.get("name") or "") for r in admin1.values()
                if isinstance(r, dict) and r.get("iso3") == iso
                and str(r.get("name") or "")]
        return name, name, iso, sibs
    require(key.startswith(ADM1_PREFIX), f"unknown region key {key!r}")
    sid = key[len(ADM1_PREFIX):]
    rec = admin1[sid]
    iso = str(rec.get("iso3"))
    name = str(rec.get("name") or "")
    parent_name = str(countries[iso].get("name") or "")
    sibs = [str(r.get("name") or "") for r in admin1.values()
            if isinstance(r, dict) and r.get("iso3") == iso
            and str(r.get("name") or "")]
    return name, parent_name, iso, sibs


def render_region(key, countries, admin1):
    if key.startswith(COUNTRY_PREFIX):
        iso = key[len(COUNTRY_PREFIX):]
        return H.render_country_dossier(iso, countries, include_regimes=False)
    if key.startswith(PARENT_ANCHOR_PREFIX):
        iso = key[len(PARENT_ANCHOR_PREFIX):]
        return H.render_parent_anchor_dossier(iso, admin1, countries)
    sid = key[len(ADM1_PREFIX):]
    iso = str(admin1[sid].get("iso3"))
    return H.render_admin1_dossier(sid, iso, admin1, countries)


def gate_dossier(key, text, meta):
    """Returns a list of hits (empty when clean). Leaks are flagged, never
    regex-fixed (find_identity_leaks is a flag per the harness docstring)."""
    stripped = text
    for chrome in GATE_CHROME_RAW:
        stripped = stripped.replace(chrome, "")
    rec_name, parent_name, iso3, sibs = meta
    hits = H.find_identity_leaks(stripped, rec_name, parent_name, iso3, sibs)
    if hits:
        return list(hits)
    try:
        H.assert_user_text_clean(stripped, f"dossier:{key}")
    except H.HarnessError as exc:
        return [f"user_text_not_clean: {exc}"]
    return []


def strip_combined_chrome(text):
    remainder = text
    for chrome in NHRI_CHROME:
        require(chrome in remainder,
                "combined user text is missing an expected NHRI chrome block "
                "(prompt shape changed?)")
        remainder = remainder.replace(chrome, "", 1)
    return remainder


def gate_combined(remainder, a_key, b_key, meta):
    """Gate a combined user text (chrome already stripped). Returns
    {region_key: [hits]}; identity hits are attributed to the region whose
    terms matched (cross-dossier leaks), a user-text-clean failure to both."""
    hits = {}
    for key in (a_key, b_key):
        rec_name, parent_name, iso3, sibs = meta[key]
        found = H.find_identity_leaks(remainder, rec_name, parent_name,
                                      iso3, sibs)
        if found:
            hits.setdefault(key, []).extend(found)
    try:
        H.assert_user_text_clean(remainder, f"combined:{a_key}|{b_key}")
    except H.HarnessError as exc:
        for key in (a_key, b_key):
            hits.setdefault(key, []).append(f"combined_user_text_not_clean: {exc}")
    return hits


def preflight(raw_schedule, countries, admin1):
    """Render + gate every dossier and every candidate combined user text.

    Returns (final_schedule, excluded, combined_cache, dossiers). Any gate
    hit excludes the region globally (mirror of dossier_quality_rerate's
    gap_leak skip-and-record); pairings touching an excluded region are
    dropped and the focal becomes uncovered.
    """
    needed = set()
    for e in raw_schedule:
        needed.add(e["focal_key"])
        needed.add(e["partner_key"])
    dossiers, meta = {}, {}
    for key in sorted(needed):
        meta[key] = region_meta(key, countries, admin1)
        dossiers[key] = render_region(key, countries, admin1)
    excluded = {}
    for key in sorted(needed):
        hits = gate_dossier(key, dossiers[key], meta[key])
        if hits:
            excluded[key] = hits
    combined_cache = {}
    combined_hits = {}
    for e in raw_schedule:
        if e["focal_key"] in excluded or e["partner_key"] in excluded:
            continue
        ck = (e["a_key"], e["b_key"])
        if ck in combined_cache:
            continue
        text = GA.combined_user(dossiers, e["a_key"], e["b_key"])
        remainder = strip_combined_chrome(text)
        hits = gate_combined(remainder, e["a_key"], e["b_key"], meta)
        combined_cache[ck] = text
        for k, h in hits.items():
            combined_hits.setdefault(k, []).extend(h)
    for k, h in combined_hits.items():
        excluded.setdefault(k, []).extend(h)
    final = [e for e in raw_schedule
             if e["focal_key"] not in excluded and e["partner_key"] not in excluded]
    for i, e in enumerate(final, start=1):
        e["iteration"] = i
    for e in final:
        require((e["a_key"], e["b_key"]) in combined_cache,
                f"internal error: no gated combined text for iteration {e['iteration']}")
    return final, excluded, combined_cache, dossiers



# --------------------------------------------------------------------------- #
# Persistence helpers
# --------------------------------------------------------------------------- #

def acquire_writer_lock(outdir: Path) -> Path:
    lock = outdir / "writer.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError as exc:
        raise RerateError(
            f"writer.lock is held in {outdir}; single-writer rule") from exc
    with os.fdopen(fd, "w") as handle:
        handle.write(f"{TOOL} pid={os.getpid()}\n")
    return lock


def release_writer_lock(lock: Path):
    try:
        lock.unlink()
    except FileNotFoundError:
        pass


def lane_snapshot(lane_ids):
    snap = []
    for lane_id in lane_ids:
        lane = VP.get_lane(lane_id)
        snap.append({"lane_id": lane.lane_id, "model": lane.model,
                     "provider_route": lane.provider_route,
                     "effort": lane.thinking_allowed[0] if lane.thinking_allowed else None,
                     "status": lane.status})
    return snap


# --------------------------------------------------------------------------- #
# One call
# --------------------------------------------------------------------------- #

def do_one(ctx, outdir, entry, lane_id, user_text, call):
    """One attempt for one pairing. Never retries. Returns a result dict."""
    iteration = entry["iteration"]
    suffix = f"iter{iteration:04d}"
    attempt_path = outdir / f"attempt-{suffix}.json"
    result_path = outdir / f"result-{suffix}.json"
    content_path = outdir / f"content-{suffix}.txt"
    labels = {"A": entry["a_key"], "B": entry["b_key"]}
    lane = VP.get_lane(lane_id)
    effort = lane.thinking_allowed[0] if lane.thinking_allowed else None
    base = {"iteration": iteration, "lane_id": lane_id, "model": lane.model,
            "effort": effort, "max_tokens": ctx["max_tokens"], "attempts": 1,
            "labels": labels, "A_region": entry["a_key"],
            "B_region": entry["b_key"]}

    try:
        spec = VP.spec_for_lane(lane_id, effort, ctx["max_tokens"],
                                ctx["system"], user_text)
    except VP.ProviderConfigError as exc:
        # excluded lane / unverified effort: fail closed for this call,
        # recorded honestly, NO fallback lane substituted.
        H.write_json(result_path, dict(base, status="transport_failure",
                                       reason=f"spec_rejected: {exc}"))
        return {"status": "transport_failure", "cost": None}
    try:
        res = call(spec, lane_id)
    except VP.ProviderConfigError as exc:
        # pi-subagent NotImplementedRoute, missing credential, excluded lane
        H.write_json(result_path, dict(base, status="transport_failure",
                                       reason=f"{type(exc).__name__}: {exc}"))
        return {"status": "transport_failure", "cost": None}
    except Exception as exc:  # transport/provider failure: preserve, no retry
        H.write_json(result_path, dict(base, status="transport_failure",
                                       reason=f"{type(exc).__name__}: {exc}"))
        return {"status": "transport_failure", "cost": None}

    usage = {"input_tokens": res.input_tokens,
             "output_tokens": res.output_tokens,
             "reasoning_tokens": res.reasoning_tokens,
             "status": res.status, "finish_reason": res.finish_reason}
    H.write_json(attempt_path, dict(
        base, system_sha256=ctx["system_sha256"],
        combined_user_sha256=H.sha256_text(user_text), usage=usage,
        cost_usd=(fmt_decimal(res.cost_usd)
                  if isinstance(res.cost_usd, Decimal) else None),
        raw_response=res.raw_content if isinstance(res.raw_content, str) else None))

    try:
        VP.validate_result(res)
    except VP.ResultValidationError as exc:
        # Unknown/implausible charge: book NOTHING, update NOTHING, stop the
        # wave immediately (unknown-charge honesty).
        status = ("stopped_unknown_charge" if "unknown charge" in str(exc)
                  else "stopped_invalid_result")
        H.write_json(result_path, dict(base, status=status, reason=str(exc),
                                       usage=usage))
        return {"status": status, "cost": None, "stop": True}

    cost = res.cost_usd  # validated Decimal
    content_path.write_text(res.raw_content, encoding="utf-8")
    try:
        parsed = NHRI.parse_combined(res.raw_content)
    except Exception as exc:  # parse failure: cost still booked, no update
        H.write_json(result_path, dict(
            base, status="rejected", cost_usd=fmt_decimal(cost), usage=usage,
            parse_error=f"{type(exc).__name__}: {exc}"))
        return {"status": "rejected", "cost": cost}

    H.write_json(result_path, dict(
        base, status="ok", cost_usd=fmt_decimal(cost), usage=usage,
        A_rating=parsed["A"]["rating"], B_rating=parsed["B"]["rating"],
        difference_B_minus_A=parsed["difference_ri_minus_nh"], parsed=parsed))
    return {"status": "ok", "cost": cost,
            "A_rating": parsed["A"]["rating"],
            "B_rating": parsed["B"]["rating"]}


# --------------------------------------------------------------------------- #
# Wave state
# --------------------------------------------------------------------------- #

class WaveState:
    def __init__(self, focals, lane_ids, seed):
        self.scores = {k: f["seed"] for k, f in focals.items()}
        self.update_counts = {k: 0 for k in focals}
        self.model_usage = {k: Counter() for k in focals}
        self.model_rng = random.Random(seed + MODEL_RNG_OFFSET)
        self.total = Decimal("0")
        self.iterations = []
        self.per_focal_cost = {k: Decimal("0") for k in focals}

    def to_history(self, ctx):
        return {
            "tool": TOOL, "run_id": ctx["run_id"], "run_date": ctx["run_date"],
            "seed": ctx["seed"], "repeats": ctx["repeats"],
            "inputs": ctx["inputs"], "module_shas": ctx["module_shas"],
            "lanes": ctx["lane_ids"], "max_tokens": ctx["max_tokens"],
            "max_usd": fmt_decimal(ctx["max_usd"]),
            "system_sha256": ctx["system_sha256"],
            "base_system_sha256": ctx["base_system_sha256"],
            "running_scores": self.scores,
            "update_counts": self.update_counts,
            "model_usage": {k: dict(c) for k, c in self.model_usage.items()},
            "model_rng_state": GA._rng_state_to_json(self.model_rng),
            "total_usd": fmt_decimal(self.total),
            "iterations": self.iterations,
        }

    def restore(self, hist, ctx):
        require(hist.get("run_id") == ctx["run_id"]
                and hist.get("seed") == ctx["seed"]
                and hist.get("run_date") == ctx["run_date"]
                and hist.get("repeats") == ctx["repeats"]
                and hist.get("inputs") == ctx["inputs"]
                and hist.get("module_shas") == ctx["module_shas"]
                and hist.get("lanes") == ctx["lane_ids"]
                and hist.get("max_tokens") == ctx["max_tokens"]
                and hist.get("system_sha256") == ctx["system_sha256"],
                "existing pair-history.json does not match this "
                "run_id/seed/inputs/lanes/system; refusing to resume")
        self.scores = {k: float(v) for k, v in hist["running_scores"].items()}
        self.update_counts = {k: int(v) for k, v in hist["update_counts"].items()}
        self.model_usage = {k: Counter(v) for k, v in hist["model_usage"].items()}
        for k in ctx["focal_keys"]:
            self.scores.setdefault(k, ctx["focals"][k]["seed"])
            self.update_counts.setdefault(k, 0)
            self.model_usage.setdefault(k, Counter())
            self.per_focal_cost.setdefault(k, Decimal("0"))
        self.model_rng = GA._rng_state_from_json(hist["model_rng_state"])
        self.total = Decimal(hist.get("total_usd", "0"))
        self.iterations = list(hist["iterations"])
        completed = sorted(e["iteration"] for e in self.iterations)
        require(completed == list(range(1, len(completed) + 1)),
                "pair-history iterations are not a contiguous prefix; refusing to resume")
        require(len(self.iterations) <= len(ctx["schedule"]),
                "pair-history has more iterations than the schedule; refusing to resume")



# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #

def run(args, transport=None) -> int:
    # ---- 1. CLI validation (fail closed, first violation wins) ----
    run_date = F2.validate_run_date(args.run_date)
    require(H.RUN_ID_RE.fullmatch(args.run_id or ""),
            f"--run-id must match {H.RUN_ID_RE.pattern}, got {args.run_id!r}")
    seed = args.seed
    require(isinstance(seed, int) and not isinstance(seed, bool),
            f"--seed must be an int, got {seed!r}")
    max_tokens = args.max_tokens
    require(isinstance(max_tokens, int) and not isinstance(max_tokens, bool)
            and max_tokens > 0,
            f"--max-tokens must be a positive int, got {max_tokens!r}")
    max_usd = parse_max_usd(args.max_usd)
    lane_ids = parse_lanes(args.lanes)
    outdir = Path(args.outdir)
    check_outdir_safe(outdir)

    # ---- 2. read + sha every input ----
    countries, c_sha, c_base = F2.load_records(args.countries, "countries")
    admin1, a_sha, a_base = F2.load_records(args.admin1, "admin1")
    focal_doc, pairings, repeats, f_sha, f_base = load_focal_file(args.focal)
    anchor_ids, an_sha, an_base = load_anchors(args.anchors)
    taxonomy_path = Path(H.TAXONOMY_PATH)
    require(taxonomy_path.is_file(), f"taxonomy missing: {taxonomy_path}")
    module_paths = [Path(H.__file__), Path(GA.__file__), Path(V4.__file__),
                    Path(NHRI.__file__), Path(__file__), Path(VP.__file__)]
    module_shas = {p.name: sha256_file(p) for p in module_paths}
    require(len(module_shas) == len(module_paths),
            "imported module basenames must be distinct")
    inputs = {c_base: c_sha, a_base: a_sha, f_base: f_sha, an_base: an_sha,
              taxonomy_path.name: sha256_file(taxonomy_path)}
    for name, sha in module_shas.items():
        require(name not in inputs, f"input basename collision: {name!r}")
        inputs[name] = sha

    # ---- 3. staged record gates (focal_v2 semantics) ----
    cscores, ascores, aiso3, aestimated = validate_staged(countries, admin1)

    # ---- 4. focal file -> schedule (region-key scheme) ----
    focals, raw_schedule = resolve_schedule(
        pairings, countries, admin1, cscores, ascores, aiso3, aestimated)
    n_pairs_expected = Counter(e["focal_key"] for e in raw_schedule)

    # ---- 5. harness repoint + shared system text ----
    configure_harness(args.countries, args.admin1, args.anchors, anchor_ids)
    system, base_system, cell_counts = build_system()
    system_sha = H.sha256_text(system)
    base_sha = H.sha256_text(base_system)

    # ---- 6. preflight: render + gate everything ----
    final_schedule, excluded, combined_cache, _dossiers = preflight(
        raw_schedule, countries, admin1)

    ctx = {"run_id": args.run_id, "run_date": run_date, "seed": seed,
           "repeats": repeats, "inputs": inputs, "module_shas": module_shas,
           "lane_ids": lane_ids, "max_tokens": max_tokens, "max_usd": max_usd,
           "system": system, "system_sha256": system_sha,
           "base_system_sha256": base_sha, "focals": focals,
           "focal_keys": list(focals), "schedule": final_schedule,
           "cell_counts": cell_counts, "anchor_ids": list(anchor_ids)}

    # ---- 7. dry-run ----
    if args.dry_run:
        return dry_run(ctx, outdir, raw_schedule, excluded, n_pairs_expected)

    # ---- 8. execute ----
    return execute(ctx, outdir, raw_schedule, excluded, n_pairs_expected,
                   combined_cache, transport)


def predicted_uncovered(ctx, raw_schedule, excluded, n_pairs_expected):
    """Focals that cannot be fully rerated even if every scheduled call
    returns ok (used for the dry-run predicted_exit_code)."""
    uncovered = []
    for focal_key in ctx["focals"]:
        if n_pairs_expected.get(focal_key, 0) == 0:
            uncovered.append(focal_key)
        elif focal_key in excluded:
            uncovered.append(focal_key)
        elif any(e["focal_key"] == focal_key and e["partner_key"] in excluded
                 for e in raw_schedule):
            uncovered.append(focal_key)
    return uncovered


def dry_run(ctx, outdir, raw_schedule, excluded, n_pairs_expected) -> int:
    # Simulate the lane assignment sequence (no calls, fresh RNG/usage).
    state = WaveState(ctx["focals"], ctx["lane_ids"], ctx["seed"])
    assignment = []
    for e in ctx["schedule"]:
        lane_id = GA.pick_model_balanced(state.model_rng, e["focal_key"],
                                         state.model_usage, ctx["lane_ids"])
        for k in (e["a_key"], e["b_key"]):
            if k in state.model_usage:
                state.model_usage[k][lane_id] += 1
        assignment.append({"iteration": e["iteration"],
                           "focal_key": e["focal_key"], "lane_id": lane_id})
    predicted = predicted_uncovered(ctx, raw_schedule, excluded, n_pairs_expected)
    plan = {
        "tool": TOOL, "dry_run": True, "run_id": ctx["run_id"],
        "run_date": ctx["run_date"], "seed": ctx["seed"],
        "repeats": ctx["repeats"], "max_tokens": ctx["max_tokens"],
        "max_usd": fmt_decimal(ctx["max_usd"]),
        "lanes": lane_snapshot(ctx["lane_ids"]),
        "inputs": ctx["inputs"], "module_shas": ctx["module_shas"],
        "anchor_ids": ctx["anchor_ids"],
        "system_sha256": ctx["system_sha256"],
        "base_system_sha256": ctx["base_system_sha256"],
        "v4_cell_counts": ctx["cell_counts"],
        "n_focals": len(ctx["focals"]),
        "n_pairings_total": len(raw_schedule),
        "n_pairings_scheduled": len(ctx["schedule"]),
        "expected_calls": len(ctx["schedule"]),
        "excluded": excluded,
        "predicted_uncovered": predicted,
        "predicted_exit_code": 2 if predicted else 0,
        "model_assignment": assignment,
    }
    outdir.mkdir(parents=True, exist_ok=True)
    H.write_json(outdir / "dryrun-plan.json", plan)
    print(f"{TOOL}: dry-run plan written to {outdir / 'dryrun-plan.json'}\n"
          f"  run_id={ctx['run_id']} seed={ctx['seed']} focals={plan['n_focals']} "
          f"pairings_total={plan['n_pairings_total']} "
          f"scheduled={plan['n_pairings_scheduled']} "
          f"expected_calls={plan['expected_calls']}\n"
          f"  system_sha256={ctx['system_sha256']}\n"
          f"  base_system_sha256={ctx['base_system_sha256']}\n"
          f"  excluded={json.dumps(excluded)}\n"
          f"  predicted_uncovered={predicted} "
          f"predicted_exit_code={plan['predicted_exit_code']}",
          flush=True)
    return 0


# --------------------------------------------------------------------------- #
# Execute
# --------------------------------------------------------------------------- #

def execute(ctx, outdir, raw_schedule, excluded, n_pairs_expected,
            combined_cache, transport) -> int:
    outdir.mkdir(parents=True, exist_ok=True)
    hist_path = outdir / "pair-history.json"
    state = WaveState(ctx["focals"], ctx["lane_ids"], ctx["seed"])
    resumed = False
    if hist_path.exists():
        try:
            hist = json.loads(hist_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise RerateError(f"corrupt pair-history.json: {exc}") from exc
        state.restore(hist, ctx)   # fail closed on any mismatch
        resumed = True
        print(f"{TOOL}: resuming {outdir} — {len(state.iterations)} completed "
              f"iterations kept", flush=True)

    lock = acquire_writer_lock(outdir)
    try:
        manifest = {
            "tool": TOOL, "run_id": ctx["run_id"], "run_date": ctx["run_date"],
            "seed": ctx["seed"], "repeats": ctx["repeats"],
            "max_tokens": ctx["max_tokens"],
            "max_usd": fmt_decimal(ctx["max_usd"]),
            "lanes": lane_snapshot(ctx["lane_ids"]),
            "inputs": ctx["inputs"], "module_shas": ctx["module_shas"],
            "anchor_ids": ctx["anchor_ids"],
            "system_sha256": ctx["system_sha256"],
            "base_system_sha256": ctx["base_system_sha256"],
            "v4_cell_counts": ctx["cell_counts"],
            "n_focals": len(ctx["focals"]),
            "n_pairings_total": len(raw_schedule),
            "n_pairings_scheduled": len(ctx["schedule"]),
            "excluded": excluded,
            "resumed": resumed,
            "written_before_first_call": True,
        }
        H.write_json(outdir / "wave-manifest.json", manifest)

        call = transport if transport is not None else VP.call_lane
        completed = {e["iteration"] for e in state.iterations}
        session_start = state.total   # fresh session cap on resume
        stopped = None
        stopped_code = None
        for entry in ctx["schedule"]:
            iteration = entry["iteration"]
            if iteration in completed:
                continue
            spent = state.total - session_start
            if spent >= ctx["max_usd"]:
                stopped_code = "budget_cap"
                stopped = (f"budget_cap: session spend {fmt_decimal(spent)} >= "
                           f"cap {fmt_decimal(ctx['max_usd'])} before iteration "
                           f"{iteration}; remaining pairings uncovered")
                print(f"{TOOL}: {stopped}", flush=True)
                break
            focal_key = entry["focal_key"]
            lane_id = GA.pick_model_balanced(state.model_rng, focal_key,
                                             state.model_usage, ctx["lane_ids"])
            for k in (entry["a_key"], entry["b_key"]):
                if k in state.model_usage:
                    state.model_usage[k][lane_id] += 1
            user_text = combined_cache[(entry["a_key"], entry["b_key"])]
            result = do_one(ctx, outdir, entry, lane_id, user_text, call)

            record = {"iteration": iteration, "focal_key": focal_key,
                      "partner_key": entry["partner_key"],
                      "a_region": entry["a_key"], "b_region": entry["b_key"],
                      "a_is_focal": entry["a_is_focal"], "kind": entry["kind"],
                      "repeat": entry["repeat"], "lane_id": lane_id,
                      "model": VP.get_lane(lane_id).model,
                      "status": result["status"],
                      "combined_user_sha256": H.sha256_text(user_text)}
            if result.get("cost") is not None:
                record["cost_usd"] = fmt_decimal(result["cost"])
                state.total += result["cost"]
                state.per_focal_cost[focal_key] += result["cost"]
            if result["status"] == "ok":
                rating = (result["A_rating"] if entry["a_is_focal"]
                          else result["B_rating"])
                record["A_rating"] = result["A_rating"]
                record["B_rating"] = result["B_rating"]
                state.update_counts[focal_key] += 1
                alpha = GA.alpha_for_update(state.update_counts[focal_key])
                old = state.scores[focal_key]
                new = (1 - alpha) * old + alpha * rating
                state.scores[focal_key] = new
                record["update"] = {
                    "region": focal_key,
                    "update_number": state.update_counts[focal_key],
                    "alpha": alpha, "rating": rating,
                    "old_score": old, "new_score": new}
            state.iterations.append(record)
            H.write_json(hist_path, state.to_history(ctx))
            if result.get("stop"):
                stopped_code = result["status"]
                stopped = (f"{result['status']}: wave stopped immediately at "
                           f"iteration {iteration} (unknown/implausible charge; "
                           f"nothing booked, no update)")
                print(f"{TOOL}: {stopped}", flush=True)
                break

        aggregate = build_aggregate(ctx, state, raw_schedule, excluded,
                                    n_pairs_expected, stopped, stopped_code,
                                    resumed)
        H.write_json(outdir / "aggregate.json", aggregate)
        n_ok = sum(1 for e in state.iterations if e["status"] == "ok")
        print(f"{TOOL}: DONE run_id={ctx['run_id']} iterations={len(state.iterations)} "
              f"ok={n_ok} total_usd={fmt_decimal(state.total)} "
              f"stopped={stopped_code} uncovered={len(aggregate['rerate_uncovered'])}",
              flush=True)
        if (aggregate["rerate_uncovered"] or stopped is not None
                or any(not u["fully_rerated"] for u in aggregate["per_unit"].values())):
            return 2
        return 0
    finally:
        release_writer_lock(lock)


def build_aggregate(ctx, state, raw_schedule, excluded, n_pairs_expected,
                    stopped, stopped_code, resumed):
    per_unit = {}
    uncovered = []
    for focal_key, finfo in ctx["focals"].items():
        entries = [e for e in state.iterations if e["focal_key"] == focal_key]
        n_completed = len(entries)
        n_ok = sum(1 for e in entries if e["status"] == "ok")
        expected = n_pairs_expected.get(focal_key, 0)
        fully = (n_ok == expected)
        per_unit[focal_key] = {
            "kind": finfo["kind"], "rec_id": finfo["rec_id"],
            "seed": finfo["seed"], "final": state.scores[focal_key],
            "n_pairs_expected": expected, "n_pairs_ok": n_ok,
            "n_completed": n_completed, "fully_rerated": fully,
            "cost_usd": fmt_decimal(state.per_focal_cost.get(focal_key, Decimal("0"))),
        }
        if not fully:
            reasons = []
            if focal_key in excluded:
                reasons.append("excluded")
            if any(e["focal_key"] == focal_key and e["partner_key"] in excluded
                   for e in raw_schedule):
                reasons.append("partner_excluded")
            if stopped is not None and n_completed < expected:
                reasons.append(f"stopped:{stopped_code}")
            if n_completed < expected and not reasons:
                reasons.append("not_attempted")
            if n_ok < n_completed:
                reasons.append("calls_not_ok")
            if not reasons:
                reasons.append("incomplete")
            uncovered.append({"focal_key": focal_key, "kind": finfo["kind"],
                              "rec_id": finfo["rec_id"], "reason": reasons[0],
                              "reasons": reasons,
                              "n_pairs_expected": expected,
                              "n_pairs_ok": n_ok,
                              "n_completed": n_completed})
    return {
        "tool": TOOL, "run_id": ctx["run_id"], "run_date": ctx["run_date"],
        "seed": ctx["seed"], "repeats": ctx["repeats"],
        "resumed": resumed,
        "stopped": stopped, "stopped_code": stopped_code,
        "total_usd": fmt_decimal(state.total),
        "system_sha256": ctx["system_sha256"],
        "base_system_sha256": ctx["base_system_sha256"],
        "inputs": ctx["inputs"],
        "per_unit": per_unit,
        "rerate_uncovered": uncovered,
        "excluded": excluded,
        "iterations": state.iterations,
    }


def main(argv=None, transport=None) -> int:
    args = parse_args(argv)
    try:
        return run(args, transport=transport)
    except (RerateError, F2.FocalError, H.HarnessError,
            VP.ProviderConfigError, OSError, ValueError) as exc:
        print(f"{TOOL}: FAIL CLOSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
