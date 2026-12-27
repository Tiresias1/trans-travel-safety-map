#!/usr/bin/env python3
"""General per-URL verdict applier for data/link_review/ verdicts.

Policy (on_topic-based, general): prune ONLY sources whose verdict
is off-topic (keep is False AND on_topic is False) -- content-
intrinsic off-topicness, safe to apply globally. RETAIN every
on_topic=true source (keep=true AND keep=false context_only): an
on_topic=true verdict is LGBT-relevant, and a context_only judgment
was made relative to ONE record's jurisdiction, so it must never
prune the source globally from other records that may be covered.
Leave keep=null/on_topic=null (unverifiable) sources in place for
the gate to quarantine. Set needsIntake=True when a record drops
below 2 sources. Maintain blindSourceSummaries in lockstep ONLY
when positionally parallel to sources. NEVER mutate prose fields
(summary/displaySummary/blindSummary/blindSourceSummaries text)
beyond positional pruning and the parallel-blind re-derivation below.

Verified-correction propagation (CASCADE-6 evidence-quality): for a
RETAINED source (keep=true OR on_topic=true) whose verdict carries a
non-empty rewritten_summary that materially differs from the stored
source summary (a corrected number/date/name/status/attribution, an
unsupported claim removed, or a material fact supplied), UPDATE
sources[].summary to rewritten_summary, and re-derive the parallel

FULL-TEXT GATE (propaganda safety): a rewritten_summary -- and a
restore-from-baseline reversal -- propagates ONLY from a
full-text-verified verdict: the verdict carries the new-schema
`text_truncated` field AND `text_truncated is False` (the whole
page/PDF body was reviewed). Legacy verdicts lacking the field,
and verdicts with `text_truncated=True`, NEVER propagate
corrections and never trigger a restore: their summaries/negatives
may be truncation artifacts (rewordings, missing late-page facts),
and propagating them would lose accurate stored info and churn
records en masse. Pruning by on_topic=false and unverifiable
handling are unchanged by this gate (legacy off-topic verdicts
still prune; unverifiable sources stay in place).

--only-urls <file>: one URL per line (normalized matching, same
conventions as find_verdict). When given, pruning, propagation
and restore affect ONLY matching URLs; every other record/URL is
untouched (no scope entry, no mutation).

EXACT-MATCH RULE for propagation/restore: a correction (or a
restore-from-baseline reversal) propagates ONLY when the verdict
URL equals the stored (or baseline) source URL under normalized
exact match. Prefix matching (find_verdict) remains ONLY for
pruning/classification: a specific verdict (e.g. a country page)
that prefix-matches a stored root URL must never stamp its
specific text onto the root-URL carriers.
blindSourceSummaries entry from the corrected summary via the
established neutralization (harness.neutralize, the canonical home
also aliased by consolidate/dossier_quality_cascade paths) -- NEVER a
raw copy, since rewritten_summary may carry identity terms. Only
positionally-parallel blind entries are updated; a None/non-parallel
blindSourceSummaries is left for downstream regeneration to re-derive.
Affected records are flagged (corrections_applied + per-URL list in
the scope report) so dossiers referencing the changed facts can be
regenerated and blind payloads rerated. Visible prose
(summary/displaySummary/blindSummary) is never touched here.

Restore: --restore-from-baseline (default ref 2a4bb607, the pre-CASCADE-6
baseline) re-inserts a previously pruned source -- recovered read-only
via `git show <ref>:data/countries.json|admin1.json` -- when a current
verdict reverses it to on_topic=true, re-deriving its parallel blind
entry by the same neutralization. General: any URL/record key.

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
import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REVIEW_DIR = ROOT / "data" / "link_review"
DEFAULT_SCOPE_OUT = Path("/tmp/wcape-forensics/apply-scope.json")
DEFAULT_BASELINE_REF = "2a4bb607"
FIVE_WAY_DIR = (ROOT / "research" / "experiments" / "country-calibration-audit"
                / "five-way")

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


def find_verdict_exact(url, verdict_map):
    """EXACT normalized-URL verdict lookup (propagation/restore only):
    returns the verdict whose URL equals `url` after fragment
    normalization, else None. NEVER prefix-matches -- a longer
    specific verdict URL must not hit a stored root URL (and vice
    versa). Pruning keeps using find_verdict's prefix conventions."""
    if not url:
        return None
    nurl = normalize_url(url)
    for vu, v in (verdict_map or {}).items():
        if normalize_url(vu) == nurl:
            return v
    return None


