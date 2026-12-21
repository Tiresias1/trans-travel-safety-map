## Review — READ-ONLY diagnosis, 14 CASCADE residuals

No files edited, no model/API calls made. Sources read first: `/home/meme/kóði/kort/README.md`, `/home/meme/AGENTS.md` (repo-root AGENTS.md does not exist; the controlling file is `/home/meme/AGENTS.md`). Paths below abbreviate `FW = research/experiments/country-calibration-audit/five-way/`.

**Critical persistence limitation (affects all stage-1 prose classes):** `FW/dossier_quality_cascade.py:258-270` `persist_rejected` stores only `BLIND_FIELDS`; generated *visible* fields (`summary`, `tangentialFactors`, `localsOnly`, `outOfScopeNotes`) are discarded. So for the 10 prose-validator residuals the exact triggering phrase is **not** in any artifact — only `stage`/`problems` strings are. Evidence below therefore quotes (a) the persisted problem, (b) the persisted blind mirror of the same attempt (which mirrors the visible claim structure), and (c) the exact validator regex. Any implementer must first add visible-field persistence (additive, same function) before a CASCADE-5 attempt is auditable.

### Per-unit evidence table

| Unit | Latest persisted attempt | Stage / problem (verbatim) | Mechanism evidence |
|---|---|---|---|
| Kirinyaga (KEN) ADM1 | `FW/runs/dossier-quality-cascade-adm1-cascade3-20261130/results.jsonl:126` | `blind_gate_repair_failed`; `blindSummary/blindTangential/blindLocalsOnly/blindOutOfScope: identity leaks ['Kirinyaga']` + regex hit ×8 | Leak-repair: 3 fields `ok`, `blindTangential: rejected, "missing/empty rewrite"`, identifiers `["Kirinyaga"]`, 113 output tokens. Rejected blind opens `"<p>Kirinyaga is a state/province in the country…"` in every field. |
| Saint John Figtree (KNA) ADM1 | same file `:226` | `blind_gate_repair_failed`; leaks `['Figtree','John','Saint John Figtree']` ×8 | Same shape: 3 fields `ok`, `blindTangential` `"missing/empty rewrite"` (101 output tokens). Blind opens `"<p>Saint John Figtree is a parish-level settlement…"` |
| Delta Amacuro (VEN) ADM1 | same file `:191` | `blind_gate_post_repair`; `["blindSummary: identity leaks ['delta']"]` | All 4 fields repaired `ok` with identifiers `["Amacuro","Delta","Delta Amacuro"]`; post-repair gate still failed on lowercase surface `delta` (see §leaks). Persisted blind = *pre*-repair text (`persist_rejected` uses original `out`, `dossier_quality_cascade.py:558-562`), so `"Delta Amacuro is a state/province…south of a large river delta"` is the original, not the repaired text. |
| San Fernando (TTO) ADM1 | same `:60` | `pre_gate`; `stage1_validate_output:summary: blind vocabulary in visible text (rejected)` | VIS_ANON regex hit in generated summary (not persisted). Blind mirror is correctly anonymised (`"state/province-level local government division"`), i.e. model over-applied blind vocab to visible field. |
| BEJA (PRT) ADM1 | same `:75` | `pre_gate`; `summary: blind vocabulary in visible text` | Same as above. |
| Inhambane (MOZ) ADM1 | same `:96` | `pre_gate`; `summary: claims the national framework does not govern here` | NATIONAL_DISPLACED hit. Blind mirror contains the negated disclaimer: `"nothing described below narrows, replaces or displaces the national layer"` — the substring `displaces the national layer` matches the regex despite being negated by `nothing…` (see §validators). Visible trigger not persisted. |
| Eastern Highlands Province (PNG) ADM1 | same `:270` | `pre_gate`; same NATIONAL_DISPLACED problem | Blind mirror: `"contain no provincial ordinance…that adds to, eases or displaces the national layer"` — again negated `displaces the national` matches. Classic false-positive shape. |
| Missouri (USA) ADM1 | same `:289` | `pre_gate`; `outOfScopeNotes: edit-narrative/pipeline jargon (rejected)` | META_NARRATIVE hit. BlindOutOfScope mirror: `"status of the appeal…was superseded by the state supreme court's 13 January 2026 decision"` — factual legal supersession, which the regex's bare `SUPERSEDED` alternative (compiled `re.I`) matches (see §validators). |
| Solothurn (CHE) ADM1 | same `:303` | `pre_gate`; `outOfScopeNotes: edit-narrative/pipeline jargon` | META hit; trigger phrase unrecoverable (visible not persisted, blind mirror has no obvious meta phrase). Unverifiable which META alternative fired. |
| Sipaliwini (SUR) ADM1 | same `:381` | `pre_gate`; `tangentialFactors: claims the harm ended / is 'historical'…` | HISTORICAL_OVERREACH hit. BlindTangential mirror: `"The 2015 report is a closed-window historical snapshot…describe conditions a decade old"` — i.e. the model date-stamped a source window, exactly what SYSTEM rule 2 *instructs* ("date-stamp it explicitly as historical"), and the validator rejects `historical`+harm-noun collocation. Prompt/validator conflict. |
| Nuristan (AFG) ADM1 | CASCADE-3 same `:14`: `stage2_length_collapse: 685 < 0.5*1662`. CASCADE-4 `FW/runs/dossier-quality-cascade-adm1-cascade4-20261130/results.jsonl:1`: `gap_no_json`, 1272 output tokens | CASCADE-4 `content_head` == `content_tail` == `"<tool_call><function=web_search><parameter=query>Nuristan province Taliban governance…"` ×2 | Not truncation (24k cap, 1272 tokens), not unescaped quotes: model emitted tool-call echo, zero JSON. Cascade parser (`dossier_quality_cascade.py:482-499`: greedy `\{.*\}`, then string-blind balanced-brace fallback) finds no object → `gap_no_json`, only head/tail 500 chars persisted. |
| France (FRA) country | `FW/runs/dossier-quality-cascade-cascade3-20261130/results.jsonl:5` | `pre_gate`; `tangentialFactors: claims the harm ended / is 'historical'…` | HISTORICAL hit. The record's own inventory/`before_fields.tangentialFactors` opens `"Historical criminalisation provisions are no longer in force but frame the legal culture: sodomy was decriminalised…1960 ordinance doubled penalties…"` — repealed-law framing the regex alt-1 (`historical[^.]{0,90}(violence\|persecution\|…\|penalties\|bans)`) can catch. |
| Honduras (HND) country | same `:7` | `pre_gate`; `summary:` + `outOfScopeNotes:` both HISTORICAL | Source phrase copied verbatim into blind mirror ×3: `"a social environment of historical discrimination against LGBTQ persons motivated by prejudice and machismo"` — `historical…discrimination` matches alt-1 even though the sentence asserts a *continuing* environment, not an ended harm. |
| Trinidad and Tobago (TTO) country | same `:13` | `pre_gate`; `tangentialFactors:` + `outOfScopeNotes:` META | Blind mirrors: outOfScope `"The 2012 profile…is superseded by the 2018 ruling"`; tangential `"The record mixes current law with superseded statements…predates the 2018 decriminalisation ruling"` — factual supersession again matching bare `SUPERSEDED` under `re.I`. |

