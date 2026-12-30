#!/usr/bin/env python3
"""Self-check for synthetic_anchors_v2.md (V2 recreation anchor set).

Stdlib only, fully offline, no network. Verifies:
  1. exactly 50 vignette IDs, in the expected order
     (levels 0.05,0.15,...,0.95 x letters A-E, ascending);
  2. every vignette paragraph has a word count within [100, 170];
  3. no duplicate headings (### vignette IDs and ## Target levels);
  4. no V1 proper-noun leakage: a built-in list of fictional names
     extracted from the V1 anchor files
     (country-calibration-audit/anchors/synthetic_anchors_v4.md and
     country-calibration-audit/anchors/synthetic_anchors.md) must not
     appear anywhere in the V2 text;
  5. the file is ASCII-safe UTF-8 (every codepoint < 128);
  6. the required header lines (date, author model, fictional disclaimer,
     V2 recreation line) are present.

Exit code 0 only if every check passes.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANCHORS = HERE / "synthetic_anchors_v2.md"

LEVELS = ["0.05", "0.15", "0.25", "0.35", "0.45",
          "0.55", "0.65", "0.75", "0.85", "0.95"]
LETTERS = ["A", "B", "C", "D", "E"]
EXPECTED_IDS = [lv + "-" + ch for lv in LEVELS for ch in LETTERS]
MIN_WORDS, MAX_WORDS = 100, 170

# V1 fictional proper nouns (jurisdictions, sites, institutions), extracted
# from synthetic_anchors_v4.md and synthetic_anchors.md. Data, not logic.
V1_PROPER_NOUNS = [
    # from synthetic_anchors_v4.md
    "Alderland", "Aldermere", "Amhalor", "Ashford", "Belvane", "Branthol",
    "Brayelia", "Brindleport", "Brindlewick", "Caldera", "Dalkhet", "Drellia",
    "Karst", "Karthovia", "Kestrel", "Luristan", "Luskaine", "Marisol",
    "Marovik", "Meridia", "Nivala", "Norathia", "Oskara", "Ossara",
    "Ostravia", "Ostrovia", "Qarren", "Qorinda", "Redan", "Sahrun", "Saruth",
    "Sefra", "Selmira", "Solmere", "Tambera", "Tamirra", "Tarnov", "Tarosven",
    "Thalmera", "Valdoria", "Varnalia", "Vellandra", "Vellmar", "Vellmaris",
    "Vessalia", "Vesskar", "Vesskaria",
    # from synthetic_anchors.md
    "Alvessa", "Amorel", "Avalet", "Avelune", "Caliven", "Ceravi", "Corvalis",
    "Denvara", "Doravel", "Doreth", "Elunai", "Esmara", "Evalora", "Ilvora",
    "Isvera", "Iveran", "Kaldora", "Kalema", "Kelora", "Lemerath", "Lemora",
    "Malver", "Melavi", "Miravel", "Nerith", "Nivaro", "Norevan", "Norvella",
    "Orenna", "Orsana", "Orvath", "Ovessa", "Pelora", "Quenora", "Savorek",
    "Serova", "Solenai", "Soreva", "Talvera", "Tarelis", "Teravi", "Ulvera",
    "Umbera", "Valess", "Varethis", "Veleda", "Veluna", "Veressi", "Vinora",
]

# V1 multiword institution / law / site names (case-sensitive phrases).
V1_PHRASES = [
    "Border Integrity Agency", "Visitor Conduct Register",
    "Public Morality Travel Order", "Civic Order Police",
    "Municipal Quietude Bylaw", "Ministry of Visitor Welfare",
    "Accommodation Compliance Office", "Visitor Lodging Regulation",
    "National Health Transit Directorate", "Medical Border Directive",
    "Equal Passage Act", "Hospitality Standards Authority",
    "Redan Transit Cells", "Qarren Point", "White Mosque",
    "Ashford Remand Prison", "Karst Central Facility",
]

REQUIRED_HEADER_PARTS = [
    "Date: 2026-12-30",
    "Author model:",
    "Every jurisdiction, institution, case and finding below is fictional",
    "V2 recreation set: authored fresh for the rerun-proof pilot; "
    "V1 anchor texts are not reused (D1 shared-anchor decision reserved for promotion).",
]


def main() -> int:
    failures = []

    raw = ANCHORS.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        print("FAIL: file is not valid UTF-8: %s" % exc)
        return 1

    # --- check 5: ASCII-safe UTF-8 -------------------------------------
    non_ascii = sorted({c for c in text if ord(c) > 127})
    if non_ascii:
        failures.append("non-ASCII codepoints present: %r" % non_ascii)
    else:
        print("PASS: ASCII-safe UTF-8 (all codepoints < 128)")

    # --- parse headings and paragraphs ----------------------------------
    ids = []
    targets = []
    word_counts = {}
    cur_id = None
    buf = []

    def flush():
        nonlocal cur_id, buf
        if cur_id is not None:
            word_counts[cur_id] = len(" ".join(buf).split())
        cur_id = None
        buf = []

    for line in text.splitlines():
        m = re.match(r"^### (\d\.\d+-[A-E])$", line)
        if m:
            flush()
            cur_id = m.group(1)
            ids.append(cur_id)
            continue
        if line.startswith("## "):
            flush()
            tm = re.match(r"^## Target (\d\.\d+)$", line)
            if tm:
                targets.append(tm.group(1))
            continue
        if cur_id is not None and line.strip():
            buf.append(line.strip())
    flush()

    # --- check 1: exactly 50 IDs in the expected order ------------------
    if ids == EXPECTED_IDS:
        print("PASS: exactly 50 vignette IDs in expected ascending order")
    else:
        failures.append(
            "ID sequence mismatch: expected %d ids %s..%s, got %d ids %s..%s"
            % (len(EXPECTED_IDS), EXPECTED_IDS[0], EXPECTED_IDS[-1],
               len(ids), ids[0] if ids else "?", ids[-1] if ids else "?"))
        for i, (got, want) in enumerate(zip(ids, EXPECTED_IDS)):
            if got != want:
                failures.append("first mismatch at position %d: got %s want %s"
                                % (i, got, want))
                break

    # --- check 3: no duplicate headings ---------------------------------
    if len(set(ids)) == len(ids):
        print("PASS: no duplicate ### vignette headings")
    else:
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        failures.append("duplicate ### headings: %s" % dupes)
    if targets == LEVELS and len(set(targets)) == len(targets):
        print("PASS: ## Target levels match expected order, no duplicates")
    else:
        failures.append("## Target levels mismatch or duplicated: %s" % targets)

    # --- check 2: word counts in [100, 170] ------------------------------
    out_of_range = {k: v for k, v in word_counts.items()
                    if not (MIN_WORDS <= v <= MAX_WORDS)}
    missing = [i for i in EXPECTED_IDS if i not in word_counts]
    if missing:
        failures.append("vignettes with no paragraph text: %s" % missing)
    if out_of_range:
        failures.append("word counts outside [%d, %d]: %s"
                        % (MIN_WORDS, MAX_WORDS, out_of_range))
    if not missing and not out_of_range:
        lo = min(word_counts.values())
        hi = max(word_counts.values())
        print("PASS: all 50 vignette word counts within [%d, %d] (min=%d, max=%d)"
              % (MIN_WORDS, MAX_WORDS, lo, hi))
    for vid in EXPECTED_IDS:
        if vid in word_counts:
            print("  %s: %d words" % (vid, word_counts[vid]))

    # --- check 4: no V1 proper-noun leakage ------------------------------
    leaks = []
    for name in V1_PROPER_NOUNS:
        if re.search(r"\b" + re.escape(name) + r"\b", text):
            leaks.append(name)
    for phrase in V1_PHRASES:
        if re.search(r"\b" + re.escape(phrase) + r"\b", text):
            leaks.append(phrase)
    if leaks:
        failures.append("V1 proper-noun leakage detected: %s" % leaks)
    else:
        print("PASS: no V1 proper-noun leakage (%d names + %d phrases checked)"
              % (len(V1_PROPER_NOUNS), len(V1_PHRASES)))

    # --- check 6: required header parts ----------------------------------
    missing_header = [p for p in REQUIRED_HEADER_PARTS if p not in text]
    if missing_header:
        failures.append("missing required header parts: %s" % missing_header)
    else:
        print("PASS: required header parts present (date, author model, "
              "fictional disclaimer, V2 recreation line)")

    print()
    if failures:
        print("RESULT: FAIL (%d problem(s))" % len(failures))
        for f in failures:
            print("  - " + f)
        return 1
    print("RESULT: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
