#!/usr/bin/env python3
"""rater_v3 inputs, prompts, reply schemas and strict reply validation.

Staged records are reduced to a field whitelist on load, so no earlier (V1)
score can reach a prompt, a partner choice or a score update.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rater_v3_sanitize as Z     # noqa: E402
import rater_v3_transports as T    # noqa: E402
import rerate_v2 as R              # noqa: E402

H, V4 = R.H, R.V4

# Only these fields of a staged record are ever loaded. Anything else,
# including every V1 score field, is dropped before rendering.
COUNTRY_FIELDS = ("iso3", "name", "blindSummary", "blindSourceSummaries", "sources")
ADM1_FIELDS = COUNTRY_FIELDS + ("blindTangential", "blindLocalsOnly",
                                "blindOutOfScope", "estimated")
# The staged fields the harness renders. Value statements are checked on these
# raw strings too: rendering strips decimals, which would hide a stated score.
RENDERED_FIELDS = ("blindSummary", "blindSourceSummaries", "blindTangential",
                   "blindLocalsOnly", "blindOutOfScope")
ANCHORS_PATH = HERE / "anchors" / "synthetic_anchors_v2.md"

FACTORS = V4.FACTOR_KEYS
STATUSES = ("documented", "not_documented", "uncertain")
RELATIONS = ("riskier", "similar", "safer")
WHY_WORD_LIMIT = 150  # format bound; the prompt asks for 60

PAIR_INTRO = """\
The two jurisdictions are anonymised: their identities are withheld. Do NOT
attempt to identify them, and do not substitute guessed real-world identity,
prior scores, or outside knowledge for the facts and operative rules in the
dossiers below. Rate only the evidence provided here.

Rate TWO jurisdictions, A and B, in one reply. Rate each under the rubric from
its own dossier and its own combined operative regime, using the other as a
calibration reference to check that your readings and anchor comparisons are
consistent across both. Do not copy one rating to the other, do not average
them, and do not let one dossier's evidence substitute for the other's.

### DOSSIER A
"""
PAIR_MID = "\n\n### DOSSIER B\n"
PAIR_QUESTION = """\


## Question

Rate the safety for a transgender visitor — including an adult travelling alone
and an adult travelling with a minor, as applicable — strictly according to the
rubric and each documented jurisdiction profile and its combined operative
regime, separately for dossier A and for dossier B. Each rating is on the
rubric's 0.00-1.00 scale, higher is safer.
"""

SINGLE_FORMAT = """\
## Output format

This format replaces any longer format implied above. Consider every factor of
the worksheet (exposure, protection, interaction) before rating, but do not write
the worksheet out. Reply with only one JSON object, no prose and no code fence:
{"factors": {"entry_documents": S, "investigation_detention_custody": S, "federal_state_facilities": S, "care_services": S, "threat_framing_law_enforcement": S, "minors_guardians": S, "street_violence_police_response": S, "remedies_unknowns": S},
 "anchor_low": {"anchor_id": "<an anchor of target 0.25 or lower>", "case_is": R},
 "anchor_near": {"anchor_id": "<the closest anchor>", "case_is": R},
 "anchor_high": {"anchor_id": "<an anchor of target 0.75 or higher>", "case_is": R},
 "why": "<at most 60 words: the decisive documented exposures, protections and interactions>",
 "rating": <number 0.00-1.00, higher is safer>}
S is "documented", "not_documented" or "uncertain". R is "riskier", "similar" or
"safer" (the dossier compared with that anchor). Anchor ids look like 0.35-B."""

PAIR_FORMAT_NOTE = """\


