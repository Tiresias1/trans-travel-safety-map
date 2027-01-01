# Pre-registration — Old-vs-New Recreation Comparison (V1 vs V2)

**STATUS: COMMITTED (parent-reviewed 2026-12-30).** Committed into the V2
worktree as part of the recreation run; this commit's hash is the
pre-registration record (no V2 judging/scoring beyond the bounded pilot
smoke — whose reports live outside the repo — precedes it; full-corpus
judging/scoring remains gated behind this document). Thresholds below are
active for the scale-up comparison.

- Protocol source: /tmp/kort-recreation-20261229/reports/03-evaluation-protocol.md
- Sampling frame builder: evaluation/make_sample.py (stdlib only, deterministic)
- Frame key: evaluation/sample.json (md5 c7d1e23524af2bb93cb3f3792b1829f0)
- Link enumeration: evaluation/link_frame.json (md5 fa318ce9865e0958114697de8c842b50)
- RNG seed: **20261230** (python `random.Random(20261230)`, sorted candidate
  lists, fixed consumption order documented in make_sample.py docstring;
  re-run produces byte-identical output — verified by md5 comparison)
- V1 inputs (read-only, hashed at freeze):
  - countries.json md5 49755215faaa5637d663faf738802b38 (233 records)
  - admin1.json md5 d65b7832bc2ca5fc94f3b1882ec3154d (3,241 records:
    598 dossier:true, 2,643 dossier-not-true)
  - meta.json bandEdges [0.2, 0.4, 0.6, 0.8, 1.0], bandLabels
    [Severe Risk, High Risk, Elevated Risk, Reduced Risk, Low Risk];
    edge-computed bands verified equal to the stored band field on all
    233 + 3,241 records (0 mismatches)

## 1. Purpose

Pre-register, before any judging, the sampling frame, metrics, thresholds and
stop rules for the old-vs-new (V1 vs V2) comparison of the trans-travel-safety
map recreation. The comparison judges whether a from-scratch V2 reproduction is
equivalent to V1 within pre-registered margins; it never demands identical text
or scores (protocol section 5: equivalence framing, evidence-delta adjustment,
TOST-style margins, Holm correction across the ~15 pre-registered metrics).

**Ordering note (honest record):** a bounded 10-jurisdiction pilot smoke
(reviewers + consolidation + blind comparisons) ran BEFORE this commit, under
the mission control dir, to test pipeline rerunnability and set research-depth
requirements. It did not touch the full sampling frame below and its packets
are disjoint from the scale-up waves. This document governs the scale-up
comparison; pilot findings may tighten (never loosen) research requirements.

## 2. Firewall rules (protocol section 1, adopted verbatim)

- New-version production lanes read **only** new-version inputs; lane input
  manifests list allowed paths; audit lane logs for any old-file path.
- Old outputs enter **only** the evaluation harness, never a new-version prompt.
- Judges never see name/ISO/score/band/rank/comparisons/anchorRefs/researchedAt/URLs
  of **either** version (extends the tools/blind_fields.md never-show table to
  evaluation judges). sample.json (which contains scores/bands) is the
  evaluation-harness key only and must be kept out of judge packets.
- Key separation: random packet IDs; the packet-to-version/jurisdiction mapping
  key is hashed and committed **before** judging and revealed **after**.

### Decision D1 — anchor scale (DEFAULT assumption, NEEDS-USER-CONFIRMATION-AT-PROMOTION)

**Default assumption adopted for this draft:** the 15 frozen anchors
(`research/anchors.md`, marked FROZEN 2026-08-21; iso3: AFG, BRA, BRN, DEU,
ESP, GBR, ISL, JPN, MEX, MLT, NLD, RUS, SAU, THA, USA) are the project's shared
calibration instrument — methodology, not "old outputs". V2 rates the anchor
texts **fresh** (no V1 score values in V2 prompts); the frozen V1 anchor scores
are used only inside the evaluation harness as the comparison target
("all 15 within ±0.05 of frozen scores in the new version", section 7 below).
Without a shared anchor scale, old-vs-new score comparison is meaningless.

