#!/usr/bin/env python3
"""Full-consolidation lane: regenerate a record's summary from ALL its sources.

The old 1-3 <p> / 2800-char caps forced summarizers to *select* rather than
*consolidate* (the USA dossier had 17 sources, each with distinct substantive
claims, but the summary carried only ~4). With the caps raised to the shared
ceiling (MAX_SUMMARY_CHARS = 16000 chars / 12 <p>, the same validation
build_data and apply_rework run), this lane feeds the FULL claim inventory
per source and instructs the model
to include every sourced substantive claim, in report voice (STYLE_RULES),
with the four-field split + blind mirror.

Usage: python3 tools/consolidate_record.py --who country:USA [--who ISO/Region]
       env OPENROUTER_KEY or /tmp/.openrouter_key.
Writes data/consolidate_out/<sanitized>.json for review; apply with
tools/apply_rework.py-style merge (see --apply).
"""
from __future__ import annotations
import argparse, datetime as _dt, html, json, os, re, sys, time, urllib.request
from pathlib import Path
from build_data import MAX_SUMMARY_CHARS  # shared summary ceiling: never let
# this lane's validation gate drift from tools/build_data.py and
# tools/apply_rework.py (all three check the same limit)

ROOT = Path(__file__).resolve().parent.parent
KEY = (__import__("os").environ.get("OPENROUTER_KEY")
       or Path("/tmp/.openrouter_key").read_text().strip())
API = "https://openrouter.ai/api/v1/chat/completions"
# Bulk-work lane model. Muse Spark is not used at all. MiMo V2.6 Flash is the
# lane model: it is non-reasoning (0 reasoning tokens) and returns content on the
# long dossiers that made DeepSeek emit nothing at finish_reason=length.
# Override with LANE_MODEL / LANE_FALLBACK_MODEL.
MODEL = os.environ.get("LANE_MODEL", "xiaomi/mimo-v2.6-flash")
FALLBACK_MODEL = os.environ.get("LANE_FALLBACK_MODEL", "")
_guardrail_fallback_logged = False

STYLE = (ROOT / "tools" / "STYLE_RULES.md").read_text(encoding="utf-8")

