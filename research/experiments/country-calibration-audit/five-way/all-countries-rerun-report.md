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

## Leak-repair lane — 2026-12-04 (appended)

Covers the 11 `gap_leak`-excluded units (COK, AND, VGB, TCA, SLB, FLK,
USA, ARE, NRU, FRO, PER) + 16 partial units (ASM, BIH, CHL, CPV, DJI,
EST, GIN, ISL, JPN, KHM, MKD, NGA, NIC, SEN, TON, TWN) + USA (already in
the 11). All 27 were rerated and synced; no unit retains a previous score
from this lane.

### Diagnosis of the gate hits

- AND "and" / ARE "are" / PER "per" are ISO3-code collisions with English
  function words, not dossier leaks. `harness.find_identity_leaks` now
  matches the ISO3 term case-sensitively (exact uppercase); a genuine code
  leak appears as the uppercase code. No text change for AND/PER.
- "islands" (COK, VGB, TCA, SLB, FLK, FRO), "states" (USA), "emirates"
  (ARE) are generic common nouns (subnational units/geography) flagged
  because they are name tokens. Repaired by model re-blinding (`mimo`,
  one attempt per segment, via `leak_repair_20261130.py` reusing
  `leak_repair_reblind.rewrite_field`) of each affected segment — blind
  fields in `data/countries.json` plus `blindDiversity` segments in
  `frozen/diversity/*.json` (USA/ARE/SLB were diversity-only).
- NRU `user_text_not_clean`: `blindTangential` carried an external index's
  numeric values (-0.10, 4.88) with no denominator. One model rewrite
  dropped the numbers, preserving rank 101st and comparative standing.