When the user message holds TWO dossiers (A and B), reply instead with exactly:
{"anchor_near_a": "<closest anchor id for A>", "anchor_near_b": "<closest anchor id for B>",
 "why": "<at most 60 words: the decisive differences>",
 "rating_a": <number 0.00-1.00>, "rating_b": <number 0.00-1.00>}"""


class RaterError(RuntimeError):
    pass


def write_json(path: Path, document) -> None:
    H.atomic_write(path, (json.dumps(document, indent=1, ensure_ascii=False)
                          + "\n").encode("utf-8"))


def load_staged(staged_dir: Path) -> tuple[dict, dict]:
    """(countries, admin1) reduced to the field whitelist."""
    loaded = []
    for name, fields in (("staged-countries.json", COUNTRY_FIELDS),
                         ("staged-admin1.json", ADM1_FIELDS)):
        records = json.loads((staged_dir / name).read_text(encoding="utf-8"))
        loaded.append({key: {f: rec[f] for f in fields if f in rec}
                       for key, rec in sorted(records.items())})
    return loaded[0], loaded[1]


def region_keys(countries: dict, admin1: dict) -> list[str]:
    return ([R.COUNTRY_PREFIX + k for k in sorted(countries)]
            + [R.ADM1_PREFIX + k for k in sorted(admin1)])


def _fail_on(where: str, found: list[str], problem: str) -> None:
    if found:
        raise RaterError(f"{problem} in rater input:\n" + "\n".join(
            f"  {where}: {line[:300]}" for line in found))


def apply_input_rules(where: str, text: str) -> tuple[str, list[str]]:
    """(text a rater may see, omitted process notes); raises on V1 content."""
    _fail_on(where, Z.value_statements(text), "an earlier band/score value")
    text, omitted = Z.omit_process_notes(text, keep_lines=R.GATE_CHROME_RAW)
    _fail_on(where, Z.residual_mentions(text), "an unclassified V1/band mention")
    return text, omitted


def _check_staged_values(countries: dict, admin1: dict) -> list[str]:
    """One failure message per staged record that states an earlier value."""
    problems = []
    for prefix, records in ((R.COUNTRY_PREFIX, countries), (R.ADM1_PREFIX, admin1)):
        for key, record in records.items():
            found = []
            for field in RENDERED_FIELDS:
                value = record.get(field)
                for item in value if isinstance(value, list) else [value]:
                    found += Z.value_statements(H.clean(item))
            try:
                _fail_on(prefix + key, found, "an earlier band/score value")
            except RaterError as exc:
                problems.append(str(exc))
    return problems


def _identity_terms(meta: tuple) -> list[tuple[str, str, bool]]:
    name, parent, iso3, siblings = meta
    own = H.division_identity_terms(name, parent, siblings)
    return ([(t, "this division", False) for t in own if t]
            + [(t, "this country", t == iso3)
               for t in H.country_identity_terms(parent, iso3) if t])


def _folded_meta(meta: tuple) -> tuple:
    name, parent, iso3, siblings = meta
    return Z.fold(name), Z.fold(parent), iso3, [Z.fold(s) for s in siblings]


def render_dossiers(countries: dict, admin1: dict) -> tuple[dict, dict, dict, dict]:
    """(dossiers, meta, excluded, changes) for every region and parent anchor.

    Input rules (rater_v3_sanitize) are applied first; `changes` lists what
    they omitted or neutralised. A value statement raises for all regions at
    once. A region that still has an identity or score-shaped hit afterwards is
    excluded.
    """
    keys = region_keys(countries, admin1)
    keys += sorted({R.PARENT_ANCHOR_PREFIX + rec["iso3"]
                    for rec in admin1.values() if rec.get("estimated")})
    dossiers, meta, excluded = {}, {}, {}
    problems = _check_staged_values(countries, admin1)
    changes = {"process_notes_omitted": {}, "accented_identity_neutralised": {}}
    for key in keys:
        meta[key] = R.region_meta(key, countries, admin1)
        try:
            text, omitted = apply_input_rules(
                key, R.render_region(key, countries, admin1))
        except RaterError as exc:
            problems.append(str(exc))
            continue
        text, replaced = Z.neutralize_accented(text, _identity_terms(meta[key]))
        dossiers[key] = text
        if omitted:
            changes["process_notes_omitted"][key] = omitted
        if replaced:
            changes["accented_identity_neutralised"][key] = replaced
        hits = R.gate_dossier(key, Z.fold(text), _folded_meta(meta[key]))
        if hits:
            excluded[key] = hits
    if problems:
        raise RaterError("\n".join(problems))
    return dossiers, meta, excluded, changes


def single_user(dossier: str) -> str:
    return V4.HEAD + dossier + "\n\n## Question\n\n" + V4.QUESTION + "\n"


def pair_user(dossiers: dict, meta: dict, a_key: str, b_key: str) -> str:
    """The comparison prompt; raises if either identity leaks across dossiers."""
    remainder = dossiers[a_key] + "\n\n" + dossiers[b_key]
    for chrome in R.GATE_CHROME_RAW:
        remainder = remainder.replace(chrome, "")
    hits = R.gate_combined(Z.fold(remainder), a_key, b_key,
                           {k: _folded_meta(meta[k]) for k in (a_key, b_key)})
    if hits:
        raise RaterError(f"leak gate on pair {a_key} | {b_key}: {hits}")
    return PAIR_INTRO + dossiers[a_key] + PAIR_MID + dossiers[b_key] + PAIR_QUESTION


def load_anchor_ids() -> list[str]:
    ids = R.ANCHOR_HEADING_RE.findall(ANCHORS_PATH.read_text(encoding="utf-8"))
    if len(ids) != R.REQUIRED_ANCHOR_COUNT or len(set(ids)) != len(ids):
        raise RaterError(f"expected {R.REQUIRED_ANCHOR_COUNT} anchors, got {len(ids)}")
    return ids


def build_system(countries: dict, admin1: dict, work_dir: Path) -> str:
    """The V4 + DIRECTIVE system text with V2 anchors and compact output format.

    The harness is pointed at whitelisted copies of the inputs, so it never
    opens a file that holds V1 scores. The anchor file's process notes are
    omitted from its copy.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    countries_path = work_dir / "staged-countries.stripped.json"
    admin1_path = work_dir / "staged-admin1.stripped.json"
    write_json(countries_path, countries)
    write_json(admin1_path, admin1)
    anchors_path = work_dir / "anchors.md"
    anchors, _ = apply_input_rules("anchors",
                                   ANCHORS_PATH.read_text(encoding="utf-8"))
    H.atomic_write(anchors_path, anchors.encode("utf-8"))
    R.configure_harness(countries_path, admin1_path, anchors_path, load_anchor_ids())
    system, _, _ = R.build_system()
    long_format = "## Output format\n\n" + V4.OUT_TXT
    if system.count(long_format) != 1:
        raise RaterError("V4 output-format block not found exactly once")
    system = system.replace(long_format, SINGLE_FORMAT + PAIR_FORMAT_NOTE)
    _fail_on("system", Z.residual_mentions(system), "a V1/band mention")
    return system