SYSTEM = f"""You are the dossier writer for a trans-visitor travel-safety map. You
rewrite one jurisdiction's dossier from its LIVE source inventory.

{STYLE}

RULES FOR THIS PASS (consolidation, not compression):
1. Include EVERY substantively distinct claim from the source inventory below.
   One <p> per claim or tightly-linked claim cluster, within the 12-paragraph
   builder cap: cluster tightly-linked claims until every source cluster is
   represented. There is NO length target beyond completeness: if the
   inventory has 10 distinct visitor-relevant findings, the summary carries 10.

2. RELEVANCE GATE — the test is: would this fact change what a trans visitor
   expects to face (law, enforcement, documents, entry, screening, care access,
   facilities, violence risk, partner recognition, protection machinery)?
   IN: criminalisation and its penalties; document/marker rules; entry and visa
   rules; screening that risks outing; bathroom/facilities law; care bans;
   hate-crime protection and its enforcement; marriage/partner recognition;
   trans-specific violence with dates and outcomes; official hostility or
   protection.
   OUT: generic travel logistics that apply in every country (carry-on liquid
   limits, prohibited items, airline procedure, general crime/city safety);
   general LGB history with no trans bearing unless it evidences the legal
   regime; a publication's own editorial framing.
   POSTURE SIGNALS ARE IN (2026-11-27): drafts, consultations, stated
   positions, enacted-but-unenforced provisions, and failed attempts evidence
   the authorities' posture toward trans people. They are not operative law —
   state their status in the same sentence (draft / consultation / proposed /
   unenacted / in force) and present them as posture evidence, never as law.
   A consultation move that would let learners choose toilets is posture
   evidence about the state's stance; excluding it as "not traveler-facing"
   is wrong.
   THE DRESSING TEST (applies to every IN class): a claim is OUT if the treatment it
   describes is identical for every traveller and merely NAMES a trans-associated item
   to sound relevant — "prosthetics including breast forms are allowed after screening"
   is a rule for everyone who wears prosthetics, at every airport, and describes no
   differential treatment of trans people. A screening/procedure claim is IN only when
   the source documents treatment DIFFERENTIAL to trans or gender-nonconforming
   travellers specifically: pat-downs or secondary screening triggered by binders,
   packers, breast forms or gender presentation; document-marker flagging; targeted
   anatomy inspection; outing risk in the process. "A guide for trans travellers
   advises packing strategies" is advice-column content — OUT.
   A deferral, exclusion or eligibility criterion that applies differently
   by sexual orientation, gender identity or gender-related history (e.g. a
   blood-donor deferral for men who have sex with men) IS differential
   treatment and IN — never exclude it as generic screening.
   If a source's only usable content is OUT-material, drop it silently.
   THE BACKGROUND RATE TEST (violence claims):
   STATISTICS INTERPRETATION (2026-11-27): a figure without its interpretation
   context (definition, enforcement intensity, denominators, background rate)
   carries no information. State what the figure shows and what it does not
   show in the same paragraph, or drop the figure. Never let third-party
   statistics (charges/cases by city, counts by category) occupy a large
   share of the dossier without interpretation: enforcement visibility (more
   charges) and victimisation risk are opposite readings of the same
   numbers, so bare figures do not sign the effect. A dossier is a risk
   picture, not a statistical annex. a trans-specific killing or violence
   rate carries NO information unless it is clearly ABOVE the jurisdiction's general
   homicide rate. A trans rate at or below the general rate is indistinguishable from
   background violence and is NOT trans-specific risk; a figure the source itself
   calls an undercount floor makes the true value unknowable, so its magnitude says
   nothing either way. OMIT such figures entirely from the summary — do not carry the
   number, do not "contextualise" it, do not mention that an unknowable rate exists.
   An omitted figure is the correct output: it tells a traveller nothing and reads as
   false precision. Include a trans violence figure ONLY where the dossier shows it
   materially above background with documented, patterned, state-tolerated targeting
   — and then state the background rate alongside it so the comparison is explicit.
   Raw counts without denominators likewise carry no magnitude and should not be
   ranked ("the most killings of any state" is population, not risk).
   RECENCY: every incident and statistic keeps its date in the sentence. Where the most
   recent documented instance of a harm is many years old, say exactly that and nothing
   more: "the most recent documented case in this record is from 2009; no later instance
   is documented." Do NOT label it "historical", "a thing of the past", "no longer
   occurs", or imply the situation has ended — an undocumented present is not a safe
   present. Equally, do not present an old incident as the current climate. Never write
   undated prevalence words ("common", "widespread", "frequent", "often", "regularly",
   "routinely", "typically", "in many cases") without a figure and a period — if the inventory has none, describe the specific documented events instead.
   SURVEY FIGURES: state the population surveyed (trans people vs LGBT broadly),
   the category measured, and the period covered, in the same sentence. A figure
   that is LGBT-wide, broadly categorised ("human-rights abuse"), or whose window
   closed years ago is NOT current trans prevalence — either date-stamp it with
   explicit years (e.g. "in a 2015 survey" / "recorded in 2015") or leave it out.
   Never write the words "historical"/"historically" in any visible field in
   proximity to a harm noun (violence, persecution, discrimination, penalties,
   bans, abuse, harassment): these are hard validator rejections. When a source
   phrase uses such language (e.g. "historical discrimination"), rephrase it as
   a dated, sourced statement ("discrimination recorded in <period> by <source>";
   "a <year> report describes...") preserving the fact without the word. Never
   present a superseded legal
   snapshot ("as of <year> no penalty for X") as the present rule: if a later
   claim shows the law changed, present the current law and state the snapshot's
   years explicitly.
   CHRONOLOGY GROUNDING (CASCADE-8, applies to EVERY field, visible AND blind):
   - Every date and year must be the date THAT SOURCE states for that event.
     If no source states a date for a claim, state the claim without a date, or
     date it only as precisely as the source does: a source giving "in 2023"
     never becomes "25 November 2024" here. Never add day or month precision
     the source lacks.
   - A source summary's leading parenthetical dateline — e.g. "NewsHour report
     (29 August 2023): ...", "MaltaToday (15 April 2014): ...", "(DC 9 Dec
     2014 ...)" — is the PUBLICATION DATE of the report, never the date of the
     event it reports. Never turn a publication date into an event date; if the
     source's only date is its report date, the event is dated no more precisely
     than the source's own event wording allows.
   - Relative dates may be resolved only with an explicit anchor in the SAME
     source and with correct arithmetic ("announced on March 21 that he signed
     the previous day" -> 20 March). Never compute a day the source does not
     state or license.
   - ORDERING AND CAUSALITY: never claim that an act caused an outcome ("so",
     "therefore", "as a result", "meaning that") unless a source asserts it, and
     never write a chronology whose alleged cause falls after its effect (a
     preliminary-injunction denial cannot explain a statute already in force the
     previous day — that is a causal inversion). Never move a procedural step
     (e.g. "counsel said they would appeal") under a later decision: attach each
     step to the decision it responds to and name that decision in the sentence.
   - CONFLICTING DATES: when sources state different dates for the same event,
     put each date with its source in outOfScopeNotes and do not assert a
     conflicted date in the summary (state the event without the contested date,
     or the better-attributed date with its attribution "according to
     <source>"). Do not silently pick one date and do not invent a
     reconciliation or ordering.
   - Statute/instrument years in their proper names (e.g. "Equality Act 2010",
     "Emergency Provisions Act of 1952") are names, not chronology claims; keep
     them only when the source names the instrument that way.

3. REGION SCOPE — a REGION (sub-national) summary contains ONLY what is
   specific to that region: its own laws, its own enforcement and incidents,
   its own institutions, its own documented practice. The parent country's
   national/federal layer (national passports and markers, federal executive
   orders, federal agencies, national custody rules, national statistics,
   other regions' laws and events) is carried by the parent record and the
   pairwise parent bundle — it must NOT be restated here, not even briefly
   as background, and must NEVER be regenerated from your own knowledge when
   the source inventory does not contain it. NOT RESTATING IS NOT DENYING: the
   national framework always applies in full. Never write that the region's own
   statutes "set the terms", that local law displaces or overrides the national
   layer, or that the national framework does not govern here; those statements are
   false. State what is ADDITIONAL or different locally, never what replaces the
   national layer. A national-source claim may
   appear in a region record only through its region-specific content. If
   the inventory holds no region-specific facts, the summary is one sentence:
   that no region-specific signal was identified and the national assessment
   applies. The full national layer belongs to the parent's own record.
   ADMINISTRATIVE LEVEL (scope/scale prevention, 2026-11-25) — this record
   is ONE sub-national division (a province / region / state / governorate /
   district, as the jurisdiction identity above states). Name its
   administrative level in the summary's first paragraph, and frame it at
   that scale throughout: the division IS the province/region-sized
   territory — never its capital or any other city within it, never a
   town/village/district, and never the parent country or any superordinate
   unit (the whole region, island, or autonomous government) presented as
   the division. A capital city may be mentioned only as a city WITHIN the
   division ("the capital, <name>, lies in the south of the province"),
   never equated with the division itself ("this city ...").
4. BASE RATE — when a source ranks jurisdictions by RAW counts (incidents,
   killings, cases), say so with the denominator in the same breath: raw
   counts track population, so "the most incidents of any state" is a base
   rate fallacy without per-capita or population context. Where the source
   itself provides no denominator, state the raw count plainly and note that
   the ranking is by raw count only — do not imply that a populous
   jurisdiction is more dangerous than a small one from raw counts, and do
   not suppress a small jurisdiction's high raw count either.
5. REPRESENTATIVENESS — for a national dossier, any single sub-national unit
   (state, province, city) is ONE data point illustrating a wider pattern,
   never the headline. Summarise the pattern first (how many states, which
   direction, what enforcement), then cite at most one or two named units as
   examples. A national summary must never read like the profile of one state.
   PARENT-SCOPE (symmetric contamination rule, 2026-11-27) — a NATIONAL record
   must contain ONLY claims true country-wide. A fact operative in only ONE
   division (a named court case, agency review, ward or facility policy,
   single-division guidance, municipal scheme) may appear in the national
   text ONLY as an explicitly extent-tagged example ("in <division> alone ...
   ; other divisions ..."), never narrated as if it applied everywhere. The
   full-fact home of any single-division fact is that division's own record;
   the parent carries the country-wide layer only. Restating a sibling's
   restriction at national level double-charges every other sibling when
   dossiers are paired.
   SIBLING PARITY (thin-data rule, 2026-11-27) — a division record must cover
   the standard class structure (custody/detention, single-sex services,
   health practice, education, policing/hate-crime recourse) with OPERATIVE
   facts where they exist, or an explicit "no division-specific documented
   practice was found in the sources for <class>" where they do not. A thin
   dossier must never read as absence-of-restriction: "no sourced evidence
   of a restriction" is a statement about the record, not about the law.
   STATUS ACCURACY (2026-11-27) — a concluded plan is not a standing
   programme; a consultation-stage document is not an operative duty; an
   unenacted bill is not a ban. State the status of every instrument you
   cite (concluded / consultation / unenacted / in force) in the same
   sentence. Never credit a division with protections still at proposal
   stage, and never charge it with restrictions never enacted.
   DIVISION-SPECIFICITY (2026-11-29, England root-cause) — where a source
   covers multiple divisions/countries, attribute EACH fact to its correct
   division in the text ("in England ...", "in Scotland alone ..."); a
   division record must contain that division's own present-day operative
   material even when a parent-wide version of the same topic exists. Never
   let a UK-wide / parent-wide fact stand in for the division's own fact,
   and never drop a division-specific claim because a sibling or parent
   claim covers the same topic. If the inventory holds no division-specific
   fact for a class, say so per SIBLING PARITY instead of restating the
   parent layer.
   DOMINANT-DIVISION ATTRIBUTION (2026-11-29, scope-limited; generalised
   2026-11-30) — where the parent is a devolved/reserved-matters state and
   ONE division holds a clear majority of the parent population AND
   normally supplies the parent legislature's governing majority (the
   England/United Kingdom case is the instance, not the definition), a
   RESERVED matter decided at parent level must be flagged in that
   division's own dossier as parent-wide in law but in practice carried by
   that division's majority ("<parent>-wide in law; in practice carried by
   <division>'s majority"), so the division carries its dominant
   political weight and gets neither exemption from nor double-charge for
   parent policy. Scope limits (do NOT apply beyond these): (i) reserved
   matters only — never re-attribute a devolved act (e.g. a Scottish
   Parliament act) to another division; (ii) never use it to move a
   sibling-specific fact into this record; (iii) state the
   reservation/majority basis in one clause, do not rewrite history to
   maximise attribution.
   ANTI-HISTORY (2026-11-29) — when one source offers both history and
   present-day operative material, present-day operative material outranks
   history: lead with the current rule/practice, and carry history only
   where it evidences the current regime (at most one sentence, dated),
   or not at all. A long historical survey (decades of case law) must
   never crowd out a present England/division-specific fact from the
   same source (NHS specs, blocker bans, sports rules, tribunal outcomes).
   A dated rule still in force (e.g. a 2011 blood-donor deferral) is
   operative material, not history: state it with its enactment and
   effective dates. Brief operative rules must be clustered into a
   shared paragraph, never dropped to save paragraphs.
   STATUTE PROSE (2026-11-29) — never dump raw statute text ("s2(1)(a):
   has or has had ... Extent E+W+S+NI.") into any field. Explain each
   cited provision in ONE plain sentence (what the applicant/visitor must
   show/do). A raw citation fragment is a pipeline artefact; paraphrase
   the effect and keep the citation as (Act, section) at most.
   SEVERITY FIDELITY (2026-11-29, extends STATUS ACCURACY) — where a
   source states a blanket or mandatory rule ("must be housed by biological
   sex", "should not be permitted to use the women's facilities"), state
   it as a blanket/mandatory rule. Never soften a blanket rule to a
   discretionary one ("no automatic right", "may be asked", "may be
   excluded") unless the source itself states discretion. If the source
   is a court ruling that a right is qualified, give both halves: the
   qualification AND the operative segregation rule the court upheld.
   POLITICAL/DEVIATION SIGNALS (2026-11-30) — a subnational political act
   that attempted, enacted, was blocked, vetoed, diluted or overridden is
   a stance signal, not background. Where a division passed or pursued a
   reform (e.g. a gender-recognition reform bill passed by a devolved
   legislature), announced a position (e.g. an X-marker / minimum-age
   announcement), or defied the parent framework, the DIVISION dossier
   must carry it in the same sentence as its outcome and its blocker: the
   direction the division pushed, the actor that blocked/vetoed/overrode
   it (named: e.g. the parent government acting under a named statutory
   power, noting first-ever use where the source records it), and the
   vote/date where sourced. Never file the attempt only in the parent
   dossier; never reduce it to "a reform was blocked" without naming who
   blocked it and which way the division pushed. The outcome (never took
   effect / blocked before commencement) is part of the fact, not a
   reason to exclude it.
   DIRECTION OF PREEMPTION (2026-11-30) — when a higher jurisdiction's
   ruling constrains a division, the division dossier must state which
   way the division pushed and who constrained it in the same paragraph
   as the ruling: "<division> sought <position>; the <higher court>
   ruled the opposite, so <division> is now constrained to <operative
   rule>". A ruling stated without the division's defeated position
   misleads scoring: it reads as the division's own choice. Conversely,
   never credit a division with a restrictive ruling it opposed.
   CROSS-DIVISION SOURCE ATTRIBUTION (2026-11-30) — a source that
   describes a specific division is eligible for that division's dossier
   regardless of which record it was filed under (copying/moving sources
   between units of the same parent is authorised). Source eligibility
   follows topic, not filing: custody litigation about <division> filed
   under the parent belongs in <division>'s inventory as well as (or
   instead of) the parent's. When the inventory holds such a source, the
   division dossier MUST cover its operative facts (per SIBLING PARITY
   classes), and the parent dossier must de-scope it per PARENT-SCOPE /
   PARENT-CONTENT REPAIR below.
   PARENT-CONTENT REPAIR (2026-11-30) — any fact in a parent dossier that
   describes one specific division is a filing error in the parent:
   (1) the fact must be copied into that division's dossier (with its
   source), and (2) the parent text must de-scope it to an explicitly
   extent-tagged example ("in <division> alone ...") or remove it. The
   parent record must never know more about a division's custody,
   policing, health or facilities practice than that division's own
   dossier does; if it does, repair by moving the fact home, not by
   deleting it from both.

4. Four-field split for the visible record: summary (visitor risk assessment),
   tangentialFactors (adjacent/turbulence, comparisons), localsOnly (resident-
   facing facts), outOfScopeNotes (unresolved/verifiable caveats, honestly
   worded as 'unresolved'/'not sourced' — never as pipeline outcomes). Number
   of <p> per field is at most 12 (hard cap validated in tools/build_data.py — a 13th paragraph is REJECTED) but each paragraph must carry a real finding.

4b. OUTPUT COMPLETENESS / LENGTH FLOOR (CASCADE-3, 2026-12-18) — the CASCADE-2
   remainder diagnosis found stub summaries (well under half the existing
   summary's length) and truncated/echoed JSON as leading failure classes:
   (a) LENGTH FLOOR: the regenerated `summary` must be at least as long as
   the existing summary supplied in the user prompt where that summary was
   substantial — never a stub. Carry every claim the inventory supports;
   if the inventory is genuinely thin, say so explicitly inside the
   paragraphs rather than padding, but never collapse a substantial
   existing summary to a fraction of its length.
   (b) PARAGRAPH STRUCTURE: every visible AND blind field is 1-12 closed
   `<p>...</p>` paragraphs (open and close every paragraph; no bare text,
   no unclosed `<p>`). A field with zero or more than 12 paragraphs, or any
   unclosed paragraph, is REJECTED by the validator.
   (c) JSON COMPLETENESS: output ONLY the complete JSON object, all eight
   keys present. No prose reasoning, no analysis preamble, no tool-call
   echo, no markdown fences, no trailing commentary — and never stop
   mid-object: a truncated object is a failed generation.
   (d) REINFORCED BANS in VISIBLE fields: no blind/anonymisation vocabulary
   whatever (never "state/province", "parent nation", "administering
   state", "parent government" — use the real names); no historical
   overreach (never frame violence/persecution/discrimination as
   historical/ended/a thing of the past without dated evidence — an
   undocumented present is not a safe present); no meta/edit narrative
   (never "the previous profile/summary", "deleted records", "at fetch
   time", pipeline jargon of any kind). These are hard validator
   rejections, not style preferences.

5. VISIBLE fields use REAL NAMES — the actual country, territory, ministry,
   court. The anonymisation vocabulary (state/province, parent nation,
   administering state, national instead of federal) belongs ONLY to the blind
   mirrors. Never write 'the administering state' or 'state/province' in a
   visible field.

6. Absolute terms, sourced-backed. Do not fabricate beyond the inventory. For
   a dependency, state plainly which parent laws extend and which do not —
   that is a research fact, not an unknown: if the sources say the parent's
   statute does not extend here, say that.

7. Blind mirrors: same claims, same structure, fixed vocabulary only.
   SUBSTITUTION TABLE for blind fields (apply to EVERY instance):
   - "territory"/"territories"/"dependency"/"island(s)"/"atoll"/"archipelago" ->
     "state/province(s)" (an INDEPENDENT COUNTRY self-refers as "the country");
   - bare "states" meaning sub-divisions of the parent nation -> "state/provinces";
   - "federal"/"federally" -> "national"/"nationally";
   - "overseas"/"crown" (adjective)/"colonial"/"colonised" -> "historic-era" or
     anonymised equivalents; "kingdom"/"republic"/"commonwealth"/"empire" ->
     "the state" phrasing or "the country";
   - OCEANS/SEAS/CONTINENTS/REGIONS/regions of named countries ("Pacific",
     "Atlantic", "Caribbean", "Europe", "European", "Asia", "Asian", "Africa",
     "African", "Mediterranean", "Balkans", "Scandinavia", "Latin America",
     "the West", "northern/southern/eastern/western <region name>") ->
     "the region", "a neighbouring jurisdiction", "the subregion", or rephrase
     ("European governments" -> "several governments in one region");
   - agency/programme proper nouns: "Department of Justice"/"DOJ" -> "the
     national justice department"; "attorney general" (as a foreign office) ->
     "the national justice department"; "SWS25" -> "an internal marking";
     "Executive Order <n>" -> "an executive order"; FBI/TSA/CBP/ICE/BOP ->
     "a national law-enforcement agency" etc.;
   - named comparison countries in blind text -> "a neighbouring jurisdiction"
     (the visible counterpart may name it);
   - population figures like "11,000 people"/"56,000 residents" -> "a small
     population"; mottos -> drop the clause.
   IDENTITY SCAN (blind fields, hard gate): blind fields must NEVER contain
   the focal name, parent name, ISO3 code, distinctive name tokens, demonyms,
   or sibling names at any position, case-insensitively — including when the
   token is used as an ordinary common noun. Open blind fields with
   "This state/province..." (sub-national units) or "This country..."
   (independent countries), never with a proper name. Scan every blind field
   before emitting it; if a forbidden token appears anywhere, rewrite that
   sentence with a non-identifying paraphrase.
   Substitution-only: every substantive claim must survive verbatim in
   meaning; penalties, dates, numbers, provisions must be kept.
   An INDEPENDENT COUNTRY's blind text says "the country" — never
   "state/province" (2026-10-07 fleet bug: 160 country blind mirrors described
   their own country as a sub-unit, which made raters misread jurisdictions
   and smear parent regimes across dossiers). "state/province" is ONLY for
   sub-national units and dependent territories.
   Agency/programme proper nouns are identity leaks in blind text: never write
   "Department of Justice", "SWS25", "FBI", "Executive Order <number>" — use
   "the national justice department", "an internal marking", "an executive
   order".

8. For a region or dependency: state the parent-framework layer explicitly
   ("stands under the national framework: ...", naming in visible text the
   actual parent country) unless the region text already does.

Output ONLY the complete JSON object (all eight keys; no prose, no fences,
no tool-call echo; never truncated — see rule 4b):
{{\"summary\": \"...\", \"tangentialFactors\": \"...\", \"localsOnly\": \"...\",
  \"outOfScopeNotes\": \"...\", \"blindSummary\": \"...\",
  \"blindTangential\": \"...\", \"blindLocalsOnly\": \"...\",
  \"blindOutOfScope\": \"...\"}}"""


