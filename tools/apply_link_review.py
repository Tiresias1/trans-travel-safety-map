#!/usr/bin/env python3
"""General per-URL verdict applier for data/link_review/ verdicts.

Policy (on_topic-based, general): prune ONLY sources whose verdict
is off-topic (keep is False AND on_topic is False) -- content-
intrinsic off-topicness, safe to apply globally. RETAIN every
on_topic=true source unchanged (keep=true AND keep=false
context_only): an on_topic=true verdict is LGBT-relevant, and a
context_only judgment was made relative to ONE record's
jurisdiction, so it must never prune the source globally from
other records that may be covered. Leave keep=null/on_topic=null
(unverifiable) sources in place for the gate to quarantine. Set
needsIntake=True when a record drops below 2 sources. Maintain
blindSourceSummaries in lockstep ONLY when positionally parallel
to sources. NEVER mutate prose fields (summary/displaySummary/
blindSummary/blindSourceSummaries text) beyond positional pruning.

URL matching reuses apply_links.find() conventions: exact match
first, then prefix match in either direction, after normalizing
trailing fragments (e.g. #gsc.tab=0, #docCont) away.

Record keys: data/countries.json is keyed by ISO3, data/admin1.json
by ADM1 id (each record also carries iso3/name).

Modes:
  --dry-run (default): compute + write scope report only, no data writes.
  --apply: atomically (tmp + os.replace) write pruned data files.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REVIEW_DIR = ROOT / "data" / "link_review"
DEFAULT_SCOPE_OUT = Path("/tmp/wcape-forensics/apply-scope.json")

# --- URL helpers -----------------------------------------------------------

def normalize_url(url):
    """Strip trailing fragment (#gsc.tab=0, #docCont, ...) for matching."""
    if not isinstance(url, str):
        return url
    return url.split("#", 1)[0]


def find_verdict(url, verdict_map):
    """apply_links.find() conventions over a {url: verdict} map:
    exact (normalized) match first, then prefix either direction.
    Returns the verdict dict or None. Longest prefix wins on ties of
    direction so the most specific verdict is preferred."""
    if not url:
        return None
    nurl = normalize_url(url)
    for vu, v in verdict_map.items():
        if normalize_url(vu) == nurl:
            return v
    best = None
    best_len = -1
    for vu, v in verdict_map.items():
        nvu = normalize_url(vu)
        if nvu.startswith(nurl) or nurl.startswith(nvu):
            if len(nvu) > best_len:
                best, best_len = v, len(nvu)
    return best


def source_url(source):
    return str(source.get("url", "") or "") if isinstance(source, dict) \
        else str(source or "")


def load_verdicts(review_dir=None):
    """{url: verdict} from data/link_review/*.json, excluding _*.json."""
    d = Path(review_dir) if review_dir is not None else DEFAULT_REVIEW_DIR
    verdicts = {}
    if not d.is_dir():
        return verdicts
    for f in sorted(d.glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(v, dict) and v.get("url"):
            verdicts[str(v["url"])] = v
    return verdicts


# --- Distinctive-token prose heuristic ------------------------------------

# Common capitalized words that are not distinctive proper nouns:
# sentence openers, months/weekdays, and generic dossier vocabulary.
_TOKEN_STOP = {
    "the", "this", "that", "these", "those", "there", "their", "they",
    "then", "than", "when", "where", "while", "which", "with", "from",
    "under", "over", "after", "before", "between", "against", "into",
    "upon", "per", "via", "and", "but", "for", "not", "are", "was",
    "were", "has", "have", "had", "had", "its", "it", "in", "on", "at",
    "to", "of", "an", "a", "as", "is", "be", "by", "or", "no", "one",
    "two", "first", "second", "third",
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday",
    "court", "law", "legal", "government", "national", "state",
    "states", "country", "countries", "report", "rights", "people",
    "new", "more", "other", "many", "most", "every", "all", "also",
    "however", "according", "including", "about", "during", "since",
    "until", "within", "across", "along",
    "department", "province", "page", "times", "human", "news",
    "report", "reports", "act", "part",
}
_CAP_TOKEN = re.compile(
    r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿā-ž]+(?:-[A-ZÀ-ÖØ-Þa-zà-öø-ÿā-ž]+)+"
    r"|\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿā-ž]{2,}\b")


def distinctive_tokens(text, exclude=()):
    """Proper-noun-like tokens (capitalized, >=3 chars) in `text`,
    minus stopwords and `exclude` (lowercased match), order-preserved
    and de-duplicated (case-insensitively)."""
    excluded = {str(e).lower() for e in exclude}
    out, seen = [], set()
    for tok in _CAP_TOKEN.findall(str(text or "")):
        low = tok.lower()
        if low in _TOKEN_STOP or low in excluded or low in seen:
            continue
        seen.add(low)
        out.append(tok)
    return out


def prose_references_pruned(rec, pruned_sources):
    """Heuristic regeneration-need flag: True iff any distinctive
    proper-noun token from a pruned source's title/summary appears
    (word-boundary, case-insensitive) in the record's prose fields
    summary/displaySummary/blindSummary. Tokens naming the record
    itself are excluded (prose always mentions its own jurisdiction)."""
    prose = "\n".join(str(rec.get(f, "") or "")
                      for f in ("summary", "displaySummary", "blindSummary"))
    if not prose:
        return False, []
    exclude = set(re.findall(r"[^\W\d_]+", str(rec.get("name") or ""),
                             flags=re.UNICODE))
    matched = []
    for s in pruned_sources:
        text = " ".join(str(s.get(k, "") or "") if isinstance(s, dict)
                        else str(s or "") for k in ("title", "summary"))
        for tok in distinctive_tokens(text, exclude=exclude):
            if tok.lower() in {m.lower() for m in matched}:
                continue
            if re.search(r"\b" + re.escape(tok) + r"\b", prose,
                         flags=re.IGNORECASE):
                matched.append(tok)
    return bool(matched), matched


# --- Core plan / apply ------------------------------------------------------

def is_off_topic_verdict(verdict) -> bool:
    """Content-intrinsic off-topic: keep is False AND on_topic is False.
    Only this combination is pruned globally."""
    return (isinstance(verdict, dict)
            and verdict.get("keep") is False
            and verdict.get("on_topic") is False)


def is_on_topic_verdict(verdict) -> bool:
    """Authoritative on-topic verdict (on_topic is True), whether
    keep=true or keep=false context_only. Retained, never pruned."""
    return isinstance(verdict, dict) and verdict.get("on_topic") is True


def _classify(rec, verdict_map):
    """Partition sources into pruned/kept_reviewed/unverifiable/unreviewed.

    pruned:          off-topic only (keep False AND on_topic False)
    kept_reviewed:   retained reviewed sources (on_topic=true --
                     keep=true or context_only -- plus legacy
                     keep=true without an on_topic field)
    unverifiable:    keep=null or on_topic=null (left in place)
    unreviewed:      no verdict / verdict with neither field"""
    srcs = rec.get("sources") or []
    pruned, kept_reviewed, unverifiable, unreviewed = [], [], [], []
    for s in srcs:
        v = find_verdict(source_url(s), verdict_map)
        if v is None or ("keep" not in v and "on_topic" not in v):
            unreviewed.append(s)
        elif is_off_topic_verdict(v):
            pruned.append(s)
        elif is_on_topic_verdict(v):
            kept_reviewed.append(s)
        elif v.get("keep") is None or v.get("on_topic") is None:
            unverifiable.append(s)
        elif v.get("keep") is True:
            kept_reviewed.append(s)
        else:
            unreviewed.append(s)
    return pruned, kept_reviewed, unverifiable, unreviewed


def record_entry(key, kind, rec, verdict_map):
    """Scope entry for one record, or None if it carries no reviewed URL.
    Does not mutate `rec`."""
    if not isinstance(rec.get("sources"), list):
        return None
    pruned, kept_reviewed, unverifiable, _unrev = _classify(rec, verdict_map)
    if not (pruned or kept_reviewed or unverifiable):
        return None
    before = len(rec["sources"])
    after = before - len(pruned)
    flag, matched = prose_references_pruned(rec, pruned) if pruned \
        else (False, [])
    blind = rec.get("blindSourceSummaries")
    context_only_retained = [
        s for s in kept_reviewed
        if (find_verdict(source_url(s), verdict_map) or {}).get("keep")
        is False]
    return {
        "key": key,
        "kind": kind,
        "name": rec.get("name"),
        "pruned_urls": [source_url(s) for s in pruned],
        "kept_reviewed_urls": [source_url(s) for s in kept_reviewed],
        "retained_context_only_urls": [source_url(s)
                                        for s in context_only_retained],
        "retained_on_topic_urls": [
            source_url(s) for s in kept_reviewed
            if is_on_topic_verdict(
                find_verdict(source_url(s), verdict_map))],
        "unverifiable_urls": [source_url(s) for s in unverifiable],
        "sources_before": before,
        "sources_after": after,
        "needsIntake": True if after < 2 else bool(rec.get("needsIntake", False)),
        "blind_parallel": isinstance(blind, list) and len(blind) == before,
        "prose_references_pruned": flag,
        "prose_matched_tokens": matched,
    }


def build_scope(countries, admin1, verdict_map):
    """Full scope report dict (no mutation)."""
    records = []
    for key, rec in (countries or {}).items():
        e = record_entry(key, "country", rec, verdict_map)
        if e:
            records.append(e)
    for key, rec in (admin1 or {}).items():
        e = record_entry(key, "admin1", rec, verdict_map)
        if e:
            records.append(e)
    records.sort(key=lambda e: (e["kind"], str(e["key"])))
    unverifiable_carriers = {}
    retained_on_topic_carriers = {}
    retained_context_only_carriers = {}
    for e in records:
        for u in e["unverifiable_urls"]:
            unverifiable_carriers.setdefault(u, []).append(
                {"key": e["key"], "kind": e["kind"], "name": e["name"]})
        for u in e["retained_on_topic_urls"]:
            retained_on_topic_carriers.setdefault(u, []).append(
                {"key": e["key"], "kind": e["kind"], "name": e["name"]})
        for u in e["retained_context_only_urls"]:
            retained_context_only_carriers.setdefault(u, []).append(
                {"key": e["key"], "kind": e["kind"], "name": e["name"]})
    affected_by_kind = {k: sum(1 for e in records
                               if e["kind"] == k and e["pruned_urls"])
                        for k in ("country", "admin1")}
    totals = {
        "policy": "prune keep=false AND on_topic=false only; "
                  "retain on_topic=true (keep or context_only); "
                  "leave on_topic=null in place",
        "records_carrying_reviewed": len(records),
        "records_affected": sum(1 for e in records if e["pruned_urls"]),
        "records_affected_by_kind": affected_by_kind,
        "sources_pruned": sum(len(e["pruned_urls"]) for e in records),
        "sources_pruned_by_kind": {
            k: sum(len(e["pruned_urls"]) for e in records
                   if e["kind"] == k)
            for k in ("country", "admin1")},
        "records_retaining_context_only": sum(
            1 for e in records if e["retained_context_only_urls"]),
        "sources_retained_context_only": sum(
            len(e["retained_context_only_urls"]) for e in records),
        "unique_context_only_urls_retained":
            len(retained_context_only_carriers),
        "records_retaining_on_topic": sum(
            1 for e in records if e["retained_on_topic_urls"]),
        "sources_retained_on_topic": sum(
            len(e["retained_on_topic_urls"]) for e in records),
        "records_below_2_after": sum(1 for e in records
                                     if e["sources_after"] < 2),
        "records_lt2": sum(1 for e in records if e["sources_after"] < 2),
        "records_carrying_unverifiable": sum(
            1 for e in records if e["unverifiable_urls"]),
        "unverifiable_urls": len(unverifiable_carriers),
        "records_prose_references_pruned": sum(
            1 for e in records if e["prose_references_pruned"]),
        "verdicts_loaded": len(verdict_map),
    }
    return {
        "records": records,
        "totals": totals,
        "unverifiable_carriers": unverifiable_carriers,
        # records carrying each unverifiable URL (alias view)
        "records_carrying_unverifiable_urls": unverifiable_carriers,
        "retained_on_topic_carriers": retained_on_topic_carriers,
        "retained_context_only_carriers": retained_context_only_carriers,
    }


def apply_record(rec, verdict_map):
    """Mutate one record in place per policy; return its scope entry
    (computed from the pre-mutation state) or None if unreviewed.
    Prose fields are never touched; kept sources (keep=true AND
    on_topic=true context_only) are retained byte-identical
    (no summary rewriting)."""
    # Key/kind are filled in by caller-visible wrapper below; here we
    # only need mutation semantics. Entry built by record_entry().
    if not isinstance(rec.get("sources"), list):
        return False
    srcs = rec["sources"]
    pruned, _k, _u, _un = _classify(rec, verdict_map)
    if not (pruned or _k or _u):
        return False
    if pruned:
        pruned_ids = {id(s) for s in pruned}
        kept = [s for s in srcs if id(s) not in pruned_ids]
        blind = rec.get("blindSourceSummaries")
        if isinstance(blind, list) and len(blind) == len(srcs):
            kept_blind = [b for s, b in zip(srcs, blind)
                          if id(s) not in pruned_ids]
            if len(kept_blind) == len(kept):
                rec["blindSourceSummaries"] = kept_blind
        rec["sources"] = kept
        if len(kept) < 2:
            rec["needsIntake"] = True
    return True


def apply_all(countries, admin1, verdict_map):
    """Apply to every record in both collections (in place)."""
    changed = 0
    for coll in (countries, admin1):
        for rec in (coll or {}).values():
            if apply_record(rec, verdict_map):
                changed += 1
    return changed


def _atomic_write(path, obj):
    p = Path(path)
    t = p.with_suffix(".json.tmp")
    t.write_text(json.dumps(obj, ensure_ascii=False, indent=1),
                 encoding="utf-8")
    os.replace(t, p)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="compute scope only (default; no data writes)")
    ap.add_argument("--apply", action="store_true",
                    help="write pruned data files atomically")
    ap.add_argument("--review-dir", default=None)
    ap.add_argument("--countries", default=str(ROOT / "data/countries.json"))
    ap.add_argument("--admin1", default=str(ROOT / "data/admin1.json"))
    ap.add_argument("--scope-out", default=str(DEFAULT_SCOPE_OUT))
    args = ap.parse_args(argv)
    apply_mode = bool(args.apply) and not args.dry_run

    verdict_map = load_verdicts(args.review_dir)
    countries = json.loads(Path(args.countries).read_text(encoding="utf-8"))
    admin1 = json.loads(Path(args.admin1).read_text(encoding="utf-8"))

    scope = build_scope(countries, admin1, verdict_map)
    t = scope["totals"]

    if apply_mode:
        apply_all(countries, admin1, verdict_map)
        _atomic_write(args.countries, countries)
        _atomic_write(args.admin1, admin1)

    if args.scope_out:
        sp = Path(args.scope_out)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(scope, ensure_ascii=False, indent=1),
                      encoding="utf-8")

    mode = "APPLY" if apply_mode else "DRY-RUN (no data writes)"
    print(f"apply_link_review [{mode}] verdicts={t['verdicts_loaded']}")
    print(f"records carrying reviewed URLs: {t['records_carrying_reviewed']}")
    print(f"records affected (will prune >=1): {t['records_affected']}")
    print(f"sources pruned (on_topic=false only): {t['sources_pruned']}")
    print(f"records affected by kind: {t['records_affected_by_kind']}")
    print(f"sources retained context_only (on_topic=true): "
          f"{t['sources_retained_context_only']} instances / "
          f"{t['unique_context_only_urls_retained']} URLs")
    print(f"records <2 sources after: {t['records_below_2_after']}")
    print(f"records carrying unverifiable: {t['records_carrying_unverifiable']}")
    print(f"records prose_references_pruned=true: "
          f"{t['records_prose_references_pruned']}")
    for url, carriers in sorted(scope["unverifiable_carriers"].items()):
        keys = ", ".join(f"{c['kind']}:{c['key']} ({c['name']})"
                         for c in carriers)
        print(f"unverifiable {url} -> {keys}")
    if args.scope_out:
        print(f"scope report -> {args.scope_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
