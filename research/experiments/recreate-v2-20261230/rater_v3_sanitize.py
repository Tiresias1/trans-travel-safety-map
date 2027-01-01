#!/usr/bin/env python3
"""rater_v3 input rules applied to every text before a rater sees it.

Research files are never edited; these rules act on the rendered copy.

  1. A sentence that states an earlier (V1) band or score value FAILS the build.
  2. Process/methodology notes about scores, bands and V1 ("no rating assigned",
     "the V1 band is contract metadata only") are not evidence: they are
     omitted, and every omission is reported.
  3. Any V1 / contract-band reference that survives rule 2 FAILS the build.
  4. Accented spellings of the region's own identity terms (the harness gate is
     ASCII-only) are neutralised like the unaccented ones.
"""
from __future__ import annotations

import re
import unicodedata

# --- rule 1: stated values ------------------------------------------------- #

_ANCHOR = re.compile(
    r"\bV-?1\b|\bcontract\b[^.;]*\bband\b|\bthe band\b|iterative[ _]?score|"
    r"\bband (?:label|value|recorded|supplied|carried|context)\b", re.I)
_VALUE = re.compile(
    r"\b(?:very[ _-]?high|very[ _-]?low|high|medium|moderate|low|severe|extreme|"
    r"critical|elevated|reduced)\b|\b[01]\.\d+\b|"
    r"\b\d{1,3}(?:\.\d+)?\s*(?:/\s*\d+|%|out of \d+)", re.I)
# The contract's own band strings (case-sensitive: third-party prose such as
# "at high risk" is evidence), and any "band: high" style assignment.
_BAND_STRING = re.compile(
    r"\b(?:Elevated|Reduced|High|Severe|Low) Risk\b|"
    r"\b(?:elevated|reduced|high|severe|low)_risk\b")
_BAND_ASSIGNMENT = re.compile(
    r"\bband\s*(?:is\b|was\b|=|:)\s*[\"'*`]*(?:very[ -]?)?"
    r"(?:high|medium|moderate|low|severe|elevated|reduced)\b", re.I)

# --- rule 2: process notes -------------------------------------------------- #

# Notes embedded inside a sentence that also carries evidence: cut the clause.
_CLAUSES = tuple(re.compile(p, re.I) for p in (
    r" ?\(no (?:score|rating)[^()]*?assigned\)",
    r", no score or rating assigned(?=,)",
    r"; no (?:score|rating)[^.;]{0,40}?(?:assigned|produced)(?=\.|$)",
    r"[;,] (?:never|not) (?:a )?score (?:inputs?|drivers?)\b",
    r"[;,]? out of scope as (?:direct )?score drivers(?: per the taxonomy)?",
    r" or score drivers\b",
    r" and is not used here as a rating\b",
))
# Whole sentences that are only about the research process.
_NOTES = tuple(re.compile(p, re.I) for p in (
    r"\bV-?1\b",
    r"\bcontract(?:'s|-| )(?:V1 )?(?:metadata|band|file)\b",
    r"\bband (?:label|value|recorded|supplied|carried|context)\b",
    r"\bno\b[^.;]{0,60}?\b(?:scores?|ratings?|band|risk grade)\b[^.;]{0,80}?"
    r"\b(?:assigned|produced|given|derived|copied)\b",
    r"^(?:\*\*)?(?:any |no )?(?:ratings?|scores?)\b(?:,| and| or|\.)",
    r"\bscoring(?: or provider|/aggregation)? calls?\b",
    r"\bis not scored\b",
    r"^no (?:score|rating)$",  # a truncated note at the end of a field
))

# --- rule 3: nothing of this may survive ------------------------------------ #

_RESIDUAL = re.compile(
    r"\bV-?1\b|\bcontract[- ](?:metadata|band)\b|\bband (?:label|value)\b|"
    r"iterative[ _]?score", re.I)

_SENTENCE_GAP = re.compile(r"((?<=[.!?;])[ \t]+(?=[A-Z0-9*`\"(\[-]))")
# Rendering collapses list fields to one line, leaving bullets mid-line.
_INLINE_BULLET = re.compile(r"^(?:- )+")
_BULLET = re.compile(r"^(\s*(?:[-*]|\d+\.) )?(.*)$", re.S)


def value_statements(text: str) -> list[str]:
    """Sentences that state an earlier band/score value (rule 1)."""
    found = []
    for line in text.split("\n"):
        for sentence in _SENTENCE_GAP.split(line)[::2]:
            if (_BAND_STRING.search(sentence) or _BAND_ASSIGNMENT.search(sentence)
                    or (_ANCHOR.search(sentence) and _VALUE.search(sentence))):
                found.append(sentence.strip())
    return found


def residual_mentions(text: str) -> list[str]:
    """Lines still referring to V1 / contract bands (rule 3)."""
    return [line.strip() for line in text.split("\n") if _RESIDUAL.search(line)]


def omit_process_notes(text: str, keep_lines: tuple = ()) -> tuple[str, list[str]]:
    """(text without process notes, what was omitted). Lines containing one of
    `keep_lines` are constant renderer instructions and stay untouched."""
    out, omitted = [], []
    for line in text.split("\n"):
        if any(chrome in line for chrome in keep_lines):
            out.append(line)
            continue
        bullet, body = _BULLET.match(line).groups()
        cut = body
        for clause in _CLAUSES:
            omitted += [m.group(0).strip() for m in clause.finditer(cut)]
            cut = clause.sub("", cut)
        parts = _SENTENCE_GAP.split(cut)  # sentence, gap, sentence, ...
        kept = ""
        for i in range(0, len(parts), 2):
            sentence = _INLINE_BULLET.sub("", parts[i].strip())
            if any(note.search(sentence) for note in _NOTES):
                omitted.append(parts[i].strip())
            else:
                kept += (parts[i - 1] if kept else "") + parts[i]
        if kept == body:
            out.append(line)
        elif kept.strip():
            out.append((bullet or "") + kept)
    return "\n".join(out), omitted


# --- rule 4: accented identity terms --------------------------------------- #

def fold(text: str) -> str:
    """Text without diacritics."""
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def _folded_with_origin(text: str) -> tuple[str, list[int]]:
    """fold(text) and, per folded character, its index in text (plus the end)."""
    folded, origin = [], []
    for index, char in enumerate(text):
        pieces = char if char.isascii() else fold(char)
        folded.append(pieces)
        origin.extend([index] * len(pieces))
    origin.append(len(text))
    return "".join(folded), origin


def neutralize_accented(text: str, terms: list[tuple[str, str, bool]]
                        ) -> tuple[str, list[str]]:
    """Replace accented spellings of `terms` ((term, replacement, match_case)).

    Only spans that differ from their folded form are touched: unaccented hits
    are the harness gate's business and keep excluding the region.
    """
    replaced = []
    folded, origin = _folded_with_origin(text)  # refreshed only after an edit
    for term, replacement, match_case in terms:
        pattern = re.compile(rf"\b{re.escape(fold(term))}\b",
                             0 if match_case else re.I)
        edited = False
        for match in reversed(list(pattern.finditer(folded))):
            start, end = origin[match.start()], origin[match.end()]
            span = text[start:end]
            if span != match.group(0):
                replaced.append(span)
                text = text[:start] + replacement + text[end:]
                edited = True
        if edited:
            folded, origin = _folded_with_origin(text)
    return text, replaced