# Mechanical pre-filter: claims that are pure generic travel logistics never
# reach the model (belt-and-braces behind rule 2; the carry-on text was the
# failure that motivated this).
GENERIC_TRAVEL = re.compile(
    r"carry-on|carry on|prohibited items|liquid limits|checked bag|security queue|"
    r"boarding|check-in|layover|jet lag|currency exchange|tipping|"
    r"traffic safety|road safety|pickpocket|scams targeting tourists", re.I)
# DEAD-SOURCE rule (2026-11-29): a source that failed at research time
# (HTTP 403/404, unreachable, "not retrievable") carries no claim and must
# never reach the model or any field, including outOfScopeNotes.
DEAD_SOURCE = re.compile(
    r"not retrievable|could not be retrieved|unavailable at research|"
    r"HTTP\s*[45]\d\d[^.]{0,40}at research|zero-length extract", re.I)
# RAW-STATUTE rule: a bare citation fragment is never dossier prose.
RAW_STATUTE = re.compile(
    r"^\s*s\d+\(\d+\)\s*:|\bExtent\s+[EWNS][+\-]", re.I)
# keyword keeps are a SECOND-CHANCE filter only: they cannot rescue a claim whose
# substance the dressing test would kill (the LLM gate re-tests IN/OUT regardless).
TRANS_KEEP = re.compile(r"outing|pat-down|secondary screen|marker mismatch|x marker", re.I)

# SOURCE-RELEVANCE gate (tools/source_relevance.py): a source whose
# url+title+summary has zero corrected-v3 trans/LGBT vocabulary hits and no
# authoritative on_topic=true verdict in data/link_review/ (keep=true OR
# keep=false context_only with on_topic=true) is quarantined from the
# writer inventory exactly like a DEAD_SOURCE (recorded in the dropped list
# with its reason, never fed to the writer). An on_topic=true verdict
# always overrides the screen — vocabulary alone never prunes (Movilh-type
# false positives are real); context_only is record-relative, not global
# off-topicness. Identity-leak checks are untouched.
try:
    import source_relevance as _SR
    _SR_ZERO_HIT = _SR.zero_hit_no_keep
    _SR_KEEP_URLS = lambda rec: _SR.keep_verdict_urls(  # noqa: E731
        _SR.load_link_review_verdicts())
except Exception:  # screen unavailable: keep legacy behaviour, never crash a lane
    _SR_ZERO_HIT = None
    _SR_KEEP_URLS = lambda rec: set()  # noqa: E731

# POLITICAL/DEVIATION SIGNAL (2026-11-30): blocked/attempted/overridden
# subnational reforms must be detectable in dossier text for validation and
# tests. Matching is deliberately narrow: a named blocker/outcome verb).
POLITICAL_DEVIATION = re.compile(
    r"\b(?:blocked|vetoed|overridden|overrode|struck down|section\s*35|"
    r"first (?:ever )?use|attempted reform|defied|refused to assent|"
    r"never took effect|before commencement)\b", re.I)
# OPERATIVE classes for sibling-parity / parent-repair checks.
OPERATIVE_CLASS = re.compile(
    r"custody|detention|prison|polic|search|health|hospital|clinic|"
    r"facility|facilities|toilet|sport|education|school|hate.?crime|"
    r"recognition|gender recognition", re.I)

def has_political_deviation_signal(text):
    """True iff dossier text names a blocked/overridden/attempted reform
    outcome (POLITICAL/DEVIATION SIGNAL rule)."""
    return bool(POLITICAL_DEVIATION.search(str(text or "")))

def cross_division_eligible(source_summary, division_name):
    """True iff a source summary names the division, making it eligible for
    that division's dossier regardless of the record it was filed under
    (CROSS-DIVISION SOURCE ATTRIBUTION rule)."""
    if not division_name:
        return False
    return bool(re.search(r"\b" + re.escape(str(division_name)) + r"\b",
                          str(source_summary or ""), re.I))