Prior classification confirmed exactly: 3 true leaks, 7 ADM1 stage-1 prose, 1 repeated parse gap, 3 country stage-1 prose. Also confirmed from `FW/cascade4-remainder-diagnosis.md` (CASCADE-4 converted 10/11 gaps + 17/18 collapses; scope-derived, no hard-coded lists).

### 1–3. True identity leaks (Kirinyaga, Saint John Figtree, Delta Amacuro) — general lever EXISTS

Gate mechanics (must not be weakened): `FW/harness.py:736-757` `_NAME_STOP` (set R already in; `united` deliberately out, `test_cascade3_gate.py:39-40` asserts it), `_name_tokens` `harness.py:888-896` (≥4-letter tokens minus stop-list), `division_identity_terms` `:919-…` (full names added independently of stop-list), `find_identity_leaks` `:1012-1039` (word-boundary, ISO3 case-sensitive exact-uppercase, `:1035` `flags = 0 if term == iso3`). Cascade adds regex failsafe on focal/parent/ISO (`dossier_quality_cascade.py:142-170`). **Do not** add `delta`, `kirinyaga`, `figtree`, `john` to `_NAME_STOP` — that is precisely the weakening prohibited, and `test_cascade4_gate.py:88-94` already asserts these three still reject.

Why repair failed, two distinct mechanisms:

