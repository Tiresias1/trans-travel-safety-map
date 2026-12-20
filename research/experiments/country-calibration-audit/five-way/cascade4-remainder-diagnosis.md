# CASCADE-4 remainder diagnosis — ADM1 39 + country 3 uncovered units

Date: 2026-12-19 (HEAD `9547bfb7`, cache v=20261130p). Offline diagnosis
first (no model calls until the decision-gated run below); only the
justified subset was regenerated.

## Sources and method

Persisted records inspected (no rejected-text beyond what CASCADE-3
persisted: `problems`, `stage`, `rejected_blind_fields`, `leak_repair`,
`content_head`/`content_tail`, `usage`):

- `runs/dossier-quality-cascade-adm1-cascade3-20261130/results.jsonl`
  (410: 371 written, 28 rejected, 11 `gap_no_json`).
- `runs/dossier-quality-cascade-cascade3-20261130/results.jsonl`
  (14: 11 written, 3 rejected).
- `cascade2-remainder-diagnosis.md` (method, validator order, CASCADE-2
  yields) and the CASCADE-3 amendments in `adm1-rerun-report.md` /
  `all-countries-rerun-report.md`.
- Code: `dossier_quality_cascade.py` `pre_gate_problems`/`blind_gate`
  (stage order: 1 valid_summary+validate_output, 2 length collapse,
  3 blind gate), `tools/consolidate_record.py` rule 4b + `build_user`,
  `harness.py` `_NAME_STOP` (set R already in).

CASCADE-2→CASCADE-3 transition yields (retries under the widened gate +
leak-repair lane + rule 4b) are the empirical basis for the decision:
ADM1 collapse 89/107 written, gaps 10/13 written, VIS_ANON 9/9,
NATIONAL_DISPLACED 3/3, valid_summary 26/27, blind_gate 234/251 (via
set R + leak repair). Country: HISTORICAL 2/3, META 1/2, VIS_ANON 2/2,
gaps 2/3. Stochastic categories convert at high rates; the CASCADE-3
remainders below are the hard core of each.

## Diagnosis of the 42 (CASCADE-3 remainders)

| Category | ADM1 | Country | Detail |
|---|---|---|---|
| `gap_no_json` (parse failure) | 11 | 0 | see below |
| `stage2_length_collapse` | 18 | 0 | new 180–898 chars vs 0.5×old 435–1294 |
| Stage-1 prose validators | 7 | 3 | VIS_ANON 2, NATIONAL_DISPLACED 2, META_NARRATIVE 3 (ADM1 2 + TTO), HISTORICAL_OVERREACH 4 (ADM1 1 + FRA/HND) |
| Blind-gate true leaks | 3 | 0 | Kirinyaga, Saint John Figtree, Delta Amacuro |
| **Total** | **39** | **3** | |

### gap_no_json (11 ADM1)

Not cap-truncation: CASCADE-3 already used the raised 24,000-token
call, and output_tokens are 1,319–13,398 (far below cap). 9/11 tails
end with a closed final field (`"}`/`"]}`) — the model emitted a
complete-looking object that still failed `json.loads` (strict parse,
then first `{…}` regex, then balanced-brace fallback): unescaped
quotes/control chars inside prose strings. 2/11 (Prachin Buri,
Saint John) tails end mid-key (`", "bl`) — stopped early, not at cap.
No prose/echo preamble (all heads start `{"summary":`). This is the
stochastic generation/parse class: retry is legitimate (category (a)).
CASCADE-2→3 evidence: 10/13 gaps converted.

### stage2_length_collapse (18 ADM1)

New summaries 180–898 chars vs floors 435–1,294 (old 869–2,587). 14/18
also collapsed in CASCADE-2; 4 came from CASCADE-2 gate records.
Rule 4b(a) already stated the floor qualitatively, but `build_user`
shows the model only the first 600 (ADM1) / 900 (country) chars of the
existing summary — it cannot gauge the full length to match. Concrete
general lever (category (b)): `build_user` now appends a numeric
LENGTH TARGET line (exact existing length + half-length floor) for
any substantial (≥500-char) existing summary. No gate weakening.

### Stage-1 prose validators (10)