- Partner-block discovery: SLB/KHM's nearest partner GUY carried the same
  NRU-class defect in `blindSummary` ("barometer score rose from 7.2 …
  to 20.6 … average of 26.8"), never gated before because GUY was never
  an original focal/partner. GUY's `blindSummary` was repaired the same
  way (one call, $0.0009; GUY score untouched — GUY was never a rerate
  focal). Without this, SLB and KHM would have stayed 4/6.
- TCA (cascade `rejected`) and SLB (not in manifest) were partner-only
  dossiers in the original run, never focals. The rerate `only` mode now
  schedules such a repaired unit from its live `data/countries.json`
  dossier (synthesized scheduling entry only; manifest records unchanged).

### Rerate

- Same protocol: country-focal vs 3 nearest by previous final, partners
  frozen, seed = previous final, `GA.alpha_for_update`
  0.20→0.08→0.05, no upper clamp, `MAX_USD_RERATE` $10 cumulative (not
  reached). Append-mode dedupe added so partial units do not re-rate
  already-attempted (focal, partner, repeat) triples.
- 118 new calls (794 total iterations): ok 99 new (641 total), rejected
  19 new (153 total), **transport_failure 0** (verified over all 794
  `result-iter*.json` files; nothing stripped or rerun).
- Neighbour-shift note: partners are recomputed from current
  `data/countries.json` finals (post-sync), so some partials got more
  than the 2 missing calls (ASM +4, BIH +6, DJI/GIN/TON +4, JPN/KHM +6),
  because their original partners were computed pre-sync. All 27 units
  end `fully_rerated` (≥6 attempted pairs vs current partners).

### Finals synced (27, `score = iterativeScore = rerate_final`)

| unit | seed | final | pairs ok/attempted |
|---|---|---|---|
| COK | 0.593147 | 0.630826 | 5/6 |
| AND | 0.830880 | 0.817008 | 5/6 |
| VGB | 0.600062 | 0.562420 | 5/6 |
| TCA | 0.692273 | 0.731498 | 6/6 |
| SLB | 0.474060 | 0.455894 | 5/6 |
| FLK | 0.715471 | 0.645697 | 5/6 |
| USA | 0.379039 | 0.348000 | 6/6 |
| ARE | 0.158422 | 0.189361 | 6/6 |
| NRU | 0.551750 | 0.561063 | 5/6 |
| FRO | 0.588554 | 0.567744 | 4/6 |
| PER | 0.439865 | 0.454649 | 4/6 |
| ASM | 0.591890 | 0.533449 | 8/8 |
| BIH | 0.598373 | 0.504275 | 10/10 |
| CHL | 0.713593 | 0.750913 | 6/6 |
| CPV | 0.689156 | 0.619520 | 6/6 |
| DJI | 0.378304 | 0.381797 | 7/8 |
| EST | 0.718424 | 0.758479 | 5/6 |
| GIN | 0.158687 | 0.188787 | 7/8 |
| ISL | 0.863634 | 0.855079 | 5/6 |
| JPN | 0.554205 | 0.636082 | 7/10 |
| KHM | 0.475564 | 0.505965 | 8/10 |
| MKD | 0.588897 | 0.597091 | 5/6 |
| NGA | 0.154022 | 0.156015 | 4/6 |
| NIC | 0.383653 | 0.364270 | 3/6 |
| SEN | 0.162883 | 0.197629 | 4/6 |
| TON | 0.440118 | 0.423850 | 5/8 |
| TWN | 0.718360 | 0.712069 | 6/6 |

USA now reflects its two Bloomberg Law national sources (final 0.348000).
Bands re-derived for JPN (→ Reduced Risk), VGB (→ Elevated Risk),
COK (→ Reduced Risk); `tools/build_data.py` OK (233 countries,
3241 admin1 units). `tools.test_freeze_paths`,
`tools.test_instruments`, `tools.test_pipeline_invariants` → 40 passed.
Cache tokens: `js/app.js` + `index.html` `v=20261130b` → `v=20261130c`.

### Cost (this lane)

- Leak repair (15 model calls): $0.0024
- GUY partner repair (1 call): $0.0009
- Rerate new calls (118): $0.6258 (cumulative run total $4.1453 of $10 cap)
- **Lane total: $0.6290**

### Residuals

- `test_harness.py::FrozenParentRatingScheduleTests` fails at HEAD
  (`tools/blind_pairwise.py` sha vs frozen-schedule pin) — pre-existing,
  unrelated to this lane (both files untouched here).
- `frozen/diversity/*.json` edits make the `diversity_blind_sha256` pins
  in older frozen schedules stale; originals preserved in
  `analysis/leak_repair_backup_20261130.json` and git history.
- 153 rejected pairwise calls overall (parse failures) — no update applied.
- Aggregate of record for this lane:
  `analysis/dossier_quality_rerate_append.json` (latest `per_unit` entry
  per focal); `pair-history.json` now holds all 794 iterations.

Commit: (see git log; data+rerate+leak-repair lane, cache v=20261130c)

## CASCADE-2 amendment — country scope (2026-12-15, partial deploy)

Second cascade pass (fixed identity gate, commit 3e875a14) over the 26
country units uncovered by the 20261130 cascade (24 rejected + IRQ/ZAF
gap_no_json), via `CASCADE2=1 dossier_quality_cascade.py` into its own
run dir/manifest (`dossier-quality-cascade-cascade2-20261130`,
`dossier-quality-manifest-cascade2.json`); first-pass records untouched.
The script's CASCADE2 cap ($10, fresh for this pass) was not approached.

- Cascade: attempted 26 — written 12, rejected 11, gap_no_json 3.
  Cost $0.0822.
- Written: AFG, AUS, AZE, BLM, CAN, IRN, IRQ, LKA, MCO, MEX, PYF, ZAF.
- Still uncovered (14): BLR Belarus (rejected), BMU Bermuda (rejected),
  CUW Curaçao (rejected), FJI Fiji (rejected), FRA France
  (gap_no_json), GRL Greenland (rejected), HND Honduras (rejected),
  MDA Moldova (gap_no_json), MWI Malawi (rejected), PSE Palestinian
  Territories (gap_no_json), TCA Turks and Caicos Islands (rejected),
  TCD Chad (rejected), TTO Trinidad and Tobago (rejected), WLF Wallis
  and Futuna (rejected).
- Leak preflight on the 12 written (rendered dossier, chrome-stripped
  gate + assert_user_text_clean): 0 leaks, 0 not-clean. No repair lane
  needed.
- Rerate (`RERATE2=1 dossier_quality_rerate.py`, own run dir/aggregate
  `dossier_quality_rerate_cascade2.json`, fresh $10 cap): 72 calls —
  ok 58 / rejected 14 / transport_failure 0; spend $0.3476; stopped=None.
  All 12 fully rerated (6 pairs attempted each).
- Sync: 12 new country finals to data/countries.json (score =
  iterativeScore = rerate_final, provenance recorded). Cumulative
  fully-rerated country units in this cascade lineage: 125 previously
  written + 12 = 137 of 151 cascade-flagged; of 233 countries, the
  cascade-uncovered remainder is the 14 named above (all other
  countries were never cascade-flagged / already rerated in prior lanes).
- Build/tests for this partial deploy: tools/build_data.py OK (233
  countries, 3241 admin1 units); standard suite 40 passed;
  test_harness.py 83 passed (747 s).

ADM1 cascade-2 still running at this deploy (pid 20064); its written
units will be leak-preflighted, rerated, synced and reported in a
follow-up amendment. Do not judge ADM1 progress by raw result counts
alone — aggregate/manifest of record govern.

## CASCADE-3 amendment — country scope (2026-12-18, completed)

Third cascade pass over the 14 country units uncovered by CASCADE-2
(11 rejected + FRA/MDA/PSE gap_no_json), via `CASCADE3=1
dossier_quality_cascade.py` into its own run dir/manifest
(`dossier-quality-cascade-cascade3-20261130`,
`research/dossier-quality-manifest-cascade3.json`); prior-pass records
untouched. Script cap CASCADE3_MAX_USD $10 (24k-token call accepted)
was not approached.

- Cascade: attempted 14 — written 11, rejected 3, gap_no_json 0.
  Cost $0.0517 (`cascade3_total_usd` 0.05169440, stopped=None).
- Written: BLR Belarus, BMU Bermuda, CUW Curaçao, FJI Fiji, GRL
  Greenland, MDA Moldova, MWI Malawi, PSE Palestinian Territories,
  TCA Turks and Caicos Islands, TCD Chad, WLF Wallis and Futuna.
- Still uncovered (3, by name — previous dossiers/scores retained):
  FRA France (rejected: tangentialFactors historical-claim validation),
  HND Honduras (rejected: historical-claim validation in summary +
  outOfScopeNotes), TTO Trinidad and Tobago (rejected:
  edit-narrative/pipeline-jargon validation in tangentialFactors +
  outOfScopeNotes).
- Leak preflight on the 11 written (rendered dossier, chrome-stripped
  gate + assert_user_text_clean): 10 clean, 1 failing (MDA —
  user_text_not_clean, numeric social-distance value 5.7 in
  blindSummary/blindSourceSummaries). Repaired via the existing
  numeric-rewrite lane (`leak_repair_20261130.rewrite_numbers`, mimo,
  one attempt per field; backup
  `analysis/leak_repair_cascade3_backup.json`): MDA blindSummary +
  blindSourceSummaries[2] rewritten, re-verified clean (0 leaks),
  cost $0.0010 (shared with the 3 ADM1 MDA siblings below). Scores
  untouched. Post-repair preflight: 11/11 clean, partner dossiers clean.
- Rerate (`RERATE3=1 dossier_quality_rerate.py`, own run dir/aggregate
  `analysis/dossier_quality_rerate_cascade3.json`, fresh $10 cap,
  seed = previous final, partners frozen from live previous finals):
  66 calls — ok 58 / rejected 8 / transport_failure 0; spend $0.3583;
  stopped=None. All 11 fully rerated (6 pairs attempted each).
- Sync: 11 new country finals to data/countries.json (score =
  iterativeScore = rerate_final, bands re-derived for FJI → Elevated
  Risk and WLF → Reduced Risk, provenance recorded). Cumulative
  fully-rerated country units in this cascade lineage: 137 previously
  written + 11 = 148 of 151 cascade-flagged; of 233 countries, the
  cascade-uncovered remainder is the 3 named above (FRA, HND, TTO).
- Build/tests for this deploy: tools/build_data.py OK (233 countries,
  3241 admin1 units); standard suite 40 passed; test_harness.py 83
  passed; test_cascade3_gate.py 11 passed.
- Cache: v=20261130m → v=20261130n (js/app.js, index.html).

ADM1 cascade-3 rerate follows in adm1-rerun-report.md (371 written
units); it is a separate pass/deploy with its own cache step.

Commit: see git log (CASCADE-3 country data commit; this amendment is
committed with it — hash recorded in the follow-up Report line).

## CASCADE-4 amendment — country scope, empty subset (2026-12-19)

Diagnosis (`cascade4-remainder-diagnosis.md`): the 3 CASCADE-3 country
remainders are all stage-1 prose-validator failures — FRA France
(HISTORICAL_OVERREACH in tangentialFactors), HND Honduras
(HISTORICAL_OVERREACH in summary + outOfScopeNotes), TTO Trinidad and
Tobago (META_NARRATIVE edit-jargon in tangentialFactors +
outOfScopeNotes). Rule 4b(d) already reinforced exactly these bans in
CASCADE-3; there is no new general lever evidenced by the persisted
fields, so the justified CASCADE-4 country subset is empty and no
country generation was run. The 3 remain uncovered by name (previous
dossiers/scores retained). Cumulative fully-rerated country units in
the cascade lineage unchanged: 148 of 151 cascade-flagged.

## CASCADE-5 amendment — country scope, final 3 residuals (2026-12-21, completed)

Machinery and the two pre-live safety fixes are committed in `d3b109ae`
and `5a743253`. Runtime-derived scope was exactly the 3 latest-non-written
country residuals (FRA/HND/TTO); no CASCADE-4 written or unrelated record
was included. Only general evidence-based fixes were used; identity-leak
detection was not weakened.

- Generation (`CASCADE5=1 CASCADE5_MAX_USD=10 dossier_quality_cascade.py`,
  own run dir `dossier-quality-cascade-cascade5-20261130` and manifest
  `research/dossier-quality-manifest-cascade5.json`): attempted 3 —
  written 3, rejected 0, gaps 0; exit 0. Spend $0.0096643288;
  `cascade5_stopped=None`. FRA/HND/TTO had the eight dossier text fields
  regenerated; generation did not alter sources or scores.
- Offline validation of the written records: 3/3 passed the visible/blind
  validators and rendered-dossier identity-leak/user-text gates. No repair
  lane was needed.
- Rerate (`RERATE5=1 dossier_quality_rerate.py`, own aggregate
  `analysis/dossier_quality_rerate_cascade5.json`, previous-final seeds,
  fresh $10 session cap): 18 calls — ok 15 / rejected 3 /
  transport_failure 0; spend $0.110561983; `stopped=None`. All 3 fully
  rerated: 6 pairs completed and 5 okay pairs for each country.
- Sync: 3 finals to `data/countries.json`; `score = iterativeScore =
  rerate_final`, `ratedAt=2026-12-21`, Cascade-5 provenance recorded.

| Country | Seed | Final | OK pairs | Band |
|---|---:|---:|---:|---|
| France (`FRA`) | 0.565033 | 0.555178813440 | 5/6 | Elevated Risk (unchanged) |
| Honduras (`HND`) | 0.284127 | 0.300798735360 | 5/6 | High Risk (unchanged) |
| Trinidad and Tobago (`TTO`) | 0.492008 | 0.475278781440 | 5/6 | Elevated Risk (unchanged) |

- Cumulative fully-rerated country units in this cascade lineage:
  148 + 3 = **151 of 151 cascade-flagged**. No country remainder from the
  original 14 CASCADE-5 residuals remains.
- Combined country generation + rerate spend: **$0.1202263118**.
- Final snapshot-to-live audit: only FRA/HND/TTO have non-derived changes;
  all other country changes are build-derived ranks or `divisionSpread`.
  Sources and blind source summaries are unchanged.
- Build/tests: `tools/build_data.py` OK (233 countries, 3241 admin1 units);
  standard suite 40 passed; cascade suites 43 passed (25 CASCADE-5 plus 18
  CASCADE-3/4); `test_harness.py` 83 passed.
- Cache: v=20261130q → **v=20261130r** (`js/app.js` ×2, `index.html`).

Commit: `4bf534f2` (pushed to `origin/main`; cache `v=20261130r`).

Final verification close-out (2026-12-21): the detached final harness exited
0 with 83/83 tests passing (335.625s). Independent read-only review found no
deployment blockers; its sole P2 chronology follow-up is recorded in
`adm1-rerun-report.md`.

## CASCADE-6 close-out (2026-12-26) — country lane

Scope/root cause: CASCADE-6 source-relevance repair. Off-topic (zero
trans-vocabulary-hit, no per-link KEEP verdict) sources had been carried
into dossiers; the sweep flagged 244 instances / 181 URLs. Fixes: pruned
off-topic sources (`tools/apply_links.py`, `audit_relevance_results.py`,
`consolidate_record.py` relevance quarantine), per-link review lane
(`tools/review_link.py`, `review_flagged_links.py`, `apply_link_review.py`,
`data/link_review/`), intake restoration for 17 pruned records
(`data/intake_out/pruning17_*.json`), regeneration of 40 dossiers
(4 country + 36 adm1) with check_blind routing/leak-repair hardening, and
the harness external-denominator exemption guard. No upper clamp; identity
leak detection not weakened; no hand-edited prose.

Rerate (adopted aggregate `dossier_quality_rerate_cascade6.json`, run
`dossier-quality-rerate-cascade6-20261226`, seed 20261127): 5/5 country
focals fully rerated (ESH, GIB, MDV, MEX regenerated + COD blind-only),
`transport_failure=0`, `rerate_uncovered=[]`, spend $0.1495794469. ADM1
lane: 116/116 fully rerated, spend $2.9862255279, 688 calls (see
`adm1-rerun-report.md`). Focal total 121; 15 adm1 band crossings, 0 country
band crossings. Frozen-presync SHA256
`d2fa3674c2c193ea7d92bc49825c68877f14389347070d04352f146d50a175ae`.

Sync: established CASCADE-5 mechanism extended with RERATE6 mode
(`sync_rerate_finals_broader.py` 5 countries, `adm1_sync_finals.py` 116
adm1; parents frozen anchors, focal-only updates, no upper clamp), then
`tools/build_data.py` recomputed ranks/divisionSpread (233 countries /
3241 adm1). Record-wise verification vs pre-sync: only the 121 focals'
score/iterativeScore/band/scoreProvenance/ratedAt changed; all other
changes derived-only (rank/worldRank/countryRank/divisionSpread/
lowEndUncertain); no sources/prose/blind changes from sync. Cache
v=20261130r → v=20261130s (3 refs). Deploy commit recorded in the
accompanying commit; CI/Pages/live verification in
`/tmp/wcape-forensics/deploy-results.json` (CASCADE-6 deploy addendum).

## CASCADE-7 close-out (2026-12-27, deployed)

Scope (evidence-quality remediation): 53-URL re-review wave; 72
source-summary corrections on 70 records via full-text-verified
exact-match propagation (36 URLs); 1 restore (Central Luzon
`36201628B47630810559445` <- Philippines TIP); 74 dossiers regenerated
(25 country + 49 adm1), incl. 5 gate rejections repaired (IND, Andaman,
Gujarat, North Carolina, Nova Scotia); 392 units rerated (25 country +
367 adm1). Root-cause fixes: `review_link.py` HTML prompt cap
12000->120000 + PDF cap 30000->150000 + `text_truncated` flag +
truncated-negative -> unverifiable + wrapper/binary-no-text ->
unverifiable + Wayback raw-PDF fetch; `apply_link_review.py`
`_materially_differs` + `is_full_text_verified` + `--only-urls` +
`--restore-from-baseline` + `find_verdict_exact` (exact match for
propagation/restore, prefix match only for pruning);
`consolidate_record.py`: `_negation_governs` mid-paragraph fix +
`derive_blind_source_summaries` bounded count_mismatch retry; sync
RERATE7 mode + record-wise verification. Spend: regen ~$0.2834 +
rerate country $0.6685538607 + adm1 $8.9400977791 = $9.6087, plus
review waves ~$0.1527. Band crossings: 35 total — 3 country (MCO
Elevated->Reduced 0.5784->0.6058, KAZ Elevated->High 0.4844->0.3929,
SYR High->Severe 0.2416->0.1638) and 32 adm1 (full id list in
`/tmp/wcape-forensics/cascade7-sync-verify.json`). Postconditions:
both aggregates `transport_failure=0`, `rerate_uncovered=[]`;
sync unexpected=0, 0 sources/prose/blind mutations. Deploy
verification: live sha256 countries
`92f8ec35f6a8a8bc9d90f67587670e43f2f63f9bff31df908dcdf7f91766091b`,
admin1 `c448e3d1c43fec83dc4f0741515ac049169dcb250f298b628ed28a3284d66595`
(byte-identical to local; 233 countries / 3241 ADM1; cache
v=20261130t); CI 9b5d4d0f validate+Pages success (Python-3.12 CI fix:
pip install pytest + `encoding=utf-8`; see
`/tmp/wcape-forensics/ci-fix-results.json`). Machine record:
`/tmp/wcape-forensics/cascade7-deploy-results.json`.

## CASCADE-8 close-out (2026-12-28) — country lane

Scope/root cause: CASCADE-8 chronology grounding (P2 from CASCADE-5
review). Unsupported full dates conflated publication (dateline) dates
with event dates. General fix, no weakened gates, no hand-edited prose:
`consolidate_record.py` CHRONOLOGY GROUNDING prompt block + published-date
source inventory + deterministic `chronology_grounding_problems` gate
(full dates only; years advisory; proper-noun years exempt), wired in
`dossier_quality_cascade.pre_gate_problems`; bounded grounding retry +
strict semantic audit on forced lanes. Sweep flagged 15 dossiers; all 15
regenerated gate-clean (8 country: SVN, CHL, LUX, DZA, IRQ, COD, XKX, ESH
+ 7 adm1); regen spend $0.1241806468.

Rerate (adopted aggregate `dossier_quality_rerate_cascade8.json`, run
`dossier-quality-rerate-cascade8-20261228`, seed 20261127): 8/8 country
focals fully rerated, `transport_failure=0`, `rerate_uncovered=[]`, spend
$0.2061447321. ADM1 lane: 137/137, $3.3216255306, 810 calls (see
`adm1-rerun-report.md`). Focal total 145; 10 band crossings, all adm1,
0 country.

Sync: RERATE8 mode (`sync_rerate_finals_broader.py` 8,
`adm1_sync_finals.py` 137; frozen partners/seed/order, focal-only, no
clamp), then `tools/build_data.py` (233 countries / 3241 adm1, 0 bad
bands). Record-wise verification vs pre-sync: unexpected=0, 0
sources/prose/blind/identity mutations, all 145 focal scores match
aggregates, non-focals derived-only. Machine record:
`/tmp/wcape-forensics/cascade8-sync-verify.json`. Cache v=20261130t ->
v=20261130u (3 refs). Post-build sha256: countries
`1814360871415831e88b87f8cb2af2a66640f035ba1aa49ca57cb431e895fe14`,
admin1
`e3e31b5d36ae3bb2c6cfa51c5c4377fd3a2547802c080421b519aab6e1153576`.
Total spend $3.6519509075. Deploy verification: verified 2026-12-28 (commit
90e5e5b8; live byte-identical, cache v=20261130u, 145/145 focals;
see `/tmp/wcape-forensics/cascade8-deploy-results.json`.
