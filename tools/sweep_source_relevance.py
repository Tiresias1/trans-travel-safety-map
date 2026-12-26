#!/usr/bin/env python3
"""Port of the forensic sweep3.py (corrected v3 vocabulary): flag dossier
sources with zero trans/LGBT vocabulary hits in url+title+summary.

Writes data/source_relevance_flagged.json (deterministic: records sorted
by kind/id, instances in stored source order) with per-instance rows for
countries + dossier ADM1 records only — the user-visible population
(non-dossier bare inherited URLs are excluded, per the forensic report),
plus a per-URL summary. Read-only against data/*.json.

Usage: python3 tools/sweep_source_relevance.py [--out PATH]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import source_relevance as SR

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "source_relevance_flagged.json"


def _has_summary(s) -> bool:
    return isinstance(s, dict) and len((s.get("summary") or "").strip()) >= 20


def sweep(countries, admin1):
    """Flagged dossier instances + unique-URL rollup (pure; testable)."""
    rows = []
    urls = {}
    pops = [("country", countries),
            ("adm1_dossier", {k: v for k, v in admin1.items()
                              if v.get("dossier")})]
    for kind, coll in pops:
        for rid in sorted(coll):
            rec = coll[rid]
            for s in rec.get("sources") or []:
                url = SR.source_url(s)
                hit = SR.has_trans_vocab(SR.source_text(s))
                u = urls.setdefault(url, {"n": 0, "hit_any": False,
                                          "has_summary": False,
                                          "examples": []})
                u["n"] += 1
                u["hit_any"] = u["hit_any"] or hit
                if _has_summary(s):
                    u["has_summary"] = True
                if len(u["examples"]) < 3:
                    u["examples"].append({"kind": kind, "id": rid,
                                          "name": rec.get("name")})
                if not hit and _has_summary(s):
                    rows.append({
                        "kind": kind, "id": rid, "name": rec.get("name"),
                        "url": url,
                        "title": s.get("title") if isinstance(s, dict) else None,
                        "summary": s.get("summary") if isinstance(s, dict) else None,
                        "has_trans_vocab": False,
                    })
    flagged_urls = [{"url": url, **u} for url, u in sorted(urls.items())
                    if not u["hit_any"] and u["has_summary"]]
    return {
        "vocab": "corrected v3 (tools/source_relevance.py)",
        "instance_count": len(rows),
        "unique_url_count": len({r["url"] for r in rows}),
        "instances": rows,
        "flagged_urls": flagged_urls,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()
    countries = json.loads((ROOT / "data/countries.json")
                           .read_text(encoding="utf-8"))
    admin1 = json.loads((ROOT / "data/admin1.json")
                        .read_text(encoding="utf-8"))
    doc = sweep(countries, admin1)
    doc["counts"] = {"instances": doc["instance_count"],
                     "unique_urls": doc["unique_url_count"],
                     "flagged_urls_total": len(doc["flagged_urls"])}
    tmp = args.out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(args.out)
    print(f"flagged instances={doc['instance_count']} "
          f"unique_urls={doc['unique_url_count']} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
