# CASCADE-2 remainder diagnosis — ADM1 410 + country 14 uncovered units

Date: 2026-12-18 (HEAD `c9817502`, cache v=20261130l). READ-ONLY offline
diagnosis. No cascade/rerate/model calls were made; no code/data files were
edited. The separate ADM1 rerate follow-up93 run was not touched and is out
of scope (the 410 below are cascade rejected/gap units only).

## Sources and method

Persisted records inspected:

- `runs/dossier-quality-cascade-adm1-cascade2-20261130/results.jsonl`
  (1,202 records: 792 written, 397 rejected, 13 `gap_no_json`).
- `runs/dossier-quality-cascade-cascade2-20261130/results.jsonl`
  (26 records: 12 written, 11 rejected, 3 `gap_no_json`).
- CASCADE-2 amendments in `adm1-rerun-report.md` and
  `all-countries-rerun-report.md` (attempted/written counts cross-check:
  ADM1 1,202/792, country 26/12 — both match the files above).
- Gate code: `harness.py` `_NAME_STOP` (line 736), `_GATE_CHROME`
  (line 748), `_name_tokens`, `division_identity_terms`,
  `country_identity_terms`, `find_identity_leaks` (word-boundary
  `\b…\b`; ISO3 matched case-sensitively, everything else
  case-insensitively); `dossier_quality_cascade.py` `blind_gate`
  (identity leaks + regex failsafe on focal/parent/ISO tokens) and the
  cascade validation order in `main()`; `tools/consolidate_record.py`
  `valid_summary` / `validate_output` regexes.

**Persistence limit (important).** For `rejected` records the generated
dossier text is **not persisted** — only `status`, `problems` (list of
strings), `before_*`, `usage`/`cost_usd`, sweep verdict/confidence.
Classification below is therefore from the stored `problems` strings
only. For gate records the stored strings do include the matched token
surface forms (`identity leaks […]`), which is what makes the
token-level classification possible. For `gap_no_json` records only
`content_head`/`content_tail` (first/last 500 chars of the model
response), `problems` absent, and `usage` are stored.

**Validator order matters.** In `dossier_quality_cascade.py` the checks
run in sequence and short-circuit: (1) `valid_summary` per visible
field + `validate_output` (META_NARRATIVE, VIS_ANON, NATIONAL_DISPLACED,
HISTORICAL_OVERREACH, GENERIC_TRAVEL_OUT, DEAD_SOURCE, RAW_STATUTE);
(2) only if clean, the summary-length-collapse guard; (3) only if
still clean, `blind_gate`. The problem categories below are therefore
mutually exclusive by construction: non-gate records were never
gate-checked on that attempt, and gate records are guaranteed clean on
all earlier validators on that attempt.

**Token-source reconstruction.** For each gate record, each stored
token was matched against the current `data/admin1.json` /
`data/countries.json` names to classify its source: exact focal name,
focal distinctive token (≥4 letters, not in `_NAME_STOP`), sibling
distinctive token, parent distinctive token, exact parent name,
derived demonym (focal/sibling/parent), phrase/other term. A secondary
manual bucketing splits tokens into generic/common-word carriers vs
distinctive proper-name tokens. Note the gate's `_NAME_STOP` already
contains `national, states, saint, trans, island, territory, north,
south, east, west, central, province, region, district, state, city,
county, capital, autonomous, division, proper, new, prefecture,
governorate` — added after the 20261130 cascade false-positive audit
(trans 30, national 19, states 16, Saint 14 records). CASCADE-2 was run
under that fixed gate; the residuals below are what remains.

Substring artifacts: **none found, by construction.** Both
`find_identity_leaks` and the cascade regex failsafe use word
boundaries, and ISO3 is case-sensitive exact-uppercase. No stored gate
token in either scope is an ISO3 code (0 hits — uppercase-token scan
and per-record ISO equality both empty), and no token is a bare
substring hit (the pre-CASCADE-2 THA-in-"that" class is already fixed).
Remaining "homograph" hits (e.g. `point`, `cross`, `long`, `Sing`) are
whole-word matches on common English words that happen to be
name tokens — classified under generic carriers below, not substring
artifacts.

## ADM1 — the 410 uncovered (397 rejected + 13 gap_no_json)

### Headline composition

