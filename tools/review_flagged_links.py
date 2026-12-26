#!/usr/bin/env python3
"""Per-link review driver over the source-relevance flagged set.

README stage 2: ONE agent (one LLM call) per link — never a batch. This
driver regenerates data/source_relevance_flagged.json (tools/
sweep_source_relevance.py) unless --no-sweep, then reviews each unique
flagged URL exactly once via tools/review_link.py, writing
data/link_review/<sha256(url)[:16]>.json. Sequential by default;
--workers N (1..4) runs independent single-link calls in parallel —
parallelism is across links, never batching links into one call.

Idempotent/resumable: existing verdict files are skipped unless
--force. Spend is summed from returned usage costs (null costs are
reported as unknown, never guessed) and persisted in
data/link_review/_summary.json. NO record mutation: verdicts are
advisory until an applier lands them (floor fixes in apply_links.py /
audit_relevance_results.py; gates in consolidate_record.py / cascade).

Usage:
  python3 tools/review_flagged_links.py [--workers 1-4] [--limit N]
      [--force] [--no-sweep] [--dry-run] [--only-unverifiable]

--only-unverifiable re-reviews ONLY URLs whose existing verdict in
review_dir has keep=null (overwriting those files); keep/context_only
verdicts are left untouched and merely re-tallied into _summary.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import review_link as RL
import sweep_source_relevance as SWEEP
import source_relevance as SR

ROOT = Path(__file__).resolve().parent.parent
REVIEW_DIR = ROOT / "data" / "link_review"
FLAGGED = ROOT / "data" / "source_relevance_flagged.json"


def contexts_from_flagged(rows):
    """{url: {title, summary, examples:[{kind,id,name}]}} (first instance
    wins for title/summary; all examples retained)."""
    ctx = {}
    for r in rows:
        c = ctx.setdefault(r["url"], {
            "title": r.get("title") or "", "summary": r.get("summary") or "",
            "examples": []})
        if not c["title"] and r.get("title"):
            c["title"] = r["title"]
        if not c["summary"] and r.get("summary"):
            c["summary"] = r["summary"]
        ex = {"kind": r["kind"], "id": r["id"], "name": r.get("name")}
        if ex not in c["examples"]:
            c["examples"].append(ex)
    return ctx


def review_one(url, ctx, model=RL.MODEL, caller=None, fetch=True,
               fetched_dir=RL.FETCHED):
    ex = ctx["examples"][0] if ctx["examples"] else {}
    iso3 = ""
    if ex.get("kind") == "country":
        iso3 = str(ex.get("id") or "")
    return RL.review_link(
        url, title=ctx["title"], summary=ctx["summary"],
        name=str(ex.get("name") or ""), iso3=iso3,
        record_summary="", model=model, caller=caller, fetch=fetch,
        fetched_dir=fetched_dir)


def _write_verdict(path, verdict, ctx):
    doc = dict(verdict)
    doc["examples"] = ctx["examples"]
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


def _is_unverifiable_verdict_file(path) -> bool:
    """True iff `path` is an existing verdict file with keep=null."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return False
    return isinstance(doc, dict) and "keep" in doc and doc.get("keep") is None


