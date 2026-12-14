# Backlog audit — post-ADM1-rerate-follow-up-5 (2026-11-30 cache)

Audit basis: HEAD `fd075886` (ADM1 follow-up 5, cache `v=20261130h`,
1352/1352 written ADM1 units fully rerated, 0 uncovered). Scope: no rerating,
no data-score edits, no `dossier_quality_rerate.py` process started. Edits made
by this audit are limited to §2d documentation in
`research/PIPELINE_INVARIANTS.md` and this report. Frozen pins and
`tools/blind_pairwise.py` were **not** edited (see §2a proof).

## 1. README.md compliance — item by item

README.md is short (63 lines) and contains no numbered checklist; every
concrete requirement/claim in it is listed below. Verdicts cite live evidence
at HEAD.

| # | README requirement / claim | Verdict | Evidence |
|---|---------------------------|---------|----------|
| R1 | Zoomable colour-coded world map estimating risk to trans visitors "in every country and, where evidence supports it, in first-level administrative divisions" | **Satisfied** | `data/countries.json`: 233 records, all numeric `score`, all `summary`+`blindSummary` (233/233). `data/admin1.json`: 3,241 records, all numeric `score`; 598 `dossier`, 1,219 `estimated`, 828 `inherited`. `boundaries/countries.geojson` 233 features, `boundaries/admin1.geojson` 3,241 features. |
| R2 | Live site GitHub Pages static, no build step; completed work deployed automatically, never held for approval/review | **Satisfied (process; git evidence)** | `main...origin/main` in sync at `fd075886`; follow-ups `84dfda19`/`283549b5`/`be3c4d6a` record "Auto-deployed (commit + push)". `.github/workflows/validate.yml` runs freeze tests → `build_data.py` → sync check → boundary/JS checks. Caveat: workflow has no Pages deploy step (relies on branch-source Pages setting, not verifiable from repo alone). |
| R3 | Full methodology in `METHODOLOGY.md`, also linked from About dialog | **Satisfied** | `METHODOLOGY.md` present; `js/app.js:512,529` links it; About dialog `index.html:55`, `js/app.js:546`. |
| R4 | 0.00 = near-certain imprisonment **and** likely execution, both not either; 1.00 = safe end; five bands are display groupings, not calibrated thresholds | **Contradicted by current canonical wording** | README:24-27 states old endpoint. Revised in `c5ef6071` (2026-11-12): `METHODOLOGY.md:13`, `tools/blind_pairwise.py:181,523,613`, `js/app.js` About all say "imprisonment highly likely after discovery, with the real potential for execution". Bands in live data are exactly Severe/High/Elevated/Reduced/Low Risk. **Unsatisfied:** README is the only file still stating pre-`c5ef6071` endpoint; recommend amending README to match METHODOLOGY. No record scores exactly 0.00/1.00 (country 0.0795–0.8551; admin1 0.028–0.8871). |
| R5 | Score conditional on discovery; passing/silence/avoidance earn no credit | **Satisfied** | README:28-30; `METHODOLOGY.md` "Conditional on discovery"; rubric rule 10 in `tools/blind_pairwise.py`. |
| R6 | Covers everyday exposure (public presence, bathrooms, documents/borders, police, arrest/detention incl. mismatched placement, harassment/violence, medication); excludes general travel risks/resident-only except directly bearing | **Satisfied as stated scope** | README:31-35 mirrors `METHODOLOGY.md` "What is scored" (A–K taxonomy, `research/outing-risk-taxonomy.md`) and About dialog. Per-record enforcement is via rubric/prompts, not machine-verifiable; no counter-evidence. |
| R7 | Evidence varies; popups list sources where provided, flag open questions | **Satisfied** | `js/app.js:236-252` renders Sources + out-of-scope text. 233/233 countries have `sources`; 3,177/3,241 admin1 do (64 without — "where provided"). |
| R8 | No local evidence → national score, popup says so; missing evidence ≠ safety/danger | **Satisfied** | `js/app.js:195` "no separate subnational assessment; national score shown", `:245` "Inherits national score"; 828 admin1 `inherited`. |
| R9 | De jure: Crimea/occupied in Ukraine; Kashmir along LoC; decisions in `tools/patch_dejure.md` | **Satisfied** | `patch_dejure.md` rows 4/9/14. Crimea/Sevastopol/Donetsk/Luhansk `iso3=UKR` in data with `operativeParent=RUS` for rating (rule 3, tested). Gilgit-Baltistan/Azad Kashmir under PAK per LoC patch. |
| R10 | geoBoundaries gbOpen/ADM1 CC BY 4.0; Western Sahara from de jure Morocco/W.Sahara boundary line | **Satisfied, wording discrepancy** | `patch_dejure.md`: gbOpen ADM0, **Western Sahara from Natural Earth 10m** (gbOpen has no ESH). README:41-42 phrase imprecise; About dialog correctly says Natural Earth. ESH unit exists in data. |
| R11 | Repo layout (`index.html, css/, js/`, `boundaries/`, `data/`, `research/`, `tools/`, `METHODOLOGY.md`) | **Satisfied** | All paths exist. |
| R12 | Disclaimer: informational, not personalised advice; verify advisories | **In README; absent from About dialog** | README:63-64 present. No such string in `index.html`/`js/app.js` (grep: README only). **Unsatisfied (minor).** |
| R13 | Never hold completed work for review; uncertainty in report, does not block deploy | **Satisfied at HEAD** | Follow-up 5 `84dfda19` committed+pushed with residuals reported. |