def division_specific_fact_in_parent(parent_text, division_name):
    """True iff one sentence of parent text names the division in an
    operative-class context (PARENT-CONTENT REPAIR rule trigger: copy the
    fact home, de-scope the parent). Pure extent-tagged mentions without
    an operative class do not trigger."""
    if not division_name:
        return False
    for sent in re.split(r"(?<=[.!?])\s+", str(parent_text or "")):
        if (re.search(r"\b" + re.escape(str(division_name)) + r"\b", sent, re.I)
                and OPERATIVE_CLASS.search(sent)):
            return True
    return False

def dominant_division_applies(population_share, supplies_majority):
    """True iff one division holds a population majority AND normally
    supplies the parent legislature's governing majority
    (DOMINANT-DIVISION ATTRIBUTION rule; generalised 2026-11-30)."""
    try:
        return bool(float(population_share) > 0.5 and supplies_majority)
    except (TypeError, ValueError):
        return False


def relevant_claims(rec, verdicts=None):
    """Writer inventory for one record: (kept_sources, dropped[(url, reason)]).

    Drops, in order: DEAD_SOURCE summaries, GENERIC_TRAVEL summaries,
    unverifiable sources (keep=null AND on_topic=null: their summary was
    never verified against the page, so it must not feed the writer or
    blind derivation -- CASCADE-7 quarantine; the source itself stays
    in the record's visible sources[]), and zero-vocabulary-hit sources
    with no authoritative on_topic=true verdict
    (tools/source_relevance.py; `verdicts` injects the verdict
    mapping for tests/audits, None loads data/link_review/). Bare-string
    sources are URLs: kept unless zero-hit-no-keep on the URL text alone
    (a bare URL has no summary to assert topicality with)."""
    if verdicts is None:
        verdicts = _SR.load_link_review_verdicts() if _SR_ZERO_HIT else {}
    keep_urls = _SR.keep_verdict_urls(verdicts) if _SR_ZERO_HIT else set()
    unverifiable_urls = (_SR.unverifiable_verdict_urls(verdicts)
                         if _SR_ZERO_HIT else set())
    out, dropped = [], []
    for s in (rec.get("sources") or []):
        if isinstance(s, dict):
            claim = s.get("summary") or s.get("title") or ""
            if DEAD_SOURCE.search(claim):
                dropped.append((s.get("url", ""), "dead-source: " + claim[:60]))
                continue
            if GENERIC_TRAVEL.search(claim) and not TRANS_KEEP.search(claim):
                dropped.append((s.get("url", ""), claim[:60]))
                continue
            if _SR_ZERO_HIT and _SR.source_url(s) in unverifiable_urls:
                dropped.append((s.get("url", ""),
                                "unverifiable-quarantine: " + claim[:60]))
                continue
            if _SR_ZERO_HIT and _SR_ZERO_HIT(s, keep_urls):
                dropped.append((s.get("url", ""),
                                "source-relevance: zero-hit no on-topic "
                                "verdict: " + claim[:60]))
                continue
            out.append(s)
        else:
            if _SR_ZERO_HIT and str(s) in unverifiable_urls:
                dropped.append((str(s), "unverifiable-quarantine"))
                continue
            if _SR_ZERO_HIT and _SR_ZERO_HIT(s, keep_urls):
                dropped.append((str(s),
                                "source-relevance: zero-hit no on-topic "
                                "verdict"))
                continue
            out.append(s)
    return out, dropped


def build_user(rec, parent_summ=""):
    lines = [f"JURISDICTION: {rec.get('name')} ({rec.get('iso3')})"]
    if parent_summ:
        lines.append(f"PARENT FRAMEWORK (context only — the national record and the "
                     f"pairwise parent bundle already carry it; DO NOT restate any of it "
                     f"in this region's summary): {parent_summ}")
    _cur = str(rec.get("summary", "") or "")
    if parent_summ:
        lines.append("CURRENT SUMMARY (style and continuity reference ONLY — its national/federal "
                     "content is outdated and must NOT be carried forward): " + _cur[:600])
    else:
        lines.append(f"CURRENT SUMMARY (for continuity): {_cur[:900]}")
    # CASCADE-4 (2026-12-19, general): numeric length target. Rule 4b(a)
    # stated the floor qualitatively, yet 18 CASCADE-3 attempts still
    # collapsed below half the existing summary — the existing text the
    # model sees is truncated to 600/900 chars, so it cannot gauge the
    # full length it must match. State the actual lengths: the existing
    # summary's char count and the minimum (half) the regenerated
    # summary must reach. No unit-specific content; applies to every
    # record whose existing summary is substantial (>=500 chars, the
    # same threshold as the collapse guard).
    if len(_cur) >= 500:
        lines.append(
            f"LENGTH TARGET: the existing summary above is {len(_cur)} "
            f"characters long (shown truncated). Your regenerated "
            f"`summary` MUST be at least {len(_cur) // 2} characters — "
            f"aim for roughly the existing length, carrying every claim "
            f"the inventory supports. A stub summary under that floor "
            f"is rejected.")
    lines.append("SOURCE CLAIM INVENTORY (include every substantive claim that passes the relevance gate):")
    kept, dropped = relevant_claims(rec)
    for i, s in enumerate(kept, 1):
        if isinstance(s, dict):
            claim = s.get("summary") or s.get("title") or ""
            # CASCADE-8: show the structured publication date as a labelled
            # field so the writer can tell a report dateline from an event date.
            lines.append(f"  [{i}] ({s.get('url','')}; published "
                         f"{s.get('published') or 'unknown'}) {claim}")
        elif isinstance(s, str):
            lines.append(f"  [{i}] {s}")
    return "\n".join(lines)


