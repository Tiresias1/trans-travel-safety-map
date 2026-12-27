#!/usr/bin/env python3
"""README stage-2 per-link review: ONE model call for ONE link.

Given one URL plus its record context, verify the URL, the stored
description and the topical relevance for a trans-visitor travel-safety
dossier, and return a verdict JSON:
  {url, keep, on_topic, context_only, rewritten_summary, note, model, spend}

Page text comes from the research/fetched/ cache when present (both hash
families in use: sha256(url)[:16] and sha1(url)[:16]); otherwise one
bounded fetch whose text is NOT written into the cache by this tool.
The fetch is PDF-aware: a source detected as PDF (by .pdf URL,
application/pdf content-type, or %PDF magic seen while streaming) is
fetched with a 15 MB cap / 90 s timeout so large reports are not
truncated into corrupt, unextractable bodies; HTML keeps the 30 s /
400 KB cap. Cache quality is checked first: a block/error page, an
empty page or raw binary (e.g. a truncated %PDF cache) is UNUSABLE,
never evidence of off-topicness. PDFs are extracted with pdftotext
(pymupdf fallback); extracted text fed to the model prompt is capped
at 120000 chars (HTML) / 150000 chars (PDF) after boilerplate
stripping, and `text_truncated` records whether the cap bound. A
negative (on_topic=false) verdict from a truncated extract is never
finalized off-topic: it becomes unverifiable (absence from a partial
extract is not proof of off-topicness; a positive on_topic=true from
partial text is fine). A Wayback HTML wrapper around a PDF, or any
binary PDF with no extractable text, is likewise unverifiable — only
genuine extracted text (pdf-text or a real HTML article) may yield a
keep/on_topic verdict, and the actual PDF (direct, Wayback snapshot,
or its raw `id_` variant) is fetched+extracted first. An
unusable/missing cache triggers exactly one
bounded live re-fetch (PDF-aware, above); if that is still unusable the verdict is
`unverifiable` (keep=null, on_topic=null) — a distinct outcome that
appliers must never prune as off-topic. The model call reuses the
repo's existing
OpenRouter plumbing (provider_models._call via call_v4 shape is avoided
because its key source is fixed to /tmp/.openrouter_key; this module
mirrors consolidate_record.call_llm's contract — OPENROUTER_KEY env or
/tmp/.openrouter_key, LANE_MODEL override, default the configured cheap
lane model xiaomi/mimo-v2.6-flash — and records usage.cost when the API
returns it, else spend=null never a fabricated number).

This tool never mutates records. Recording verdicts is
tools/review_flagged_links.py's job (data/link_review/<hash>.json).

Usage:
  python3 tools/review_link.py --url URL [--title T] [--summary S]
      [--name NAME] [--iso3 ISO] [--record-summary TEXT]
  python3 tools/review_link.py --url URL --dry-run   # prompt preview, no call
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FETCHED = ROOT / "research" / "fetched"
API = "https://openrouter.ai/api/v1/chat/completions"
MODEL = os.environ.get("LANE_MODEL", "xiaomi/mimo-v2.6-flash")
MAX_PAGE_CHARS = 120_000
MAX_PDF_PAGE_CHARS = 150_000
TRUNCATED_NEGATIVE_NOTE = (
    "truncated extract; off-topic not established from partial text")
MAX_EXTRACTED_TEXT_CHARS = MAX_PDF_PAGE_CHARS
MAX_FETCH_BYTES = 400_000
MAX_PDF_FETCH_BYTES = 15_000_000
FETCH_TIMEOUT_S = 30
PDF_FETCH_TIMEOUT_S = 90
PDF_EXTRACT_TIMEOUT_S = 60

SYSTEM = """You are the stage-2 link reviewer for a trans-visitor travel-safety map (README stage 2: one agent per link, verify URL, description and relevance; never mass-process).

Judge THIS ONE link against the record context. The record's subject is what a transgender visitor may expect to face there: law and enforcement on gender/sexuality, document and gender-marker rules, entry/screening that can out a traveller, facilities, care access, partner recognition, trans-specific violence, and official hostility or protection.