- **Kirinyaga / Saint John Figtree — `missing/empty rewrite` on `blindTangential` only.** `FW/leak_repair_reblind.py:66-114` `rewrite_field`: strict `json.loads(content)` (`:86`), then `parsed.get(field)` must be non-empty string (`:101-104`), length sanity 0.4–2.0× (`:110`). The other three fields succeeded with the same identifiers; `blindTangential` returned 101–113 output tokens and either the wrong key, an empty value, or unparseable content — the lane does not persist the raw reply, so which sub-case is unrecoverable. `gate_only_leak_repair` (`dossier_quality_cascade.py:207-255`) aborts the whole record on the first non-`ok` field (`:248-250`, sorted order puts `blindTangential` last, so three paid successes are discarded). **General fix:** (a) robust extraction in `rewrite_field` mirroring the cascade parser — strip fences, greedy `\{.*\}`, balanced fallback; if the parsed dict has exactly one string value under a *different* key, accept that value (key-name tolerance, value still fully re-gated downstream); (b) one bounded retry *only* on parse/missing-empty (not on length-sanity or transport), with a skeleton reminder `Return exactly {"blindTangential": "<rewritten text>"}`; (c) verify each rewritten field against `find_identity_leaks` inside the lane before accepting (see Delta). All cost-accounted via the existing `add_cost` callback (`dossier_quality_cascade.py:515-522`). No retries on content grounds — the post-repair full chain (stage1+stage2+gate, `:527-540`) remains the arbiter.
- **Delta Amacuro — repaired text reintroduced the token as a common noun.** Identifiers sent were capitalised `["Amacuro","Delta","Delta Amacuro"]`; the model removed the proper name but kept geography phrasing ("a large river delta" shape), and `find_identity_leaks` returned the lowercase surface `delta` (it returns `m.group(0)`, `harness.py:1038`). `rewrite_field` performs **no** identifier-absence check — `ok` means only "non-empty, sane length". **General fix:** after each field rewrite, re-run `find_identity_leaks(field_text, name, parent, iso, siblings)`; if non-empty, retry that field once with feedback appending the *actual matched surface forms* (e.g. `['delta']`) and an explicit instruction: "remove these strings case-insensitively, including when used as ordinary geography words; substitute a non-identifying paraphrase". Never stop-token `delta`. This is a feedback loop in the existing lane, not hand-editing and not a gate change.

Also worth a general prompt hardening in `tools/consolidate_record.py` SYSTEM rule 7 (blind mirrors, ~line 340ff): the substitution table never explicitly bans the focal proper name itself, and all three failures open blind fields with `"Kirinyaga is a state/province…"`, `"Saint John Figtree is…"`, `"Delta Amacuro is…"`. Add one general line: blind fields must never contain the focal name, parent name, ISO3, distinctive name tokens, demonyms or sibling names at any position, case-insensitively; open with `This state/province…` / `This country…`, never with a proper name; scan before emitting. This addresses the generator, the repair loop addresses the residue; neither touches `_NAME_STOP`/exact-name/ISO3 detection.

**Verdict (leaks): GO** — repair-lane retry-with-feedback + parse tolerance + per-field re-gate. Expected yield: Kirinyaga and Saint John Figtree needed only `blindTangential` to return a usable rewrite (3/4 fields already `ok`); Delta needed one feedback round. Risk: low (bounded retries, full re-validation, cost-accounted, gate unchanged).

### 4. Prose validators — two true bugs, one missing lane, one prompt conflict, rest model noncompliance

Validators live in `tools/consolidate_record.py`: `valid_summary` `:603-610`, `META_NARRATIVE` `:616-625`, `VIS_ANON` `:626-628`, `NATIONAL_DISPLACED` `:654-662`, `HISTORICAL_OVERREACH` `:665-673`, `validate_output` `:676-700`. Cascade stage 1 is `pre_gate_problems` (`dossier_quality_cascade.py:174-198`), which tags problems `stage1_validate_output:…` and short-circuits before stage 2/3. No tests cover these regexes (`grep` of `tools/test_instruments.py` / `test_pipeline_invariants.py`: no matches) — that gap is itself a finding.