def is_full_text_verified(verdict) -> bool:
    """True iff `verdict` is a new-schema verdict whose FULL text was
    reviewed: it carries the `text_truncated` field and the field is
    exactly False. Legacy verdicts without the field, and verdicts
    with text_truncated=True, are NOT full-text-verified and must
    never propagate corrections / restores (see module docstring)."""
    return (isinstance(verdict, dict)
            and "text_truncated" in verdict
            and verdict.get("text_truncated") is False)


def load_only_urls(path):
    """{normalized_url} from a one-URL-per-line file (blank lines and
    `#` comment lines ignored)."""
    out = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        u = line.strip()
        if u and not u.startswith("#"):
            out.add(normalize_url(u))
    return out


def _url_in_scope(url, only_urls) -> bool:
    """--only-urls membership with find_verdict conventions: exact
    normalized match, then prefix in either direction. None scope
    means every URL is in scope."""
    if only_urls is None:
        return True
    nurl = normalize_url(url)
    if not nurl:
        return False
    for ou in only_urls:
        nou = normalize_url(ou)
        if nou == nurl or nou.startswith(nurl) or nurl.startswith(nou):
            return True
    return False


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


def _classify(rec, verdict_map, only_urls=None):
    """Partition sources into pruned/kept_reviewed/unverifiable/unreviewed.

    pruned:          off-topic only (keep False AND on_topic False)
    kept_reviewed:   retained reviewed sources (on_topic=true --
                     keep=true or context_only -- plus legacy
                     keep=true without an on_topic field)
    unverifiable:    keep=null or on_topic=null (left in place)
    unreviewed:      no verdict / verdict with neither field
    Sources outside `only_urls` (when given) are always unreviewed:
    untouched, no entry."""
    srcs = rec.get("sources") or []
    pruned, kept_reviewed, unverifiable, unreviewed = [], [], [], []
    for s in srcs:
        if not _url_in_scope(source_url(s), only_urls):
            unreviewed.append(s)
            continue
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


def _materially_differs(new, old) -> bool:
    """True iff `new` is a non-empty summary that materially differs
    from `old`: normalized text differs beyond whitespace/case/
    punctuation-only restyling. Token-set Jaccard <0.85 or any
    number/date-token change counts as material (the Issue-1
    pattern: corrected figures, removed unsupported claims)."""
    def norm(s):
        return re.sub(r"[^a-z0-9 ]+", " ", str(s or "").lower())
    def toks(s):
        return set(norm(s).split())
    n_new, n_old = norm(new).strip(), norm(old).strip()
    if not n_new or n_new == n_old:
        return False
    tn, to = toks(new), toks(old)
    if not (tn and to):
        return True
    jac = len(tn & to) / len(tn | to)
    nums_n = set(re.findall(r"\d[\d,.%]*", str(new or "")))
    nums_o = set(re.findall(r"\d[\d,.%]*", str(old or "")))
    return jac < 0.85 or nums_n != nums_o


def _load_neutralize():
    """harness.neutralize (canonical home) loaded by path; None when the
    five-way tree is unavailable (callers then leave blind for regen)."""
    try:
        sys.path.insert(0, str(FIVE_WAY_DIR))
        import harness as _H  # noqa: WPS433 (path-loaded canonical module)
        return _H.neutralize
    except Exception:
        return None


def derive_blind_summary(text, rec, neutralize=None):
    """Blind mirror of one corrected source summary via the ESTABLISHED
    neutralization (harness.neutralize) -- never a raw copy. `rec`
    supplies name/iso3; parent name falls back to the record name for
    country records. Returns None when no neutralizer is available."""
    fn = neutralize or _load_neutralize()
    if fn is None:
        return None
    name = str(rec.get("name") or "")
    iso3 = str(rec.get("iso3") or "")
    parent = str(rec.get("parentName") or rec.get("name") or "")
    try:
        out = fn(str(text or ""), name, iso3, parent)
    except TypeError:
        out = fn(str(text or ""), name, iso3, parent,
                 (), ())
    return out or None