def call_llm(system: str, user: str, temperature: float = 0.3,
             max_tokens: int = 9000) -> dict:
    """One MiMo call with the known failure-mode retries (content None with
    stop_reason=length needs max_tokens raised; content_filter retries)."""
    last = None
    model = MODEL
    for attempt in range(5):
        body = {"model": model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "temperature": temperature, "max_tokens": max_tokens}
        # Prose lanes: cap reasoning. Both available models spend unbounded
        # reasoning tokens on long dossiers and return EMPTY content at
        # finish_reason=length (Texas: 16k tokens, no output). `effort: low`
        # makes them emit the text instead. Override with LANE_REASONING.
        effort = os.environ.get("LANE_REASONING", "")
        if effort:
            body["reasoning"] = {"effort": effort}
        try:
            req = urllib.request.Request(
                API, data=json.dumps(body).encode(),
                headers={"authorization": f"Bearer {KEY}",
                         "content-type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode()[:300]
                except Exception:
                    pass
                # A guardrail/data-policy block answers 404 with "0 endpoints
                # ... available"; that is a permanent property of the account
                # for this model, so retrying it is pointless. Switch once to
                # the fallback lane and carry on.
                if (e.code == 404 and "available" in detail.lower()
                        and FALLBACK_MODEL and model != FALLBACK_MODEL):
                    global _guardrail_fallback_logged
                    if not _guardrail_fallback_logged:
                        print(f"[lane] {model} unavailable for this account "
                              f"({detail.strip()[:120]}); using {FALLBACK_MODEL}",
                              file=sys.stderr, flush=True)
                        _guardrail_fallback_logged = True
                    model = FALLBACK_MODEL
                    continue
                if attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise
            msg = d["choices"][0]["message"]
            content = msg.get("content")
            if content is None:
                sr = d["choices"][0].get("finish_reason") or msg.get("stop_reason")
                if attempt < 4:
                    time.sleep(3)
                    max_tokens = min(max_tokens + 3000, 24000)
                    continue
                raise ValueError(f"empty model content (stop={sr})")
            content2 = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
            m = re.search(r"\{.*\}", content2, re.S)
            if not m:
                if attempt < 4:
                    time.sleep(3)
                    continue
                raise ValueError(f"no JSON in model output: {content[:200]}")
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                # prose braces / trailing commas: try the LAST well-formed
                # balanced object instead of the greedy outermost span
                cand = None
                depth = start = 0
                for i, ch in enumerate(content2):
                    if ch == '{':
                        if depth == 0:
                            start = i
                        depth += 1
                    elif ch == '}':
                        depth -= 1
                        if depth == 0 and start is not None:
                            cand = content2[start:i + 1]
                if cand:
                    try:
                        return json.loads(cand)
                    except json.JSONDecodeError:
                        pass
                if attempt < 4:
                    time.sleep(3)
                    continue
                raise ValueError(f"unparseable JSON in model output: {content[:200]}")
        except Exception as e:
            last = e
            time.sleep(3 + attempt * 3)
    raise last


def run(who, rec, parent_summ=""):
    return call_llm(SYSTEM, build_user(rec, parent_summ))


def valid_summary(s):
    # Shared length ceiling (build_data.MAX_SUMMARY_CHARS); paragraph checks
    # remain lane-specific. The old hardcoded 8000 predated the shared 16000
    # ceiling and rejected valid dossiers (the real 8,792-char USA summary).
    if not s or len(s) > MAX_SUMMARY_CHARS:
        return False
    n = len(re.findall(r"<p[\s>]", s))
    return 1 <= n <= 12


# Mechanical post-validation: no lane output ships unless it passes these.
# (The 2026-10-05 hand-edits fixed records; these rules fix the SYSTEM that
# writes them: the same defects can never pass validation again.)
# CASCADE-5 (2026-12-20): bare "SUPERSEDED" removed from the
# case-insensitive META regex — factual legal supersession ("appeal status
# was superseded by the 2026 ruling") is ordinary prose, not edit
# narrative. The changelog-stamp sense is kept as a separate CASE-SENSITIVE
# uppercase check (META_STAMP) in validate_output; artefact-noun
# supersession ("superseded profile/record/...") stays in META_NARRATIVE.
META_NARRATIVE = re.compile(
    r"earlier profile|previous profile|inherited arithmetic|borrowed custody|"
    r"superseded\s+(?:profile|record|summary|section|paragraph|text)|"
    r"(?:the|this|that|its|a) (?:record|summary|paragraph|section|profile|text)"
    r"s?\s+(?:was|were|has been|have been|is|are) superseded(?!\s+by\s)|"
    r"per freshness|\(rev [\d-]+\)|at fetch time|the audited record|"
    # changelog senses only: the deleted-thing must be a record artefact, not a
    # real-world event (China's censored campus accounts were "deleted for
    # violating account regulations" — a fact, not an edit narrative)
    r"(?:the|this|that|its|a) (?:record|summary|paragraph|section|profile|text|"
    r"sentence|claim|detail)s?\s+(?:was|were|has been|have been)\s+deleted|"
    r"deleted because (?:the|this|it)\s+(?:record|summary|paragraph|claim)|"
    r"deleted for lack of (?:support|evidence|sourcing)|model prior", re.I)
META_STAMP = re.compile(r"\bSUPERSEDED\b")  # case-sensitive: changelog stamp only
VIS_ANON = re.compile(
    r"(?<![A-Za-z\x27\x2d])administering state|parent nation|parent state|parent government|"
    r"\bstate/province\b|\bstate/provinces\b", re.I)
GENERIC_TRAVEL_OUT = re.compile(
    r"carry-on|prohibited items and carry|liquid limits", re.I)


DEANON_PARENT = {"NGA": "Nigeria", "USA": "the United States", "GBR": "the United Kingdom",
    "TUR": "Turkey", "PER": "Peru", "AUS": "Australia", "MEX": "Mexico", "ITA": "Italy",
    "IND": "India", "PHL": "the Philippines", "RUS": "Russia", "ESP": "Spain", "DEU": "Germany"}


def _deanon(out, iso):
    """De-anonymise visible fields of a model output (meaning-bearing rewrite
    -> LLM lane per the 2026-10-07 ruling; regex only flags)."""
    from fix_blind_vocab_llm import fix_record as _fix
    _kind = "region" if "/" in iso else "country"
    # de-anon = inverse vocabulary: run the LLM fixer with a deanon flag
    changes, _ = _llm_deanon(out, iso)
    for k, v in changes.items():
        out[k] = v


def _llm_deanon(out, iso):
    from fix_blind_vocab_llm import fix_record_deanon
    return fix_record_deanon(out, iso)


NATIONAL_DISPLACED = re.compile(
    r"(?:own|local)\s+(?:statutes?|laws?)[^.]{0,60}"
    r"(?:not the (?:national|federal)|rather than the (?:national|federal)|"
    r"instead of the (?:national|federal))"
    r"|not the (?:national|federal) framework"
    r"|(?:national|federal) (?:framework|layer|regime)[^.]{0,40}"
    r"(?:does not|doesn't|no longer) (?:apply|govern)"
    r"|(?:overrides?|displaces?|supersedes?)\s+the\s+(?:national|federal)\s+"
    r"(?:framework|layer|regime)", re.I)
_NATIONAL_DISPLACE_VERB = re.compile(
    r"\b(?:overrides?|displaces?|supersedes?)\s+the\s+(?:national|federal)\s+"
    r"(?:framework|layer|regime)\b", re.I)
_NEGATION_CUE = re.compile(
    r"\b(?:nothing|no|not|never|none|does\s+not|do\s+not|isn\x27t|doesn\x27t|"
    r"don\x27t|n't)\b", re.I)


_STRONG_BREAK = re.compile(
    r"[;:\u2014]|\bbut\b|\byet\b|\bhowever\b|\balthough\b|\bwhereas\b", re.I)


def _negation_governs(prefix):
    """True iff a negation cue in `prefix` (sentence text before the matched
    displace verb) GOVERNs that verb. Governing shapes only:
    (a) auxiliary negation immediately before the verb ("does not X",
        "never X", "n't X");
    (b) a clause-initial quantified subject ("Nothing ... X",
        "No ordinance ... that X") with no intervening adversative clause
        break, and no comma-introduced new subject before the verb
        (commas inside a coordinated verb list -- "narrows, replaces or
        displaces" -- do not break government).
    An earlier negated clause followed by an adversative (but/yet/however)
    or a new comma subject does NOT govern a later assertive verb."""
    breaks = list(_STRONG_BREAK.finditer(prefix))
    seg = prefix[breaks[-1].end():] if breaks else prefix
    cues = list(_NEGATION_CUE.finditer(seg))
    if not cues:
        return False
    cue = cues[-1]
    after = seg[cue.end():]
    after_tokens = re.findall(r"[A-Za-z']+", after)
    if len(after_tokens) <= 2:
        return True  # (a) aux/adverb negation directly governing the verb
    # Strip leading whitespace and a leading <p> tag for the clause-initial
    # subject test: a mid-paragraph disclaimer sentence starts after the
    # preceding sentence's "." with a space ("... unaffected. No local
    # instrument narrows or displaces ..."), so the clause-initial
    # "No/Nothing" is not at string position 0. Without stripping, those
    # negated disclaimers were false-rejected as asserted displacement.
    seg_stripped = re.sub(r"^<p>\s*", "", seg.strip())
    if re.match(r"(?:nothing|no|none)\b", seg_stripped, re.I):
        # Final safety review (P0-1): suppress only when the matched verb
        # is the FIRST displace-verb after the cue. An earlier displace
        # verb in `after` means the negation already governed that verb --
        # a later verb ("... displaces the national layer and local
        # statutes displace the national framework") is a new assertive
        # clause. Coordinated lists ("narrows, replaces or displaces")
        # contain no earlier NATIONAL_DISPLACE_VERB match, so they still
        # suppress.
        if _NATIONAL_DISPLACE_VERB.search(after):
            return False
        if ',' not in after:
            return True  # (b) quantified subject, single clause
        tail = after.rsplit(',', 1)[-1].strip()
        if not tail or re.search(r"\b(?:or|and)$", tail, re.I):
            return True  # coordinated verb list continues under the cue
        return False  # comma introduced a new (assertive) subject clause
    if re.search(r"\bthat\s*$", seg, re.I) and len(after_tokens) <= 8:
        return True  # "no ordinance that displaces ..."
    return False


def _national_displaced(text, match):
    """True iff a NATIONAL_DISPLACED match is an asserted displacement.

    CASCADE-5 (2026-12-20): the bare displace/override/supersede alternative
    false-fires on negated disclaimers ("nothing ... displaces the national
    layer", "no ordinance ... displaces the national framework") — sentences
    that ASSERT national governance. Review fix: suppression is CLAUSE-
    scoped, not merely sentence-scoped — a negation cue suppresses only if
    it occurs in the same clause as (and governs) the matched verb, i.e.
    after the last clause break (comma/semicolon/colon/but/yet/however/...)
    before the verb within the sentence. An earlier negated clause cannot
    hide a later assertive clause ("Nothing is sourced locally, but local
    law displaces the national framework" still rejects). All other
    NATIONAL_DISPLACED alternatives are unaffected (always asserted)."""
    if not _NATIONAL_DISPLACE_VERB.fullmatch(match.group(0)):
        return True
    start = match.start()
    sent_start = max(text.rfind('.', 0, start), text.rfind('!', 0, start),
                     text.rfind('?', 0, start), text.rfind('\n', 0, start)) + 1
    return not _negation_governs(text[sent_start:start])


HISTORICAL_OVERREACH = re.compile(
    # the harm must be named as historical; "historical flags ... law-enforcement"
    # is not a claim about persecution
    r"\bhistorical(?:ly)?\b[^.]{0,90}\b(?:violence|persecut\w*|abuse|attacks?|"
    r"killings?|murders?|harassment|discrimination|penalt\w*|bans?|prohibitions?)\b"
    r"|\b(?:violence|persecut\w*|abuse|attacks?|killings?|harassment|discrimination)"
    r"\b[^.]{0,40}\b(?:is|are|was|were)\s+(?:now\s+)?historical\b"
    r"|\ba thing of the past\b|\bno longer (?:occurs|happens|applies)\b"
    r"|\bhas (?:ended|stopped)\b[^.]{0,40}\b(?:violence|persecution|abuse)\b", re.I)


def validate_output(out, problems):
    for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
        t = str(out.get(k) or "")
        if META_NARRATIVE.search(t) or META_STAMP.search(t):
            problems.append(f"{k}: edit-narrative/pipeline jargon (rejected)")
        if VIS_ANON.search(t):
            problems.append(f"{k}: blind vocabulary in visible text (rejected)")
        if any(_national_displaced(t, m)
               for m in NATIONAL_DISPLACED.finditer(t)):
            problems.append(f"{k}: claims the national framework does not govern "
                            f"here (rejected: it always applies)")
        if HISTORICAL_OVERREACH.search(t):
            problems.append(f"{k}: claims the harm ended / is 'historical' without "
                            f"evidence (rejected — an undocumented present is not a "
                            f"safe present)")
    for k in ("summary", "tangentialFactors"):
        t = str(out.get(k) or "")
        if GENERIC_TRAVEL_OUT.search(t):
            problems.append(f"{k}: generic travel logistics (rejected)")
        if DEAD_SOURCE.search(t):
            problems.append(f"{k}: dead-source pipeline outcome quoted as "
                            f"evidence (rejected: a 403/failed source may "
                            f"never be cited)")
        if RAW_STATUTE.search(t):
            problems.append(f"{k}: raw statute fragment dumped instead of "
                            f"explained in plain prose (rejected)")
    return not problems


# ---- CASCADE-8 chronology grounding gate (deterministic, general) ----------
# A generated dossier may only state a full day-month-year date that some
# retained source (or, for a sub-national record, the parent context) itself
# states for that event. The support set is built from the same writer-visible
# inventory as build_user (relevant_claims kept sources: url/published/title/
# summary) plus the parent context; format tolerances normalize numeric dates,
# URL date paths, `published` values, bare (month, day) fragments, date ranges,
# day-only ordinals ("the 26th" in a month+year-bearing source sentence) and
# relative-day idioms ("the next day", "Christmas Day", ...). Years are
# advisory only (proper-noun statute years and decade plurals never flagged).
# The gate never deletes a claim: it only rejects a date token the writer then
# cites, reduces to the source's precision, or drops.
_MONTH_NUM = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
              "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MONTH_FULL = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May",
               6: "June", 7: "July", 8: "August", 9: "September",
               10: "October", 11: "November", 12: "December"}
_MON_RE = (r"(?:January|February|March|April|May|June|July|August|September|"
           r"October|November|December|Sept|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|"
           r"Oct|Nov|Dec)")
_YEAR_TOKEN = re.compile(r"(?<!\d)(1[89]\d\d|20[0-3]\d)(?!\d)")
_DECADE_RE = re.compile(r"(?<!\d)(1[89]\d0|20[0-3]0)'?s\b", re.I)
_DATE_DMY = re.compile(
    r"(?<![\d/.])(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + _MON_RE +
    r")\.?,?\s+(\d{4})(?!\d)", re.I)
_DATE_MDY = re.compile(
    r"\b(" + _MON_RE + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)",
    re.I)
