# All-countries dossier-quality rerun — 2026-11-30 rules

Run: sweep `dossier-quality-sweep-20261130` + cascade `dossier-quality-cascade-20261130` + rerate `dossier-quality-rerate-20261130` (seed 20261127).
Commit: 263540f5967e8218377ff05ff4669f969c9fd351 (data+rerate; HEAD may add a report-only hash fix) (see final line).
HEAD at start: c5471722 (live map = UK rebuild + US queue).

Note on the handoff brief: the brief described 55 transport failures in the tail.
Direct verification of `pair-history.json`, all 676 `result-iter*.json` files and
`analysis/dossier_quality_rerate_broader.json` shows **zero** transport failures
(542 ok / 134 rejected / 0 transport_failure). Nothing was stripped or rerun;
finals are consistent because only `ok` iterations ever apply an update.
The resume log (`runs/dossier-quality-rerate-20261130/resume-20261203.log`)
records the reboot recovery verbatim: `gap_leak_excluded` for 11 codes,
`changed_units=118 schedule_calls=676`, `resuming: 92 done, 584 remaining`,
then `676/676 DONE … total=3.5195636272 stopped=None`.

## Counts

- Swept: 822 records — OK 459, THIN 258, POSTURE_EXCLUDED 107, GAP 7.
- Regenerated (cascade, countries only): 125 written; 24 rejected by the
  blind leak gate; 2 gap_no_json. All text writes went to
  `data/countries.json` (scores/sources untouched at that stage).
- Rerated: 118 focal units scheduled, 676/676 calls attempted
  (3 nearest-country partners × 2 repeats; partners frozen, focal-only updates).
  OK 542, rejected 134, transport_failure 0, budget stop None
  (MAX_USD_RERATE $10 not reached; rerate spend $3.5196).
- Synced: 102 fully-rerated finals into `data/countries.json`
  (`score = iterativeScore = rerate_final`, provenance recorded).
  Rerate protocol per call: seed = previous final; alpha 0.20 through
  update 20, 0.08 through 25, 0.05 after (`GA.alpha_for_update`);
  no upper clamp.
- Uncovered by name (score intentionally left at previous final):
  - 11 leak-excluded (gap_leak/gap_user_text): COK, AND, VGB, TCA, SLB,
    FLK, USA, ARE, NRU, FRO, PER.
  - 16 partial (4/6 scheduled pairs completed because 2 of 3 partners are
    leak-excluded, so no calls were scheduled for them): ASM, BIH, CHL,
    CPV, DJI, EST, GIN, ISL, JPN, KHM, MKD, NGA, NIC, SEN, TON, TWN.
  - The 102 synced units plus 16 partials plus 11 excluded plus
    non-manifest records account for all 233 countries in
    `data/countries.json`; `tools/build_data.py` validates 233 countries
    and 3241 admin1 units.
- `data/consolidate_out/` holds text-only consolidation artifacts with no
  score field, so the score sync is `data/countries.json`-only; the
  regenerated texts are already in the scored records.

## Cost

- Sweep: $0.4036
- Regeneration (manifest / `results.jsonl` sum, 151 records): $0.4557
- Rerate (676 calls): $3.5196
- **Total: $4.3788**

## Spot-checks

- GBR (United Kingdom, fully rerated, 4/6 pairs ok): seed 0.444307 →
  rerate final 0.4523; `data/countries.json` score/iterativeScore 0.4523,
  band Elevated Risk. UK rebuild finals from the live HEAD are preserved;
  this rerate only re-reads the rebuilt dossier.
- USA (United States, leak-excluded, score unchanged at 0.379039):
  both `research/pending-sources.json` URLs are present verbatim in
  `sources` (24 sources total), and both facts are carried in the
  national dossier — "Bloomberg Law reports that the Supreme Court
  refused to let the administration cut off hormone treatments and
  social accommodations… and that the Justice Department plans to
  remove gender identity from the standards determining prison
  inmate placement" (summary and mirrored blindSummary). No USA
  re-rate was attempted (gap_leak "states").

## Build / tests / deploy

- `tools/build_data.py` → OK (233 countries, 3241 admin1 units;
  ranks and meta written). Seven bands were re-derived from the new
  scores before the passing run (THA, IRL, ETH, MUS, MLI, BDI, VIR).
- `tools.test_freeze_paths`, `tools.test_instruments`,
  `tools.test_pipeline_invariants` → 40 tests OK.
- Cache tokens: `js/app.js` data files `v=20261130a` → `v=20261130b`;
  `index.html` script `js/app.js?v=20261125e` → `v=20261130b`
  (css and geojson/meta tokens untouched).
- Credential gate: `/tmp/.openrouter_key` present, mode 600, read by
  the provider adapter only; zero key matches in the staged diff
  (checked before commit).

## Residuals

- 134 rejected pairwise calls (parse failures) — no update applied;
  16 partial units and 11 leak-excluded units retain previous scores
  and need the leak-repair lane before their next rerate.
- USA stays at its pre-rerate score (uncovered) despite the two new
  national sources; a rerate after USA de-leaking is the follow-up.
- The task brief's `total_regen_usd=0.04036` does not match the
  machine records ($0.4557); actuals are reported above.
- `result-*.json` files under the rerate run dir are run artifacts;
  the aggregate of record is `analysis/dossier_quality_rerate_broader.json`
  (the England-fix aggregate `analysis/dossier_quality_rerate.json`,
  1240 calls, is a separate prior run).

Commit: 263540f5967e8218377ff05ff4669f969c9fd351 (data+rerate; HEAD may add a report-only hash fix)