def pending_corrections(rec, verdict_map, only_urls=None):
    """Retained sources whose non-empty rewritten_summary materially
    differs from the stored summary: [(source, verdict), ...].
    Retained = keep=true OR on_topic=true (never a pruned/dropped
    source, never unverifiable). FULL-TEXT GATE: only
    full-text-verified verdicts (`text_truncated` present and False)
    propagate -- legacy/truncated verdicts are skipped by design.
    EXACT-MATCH: the verdict URL must equal the stored source URL
    (normalized); prefix matches never propagate."""
    out = []
    for s in (rec.get("sources") or []):
        if not _url_in_scope(source_url(s), only_urls):
            continue
        v = find_verdict_exact(source_url(s), verdict_map)
        if v is None or not is_full_text_verified(v):
            continue
        if not (v.get("keep") is True or v.get("on_topic") is True):
            continue
        rw = v.get("rewritten_summary")
        if not (isinstance(rw, str) and rw.strip()):
            continue
        if isinstance(s, dict) and _materially_differs(rw, s.get("summary")):
            out.append((s, v))
    return out


def record_entry(key, kind, rec, verdict_map, only_urls=None):
    """Scope entry for one record, or None if it carries no reviewed URL.
    Does not mutate `rec`. With `only_urls`, only records carrying a
    matching URL get an entry (others untouched)."""
    if not isinstance(rec.get("sources"), list):
        return None
    pruned, kept_reviewed, unverifiable, _unrev = _classify(
        rec, verdict_map, only_urls=only_urls)
    corrections = pending_corrections(rec, verdict_map,
                                      only_urls=only_urls)
    if not (pruned or kept_reviewed or unverifiable or corrections):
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
        # CASCADE-6 corrections: retained sources whose stored summary
        # will be replaced by verdict.rewritten_summary on --apply.
        # Downstream: regen dossiers referencing changed facts + rerate
        # changed blind payloads for every record flagged here.
        "corrections_applied": bool(corrections),
        "corrections_pending_urls": [source_url(s) for s, _v in corrections],
        "corrections_applied_urls": [source_url(s) for s, _v in corrections],
    }


def build_scope(countries, admin1, verdict_map, only_urls=None):
    """Full scope report dict (no mutation). With `only_urls`, scoped
    to records carrying a matching URL; report also carries
    `only_urls` (normalized, sorted) and `per_url_corrections`."""
    records = []
    for key, rec in (countries or {}).items():
        e = record_entry(key, "country", rec, verdict_map,
                         only_urls=only_urls)
        if e:
            records.append(e)
    for key, rec in (admin1 or {}).items():
        e = record_entry(key, "admin1", rec, verdict_map,
                         only_urls=only_urls)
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
                  "leave on_topic=null in place; "
                  "corrections/restores propagate ONLY from "
                  "full-text-verified verdicts (text_truncated "
                  "present and False)",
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
        "records_with_corrections": sum(
            1 for e in records if e.get("corrections_applied")),
        "sources_corrected": sum(
            len(e.get("corrections_applied_urls", [])) for e in records),
        "unique_corrected_urls": len({
            u for e in records
            for u in e.get("corrections_applied_urls", [])}),
        "records_restored": 0,  # filled by restore-aware passes/main
        "verdicts_loaded": len(verdict_map),
        "only_urls_count": len(only_urls) if only_urls is not None else None,
    }
    per_url_corrections = {}
    for e in records:
        for u in e.get("corrections_applied_urls", []):
            per_url_corrections.setdefault(u, []).append(
                {"key": e["key"], "kind": e["kind"],
                 "name": e["name"]})
    scope = {
        "records": records,
        "totals": totals,
        "per_url_corrections": per_url_corrections,
        "unverifiable_carriers": unverifiable_carriers,
        # records carrying each unverifiable URL (alias view)
        "records_carrying_unverifiable_urls": unverifiable_carriers,
        "retained_on_topic_carriers": retained_on_topic_carriers,
        "retained_context_only_carriers": retained_context_only_carriers,
    }
    if only_urls is not None:
        scope["only_urls"] = sorted(only_urls)
    return scope


