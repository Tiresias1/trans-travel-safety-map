# Symptomatic repair wave report (2026-11-27)

## Phase A — Wales dossier repairs (done by repair worker)
Four repairs from wales-thin-dossier-audit.md applied (de-inflated Action Plan,
consultation-stage guidance correctly marked, unenacted ban removed) plus added
missing restrictive operative facts. Re-blinded. Wales score untouched in this phase.
Backup: runs/repair-wave-20261127/pre-phaseA-admin1.json.

## Phase B — contamination gap reruns (done)
All 6 transport-gap groups judged OK (CHL MYS IDN MEX NGA USA); appended to
analysis/contamination_audit.json. CHL: confirmed Region Metropolitana Santiago
incident case + questionable Los Lagos case.

## Phase C — confirmed-contamination moves (done)
87 confirmed facts moved from parent country records to sibling division evidence
(manifest: research/contamination-repair-manifest.json), re-blinded
(runs/repair-wave-20261127/). Scores/bands untouched in this phase. Repaired
groups re-judged (runs/repair-wave-20261127/phaseC_rerun.json, phaseC_rerun2.py);
questionable items flagged separately (see analysis/contamination_audit.json appendices),
not moved.

## Phase D — UK re-rate post repair (done, report-only at the time)
36 calls, 34 OK, $0.216. Parent GBR 0.438 fixed reference (never updated).
Finals: England 0.433, NI 0.459, Scotland 0.490, Wales 0.507. Draw means:
Wales 0.510 / NI 0.490 / Scotland 0.481 / England 0.439. Scotland-England gap
+0.057; England returns to the parent level after its dossier reverted from the
round-3 concentrated form; Wales remains highest even after repair — now with
a de-inflated dossier, so the residual is at least partly genuine protective
delivery + residual thin-data premium (see Wales audit).

## Worker status
The phase A-D worker timed out after completing all phases; the aggregate analysis
(analysis/uk_rerate_post_repair.json) and this report were deduplicated by the
coordinator from the worker's raw artifacts. Under the standing user instruction
(deploy everything; no approval required) the coordinator synced the Phase-D
finals and deployed this report + data diffs.

## CORRECTION (2026-11-28) — the rerate was NOT complete at first report
The first run reported "1316/1316" but 560 calls had failed with OpenRouter
budget-limit 403s (daily $35 cap exhausted; last OK at call ~755). 106 of 246
units had zero OK updates and their synced scores were previous finals
re-stamped. The user spotted the 403 log lines; this coordinator verified:
633 OK / 560 transport_failure / 123 rejected.
Remedy: removed the 560 transport_failure iterations from pair-history,
re-ran with the reset budget. Final complete run (rerate2.log): 1292 calls,
1081 OK (83.6%), 211 rejected (leak-gate skips + schema), 0 transport
failures, $6.60 total. 8 units remain at 0 updates (leak-excluded dossiers,
incl. DEU/AUT/KAZ/ERI genuine blind-mirror leaks); their previous finals
were kept and are listed in the manifest. Finals re-synced from this run.

## SECOND RERATE CORRECTION (2026-11-29) — post-England-fix rerate was budget-truncated at first pass
The 1,240-call rerate hit the daily $35 budget at iteration 993 (248 transport
failures). Removed failed iterations from pair-history and re-ran on the reset
budget: final complete run = 1240 calls, 1031 OK (83.1%), 208 rejected (schema),
1 transport_failure, $6.30. Finals synced only for units with >=1 OK update
(update_counts>0); 0-update units kept their previous finals unstamped.
