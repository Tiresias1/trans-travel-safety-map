#!/usr/bin/env python3
"""Side-by-side New Hampshire vs Rhode Island comparison under normal v4.

Builds exactly one combined prompt per model containing BOTH blind v4
dossiers (labelled A and B; identities withheld from the model), calls each
of the seven models once via provider_models.call_v4 at medium effort, and
saves raw response, parsed output, and cost under runs/<run-id>/.

A = New Hampshire, B = Rhode Island (mapping recorded only outside the
prompt sent to the model). No retries, no allowance changes, one attempt
per model. The credential is read only by provider_models.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import provider_models as PM  # noqa: E402
import single_rate_v4 as V4   # noqa: E402

RUN_ID_DEFAULT = "nh-ri-comparison-20261115"
TARGETS = (("A", "New Hampshire"), ("B", "Rhode Island"))

COMBINED_INSTRUCTION = """\
The two jurisdictions are anonymised: their identities are withheld. Do NOT
attempt to identify them, and do not substitute guessed real-world identity,
prior scores, or outside knowledge for the facts and operative rules in the
dossiers below. Rate only the evidence provided here.

You must rate TWO jurisdictions, A and B, in ONE response. Rate each
jurisdiction independently under the normal rubric, using its own dossier
and its own combined operative regime. While rating each one, explicitly
keep the other dossier in mind for calibration comparison: use the other
dossier only as a calibration reference to test whether your factor
assessments and anchor comparisons are consistent across the two cases.
Do not copy a rating from one jurisdiction to the other, do not average
them, and do not let one jurisdiction's evidence substitute for the
other's. Each of A and B must receive its own complete rating, factor
matrix, anchor checks, and synthesis.

### DOSSIER A
"""

MID_INSTRUCTION = """\

### DOSSIER B
"""

QUESTION_TAIL = """\

## Question