**Unsatisfied/ambiguous by name:** R4 (README 0.00 endpoint stale vs
METHODOLOGY/rubric/`c5ef6071`), R10 (README Western-Sahara provenance phrase),
R12 (disclaimer missing from About dialog). Docs-consistency only; listed,
not fixed (outside edit mandate except §2d).

## 2. Backlog items

### 2a. `test_harness.py` frozen-schedule hash failure — diagnosed, left untouched

**Current status (run this audit):** `test_harness.py` →
**1 failed, 82 passed, 55 subtests passed** (402 s). Sole failure:
`FrozenParentRatingScheduleTests::test_frozen_scored_carries_parent_rating_and_rebuild_matches_hashes`.

Exact error (`harness.verify_schedule_sources`, `harness.py:1543`):

```
source drift: tools/blind_pairwise.py sha256 efc5e20f36851778cd6328c749d2aad8fb5c5b860768e38f72f40d7a49d0a5de != pinned 5317d211628aaec4288541eef67ddc8375309e480babc5f733a6b183b012797e; rebuild the schedule against the current bytes
```

**Root cause — pin is a correct historical record; code change is legitimate;
neither side is wrong.** Frozen schedules pinned at `01e50f36` (2026-11-08);
`git show 01e50f36:tools/blind_pairwise.py | sha256sum` reproduces pin
`5317d211…` exactly. Only subsequent change is `c5ef6071` (2026-11-12,
"Revised 0.00 endpoint and draft v4 synthetic anchors"): 3+/5-, all hunks the
same intentional revision "near-certain imprisonment and likely execution" →
"imprisonment highly likely after discovery, with the potential for
execution" (lines 181, 523, 613) + matching `METHODOLOGY.md` revision.
`git log 01e50f36..HEAD -- tools/blind_pairwise.py` = only `c5ef6071`.

**Why updating the pin alone would be wrong (proof):** `run_schedule_gates`
checks source pins **and** `verify_schedule_hashes` (rebuilt message hashes
vs frozen per-call hashes). Rebuilding from current code mismatches **60/60
call hashes** (30 calls × system+user) in both `schedule_admin1_USA.json`
and `schedule_admin1_USA_scored.json`: (i) system text embeds revised
endpoint via `harness._production_scale` → `BP.build_admin1_system_prompt`;
(ii) user texts embed data files whose pins (`e87cace9…`/`428bcba6…`) are
superseded by current `50bc3756…`/`a93b862d…`. Taxonomy pin `bce93480…`
still matches. Re-pinning `sources` alone moves failure to
`verify_schedule_hashes`; rebuilding calls destroys the frozen artifact's
evidentiary value. **Disposition: still-open, correctly left untouched.**
Honest fixes (future, exceed mandate): (a) exempt this class as historical
(slot-maps only, as passing sibling test does), or (b) regenerate versioned
schedules under current rubric+data. Pre-existing, unrelated to follow-up 5;
already recorded in `all-countries-rerun-report.md` residuals.