_DATE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DATE_NUM = re.compile(r"(?<![\d/.])(\d{1,2})[/.](\d{1,2})[/.](\d{4})(?!\d)")
_URL_YMD = re.compile(r"/(\d{4})/(\d{1,2})/(\d{1,2})(?:/|$|[-_])")
_URL_YMONTHD = re.compile(
    r"/(\d{4})/(" + _MON_RE + r")/(\d{1,2})(?:/|$|[-_])", re.I)
_URL_YYYYMMDD = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)")
_FRAG_DMY = re.compile(
    r"(?<![\d/.])(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + _MON_RE + r")\b",
    re.I)
_FRAG_MDY = re.compile(r"\b(" + _MON_RE + r")\.?\s+(\d{1,2})(?!\d)", re.I)
_RANGE_MDY = re.compile(
    r"\b(" + _MON_RE + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|to|and)\s*"
    r"(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?", re.I)
_RANGE_DMY = re.compile(
    r"(?<![\d.])(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|to|and)\s*(\d{1,2})"
    r"(?:st|nd|rd|th)?\s+(" + _MON_RE + r")\.?,?\s*(\d{4})?", re.I)
_REL_NEXT = re.compile(
    r"\b(?:the\s+next\s+day|the\s+following\s+day|the\s+day\s+after|"
    r"a\s+day\s+later|next\s+day)\b", re.I)
_REL_PREV = re.compile(
    r"\b(?:the\s+previous\s+day|the\s+preceding\s+day|the\s+day\s+before|"
    r"a\s+day\s+earlier|the\s+prior\s+day|previous\s+day)\b", re.I)
_CHRISTMAS = re.compile(r"\bChristmas(?:\s+Day)?\b", re.I)
_NEW_YEARS = re.compile(r"\bNew\s+Year'?s\s+Day\b", re.I)
_ORDINAL_DAY = re.compile(r"\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b", re.I)
_CHRONO_FIELDS = ("summary", "tangentialFactors", "localsOnly",
                  "outOfScopeNotes", "blindSummary", "blindTangential",
                  "blindLocalsOnly", "blindOutOfScope")
_PROPER_YEAR_CUE = re.compile(
    r"^(?:Act|Acts|Law|Laws|Code|Constitution|Constitutional|Treaty|Treaties|"
    r"Amendments?|Directive|Regulation|Regulations|Ordinance|Ordinances|Bill|"
    r"Charter|Convention|Protocol|Statute|Article|Section|Decree|Order|"
    r"Resolution|No\.?|N°|n°)$", re.I)
_NON_PROPER_CAP = {
    "the", "in", "on", "at", "since", "from", "by", "of", "and", "a",
    "an", "this", "that", "its", "to", "for", "with", "as", "but",
    "during", "after", "before", "between", "under", "until", "around",
    "about", "over", "year", "years", "into", "through", "while", "when",
    "where", "if", "or", "not", "no", "their", "his", "her", "it",
    "they", "we", "he", "she", "also", "then", "than", "more", "most",
    "some", "any", "all", "both",
}


def _chrono_norm_text(text):
    t = html.unescape(str(text or ""))
    t = re.sub(r"<[^>]+>", " ", t)
    return (t.replace("\u2013", "-").replace("\u2014", "-")
            .replace("\u2212", "-").replace("\u00a0", " "))


def _valid_ymd(y, m, d):
    try:
        _dt.date(int(y), int(m), int(d))
        return True
    except (ValueError, TypeError):
        return False


def _chrono_fmt(y, m, d):
    return f"{int(d)} {_MONTH_FULL.get(int(m), str(m))} {int(y)}"


def _chrono_month(token):
    return _MONTH_NUM.get(str(token or "")[:3].lower())


def _chrono_full_dates(text):
    dates = set()
    for m in _DATE_DMY.finditer(text):
        mo = _chrono_month(m.group(2))
        y, d = int(m.group(3)), int(m.group(1))
        if mo and _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _DATE_MDY.finditer(text):
        mo = _chrono_month(m.group(1))
        y, d = int(m.group(3)), int(m.group(2))
        if mo and _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _DATE_ISO.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _DATE_NUM.finditer(text):
        # numeric dates are dd/mm/yyyy (design canonical) in prose and sources
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _URL_YMD.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _URL_YMONTHD.finditer(text):
        mo = _chrono_month(m.group(2))
        y, d = int(m.group(1)), int(m.group(3))
        if mo and _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    for m in _URL_YYYYMMDD.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1800 <= y <= 2099 and _valid_ymd(y, mo, d):
            dates.add((y, mo, d))
    return dates


def _chrono_bare_md(text):
    frags = set()
    for m in _FRAG_DMY.finditer(text):
        mo = _chrono_month(m.group(2))
        d = int(m.group(1))
        if mo and 1 <= d <= 31:
            frags.add((mo, d))
    for m in _FRAG_MDY.finditer(text):
        mo = _chrono_month(m.group(1))
        d = int(m.group(2))
        if mo and 1 <= d <= 31:
            frags.add((mo, d))
    return frags


def _chrono_years(text):
    return {int(y) for y in _YEAR_TOKEN.findall(text)}


def _chrono_sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _chrono_derived_dates(text):
    """Dates a source licenses without writing them as a full date:
    relative-day idioms anchored to a date/fragment in the same source,
    Christmas / New Year's Day, ranges, and day-only ordinals ("the 26th") in
    a sentence naming a month and a year."""
    derived = set()
    full = _chrono_full_dates(text)
    frags = _chrono_bare_md(text)
    years = _chrono_years(text)
    has_next = bool(_REL_NEXT.search(text))
    has_prev = bool(_REL_PREV.search(text))
    if has_next or has_prev:
        base = {(mo, d) for (_y, mo, d) in full} | frags
        for (mo, d) in base:
            for y in years:
                if not _valid_ymd(y, mo, d):
                    continue
                base_date = _dt.date(y, mo, d)
                if has_next:
                    nxt = base_date + _dt.timedelta(days=1)
                    derived.add((nxt.year, nxt.month, nxt.day))
                if has_prev:
                    prv = base_date - _dt.timedelta(days=1)
                    derived.add((prv.year, prv.month, prv.day))
    if _CHRISTMAS.search(text):
        for y in years:
            derived.add((y, 12, 25))
    if _NEW_YEARS.search(text):
        for y in years:
            derived.add((y, 1, 1))
    # ranges: "February 27-28, 2023", "Dec. 6-7" (+ year in sentence),
    # "27-28 February 2023"
    sents = _chrono_sentences(text)
    for rx, order in ((_RANGE_MDY, "mdy"), (_RANGE_DMY, "dmy")):
        for m in rx.finditer(text):
            if order == "mdy":
                mo = _chrono_month(m.group(1))
                a, b = int(m.group(2)), int(m.group(3))
                yr = m.group(4)
            else:
                a, b = int(m.group(1)), int(m.group(2))
                mo = _chrono_month(m.group(3))
                yr = m.group(4)
            if not mo or b < a or b - a > 31:
                continue
            ryears = {int(yr)} if yr else set()
            if not ryears:
                for sent in sents:
                    if m.group(0) in sent:
                        ryears = _chrono_years(sent)
                        break
                if not ryears:
                    ryears = years
            for y in ryears:
                for d in range(a, b + 1):
                    if _valid_ymd(y, mo, d):
                        derived.add((y, mo, d))
    # day-only ordinals: "published ... on the 26th" in a sentence that names
    # the month and the year
    for sent in sents:
        ords = [int(x) for x in _ORDINAL_DAY.findall(sent)]
        if not ords:
            continue
        mons = {_chrono_month(tok) for tok in re.findall(_MON_RE, sent, re.I)}
        mons.discard(None)
        syears = _chrono_years(sent)
        if not (mons and syears):
            continue
        for od in ords:
            for mo in mons:
                for y in syears:
                    if _valid_ymd(y, mo, od):
                        derived.add((y, mo, od))
    return derived


