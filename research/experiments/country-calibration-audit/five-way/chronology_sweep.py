#!/usr/bin/env python3
"""CASCADE-8 chronology-grounding sweep (deterministic gate; no LLM).

Runs consolidate_record.chronology_grounding_problems over the dossier
population (countries with a dossier summary + ADM1 records with dossier=True
and a summary; 831 records) and writes per-record flags with parsed field /
date / nearest source date plus whether the flagged date exists only in
sources dropped from the writer-visible inventory (quarantine evidence).

--audit (explicit, PAID): additionally calls the cheap-model semantic audit
(dossier_quality_cascade.chronology_audit_violations) over the flagged
records (or --ids) and merges violation verdicts into the output.

Run: python3 chronology_sweep.py [--out PATH] [--audit] [--ids thing]
Default out: /tmp/wcape-forensics/cascade8-sweep.json
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("OPENROUTER_KEY", "dummy")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import consolidate_record as CR  # noqa: E402
import dossier_quality_cascade as C  # noqa: E402

ROOT = HERE.parents[3]
DEFAULT_OUT = Path("/tmp/wcape-forensics/cascade8-sweep.json")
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


def run_deterministic():
    countries = json.loads((ROOT / "data" / "countries.json").read_text(
        encoding="utf-8"))
    admin1 = json.loads((ROOT / "data" / "admin1.json").read_text(
        encoding="utf-8"))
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


def _audit_mode(out, ids):
    """Explicit PAID semantic audit over flagged records (or --ids)."""
    countries = json.loads((ROOT / "data" / "countries.json").read_text(
        encoding="utf-8"))
    admin1 = json.loads((ROOT / "data" / "admin1.json").read_text(
        encoding="utf-8"))
    targets = []
    if ids:
        want = set(ids)
        for kind, data in (("country", countries), ("admin1", admin1)):
            for rid, rec in data.items():
                if rid in want or rec.get("name") in want:
                    targets.append((kind, rid, rec))
    else:
        for r in out.get("records", []):
            data = countries if r["kind"] == "country" else admin1
            targets.append((r["kind"], r["rec_id"], data[r["rec_id"]]))
    audit = []
    total_cost = 0.0

    def _acc(c):
        nonlocal total_cost
        total_cost += float(c)
    for kind, rid, rec in targets:
        info = {}
        vs = C.chronology_audit_violations(rec, rec, _acc, info)
        audit.append({"kind": kind, "rec_id": rid, "name": rec.get("name"),
                      "info": info, "violations": vs})
    out["audit"] = {"total_cost_usd": round(total_cost, 6),
                    "records": audit}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--ids", nargs="*", default=None)
    args = ap.parse_args()
    out = run_deterministic()
    if args.audit:
        out = _audit_mode(out, args.ids)
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    print(f"population={out['population']} flagged={out['flagged_count']} "
          f"-> {p}")
    for r in out["records"]:
        print(f"  {r['kind']} {r['name']} ({r['rec_id']}): "
              f"{', '.join(str(d) for d in r['dates'])} fields={r['fields']}")


if __name__ == "__main__":
    main()