def apply_record(rec, verdict_map, neutralize=None, only_urls=None):
    """Mutate one record in place per policy. Returns True iff the
    record carries any reviewed URL. Prunes off-topic sources;
    propagates full-text-verified corrections (rewritten_summary)
    to retained sources + parallel blind (re-derived via
    neutralization). Prose fields (summary/displaySummary/
    blindSummary) are never touched. `neutralize` is injectable
    for offline tests. With `only_urls`, out-of-scope sources are
    untouched and a record carrying none is a no-op (False)."""
    if not isinstance(rec.get("sources"), list):
        return False
    srcs = rec["sources"]
    pruned, _k, _u, _un = _classify(rec, verdict_map,
                                    only_urls=only_urls)
    corrections = pending_corrections(rec, verdict_map,
                                      only_urls=only_urls)
    if not (pruned or _k or _u or corrections):
        return False
    # Capture positional blind BEFORE pruning (parallelism is judged
    # against the pre-prune layout).
    blind = rec.get("blindSourceSummaries")
    blind_is_parallel = isinstance(blind, list) and len(blind) == len(srcs)
    blind_by_id = {}
    if blind_is_parallel:
        blind_by_id = {id(s): b for s, b in zip(srcs, blind)}
    # (1) Propagate verified corrections to retained sources.
    for s, v in corrections:
        if isinstance(s, dict):
            s["summary"] = v["rewritten_summary"]
    if corrections and blind_is_parallel:
        new_blind = list(rec["blindSourceSummaries"])
        for s, v in corrections:
            idx = srcs.index(s)
            derived = derive_blind_summary(
                v["rewritten_summary"], rec, neutralize=neutralize)
            if derived is not None:
                new_blind[idx] = derived
            # None (neutralizer unavailable): leave the parallel entry
            # for downstream regeneration to re-derive.
        rec["blindSourceSummaries"] = new_blind
    # (2) Prune off-topic (existing policy, unchanged).
    if pruned:
        pruned_ids = {id(s) for s in pruned}
        kept = [s for s in srcs if id(s) not in pruned_ids]
        if blind_is_parallel:
            kept_blind = [blind_by_id[id(s)] for s in kept]
            # corrections already updated rec[blind] entries in place
            # positions; rebuild from the (possibly corrected) list.
            cur = rec["blindSourceSummaries"]
            if isinstance(cur, list) and len(cur) == len(srcs):
                kept_blind = [b for s, b in zip(srcs, cur)
                              if id(s) not in pruned_ids]
            if len(kept_blind) == len(kept):
                rec["blindSourceSummaries"] = kept_blind
        rec["sources"] = kept
        if len(kept) < 2:
            rec["needsIntake"] = True
    return True


# --- Restore-from-baseline --------------------------------------------

def _git_show_json(ref, path, runner=None):
    """Read-only `git show <ref>:<path>` parsed as JSON; None on failure.
    `runner(argv)` is injectable for offline tests (returns stdout str)."""
    try:
        if runner is not None:
            out = runner(["git", "show", f"{ref}:{path}"])
        else:
            r = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=str(ROOT),
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                return None
            out = r.stdout
        return json.loads(out)
    except Exception:
        return None


def load_baseline(ref=DEFAULT_BASELINE_REF, runner=None):
    """(countries, admin1) at `ref` via read-only git show, or (None,None)."""
    c = _git_show_json(ref, "data/countries.json", runner=runner)
    a = _git_show_json(ref, "data/admin1.json", runner=runner)
    return c, a


def _find_baseline_source(url, baseline_countries, baseline_admin1):
    """(source_dict_copy, kind) for `url` in the baseline collections.
    EXACT normalized match only (restore): the baseline source URL
    must equal the verdict URL; prefix matches never restore."""
    for kind, coll in (("country", baseline_countries),
                       ("admin1", baseline_admin1)):
        for _key, rec in (coll or {}).items():
            for s in (rec.get("sources") or []):
                if not isinstance(s, dict):
                    continue
                if normalize_url(source_url(s)) == normalize_url(url):
                    return copy.deepcopy(s), kind
    return None, None