| Category | n | % of 410 | Validator / gate |
|---|---|---|---|
| Blind-gate, distinctive-token true leaks | 187 | 45.6% | `blind_gate` |
| Blind-gate, generic-carrier only | 64 | 15.6% | `blind_gate` |
| Summary length collapse | 107 | 26.1% | collapse guard (stage 2) |
| `valid_summary` invalid | 27 | 6.6% | stage 1 |
| Other `validate_output` validators | 12 | 2.9% | stage 1 |
| `gap_no_json` | 13 | 3.2% | generation/parse failure |
| **Total** | **410** | 100% | |

By sweep verdict: THIN 315, POSTURE_EXCLUDED 95. Confidence: medium
272, high 138. (No STATS_MINUTIAE in the remainder.)

### (a) Blind-gate rejections: 251 records

Problem occurrences: 748 `identity leaks` (blindSummary 233,
blindTangential 180, blindOutOfScope 169, blindLocalsOnly 166) and 618
regex-failsafe hits. 177 of 251 records carry a regex-failsafe hit
(exact focal name / parent name / ISO word in blind text — by
construction a true leak, ISO excluded as noted above); 74 are
identity-only (token/demonym/sibling-term hits with no exact
full-name/parent regex hit). 155 records hit all four blind fields;
72 hit exactly one.

Token-source classification of all 361 record-token incidences
(312 distinct surface tokens):

| Token source | Incidences |
|---|---|
| Exact focal name | 175 |
| Focal distinctive token | 126 |
| Sibling distinctive token | 44 |
| Parent distinctive token | 6 |
| Exact parent name | 3 |
| Focal derived demonym | 2 (`Polish`, `Syrmian`) |
| Sibling derived demonym | 1 (`Slavonian`) |
| Exact sibling name | 1 (`Western Province`) |
| Phrase/other term | 3 (`Samburu assembly`, `Nantou County government`, `Istanbul`*) |

\* `Rize` / token `Istanbul`: a sibling-province name in blindTangential
(current data has no `Istanbul`-named sibling record under TUR in the
snapshot form used here, so the classifier fell through; substantively
it is a sibling-name leak in blind text — a true leak either way).

Top tokens by records (surface forms, case-sensitive as stored;
case-insensitive merges in brackets where different):

| Token | Records |
|---|---|
| `municipality` | 9 |
| `point` | 7 |
| `centre` | 6 |
| `islands` | 5 |
| `highlands` | 5 |
| `rural` | 4 |
| `cross` (+`Cross` = 4 merged) | 3 |
| `administrative` | 3 |
| `territories` | 3 |
| `Town`/`town` | 3 merged |
| `federal`, `northern`, `republic`, `southern`, `other`, `United`, `western` | 2 each |
| `Saint Joseph`, `Joseph`, `John`, `Buri`, `Santiago`, `Juan`, `urban` | 2 each |
| All remaining distinct tokens | 1 each (~270 tokens) |

**Tier split (manual generic-vs-distinctive bucketing of stored tokens):**

- **Distinctive true leaks — 187 records (must keep rejecting).**
  169 carry a regex-failsafe exact-name hit with at least one
  distinctive token (e.g. `Saint Joseph` ×2 records, `La Paz`,
  `Colón`, `Al Butnan`, `Jammu and Kashmīr`, plus ~160 single-record
  focal names), and 18 are identity-only with a distinctive token
  (Cherkasy, Hudaydah, Abyan, Nitra, Narathiwat, Trang, Prachin Buri,
  Kotor, Hela, Guna, Matagalpa, Jinotega, Chalatenango, Polish,
  Slavonian/Syrmian, Istanbul-in-Rize, Tennessee-in-Missouri,
  Juan-in-Rivas). These are generated blind fields containing the
  focal/sibling/parent identity — exactly what the gate exists to
  catch. A gate change must not rescue these.
- **Generic-carrier only — 64 records.** Every stored token is a
  common English/division-type word: `municipality` (9 records, mostly
  Montenegro/China `… Municipality` focals where the bare word — not
  the full name — matched), `centre` (6), `islands` (5), `highlands`
  (5, all via PNG sibling token), `point` (4 sole-token; 7 total),
  `cross`, `administrative`, `territories` (plural-form gaps:
  `island`/`territory` are stopped, `islands`/`territories` are not),
  `rural`, `federal`, `republic`, directional adjectives
  `northern/southern/western/eastern` (the stop list has
  `north/south/east/west` but not the adjectival forms), `other`,
  `United`, `oblast`, `town`, `park`, `canton`, `kraj`, `contiguous`,
  `long`, `coast`, `urban`, `lower`, `maakond`, and single-word focal
  names used as ordinary words (`South`, `North`, `Southwest`,
  `Central`, `Oriental`, `Midlands`, `Centre`, `Western` — 8 records
  where the exact-focal regex hit is itself a generic word).
  Sub-split: 56 identity-only generic + 8 generic exact-name.