ADM1: San Fernando + BEJA (VIS_ANON, blind vocabulary in visible
summary), Inhambane + Eastern Highlands Province (NATIONAL_DISPLACED),
Missouri + Solothurn (META_NARRATIVE edit-jargon in outOfScopeNotes),
Sipaliwini (HISTORICAL_OVERREACH). Country: FRA (HISTORICAL in
tangentialFactors), HND (HISTORICAL in summary + outOfScopeNotes),
TTO (META in tangentialFactors + outOfScopeNotes). Rule 4d already
reinforced exactly these bans in CASCADE-3; FRA/HND/TTO hit the same
validator families they (or their CASCADE-2 predecessors) hit before.
No new general lever evidenced by the persisted fields — retrying
would be regeneration-and-hope. Excluded.

### Blind-gate true leaks (3 ADM1)

- Kirinyaga + Saint John Figtree: `blind_gate_repair_failed`. The
  persisted blind fields open with the exact focal name in every blind
  field ("Kirinyaga is a state/province…", "Saint John Figtree is a
  parish…") — distinctive-token true leaks. The existing leak-repair
  lane was tried in CASCADE-3: blindSummary/blindLocalsOnly/
  blindOutOfScope repaired ok, but blindTangential failed with
  "missing/empty rewrite" on both records, so the attempt was
  correctly discarded. Remediation of true leaks already failed once;
  a fresh generation is expected to reproduce the focal name in blind
  text (the substitution table is already in the prompt). Excluded —
  systematic.
- Delta Amacuro: `blind_gate_post_repair`. All four fields were
  leak-repaired ok, but the post-repair chain still failed:
  `blindSummary: identity leaks ['delta']` — the repaired blindSummary
  reintroduces "a large river delta" and "Delta Amacuro" (persisted
  rejected_blind_fields are the post-repair text: focal name present
  in blindSummary/blindTangential/blindLocalsOnly). `delta` is a
  distinctive focal token (≥4 letters, not in `_NAME_STOP`); stopping
  it would weaken true-leak detection. Excluded — systematic.

## Decision (applied exactly)

Proceed with CASCADE-4 ONLY for categories (a) gap_no_json (11 ADM1)
and (b) length-collapse with the general numeric length-target fix
(18 ADM1). Country subset is empty (FRA/HND/TTO are prose-validator
failures, excluded). Total scope: 29 ADM1 units, derived at runtime
from the CASCADE-3 results (`CASCADE4=1`, no hard-coded lists).

Excluded and remaining uncovered by design: 3 blind-gate true leaks +
7 ADM1 stage-1 prose + 3 country stage-1 prose = 13 units.

## CASCADE-4 run outcome (2026-12-19)

- Generation (`CASCADE4=1 … adm1`, own run dir
  `runs/dossier-quality-cascade-adm1-cascade4-20261130/`, manifest
  `research/dossier-quality-manifest-adm1-cascade4.json`, fresh $10
  cap not approached): attempted 29 — written 28 (all 11 gaps +
  17/18 collapses), gap_no_json 1 (Nuristan, stochastic re-gap),
  rejected 0. Spend $0.0692. No leak-repair remediation was needed
  (no gate failures among the 28).
- Leak preflight on the 28 written (rendered dossier, chrome-stripped
  gate + `assert_user_text_clean`; `runs/cascade4_preflight.py`):
  28/28 clean, parents clean. No repair lane needed.
- Rerate (`RERATE4=1 dossier_quality_rerate.py adm1`, own run dir,
  frozen-presync snapshot from live previous finals, partners frozen,
  fresh $10 cap): 168 calls — ok 151 / rejected 17 /
  transport_failure 0; spend $0.8166; stopped=None. 28/28 fully
  rerated.
- Sync: 28 finals (`RERATE4=1 adm1_sync_finals.py`), build_data OK.
- Tests: standard suite 40 passed; test_harness 83/83;
  test_cascade3_gate 11; new test_cascade4_gate 7 (length target
  present/absent, scope subset = 29 ADM1 / 0 country, true leaks
  still reject).
- Cumulative fully-rerated ADM1: 2,515 + 28 = 2,543 of 3,241
  (cascade lineage 2,543 of 2,554 flagged).

## Still uncovered by name (14)

Excluded by decision (13): Kirinyaga (KEN), Saint John Figtree (KNA),
Delta Amacuro (VEN) — blind-gate true leaks; San Fernando (TTO),
BEJA (PRT), Inhambane (MOZ), Eastern Highlands Province (PNG),
Missouri (USA), Solothurn (CHE), Sipaliwini (SUR) — ADM1 stage-1
prose validators; FRA France, HND Honduras, TTO Trinidad and Tobago
— country stage-1 prose validators.
Retried once in CASCADE-4 scope, still gap (1): Nuristan (AFG)
`gap_no_json` (output parse failure; a further stochastic retry would
be a CASCADE-5 decision, not taken here).