**(a) NATIONAL_DISPLACED negation false positive — true validator bug (Inhambane, Eastern Highlands).** Alt-3 ` (?:overrides?|displaces?|supersedes?)\s+the\s+(?:national|federal)\s+(?:framework|layer|regime)` (`:661-662`) fires on *"nothing … displaces the national layer"* and *"no ordinance … displaces the national layer"* — sentences whose entire purpose is to *assert* national governance, which SYSTEM rule 3 (`REGION SCOPE`, consolidate_record.py ~line 130) instructs the model to write. **General fix:** sentence-scoped negation handling in `validate_output` for this regex only: split field text into sentences; a match is suppressed iff a negation cue (`nothing|no|not|never|none|does not|do not|isn't|n't`) occurs in the same sentence *before* the matched verb. Assertive matches (`"local law displaces the national framework"`) still reject. This is narrower and safer than a regex lookbehind (variable distance). Caveat, stated plainly: the visible trigger phrases are not persisted, so it cannot be proven the CASCADE-3 visible summaries were negated rather than assertive — but the blind mirrors of both attempts show the model generating exactly the negated shape, and the regex defect is demonstrable independent of these records. If CASCADE-5 (with visible persistence added) still produces assertive displacement claims, there is no further lever for these two.

**(b) META `SUPERSEDED` factual-supersession false positive — true validator overbreadth (Missouri, TTO-country; possibly Solothurn).** `META_NARRATIVE` `:618` includes bare `SUPERSEDED`, compiled `re.I` (`:625`), so ordinary legal prose — *"appeal status was superseded by the 2026 ruling"*, *"2012 profile is superseded by the 2018 ruling"* — rejects as "edit-narrative". The intent (comment `:616-621` context) was a changelog stamp. **General fix:** remove bare `SUPERSEDED` from the case-insensitive META regex; add a separate *case-sensitive* `r"\bSUPERSEDED\b"` stamp check in `validate_output`, and keep `superseded`+artefact-noun (`superseded (profile|record|summary|section)`) in META. Factual "superseded by <ruling/statute>" passes; `"previous profile"`, `"at fetch time"`, deleted-record and `(rev …)` alternatives unchanged. Solothurn's trigger is unrecoverable; if it was a true jargon phrase (`previous profile` etc.), this fix does not rescue it and no lever remains — visible persistence in CASCADE-5 will show which.

**(c) VIS_ANON — model noncompliance, but a general repair lane already exists and cascade doesn't use it (San Fernando, BEJA).** `VIS_ANON` `:626-628` matches `administering state|parent nation|parent state|parent government|\bstate/province\b`. The standalone lane already handles VIS_ANON-only failures: `tools/consolidate_record.py:745-754` calls `_deanon` → `tools/fix_blind_vocab_llm.py:266-300` `fix_record_deanon`, then re-validates everything. Cascade's `pre_gate_problems` has no equivalent — it rejects outright. **General fix:** port the lane into cascade as `vis_anon_repair`, mirroring `gate_only_leak_repair`: invoke only when *every* stage-1 problem is VIS_ANON; rewrite visible fields via `fix_record_deanon`; re-run the full `pre_gate_problems`; accept only if clean; cost-account. Two defects in the existing fixer must be fixed generally first: `fix_blind_vocab_llm.py:270` defaults the parent to `"the parent state"` when ISO ∉ `DEANON_PARENT` (`:301-…`, which lacks PRT, TTO, KEN, etc.) — that string itself matches VIS_ANON; cascade has `countries[iso]["name"]` available, so pass the real parent name explicitly (add optional `parent_name` parameter, defaulting to current behaviour for other callers). Keep its existing guards (`:287-299`: digits-invented and length-blowup rejection). **Verdict: GO** — this is the same sanctioned pattern as leak repair (model rewrite, full re-gate, no hand-editing), expected to convert exactly the "blind vocab slipped into visible summary" shape both records show.