def restore_record(rec, verdict_map, baseline_countries=None,
                   baseline_admin1=None, neutralize=None,
                   only_urls=None):
    """Re-insert previously-pruned sources into `rec` when a current
    verdict reverses them to on_topic=true. FULL-TEXT GATE: the
    reversing verdict must be full-text-verified (`text_truncated`
    present and False) -- legacy/truncated reversals never restore.
    The original source object (url/title/summary) is recovered from
    the baseline collections. Parallel blind entries are re-derived
    via neutralization and appended in lockstep ONLY when
    blindSourceSummaries was parallel before insertion; otherwise
    blind is left for regeneration. Returns list of restored URLs.
    Mutates `rec` only on success. With `only_urls`, verdict URLs
    outside scope are skipped. EXACT-MATCH: the restored baseline
    source URL must equal the verdict URL (normalized)."""
    if not isinstance(rec.get("sources"), list):
        return []
    present = {normalize_url(source_url(s)) for s in rec["sources"]}
    restored = []
    blind = rec.get("blindSourceSummaries")
    blind_parallel = isinstance(blind, list) and len(blind) == len(rec["sources"])
    for url, v in (verdict_map or {}).items():
        if not (isinstance(v, dict) and v.get("on_topic") is True):
            continue
        if not is_full_text_verified(v):
            continue
        if not _url_in_scope(url, only_urls):
            continue
        if normalize_url(url) in present:
            continue
        src, _kind = _find_baseline_source(url, baseline_countries,
                                           baseline_admin1)
        if src is None:
            continue
        # A verdict rewritten_summary is the verified correction: it
        # supersedes the baseline summary when materially different.
        rw = v.get("rewritten_summary")
        if isinstance(rw, str) and rw.strip() \
                and _materially_differs(rw, src.get("summary")):
            src["summary"] = rw
        rec["sources"].append(src)
        present.add(normalize_url(source_url(src)))
        restored.append(source_url(src))
        if blind_parallel:
            derived = derive_blind_summary(src.get("summary") or "", rec,
                                           neutralize=neutralize)
            rec["blindSourceSummaries"].append(
                derived if derived is not None else "")
    if restored and len(rec["sources"]) >= 2:
        # restore can only help the <2 floor; do not clear a needsIntake
        # set for other reasons -- apply semantics below handle pruning.
        pass
    return restored


def _baseline_carrier_has(baseline_coll, key, url) -> bool:
    """True iff the baseline record at `key` carried `url` under
    EXACT normalized match (restore only; never prefix)."""
    rec = (baseline_coll or {}).get(key)
    if not isinstance(rec, dict):
        return False
    return any(isinstance(s, dict)
               and normalize_url(source_url(s)) == normalize_url(url)
               for s in (rec.get("sources") or []))


def restore_all(countries, admin1, verdict_map, baseline_countries=None,
                baseline_admin1=None, neutralize=None, only_urls=None):
    """Restore reversed sources across both collections (in place).
    Only records that carried the source at baseline are restored
    into (per-key baseline carrier check). Returns {url:
    [carrier,...]} of restored URLs."""
    out = {}
    for kind, coll, base in (("country", countries, baseline_countries),
                             ("admin1", admin1, baseline_admin1)):
        for key, rec in (coll or {}).items():
            if base is not None:
                scoped = {u: v for u, v in (verdict_map or {}).items()
                          if _baseline_carrier_has(base, key, u)}
            else:
                scoped = verdict_map
            for u in restore_record(rec, scoped, baseline_countries,
                                    baseline_admin1,
                                    neutralize=neutralize,
                                    only_urls=only_urls):
                out.setdefault(u, []).append(
                    {"key": key, "kind": kind, "name": rec.get("name")})
    return out