Nothing in the stored fields distinguishes, for the 64, whether the
blind prose used the word generically ("exposure points", "rural
areas", "the centre") or referentially ("the Centre region") — the
gate cannot either, from surface form alone. They are classified
"generic-carrier" because the token itself carries no distinctive
identity beyond words the subject vocabulary uses constantly.

### (b) Non-gate validator rejections: 146 records

These never reached the gate. A gate change would not have rescued
any of them on the CASCADE-2 attempt.

- **Summary length collapse — 107 records (26.1% of the 410), the
  single largest non-gate category.** Guard: old summary ≥500 chars
  and regenerated <50% of old. New lengths 155–965 chars (median
  394) vs old 626–2,685 (median 1,473). The generator produced stub
  summaries against substantial existing summaries. This is a
  generation-length failure, not a gate issue.
- **`valid_summary` invalid — 27 records** (75 field occurrences:
  summary 27, tangentialFactors 16, localsOnly 16, outOfScopeNotes
  16; 16 records all-four-fields, 11 summary-only). `valid_summary`
  requires non-empty, ≤16,000 chars, 1–12 `<p` paragraphs. Generated
  text is not persisted, so which sub-condition failed cannot be
  determined from stored fields; 24 of 27 had before-summary <500
  chars (thin-stub inventories), a correlation only.
- **Other `validate_output` — 12 records.** VIS_ANON blind-vocabulary
  in visible text: 9 records / 12 occurrences (Rio Grande do Sul,
  Bács-Kiskun, Cerro Largo, Nakhon Nayok Province, Beijing
  Municipality, Qena Governorate, Puerto Rico, South Darfur, Belait).
  NATIONAL_DISPLACED ("claims the national framework does not govern
  here"): 3 records (Capital Territory (Honiara), Berane
  Municipality, Hà Tĩnh). No META_NARRATIVE, HISTORICAL_OVERREACH,
  GENERIC_TRAVEL_OUT, DEAD_SOURCE or RAW_STATUTE hits in the ADM1
  remainder.

### (c) `gap_no_json` — 13 ADM1 records

Stored: `content_head`/`content_tail` (≤500 chars each), `usage`,
cost. Sub-classification from those slices only:

| Nature | n | Records |
|---|---|---|
| Output-cap truncation at 16,000 output tokens (empty or mid-string JSON) | 4 | Niger (16,000; JSON cut mid-summary), Florida (16,000; cut mid-string), Eastern Highlands Province (16,000; empty content), Ho Chi Minh (16,000; empty) |
| Prose reasoning, no JSON at all | 2 | Saint Thomas Middle Island ("Let me analyze this…"), Long Island ("Let me produce a region dossier…") |
| Tool-call echo instead of JSON | 1 | Nyamira (119 output tokens; content is repeated `<tool_call>`) |
| JSON-like but unparseable by the cascade extractor (truncated stub or fails balanced-object recovery; slices end mid-sentence/mid-key or at `</p>"}`) | 6 | Delta Amacuro, Canaries, Dire Dawa (151 tokens, head==tail stub), Indiana, Canton Grevenmacher, Niamey |

3 of the 13 cost $0 / near-zero or are tiny-output failures; the rest
were paid attempts. No transport failures are recorded in the
410 (statuses are only `rejected`/`gap_no_json`).

## Country — the 14 uncovered (11 rejected + 3 gap_no_json)

| ISO3 | Name | Status | Recorded reason (stored `problems` / gap nature) |
|---|---|---|---|
| BLR | Belarus | rejected | HISTORICAL_OVERREACH in tangentialFactors |
| BMU | Bermuda | rejected | Blind-gate true leak: exact focal name `Bermuda` in all 4 blind fields (identity + regex ×4) |
| CUW | Curaçao | rejected | Blind-gate true leak: exact focal name `Curaçao` in all 4 blind fields (identity + regex ×4) |
| FJI | Fiji | rejected | META_NARRATIVE (tangentialFactors) + HISTORICAL_OVERREACH (outOfScopeNotes) |
| FRA | France | gap_no_json | JSON-like content at both slices, 12,553 output tokens; extractor failed (not at cap) |
| GRL | Greenland | rejected | VIS_ANON blind vocabulary in visible text (tangentialFactors) |
| HND | Honduras | rejected | HISTORICAL_OVERREACH (summary) |
| MDA | Moldova | gap_no_json | Output-cap truncation: 16,000 tokens, JSON cut mid-string |
| MWI | Malawi | rejected | Blind-gate true leak: demonym `Malawian` in blindSummary (identity-only, 1 field) |
| PSE | Palestinian Territories | gap_no_json | Output-cap truncation: 16,000 tokens, JSON cut mid-string |
| TCA | Turks and Caicos Islands | rejected | VIS_ANON blind vocabulary in visible text (summary + tangentialFactors) |
| TCD | Chad | rejected | META_NARRATIVE edit-narrative/pipeline jargon (tangentialFactors) |
| TTO | Trinidad and Tobago | rejected | META_NARRATIVE (outOfScopeNotes) |
| WLF | Wallis and Futuna | rejected | Blind-gate true leak: exact focal name `Wallis and Futuna` (+ `Wallis`, `Futuna`) in all 4 blind fields (identity + regex ×4) |

Country composition: blind-gate true leaks 4 (BMU, CUW, MWI, WLF — no
generic-carrier gate records, no ISO3-exact hits); non-gate
`validate_output` 7 (HISTORICAL_OVERREACH 3 records counting FJI,
META_NARRATIVE 3, VIS_ANON 2 — FJI in two categories);
`valid_summary` invalid 0; length collapse 0; `gap_no_json` 3
(2 at the 16,000-token cap, 1 unparseable-but-substantial). A gate
change rescues **0 of 14** country units.

## Candidate general fixes — offline gate-pass estimates (ADM1)

Method: re-evaluate the 251 gate records' stored tokens against a
candidate addition to `_NAME_STOP`. A record counts as rescued only
if **every** stored token is removable by the addition **and** no
token equals the focal/parent/sibling full name or contains a
phrase separator — because adding a word to `_NAME_STOP` removes
terms derived from that token but does **not** remove full-name terms
(`division_identity_terms` always adds the full name), so
single-word focals like `South`/`Centre` are not rescued by stopping
the token. These are exact upper bounds for "would have passed the
gate on the CASCADE-2 attempt if only these tokens were stopped";
a fresh regeneration is a new stochastic attempt and may fail
anywhere else. Non-gate (146) and gap (13) ADM1 records, and all 14
country records, are rescued by **no** gate change on their recorded
attempts (they failed earlier stages or never produced JSON).

| Candidate (general, no unit special-casing) | ADM1 gate-pass (of 251 gate / of 410) | Country (of 14) |
|---|---|---|
| A. Narrow/plural-gap stop set: `municipality, islands, territories, centre, administrative, federal, republic, highlands` | **28** | 0 |
| R. A + `rural, point, cross, southern, northern, western, eastern, other, oblast` (recommended broad set) | **46** | 0 |
| B. R + `united` | 47 (delta = England only) | 0 |
| D. Maximal justified-ish set (B + `southwest, park, canton, kraj, contiguous, long, coast, midlands, oriental, south, north, lower, urban, maakond`) | 53 conservative (63 naive all-tokens-in-set) | 0 |
| Remove sibling terms from the gate entirely (approx. by token source) | ~36 | 0 — **not recommended**: sibling names are genuine blind-panel identity (e.g. `Istanbul` in Rize's blindTangential, `Tennessee` in Missouri); removing them weakens true-leak detection |
| Further `_GATE_CHROME` stripping | **0 evidenced** | 0 — the two existing chrome strings already cover the renderer header/DATA STATUS block; no stored gate token is a chrome phrase |

The 17 generic-only records not rescued even by set R are: 8
single-word generic focals (Western, Southwest, South, North,
Central, Oriental, Midlands, Centre — full-name terms persist),
Far North / Littoral / Centre-Nord (hit via sibling/focal `Centre`
full-name/token, persisting as full names), and 6 singleton-token
records (park, contiguous, long, canton, kraj, coast) covered only
by the maximal set D. Set D's extra 6 over R rest on single-record
tokens with weak general justification; `south/north` additions in D
add nothing conservative because the full focal names still match.

Even the maximal gate change (53) touches only 12.9% of the 410.
The recommended set R touches 46 (11.2% of 410, 18.3% of gate
records); the narrowest defensible set A touches 28 (6.8%).

## Recommendation on CASCADE-3

**Plainly: most remainders are not gate false positives, and a plain
identical CASCADE-3 regeneration over all 410 + 14 is not warranted.**

- ADM1: 187 of 410 (45.6%) are distinctive-token true leaks in blind
  fields and 3 of the 4 country gate records are exact focal names in
  every blind field (Malawi's is a true demonym leak). Regeneration
  alone systematically reproduces this failure: the generator writes
  focal identity into blind mirrors despite the substitution table.
  Genuine leaks belong in the existing leak-repair lane — which the
  cascade currently cannot feed, because rejected attempts discard
  the generated text (only `problems` are persisted).
- Another 146 ADM1 (35.6%) failed pre-gate validators that
  regeneration under the same prompt already failed once:
  length collapse 107, `valid_summary` 27, VIS_ANON/NATIONAL_DISPLACED
  12. The 13 gaps (like France/Moldova/PSE on the country side) are
  generation/parse failures, 6 of 16 total gaps at the 16,000-token
  output cap.
- At most 64 ADM1 (15.6%) are generic-carrier gate records, and a
  justified general stop-token fix rescues at most 46 of them
  (set R; 28 under the narrowest set A) — and 0 country units.

**If a CASCADE-3 is run at all, scope it narrowly and change the
general machinery, in this order:**

1. **Gate (ADM1 only, +46 upper bound):** add set R to
   `_NAME_STOP` in `harness.py` — `municipality, islands,
   territories, centre, administrative, federal, republic,
   highlands, rural, point, cross, southern, northern, western,
   eastern, other, oblast`. Strongest justification: plural gaps
   (`islands`/`territories` vs already-stopped singulars) and
   adjectival directions (`northern/southern/western/eastern` vs
   stopped `north/south/east/west`); the rest are division-type/
   landscape words in constant subject use. Hold `united` out
   (rescues 1 record, England, but `United` is half of a distinctive
   parent name class — `United States`, `United Kingdom`, `United
   Arab Emirates` — and genitive leakage risk outweighs 1 record) and
   hold the set-D singletons out pending more evidence. No chrome
   change (0 evidenced hits). Never stop a token that is a focal
   name's distinctive component in a way that removes full-name
   matching — `_NAME_STOP` does not do that, and must stay that way.
2. **Leak-repair routing for true leaks (187 ADM1 + 4 country):**
   persist rejected `out` blind fields in cascade results (today
   discarded), and give gate-only failures one existing-lane reblind
   remediation attempt (the `consolidate_record` remediation loop /
   `leak_repair_reblind.rewrite_field` already used for the 5 ADM1
   preflight repairs) instead of discarding the attempt. This fixes
   genuine leaks without weakening detection and without
   hand-editing prose. Do not simply regenerate-and-hope for these.
3. **Generator prompt/output fixes for the stochastic bucket**
   (107 collapse + 27 invalid + 12 other-validator + 13 gap ADM1;
   7 validator + 3 gap country): explicit summary-length floor
   relative to the existing summary and mandatory `<p>` paragraph
   structure; explicit JSON-completeness/`max_tokens` headroom for
   the 16,000-cap truncations; reinforced VIS_ANON-avoidance and
   HISTORICAL_OVERREACH/META_NARRATIVE bans (the entire country
   non-gate remainder). Yield from regeneration here is genuinely
   uncertain offline — these failures are partly stochastic, and
   the stored fields (no rejected text) do not support a tighter
   estimate. Illustrative cost only: CASCADE-2 ADM1 cascade averaged
   $0.00185/written unit over $2.17 total, so re-attempting ~223
   scoped units is on the order of $0.4 of cascade spend before
   rerate — cost is not the obstacle; expected yield is.

**Bottom line:** No broad CASCADE-3. A narrow CASCADE-3 (set-R gate
fix + leak-repair routing for the 191 true-leak records + prompt/
output fixes for the 169 stochastic-failure records) is defensible;
anything beyond the ≤46-unit gate rescue should be justified by the
prompt/remediation changes, not by the gate. If those generator
changes are not made, say so plainly: regeneration alone would
reproduce the true-leak (187+4) and most validator (146+7) failures,
and the expected gain collapses to part of the 64 generic-carrier
records at best.