**NEEDS-USER-CONFIRMATION-AT-PROMOTION:** if the user intended V2 to derive a
fully independent scale, the section-7 thresholds must be re-based **before any
run** and this prereg amended and re-committed. Flagged per protocol Finding F1;
not blocking design or pre-registration now.

## 3. Sampling frame (frozen; from evaluation/sample.json)

Strata dimensions actually available in V1 data: **class x band x source-count
tertile**. Band from meta.json edges applied to score. Source-count tertiles are
rank-based balanced thirds computed at freeze time (countries: boundary values
[7, 9], sizes [78, 78, 77] over 233 records; admin1: boundary values [3, 3] —
degenerate values because the source-count distribution is skewed, so assignment
is by rank, keeping balanced thirds [1081, 1080, 1080] over 3,241 records).

**Region stratification NOT applied (limitation, adjustment ADJ-1):** no
region/continent/M49 field exists in countries.json, admin1.json or meta.json,
and no complete machine-readable iso3-to-region mapping exists in repo data
files (research/PROGRESS.md batch lists are partial processing checklists, not a
mapping). Per tasking, no mapping was invented from model knowledge; strata are
band x source-count tertile only, and the protocol's region dimension and its
min-1-per-region rule are not applied.

### 3.1 Countries — n=60 (quotas met exactly)

| Band | Quota | Selected | Deterministic includes in band |
|---|---|---|---|
| Severe Risk | 10 | 10 | RUS, SAU, AFG, EGY (4) |
| High Risk | 12 | 12 | USA, BRN (2) |
| Elevated Risk | 15 | 15 | GBR, MEX (2) |
| Reduced Risk | 18 | 18 | MLT, NLD, DEU, JPN, THA, BRA (6) |
| Low Risk | 5 (census) | 5 | ISL, ESP (2 of the 5) |

- Deterministic includes (16 unique, all present, counted toward band quotas):
  United States (worst reproducibility gap) + Egypt (EGY) + one record per
  frozen anchor country (anchors list machine-readable in research/anchors.md).
  Overlap documented (ADJ-2e): USA is both the United States include and a
  frozen anchor — counted once.
- Within band, remaining slots allocated proportionally across source-count
  tertiles (largest remainder, deterministic tie-break), then seeded random
  within each band x tertile cell from iso3-sorted candidate lists.
- Selected band x tertile counts: Severe T1/T2/T3 = 1/3/6; High = 4/4/4;
  Elevated = 5/4/6; Reduced = 5/4/9; Low (census) = 2/1/2.

### 3.2 ADM1 dossier — n=40 (records with dossier:true; quotas met exactly)