### 2b. Stale `diversity_blind_sha256` pins — quantified, report-only

Method: `sha256(clean(blindDiversity))` (`harness._load_diversity_dir`) over
current `frozen/diversity/batch-0..3.json` (233 ISO3) vs every pin in frozen
schedules (1,414 pins; admin1 schedules carry none).

**Result: 226 mismatching pins, 0 missing ISO3s.**

| Schedule | Pins | Mismatches | ISO3 |
|----------|------|-----------|------|
| `schedule_country_US_v1.json` | 69 | 69 (all) | match `diversity-v1/` 69/69 |
| `schedule_country_NPL_v1.json` | 67 | 67 (all) | match `diversity-v1/` 67/67 |
| `schedule_country_GBR.json` | 66 | 66 (all) | match `diversity-v1/` 66/66 |
| `schedule_country_all.json` | 200 | 4 | ARE, MHL, SLB, USA |
| `schedule_country_all_anchored.json` | 200 | 4 | ARE, MHL, SLB, USA |
| `schedule_country_all_w2.json` | 200 | 4 | ARE, MHL, SLB, USA |
| `schedule_country_all_w3.json` | 200 | 4 | ARE, MHL, SLB, USA |
| `schedule_country_bag.json` | 140 | 4 | ARE, MHL, SLB, USA |
| `schedule_country.json` / `_nolocal.json` | 69 ea. | 1 ea. | USA |
| `schedule_country_NPL.json` / `_NPL_nolocal.json` | 67 ea. | 1 ea. | USA |

Why: two legitimate recorded waves — `7e479344` (country leak-repair) changed
`blindDiversity` for ARE, COK, FLK, FRO, SLB, USA, VGB (cleaned-text diff vs
parent; only ARE/SLB/USA drawn in `_all*`/`_bag`; USA sole mismatch in small
schedules; e.g. USA `a1bb3852…` → current `1561b2ae…`); `a5c1a7a6` (ADM1 leak
repair) changed CYM, MHL ("islands" → neutral; MHL `78f3eb62…` → `c3da26df…`
in all five `_all*`/`_bag`; CYM pinned in no schedule, 0 mismatches). The
three fully-stale schedules match preserved `frozen/diversity-v1/` exactly —
internally consistent historical artifacts. Originals in git history
(`7e479344^`, `a5c1a7a6^`) + `analysis/leak_repair*_backup_20261130.json`.
**Disposition: still-open by design, report-only. No frozen file edited.**
Future reruns need fresh schedules, not pin edits.

### 2c. Gate stop-list, 7 GAP records, 208 uncovered cascade records

**Gate stop-list extension — confirmed.** Generic-token stop list is
`harness._NAME_STOP` (`harness.py:719`: province, region, district,
autonomous, north, south, east, west, central, new, state, city, county,
prefecture, governorate, territory, division, proper, island, capital;
from `014d0f16`); sub-4-letter or stop tokens never become identity terms
(`_name_tokens:840`). Two later extensions are operative for rerate gating:
(i) ISO3 term matched **case-sensitively** (exact uppercase) so AND/ARE/PER
≠ and/are/per (`find_identity_leaks:963`, with `7e479344`); (ii) rerate
preflight strips two exact chrome strings (`PARENT NATIONAL FRAMEWORK …`,
`DATA STATUS …`) before gating (`dossier_quality_rerate.py:257-271`, mirrored
`leak_repair_adm1_20261130.py:73-94`). Report-only; no gate code changed.
Residual overbreadth (substring/ISO false positives) documented below, not fixed.

**7 GAP records — two sets, both confirmed by name.**

1. *England-era* (`england-rootcause-report.883e7e7e.md` §6.1, sweep
   `dossier-quality-sweep-20261127`): GAP ∉ cascade set, never regenerated
   *in that pass*. Current ADM1 manifest disposition: Madre de Dios
   `1875124B2667580847298` written; Cantabria `25490228B37069901476290`
   written; Enugu `27671186B90910891533368` written; Gaziantep
   `25984515B63001774148772` rejected; Isparta `25984515B9026957888422`
   rejected; New Hampshire `66186276B86627915353587` rejected; Chiapas
   `31927357B65177449444732` OK in 20261130 ADM1 sweep (absent from manifest).