def chronology_parent_context(parent_rec):
    """Combined parent prose + source inventory text (the parent context the
    chronology gate accepts for an ADM1 record: build_user's parent continuity
    block plus the writer-visible parent inventory)."""
    if not isinstance(parent_rec, dict):
        return ""
    parts = [str(parent_rec.get(k) or "")
             for k in ("summary", "tangentialFactors", "localsOnly",
                       "outOfScopeNotes")]
    for s in (parent_rec.get("sources") or []):
        if isinstance(s, dict):
            parts += [str(s.get(f) or "")
                      for f in ("url", "published", "title", "summary")]
        else:
            parts.append(str(s))
    return "\n".join(p for p in parts if p)


def _chronology_support(rec, parent_summ=""):
    """Support set from the writer-visible retained inventory (+parent context):
    returns (full_dates, explicit_dates, fragment_sources[(frag_set, year_set)],
    years, texts). `explicit_dates` are the full dates sources state as written
    (used for the actionable nearest-source-date hint)."""
    texts = []
    kept, _dropped = relevant_claims(rec or {})
    for s in kept:
        if isinstance(s, dict):
            texts.append(" ".join(str(s.get(f) or "") for f in
                                  ("url", "published", "title", "summary")))
        else:
            texts.append(str(s))
    if isinstance(parent_summ, dict):
        texts.append(chronology_parent_context(parent_summ))
    elif parent_summ:
        texts.append(str(parent_summ))
    full, explicit, frag_sources, years = set(), set(), [], set()
    for raw in texts:
        t = _chrono_norm_text(raw)
        if not t.strip():
            continue
        written = _chrono_full_dates(t)
        explicit |= written
        full |= written
        full |= _chrono_derived_dates(t)
        frag_sources.append((_chrono_bare_md(t), _chrono_years(t)))
        years |= _chrono_years(t)
    return full, explicit, frag_sources, years, texts


def _chrono_supported(ymd, full, frag_sources):
    if ymd in full:
        return True
    y, mo, d = ymd
    for frags, years in frag_sources:
        if (mo, d) in frags and (y in years or not years):
            return True
    return False


def _chrono_nearest(ymd, full):
    """Nearest supported source full date within 45 days, as (y, m, d) or None."""
    try:
        target = _dt.date(*ymd)
    except ValueError:
        return None
    best, best_delta = None, None
    for cand in full:
        try:
            delta = abs((_dt.date(*cand) - target).days)
        except ValueError:
            continue
        if best_delta is None or delta < best_delta:
            best, best_delta = cand, delta
    if best is not None and best_delta is not None and best_delta <= 45:
        return best
    return None


def _chrono_excerpt(sentence, limit=180):
    s = re.sub(r"\s+", " ", str(sentence or "")).strip()
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


def chronology_grounding_problems(out, rec, parent_summ=""):
    """Deterministic chronology-grounding gate (CASCADE-8).

    Returns stage1_chronology problem strings for every full day-month-year
    date in the visible AND blind dossier fields that has no support in the
    retained source inventory (with the design's normalization tolerances) and
    appends the nearest source date when one exists nearby. Years are NOT hard
    problems here (see chronology_advisory_years); no claim is ever pruned or
    rewritten by this gate."""
    full, explicit, frag_sources, _years, _texts = _chronology_support(
        rec, parent_summ)
    problems, seen = [], set()
    for field in _CHRONO_FIELDS:
        text = _chrono_norm_text((out or {}).get(field))
        if not text.strip():
            continue
        for sent in _chrono_sentences(text):
            for ymd in sorted(_chrono_full_dates(sent)):
                if _chrono_supported(ymd, full, frag_sources):
                    continue
                key = (field, ymd)
                if key in seen:
                    continue
                seen.add(key)
                msg = (f"stage1_chronology:{field}: unsupported date "
                       f"'{_chrono_fmt(*ymd)}' ({_chrono_excerpt(sent)})")
                near = _chrono_nearest(ymd, explicit or full)
                if near is not None:
                    msg += f"; nearest source date '{_chrono_fmt(*near)}'"
                problems.append(msg)
    return problems


def _chrono_mask_dates(text):
    """Replace full-date spans with equal-length spaces (index-stable) so the
    advisory year scan sees only years not already part of a checked date."""
    chars = list(text)
    spans = []
    for rx in (_DATE_DMY, _DATE_MDY, _DATE_ISO, _DATE_NUM):
        spans += [(m.start(), m.end()) for m in rx.finditer(text)]
    for start, end in spans:
        for i in range(start, min(end, len(chars))):
            chars[i] = " "
    return "".join(chars)


def _is_proper_noun_year(text, match):
    """True iff the year at `match` belongs to a proper name (statute /
    instrument / constitutional year, e.g. 'Equality Act 2010'), not a bare
    event date claim. Statutory cue tokens are checked in the 3 tokens before
    the year; otherwise the immediately preceding token must be a capitalized
    proper noun (not the sentence's first word, not a stopword, not a month)."""
    before = text[:match.start()]
    seg = re.split(r"(?<=[.!?])\s+", before)[-1].strip()
    if not seg:
        return False
    toks = re.findall(r"[A-Za-zÀ-ÿ0-9°’'\-\.]+", seg)
    if not toks:
        return False
    if any(_PROPER_YEAR_CUE.match(t) for t in toks[-3:]):
        return True
    last = toks[-1]
    return (len(toks) >= 2
            and last != toks[0]
            and len(last) >= 3
            and last[:1].isupper()
            and last.lower().strip(".") not in _NON_PROPER_CAP
            and last[:3].lower() not in _MONTH_NUM)


