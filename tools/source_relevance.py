#!/usr/bin/env python3
"""Shared source-topicality screening for the trans-visitor dossier pipeline.

Ported from the corrected v3 vocabulary of the Western Cape forensic sweep
(/tmp/wcape-forensics/sweep3.py). The vocabulary is a *screen*, never a
verdict: a source whose url+title+summary has zero vocabulary hits is
flagged, and only an authoritative on_topic=true per-link verdict
(one agent per link, README stage 2; see tools/review_link.py and
data/link_review/) rescues it -- keep=true OR keep=false
context_only with on_topic=true. A context_only verdict is a
record-relative judgment ("on-topic, wrong jurisdiction for that
one record"), never evidence the source is off-topic globally.
On-topic=false and unverifiable (keep=null AND on_topic=null)
verdicts never rescue. This mirrors the DEAD_SOURCE quarantine in
tools/consolidate_record.py: flagged sources are dropped from writer
inventories with a recorded reason, never silently rewritten.
Unverifiable sources (CASCADE-7) are a special case: their summaries
were never verified against the page, so they must also be excluded
from blindSourceSummaries derivation (unverified summaries must not
drive ratings) while remaining in the visible sources[] list as
retained by their verdict. They are therefore NOT flagged by
source_relevance_problems: that pre-gate guards the writer inventory,
and relevant_claims drops unverifiable sources with an
'unverifiable-quarantine' reason, so a record carrying one cannot
regen around it -- the gate need not double-flag it. Every other
zero-hit/no-rescue source is still flagged exactly as before.

Known vocabulary false positives (Movilh-style Spanish diversity reporting,
pronoun/gender-marker phrasing in some languages, truncated summaries)
are exactly why a keep verdict overrides the screen.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REVIEW_DIR = ROOT / "data" / "link_review"

# Corrected v3 trans/LGBT vocabulary (verbatim port of sweep3.py TERMS):
# hyphen/space variants, SOGI, sexual/gender minorities, gender-marker,
# sex marker, gender change/legal gender, pronoun, sodomy (historical
# criminalisation context), cross-dress, nome social, ECOSIG/conversion,
# LSBTI/LGTB, 2SLGBT.
TERMS = [r"trans\w*", r"lgbt\w*", r"lsbti\w*", r"lgtb\w*", r"2s?lgbt\w*",
         r"sogi\w*", r"queer\w*", r"gender[-\s]identit\w*",
         r"gender[-\s]affirm\w*", r"sexual[-\s]orientation",
         r"sexual and gender minorit\w*", r"gender minorit\w*", r"\bgay\b",
         r"\blesbian\w*\b", r"hijra", r"travesti\w*", r"kathoey", r"waria",
         r"\bmuxe\b", r"fa'?afafine", r"two[-\s]spirit", r"\bintersex\w*\b",
         r"non[-\s]?binary", r"same[-\s]sex", r"homosexual\w*", r"sodomy",
         r"transphob\w*", r"deadname",
         r"gender[-\s]recognition|legal gender",
         r"gender[-\s]marker|sex marker|gender change|change (?:their|his|her|a|the|of)? ?gender|changing gender|gender reassigned",
         r"gender[-\s]nonconform\w*", r"gender expression",
         r"trans day of remembrance", r"\bbakla\b", r"berdache", r"ladyboy",
         r"pride (?:march|parade|celebrat\w*)",
         r"goes pride|marche des fiert", r"conversion therap\w*|-ecosig|ecosig",
         r"nome social|social name", r"pronoun", r"cross[-\s]?dress\w*",
         r"drag (?:ban|queen|king|show|performance|impersonator)",
         r"impersonator", r"third gender", r"self-determination act",
         r"gender history",
         r"positing as a woman|posing as a woman|disguised as a woman",
         r"opposite sex", r"sex[-\s]segregated",
         r"single[-\s]sex (?:spaces|facilities|bathroom|prison|sport)",
         r"gender[-\s]segregated", r"anti[-\s]trans\w*",
         r"transfemicid\w*|transfeminicid\w*",
         r"sex description|alteration of sex", r"gender[-\s]identity",
         r"equality march|marche.*galit", r"baltic pride", r"khwaja sira",
         r"mak nyah", r"calabai", r"pondan"]
TRANS_VOCAB = re.compile("|".join(TERMS), re.I)


def has_trans_vocab(text) -> bool:
    """True iff `text` contains any corrected-v3 trans/LGBT vocabulary hit."""
    return bool(TRANS_VOCAB.search(str(text or "")))


def source_text(source) -> str:
    """url+title+summary text of one source (str sources are bare URLs)."""
    if isinstance(source, dict):
        return " ".join(str(source.get(k, "") or "")
                        for k in ("url", "title", "summary"))
    return str(source or "")


def source_url(source) -> str:
    return str(source.get("url", "") or "") if isinstance(source, dict) \
        else str(source or "")


def is_keep_verdict(verdict) -> bool:
    """Authoritative per-link KEEP: keep=True, on_topic not False, and not
    context-only. Compatibility alias for is_on_topic_verdict(): the
    rescue predicate is on_topic-based, so a keep=true verdict with
    on_topic missing/not-False (legacy dicts without on_topic) rescues
    exactly as before."""
    if not isinstance(verdict, dict):
        return False
    return (verdict.get("keep") is True
            and verdict.get("on_topic") is not False
            and not verdict.get("context_only"))


def is_on_topic_verdict(verdict) -> bool:
    """Authoritative on-topic verdict: on_topic is True, regardless of
    keep -- keep=true directly, or keep=false context_only (LGBT-
    relevant, merely not this record's jurisdiction). A legacy
    keep=true verdict without an on_topic field also rescues (see
    is_keep_verdict). on_topic=false and on_topic=null (unverifiable)
    never rescue."""
    if not isinstance(verdict, dict):
        return False
    if verdict.get("on_topic") is True:
        # Contradictory keep+context_only (schema-invalid; never in
        # data/link_review/) does not rescue, as in is_keep_verdict.
        return not (verdict.get("keep") is True
                    and bool(verdict.get("context_only")))
    return is_keep_verdict(verdict)


def is_unverifiable_verdict(verdict) -> bool:
    """True iff the verdict is unverifiable: keep=null AND on_topic=null
    (the distinct outcome in data/link_review/ for fetched-failed,
    wrapper/binary, or truncated-empty pages; mirrors
    tools/review_link.is_unverifiable_verdict)."""
    return (isinstance(verdict, dict)
            and verdict.get("keep") is None
            and verdict.get("on_topic") is None
            and "keep" in verdict and "on_topic" in verdict)


def unverifiable_verdict_urls(verdicts) -> set:
    """URLs whose link-review verdict is unverifiable (keep=null AND
    on_topic=null). Such sources stay in visible sources[] but are
    quarantined from blind derivation (see module docstring)."""
    urls = set()
    if not verdicts:
        return urls
    items = verdicts.items() if isinstance(verdicts, dict) \
        else [(v.get("url") if isinstance(v, dict) else None, v)
              for v in verdicts]
    for url, verdict in items:
        if url and is_unverifiable_verdict(verdict):
            urls.add(str(url))
    return urls


def keep_verdict_urls(verdicts) -> set:
    """URLs with an authoritative RESCUE verdict: on_topic=true
    (keep=true OR keep=false context_only on_topic=true), plus legacy
    keep=true dicts without an on_topic field. Name kept for call-site
    compatibility (consolidate_record._SR_KEEP_URLS)."""
    urls = set()
    if not verdicts:
        return urls
    items = verdicts.items() if isinstance(verdicts, dict) \
        else [(v.get("url") if isinstance(v, dict) else None, v)
              for v in verdicts]
    for url, verdict in items:
        if url and is_on_topic_verdict(verdict):
            urls.add(str(url))
    return urls


def on_topic_verdict_urls(verdicts) -> set:
    """Descriptive alias: URLs rescued by an on_topic=true verdict."""
    return keep_verdict_urls(verdicts)


def _sources_of(rec_or_sources):
    if isinstance(rec_or_sources, dict):
        return rec_or_sources.get("sources") or []
    return rec_or_sources or []


def zero_hit_no_keep(source, rescue_urls) -> bool:
    """True iff the source has zero vocabulary hits and no rescue
    (on_topic=true) verdict. `rescue_urls` is the set returned by
    keep_verdict_urls()/on_topic_verdict_urls()."""
    return (not has_trans_vocab(source_text(source))
            and source_url(source) not in (rescue_urls or set()))


def source_relevance_problems(rec_or_sources, verdicts=None) -> list:
    """Stage-problem strings for zero-hit, no-KEEP-verdict sources.

    `verdicts=None` loads authoritative verdicts from data/link_review/
    (see load_link_review_verdicts); pass an explicit mapping/iterable to
    override (tests, offline audits). Unverifiable sources are NOT
    flagged here: they are quarantined from the writer/blind
    inventories by relevant_claims with an 'unverifiable-quarantine'
    reason (they stay in visible sources[]), so flagging them here
    would block every carrier record from ever regenerating."""
    if verdicts is None:
        verdicts = load_link_review_verdicts()
    rescue_urls = keep_verdict_urls(verdicts)
    unverifiable_urls = unverifiable_verdict_urls(verdicts)
    return [f"source_relevance:{source_url(s)} zero-hit no on-topic verdict"
            for s in _sources_of(rec_or_sources)
            if zero_hit_no_keep(s, rescue_urls)
            and source_url(s) not in unverifiable_urls]


def flagged_sources(rec_or_sources, verdicts=None) -> list:
    """The source objects source_relevance_problems() flags."""
    if verdicts is None:
        verdicts = load_link_review_verdicts()
    rescue_urls = keep_verdict_urls(verdicts)
    unverifiable_urls = unverifiable_verdict_urls(verdicts)
    return [s for s in _sources_of(rec_or_sources)
            if zero_hit_no_keep(s, rescue_urls)
            and source_url(s) not in unverifiable_urls]


_review_cache = {}


def load_link_review_verdicts(review_dir=None) -> dict:
    """{url: verdict} from data/link_review/<hash>.json files.

    Missing directory -> {} (every zero-hit source is then flagged, which
    is the safe default before the per-link review wave has run).
    Cached on a directory signature so repeated gate calls stay cheap."""
    d = Path(review_dir) if review_dir is not None else DEFAULT_REVIEW_DIR
    try:
        files = sorted(d.glob("*.json"))
        sig = (str(d), tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size)
                             for f in files))
    except OSError:
        return {}
    if _review_cache.get("sig") == sig:
        return _review_cache["verdicts"]
    verdicts = {}
    for f in files:
        if f.name.startswith("_"):
            continue  # driver summary/index files are not verdicts
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(v, dict) and v.get("url"):
            verdicts[str(v["url"])] = v
    _review_cache.update(sig=sig, verdicts=verdicts)
    return verdicts