- **Parent coverage verified and adjusted (ADJ-4):** protocol section 2 says
  ">=1 from each of the 23 parents with ADM1 research". Actual data: dossier:true
  records span **58** distinct parent iso3 (not 23); research/admin1/*.md lists
  **24** parents; data/admin1_scores/*.jsonl lists **23** (USA missing).
  ">=1 per dossier parent" (58) is infeasible at n=40. **Adjustment:** guarantee
  >=1 from each of the 24 research-backed parents present in the dossier pool
  (the protocol's own parent definition; none missing from the pool), and
  distribute the remaining 16 slots proportionally to parent dossier counts
  across all 58 dossier parents (largest remainder, deterministic tie-break).
- Result: 24 distinct parents selected — RUS 3; BRA, CHL, COL, DEU, ESP, IDN,
  IND, KOR, MEX, NGA, PER, PHL, TUR, USA 2 each; ARG, AUS, CAN, FRA, GBR, ITA,
  MYS, POL, ZAF 1 each. Per band: Elevated 16, Reduced 11, High 6, Severe 5,
  Low 2. Within parent, records stratified by band x source-tertile (seeded).
- **Anomaly pair placement adjusted (ADJ-5):** Cairo Governorate and Alexandria
  Governorate have dossier=null in V1 (inherited pool), NOT dossier:true — see
  3.3. The dossier frame is unchanged by this pair.

### 3.3 ADM1 inherited — n=30 (dossier not true; score-consistency checks only)

- **Deterministic includes present: Cairo Governorate + Alexandria Governorate
  (known anomaly pair) — yes, both included** (adjustment ADJ-5: tasking placed
  the pair under the dossier frame, but both records are dossier=null in V1, so
  they cannot enter the dossier frame without breaking its definition; they are
  deterministic includes of this inherited frame instead — documented, not
  silently moved).
- Remaining 28 slots: parent x band stratified — proportional allocation across
  parents (largest remainder), then across bands within parent, seeded random
  within each parent x band cell from id-sorted lists.
- Result: EGY 3 (the anomaly pair + 1 further EGY record won proportionally),
  plus 1 record each from 27 other parents (AFG, BGR, BHS, CHE, CHN, COD, DOM,
  DZA, ECU, IRN, JPN, KEN, KHM, LVA, MDA, MLT, MNE, ROU, SRB, SYC, THA, TUN,
  TUR, TZA, UKR, VEN, VNM). Per band: Severe 6, Elevated 11, Reduced 8, High 5.
- Frame-definition note (ADJ-0b): V1 'dossier' is true for 598 records and null
  (never false) for 2,643; inherited = "dossier not true" per tasking. Crosstab
  with the separate 'inherited' flag: (null,null) 1818, (null,true) 825,
  (true,null) 595, (true,true) 3.

### 3.4 Link frame (enumeration + counts only; NO judging)

- Sampled countries: 555 source URLs in total; **293 enumerated** after the
  seeded cap of 5 URLs per record (full seeded lists in link_frame.json).
- Sampled dossier ADM1 records: 141 source URLs; **120 enumerated** (cap 5).
- Rejected/flagged pools (counts only): data/source_relevance_flagged.json —
  244 instances, 181 unique URLs, 168 flagged_urls entries; research/
  pending-sources.json — 2 entries; research/rerun_queue.json — 31 entities.
- Protocol section 2 targets (<=300 country links, +60 flagged/rejected, +40
  dossier-region links, each judged by 2 independent judges) are noted for the
  judging phase; this frame freezes only the enumeration and counts.

## 4. Documented adjustments (full text in sample.json "adjustments")

- ADJ-0b dossier-field-semantics (null-not-false; crosstab recorded).
- ADJ-1 region-stratification-unavailable (no region field / no repo mapping;
  band x source-tertile only).
- ADJ-2e deterministic-include-overlap (USA counted once).
- ADJ-4 dossier-parent-coverage (23 -> 58 dossier parents / 24 research-backed;
  guarantee + proportional remainder).
- ADJ-5 anomaly-pair-frame-placement (Cairo/Alexandria moved to inherited frame).
No quota number was silently changed; every deviation from the protocol text is
listed above with its reason.

## 5. Pre-registered metrics and thresholds (protocol section 7, adopted verbatim)

Committed before seeing any results:

- **Scores:** median |Delta| <= 0.05; p90 <= 0.10; unexplained max <= 0.15;
  band migration <= 10% with **0** unexplained migrations >= 2 bands; Spearman
  rho >= 0.90 (countries), >= 0.85 (ADM1 dossier — looser because the old ADM1
  baseline came from a retired unvalidated lane, manifest divisionCalibration).
- **Anchors:** all 15 within +/-0.05 of frozen scores in the new version; anchor
  pairwise consistency >= 80%.
- **Blinding:** 0 deterministic banned hits; LLM-identifiable <= 2%; fact
  retention >= 95%; length-ratio compliance >= 90%; version-ID accuracy
  n.s. > 0.5 (one-sided binomial alpha=0.05; with n=120, fail at >= 72 correct).
- **Links/claims:** false-inclusion <= 5%; false-exclusion <= 5%; claim fidelity
  >= 95%; hallucination <= 2%.
- **Coverage:** >= 95% of dossiers address all 11 axes; median new/old
  source-count ratio >= 0.8 per stratum or justified; old-claim omission <= 5%.
- **Pairwise:** old-arm vs new-arm per-jurisdiction win-rate Spearman >= 0.85;
  tie-rate difference <= 5pp; exact-band inter-model agreement >= 70%.
- **Reproducibility:** 0 records outside 0.02 tolerance in log-derived audit
  (note: the *current* V1 edition fails this — protocol Finding F3); seeded
  re-run match >= 95% within 0.005.
- **Cost:** within the section-10 envelope; per-record cost <= 2x old-run
  per-record cost where old logs permit estimation.

Deviations are "explained" only if traceable to a verified evidence delta
(source added/removed, claim corrected against fetched source text); metrics are
computed on **unexplained** deviations. Text similarity is never a pass
criterion. Inter-judge: >= 2 judges/item (3 for pairwise); disagreement -> third
judge; persistent spread (band-level score spread > 0.15) -> adjudication panel.

## 6. Stop rules SR1-SR8 — framed as V2-promotion gates (C1 resolution)

**C1 resolution adopted for this draft:** each stop rule blocks **promotion of
the new version (V2)**; it does not block deployment of completed old (V1) work,
which is already live. Point fixes are allowed only for isolated defects (< 2%
of sample, single record, no systemic pattern), each logged. If a stop rule
would require amending README/AGENTS ground truth or altering product scope,
that goes to the user (AGENTS.md). **This framing itself is flagged for parent
review at commit time** (protocol Finding F2).

- **SR1** Blinding leakage (banned hits in > 1% of fields, version-ID test
  significant, or LLM-identifiable > 5%) -> redesign blinding lane
  (tools/blind_fields.md process). *Gate: V2 promotion blocked.*
- **SR2** >= 3 of 15 anchors outside +/-0.05 or anchor consistency < 80% ->
  redesign rating instrument/scale calibration (research/anchors.md + pairwise
  prompt). *Gate: V2 promotion blocked.*
- **SR3** Unexplained band migration > 15% or rho < 0.80 -> redesign
  scoring/settlement system. *Gate: V2 promotion blocked.*
- **SR4** Any record outside 0.02 in the reproducibility audit -> redesign
  logging/provenance (verify_from_logs.py pipeline). *Gate: V2 promotion
  blocked.*
- **SR5** Hallucination > 5% or false-inclusion > 10% -> redesign research/
  link-lane prompts and gates (tools/LANE_SPECS.md). *Gate: V2 promotion
  blocked.*
- **SR6** < 90% dossiers with full A-K coverage -> redesign research prompt
  (research/ADM1_RESEARCH_PROMPT.md, taxonomy scan). *Gate: V2 promotion
  blocked.*
- **SR7** Cost > 2x envelope -> redesign lane architecture (batching/model
  mix), never silent lane truncation. *Gate: V2 promotion blocked.*
- **SR8** Any P0 integrity defect (name-keyed sync, missing parent layer —
  PIPELINE_INVARIANTS sections 1-3) -> halt and redesign sync/injection
  tooling. *Gate: V2 promotion blocked; halt immediately.*

Systemic pattern (same defect class in > 5% of sample) -> stop rule, never point
fixes. Escalate to the user only for ground-truth amendments or
product-altering decisions; otherwise the orchestrator decides and documents.

## 7. Cost envelope — FILLED 2026-12-30 (parent amendment; see Addendum D)

Approved caps (hard stops, Decimal-accounted; unknown charge = stop):

- Smoke/probe lane (transport verification, any model): max $5.00 cumulative.
- Rerate wave (rerate_v2.py --max-usd, per invocation): pilot fixture frame
  (112 pairings) cap $2.00; scale-wave invocations sized per wave manifest
  (formula below) with cumulative rerate spend cap $150.
- Research waves (pi-subagent dispatch on mistral-vibe credits): no OpenRouter
  spend; per-wave logging of model/turns/tokens required in the wave report.
- Evaluation harness judging (~4,500-5,500 calls): cap $60 on OpenRouter
  fallback; mistral-vibe lanes charged against credits, logged, no cash cap
  beyond the $300/mo credit budget.
- Per-call sanity bound: any single call reporting > $0.50 cost is flagged as
  anomalous and stops its wave for parent review (historical max observed
  $0.0192; historical mean $0.0041-$0.0061 across 16 rerate aggregates,
  n=1239-8046 each; worst single-wave total $37.02 at n=8046).

Wave sizing formula: expected calls x $0.006 (conservative mean) x 3 headroom,
rounded up to the next whole dollar, never below $2. Example: 112 pairings ->
$2.02 -> cap $3.00 recommended; whole-frame 60-country+70-ADM1 rerate at
~4,000-8,000 calls -> $72-$144 expected, inside the $150 cumulative cap.

Historical basis (from protocol section 10 ranges, now measured): the ranges
above replace the placeholder ranges as the operative envelope. The placeholder
text is retained below for provenance.


From protocol section 10 (ranges from data, not precise costs):

- Evaluation harness (~4,500-5,500 cheap calls on the samples above; input
  ~10-30M tokens, output ~2.5-15M): order **$1-15** on mistral-vibe flash-class,
  up to **~$10-40** on OpenRouter fallback with long outputs.
- New from-scratch V2 production run (dominant cost): >= 4k link-review calls +
  research/summary/blinding over ~831 records + ~13k pairs x >= 3 models ->
  order **tens to low-hundreds of dollars** on cheap endpoints.
- Per-call config of record: rater temp 0.3, maxOut 4k-9k (esc. 24k), reasoning
  3k (measurement_manifest.json); fixed model set across all comparison arms
  (A/B anchor battery mandatory — protocol Finding F4/C2).

_(Superseded 2026-12-30 by the filled envelope above and Addendum D; retained
ranges above are provenance only. No paid lane may start outside the filled caps.)_

## 8. Artifact layout

Now (this workspace, pre-judging):
- evaluation/make_sample.py — deterministic frame builder (stdlib only)
- evaluation/sample.json — frame key: seed, input md5s, strata cutpoints,
  selections (countries / adm1_dossier / adm1_inherited), link_frame_counts,
  adjustments. Contains V1 scores/bands — evaluation harness only, never in
  judge packets.
- evaluation/link_frame.json — seeded enumerated link lists + pool counts.
- evaluation/preregistration-draft.md — this document (DRAFT).

At commit (parent, into the V2 worktree, per protocol sections 0 and 9):
- research/experiments/<run-id>/preregistration.md (this document, reviewed) +
  recorded commit hash
- sampling frame + seed + stratum assignments (sample.json), judge packets,
  raw judge outputs (.jsonl), mapping key (hashed, committed before judging,
  revealed after), adjudication log, metrics script + output, stop-rule
  evaluation record, per-lane model/temp/seed/prompt-hash manifest
- V1 preservation: git tag pre-recreate-baseline-<date> + immutable snapshots
  under data/backups/recreate-baseline-<date>/ (countries.json, admin1.json,
  meta.json, source_registry.json, measurement_manifest.json, blind
  inputs/outputs, pairwise .jsonl logs, research/ dossiers)
- Repo root stays clean (README user note); nothing new at root.

## 9. Commitments before judging

1. This prereg (with D1 confirmation and the cost envelope filled) is committed
   and its hash recorded BEFORE any judge packet is built or any model call runs.
2. The mapping key hash is committed before judging; revealed after.
3. All thresholds in section 5 and stop rules in section 6 are frozen at commit;
   changes require a new dated prereg amendment, never silent edits.
4. Old outputs are used only inside the evaluation harness, never as V2 prompts
   or rating inputs (firewall, section 2).


## Addendum A — V2 source format (user decision, 2026-12-30)

Every V2 scored record uses the detailed source format: `sources[]` items are
dicts `{url, summary}` with non-empty summaries, plus a parallel
`blindSourceSummaries` list 1:1. Bare strings/mixed shapes are forbidden in V2
output and fail validation at promotion. V1 bare links are legacy INPUT,
converted on ingestion only via the documented migration rule (existing dict
elsewhere → research-manifest claim → excerpt-derived summary marked
`derived_from_excerpt` → UNVERIFIABLE quarantine). No summary text is ever
invented. Schema: `format-v2/SCHEMA-V2.md` (mission dir); census: ADM1
10,042 entries → 2,368 already-dict, 7,672 convertible, 2 quarantined.

## Addendum B — Pilot-derived research requirements (from reports/08)

Scale-up V2 research must satisfy, per jurisdiction, before judging:
1. Inventory targets: minimum operative-source count (set per stratum in the
   runbook) with source-type diversity — at least one official/primary source
   (government, court, legislature, official advisory) where one exists, plus
   independent/NGO reporting; secondary compilations alone are insufficient.
2. Mandatory entry/border checklist item (document-marker handling, visa/
   screening practice) evidenced or explicitly searched-and-absent.
3. Absence claims require recorded search evidence; substrate silence is
   never presented as a finding. (Pilot false negatives: Tokyo ordinance,
   Cairo arrests — V1 side; USA/Riyadh/Sao Paulo — pilot side.)
4. Contradiction disclosure with a materiality filter (operative conflicts
   only; bills vs bans and empty filtered sets are not contradictions).
5. Glance-row completeness, currency labelling, hollow-fetch honesty per
   validate_v2 gates (already proven at pilot scale).

## Addendum C — Panel (verified transport)

Rating/comparison judges: >=3 families — deepseek-v4.1-flash-1214 (high),
meta/muse-ember-1.1 (high), mistral-5-flash (high, mistral-vibe). The
`mistral/` endpoint path returned garbled replies in probe P06 and is excluded.
Bulk workhorse: mistral-5-flash on mistral-vibe credits (low→high tiers).
Costs/tokens must be logged per wave; unknown-cost honesty required.

## Addendum E — Pilot staged-frame rules (2026-12-30, frame assembly)

Fixes, before any paid rerate judging, the three frame-assembly blockers
quantified in report 147 (assembler: `stage_v2.py`, $0, fail-closed;
provenance written beside the staged files):

1. **Seed scores.** Each staged record's `iterativeScore` is copied from
   the V1 record for the same jurisdiction (`iterativeScore`, else `score`,
   else fail closed), keyed by iso3 / rec_id. Seeds are used ONLY for
   focal partner selection and the iterative update start; they never
   enter any prompt (renderers exclude scores; `assert_user_text_clean`
   flags score-shaped text). *Sensitivity correction:* the founding
   design documents disagreed (report 14 §9 prescribed a uniform 0.5
   neutral seed; the runner spec required seeded records). A uniform 0.5
   seed was measured to degenerate partner selection to alphabetical
   tie-break (every country focal pairs with the alphabetically-first
   countries; 140 of 458 pairings dropped by the combined gate) and would
   leave 26.2% residual seed weight (0.8^6) after 6 updates. Using
   documented V1 seeds preserves partner spread; V1-seed dependence is
   bounded to partner choice + prior and is disclosed here so any
   equivalence claim can be discounted accordingly. (The scale-up
   low-inventory comparison is unaffected: it compares V1 vs V2 packets
   blind, it does not rerate from these seeds.)
2. **Pilot scope.** The initial rerate pilot covers the 60 staged
   countries + the 31 ADM1 whose parent country is staged (17 dossier +
   14 estimated parent-anchor focals; 458 pairings at repeats=2). The
   remaining 39 ADM1 (30 unstaged parents) are explicitly deferred —
   no parent scaffolding is staged from V1 prose, and no ADM1 dossier
   is silently dropped: they remain in the frame as `blocked` with
   reason recorded. Scale-up stages parents only from fresh V2 research.
3. **`estimated` flag** for ADM1 comes from the task kind
   (`adm1-inherited` => estimated/parent-anchor; `adm1-dossier` =>
   dossier focal), not from the V1 flag. This matches how the records
   were actually researched in the fresh lanes.
4. **Blind optional fields.** Country records OMIT `blindTangential` /
   `blindLocalsOnly` / `blindOutOfScope` (renderer-supported absence was
   proven: verbatim dossier sections are unblinded working text — 54/60
   leak the own name — and the country renderer does not neutralize).
   ADM1 records populate them from the dossier sections, stored
   harness-neutralized — i.e. exactly what the ADM1 renderer emits
   (the renderer applies the same transform; neutralize is idempotent
   on its own output, verified 0 residual leaks). No gate is weakened:
   verbatim section text that the country path cannot carry is excluded
   at the field level, never regex-laundered into prompts.
5. **Cross-dossier generic mentions.** In country `blindSummary` /
   `blindSourceSummaries`, plain identity terms of OTHER staged
   countries (e.g. "North American…", a Schengen list naming Iceland)
   are replaced with "a neighbouring jurisdiction" (the V1
   `blind_rewrite.py` placeholder standard). Own-country terms are
   never touched by this rule. Rationale: the combined-gate collision
   is a *third-party* mention tripping another record's term set; the
   fix is at assembly, the gate itself is unchanged. Measured effect:
   8 records genericized; combined dry-run goes from 436/458 scheduled
   (ASM+ISL excluded) to 458/458, predicted exit 0.

No paid calls are authorized by this amendment; the paid rerate pilot
still requires explicit authorization and Addendum D caps.

## Addendum F — Full-frame scope extension (2026-12-31, report 179)

Extends Addendum E.2 (pilot scope) to the full staged frame, using only
fresh V2 research for the additional parents — no V1 prose is staged as
parent scaffolding (firewall unchanged):

1. **Scope.** The 30 previously unstaged parent countries were researched
   from scratch (waves 45-52, reports 149-178; each lane parent-verified
   10/10 gates). The extended frame carries 160 records (90 countries +
   70 ADM1); all 39 ADM1 deferred under Addendum E.2 now render with
   their fresh parents staged (report-147 gate semantics replicated;
   31 previously-ok ADM1 recomputed and verified identical before carry).
2. **Staging.** The committed `stage_v2.py` assembler was run unmodified
   (a scratch copy differing only in its `BASE` constant, diff-verified)
   against an extended manifest+frame: 90 countries + 70 ADM1 (40 dossier
   + 30 estimated), 0 errors. Seeds, `estimated`, blind-field and
   genericization rules are exactly Addendum E.1/E.3/E.4/E.5; under the
   90-country term union, 3 of the 60 pilot countries (BEL, CPV, MOZ)
   gained further genericizations (115 placeholder insertions total vs
   the pilot's 51).
3. **Readiness.** `focal_v2.py` (run-date 20261231, seed 20261230,
   repeats=2) emits 748 pairings over 160 focals; `rerate_v2.py
   --dry-run` on the staged set is clean (748/748 scheduled, excluded={},
   predicted_uncovered=[], predicted_exit_code=0).
4. **One documented lane patch.** Assembling the full set surfaced a
   fail-closed stage-gate hit in one ADM1 lane dossier
   (adm1 19177384B38635755405886): the harness leak pattern
   `scores? ... \d+\.\d+` matches the phrase "score driver" within 40
   chars of the statute number "Ley 26.618". The dossier prose was
   reworded "score driver(s)" -> "assessment driver(s)" (no evidence
   changed; the renderer already rewrites "national score" -> "national
   assessment"); the lane checker was re-run independently afterwards
   (10/10 PASS, rc=0). No gate was weakened.
5. **Cost decision still open.** 748 calls at the pre-registered
   ~$0.006/call ≈ $4.49 exceeds the Addendum D per-invocation band
   ($2 + $3 headroom). This amendment does NOT raise any cap and does
   NOT authorize paid calls: before any paid run on the full frame, the
   invocation scope (focal subset) or the cap must be explicitly decided
   and recorded. `OPENROUTER_KEY` provisioning (env-only) is likewise
   still required.

## Addendum G — Paid rerate authorization + lane-id correction (2026-12-31)

Records the user's explicit spend authorization (2026-12-31) and a
lane-pin correction measured before any wave call:

1. **Authorization.** The bounded paid rerate pilot on the Addendum F
   full frame (90 countries + 70 ADM1, 748 pairings) is authorized with
   an invocation cap of **$5.00** (`--max-usd 5.00`: the Addendum D
   $2 + $3 headroom band). The runner checks the cap before each call
   (pre-call check; spend can exceed by at most one call) and every
   call's charge is validated ($0 < cost <= $1.00 plausible bound);
   unknown/implausible charges stop the wave immediately with nothing
   booked. Expected total at the pre-registered ~$0.006/call is
   ~$4.49. No carry-over to other waves is authorized by this addendum.
2. **Lane.** Single lane `deepseek-v4.1-flash-1214-high`. Paid probes
   (2026-12-31, ~$0.0001 total) proved the registry's
   `deepseek-compactor/...` model string is NOT a valid raw
   openrouter.ai id (HTTP 400), while `deepseek/deepseek-v4.1-flash-1214`
   at effort=high works (connectivity + full-format rating probes). The
   lane pin is corrected to the raw id (same underlying model; the
   pi-subagent dispatch string is unchanged). No silent substitution:
   the mistral-vibe lanes remain MCP-bridge-only and the excluded
   mistral/ lane stays excluded.
3. **Credential.** `OPENROUTER_KEY` env only, extracted by the user-
   provided pipeline directly into the runner's environment; the key
   value never enters any transcript, file, or log. Missing credential
   fails closed before any network I/O.
4. **No retries.** Each pairing gets exactly one attempt; failures are
   recorded honestly (transport_failure / rejected / stopped_*) and
   leave the focal uncovered rather than being retried or patched.

## Addendum D — Cost caps filled (2026-12-30)

Section 7 placeholder filled with approved caps (see section 7 above): smoke
$5 cumulative; rerate pilot $2/invocation with $3 recommended headroom, scale
waves formula-sized under a $150 cumulative rerate cap; OpenRouter evaluation
fallback cap $60; per-call anomaly stop > $0.50. Basis: 16 archived rerate
aggregates (means $0.0041-$0.0061/call, max $0.0192, worst wave $37.02 at
n=8046). No paid lane may exceed these caps; exceeding a cap triggers SR7
review (redesign lane architecture), never silent truncation. This amendment
is dated and committed before any scale judging, per section 9 commitment 3.

## Addendum H — From-scratch rater, rater_v3 (2027-01-01, written before its full run)

Supersedes Addendum C (panel), Addendum G items 2 and 4 (lanes, no retries) and every earlier
use of V1 `iterativeScore` as a seed or partner basis. Proof runs on 10
regions preceded this addendum; no full-frame rater_v3 score existed.

1. **Frame.** All 160 staged regions (90 countries, 70 ADM1); target 160/160.
2. **No V1 influence.** Staged records are cut to a blind-field whitelist on
   load. Stage-1 starting values and stage-2 partners come only from fresh
   ratings against `anchors/synthetic_anchors_v2.md`.
3. **Models.** `mistral-vibe/mistral-5-nano:high` (via pi),
   `deepseek/deepseek-v4.1-flash-1214:floor` and `meta/muse-ember-1.1`
   (OpenRouter, strict JSON schema, reasoning effort high).
4. **Stage 1.** Each region alone: nano 3 replicates, deepseek 2, muse 2.
   The rubric and five-point directive are those of `single_rate_v4`; the
   reply is compact JSON (factor statuses, three anchor comparisons, short
   reason, rating).
5. **Stage 2.** Partners from stage-1 means across models, `focal_v2` rules
   (3 nearest countries; ADM1: parent + 2 nearest siblings; estimated ADM1:
   parent anchor), seed 20261230, 2 repeats with A/B slots swapped.
6. **Aggregation.** Per model: start at its stage-1 mean, apply the focal
   region's pair ratings in schedule order with alpha 0.20 (updates 1–20),
   0.08 (21–25), 0.05 after. Score = unweighted mean of the model estimates.
7. **Failures.** Retry only transport or format failure, at most 3 attempts,
   every attempt logged. No retry for a score value; no reply repair.
8. **Input rules** (`rater_v3_sanitize.py`; research files unedited): a
   stated V1 band/score value fails the build; process notes about scores,
   bands and V1 are omitted and listed in `input-rules.json`; a surviving
   V1/contract-band mention fails the build; accented spellings of the
   region's own names are neutralised.
9. **Reporting.** Failures, cost, time, between-model disagreement, regions
   with model spread > 0.15. Comparison with V1 numbers only after the run is
   final, as a diagnostic; no rerun or re-tuning follows from it.
10. **Cash.** OpenRouter cap $6 for the full run (task limit $10).