def _object(properties: dict) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def single_schema(anchor_ids: list[str]) -> dict:
    def anchor(ids):
        return _object({"anchor_id": {"type": "string", "enum": ids},
                        "case_is": {"type": "string", "enum": list(RELATIONS)}})
    status = {"type": "string", "enum": list(STATUSES)}
    return _object({
        "factors": _object({factor: status for factor in FACTORS}),
        "anchor_low": anchor([a for a in anchor_ids if float(a[:-2]) <= 0.25]),
        "anchor_near": anchor(list(anchor_ids)),
        "anchor_high": anchor([a for a in anchor_ids if float(a[:-2]) >= 0.75]),
        "why": {"type": "string"},
        "rating": {"type": "number"},
    })


def pair_schema(anchor_ids: list[str]) -> dict:
    anchor = {"type": "string", "enum": list(anchor_ids)}
    return _object({"anchor_near_a": anchor, "anchor_near_b": anchor,
                    "why": {"type": "string"},
                    "rating_a": {"type": "number"}, "rating_b": {"type": "number"}})


def _check(value, schema: dict, where: str) -> None:
    kind = schema["type"]
    if kind == "object":
        if not isinstance(value, dict) or set(value) != set(schema["properties"]):
            raise T.FormatError(f"{where}: wrong keys")
        for key, sub in schema["properties"].items():
            _check(value[key], sub, f"{where}.{key}")
    elif kind == "string":
        if not isinstance(value, str) or not value.strip():
            raise T.FormatError(f"{where}: not a non-empty string")
        if "enum" in schema and value not in schema["enum"]:
            raise T.FormatError(f"{where}: {value[:40]!r} not an allowed value")
        if "enum" not in schema and len(value.split()) > WHY_WORD_LIMIT:
            raise T.FormatError(f"{where}: over {WHY_WORD_LIMIT} words")
    elif kind == "number":
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not 0.0 <= value <= 1.0):
            raise T.FormatError(f"{where}: not a number in [0,1]")
    else:
        raise RaterError(f"unsupported schema type {kind!r}")


def _unique_object(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise T.FormatError("duplicate keys")
    return dict(pairs)


def _reject_constant(token):
    raise T.FormatError(f"non-finite number {token}")


def validate_reply(text: str, schema: dict) -> dict:
    """Parse one JSON object matching `schema` exactly. Nothing is repaired.

    The only tolerated wrapper is a code fence around the whole reply.
    """
    try:
        document = json.loads(V4._extract_json_text(text),
                              object_pairs_hook=_unique_object,
                              parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise T.FormatError(f"invalid JSON: {exc.msg} at {exc.pos}")
    _check(document, schema, "reply")
    return document