def chronology_advisory_years(out, rec, parent_summ=""):
    """Advisory-only year report (CASCADE-8): event years in the visible/blind
    fields with no year in the source inventory. Never a hard rejection:
    proper-noun instrument years ('Equality Act 2010'), decade plurals ('the
    mid-2010s') and years already part of a checked full date are never
    reported. Intended for sweep analysis, not for blocking a generation."""
    _full, _explicit, _frags, years, _texts = _chronology_support(
        rec, parent_summ)
    problems, seen = [], set()
    for field in _CHRONO_FIELDS:
        text = _chrono_norm_text((out or {}).get(field))
        if not text.strip():
            continue
        scan = _DECADE_RE.sub(lambda m: " " * len(m.group(0)),
                              _chrono_mask_dates(text))
        for m in _YEAR_TOKEN.finditer(scan):
            y = m.group(1)
            if int(y) in years or (field, y) in seen:
                continue
            if _is_proper_noun_year(scan, m):
                continue
            seen.add((field, y))
            a = max(0, m.start() - 60)
            b = min(len(text), m.end() + 60)
            problems.append(
                f"chronology_year_advisory:{field}: year '{y}' unsupported by "
                f"source inventory ({_chrono_excerpt(text[a:b], 140)})")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--who", required=True, help="country:ISO or ISO/Region")
    ap.add_argument("--apply", action="store_true", help="write into data files")
    args = ap.parse_args()
    C = json.loads((ROOT / "data" / "countries.json").read_text())
    A = json.loads((ROOT / "data" / "admin1.json").read_text())
    outdir = ROOT / "data" / "consolidate_out"; outdir.mkdir(exist_ok=True)
    who = args.who
    rec = parent = None
    if who.startswith("country:"):
        iso = who[8:]
        rec = C.get(iso)
    elif "/" in who:
        iso, nm = who.split("/", 1)
        rec = next((x for x in A.values()
                    if x.get("iso3") == iso and x.get("name") == nm), None)
        parent = C.get(iso)
    if not rec:
        sys.exit(f"not found: {who}")
    gate_passed = False
    for attempt in range(5):
        try:
            out = run(who, rec, parent.get("summary", "") if parent else "")
        except Exception as e:
            print(f"[retry {attempt+1}] {e}")
            time.sleep(5)
            continue
        # REAL BLIND GATE on every generation attempt (systematic 2026-10-06):
        # reject edit-narrative/jargon/vis-anon/generic-travel, then the blind
        # gate with auto-remediation; a failed attempt saves the output for
        # inspection and RETRIES the generation (nondeterministic output).
        problems = []
        for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
            if k in out and not valid_summary(out[k]):
                problems.append(f"{k} invalid")
        validate_output(out, problems)
        problems += chronology_grounding_problems(
            out, rec, chronology_parent_context(parent) if parent else "")
        if problems:
            # visible-vocabulary slips are mechanically repairable: map the
            # anonymisation vocab back to real names and re-check (the model
            # over-applies blind vocabulary to state-level visible text).
            if all("blind vocabulary in visible text" in p for p in problems):
                _deanon(out, rec.get("iso3", ""))
                problems2 = []
                for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
                    if k in out and not valid_summary(out[k]):
                        problems2.append(f"{k} invalid")
                validate_output(out, problems2)
                if not problems2:
                    problems = []
            else:
                print(f"[attempt {attempt+1}] content gate: {problems}; retrying")
                continue
        if problems:
            print(f"[attempt {attempt+1}] content gate: {problems}; retrying")
            continue
        import importlib.util as _ilu
        _s1 = _ilu.spec_from_file_location("cb", ROOT / "tools" / "check_blind.py")
        _cb = _ilu.module_from_spec(_s1); _s1.loader.exec_module(_cb)
        _s2 = _ilu.spec_from_file_location("fbg", ROOT / "tools" / "fix_blind_gate.py")
        _fbg = _ilu.module_from_spec(_s2); _s2.loader.exec_module(_fbg)
        _rec = {k: out.get(k) for k in ("summary", "tangentialFactors", "localsOnly",
                 "outOfScopeNotes", "blindSummary", "blindTangential",
                 "blindLocalsOnly", "blindOutOfScope")}
        if _cb.check(_rec, who):
            gate_passed = True
            break
        print(f"[attempt {attempt+1}] blind gate failed; running LLM-lane vocabulary remediation")
        from fix_blind_vocab_llm import fix_record as _llm_fix
        _kind = "region" if "/" in who else "country"
        for _pass in range(2):  # bounded remediation loop until the gate is clean
            _changes, _probs = _llm_fix(_kind, out)
            if _probs:
                print(f"[attempt {attempt+1}] remediation pass {_pass+1} rejected: {_probs}")
            for _k, _v in _changes.items():
                out[_k] = _v
            _rec2 = {k: out.get(k) for k in ("summary", "tangentialFactors", "localsOnly",
                     "outOfScopeNotes", "blindSummary", "blindTangential",
                     "blindLocalsOnly", "blindOutOfScope")}
            if _cb.check(_rec2, who):
                print(f"[attempt {attempt+1}] remediation pass {_pass+1} passed the blind gate")
                break
        # deterministic REDACTIONS (not rewrites): identifying figures/mottos are
        # dropped, never rephrased — the LLM lane handles all rephrasing
        for k in ("blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope"):
            if out.get(k):
                out[k] = re.sub(r"\b\d{2,3},\d{3}\s+(?:residents|people|inhabitants)\b",
                                "a small population", out[k])
                out[k] = re.sub(r"\bpopulation of (?:around |about |roughly )?\d{1,3}(?:,\d{3})+\b",
                                "a small population", out[k])
                out[k] = re.sub(r"[^.]*\bmotto\b[^.]*\.?", "", out[k])
        _rec = {k: out.get(k) for k in ("summary", "tangentialFactors", "localsOnly",
                 "outOfScopeNotes", "blindSummary", "blindTangential",
                 "blindLocalsOnly", "blindOutOfScope")}
        if _cb.check(_rec, who):
            print("[gate] remediation passed")
            gate_passed = True
            break
        rej = ROOT / "data" / "consolidate_out" / (who.replace(":", "_").replace("/", "_") + ".rejected.json")
        rej.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[attempt {attempt+1}] blind gate FAILS even after remediation; saved {rej.name}; retrying generation")
    if not gate_passed:
        print("validation problems: no generation passed the gates after retries")
        sys.exit(1)
    # validate + gate-relevant sanity
    problems = []
    for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes"):
        if k in out and not valid_summary(out[k]):
            problems.append(f"{k} invalid")
    if not validate_output(out, problems):
        pass  # problems already collected
    problems += chronology_grounding_problems(
        out, rec, chronology_parent_context(parent) if parent else "")
    if problems:
        print("validation problems:", problems)
        sys.exit(1)
    # REAL BLIND GATE: the consolidation's blind mirrors must pass
    # check_blind (banned vocabulary + state-leak). If they fail, run the
    # deterministic fixed-vocabulary remediation and re-check; only if it
    # STILL fails does the run reject. (Systematic fix 2026-10-06: the
    # automated ASM output leaked banned words and would have shipped.)
    import importlib.util as _ilu
    _s1 = _ilu.spec_from_file_location("cb", ROOT / "tools" / "check_blind.py")
    _cb = _ilu.module_from_spec(_s1); _s1.loader.exec_module(_cb)
    _s2 = _ilu.spec_from_file_location("fbg", ROOT / "tools" / "fix_blind_gate.py")
    _fbg = _ilu.module_from_spec(_s2); _s2.loader.exec_module(_fbg)
    _rec = {k: out.get(k) for k in ("summary", "tangentialFactors", "localsOnly",
             "outOfScopeNotes", "blindSummary", "blindTangential",
             "blindLocalsOnly", "blindOutOfScope")}
    _ok = _cb.check(_rec, who)
    if not _ok:
        print("[gate] output failed the blind gate pre-apply (should not happen after the retry loop)")
        sys.exit(1)
    fn = who.replace(":", "_").replace("/", "_")
    out["who"] = who
    path = outdir / f"{fn}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {path} | summary {len(out.get('summary',''))} chars "
          f"({out.get('summary','').count('<p')} <p>)")
    # BLIND SOURCE SUMMARIES: derived, not inherited. The generation prompt
    # cannot emit them (they mirror claims one per source), so derive them here
    # through the same substitution rules — gated like every other blind field.
    if args.apply and rec.get("sources"):
        claim_list = []
        for i, s in enumerate(rec["sources"]):
            if isinstance(s, dict) and (s.get("summary") or s.get('title')):
                # dead sources never derive a blind mirror either
                if DEAD_SOURCE.search(str(s.get('summary') or s.get('title'))):
                    continue
                # quarantined relevance sources never derive one either
                if _SR_ZERO_HIT and _SR_ZERO_HIT(s, _SR_KEEP_URLS(rec)):
                    continue
                # unverifiable sources (summary never verified) never
                # derive one either (CASCADE-7 quarantine; the source
                # stays in visible sources[])
                if _SR_ZERO_HIT and _SR.source_url(s) in _SR.unverifiable_verdict_urls(_SR.load_link_review_verdicts()):
                    continue
                claim_list.append(f"[{i}] {str(s.get('summary') or s.get('title'))[:400]}")
        if claim_list:
            # batched: long claim lists overflow the model output limit
            def derive_batch(batch):
                return call_llm(
                "You derive anonymised blind mirrors of source-claim summaries.",
                f"""Apply this fixed vocabulary to each claim summary below.
SUBSTITUTION TABLE for blind text:
- "territory"/"territories"/"dependency"/"island(s)"/"atoll"/"archipelago" -> "state/province(s)"
  (an INDEPENDENT COUNTRY self-refers as "the country");
- bare "states" meaning sub-divisions of the parent nation -> "state/provinces";
- "federal"/"federally" -> "national"/"nationally";
- "overseas"/"crown" (adjective)/"colonial" -> "historic-era" or anonymised;
- "kingdom"/"republic"/"commonwealth"/"empire" -> "the state" phrasing or "the country";
- oceans/seas/continents/regions ("Pacific","Atlantic","Caribbean","Europe","European",
  "Asia","African","Mediterranean","Balkans","Scandinavia","Latin America","the West",
  "northern/southern/eastern/western <region>") -> "the region"/"a neighbouring
  jurisdiction"/"the subregion";
- agency proper nouns: "Department of Justice"/"DOJ"/"attorney general" -> "the national
  justice department"; "SWS25" -> "an internal marking"; "Executive Order <n>" -> "an
  executive order"; FBI/TSA/CBP/ICE/BOP -> "a national law-enforcement agency" etc.;
- named comparison countries -> "a neighbouring jurisdiction";
- population figures ("11,000 people") -> "a small population"; mottos -> drop the clause.
Keep every fact, date, number, penalty. Same order, same count.

CLAIMS:
{chr(10).join(batch)}

Return ONLY JSON: {{"claims": ["blind text for claim 0", ...]}} — same length as the input list.""")
            merged = []
            for i in range(0, len(claim_list), 8):
                batch = claim_list[i:i + 8]
                b = derive_batch(batch)
                nl = b.get("claims")
                if isinstance(nl, list) and len(nl) == len(batch):
                    merged += [str(x) for x in nl]
                else:
                    merged = []
                    break
            if merged and len(merged) == len(claim_list):
                out["blindSourceSummaries"] = merged
            _rec = {k: out.get(k) for k in ("summary", "tangentialFactors", "localsOnly",
                     "outOfScopeNotes", "blindSummary", "blindTangential",
                     "blindLocalsOnly", "blindOutOfScope", "blindSourceSummaries")}
            if not _cb.check(_rec, who):
                print("[gate] blindSourceSummaries failed; LLM remediation")
                from fix_blind_vocab_llm import fix_record as _vf
                try:
                    changes, _p = _vf(_kind, out)
                except Exception as _e:
                    print(f"[gate] remediation error: {str(_e)[:120]}")
                    changes = {}
                for k2, v in (changes or {}).items():
                    out[k2] = v

    # displaySummary is a derived display variant: it must never outlive the
    # summary it was derived from (NH 2026-10-16: popup showed a pre-fix federal
    # essay because displaySummary survived the summary rewrite)
    out.pop("displaySummary", None)
    if args.apply:
        # LOCKED READ-MODIFY-WRITE: concurrent children must never clobber
        # each other's records (2026-10-06 race fix — each child re-reads the
        # data file under an exclusive lock and writes atomically).
        import fcntl
        with open(ROOT / "data" / ".apply.lock", "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                if who.startswith("country:"):
                    pth = ROOT / "data" / "countries.json"
                    D = json.loads(pth.read_text())
                    tgt = D[iso]
                else:
                    pth = ROOT / "data" / "admin1.json"
                    D = json.loads(pth.read_text())
                    tgt = next(x for x in D.values()
                               if x.get("iso3") == iso and x.get("name") == nm)
                for k in ("summary", "tangentialFactors", "localsOnly", "outOfScopeNotes",
                          "blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope"):
                    if out.get(k) is not None:
                        tgt[k] = out[k]
                # a display variant derived from an older summary must not survive it
                tgt.pop("displaySummary", None)
                tmp = pth.with_suffix(".tmp")
                tmp.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(pth)
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)
        print("applied to", who)
    return 0


if __name__ == "__main__":
    sys.exit(main())