def run(rows, review_dir=REVIEW_DIR, workers=1, limit=None, force=False,
        model=RL.MODEL, caller=None, dry_run=False, fetch=True,
        fetched_dir=RL.FETCHED, only_unverifiable=False):
    """Review unique flagged URLs. Returns a summary dict (also persisted
    to _summary.json unless dry_run). With only_unverifiable=True, only
    URLs whose existing verdict has keep=null are re-reviewed
    (overwritten); resolved verdicts are skipped and re-tallied."""
    review_dir = Path(review_dir)
    ctxs = contexts_from_flagged(rows)
    urls = sorted(ctxs)
    if limit:
        urls = urls[:limit]
    selected_unverifiable = []
    if only_unverifiable:
        selected_unverifiable = [
            u for u in urls
            if _is_unverifiable_verdict_file(
                review_dir / f"{RL.cache_key(u)}.json")]
    if dry_run:
        if only_unverifiable:
            return {"dry_run": True, "only_unverifiable": True,
                    "would_review": selected_unverifiable,
                    "already_done": [u for u in urls
                                     if u not in selected_unverifiable
                                     and (review_dir / f"{RL.cache_key(u)}.json").exists()]}
        return {"dry_run": True, "would_review": urls,
                "already_done": [u for u in urls
                                 if (review_dir / f"{RL.cache_key(u)}.json").exists()]}
    review_dir.mkdir(parents=True, exist_ok=True)
    if only_unverifiable:
        todo = list(selected_unverifiable)
        selected_set = set(todo)
        skipped = [u for u in urls if u not in selected_set]
    else:
        todo, skipped = [], []
        for u in urls:
            p = review_dir / f"{RL.cache_key(u)}.json"
            if p.exists() and not force:
                skipped.append(u)
            else:
                todo.append(u)
    done, failed, spend_total, spend_unknown = [], {}, 0.0, 0
    # keep/drop/context_only/unverifiable are distinct outcomes.
    # Unverifiable (keep=null, poisoned/unusable cache) is persisted like
    # any verdict but must never be tallied — or later pruned — as a drop.
    counts = {"keep": 0, "drop": 0, "context_only": 0, "unverifiable": 0}

    def _tally(v):
        if v.get("keep") is None:
            counts["unverifiable"] += 1
        elif v.get("context_only"):
            counts["context_only"] += 1
        elif v.get("keep") is False or v.get("on_topic") is False:
            counts["drop"] += 1
        elif v.get("keep") is True:
            counts["keep"] += 1
        else:
            counts["drop"] += 1

    def _one(u):
        v = review_one(u, ctxs[u], model=model, caller=caller, fetch=fetch,
                       fetched_dir=fetched_dir)
        _write_verdict(review_dir / f"{RL.cache_key(u)}.json", v, ctxs[u])
        return u, v

    def _record(u, get):
        nonlocal spend_total, spend_unknown
        try:
            _, v = get()
            done.append(u)
            _tally(v)
            if v.get("spend") is None:
                spend_unknown += 1
            else:
                spend_total += float(v["spend"])
        except Exception as e:  # per-link failure never aborts the wave
            failed[u] = f"{type(e).__name__}: {e}"

    if workers > 1 and len(todo) > 1:
        with ThreadPoolExecutor(max_workers=min(workers, 4)) as pool:
            futs = {pool.submit(_one, u): u for u in todo}
            for fut in as_completed(futs):
                _record(futs[fut], fut.result)
    else:
        for u in todo:
            _record(u, lambda u=u: _one(u))
    for u in skipped:  # tally pre-existing verdicts too (read-only)
        try:
            _tally(json.loads((review_dir / f"{RL.cache_key(u)}.json")
                              .read_text(encoding="utf-8")))
        except Exception:
            pass
    summary = {"total_urls": len(urls), "reviewed_now": len(done),
               "only_unverifiable": bool(only_unverifiable),
               "selected_unverifiable": len(selected_unverifiable),
               "skipped_existing": len(skipped), "failed": failed,
               **counts, "failures": len(failed),
               "spend_usd": round(spend_total, 6) if not spend_unknown else None,
               "spend_known_usd": round(spend_total, 6),
               "spend_unknown_count": spend_unknown, "model": model}
    (review_dir / "_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-sweep", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cache-only", action="store_true",
                    help="never fetch uncached URLs (cache-only reviews)")
    ap.add_argument("--only-unverifiable", action="store_true",
                    help="re-review ONLY URLs whose existing verdict has "
                         "keep=null (overwrite them); leave resolved "
                         "verdicts untouched")
    ap.add_argument("--model", default=RL.MODEL)
    args = ap.parse_args(argv)
    if args.workers < 1 or args.workers > 4:
        ap.error("--workers must be 1..4 (one call per link; parallelism is across links only)")
    if not args.no_sweep:
        print("sweep: regenerating flagged set", flush=True)
        countries = json.loads((ROOT / "data/countries.json")
                               .read_text(encoding="utf-8"))
        admin1 = json.loads((ROOT / "data/admin1.json")
                            .read_text(encoding="utf-8"))
        doc = SWEEP.sweep(countries, admin1)
        tmp = FLAGGED.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({**doc, "counts": doc.get("counts") or {
            "instances": doc["instance_count"],
            "unique_urls": doc["unique_url_count"],
            "flagged_urls_total": len(doc["flagged_urls"])}}
            , ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(FLAGGED)
        rows = doc["instances"]
        print(f"sweep: {doc['instance_count']} instances / "
              f"{doc['unique_url_count']} unique urls", flush=True)
    else:
        rows = json.loads(FLAGGED.read_text(encoding="utf-8"))["instances"]
    summary = run(rows, workers=args.workers, limit=args.limit,
                  force=args.force, model=args.model, dry_run=args.dry_run,
                  fetch=not args.cache_only,
                  only_unverifiable=args.only_unverifiable)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