2. *Current 20261130 sweep* (`analysis/dossier_quality_sweep.json`; counts
   field says GAP 7 but records/`results.jsonl` contain **6** GAP rows —
   pre-existing off-by-one, flagged not fixed): Acre `14911670B96632893955983`
   (parse_error) — OK in ADM1 sweep; Andhra Pradesh `1811400B84418948762846`
   (bad_verdict) — rejected; Ucayali `1875124B80189625477090` — written;
   La Roja `19177384B72583408220290` — written; Krasnoyarsk Krai
   `28173009B65133456612022` — OK in ADM1 sweep; North Ossetia–Alania
   `28173009B7235812138525` — rejected. GAP ∉ `FLAGGED`
   (`dossier_quality_cascade.py:59`) by construction.
Disposition: **documented, still-open** for rejected subset (Andhra Pradesh,
North Ossetia–Alania, Gaziantep, Isparta, New Hampshire).

**208 uncovered — historical, superseded.** England-era cascade
(`dossier-quality-cascade-20261127`: 445 attempted, 237 written / 179
rejected / 29 gap_no_json; 208 = 179+29; `before-allcountries` snapshot
446 records = 207 uncovered). Current: country cascade 20261130 — 151
attempted, **26 uncovered** (24 rejected + 2 gap_no_json: IRQ, ZAF); ADM1
cascade 20261130 — 2,554 attempted, **1,202 uncovered** (1,163 rejected +
39 gap_no_json: Kukës, England, Santa Catarina, Nimba, Dubasari, Region of
Bratislava, Cerro Largo, Brussels Hoofdstedelijk, Niger, Tomsk Oblast,
Karachay-Cherkessia, Chittagong, Bangkok, Saraburi Province, Dar es Salaam,
Minsk, Kafr el-Sheikh Governorate, Amman, Karak, Saint Thomas Lowland,
Saint Thomas Middle Island, Federation of Bosnia and Herzegovina, Brčko
District, Enga Province, Shirak, Lori, PARAGUARI, Riau, Colorado,
California, Florida, New Jersey, Esmeraldas, Ontario, Comarca Guna Yala,
Lagunes, Birgu, Réunion, Wallis and Futuna Islands). ADM1 *rerate*
uncovered = 0 (`rerate_uncovered=[]`, 1352/1352). Top reject tokens: THA
(152), trans (61), national (55), Saint (54), ROU (39), TUR (34).
Disposition: **documented, still-open** (second cascade pass after leak
repair per ADM1 residuals; not attempted here).

### 2d. Seed-at-previous-final rule — was absent, now documented

`PIPELINE_INVARIANTS.md` had parent-current seeds (rule 8b) but no entry for
the rerate lane's seed rule (grep: `seed_previous_final` only in
`dossier_quality_rerate.py:407` + reports). Code truth: `prev_final` =
`iterativeScore` else `score` (`:87-92`); ADM1 resume uses frozen pre-sync
snapshot (`:120-144,227`). **Fix applied (docs only):** new §10 in
`research/PIPELINE_INVARIANTS.md`. No behaviour change.

## 3. Standard suite — verbatim results

```
$ python3 -m pytest tools/test_freeze_paths.py tools/test_instruments.py tools/test_pipeline_invariants.py -v
40 passed, 1 warning in 34.72s
```

Composition: freeze 24 + pipeline-invariants 16 = 40 pytest tests;
`test_instruments.py` collects 0 pytest tests, standalone:
`instrument classification regression tests: 7/7 pass`. Sole warning:
drift report-only flags 69 ISO3 groups (GGY, TCA, PRI, SHN, AIA, FRO, ESH,
IMN, PCN, CYM, GUF, MSR, VGB, ARG, CUW, GUM, MYT, MTQ, BES, ARE, TCD, ZAF,
MKD, CAN, FLK, USA, TLS, CAF, VAT, WLF, VEN, NCL, BMU, KNA, BDI, VIR, MHL,
GHA, SEN, KGZ, HRV, COL, TTO, BOL, LAO, CPV, MDV, BEN, WSM, MOZ, PER, ALB,
ECU, DNK, SRB, PAN, KWT, NZL, CZE, ASM, THA, LIE, GIB, BGR, HTI, BEL, VUT,
SUR, AGO) — data state, not failure. `test_harness.py`: **1 failed, 82
passed, 55 subtests passed** (§2a, pre-existing).

