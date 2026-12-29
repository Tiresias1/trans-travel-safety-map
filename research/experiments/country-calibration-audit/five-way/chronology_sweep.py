#!/usr/bin/env python3
"""Chronology-grounding sweep (deterministic gate; optional PAID audit).

Deterministic mode runs consolidate_record.chronology_grounding_problems over
the dossier population (countries with a dossier summary + ADM1 records with
dossier=True and a summary; 831 records) and writes per-record flags.

--audit (explicit, PAID): additionally runs the semantic audit
(dossier_quality_cascade.chronology_audit_violations, bounded audit adapter,
one bounded malformed-reply retry) over a target set and merges per-record
verdicts into the output. Target selection:
  - default (no --ids, no --all): ONLY the deterministically flagged records
    (compatibility behaviour; this set by construction excludes defects the
    deterministic gate cannot see -- use --all for a corpus audit).
  - --all: exactly the deterministic population (831 dossiers).
  - --ids ID [ID ...]: exact targeting (country:ID / admin1:ID / exact bare
    record id / unique record name only). Ambiguous, unknown, empty or
    malformed tokens fail nonzero BEFORE any paid call; no flagged fallback.

Paid-audit safety: credential via provider_models (OPENROUTER_KEY env, else
/tmp/.openrouter_key); --audit FAILS FAST nonzero with no credential (no
dummy-key default). Decimal per-record accounting, --max-usd cap (default
$5, checked before each record), per-record output flush (partial output
survives a cap abort). There is NO resume: a rerun re-audits from the
first target, so use a fresh --out path for each run. Nonzero exit on
bad --ids, no credential, cap abort, any non-ok audit status
(malformed/transport/unknown_charge), or any blocking violation;
advisory-only (dateline-class) findings are recorded in the output and
counted as advisory_only but do not fail the sweep. Summary distinguishes
clean/advisory_only/violations(blocking)/malformed/transport/unknown_charge.

Run: python3 chronology_sweep.py [--out PATH] [--audit] [--all] [--ids ...]
     [--max-usd N]
Default out: /tmp/wcape-forensics/cascade9-sweep.json (deliberately NOT the
CASCADE-8 artifact path, so a default run cannot overwrite
cascade8-sweep.json)
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import consolidate_record as CR  # noqa: E402
import dossier_quality_cascade as C  # noqa: E402
import provider_models as PM  # noqa: E402

ROOT = HERE.parents[3]
DEFAULT_OUT = Path("/tmp/wcape-forensics/cascade9-sweep.json")
DEFAULT_MAX_USD = Decimal("5")
_PROB_RE = re.compile(
    r"^stage1_chronology:(\w+): unsupported date '([^']+)' \((.*)\)$")


def _parse_problem(p):
    body = str(p)
    near = None
    m_near = re.search(r"; nearest source date '([^']+)'$", body)
    if m_near:
        near = m_near.group(1)
        body = body[:m_near.start()]
    m = _PROB_RE.match(body)
    if not m:
        return {"field": None, "date": None, "nearest_source_date": near,
                "problem": str(p)}
    return {"field": m.group(1), "date": m.group(2),
            "excerpt": m.group(3), "nearest_source_date": near,
            "problem": str(p)}


def _date_iso(fmt):
    m = re.match(r"^(\d{1,2}) ([A-Za-z]+) (\d{4})$", str(fmt or ""))
    if not m:
        return None
    mo = CR._chrono_month(m.group(2))
    if not mo:
        return None
    return f"{int(m.group(3)):04d}-{mo:02d}-{int(m.group(1)):02d}"


def _raw_full_dates(rec):
    """Full dates in ALL record sources[] (incl. sources dropped from the
    writer-visible inventory) -- evidence for quarantine-only support."""
    raw = set()
    for s in (rec.get("sources") or []):
        if isinstance(s, dict):
            txt = " ".join(str(s.get(f) or "") for f in
                           ("url", "published", "title", "summary"))
        else:
            txt = str(s)
        raw |= CR._chrono_full_dates(CR._chrono_norm_text(txt))
    return raw


def _load_stores():
    countries = json.loads((ROOT / "data" / "countries.json").read_text(
        encoding="utf-8"))
    admin1 = json.loads((ROOT / "data" / "admin1.json").read_text(
        encoding="utf-8"))
    return countries, admin1


def dossier_population(countries, admin1):
    """The dossier population (same predicate as run_deterministic):
    countries with a summary + ADM1 with dossier=True and a summary."""
    out = []
    for rid, rec in countries.items():
        if str(rec.get("summary") or "").strip():
            out.append(("country", rid, rec))
    for rid, rec in admin1.items():
        if rec.get("dossier") and str(rec.get("summary") or "").strip():
            out.append(("admin1", rid, rec))
    return out


def run_deterministic(countries=None, admin1=None):
    if countries is None or admin1 is None:
        countries, admin1 = _load_stores()
    flagged, n_country, n_adm1 = [], 0, 0
    for kind, data in (("country", countries), ("admin1", admin1)):
        for rec_id, rec in data.items():
            if kind == "admin1" and not rec.get("dossier"):
                continue
            if not str(rec.get("summary") or "").strip():
                continue
            if kind == "country":
                n_country += 1
                pctx = ""
            else:
                n_adm1 += 1
                parent = countries.get(rec.get("iso3"))
                pctx = CR.chronology_parent_context(parent) if parent else ""
            probs = CR.chronology_grounding_problems(rec, rec, pctx)
            if not probs:
                continue
            kept_full, _explicit, _frags, _years, _texts = \
                CR._chronology_support(rec, pctx)
            raw_full = _raw_full_dates(rec)
            parsed = [_parse_problem(p) for p in probs]
            for e in parsed:
                iso = _date_iso(e.get("date"))
                e["date_iso"] = iso
                ymd = tuple(int(x) for x in iso.split("-")) if iso else None
                e["in_dropped_sources_only"] = bool(
                    ymd and ymd in raw_full and ymd not in kept_full)
            flagged.append({
                "kind": kind, "rec_id": rec_id, "name": rec.get("name"),
                "iso3": rec.get("iso3"),
                "sources_kept": len(CR.relevant_claims(rec)[0]),
                "sources_total": len(rec.get("sources") or []),
                "fields": sorted({e.get("field") for e in parsed}),
                "dates": [e.get("date") for e in parsed],
                "problems": parsed,
            })
    return {
        "generated_by": "chronology_sweep.py (deterministic gate)",
        "population": {"countries": n_country, "admin1_dossiers": n_adm1,
                       "total": n_country + n_adm1},
        "flagged_count": len(flagged),
        "records": flagged,
    }


class SweepError(RuntimeError):
    """Fail-fast sweep error (bad --ids, no credential, cost cap)."""
    pass


def resolve_ids(ids, countries, admin1):
    """Resolve --ids tokens to [(kind, rec_id, rec), ...] exactly.

    Accepts country:<id>, admin1:<id>, exact bare record ids, and -- only
    when the name is unique across both stores -- a record name. Raises
    SweepError on empty/unknown/ambiguous/malformed tokens (never falls
    back, never silently widens). Duplicate resolutions de-duplicated."""
    if ids is None:
        raise SweepError("--ids requires at least one id")
    tokens = [str(t) for t in ids]
    if not tokens or any(not t.strip() for t in tokens):
        raise SweepError("--ids: empty id list/token")
    by_kind = {"country": countries, "admin1": admin1}
    name_hits = {}
    for kind, data in by_kind.items():
        for rid, rec in data.items():
            nm = rec.get("name")
            if nm:
                name_hits.setdefault(str(nm), []).append((kind, rid))
    resolved, seen = [], set()
    for tok in tokens:
        tok = tok.strip()
        hit = None
        if tok.startswith(("country:", "admin1:")):
            kind, _, rid = tok.partition(":")
            if not rid.strip():
                raise SweepError(f"--ids: malformed token {tok!r} (empty id)")
            data = by_kind[kind]
            if rid not in data:
                raise SweepError(
                    f"--ids: unknown {kind} id {rid!r} (from {tok!r})")
            hit = (kind, rid, data[rid])
        else:
            bare = []
            for kind, data in by_kind.items():
                if tok in data:
                    bare.append((kind, tok, data[tok]))
            if len(bare) == 1:
                hit = bare[0]
            elif len(bare) > 1:
                raise SweepError(
                    f"--ids: bare id {tok!r} matches multiple records "
                    f"{[(k, r) for k, r, _ in bare]}; qualify it as "
                    f"country:{tok} or admin1:{tok}")
            else:
                hits = name_hits.get(tok) or []
                if len(hits) == 1:
                    kind, rid = hits[0]
                    hit = (kind, rid, by_kind[kind][rid])
                elif len(hits) > 1:
                    raise SweepError(
                        f"--ids: ambiguous name {tok!r} matches {hits}; "
                        f"use a qualified exact id (country:<id> / "
                        f"admin1:<id>)")
                else:
                    raise SweepError(f"--ids: unknown id/name {tok!r}")
        key = (hit[0], hit[1])
        if key not in seen:
            seen.add(key)
            resolved.append(hit)
    if not resolved:
        raise SweepError("--ids: empty resolution")
    return resolved


def _write_out(path, out):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    return p


def audit_targets(out, countries, admin1, mode, ids=None):
    """Target list for --audit per mode: 'flagged' (compat default) |
    'all' | 'ids'. Raises SweepError on bad --ids."""
    if mode == "ids":
        return resolve_ids(list(ids or []), countries, admin1)
    if mode == "all":
        return dossier_population(countries, admin1)
    targets = []
    for r in out.get("records", []):
        data = countries if r["kind"] == "country" else admin1
        if r["rec_id"] in data:
            targets.append((r["kind"], r["rec_id"], data[r["rec_id"]]))
    return targets


def _audit_summary(audit_records, total_cost):
    # Partition audited records: clean (ok, no findings), advisory_only
    # (ok, findings but none blocking -- the dateline-class precision
    # concerns kept visible for later evidence adjudication), violations
    # (ok, at least one blocking finding), plus the non-ok audit statuses.
    counts = {"clean": 0, "advisory_only": 0, "violations": 0,
              "malformed_reply": 0, "transport_failure": 0,
              "unknown_charge": 0, "local_failure": 0}
    for r in audit_records:
        cat = C.audit_status_category(r.get("info") or {})
        if cat != "ok":
            counts[cat] = counts.get(cat, 0) + 1
        elif r.get("violations"):
            if any(v.get("blocking") for v in r["violations"]):
                counts["violations"] += 1
            else:
                counts["advisory_only"] += 1
        else:
            counts["clean"] += 1
    all_vs = [v for r in audit_records for v in (r.get("violations") or [])]
    return {"total_cost_usd": str(total_cost), "counts": counts,
            "n_audited": len(audit_records),
            "n_blocking_records": sum(
                1 for r in audit_records
                if any(v.get("blocking")
                       for v in (r.get("violations") or []))),
            "n_blocking_findings": sum(1 for v in all_vs if v.get("blocking")),
            "n_advisory_findings": sum(1 for v in all_vs if v.get("advisory"))}


def _audit_mode(out, countries, admin1, mode, ids, max_usd, out_path):
    """PAID semantic audit. Fail fast (SweepError) with no credential.
    Decimal accounting; cap checked before each record; per-record flush.
    Returns (exit_code, summary): nonzero on cap abort, any non-ok audit
    status, or any blocking violation."""
    if not PM.has_credential():
        raise SweepError(
            "no provider credential available (OPENROUTER_KEY unset and "
            "/tmp/.openrouter_key missing); refusing paid audit")
    targets = audit_targets(out, countries, admin1, mode, ids)
    total_cost = Decimal("0")
    cap = Decimal(str(max_usd))
    audit = []
    out["audit"] = {"mode": mode, "target_count": len(targets),
                    "records": audit, "total_cost_usd": "0",
                    "counts": {}, "cap_usd": str(cap)}
    _write_out(out_path, out)
    aborted = False
    for kind, rid, rec in targets:
        if total_cost >= cap:
            aborted = True
            out["audit"]["aborted"] = f"cost_cap_usd:{cap}"
            break
        info = {}
        costs = []

        def _acc(c, _costs=costs):
            _costs.append(Decimal(str(c)))
        parent_ctx = ""
        parent = None
        if kind == "admin1":
            parent = countries.get(rec.get("iso3"))
            parent_ctx = (CR.chronology_parent_context(parent)
                          if parent else "")
        vs = C.chronology_audit_violations(
            rec, rec, _acc, info, parent_ctx, parent_rec=parent)
        rec_cost = sum(costs, Decimal("0"))
        total_cost += rec_cost
        audit.append({"kind": kind, "rec_id": rid, "name": rec.get("name"),
                      "info": info, "violations": vs,
                      "cost_usd": str(rec_cost),
                      "audit_status": C.audit_status_category(info)})
        out["audit"]["total_cost_usd"] = str(total_cost)
        out["audit"]["counts"] = _audit_summary(audit, total_cost)["counts"]
        _write_out(out_path, out)  # per-record flush (partial output survives a cap abort; NO resume: a rerun starts from the first target)
    summary = _audit_summary(audit, total_cost)
    out["audit"].update(summary)
    if aborted:
        out["audit"]["aborted"] = f"cost_cap_usd:{cap}"
    _write_out(out_path, out)
    counts = summary["counts"]
    non_ok = (counts.get("malformed_reply", 0)
              + counts.get("transport_failure", 0)
              + counts.get("unknown_charge", 0)
              + counts.get("local_failure", 0))
    bad = aborted or non_ok > 0 or summary["n_blocking_records"] > 0
    return (1 if bad else 0), summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=(
        "Chronology deterministic sweep; --audit adds the PAID semantic "
        "audit (default: flagged records only; --all: full 831-dossier "
        "population; --ids: exact ids only)."))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--audit", action="store_true",
                    help="run the PAID semantic audit (fail-fast without "
                         "a credential; nonzero on non-ok/blocking/cap)")
    ap.add_argument("--all", action="store_true", dest="audit_all",
                    help="audit exactly the deterministic dossier population")
    ap.add_argument("--ids", nargs="*", default=None,
                    help="exact audit targets: country:ID, admin1:ID, bare "
                         "record id, or a unique record name")
    ap.add_argument("--max-usd", default=str(DEFAULT_MAX_USD),
                    help="hard cap (USD) on total audit spend (default $5)")
    args = ap.parse_args(argv)
    try:
        max_usd = Decimal(str(args.max_usd))
    except InvalidOperation:
        print(f"error: --max-usd {args.max_usd!r} is not a number",
              file=sys.stderr)
        return 2
    if max_usd <= 0:
        print("error: --max-usd must be positive", file=sys.stderr)
        return 2
    countries, admin1 = _load_stores()
    if args.ids is not None:
        # Resolve/validate --ids BEFORE the (slow) deterministic scan so a
        # bad id list fails fast nonzero instead of after minutes of work.
        if args.audit_all:
            print("error: --ids and --all are mutually exclusive",
                  file=sys.stderr)
            return 2
        if len(args.ids) == 0:
            print("error: --ids given with no values (empty id list is "
                  "not the flagged set)", file=sys.stderr)
            return 2
        try:
            resolve_ids(list(args.ids), countries, admin1)
        except SweepError as ex:
            print(f"error: {ex}", file=sys.stderr)
            return 2
    out = run_deterministic(countries, admin1)
    exit_code = 0
    summary = None
    if args.audit or args.audit_all or args.ids is not None:
        if args.ids is not None and args.audit_all:
            print("error: --ids and --all are mutually exclusive",
                  file=sys.stderr)
            return 2
        if args.ids is not None and len(args.ids) == 0:
            print("error: --ids given with no values (empty id list is "
                  "not the flagged set)", file=sys.stderr)
            return 2
        mode = ("ids" if args.ids is not None
                else "all" if args.audit_all else "flagged")
        if mode == "ids":
            try:
                targets = resolve_ids(list(args.ids), countries, admin1)
            except SweepError as ex:
                print(f"error: {ex}", file=sys.stderr)
                return 2
            out["audit_targets"] = [
                {"kind": k, "rec_id": r, "name": rec.get("name")}
                for k, r, rec in targets]
        try:
            exit_code, summary = _audit_mode(
                out, countries, admin1, mode, args.ids, max_usd, args.out)
        except SweepError as ex:
            print(f"error: {ex}", file=sys.stderr)
            _write_out(args.out, out)
            print(f"population={out['population']} "
                  f"flagged={out['flagged_count']} audit_status=FAILED "
                  f"-> {args.out}")
            return 2
    else:
        _write_out(args.out, out)
    pop = out["population"]
    print(f"population={pop} flagged={out['flagged_count']} -> {args.out}")
    if summary is not None:
        c = summary["counts"]
        print(f"audit mode={out['audit'].get('mode')} "
              f"n_audited={summary['n_audited']} "
              f"clean={c.get('clean', 0)} "
              f"advisory_only={c.get('advisory_only', 0)} "
              f"violations={c.get('violations', 0)} "
              f"blocking_records={summary['n_blocking_records']} "
              f"advisory_findings={summary.get('n_advisory_findings', 0)} "
              f"malformed={c.get('malformed_reply', 0)} "
              f"transport_failure={c.get('transport_failure', 0)} "
              f"unknown_charge={c.get('unknown_charge', 0)} "
              f"local_failure={c.get('local_failure', 0)} "
              f"total_cost_usd={summary['total_cost_usd']} "
              f"cap_usd={max_usd} exit={exit_code}")
        if out["audit"].get("aborted"):
            print(f"audit ABORTED: {out['audit']['aborted']}")
    for r in out["records"]:
        print(f"  {r['kind']} {r['name']} ({r['rec_id']}): "
              f"{', '.join(str(d) for d in r['dates'])} fields={r['fields']}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