Rate the safety for a transgender visitor — including an adult travelling
alone and an adult travelling with a minor, as applicable — strictly
according to the rubric and both the documented jurisdiction profile and
its combined operative regime, separately for dossier A and separately
for dossier B. Use the whole of each dossier for that dossier's rating.
Each rating is on the rubric's 0.00-1.00 scale, higher is safer.
"""

COMBINED_OUT_TXT = """\
Reply with only one JSON object, no prose before or after it, with exactly
this shape:
{
  "A": {
    "rating": <float 0.0-1.0>,
    "explanation": "<combined-regime synthesis, <= 150 words>",
    "factor_matrix": {
      "entry_documents": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "investigation_detention_custody": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "federal_state_facilities": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "care_services": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "threat_framing_law_enforcement": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "minors_guardians": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "street_violence_police_response": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "remedies_unknowns": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"}
    },
    "anchor_checks": [
      {"anchor_id": "0.35-A", "comparison": "..."},
      {"anchor_id": "0.55-B", "comparison": "..."},
      {"anchor_id": "0.75-C", "comparison": "..."}
    ],
    "synthesis": "<how the documented exposures and protections interact in practice>"
  },
  "B": {
    "rating": <float 0.0-1.0>,
    "explanation": "<combined-regime synthesis, <= 150 words>",
    "factor_matrix": {
      "entry_documents": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "investigation_detention_custody": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "federal_state_facilities": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "care_services": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "threat_framing_law_enforcement": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "minors_guardians": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "street_violence_police_response": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"},
      "remedies_unknowns": {"exposure": "...", "protection": "...", "interaction": "...", "status": "documented|not_documented|uncertain"}
    },
    "anchor_checks": [
      {"anchor_id": "0.35-A", "comparison": "..."},
      {"anchor_id": "0.55-B", "comparison": "..."},
      {"anchor_id": "0.75-C", "comparison": "..."}
    ],
    "synthesis": "<how the documented exposures and protections interact in practice>"
  }
}
Each of A and B must be a complete v4 structured worksheet: every factor
must be present, each factor value is an object with exactly the four keys
above, `anchor_checks` must contain at least three different
synthetic-anchor IDs, and the word budgets in the single-jurisdiction v4
output format apply separately to A and to B."""

SUFFIX = "\n\n## Output format\n\n" + COMBINED_OUT_TXT + "\n"


def _dossier_from_cell(cell: dict) -> str:
    """Recover the blind dossier text from a frozen v4 cell user prompt."""
    user = cell["_user"]
    prefix = V4.HEAD
    suffix = "\n\n## Question\n\n" + V4.QUESTION + "\n"
    if not user.startswith(prefix) or not user.endswith(suffix):
        raise RuntimeError(f"unexpected v4 cell user shape for {cell['region']}")
    return user[len(prefix):-len(suffix)]


def build_combined():
    """Return (system, combined_user, meta) from the frozen v4 cells."""
    manifest = json.loads(
        (HERE / "frozen" / "single_rate_v4_manifest.json").read_text(
            encoding="utf-8"))
    cells = V4.build("admin1")
    frozen_by_region = {c["region"]: c for c in manifest["sets"]["admin1_USA"]}
    by_name = {}
    for cell in cells:
        name = cell["region"].split(":", 1)[-1]
        by_name[name] = cell

    dossiers = {}
    meta_cells = {}
    for label, name in TARGETS:
        cell = by_name.get(name)
        if cell is None:
            raise RuntimeError(f"target not found in v4 admin1 cells: {name}")
        frozen = frozen_by_region.get(cell["region"])
        if frozen is None or frozen["user_sha256"] != cell["user_sha256"] \
                or frozen["system_sha256"] != cell["system_sha256"]:
            raise RuntimeError(f"manifest drift for {cell['region']}")
        dossiers[label] = _dossier_from_cell(cell)
        meta_cells[label] = {
            "region": cell["region"],
            "system_sha256": cell["system_sha256"],
            "user_sha256": cell["user_sha256"],
        }

    systems = {by_name[name]["_system"] for _, name in TARGETS}
    if len(systems) != 1:
        raise RuntimeError("v4 system text differs between the two cells")
    system = systems.pop()

    combined_user = (
        COMBINED_INSTRUCTION + dossiers["A"] + MID_INSTRUCTION
        + dossiers["B"] + QUESTION_TAIL + SUFFIX)
    meta = {
        "labels": {label: name for label, name in TARGETS},
        "cells": meta_cells,
        "system_sha256": V4.sha(system),
        "combined_user_sha256": V4.sha(combined_user),
        "manifest_kind": manifest["kind"],
        "manifest_effort": manifest["effort"],
        "manifest_max_tokens": manifest["max_tokens"],
        "models": list(manifest["models"].keys()),
    }
    if meta["system_sha256"] != meta_cells["A"]["system_sha256"]:
        raise RuntimeError("combined system sha does not match frozen v4 system")
    return system, combined_user, meta


def parse_combined(content: str) -> dict:
    """Parse the combined output by validating each side with parse_v4."""
    if not isinstance(content, str):
        raise ValueError("content is not text")
    parsed = json.loads(V4._extract_json_text(content))
    if not isinstance(parsed, dict) or set(parsed) != {"A", "B"}:
        raise ValueError("combined output keys do not match {A, B}")
    out = {}
    for label in ("A", "B"):
        out[label] = V4.parse_v4(json.dumps(parsed[label]))
    out["difference_ri_minus_nh"] = round(
        out["B"]["rating"] - out["A"]["rating"], 10)
    return out


def run(run_id: str, dry_run: bool = False) -> int:
    system, combined_user, meta = build_combined()
    run_dir = HERE / "runs" / run_id
    print(f"system_sha256={meta['system_sha256']}")
    print(f"combined_user_sha256={meta['combined_user_sha256']}")
    print(f"labels={meta['labels']} models={meta['models']}")
    if dry_run:
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "prompt-meta.json").write_text(
            json.dumps(meta, indent=1), encoding="utf-8")
        print(f"dry run: prompt built, no provider calls; meta in {run_dir}")
        return 0
    if run_dir.exists() and any(run_dir.glob("result-*.json")):
        raise SystemExit(
            f"{run_dir} already has result files; refusing to re-run "
            "(one attempt per model, no retries)")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "prompt-meta.json").write_text(
        json.dumps(meta, indent=1), encoding="utf-8")

    total = Decimal("0")
    summary = []
    for model_key in meta["models"]:
        attempt_path = run_dir / f"attempt-{model_key}.json"
        result_path = run_dir / f"result-{model_key}.json"
        try:
            res = PM.call_v4(model_key, system, combined_user)
        except Exception as e:  # one attempt; preserve failure, no retry
            (result_path).write_text(json.dumps(
                {"model": model_key, "status": "transport_failure",
                 "reason": f"{type(e).__name__}: {e}",
                 "attempts": 1}, indent=1), encoding="utf-8")
            summary.append({"model": model_key, "status": "transport_failure"})
            print(f"{model_key}: transport failure (recorded, no retry)")
            continue

        raw = json.loads(res["raw_response"])
        msg = (raw.get("choices") or [{}])[0].get("message") or {}
        content = msg.get("content") or ""
        usage = res.get("usage") or {}
        attempt_doc = {
            "model": model_key,
            "model_id": PM.SINGLE_MODELS[model_key],
            "effort": "medium",
            "attempts": 1,
            "system_sha256": meta["system_sha256"],
            "combined_user_sha256": meta["combined_user_sha256"],
            "labels": meta["labels"],
            "usage": usage,
            "raw_response": res["raw_response"],
        }
        attempt_path.write_text(
            json.dumps(attempt_doc, indent=1), encoding="utf-8")
        (run_dir / f"content-{model_key}.txt").write_text(
            content, encoding="utf-8")
        if "cost_usd" not in usage:
            (result_path).write_text(json.dumps(
                {"model": model_key, "status": "stopped",
                 "reason": "unknown charge", "usage": usage,
                 "attempts": 1}, indent=1), encoding="utf-8")
            summary.append({"model": model_key, "status": "stopped_unknown_charge"})
            print(f"{model_key}: unknown charge (recorded, no retry)")
            continue

        total += Decimal(usage["cost_usd"])
        parsed, perr = None, None
        try:
            parsed = parse_combined(content)
        except Exception as e:  # preserve the failed draw; never retry
            perr = f"{type(e).__name__}: {e}"
        result_doc = {
            "model": model_key,
            "model_id": PM.SINGLE_MODELS[model_key],
            "status": "ok" if parsed else "rejected",
            "cost_usd": usage["cost_usd"],
            "usage": usage,
            "labels": meta["labels"],
            "nh_rating": parsed["A"]["rating"] if parsed else None,
            "ri_rating": parsed["B"]["rating"] if parsed else None,
            "difference_ri_minus_nh": (
                parsed["difference_ri_minus_nh"] if parsed else None),
            "parsed": parsed,
            "parse_error": perr,
            "attempts": 1,
        }
        result_path.write_text(
            json.dumps(result_doc, indent=1, ensure_ascii=False),
            encoding="utf-8")
        summary.append({
            "model": model_key,
            "status": result_doc["status"],
            "nh_rating": result_doc["nh_rating"],
            "ri_rating": result_doc["ri_rating"],
            "difference_ri_minus_nh": result_doc["difference_ri_minus_nh"],
            "cost_usd": usage["cost_usd"],
        })
        print(f"{model_key}: {result_doc['status']} "
              f"NH(A)={result_doc['nh_rating']} RI(B)={result_doc['ri_rating']} "
              f"diff(RI-NH)={result_doc['difference_ri_minus_nh']} "
              f"cost={usage['cost_usd']}")

    ledger = {
        "run_id": run_id,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "instrument": "single-rating-anchored-v4-structured (combined A/B)",
        "effort": "medium",
        "attempts_per_model": 1,
        "models": meta["models"],
        "labels": meta["labels"],
        "system_sha256": meta["system_sha256"],
        "combined_user_sha256": meta["combined_user_sha256"],
        "cells": meta["cells"],
        "total_usd": str(total),
        "summary": summary,
    }
    (run_dir / "ledger.json").write_text(
        json.dumps(ledger, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"done: exact cost {total} USD; artifacts in {run_dir}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=RUN_ID_DEFAULT)
    ap.add_argument("--dry-run", action="store_true",
                    help="build and hash the combined prompt; no provider calls")
    a = ap.parse_args()
    return run(a.run_id, dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