## 4. Edits, build, commit

Edits: `research/PIPELINE_INVARIANTS.md` (§10) + this report only. No data/
js/ frozen/blind_pairwise changes — no `build_data.py`, no cache bump
(`v=20261130h` unchanged). Unrelated dirty `runs/nondossier-muse-20261119/`
+ untracked artifacts untouched/uncommitted. Credential gate on staged diff
before commit (§5).

## 5. Disposition summary

| Item | Disposition |
|------|-------------|
| README R4/R10/R12 | Documented; still-open (docs fix recommended) |
| 2a test_harness hash | Diagnosed; pin correct, code legitimate; **still-open, untouched** |
| 2b diversity pins (226) | Quantified; **still-open by design, report-only** |
| 2c stop-list | Confirmed + documented |
| 2c 7 GAP (both sets) | Named; rejected subset still-open |
| 2c 208 uncovered | Confirmed historical; superseded (country 26 / ADM1 1,202 cascade; rerate 0) |
| 2d seed rule | **Fixed (documented)** §10 |
| 3 suite | 40 passed; instruments 7/7; harness 82/1 pre-existing |

Commit: see git log (report + §10; cache unchanged).

## 6. Docs fix addendum (2026-11-30, commit `6001a831`)

R4/R10/R12 fixed in `6001a831` (cache `v=20261130i`):