def apply_all(countries, admin1, verdict_map, neutralize=None,
              baseline_countries=None, baseline_admin1=None,
              restore=False, only_urls=None):
    """Apply to every record in both collections (in place). When
    `restore` is set, reversed (on_topic=true, full-text-verified)
    sources absent from current records are first re-inserted from
    the baseline, then the normal prune/correct pass runs. With
    `only_urls`, only matching URLs are affected. Returns
    restored-URL carriers."""
    restored = {}
    if restore and (baseline_countries is not None
                    or baseline_admin1 is not None):
        restored = restore_all(countries, admin1, verdict_map,
                               baseline_countries, baseline_admin1,
                               neutralize=neutralize,
                               only_urls=only_urls)
    changed = 0
    for coll in (countries, admin1):
        for rec in (coll or {}).values():
            if apply_record(rec, verdict_map, neutralize=neutralize,
                            only_urls=only_urls):
                changed += 1
    return restored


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
    ap.add_argument("--restore-from-baseline", action="store_true",
                    help="re-insert previously-pruned sources reversed "
                         "to on_topic=true, recovered read-only via "
                         "git show from the baseline ref")
    ap.add_argument("--baseline-ref", default=DEFAULT_BASELINE_REF)
    ap.add_argument("--only-urls", default=None, metavar="FILE",
                    help="one URL per line; pruning/propagation/"
                         "restore affect ONLY matching URLs "
                         "(normalized matching like find_verdict)")
    args = ap.parse_args(argv)
    apply_mode = bool(args.apply) and not args.dry_run
    only_urls = load_only_urls(args.only_urls) \
        if args.only_urls else None

    verdict_map = load_verdicts(args.review_dir)
    countries = json.loads(Path(args.countries).read_text(encoding="utf-8"))
    admin1 = json.loads(Path(args.admin1).read_text(encoding="utf-8"))

    baseline_countries = baseline_admin1 = None
    if args.restore_from_baseline:
        baseline_countries, baseline_admin1 = load_baseline(args.baseline_ref)
    scope = build_scope(countries, admin1, verdict_map,
                        only_urls=only_urls)
    if args.restore_from_baseline and baseline_countries is not None:
        # Dry-run visibility: URLs that WOULD be restored
        # (full-text-verified on_topic=true reversals absent from
        # current records but present at baseline, in scope).
        would = []
        present_by_key = {
            (kind, key): {normalize_url(source_url(s))
                          for s in (rec.get("sources") or [])}
            for kind, coll in (("country", countries),
                               ("admin1", admin1))
            for key, rec in coll.items()}
        for url, v in verdict_map.items():
            if not is_full_text_verified(v):
                continue
            if v.get("on_topic") is not True:
                continue
            if not _url_in_scope(url, only_urls):
                continue
            src, _k = _find_baseline_source(
                url, baseline_countries, baseline_admin1)
            if src is None:
                continue
            # Restorable only into a baseline carrier record that
            # no longer carries the source.
            nsrc = normalize_url(source_url(src))
            carriers = []
            for kind, base in (("country", baseline_countries),
                               ("admin1", baseline_admin1)):
                for key, brec in (base or {}).items():
                    if any(normalize_url(source_url(s)) == nsrc
                           for s in (brec.get("sources") or [])
                           if isinstance(s, dict)):
                        if nsrc not in present_by_key.get(
                                (kind, key), set()):
                            carriers.append({"key": key, "kind": kind,
                                             "name": brec.get("name")})
            if carriers:
                would.append(source_url(src))
                scope.setdefault(
                    "restorable_carriers", {})[source_url(src)] = carriers
        scope["restorable_urls"] = sorted(set(would))
        # records_restored counts baseline-carrier records that would
        # regain the source (one re-insertion per carrier record).
        scope["totals"]["records_restored"] = sum(
            len(c) for c in scope.get("restorable_carriers",
                                      {}).values())
    t = scope["totals"]

    if apply_mode:
        restored = apply_all(countries, admin1, verdict_map,
                             baseline_countries=baseline_countries,
                             baseline_admin1=baseline_admin1,
                             restore=args.restore_from_baseline,
                             only_urls=only_urls)
        if restored:
            scope["restored_carriers"] = restored
            scope["totals"]["records_restored"] = sum(
                len(c) for c in restored.values())
        _atomic_write(args.countries, countries)
        _atomic_write(args.admin1, admin1)

    if args.scope_out:
        sp = Path(args.scope_out)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(scope, ensure_ascii=False, indent=1),
                      encoding="utf-8")

    mode = "APPLY" if apply_mode else "DRY-RUN (no data writes)"
    print(f"apply_link_review [{mode}] verdicts={t['verdicts_loaded']}")
    if only_urls is not None:
        print(f"--only-urls scope: {len(only_urls)} URLs "
              f"(prune/propagate/restore limited to these)")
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
    print(f"records with corrections (rewritten_summary propagated): "
          f"{t.get('records_with_corrections', 0)} / "
          f"{t.get('sources_corrected', 0)} sources / "
          f"{t.get('unique_corrected_urls', 0)} URLs")
    print(f"restorable/restored from baseline: "
          f"{t.get('records_restored', 0)}")
    for url, carriers in sorted(scope["unverifiable_carriers"].items()):
        keys = ", ".join(f"{c['kind']}:{c['key']} ({c['name']})"
                         for c in carriers)
        print(f"unverifiable {url} -> {keys}")
    if args.scope_out:
        print(f"scope report -> {args.scope_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
