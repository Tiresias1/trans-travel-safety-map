#!/usr/bin/env python3
"""Cascade stage 1: regenerate flagged records via the consolidated prompt.

Reads analysis/dossier_quality_sweep.json; for each THIN / STATS_MINUTIAE /
POSTURE_EXCLUDED record, regenerates summary + blind mirrors with the
consolidated prompt in tools/consolidate_record.py (PARENT-SCOPE, SIBLING
PARITY, STATUS ACCURACY rules), called through provider_models.call_v4
("mimo") -- credential adapter-only; the consolidate module is imported only
for its SYSTEM / build_user / validators. One attempt per record, no
retries; failures are recorded as gaps and skipped.

Gate per record: consolidate valid_summary + validate_output, then blind
leak gate (harness.find_identity_leaks on the rendered blind fields +
regex failsafe for the record/parent name and ISO code in blind text).
CASCADE-3 (2026-12-18, machinery-only checkpoint): CASCADE3=1 (with or
without `adm1`) targets exactly the CASCADE-2 remainders -- the
rejected/gap_no_json rec_ids in the CASCADE-2 results.jsonl files -- in
its own run dir + manifest, under the set-R identity gate, with:
rejected attempts persisted (generated fields + failing stage/problems),
one leak-repair reblind remediation pass for gate-only failures
(leak_repair_reblind.rewrite_field, one attempt per leaking blind field),
and the raised CASCADE_MAX_TOKENS generation call. Prompt/output fixes
live in tools/consolidate_record.py rule 4b.
CASCADE-4 (2026-12-19): scope = the justified retry subset of the
CASCADE-3 remainders only (cascade4-remainder-diagnosis.md): records
whose CASCADE-3 attempt was gap_no_json (stochastic parse failure;
category (a)) or stage2_length_collapse (now with the general numeric
length target in build_user; category (b)). True-leak gate failures
and stage-1 prose-validator failures are NOT retried. CASCADE4 takes
precedence over CASCADE3/CASCADE2; own run dir + manifest; the raised
24,000-token call and the one-attempt leak-repair lane are inherited.

On pass, writes ONLY the eight text fields (+ drops displaySummary) to
data/countries.json or data/admin1.json under the shared .apply.lock,
read-modify-write; scores/bands/sources untouched. Resume-safe via
runs/dossier-quality-cascade-20261127/results.jsonl.

Manifest: research/dossier-quality-manifest.json (before/after char counts,
verdict, changes, regen cost/status).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]  # /home/meme/kóði/kort
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import harness as H  # noqa: E402
import provider_models as PM  # noqa: E402
import consolidate_record as CR  # noqa: E402  (prompt + validators only)

# ADM1 mode: `python3 dossier_quality_cascade.py adm1` regenerates flagged
# admin1 records from the ADM1 sweep aggregate into data/admin1.json,
# with its own run dir + manifest (country cascade untouched).
# argv[1] may be "adm1" (full) or "adm1:<rec_id>" (single record).
_ADM1 = len(sys.argv) > 1 and (sys.argv[1] == "adm1" or sys.argv[1].startswith("adm1:"))
ADM1 = _ADM1
# CASCADE-2 (2026-12-14): second pass over cascade-uncovered units only
# (status != "written" in the base manifest), under the fixed identity
# gate, with its own run dir + manifest so the adopted first-pass
# records are never overwritten. CASCADE2_MAX_USD (default 10) caps
# this pass's spend; on cap the pass stops and the remainder stays
# uncovered by name.
CASCADE2 = os.environ.get("CASCADE2") == "1"
CASCADE2_MAX_USD = Decimal(os.environ.get("CASCADE2_MAX_USD", "10"))
# CASCADE-3 (2026-12-18): scope = CASCADE-2 remainders (status
# rejected/gap_no_json in the CASCADE-2 results), own run dir + manifest.
# CASCADE3 takes precedence when both are set. CASCADE3_MAX_USD (default
# 10) caps spend the same way CASCADE2_MAX_USD caps CASCADE-2.
CASCADE3 = os.environ.get("CASCADE3") == "1"
CASCADE3_MAX_USD = Decimal(os.environ.get("CASCADE3_MAX_USD", "10"))
# CASCADE-4 (2026-12-19): scope = justified retry subset of the
# CASCADE-3 remainders (gap_no_json + length-collapse), derived at
# runtime from the CASCADE-3 results (no hard-coded unit lists).
# CASCADE4 takes precedence over CASCADE3/CASCADE2. CASCADE4_MAX_USD
# (default 10) caps spend the same way.
CASCADE4 = os.environ.get("CASCADE4") == "1"
CASCADE4_MAX_USD = Decimal(os.environ.get("CASCADE4_MAX_USD", "10"))
CASCADE3_RUN_ID = ("dossier-quality-cascade-adm1-cascade3-20261130" if _ADM1
                   else "dossier-quality-cascade-cascade3-20261130")
CASCADE3_RESULTS = HERE / "runs" / CASCADE3_RUN_ID / "results.jsonl"
CASCADE2_RUN_ID = ("dossier-quality-cascade-adm1-cascade2-20261130" if _ADM1
                   else "dossier-quality-cascade-cascade2-20261130")
CASCADE2_RESULTS = HERE / "runs" / CASCADE2_RUN_ID / "results.jsonl"
# Blind fields persisted on rejected attempts + eligible for leak repair.
BLIND_FIELDS = ("blindSummary", "blindTangential", "blindLocalsOnly",
                "blindOutOfScope")
RUN_ID = (("dossier-quality-cascade-adm1-cascade4-20261130" if _ADM1
           else "dossier-quality-cascade-cascade4-20261130") if CASCADE4 else
          (("dossier-quality-cascade-adm1-cascade3-20261130" if _ADM1
           else "dossier-quality-cascade-cascade3-20261130") if CASCADE3 else
          (("dossier-quality-cascade-adm1-cascade2-20261130" if _ADM1
            else "dossier-quality-cascade-cascade2-20261130") if CASCADE2 else
           ("dossier-quality-cascade-adm1-20261130" if _ADM1
            else "dossier-quality-cascade-20261130"))))
RUN_DIR = HERE / "runs" / RUN_ID
RESULTS = RUN_DIR / "results.jsonl"
LOCK = RUN_DIR / "writer.lock"
SWEEP_AGG = HERE / "analysis" / (
    "dossier_quality_sweep_adm1.json" if _ADM1
    else "dossier_quality_sweep.json")
MANIFEST = HERE / "research" / (
    ("dossier-quality-manifest-adm1-cascade4.json" if _ADM1
     else "dossier-quality-manifest-cascade4.json") if CASCADE4 else
    (("dossier-quality-manifest-adm1-cascade3.json" if _ADM1
     else "dossier-quality-manifest-cascade3.json") if CASCADE3 else
    (("dossier-quality-manifest-adm1-cascade2.json" if _ADM1
      else "dossier-quality-manifest-cascade2.json") if CASCADE2 else
     ("dossier-quality-manifest-adm1.json" if _ADM1
      else "dossier-quality-manifest.json"))))
BASE_MANIFEST = HERE / "research" / (
    "dossier-quality-manifest-adm1.json" if _ADM1
    else "dossier-quality-manifest.json")
FIELDS = ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes",
          "blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope")
FLAGGED = ("THIN", "STATS_MINUTIAE", "POSTURE_EXCLUDED")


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


def blind_gate(out, kind, rec, countries, admin1):
    problems = []
    name = str(rec.get("name") or "")
    iso = str(rec.get("iso3") or "")
    if kind == "country":
        parent_name, siblings = name, []
    else:
        parent_name = str((countries.get(iso) or {}).get("name") or "")
        siblings = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
    for kf in ("blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope"):
        t = str(out.get(kf) or "")
        if not t:
            continue
        leaks = H.find_identity_leaks(t, name, parent_name, iso, siblings)
        if leaks:
            problems.append(f"{kf}: identity leaks {leaks}")
        # regex failsafe: real names / iso code must not appear in blind text.
        # Word-boundary matched like harness.find_identity_leaks (bare
        # substring + case-insensitive match false-flags THA inside
        # "that"/Thai, TUR inside "culture"/"Turkey", ROU inside
        # "through"/"route"; bare lowercase "tha/tur/rou" prose words
        # are not code leaks). ISO matched case-sensitively (exact
        # uppercase word) as in the harness gate; names case-insensitively.
        for token in {name, parent_name, iso}:
            if not token:
                continue
            flags = 0 if token == iso else re.I
            if re.search(rf"\b{re.escape(token)}\b", t, flags=flags):
                problems.append(f"{kf}: regex leak-gate hit {token!r}")
    return problems


def pre_gate_problems(out, rec):
    """Stages 1-2 of the cascade validator chain (valid_summary +
    validate_output, then the summary-length-collapse guard), returned
    tagged with the failing stage. Empty list means the attempt is
    cleared for the blind gate (stage 3)."""
    problems = []
    for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
        if k in out and not CR.valid_summary(out[k]):
            problems.append(f"stage1_valid_summary:{k} invalid")
    CR.validate_output(out, problems)
    problems = [("stage1_validate_output:" + p if not p.startswith("stage1_")
                 else p) for p in problems]
    if problems:
        return problems
    old_len = len(str(rec.get("summary") or ""))
    new_len = len(str(out.get("summary") or ""))
    if old_len >= 500 and new_len < 0.5 * old_len:
        return [f"stage2_length_collapse:summary length collapse "
                f"{new_len} < 0.5*{old_len}"]
    return []


def _leaking_fields(out, kind, rec, countries, admin1):
    """Blind fields carrying identity leaks / regex failsafe hits.
    Returns {field: [leaked surface forms]} (blind_gate's entries,
    minus its "<field>: " prefix)."""
    leaking = {}
    for p in blind_gate(out, kind, rec, countries, admin1):
        field = p.split(":", 1)[0]
        leaking.setdefault(field, []).append(p)
    return leaking


def gate_only_leak_repair(out, kind, rec, countries, admin1, add_cost):
    """One leak-repair remediation pass for a gate-only failure.

    Routes ONLY the leaking blind fields through the existing lane
    (leak_repair_reblind.rewrite_field -- one attempt per field, no
    retries, length-sanity checked there). `add_cost(Decimal)` accounts
    any returned usage cost (same pattern as the leak-repair lanes).
    Returns (new_out, repair_info) on a fully successful field rewrite,
    else (None, repair_info); the caller re-runs the FULL validator
    chain + gate on new_out and writes only if everything passes.
    Identifiers passed to the rewriter are the leaked surface forms
    (find_identity_leaks hits + focal/parent/ISO tokens), so the
    rewriting model is told exactly what to remove -- no prose is
    edited by hand here."""
    import leak_repair_reblind as LR  # noqa: E402 (same-dir lane module)
    leaking = _leaking_fields(out, kind, rec, countries, admin1)
    info = {"leaking_fields": sorted(leaking)}
    new_out = dict(out)
    for field in sorted(leaking):
        value = out.get(field)
        if not isinstance(value, str) or not value.strip():
            info[field] = "missing/empty blind field; cannot repair"
            return None, info
        name = str(rec.get("name") or "")
        iso = str(rec.get("iso3") or "")
        if kind == "country":
            parent_name, siblings = name, []
        else:
            parent_name = str((countries.get(iso) or {}).get("name") or "")
            siblings = [str(r.get("name"))
                        for r in admin1.values() if r.get("iso3") == iso]
        identifiers = H.find_identity_leaks(value, name, parent_name, iso,
                                            siblings)
        for token in (name, parent_name, iso):
            if token and re.search(rf"\b{re.escape(token)}\b", value,
                                   0 if token == iso else re.I):
                if token not in identifiers:
                    identifiers.append(token)
        r = LR.rewrite_field(field, value, identifiers)
        if r.get("usage", {}).get("cost_usd"):
            add_cost(Decimal(str(r["usage"]["cost_usd"])))
        info[field] = {"status": r.get("status"),
                       "reason": r.get("reason"),
                       "identifiers": identifiers,
                       "usage": r.get("usage") or {}}
        if r.get("status") != "ok":
            return None, info
        new_out[field] = r["rewritten"][field]
    return new_out, info


def persist_rejected(e, out, stage, problems):
    """Persist a rejected attempt: generated blind fields (when present)
    + failing stage/problems, so gate-only failures can be remediated/
    audited later (CASCADE-2 discarded this text). Additive keys only --
    written-record/manifest consumers are unaffected."""
    e["status"] = "rejected"
    e["stage"] = stage
    e["problems"] = problems
    persisted = {k: out.get(k) for k in BLIND_FIELDS if out.get(k) is not None}
    if persisted:
        e["rejected_blind_fields"] = persisted
    return e


def apply_write(kind, rec_id, out):
    with open(ROOT / "data" / ".apply.lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            if kind == "country":
                pth = ROOT / "data" / "countries.json"
                D = load_stable(pth)
                tgt = D[rec_id]
            else:
                pth = ROOT / "data" / "admin1.json"
                D = load_stable(pth)
                tgt = D[rec_id]
            for k in FIELDS:
                if out.get(k) is not None:
                    tgt[k] = out[k]
            tgt.pop("displaySummary", None)
            tmp = pth.with_suffix(".tmp")
            tmp.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(pth)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def main():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(__import__("os").getpid()))
    sweep = json.loads(SWEEP_AGG.read_text(encoding="utf-8"))
    flagged = [r for r in sweep["records"] if r.get("verdict") in FLAGGED]
    # Country mode: countries (ADM0) only. ADM1 mode: admin1 only.
    flagged = [r for r in flagged
               if r.get("kind") == ("admin1" if ADM1 else "country")]
    # Forced inclusions (England-fix redo): purge subjects whose dossier
    # cited a dead source must be re-consolidated even if their verdict is
    # OK/GAP — their text is stale/broken, not merely thin.
    purge_path = HERE / "research" / "dead-purge.json"
    if purge_path.exists() and not ADM1:
        flagged_ids = {(r["kind"], r["rec_id"]) for r in flagged}
        for p in json.loads(purge_path.read_text(encoding="utf-8")):
            if "countries" not in str(p.get("file", "")):
                continue  # all-countries run: ADM1 deferred
            kind = "country"
            if (kind, p["rec_id"]) not in flagged_ids:
                flagged.append({"kind": kind, "rec_id": p["rec_id"],
                                "name": p.get("name"), "verdict": "OK",
                                "parsed": {"forced_purge": True}})
                flagged_ids.add((kind, p["rec_id"]))
    mech_path = HERE / "research" / "mechanical-flags-20261130.json"
    if mech_path.exists() and not ADM1:
        flagged_ids = {(r["kind"], r["rec_id"]) for r in flagged}
        for mp in json.loads(mech_path.read_text(encoding="utf-8")):
            if "countries" not in str(mp.get("file", "")):
                continue  # all-countries run: ADM1 deferred
            kind = "country"
            if (kind, mp["rec_id"]) not in flagged_ids:
                flagged.append({"kind": kind, "rec_id": mp["rec_id"],
                                "name": mp.get("name"), "verdict": "THIN",
                                "parsed": {"forced_mechanical": mp.get("reasons", [])}})
                flagged_ids.add((kind, mp["rec_id"]))
    # Bottom-up: alphabetical by record id.
    flagged.sort(key=lambda r: str(r.get("rec_id")))
    if ADM1:
        only = sys.argv[1].split(":", 1)[1] if sys.argv[1].startswith("adm1:") else None
    else:
        only = sys.argv[1] if len(sys.argv) > 1 else None
    if only:
        flagged = [r for r in flagged if r["rec_id"] == only]
    if CASCADE4:
        # Scope: justified CASCADE-4 retry subset of the CASCADE-3
        # remainders, derived at runtime from the CASCADE-3 results
        # (no hard-coded unit lists): status gap_no_json, or rejected
        # at stage2_length_collapse. True-leak gate failures and
        # stage-1 prose-validator failures are excluded by design
        # (cascade4-remainder-diagnosis.md).
        remainder = {}
        for _l in CASCADE3_RESULTS.read_text(
                encoding="utf-8").splitlines():
            if not _l.strip():
                continue
            _e = json.loads(_l)
            if _e.get("status") == "gap_no_json" or (
                    _e.get("status") == "rejected"
                    and any("length_collapse" in str(_p)
                            for _p in (_e.get("problems") or []))):
                remainder[_e["rec_id"]] = _e
        by_id = {r["rec_id"]: r for r in flagged}
        sweep_by_id = {r["rec_id"]: r for r in sweep["records"]}
        _kind = "admin1" if ADM1 else "country"
        scoped = []
        for _rid, _e in sorted(remainder.items()):
            if _rid in by_id:
                scoped.append(by_id[_rid])
            elif _rid in sweep_by_id:
                scoped.append(sweep_by_id[_rid])
            else:
                scoped.append({"kind": _kind, "rec_id": _rid,
                               "name": _e.get("name"),
                               "verdict": _e.get("sweep_verdict"),
                               "parsed": {"confidence":
                                          _e.get("sweep_confidence")}})
        flagged = scoped
        print(f"cascade4 scope: cascade3_retry_subset={len(remainder)} "
              f"flagged={len(flagged)}", flush=True)
    elif CASCADE3:
        # Scope derived from the persisted CASCADE-2 results (no
        # hard-coded unit lists): every rejected/gap_no_json rec_id.
        # Sweep entries normally supply kind/verdict; CAM-2 country units
        # that entered via forced/purge lanes (verdict OK in the sweep)
        # are synthesized from their CASCADE-2 result entries.
        remainder = {}
        for _l in CASCADE2_RESULTS.read_text(
                encoding="utf-8").splitlines():
            if not _l.strip():
                continue
            _e = json.loads(_l)
            if _e.get("status") in ("rejected", "gap_no_json"):
                remainder[_e["rec_id"]] = _e
        by_id = {r["rec_id"]: r for r in flagged}
        # Sweep lookup across ALL records (not just flagged) for verdicts.
        sweep_by_id = {r["rec_id"]: r for r in sweep["records"]}
        _kind = "admin1" if ADM1 else "country"
        scoped = []
        for _rid, _e in sorted(remainder.items()):
            if _rid in by_id:
                scoped.append(by_id[_rid])
            elif _rid in sweep_by_id:
                scoped.append(sweep_by_id[_rid])
            else:
                scoped.append({"kind": _kind, "rec_id": _rid,
                               "name": _e.get("name"),
                               "verdict": _e.get("sweep_verdict"),
                               "parsed": {"confidence":
                                          _e.get("sweep_confidence")}})
        flagged = scoped
        print(f"cascade3 scope: cascade2_remainders={len(remainder)} "
              f"flagged={len(flagged)}", flush=True)
    elif CASCADE2:
        base = json.loads(BASE_MANIFEST.read_text(encoding="utf-8"))
        uncovered = {m["rec_id"] for m in base.get("records", [])
                     if m.get("status") != "written"}
        flagged = [r for r in flagged if r["rec_id"] in uncovered]
        print(f"cascade2 scope: uncovered={len(uncovered)} flagged={len(flagged)}", flush=True)
    done = set()
    prior_total = Decimal("0")
    if RESULTS.exists():
        for l in RESULTS.read_text(encoding="utf-8").splitlines():
            if not l.strip():
                continue
            _e = json.loads(l); done.add(_e["rec_id"])
            if _e.get("cost_usd"):
                prior_total += Decimal(str(_e["cost_usd"]))
    countries = load_stable(H.COUNTRIES_PATH)
    admin1 = load_stable(H.ADMIN1_PATH)
    manifest = {"run_id": RUN_ID, "records": []}
    if MANIFEST.exists():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            pass
    man_done = {m["rec_id"] for m in manifest.get("records", [])}
    total = prior_total
    stopped_at_cap = None
    print(f"flagged={len(flagged)} done={len(done)}", flush=True)
    with RESULTS.open("a", encoding="utf-8") as fh:
        for entry_sweep in flagged:
            kind, rec_id = entry_sweep["kind"], entry_sweep["rec_id"]
            if rec_id in done:
                continue
            if CASCADE4 and total >= CASCADE4_MAX_USD:
                stopped_at_cap = (f"CASCADE4_MAX_USD {CASCADE4_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE3 and not CASCADE4 and total >= CASCADE3_MAX_USD:
                stopped_at_cap = (f"CASCADE3_MAX_USD {CASCADE3_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            if CASCADE2 and not CASCADE3 and total >= CASCADE2_MAX_USD:
                stopped_at_cap = (f"CASCADE2_MAX_USD {CASCADE2_MAX_USD} reached "
                                  f"at spend {total}")
                print(stopped_at_cap, flush=True)
                break
            rec = countries.get(rec_id) if kind == "country" else admin1.get(rec_id)
            if rec is None:
                e = {"kind": kind, "rec_id": rec_id, "status": "gap_record_missing"}
                fh.write(json.dumps(e) + "\n"); fh.flush(); continue
            before = {k: len(str(rec.get(k) or "")) for k in FIELDS}
            before_fields = {k: rec.get(k) for k in FIELDS}
            parent_summ = ""
            if kind == "admin1":
                parent_summ = str((countries.get(rec.get("iso3")) or {}).get("summary") or "")
            user = CR.build_user(rec, parent_summ)
            e = {"kind": kind, "rec_id": rec_id, "name": rec.get("name"),
                 "sweep_verdict": entry_sweep.get("verdict"),
                 "sweep_confidence": (entry_sweep.get("parsed") or {}).get("confidence"),
                 "before_chars": before, "before_fields": before_fields}
            try:
                # CASCADE-3 uses the raised-token cascade call (24,000);
                # CASCADE-2/base lanes keep call_v4 (16,000) unchanged.
                res = (PM.call_v4_cascade("mimo", CR.SYSTEM, user)
                       if (CASCADE3 or CASCADE4) else PM.call_v4("mimo", CR.SYSTEM, user))
                usage = res.get("usage") or {}
                cost = usage.get("cost_usd")
                if cost is None:
                    e.update({"status": "gap_unknown_charge", "usage": usage})
                else:
                    total += Decimal(str(cost)); e["cost_usd"] = str(cost); e["usage"] = usage
                    raw = json.loads(res["raw_response"])
                    content = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    out = None
                    try:
                        m = re.search(r"\{.*\}", content, re.S)
                        out = json.loads(m.group(0)) if m else None
                    except json.JSONDecodeError:
                        # prose braces / trailing commas: last well-formed balanced object
                        cand = None; depth = start = 0
                        for i, ch in enumerate(content):
                            if ch == '{':
                                if depth == 0: start = i
                                depth += 1
                            elif ch == '}':
                                depth -= 1
                                if depth == 0 and start is not None: cand = content[start:i+1]
                        if cand:
                            try: out = json.loads(cand)
                            except json.JSONDecodeError: out = None
                    if out is None:
                        e.update({"status": "gap_no_json", "content_head": content[:500], "content_tail": content[-500:]})
                    else:
                        # Stage-tagged chain (semantics identical to the
                        # CASCADE-2 short-circuit order): stage1
                        # valid_summary/validate_output, stage2 length
                        # collapse, stage3 blind_gate.
                        problems = pre_gate_problems(out, rec)
                        stage = "pre_gate"
                        if not problems:
                            problems = blind_gate(out, kind, rec,
                                                  countries, admin1)
                            stage = "blind_gate"
                        remediated = None
                        if problems and stage == "blind_gate" and (CASCADE3 or CASCADE4):
                            # Gate-only failure: one existing-lane leak
                            # repair pass over the leaking blind fields,
                            # then re-run the FULL chain + gate. True
                            # leaks still reject if remediation fails.
                            def _acc(_c, _e=e):
                                nonlocal total
                                total += _c
                                _e["leak_repair_cost_usd"] = str(
                                    Decimal(_e.get("leak_repair_cost_usd", "0"))
                                    + _c)
                            fixed, info = gate_only_leak_repair(
                                out, kind, rec, countries, admin1, _acc)
                            e["leak_repair"] = info
                            if fixed is not None:
                                problems2 = pre_gate_problems(fixed, rec)
                                if not problems2:
                                    problems2 = blind_gate(
                                        fixed, kind, rec, countries, admin1)
                                if not problems2:
                                    remediated = fixed
                                    problems = []
                                    out = fixed
                                else:
                                    problems = problems2
                                    stage = "blind_gate_post_repair"
                            else:
                                stage = "blind_gate_repair_failed"
                        if problems:
                            # Persist the generated blind fields + failing
                            # stage/problems (additive; written-record
                            # consumers unaffected). CASCADE-2 discarded
                            # this text.
                            persist_rejected(e, out, stage, problems)
                        else:
                            apply_write(kind, rec_id, out)
                            # refresh local snapshot for subsequent blind gates
                            if kind == "country":
                                countries[rec_id].update({k: out.get(k) for k in FIELDS if out.get(k) is not None})
                            else:
                                admin1[rec_id].update({k: out.get(k) for k in FIELDS if out.get(k) is not None})
                            e.update({"status": "written",
                                      "after_chars": {k: len(str(out.get(k) or "")) for k in FIELDS},
                                      "changes": f"regenerated {sum(1 for k in FIELDS if out.get(k))} fields"})
                            if remediated is not None:
                                e["leak_repair_remediated"] = True
            except Exception as ex:
                e.update({"status": f"gap_transport: {type(ex).__name__}: {ex}"})
            fh.write(json.dumps(e, ensure_ascii=False) + "\n"); fh.flush()
            if rec_id not in man_done:
                manifest["records"].append(e); man_done.add(rec_id)
                MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {kind}:{rec_id} {e.get('name')} -> {e['status']} cost={e.get('cost_usd')} total={total}", flush=True)
    if CASCADE4:
        manifest["cascade4_max_usd"] = str(CASCADE4_MAX_USD)
        manifest["cascade4_total_usd"] = str(total)
        manifest["cascade4_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE3 and not CASCADE4:
        manifest["cascade3_max_usd"] = str(CASCADE3_MAX_USD)
        manifest["cascade3_total_usd"] = str(total)
        manifest["cascade3_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if CASCADE2 and not CASCADE3 and not CASCADE4:
        manifest["cascade2_max_usd"] = str(CASCADE2_MAX_USD)
        manifest["cascade2_total_usd"] = str(total)
        manifest["cascade2_stopped"] = stopped_at_cap
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE total_regen_usd={total}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