Decide:
- keep: true iff the source carries a substantive, on-topic finding usable in this record's dossier (directly, or as the only evidence of an official posture). A source that is merely general context for the jurisdiction does NOT earn keep.
- on_topic: true iff the page's actual content bears on trans/LGBTQIA+ life, law, safety or treatment of visitors/residents (in any language).
- context_only: true iff the source is legitimate background context but not on-topic evidence for the dossier (keep=false, on_topic=true or false as applicable, explained in note). Context-only sources must not be displayed as record evidence without a rewrite that says so.
- rewritten_summary: if kept, a faithful one-or-two-sentence summary of what the PAGE actually says that matters here (dates, penalties, scope); if the stored summary misdescribes the page, correct it; if dropped/context-only, null. Never invent findings the page text does not contain; if the cached text is truncated, say so in the note.
- note: one or two sentences citing the page evidence for the verdict (what the page is about, why it does or does not bear on a trans visitor in this jurisdiction).

Return ONLY a JSON object with keys: keep, on_topic, context_only, rewritten_summary, note."""


def cache_key(url: str) -> str:
    """data/link_review/ filename stem: sha256(url)[:16], matching the
    dominant research/fetched/ family (tools/make_link_batches.py)."""
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def cached_page_raw(url: str, fetched_dir: Path = FETCHED):
    """(raw_bytes, source) from research/fetched/; both hash families +
    .meta url cross-check. Returns (None, None) when uncached. Bytes
    (not decoded text) so binary/PDF caches can be detected before
    lossy decoding destroys them."""
    for h in (hashlib.sha256(url.encode()).hexdigest()[:16],
              hashlib.sha1(url.encode()).hexdigest()[:16]):
        meta_p, txt_p = fetched_dir / f"{h}.meta", fetched_dir / f"{h}.txt"
        if not txt_p.exists():
            continue
        if meta_p.exists():
            try:
                meta = json.loads(meta_p.read_text(encoding="utf-8"))
                if meta.get("url") and meta["url"] != url:
                    continue  # hash collision guard; try the other family
            except Exception:
                pass
        return txt_p.read_bytes(), f"cache:{txt_p.name}"
    return None, None


def cached_page_text(url: str, fetched_dir: Path = FETCHED):
    """(text, source) from research/fetched/; (None, None) when uncached."""
    raw, source = cached_page_raw(url, fetched_dir)
    if raw is None:
        return None, None
    return raw.decode("utf-8", "replace"), source


_TAG = re.compile(
    r"<(script|style|nav|header|footer|aside|form|noscript)[^>]*>.*?</\1>",
    re.I | re.S)
_ANY_TAG = re.compile(r"<[^>]+>")
_ARTICLE_RE = re.compile(r"<(article|main)[^>]*>(.*?)</\1>", re.I | re.S)


def _strip_html_text(text: str) -> str:
    text = _TAG.sub(" ", text)
    text = _ANY_TAG.sub(" ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def extract_main_article_text(text: str) -> str:
    """Boilerplate-stripped main-article text: the longest <article>/<main>
    block when a substantive one exists, else the boilerplate-stripped
    whole page. Keeps nav/header/footer/script chrome from crowding
    the prompt cap and pushing real content out of it."""
    whole = _strip_html_text(text)
    best = ""
    for m in _ARTICLE_RE.finditer(text or ""):
        cand = _strip_html_text(m.group(0))
        if len(cand) > len(best):
            best = cand
    if len(best) >= MIN_MEANINGFUL_CHARS:
        return best
    return whole


def strip_html(raw: bytes) -> str:
    return _strip_html_text(raw.decode("utf-8", "replace"))


def page_text_from_raw(raw) -> str:
    """Prompt-ready text: HTML main-article extracted (boilerplate
    stripped), plain text whitespace-collapsed."""
    text = raw.decode("utf-8", "replace") \
        if isinstance(raw, (bytes, bytearray)) else str(raw)
    return extract_main_article_text(text) if "<" in text \
        else re.sub(r"\s+", " ", text).strip()


MIN_MEANINGFUL_CHARS = 200
# Strong block-page markers: checked in the <title> or the head of the
# stripped text, so a long legitimate article merely mentioning e.g.
# "access denied" is not condemned.
_BLOCK_TITLE_PHRASES = ("attention required", "you have been blocked",
                        "just a moment", "access denied", "403 forbidden",
                        "sorry, you have been blocked")
_BLOCK_HEAD_PHRASES = ("attention required", "you have been blocked",
                       "sorry, you have been blocked", "just a moment")
_ERROR_TITLE_RE = re.compile(r"(\b403\b|\b404\b|\b503\b|page not found|"
                             r"not found|service unavailable)", re.I)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def _nontext_ratio(raw) -> float:
    if isinstance(raw, (bytes, bytearray)):
        sample = bytes(raw[:65536])
        if not sample:
            return 0.0
        bad = sum(1 for b in sample if b < 9 or 13 < b < 32 or b == 127)
        return bad / len(sample)
    text = str(raw or "")
    if not text:
        return 0.0
    bad = sum(1 for ch in text[:65536]
              if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\t\n\r"))
    return bad / len(text[:65536])


def cache_quality(raw):
    """Classify a cached/fetched page. Returns (category, reason) with
    category in {missing, pdf, binary, block, error, empty, usable}.
    Only `usable` may be sent to the model as page evidence; every
    other category is UNUSABLE (poisoned cache), never off-topic."""
    if raw is None:
        return "missing", "no cached page"
    if isinstance(raw, (bytes, bytearray)):
        if bytes(raw).lstrip().startswith(b"%PDF"):
            return "pdf", "raw PDF binary"
        if _nontext_ratio(raw) > 0.25:
            return "binary", "high non-text byte ratio"
        text = bytes(raw).decode("utf-8", "replace")
    else:
        text = str(raw)
        if text.lstrip(" \t\r\n\ufeff").startswith("%PDF"):
            return "pdf", "raw PDF binary"
        if _nontext_ratio(text) > 0.25:
            return "binary", "high non-text character ratio"
    m = _TITLE_RE.search(text[:20000])
    title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip().lower() \
        if m else ""
    stripped = _strip_html_text(text) if "<" in text else text
    head = stripped[:3000].lower()
    if any(p in title for p in _BLOCK_TITLE_PHRASES):
        return "block", f"block page title: {title[:80]}"
    if any(p in head for p in _BLOCK_HEAD_PHRASES):
        return "block", "block-page marker in page head"
    if _ERROR_TITLE_RE.search(title) or re.match(r"(403|404|500|503)\b", head):
        return "error", f"error page title/head: {(title or head[:40])[:80]}"
    if len(stripped.strip()) < MIN_MEANINGFUL_CHARS:
        return "empty", f"only {len(stripped.strip())} chars of meaningful text"
    return "usable", "ok"


def _pdf_extracted_acceptable(text) -> bool:
    return bool(text) and len(re.sub(r"\s+", " ", text).strip()) \
        >= MIN_MEANINGFUL_CHARS


def _extract_pdf_text_pymupdf(data):
    """pymupdf fallback extraction; None when unavailable/unusable."""
    try:
        import pymupdf
    except Exception:
        try:
            import fitz as pymupdf  # type: ignore
        except Exception:
            return None
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        parts = []
        for page in doc:
            parts.append(page.get_text("text") or "")
        doc.close()
    except Exception:
        return None
    text = "\n".join(parts)
    return text if _pdf_extracted_acceptable(text) else None


def extract_pdf_text(raw):
    """Extract raw PDF bytes via pdftotext, falling back to pymupdf.
    Returns None when both paths are unavailable/fail or extraction
    yields no usable text (e.g. a scanned-image PDF)."""
    data = bytes(raw) if isinstance(raw, (bytes, bytearray)) \
        else str(raw).encode("utf-8", "replace")
    exe = shutil.which("pdftotext")
    if exe:
        try:
            r = subprocess.run([exe, "-layout", "-", "-"], input=data,
                               capture_output=True,
                               timeout=PDF_EXTRACT_TIMEOUT_S)
        except (OSError, subprocess.SubprocessError):
            r = None
        if r is not None and r.returncode == 0:
            text = (r.stdout or b"").decode("utf-8", "replace")
            if _pdf_extracted_acceptable(text):
                return text
    return _extract_pdf_text_pymupdf(data)


def is_pdf_url(url) -> bool:
    """True iff the URL path ends in .pdf (query/fragment ignored)."""
    try:
        path = urllib.parse.urlsplit(str(url)).path
    except ValueError:
        path = str(url).split("?", 1)[0].split("#", 1)[0]
    return path.lower().endswith(".pdf")


def is_pdf_magic(chunk) -> bool:
    """True iff bytes start with %PDF (leading whitespace tolerated)."""
    if not isinstance(chunk, (bytes, bytearray)):
        return False
    return bytes(chunk).lstrip().startswith(b"%PDF")


def _evaluate_raw(raw):
    """(usable_text_or_None, category, reason) for cache/fetch content.
    PDF caches become usable only via successful pdftotext extraction."""
    if raw is None:
        return None, "missing", "no cached page"
    cat, reason = cache_quality(raw)
    if cat == "usable":
        return page_text_from_raw(raw), cat, reason
    if cat == "pdf":
        extracted = extract_pdf_text(raw)
        if extracted is not None:
            return extracted, "pdf-text", "pdf extraction ok (pdftotext/pymupdf)"
        return None, "binary", "raw PDF binary unreadable (pdftotext/pymupdf unavailable/failed/no text)"
    return None, cat, reason


BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
WAYBACK_AVAILABLE_API = "https://archive.org/wayback/available?url={url}"


def _fetch_headers():
    """Realistic browser headers for every bounded fetch (general: no
    URL special-casing). Accept-Encoding is `identity` because urllib
    cannot decode gzip/br on its own."""
    return {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": ("text/html,application/xhtml+xml,application/xml;"
                   "q=0.9,application/pdf;q=0.8,*/*;q=0.7"),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "identity",
    }


def page_cap_for(url, page_source="") -> int:
    """Prompt cap for this page: PDF text (extracted or .pdf URL) gets
    the large PDF cap; HTML gets the large HTML cap."""
    is_pdf_page = "pdf-text" in str(page_source or "").lower() \
        or is_pdf_url(url)
    return MAX_PDF_PAGE_CHARS if is_pdf_page else MAX_PAGE_CHARS


def text_is_truncated(page_text, url, page_source="") -> bool:
    """True iff the extracted text exceeded the prompt cap (the model
    saw only a prefix). Absence from a truncated extract is never
    proof of off-topicness (see review_link's negative safety)."""
    return len(page_text or "") > page_cap_for(url, page_source)


_WAYBACK_ARCHIVED_RE = re.compile(
    r"^https?://web\.archive\.org/web/([^/]+)/(https?://.*)$", re.I | re.S)
_WAYBACK_WRAPPER_MARKERS = (
    "web.archive.org", "wayback machine", "has been saved on",
    "archived on", "snapshot taken")


def embedded_original_url(url):
    """The pre-Wayback URL embedded in a web.archive.org/web/<ts>/<url>
    snapshot URL, else None."""
    m = _WAYBACK_ARCHIVED_RE.match(str(url or ""))
    return m.group(2) if m else None


def wayback_raw_snapshot_url(snap_url):
    """Raw (id_) Wayback variant of a snapshot URL: serves the archived
    bytes (e.g. the PDF itself) instead of the HTML wrapper page."""
    m = _WAYBACK_ARCHIVED_RE.match(str(snap_url or ""))
    if not m or m.group(1).endswith("id_"):
        return None
    return (str(snap_url)[:m.start(1)] + m.group(1) + "id_/"
            + m.group(2))


def is_pdf_wrapper_source(url, page_source="", page_text="") -> bool:
    """True iff this evidence is a Wayback HTML wrapper around a PDF,
    or a binary PDF with no extractable text — never genuine page text.
    pdf-text sources (genuine extracted PDF text) are never wrappers.
    A .pdf URL whose cache holds real extracted plain text (no Wayback
    markers, no binary-pdf marker) is genuine text, not a wrapper."""
    src = str(page_source or "").lower()
    if "pdf-text" in src:
        return False
    if "binary-pdf" in src:
        return True
    original = embedded_original_url(url) or str(url or "")
    if not (is_pdf_url(url) or is_pdf_url(original)):
        return False
    if "wayback" in src or "web.archive.org" in str(url or "").lower():
        return True
    low_text = str(page_text or "").lower()
    return any(mk in low_text for mk in _WAYBACK_WRAPPER_MARKERS)


def _bounded_fetch_once(url: str):
    """One bounded fetch attempt (see bounded_fetch)."""
    pdf_expected = is_pdf_url(url)
    timeout = PDF_FETCH_TIMEOUT_S if pdf_expected else FETCH_TIMEOUT_S
    req = urllib.request.Request(url, headers=_fetch_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status = getattr(r, "status", 200)
            try:
                ctype = (r.headers.get_content_type()
                         if getattr(r, "headers", None) is not None else "")
            except Exception:
                ctype = str(getattr(r, "headers", {}))  # fallback below
            if pdf_expected or (ctype and "pdf" in str(ctype).lower()):
                raw = r.read(MAX_PDF_FETCH_BYTES + 1)
                if len(raw) > MAX_PDF_FETCH_BYTES:
                    raw = raw[:MAX_PDF_FETCH_BYTES]
            else:
                # Stream the head first: %PDF magic upgrades the cap
                # BEFORE the 400 KB HTML cap can truncate the body.
                raw = r.read(MAX_FETCH_BYTES + 1)
                if is_pdf_magic(raw):
                    rest = r.read(MAX_PDF_FETCH_BYTES - len(raw) + 1)
                    raw = raw + rest
                    if len(raw) > MAX_PDF_FETCH_BYTES:
                        raw = raw[:MAX_PDF_FETCH_BYTES]
                elif len(raw) > MAX_FETCH_BYTES:
                    raw = raw[:MAX_FETCH_BYTES]
    except urllib.error.HTTPError as e:
        return None, f"fetch-failed:HTTPError:{getattr(e, 'code', '?')}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return None, f"fetch-failed:{type(e).__name__}"
    if is_pdf_magic(raw) or pdf_expected:
        extracted = extract_pdf_text(raw)
        if extracted is not None:
            return extracted, f"fetched:http{status}:pdf-text"
        return raw.decode("utf-8", "replace"), f"fetched:http{status}:binary-pdf"
    return extract_main_article_text(raw.decode("utf-8", "replace")), \
        f"fetched:http{status}"


def _fetch_usable(text, status) -> bool:
    """True iff a fetch result is usable page evidence (never a
    block/error/empty/binary page)."""
    if text is None:
        return False
    usable, _cat, _reason = _evaluate_raw(text)
    return usable is not None


def wayback_snapshot(url: str):
    """(snapshot_url, timestamp) from the Wayback availability API,
    or (None, None). HTTP(S) URLs only; failures are silent (the
    caller falls back to unverifiable, never fabricated content)."""
    try:
        scheme = urllib.parse.urlsplit(str(url)).scheme.lower()
    except ValueError:
        return None, None
    if scheme not in ("http", "https"):
        return None, None
    api = WAYBACK_AVAILABLE_API.format(url=urllib.parse.quote(str(url), safe=""))
    req = urllib.request.Request(api, headers=_fetch_headers())
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as r:
            doc = json.loads(r.read(65_537).decode("utf-8", "replace"))
    except Exception:
        return None, None
    closest = ((doc.get("archived_snapshots") or {}).get("closest") or {})
    snap, ts = closest.get("url"), closest.get("timestamp")
    if not snap:
        return None, None
    return str(snap), str(ts or "")


def _bounded_fetch_wayback(url: str):
    """Bounded fetch of the archived snapshot; status is marked
    `wayback:<timestamp>:<fetch-status>` so the model/caller knows
    the text is archived, not live. For a PDF snapshot whose first
    fetch yields wrapper/binary text, also try the raw `id_` variant
    (the archived PDF bytes themselves) + extraction before giving up."""
    snap, ts = wayback_snapshot(url)
    if not snap:
        return None, "wayback:no-snapshot"
    text, status = _bounded_fetch_once(snap)
    if (is_pdf_url(url) or is_pdf_url(snap)) \
            and "pdf-text" not in status and _fetch_usable(text, status) is False:
        raw_url = wayback_raw_snapshot_url(snap)
        if raw_url:
            raw_text, raw_status = _bounded_fetch_once(raw_url)
            if "pdf-text" in raw_status or _fetch_usable(raw_text, raw_status):
                return raw_text, f"wayback:{ts}:{raw_status}:pdf-raw"
    return text, f"wayback:{ts}:{status}"


def bounded_fetch(url: str):
    """Bounded fetch with resilience, for an uncached/unusable URL.
    Returns (text, status_str). PDF-aware: .pdf URLs (and sources later
    shown PDF by content-type or %PDF magic while streaming) use the
    15 MB / 90 s budget; everything else keeps 400 KB / 30 s. Every
    attempt sends browser headers. On block/403/empty/missing/binary
    (i.e. any unusable result) the live fetch is retried ONCE; for
    still-unusable HTTP(S) pages a Wayback snapshot is fetched
    (bounded, marked `wayback:<ts>` in the status). A PDF that yields
    no extractable text after all routes (scanned image) returns the
    raw decoded body with a `:binary-pdf` status, which review_link
    treats as unverifiable (never as page evidence, never OCR'd)."""
    text, status = _bounded_fetch_once(url)
    if _fetch_usable(text, status):
        return text, status
    text, status = _bounded_fetch_once(url)  # exactly one retry
    if _fetch_usable(text, status):
        return text, status
    wb_text, wb_status = _bounded_fetch_wayback(url)
    if wb_text is not None and _fetch_usable(wb_text, wb_status):
        return wb_text, wb_status
    return text, f"{status};{wb_status}"


def build_prompt(url, title="", summary="", name="", iso3="",
                 record_summary="", page_text="", page_source=""):
    # Full main-article / full extracted-PDF text up to the large caps
    # (120k HTML / 150k PDF) so verdicts are not truncation artifacts;
    # `text_truncated` in the verdict records when even that bound hit.
    page_cap = page_cap_for(url, page_source)
    lines = [
        f"URL: {url}",
        f"Stored title: {title or '(none)'}",
        f"Stored summary: {summary or '(none)'}",
        f"Record jurisdiction: {name or '(unknown)'} ({iso3 or '?'})",
        f"Record summary context: {(record_summary or '')[:1200] or '(none)'}",
        f"Page text source: {page_source or 'none'}",
        "PAGE TEXT (verify the stored description against this; it may be truncated):",
        (page_text or "(no page text available)")[:page_cap],
    ]
    return "\n".join(lines)


_REQUIRED = {"keep": (bool, type(None)), "on_topic": (bool, type(None)),
             "context_only": bool,
             "rewritten_summary": (str, type(None)), "note": str}


def validate_verdict(v, url, model, spend, text_truncated=False) -> dict:
    """Strict verdict schema check + normalization; raises ValueError.
    keep/on_topic are bool, or BOTH null for the distinct
    `unverifiable` verdict (poisoned/unusable cache; see
    make_unverifiable_verdict) — a null keep is never a drop."""
    if not isinstance(v, dict):
        raise ValueError("verdict is not a JSON object")
    for k, types in _REQUIRED.items():
        if k not in v or not isinstance(v[k], types):
            raise ValueError(f"verdict key {k!r} missing/wrong type")
    if v["keep"] is None:
        if v["on_topic"] is not None or v["context_only"] \
                or v["rewritten_summary"] is not None:
            raise ValueError("unverifiable verdict requires on_topic=null, "
                             "context_only=false, rewritten_summary=null")
    elif v["on_topic"] is None:
        raise ValueError("on_topic=null only allowed with keep=null (unverifiable)")
    if v["keep"] and not v["rewritten_summary"]:
        raise ValueError("keep=true requires a rewritten_summary")
    if v["context_only"] and v["keep"]:
        raise ValueError("context_only and keep are mutually exclusive")
    if "text_truncated" in v and not isinstance(v["text_truncated"], bool):
        raise ValueError("verdict key 'text_truncated' must be bool")
    return {"url": url,
            "keep": None if v["keep"] is None else bool(v["keep"]),
            "on_topic": None if v["on_topic"] is None else bool(v["on_topic"]),
            "context_only": bool(v["context_only"]),
            "rewritten_summary": v["rewritten_summary"],
            "text_truncated": bool(v.get("text_truncated",
                                          text_truncated)),
            "note": v["note"], "model": model, "spend": spend}


def is_unverifiable_verdict(v) -> bool:
    """True iff `v` is the distinct unverifiable outcome (keep=null
    on_topic=null) — NOT an off-topic drop; appliers must not prune it."""
    return isinstance(v, dict) and v.get("keep") is None \
        and v.get("on_topic") is None


def make_unverifiable_verdict(url, model, page_source, reason):
    """Distinct verdict for blocked/unreadable/empty/missing pages.
    No model call is made; spend stays null (never fabricated)."""
    note = (f"Unverifiable: no usable page text ({reason}). The source "
            f"could not be verified from its cache or the bounded "
            f"re-fetch — blocked, unreadable or empty; needs re-fetch "
            f"with a working route/cache before any keep/drop decision.")
    return {"url": url, "keep": None, "on_topic": None,
            "context_only": False, "rewritten_summary": None,
            "text_truncated": False,
            "note": note, "model": model, "spend": None,
            "page_source": page_source,
            "cached": bool(page_source and page_source.startswith("cache:"))}


def _key() -> str:
    k = os.environ.get("OPENROUTER_KEY")
    if k:
        return k
    p = Path("/tmp/.openrouter_key")
    if p.exists():
        return p.read_text(encoding="utf-8").strip()
    raise RuntimeError("no OpenRouter credential: set OPENROUTER_KEY or "
                       "/tmp/.openrouter_key (same sources as "
                       "consolidate_record/provider_models)")


def call_model(system: str, user: str, model: str = MODEL,
               max_tokens: int = 2000, temperature: float = 0.2):
    """One OpenRouter chat call (mirrors consolidate_record.call_llm's
    plumbing). Returns (parsed_json, spend_or_None, raw_usage)."""
    body = {"model": model, "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    effort = os.environ.get("LANE_REASONING", "")
    if effort:
        body["reasoning"] = {"effort": effort}
    req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                 headers={"authorization": f"Bearer {_key()}",
                                          "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        doc = json.loads(r.read().decode("utf-8", "replace"))
    usage = doc.get("usage") or {}
    spend = usage.get("cost")
    content = ((doc.get("choices") or [{}])[0].get("message") or {}).get("content")
    if not content:
        raise ValueError("empty model content")
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    return json.loads(content), \
        (float(spend) if isinstance(spend, (int, float)) else None), usage


def review_link(url, title="", summary="", name="", iso3="",
                record_summary="", model=MODEL, caller=None,
                fetched_dir=FETCHED, fetch=True):
    """One link, one call. `caller(system, user, model)` is injectable for
    tests; default is call_model. Returns the verdict dict (schema in
    validate_verdict) plus page_source. Never mutates records."""
    raw, page_source = cached_page_raw(url, fetched_dir)
    page_text, category, reason = _evaluate_raw(raw)
    if page_text is not None and category == "pdf-text" and page_source:
        page_source += ":pdf-text"
    if page_text is None:
        # UNUSABLE or missing cache: ONE bounded_fetch call (which
        # internally retries once and falls back to Wayback for
        # HTTP(S); see bounded_fetch). A poisoned cache is never
        # treated as off-topic evidence.
        if fetch:
            fetched_text, fetch_source = bounded_fetch(url)
            live_text, live_cat, live_reason = _evaluate_raw(fetched_text) \
                if fetched_text is not None else (None, "missing", "fetch failed")
            if live_text is not None:
                page_text, page_source = live_text, fetch_source
                if page_source and ":pdf-text" in page_source:
                    page_source += ":refetch"
            else:
                src = page_source or fetch_source or "cache-missing"
                detail = (f"cache {category}: {reason}; re-fetch "
                          f"{live_cat}: {live_reason} ({fetch_source})")
                return make_unverifiable_verdict(url, model, src, detail)
        else:
            src = page_source or "cache-missing"
            return make_unverifiable_verdict(
                url, model, src, f"cache {category}: {reason}; fetch disabled")
    # WRAPPER/BINARY-ONLY safety: a Wayback HTML wrapper around a PDF
    # (or any binary PDF with no extractable body) is never evidence.
    # bounded_fetch already attempted the actual PDF (direct, Wayback
    # snapshot, raw id_ variant) during the fetch route above; with
    # fetch disabled / cache-only the wrapper is unverifiable outright.
    # Only genuine extracted text may yield keep/on_topic (below).
    if is_pdf_wrapper_source(url, page_source, page_text):
        src = page_source or "cache-missing"
        detail = ("wrapper/binary-pdf only: no extractable body text "
                  f"(page_source={src}); actual-PDF fetch+extract "
                  "attempted and yielded no text")
        v = make_unverifiable_verdict(url, model, src, detail)
        v["text_truncated"] = text_is_truncated(
            page_text, url, page_source)
        return v
    truncated = text_is_truncated(page_text, url, page_source)
    user = build_prompt(url, title, summary, name, iso3, record_summary,
                        page_text or "", page_source or "")
    parsed, spend = (caller(SYSTEM, user, model) if caller
                     else (lambda t: (t[0], t[1]))(
                         call_model(SYSTEM, user, model)))
    verdict = validate_verdict(parsed, url, model, spend,
                               text_truncated=truncated)
    verdict["page_source"] = page_source
    verdict["cached"] = bool(page_source and page_source.startswith("cache:"))
    # NEGATIVE-VERDICT SAFETY: a negative call from a truncated extract
    # is not established off-topicness (the relevant section may sit
    # past the cap). Downgrade to unverifiable; the flag+note survive
    # so the re-review wave can target it. Positive on_topic=true from
    # partial text is kept as-is (presence in a prefix IS evidence).
    if truncated and verdict.get("on_topic") is False:
        v = make_unverifiable_verdict(
            url, model, page_source,
            TRUNCATED_NEGATIVE_NOTE
            + f" (page_source={page_source}; "
              f"{len(page_text or '')} chars extracted, cap "
              f"{page_cap_for(url, page_source)}; model said "
              f"keep={verdict.get('keep')}, on_topic="
              f"{verdict.get('on_topic')})")
        v["note"] = (f"Unverifiable: {TRUNCATED_NEGATIVE_NOTE}. "
                      f"Model negative from partial text "
                      f"(keep={verdict.get('keep')}, "
                      f"on_topic={verdict.get('on_topic')}); "
                      f"original note: {verdict.get('note') or ''}")
        v["text_truncated"] = True
        v["spend"] = spend
        return v
    if truncated:
        verdict["note"] = (str(verdict.get("note") or "")
                           + " [note: extract truncated at prompt cap; "
                           "text_truncated=true]")
    return verdict


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--summary", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--iso3", default="")
    ap.add_argument("--record-summary", default="")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--dry-run", action="store_true",
                    help="print the prompt; no model call, no fetch")
    ap.add_argument("--no-fetch", action="store_true",
                    help="never fetch uncached URLs (cache-only)")
    args = ap.parse_args(argv)
    if args.dry_run:
        raw, src = cached_page_raw(args.url)
        text, category, reason = _evaluate_raw(raw)
        if text is None:
            print(f"[cache unusable: {category}: {reason}; a live review "
                  f"would attempt one bounded re-fetch, then emit "
                  f"unverifiable if still unusable]", file=sys.stderr)
        print(build_prompt(args.url, args.title, args.summary, args.name,
                           args.iso3, args.record_summary, text or "", src or ""))
        print(f"\n[system prompt: {len(SYSTEM)} chars; model={args.model}]",
              file=sys.stderr)
        return 0
    verdict = review_link(args.url, args.title, args.summary, args.name,
                          args.iso3, args.record_summary, model=args.model,
                          fetch=not args.no_fetch)
    print(json.dumps(verdict, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