- **R4:** `README.md` 0.00 endpoint amended to the canonical wording from
  `METHODOLOGY.md:13` ("imprisonment highly likely after discovery, with the
  real potential for execution"); "both, not either" and
  bands-are-display-groupings clarifications retained.
- **R10:** `README.md` Western Sahara provenance corrected to Natural Earth
  10m admin-0 (public domain), gbOpen has no ESH unit — matching
  `tools/patch_dejure.md`.
- **R12:** README disclaimer (informational, not personalised advice; verify
  official travel advisories) added to the About dialog in `js/app.js`
  `aboutHTML()` (the dialog content lives only there; `index.html` has an
  empty `#aboutContent` placeholder). Cache bumped in `js/app.js` (x2) and
  `index.html` (x1). No scores/data/frozen files/`tools/blind_pairwise.py`
  changed; no rerate started. Symptomatic sweep of live-facing docs/code
  (`README.md`, `METHODOLOGY.md`, `index.html`, `js/app.js`, `css/`) found no
  other stale "near-certain imprisonment"/"likely execution" endpoint
  wording — only historical research/frozen artifacts retain it, left
  untouched. Validation: 40/40 standard tests pass (1 pre-existing drift
  warning); credential gate on staged diff zero matches.

## 7. Close-out addendum (2026-11-30, code-level backlog §2a/§2b/§2c/sweep-GAP)

No scores/data changed, no rerate/cascade run, no frozen schedule or
`tools/blind_pairwise.py` edited, no cache bump (`v=20261130i` unchanged;
no `js/`/`index.html` change).

- **§2a frozen-hash test — FIXED (test-only).** Root cause as §2a: pin
  `5317d211…` correct at `01e50f36`; legitimate revisions (`c5ef6071`
  rubric endpoint + superseded data pins) make rebuilt-message hashes
  permanently diverge, so `run_schedule_gates` could never pass on the
  frozen USA pair. Converted only
  `test_frozen_scored_carries_parent_rating_and_rebuild_matches_hashes`
  to the sibling slot-map treatment: `validate_schedule_doc` structure,
  `sources` equality between the pair, per-call identical
  `system_sha256` / differing `user_sha256` (parent-rating block changes
  only scored user text), and `selection == slot_map` order in both
  files — i.e. the artifact verified against itself — plus the original
  rebuilt-hash/parent-block assertions on a synthetic scored schedule
  built from current bytes (temp `FROZEN_DIR`). Result:
  `test_harness.py` **83 passed** (was 82 passed / 1 failed).
  Standard suite: **40 passed** + instruments 7/7 (unchanged).
- **§2b diversity pins — no live assertion (code untouched).**
  `diversity_blind_sha256` is write-only at schedule-build time
  (`harness.py` builders + one length assert in `test_harness.py:1296`);
  nothing compares frozen pins against current `frozen/diversity/`
  bytes. 226 mismatches remain historical/report-only (waves
  `7e479344`, `a5c1a7a6`; three v1 schedules match `diversity-v1/`).
  No frozen pin edited.
- **§2c gate stop-list — FIXED (harness + cascade).** Diagnosis from
  `runs/dossier-quality-cascade-adm1-20261130/results.jsonl` (1,163
  rejected; generated text is not persisted, so classification is by
  recorded problem tokens + term provenance):
  - THA (152 occ./66 rec.), ROU (39/24), TUR (34/24): **substring false
    positives (b)** — all hits are cascade `blind_gate` regex
    (`re.search(re.escape(token), t, re.I)`, no word boundaries):
    "tha" in that/Thai/Thailand, "tur" in culture/Turkey, "rou" in
    through/route. `find_identity_leaks` never flagged them (ISO3 exact
    uppercase word-boundary). Fix `dossier_quality_cascade.py:
    blind_gate`: word-boundary match; ISO3 case-sensitive exact
    uppercase (mirrors harness), names case-insensitive.
  - trans (61/30): **(b)** — KEN sibling-token carrier ("Trans Nzoia");
    bare "trans" is thematic prose vocabulary. Full name/"Nzoia" still
    flag. Added `trans` to `harness._NAME_STOP`.
  - national (55/19): **(b)+(c)** — PNG/GRL sibling carrier ("National
    Capital District", "Northeast Greenland National Park") plus the
    constant `PARENT NATIONAL FRAMEWORK` / DATA STATUS chrome.
    Added `national` to `_NAME_STOP` and centralized exact chrome
    stripping inside `find_identity_leaks` (`_GATE_CHROME`).
  - Saint (53/14): **(b) bare-token only** — many legitimate
    parish/parent names (JAM/BRB/KNA/ATG/DMA/SEN; "Saint Kitts and
    Nevis"); full focal names ("Saint Mary") and partner tokens
    ("Mary") still flag. Added `saint` to `_NAME_STOP`.
  - states (16 rec.): **(b)** USA parent-token carrier ("United
    States"); added `states` to `_NAME_STOP` (pattern already had
    `state`). True leaks preserved: exact focal names, distinctive
    tokens, ISO3 exact-uppercase word-boundary — all verified by
    synthetic checks (name/ISO/"Trans Nzoia"/"Saint Mary" still reject;
    bare trans/national/Saint prose and chrome blocks pass).
  - Offline recount over the 1,163 rejected records (recorded problems
    reclassified under the new rules; generated text not persisted, so
    this is a token-level upper bound for the regex-ISO class):
    **306 would now pass, 857 still reject** (273 of those carry
    non-gate validator problems). Pass-now by class (records):
    THA 48, trans 22, TUR 17, ROU 16, states 15, national 13.
    Still-reject top identity tokens: municipality 14, administrative
    10, islands 9, northern 9, novads 7 (generic carriers retained
    deliberately — only the four proven pure-FP carriers above were
    stopped; extending the stop-list further is a separate decision).
    No dossier written.
- **Sweep GAP off-by-one — FIXED (generator only).**
  `analysis/dossier_quality_sweep.json` counts `{OK 459, THIN 258,
  POSTURE_EXCLUDED 107, GAP 7}` vs 822 rows `{OK 453, THIN 257,
  POSTURE_EXCLUDED 106, GAP 6}` (every verdict over-counted by resume
  re-tally). Root cause in `dossier_quality_sweep.py`: prior rows are
  tallied into `counts` at startup, then the aggregate re-wrote that
  running counter instead of recounting `rows`. Fix: recompute
  `counts` from `rows` at aggregate time. Historical aggregate and
  ledger left untouched. (`dossier_quality_sweep_adm1.json` recounts
  clean: 1976/687/577/1 = 3241 rows.)
- Validation: `test_harness.py` 83/83 (403 s); standard suite 40/40 +
  instruments 7/7; gate sanity checks above pass. Credential gate on
  staged diff: 0 matches. Commit(s): see git log (this addendum records
  the close-out commit hash in the follow-up "Report:" commit).

Close-out commit: `3e875a14` (pushed; HEAD==origin/main at that commit;
cache `v=20261130i` unchanged). Pre-existing dirty/untracked files
elsewhere in the tree were not staged.
