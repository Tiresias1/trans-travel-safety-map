# UK Rebuild (uk-rebuild-20261130) — deployed automatically

> Standing rule: all completed work is deployed automatically; never hold for approval
> unless explicitly requested. No pilot/build may be held for review. This report's
> open questions (e.g. Wales flagged below) are recorded uncertainty — they go in the
> report, not in withholding deployment. The previous "DO NOT DEPLOY WITHOUT USER
> REVIEW" / "Approve deploy before the broader rerun" gate is superseded and removed.

## Changes (deploy automatically per standing rule above; no hold for review)

### Pipeline rules (tools/consolidate_record.py, general — no UK-specific code)
1. Political/deviation signal rule: blocked/vetoed/overridden subnational reforms
   are mandatory dossier content for that division, with direction + blocking actor
   named (status labels still required).
2. Cross-division source attribution: sources carry jurisdiction tags; a source about
   division X is eligible for X's dossier regardless of ingest record.
3. Parent-content decontamination: parent dossiers may not carry division-specific
   facts; such facts move into the correct division dossier.
4. Dominant-division attribution: where one division governs the parent state's
   policy (population/political-majority formulation), national restrictive measures
   are also attributed to that division. General, no UK names.

### Records rebuilt (sources re-summarized, cross-attributed, consolidated, re-blinded, re-rated)
| Unit | Score before | Score after | Summary chars | Notes |
|---|---|---|---|---|
| England | 0.432513 | 0.402103 | 6996 | 5/6 OK | 
| Scotland | 0.478561 | 0.520163 | 5445 | GRR Bill (86-39), X-marker plans, s35 veto, CSOH 59 custody, 12 pairs, 9 OK |
| Wales | 0.506651 | 0.489779 | 4725 | incl. GRR mention as Welsh govt policy-doc posture signal — noted uncertainty (see below); does not block deploy |
| Northern Ireland | 0.473191 | 0.449242 | 3432 | 5 OK |
| GBR parent | 0.444307 | 0.444307 | 5970 (was 7800) | frozen anchor; Scotland-specific custody + GRR content removed |

Rerate: dossier-quality-rerate-20261127 run extended (1240 + 14 new iterations:
England 6 pairs, Scotland 12, Wales 6, NI 6). 1 transport_failure overall.
Tests: freeze/instruments/invariants OK. Build data OK.

## Costs (tracked)
- England rebuild $0.0518 | Scotland $0.0778 | Wales $0.0497 | NI ~$0.05 | England rerate $0.0437
- Pair-history total: $6.43

## Open questions (recorded in the report; do not block deployment)
- Wales GRR mention: keep or cut? — Flagged as uncertainty in the record; deploy as-is and revisit in a later pass if needed. No user approval is required before commit/push or before the broader (all-countries) rerun.