**(d) HISTORICAL_OVERREACH — prompt/validator conflict + source-phrase copying; no safe validator weakening (Sipaliwini, FRA, HND).** Alt-1 (`:668-669`) fires on `historical…discrimination` even when the noun phrase asserts a *continuing* environment (HND's copied source sentence) or frames *repealed* provisions (FRA). But alt-1 is also the only guard against `"historical violence/persecution"` closure claims in attributive form; narrowing it to require an explicit ended/no-longer cue would materially weaken it, and I do not recommend that. The defensible general lever is prompt-side, in `tools/consolidate_record.py` SYSTEM: rule 2's RECENCY paragraph currently permits "`either date-stamp it explicitly as historical or leave it out`" for survey figures — replace with "date-stamp with explicit years; never use the word `historical/historically` in a visible field in proximity to harm nouns (violence, discrimination, persecution, penalties, bans); rephrase source phrases such as 'historical discrimination' as a dated, sourced statement ('recorded discrimination in [period]', 'a [year] report describes…')". Rule 4b(d) (`:306-314`) already bans historical framing qualitatively; this makes it lexical and removes the contradictory instruction. Sipaliwini's "closed-window historical snapshot" is the highest-yield instance (the model was following instructions); HND/FRA are source-copying and may persist despite the ban. **Verdict: conditional GO (prompt-only, no validator change)** — one CASCADE-5 attempt under the revised prompt with visible persistence; if the same HISTORICAL problem recurs, declare no lever and stop. Do not loop.

**(e) META/NATIONAL true violations — no lever.** If, after (a)/(b) fixes + visible persistence, Missouri/Solothurn produce genuine edit-jargon ("previous profile", "at fetch time") or Inhambane/Eastern produce assertive displacement claims, rule 4b(d) already bans exactly this and CASCADE-3 already ran under it. Further identical regeneration is prohibited by the task constraints and empirically reproduced these failures once. No justified general lever exists beyond the prompt sentence in (d)-style strengthening, which has already been tried once (CASCADE-3 rule 4b).

### 5. Nuristan `gap_no_json` — tool-echo, not truncation; bounded retry + strict parse-repair

Mechanism is proven by CASCADE-4 `:1` head==tail tool-call markup, 1272 output tokens against the 24,000 cap (`FW/provider_models.py:155-161` `CASCADE_MAX_TOKENS`/`call_v4_cascade`). There is nothing to salvage from that content — no JSON, no fields. Two general machinery changes, neither accepts malformed content blindly:

1. **Bounded no-JSON retry in cascade `main`** (`dossier_quality_cascade.py:471-499`): currently one attempt, `out is None` → `gap_no_json`. The sibling lane `tools/consolidate_record.py` `call_llm` already retries no-JSON/unparseable up to 5× with `max_tokens` escalation to 24,000 (lines ~520-596). Port a bounded version (max 2 generation attempts total, only when `out is None`, cost-accounted, subject to the pass cap), with the retry user-text appending one contract sentence: *"Return only the complete JSON object. Do not call any tool and emit no tool-call markup."* This is a machinery change to the output contract, not identical regeneration. Truncated-but-substantial JSON (mid-string cut, missing keys) must still fail — retry only helps the echo/no-object case, which is Nuristan's.
2. **String-aware parse repair for the closed-object class** (the other CASCADE-3 gap shape, 9/11 tails ending `}`/`]}` with unescaped quotes/control chars): replace the string-blind balanced scan (`:486-495`) with an escape/string-tracking scanner, and try `json.loads(candidate, strict=False)` (tolerates raw control characters inside strings) plus trailing-comma removal, *before* declaring `gap_no_json`. Acceptance bar unchanged and strict: parsed object must contain all eight fields as strings passing `valid_summary` count checks where applicable, then the full stage1→stage2→gate chain. A repair that yields missing keys, non-string values, or truncated prose still rejects/gaps. Tests must prove a mid-string truncation still fails (below).

Note Nuristan's CASCADE-3 attempt (valid JSON, collapsed length) would today be *in scope* via the CASCADE-4 length-target fix (`tools/consolidate_record.py:480-492` `LENGTH TARGET` line) — but its latest status is the CASCADE-4 tool-echo gap, so CASCADE-5 handles it via (1), with the length target already active if it emits JSON.

**Verdict: GO** for (1)+(2) as general machinery. No Nuristan-specific handling.

### 6. CASCADE-5 scope — runtime-derived, no hard-coded lists

Mirror the CASCADE-4 pattern (`dossier_quality_cascade.py:341-372`: derive remainder from prior `results.jsonl`, precedence `CASCADE5 > CASCADE4 > CASCADE3 > CASCADE2`, own run dir/manifest, inherited 24k call + leak-repair lane, fresh cap env e.g. `CASCADE5_MAX_USD`). Scope predicate, derived at runtime from the *latest* status per `rec_id` across the CASCADE-3 ADM1, CASCADE-4 ADM1 and CASCADE-3 country results (latest attempt wins; a rec_id written in CASCADE-4 is excluded even if rejected in CASCADE-3):

- include iff latest status ≠ `written` **and** failure class is one CASCADE-5 actually changes machinery for — concretely: `gap_no_json` (parse/tool-echo), stage1 problems that are VIS_ANON-only, NATIONAL_DISPLACED, META_NARRATIVE, HISTORICAL_OVERREACH (prompt/validator changes above), or `blind_gate`/`blind_gate_repair_failed`/`blind_gate_post_repair` (repair-lane changes). That predicate yields exactly the 14 named residuals today, with no unit names in code.
- Add `RERATE5` to `FW/dossier_quality_rerate.py` following the `RERATE4` pattern (`:44-…`: own run dir/aggregate, frozen-presync seeding, partners frozen, fresh cap) so any CASCADE-5 writes are re-rated in their own lane.
- Add visible-field persistence to `persist_rejected` (additive keys) *before* the run, so every CASCADE-5 rejection is diagnosable without rediscovery — this alone fixes the evidence gap that hampered this diagnosis.

### 7. Required regression tests (new `FW/test_cascade5_gate.py`, style of `test_cascade3_gate.py`/`test_cascade4_gate.py`, offline, stub provider)

- True leaks still reject: exact focal name, distinctive tokens (`delta` as common noun, `Kirinyaga`, `Figtree`/`John`), ISO3 uppercase, parent name, sibling name/token, demonym — via `find_identity_leaks` and `blind_gate` (extends `test_cascade4_gate.py:88-94`).
- `delta`/`kirinyaga`/`figtree` **`assertNotIn` `_NAME_STOP`** (guards against the tempting wrong fix).
- NATIONAL_DISPLACED: negated sentences pass (`"nothing…displaces the national layer"`, `"no ordinance…displaces the national framework"`); assertive fail (`"local statutes displace the national framework"`, `"the national framework does not govern here"`).
- META: factual supersession passes (`"superseded by the 2018 ruling"`, `"appeal status was superseded by the 2026 decision"`); stamp/jargon still fail (`"SUPERSEDED"`, `"the previous profile"`, `"at fetch time"`).
- HISTORICAL: unchanged rejection of `"historical violence"`, `"a thing of the past"`, `"no longer occurs"` (prompt-only change must not weaken the validator — assert current behaviour).
- VIS_ANON repair routing: field-selection logic (all-problems-are-VIS_ANON gate) tested offline with stubbed fixer, mirroring `test_cascade3_gate.py:105-115`; assert a mixed-problem record is *not* routed.
- Leak-repair `rewrite_field` parse tolerance: fenced JSON, wrong-key single-value dict, and missing/empty → retry path (stubbed `PM.call_v4` call counts), and per-field re-gate rejects a rewrite still containing `delta`.
- JSON repair: unescaped-quote/control-char object with all 8 keys parses and proceeds; mid-string truncated object, tool-call echo, and 7-key object still yield `gap_no_json` (no blind acceptance).
- Scope derivation over persisted results: CASCADE-5 predicate selects exactly the 14 latest-non-written rec_ids and excludes the 28 CASCADE-4 writes.

### Recommended changes, ordered by expected yield / risk

1. **Validator bug fixes (a)+(b)** — `tools/consolidate_record.py` NATIONAL_DISPLACED negation scoping + META `SUPERSEDED` scoping, with tests first. Low risk, directly evidenced by persisted blind-mirror phrasing. Unlocks (conditionally) Inhambane, Eastern Highlands, Missouri, TTO-country.
2. **VIS_ANON deanon lane port into cascade** — `dossier_quality_cascade.py` `vis_anon_repair` + `tools/fix_blind_vocab_llm.py:266` parent-name parameter. Low-medium risk (existing lane, full re-validation). Unlocks San Fernando, BEJA.
3. **Leak-repair hardening** — `leak_repair_reblind.py` parse tolerance + 1 parse-retry + per-field re-gate with surface-form feedback; `gate_only_leak_repair` feedback loop. Medium-low risk, gate untouched. Unlocks Kirinyaga, Saint John Figtree, Delta Amacuro. Plus the one-line blind-mirror proper-name ban in SYSTEM rule 7.
4. **JSON parse repair + bounded no-JSON retry** — `dossier_quality_cascade.py` parser/second-attempt. Medium-low risk with strict acceptance bar. Unlocks Nuristan-class gaps generally.
5. **HISTORICAL prompt reconciliation** — remove "date-stamp as historical" instruction, ban `historical`+harm collocation lexically. Low risk (prompt only), uncertain yield. Conditional for Sipaliwini/FRA/HND.
6. **Visible-field persistence in `persist_rejected`** — prerequisite for auditing any of the above; do first in implementation order despite ranking last by yield.

### Go / no-go per class

- **True leaks (3): GO** via repair-lane feedback/retry. NO-GO for any `_NAME_STOP`/gate change.
- **VIS_ANON (San Fernando, BEJA): GO** via deanon lane port.
- **NATIONAL_DISPLACED negated (Inhambane, Eastern Highlands): GO, conditional** on the negation fix + one attempt under visible persistence; NO-GO if assertive.
- **META factual-superseded (Missouri, TTO-country): GO, conditional** on SUPERSEDED scoping; **Solothurn: NO-GO until visible persistence identifies the trigger** — include in scope only insofar as the runtime predicate (META class) captures it, but expect no conversion if it is true jargon.
- **HISTORICAL (Sipaliwini, FRA, HND): conditional GO (prompt-only, one attempt)**; NO-GO for validator weakening; NO-GO for a second attempt on same failure.
- **Nuristan / `gap_no_json`: GO** via bounded retry + string-aware parse repair; truncated/unrepairable output must still fail.

**Residuals with no justified general lever (declare, don't invent):** any of Inhambane/Eastern/Missouri/Solothurn/FRA/HND/Sipaliwini whose CASCADE-5 visible text (once persisted) shows a genuine assertive violation of a rule already stated in SYSTEM 4b(d) — for those, one prompt-strengthened attempt is the ceiling; beyond that there is nothing general left that is not either identical regeneration or validator weakening, both prohibited.

- Correct: CASCADE-4 machinery (runtime-derived scope, length target, set-R gate with `united`/distinctive tokens held out, cost-accounted leak lane with full re-gate) is sound and prior classification of all 14 is accurate against persisted artifacts.
- Finding: P1 — two demonstrable validator false-positive mechanisms (negated `displaces the national…`; factual `superseded`) with zero existing test coverage (`tools/consolidate_record.py:618,661`); P1 — cascade discards visible generated text (`dossier_quality_cascade.py:258-270`), making stage-1 failures undiagnosable; P1 — `rewrite_field` accepts rewrites without an identifier-absence check (`leak_repair_reblind.py:66-114`), wasting the lane on still-leaking text; P2 — `fix_record_deanon` default `"the parent state"` (`tools/fix_blind_vocab_llm.py:270`) itself trips VIS_ANON for ISOs outside `DEANON_PARENT`.
- Merge verdict: **OK with notes** — diagnosis only, nothing to merge; CASCADE-5 should proceed strictly as scoped above.
---

## Implementation note (CASCADE-5 machinery checkpoint, 2026-12-20)

Code + offline tests only; no dossiers generated, no rerate/sync run, no
model/API calls, no `data/*.json` or cache changes. Implemented generally:

1. `dossier_quality_cascade.persist_rejected`: additive
   `rejected_visible_fields` (summary/tangentialFactors/localsOnly/
   outOfScopeNotes) beside the existing blind persistence.
2. `tools/consolidate_record.py` validators: NATIONAL_DISPLACED sentence-
   scoped negation suppression (displace-verb alternative only; assertive
   claims still reject); META_NARRATIVE bare `SUPERSEDED` removed, replaced
   by case-sensitive `META_STAMP` (`\bSUPERSEDED\b`) plus artefact-noun
   supersession (both directions). HISTORICAL_OVERREACH unchanged.
3. Prompt reconciliation: survey/snapshot date-stamping now requires
   explicit years and bans `historical/historically` near harm nouns in
   visible fields; source phrases rephrased as dated sourced statements.
   Rule 7 hardened: blind fields never contain focal/parent/ISO3/
   distinctive-token/demonym/sibling tokens at any position
   (case-insensitive), open "This state/province…"/"This country…", scan
   before emitting. `_NAME_STOP` untouched (no delta/kirinyaga/figtree/john).
4. VIS_ANON lane ported into cascade (`vis_anon_repair`), routed ONLY when
   every stage-1 problem is VIS_ANON; `fix_record_deanon` gained optional
   `parent_name` (real parent from the cascade, never the itself-rejected
   "the parent state" default); full re-validation, digits/length guards
   inherited. Mixed problems never route.
5. `leak_repair_reblind.rewrite_field` hardened: robust JSON extraction
   (fences/greedy/string-aware balanced fallback), single-string wrong-key
   tolerance, one bounded parse/missing-empty retry with exact-key
   skeleton, per-rewrite `find_identity_leaks` re-check (wired in
   `gate_only_leak_repair`) with one surface-form feedback retry; all
   attempts cost-accounted; transport failures never retried here.
6. JSON machinery (`parse_generation_json`): strict first, then
   string-aware balanced scan with `strict=False` + trailing-comma repair
   for closed objects; acceptance strict (all 8 fields as strings);
   truncated/mid-string/missing-key/tool-echo still `gap_no_json`. Max 2
   generation attempts total only when no object parsed, with the
   no-tool-call retry contract; CASCADE-5 only.
7. `CASCADE5=1` runtime scope (`cascade5_scope`): latest status per rec_id
   across CASCADE-3 ADM1 + CASCADE-4 ADM1 + CASCADE-3 country (latest
   wins, CASCADE-4 writes excluded), precedence CASCADE5>4>3>2, own run
   dirs/manifests, `CASCADE5_MAX_USD` (default 10), inherited 24k call +
   leak lane. Selects exactly the 14 documented residuals today
   (11 ADM1 + 3 country); no hard-coded names.
8. `RERATE5=1` in `dossier_quality_rerate.py`, `adm1_sync_finals.py`,
   `sync_rerate_finals_broader.py`: own run dirs/aggregates/manifests,
   frozen-presync seeds/partners, fresh session cap, no partner
   recomputation, zero-transport-failure discipline. NOT run.
9. `test_cascade5_gate.py` (23 offline tests, stubs only) covers all of
   the above incl. scope == 14 / 28 CASCADE-4 writes excluded and
   `_NAME_STOP` non-membership for delta/kirinyaga/figtree/john.

Review-fix addendum (2026-12-20, pre-commit): (1) VIS_ANON deanon repair is
now genuinely cost-accounted -- `fix_record_deanon` accepts an injected
provider (default None preserves the existing call_llm behavior); the
cascade injects a PM.call_v4_cascade wrapper and every call's cost enters
`total` / `e['vis_anon_repair_cost_usd']` (stub-tested). (2) NATIONAL
negation suppression tightened to clause-governing negation only
(`_negation_governs`); a mixed sentence with a later assertive clause
still rejects (tested). (3) The no-JSON retry is `no_json_retry_call`:
transport/parse errors persist as `no_json_retry_error` +
status `gap_transport_retry_failed`, never a silent plain gap (tested).
(4) VIS_ANON remediation marks `vis_anon_repair_remediated`, distinct
from `leak_repair_remediated`.

Final safety review addendum (2026-12-20, pre-generation must-fixes):
- P0-1 (`tools/consolidate_record.py` `_negation_governs` branch (b)):
  suppression now requires the matched displace-verb to be the FIRST
  displace-verb after the negation cue; an earlier
  `_NATIONAL_DISPLACE_VERB` match in the post-cue segment returns False.
  Bare-and second assertive clauses ("Nothing ... displaces the national
  layer and local statutes displace the national framework") now reject;
  coordinated lists ("narrows, replaces or displaces ...") still pass.
- P1-2 (`_deanon_provider` / `vis_anon_repair`): usage is sunk into the
  caller's dict IMMEDIATELY after `PM.call_v4_cascade` returns, before
  raw_response/JSON parsing, via an injected `usage_sink` closure; the
  single `add_cost` call sites cost success and failure exactly once.
  Stale `gate_only_leak_repair` docstring updated to the actual bounded
  retry behavior.
- Tests: `test_cascade5_gate` 25 tests (both P0-1 evasion strings +
  intended-template regressions; P1-2 unparseable-but-paid stub costs
  exactly once; prior success-cost test retained).
