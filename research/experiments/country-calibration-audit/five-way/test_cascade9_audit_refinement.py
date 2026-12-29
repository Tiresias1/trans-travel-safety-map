#!/usr/bin/env python3
"""Offline CASCADE-9 audit-precision/refinement regression tests.

Controls (all offline mocks; OPENROUTER_KEY=dummy only in the test command
environment; no network, no credentials, no data writes):
  1. Explicit report-date attributions ("as of <date> in <outlet>",
     "reported on <date>", "last updated <date>") never become blocking
     dateline hits; dateline-class concerns stay VISIBLE as advisory
     entries for later evidence adjudication (never dropped).
  2. Structured-published and month-precision (date-only) edge cases are
     annotated, advisory, non-blocking.
  3. Conservative exact-normalized-quote restatement dedup with
     order-independent group blocking recall/counts; distinct same-date,
     same-kind, same-source claims stay independent and visible.
  4. Missouri-shaped blocking recall: factual-error kinds still block with
     verified quotes; quote verification is NOT weakened for them.
  5. Provider-truncated replies (raw finish_reason "length", or usage
     output_tokens at the adapter ceiling when no finish_reason is
     reported) are never accepted as clean -- even when parseable; one
     bounded retry and full cost accounting are preserved.
  6. Bounded adapter settings (unchanged 12,000-token hard ceiling, well
     below the 24,000 generation lane) with minimal reasoning because
     reasoning tokens share max_tokens; concise bounded prompt instructions
     (most-material-first cap, attribution exceptions, shortest verbatim
     complete event/actor/date evidence clauses, complete final JSON only),
     with no real-unit names in the production prompt.
  7. unsupported_date with an explicit empty source_quote stays visible,
     unverified and non-blocking (a documented residual recall limitation),
     never clean; missing or mistyped source evidence is invalid instead.
  8. Provider reasoning-token usage is surfaced for diagnosis, and the
     600-character evidence-excerpt storage bound does not weaken verbatim
     verification or blocking recall.
Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade9_audit_refinement.py -q
"""
from __future__ import annotations
import json, sys, unittest
from unittest import mock
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import dossier_quality_cascade as C
import consolidate_record as CR
import chronology_sweep as S
import provider_models as PM


def _usable_verdict(url):
    return {"url": url, "keep": True, "on_topic": True,
            "context_only": False, "rewritten_summary": "Synthetic usable text",
            "text_truncated": False, "note": "", "model": "mock",
            "spend": None}


_TEST_VERDICT_URLS = ["https://example.org/a","https://example.org/times/challenges"]
_ORIGINAL_AUDIT_VERDICT_MAP = None


def setUpModule():
    global _ORIGINAL_AUDIT_VERDICT_MAP
    _ORIGINAL_AUDIT_VERDICT_MAP = C._audit_verdict_map
    C._audit_verdict_map = lambda: {
        url: _usable_verdict(url) for url in _TEST_VERDICT_URLS}


def tearDownModule():
    C._audit_verdict_map = _ORIGINAL_AUDIT_VERDICT_MAP


def _src(summary, url="https://example.org/a", published=None, title="Report"):
    d = {"url": url, "title": title, "summary": summary}
    if published is not None:
        d["published"] = published
    return d


def _rec(*sources, name="Testland Province", iso3="TST", rid="ridR"):
    return {"name": name, "iso3": iso3, "rec_id": rid, "sources": list(sources)}


def _out(summary="", **kw):
    base = {
        "summary": summary or "<p>Transgender policy is otherwise unremarkable.</p>",
        "tangentialFactors": "<p>Regional context without dated claims.</p>",
        "localsOnly": "<p>Local practice without dated claims.</p>",
        "outOfScopeNotes": "<p>No conflicting dates noted.</p>",
        "blindSummary": "<p>A regional rule applies to visitors.</p>",
        "blindTangential": "<p>Regional context for visitors.</p>",
        "blindLocalsOnly": "<p>Local practice for visitors.</p>",
        "blindOutOfScope": "<p>No conflicting dates noted.</p>",
    }
    base.update(kw)
    return base


def _stub(content, cost="0.001", finish_reason=None, output_tokens=1,
          reasoning_tokens=None):
    choice = {"message": {"content": content}}
    if finish_reason is not None:
        choice["finish_reason"] = finish_reason
    usage = {"cost_usd": cost, "input_tokens": 1,
             "output_tokens": output_tokens}
    if reasoning_tokens is not None:
        usage["reasoning_tokens"] = reasoning_tokens
    return {"raw_response": json.dumps({"choices": [choice]}),
            "usage": usage}


class _AuditStub:
    """Context manager replacing C.PM.call_chronology_audit with a scripted
    stub (offline mock; no network)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __enter__(self):
        def fake(_m, _s, user):
            self.calls.append(user)
            r = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
            if isinstance(r, Exception):
                raise r
            return r
        self._orig = C.PM.call_chronology_audit
        C.PM.call_chronology_audit = fake
        return self

    def __exit__(self, *exc):
        C.PM.call_chronology_audit = self._orig
        return False


def _run_audit(out, rec, replies, parent_ctx="", verdicts=None,
               parent_rec=None):
    costs, info = [], {}
    with _AuditStub(replies) as pv:
        vs = C.chronology_audit_violations(
            out, rec, costs.append, info, parent_ctx,
            verdicts=verdicts, parent_rec=parent_rec)
    return vs, info, costs, pv


# ---- Missouri-shaped control fixture (TEST/CONTROL only) ----
_QUOTE_MO = ("A judge denied a preliminary injunction on 29 August 2023, so "
             "the statute took effect on schedule.")
_MO_REC = _rec(
    _src("Transgender care: PBS NewsHour report (29 August 2023, St Louis): "
         "the Act took effect 28 August 2023."),
    _src("Transgender care: trial ruling on 25 November 2024 upheld the law; "
         "counsel said they would appeal."),
    _src("Transgender care: state supreme court affirmed on 13 January 2026."),
    name="Control Province", iso3="CTL", rid="MOCTL9R")
_MO_OUT = _out("<p>Transgender care policy: the Act took effect on 28 August 2023. "
               + _QUOTE_MO +
               " After the 13 January 2026 affirmance, counsel said they would appeal.</p>")
_QUOTE_MO_LATER = ("The injunction was denied immediately before the statute "
                   "took effect on 29 August 2023.")
_PROBE1_UNVERIFIED_QUOTE = _QUOTE_MO.replace("schedule.", "schedule XYSPOISON")


def _probe1_out():
    return _out("<p>Transgender care policy: the Act took effect on 28 August 2023. "
                + _QUOTE_MO + "</p>",
                outOfScopeNotes="<p>" + _QUOTE_MO_LATER + "</p>")


def _probe1_reply():
    # Review Probe 1: these different quotes share the legacy dedup key
    # (kind + date keys + source_index), but only the later quote verifies.
    return json.dumps({"violations": [
        {"field": "summary", "quote": _PROBE1_UNVERIFIED_QUOTE,
         "source_index": 0,
         "source_quote": "the Act took effect 28 August 2023",
         "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        {"field": "outOfScopeNotes", "quote": _QUOTE_MO_LATER,
         "source_index": 0,
         "source_quote": "the Act took effect 28 August 2023",
         "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
    ]})


class TestReportAttributionAdvisory(unittest.TestCase):
    def test_as_of_outlet_attribution_never_blocking_but_visible(self):
        quote = ("Trans activists were still mapping remaining challenges "
                 "as of 4 May 2021 in the Example Times.")
        rec = _rec(_src("Transgender rights: Example Times (4 May 2021): "
                        "activists map remaining challenges.",
                        url="https://example.org/times/challenges"))
        out = _out("<p>" + quote + "</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": "Example Times (4 May 2021): activists map remaining challenges",
            "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(len(vs), 1)  # visible, not dropped
        v = vs[0]
        # quotes still verify verbatim -- precision comes from kind gating,
        # not from weakened quote verification
        self.assertTrue(v["quote_verified"])
        self.assertTrue(v["source_quote_verified"])
        self.assertFalse(v["blocking"])
        self.assertTrue(v["advisory"])
        self.assertEqual(v["advisory_reason"], "report_date_attribution")
        self.assertEqual(info["n_blocking"], 0)
        self.assertEqual(info["n_advisory"], 1)

    def test_attribution_phrasings_annotated(self):
        rec = _rec(_src("Transgender rights: Example Times (4 May 2021): "
                        "activists map remaining challenges."))
        _lines, texts, provenance = C._chronology_inventory(rec)
        prose = " ".join([
            "Activists mapped challenges as of 4 May 2021 in the Example Times.",
            "The rule was reported on 8 January 2026 by the Example Times.",
            "The guidance was last updated 12 March 2026.",
        ])
        entries = [
            {"field": "summary", "quote": "Activists mapped challenges as of 4 May 2021 in the Example Times.",
             "source_index": 0, "source_quote": "activists map remaining challenges",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary", "quote": "The rule was reported on 8 January 2026 by the Example Times.",
             "source_index": 0, "source_quote": "activists map remaining challenges",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary", "quote": "The guidance was last updated 12 March 2026.",
             "source_index": 0, "source_quote": "activists map remaining challenges",
             "kind": "dateline_only_unattributed", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]
        vs = C._accept_chronology_audit(
            entries, texts, prose, provenance=provenance)
        self.assertEqual(len(vs), 3)
        for v in vs:
            self.assertFalse(v["blocking"])
            self.assertTrue(v["advisory"])
            self.assertEqual(v["advisory_reason"], "report_date_attribution")


class TestStructuredPublishedEdge(unittest.TestCase):
    def test_date_equal_to_structured_published_advisory_annotated(self):
        quote = "On 29 May 2018 the court awarded seven transgender inmates damages."
        rec = _rec(_src("Transgender care: Example Daily (29 May 2018): the court "
                        "awarded seven inmates damages.",
                        published="2018-05-29"))
        out = _out("<p>" + quote + "</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": "the court awarded seven inmates damages",
            "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(len(vs), 1)
        v = vs[0]
        self.assertTrue(v["quote_verified"])
        self.assertTrue(v["source_quote_verified"])
        self.assertFalse(v["blocking"])
        self.assertTrue(v["advisory"])
        self.assertEqual(v["advisory_reason"], "matches_structured_published")


class TestDateOnlyPrecisionAdvisory(unittest.TestCase):
    def test_month_precision_dateline_only_stays_visible_advisory(self):
        quote = ("In July 2026 the tribunal applied the discrimination "
                 "aggravating circumstance for the first time.")
        rec = _rec(_src("Transgender rights: Example Daily (July 2026): the tribunal "
                        "applied the discrimination aggravating circumstance for "
                        "the first time."))
        out = _out("<p>" + quote + "</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
             "source_quote": "the tribunal applied the discrimination aggravating circumstance for the first time",
            "kind": "dateline_only_unattributed", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(len(vs), 1)  # NOT silently dropped
        v = vs[0]
        self.assertFalse(v["blocking"])
        self.assertTrue(v["advisory"])
        self.assertEqual(v["advisory_reason"], "dateline_only_unsupported_precision")
        self.assertEqual(info["n_advisory"], 1)
        self.assertEqual(info["n_blocking"], 0)


class TestDuplicateRestatementControl(unittest.TestCase):
    def test_cross_field_restatement_deduped_distinct_kind_kept(self):
        q1 = ("In July 2026 the tribunal applied the discrimination "
              "aggravating circumstance for the first time.")
        rec = _rec(_src("Transgender rights: Example Daily (July 2026): the tribunal "
                        "applied the discrimination aggravating circumstance for "
                        "the first time; the defendant was fined EUR 300."))
        # Exact normalized quote text repeated in another field is a true
        # restatement even though the legacy key also included only dates.
        out = _out("<p>" + q1 + "</p>", outOfScopeNotes="<p>" + q1 + "</p>")
        reply = json.dumps({"violations": [
            {"field": "summary", "quote": q1, "source_index": 0,
             "source_quote": "the tribunal applied the discrimination aggravating circumstance",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "outOfScopeNotes", "quote": q1, "source_index": 0,
             "source_quote": "the tribunal applied the discrimination aggravating circumstance",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary", "quote": q1, "source_index": 0,
             "source_quote": "the tribunal applied the discrimination aggravating circumstance",
             "kind": "unsupported_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(len(vs), 3)  # nothing dropped
        primary, dup, distinct = vs
        self.assertNotIn("duplicate_of", primary)
        self.assertEqual(dup.get("duplicate_of"), 0)
        self.assertFalse(dup["blocking"])
        # a different kind on the same quote is a DISTINCT defect
        self.assertNotIn("duplicate_of", distinct)
        self.assertEqual(distinct["kind"], "unsupported_date")

    def test_distinct_same_date_same_kind_claims_not_deduped(self):
        q1 = ("In July 2026 the tribunal applied the discrimination "
              "aggravating circumstance for the first time.")
        q2 = ("The documented outcomes include the tribunal fine of "
              "EUR 300 (July 2026) and the earlier ruling.")
        rec = _rec(_src("Transgender rights: Example Daily (July 2026): the tribunal "
                        "applied the discrimination aggravating circumstance for "
                        "the first time; the defendant was fined EUR 300."))
        out = _out("<p>" + q1 + "</p>", outOfScopeNotes="<p>" + q2 + "</p>")
        reply = json.dumps({"violations": [
            {"field": "summary", "quote": q1, "source_index": 0,
             "source_quote": "the tribunal applied the discrimination aggravating circumstance",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "outOfScopeNotes", "quote": q2, "source_index": 0,
             "source_quote": "the defendant was fined EUR 300",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(len(vs), 2)
        self.assertEqual(C._audit_date_keys(q1), C._audit_date_keys(q2))
        for v in vs:
            self.assertNotIn("duplicate_of", v)
            self.assertTrue(v["quote_verified"])
            self.assertTrue(v["source_quote_verified"])
            self.assertTrue(v["advisory"])
        self.assertEqual(info["n_advisory"], 2)

    def test_date_less_entries_never_deduplicated(self):
        rec = _rec(_src("Transgender rights: a dissertation cites a newspaper "
                        "report of a court award."))
        _lines, texts, provenance = C._chronology_inventory(rec)
        prose = ("It also cites the court award, recording strip searches. "
                 "It also cites the court award, recording showering privacy.")
        entries = [
            {"field": "summary",
             "quote": "It also cites the court award, recording strip searches.",
             "source_index": 0, "source_quote": "a dissertation cites a newspaper report of a court award",
             "kind": "attribution_drift", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "outOfScopeNotes",
             "quote": "It also cites the court award, recording showering privacy.",
             "source_index": 0, "source_quote": "a dissertation cites a newspaper report of a court award",
             "kind": "attribution_drift", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]
        vs = C._accept_chronology_audit(
            entries, texts, prose, provenance=provenance)
        self.assertEqual(len(vs), 2)
        for v in vs:
            self.assertNotIn("duplicate_of", v)
            # distinct factual-error findings keep their blocking status
            self.assertTrue(v["blocking"])


class TestMissouriShapedBlockingRecall(unittest.TestCase):
    def test_factual_error_kinds_still_block_with_verified_quotes(self):
        reply = json.dumps({"violations": [
            {"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
             "source_quote": "the Act took effect 28 August 2023",
             "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary",
             "quote": "After the 13 January 2026 affirmance, counsel said they would appeal.",
             "source_index": 1,
             "source_quote": "counsel said they would appeal",
             "kind": "attribution_drift", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
             "source_quote": "PBS NewsHour report (29 August 2023, St Louis)",
             "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]})
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(len(vs), 3)
        blocking = [v for v in vs if v["blocking"]]
        kinds = {v["kind"] for v in blocking}
        self.assertIn("ordering_inverted", kinds)
        self.assertIn("attribution_drift", kinds)
        for v in blocking:
            self.assertIn(v["kind"], C.AUDIT_BLOCKING_KINDS)
            self.assertTrue(v["quote_verified"])
            self.assertTrue(v["source_quote_verified"])
        # the dateline-class hit on the same sentence is advisory only
        dl = [v for v in vs if v["kind"] == "dateline_as_event_date"]
        self.assertEqual(len(dl), 1)
        self.assertFalse(dl[0]["blocking"])
        self.assertTrue(dl[0]["advisory"])
        self.assertGreaterEqual(info["n_blocking"], 2)

    def test_quote_verification_not_weakened_for_factual_kinds(self):
        # same ordering_inverted claim but a NON-verbatim source quote must
        # not block (verification unchanged for factual-error kinds)
        reply = json.dumps({"violations": [
            {"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
             "source_quote": "the Act took effect 27 August 2023",
             "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(len(vs), 1)
        self.assertFalse(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])
        self.assertEqual(info["n_blocking"], 0)

    def _exact_restatement_reply(self, source_quotes):
        return json.dumps({"violations": [
            {"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
             "source_quote": source_quote, "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
            for source_quote in source_quotes
        ]})

    def test_exact_blocking_restatement_deduped_counted_once(self):
        good = "the Act took effect 28 August 2023"
        reply = self._exact_restatement_reply([good, good])
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(len(vs), 2)
        self.assertTrue(vs[0]["blocking"])
        self.assertNotIn("duplicate_of", vs[0])
        self.assertEqual(vs[1].get("duplicate_of"), 0)
        self.assertTrue(vs[1]["quote_verified"])
        self.assertTrue(vs[1]["source_quote_verified"])
        self.assertFalse(vs[1]["blocking"])  # no blocking-count inflation
        self.assertEqual(info["n_blocking"], 1)
        self.assertEqual(sum(v["blocking"] for v in vs), 1)

    def test_unverified_then_verified_exact_restatement_recalls_group(self):
        bad = "the Act took effect 27 August 2023"
        good = "the Act took effect 28 August 2023"
        reply = self._exact_restatement_reply([bad, good])
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(len(vs), 2)
        self.assertFalse(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])
        self.assertNotIn("duplicate_of", vs[0])
        self.assertTrue(vs[1]["quote_verified"])
        self.assertTrue(vs[1]["source_quote_verified"])
        self.assertTrue(vs[1]["blocking"])  # the only verified member survives
        self.assertEqual(vs[1].get("duplicate_of"), 0)
        self.assertEqual(info["n_blocking"], 1)
        self.assertEqual(sum(v["blocking"] for v in vs), 1)

    def test_verified_then_unverified_exact_restatement_counted_once(self):
        bad = "the Act took effect 27 August 2023"
        good = "the Act took effect 28 August 2023"
        reply = self._exact_restatement_reply([good, bad])
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(len(vs), 2)
        self.assertTrue(vs[0]["blocking"])
        self.assertNotIn("duplicate_of", vs[0])
        self.assertFalse(vs[1]["source_quote_verified"])
        self.assertFalse(vs[1]["blocking"])
        self.assertEqual(vs[1].get("duplicate_of"), 0)
        self.assertEqual(info["n_blocking"], 1)
        self.assertEqual(sum(v["blocking"] for v in vs), 1)

    def test_three_entry_restatement_group_counts_one_in_any_order(self):
        bad = "the Act took effect 27 August 2023"
        good = "the Act took effect 28 August 2023"
        cases = [
            ("verified_first", [good, bad, good], 0),
            ("verified_middle", [bad, good, good], 1),
            ("verified_last", [bad, bad, good], 2),
        ]
        for label, source_quotes, expected_blocking_index in cases:
            with self.subTest(label=label):
                reply = self._exact_restatement_reply(source_quotes)
                vs, info, costs, pv = _run_audit(
                    _MO_OUT, _MO_REC, [_stub(reply)])
                self.assertEqual(len(vs), 3)
                self.assertEqual(
                    [v.get("duplicate_of") for v in vs], [None, 0, 0])
                self.assertEqual(
                    [i for i, v in enumerate(vs) if v["blocking"]],
                    [expected_blocking_index])
                self.assertEqual(info["n_blocking"], 1)
                self.assertEqual(sum(v["blocking"] for v in vs), 1)
                self.assertEqual(
                    [v["source_quote_verified"] for v in vs],
                    [q == good for q in source_quotes])
                for v in vs:
                    self.assertTrue(v["quote_verified"])

    def test_distinct_same_date_verified_claims_each_block(self):
        good = "the Act took effect 28 August 2023"
        reply = json.dumps({"violations": [
            {"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
             "source_quote": good, "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "outOfScopeNotes", "quote": _QUOTE_MO_LATER,
             "source_index": 0, "source_quote": good,
             "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]})
        vs, info, costs, pv = _run_audit(
            _probe1_out(), _MO_REC, [_stub(reply)])
        self.assertEqual(len(vs), 2)
        self.assertEqual(C._audit_date_keys(_QUOTE_MO),
                         C._audit_date_keys(_QUOTE_MO_LATER))
        for v in vs:
            self.assertNotIn("duplicate_of", v)
            self.assertTrue(v["quote_verified"])
            self.assertTrue(v["source_quote_verified"])
            self.assertTrue(v["blocking"])
        self.assertEqual(info["n_blocking"], 2)
        self.assertEqual(sum(v["blocking"] for v in vs), 2)

    def test_probe1_unverified_first_verified_later_same_legacy_key(self):
        vs, info, costs, pv = _run_audit(
            _probe1_out(), _MO_REC, [_stub(_probe1_reply())])
        self.assertEqual(len(vs), 2)
        first, second = vs
        self.assertEqual(first["kind"], second["kind"])
        self.assertEqual(first["source_index"], second["source_index"])
        self.assertEqual(C._audit_date_keys(first["quote"]),
                         C._audit_date_keys(second["quote"]))
        self.assertFalse(first["quote_verified"])
        self.assertFalse(first["blocking"])
        self.assertTrue(second["quote_verified"])
        self.assertTrue(second["source_quote_verified"])
        self.assertTrue(second["blocking"])
        # Conservative exact-text dedup keeps these different claims distinct.
        self.assertNotIn("duplicate_of", second)
        self.assertEqual(info["n_blocking"], 1)
        correction = C.build_grounding_correction(
            [], [v for v in vs if v["blocking"]])
        self.assertIn(_QUOTE_MO_LATER, correction)
        self.assertNotIn(_PROBE1_UNVERIFIED_QUOTE, correction)

    def test_probe1_verified_later_entry_routes_process_record_retry(self):
        writes, calls = [], []
        replies = [
            _stub(json.dumps(_probe1_out())),
            _stub(_probe1_reply()),
            RuntimeError("offline retry stop"),
        ]

        def fake(kind):
            def call(_m, _s, _user):
                calls.append(kind)
                reply = replies[len(calls) - 1]
                if isinstance(reply, Exception):
                    raise reply
                return reply
            return call

        rec = dict(_MO_REC)
        parent = {"name": "Control Country", "iso3": "CTL",
                  "summary": "<p>National framework.</p>",
                  "sources": [_src("National law took effect 28 August 2023.")]}
        env = dict(
            FORCED_SUFFIX="cascade9", AUDIT_REQUIRED=True,
            FORCED_MAX_USD=Decimal("10"), CASCADE3=False, CASCADE4=False,
            CASCADE5=False, CASCADE6=False, CASCADE7=False, CASCADE8=False,
            CASCADE9=True,
            derive_blind_source_summaries=lambda r, acc: (
                ["A regional source summary without names."], {"status": "ok"}),
            check_blind_problems=lambda out, kind, rid: [],
            apply_write=lambda kind, rid, out: writes.append((kind, rid, out)))
        with mock.patch.multiple(C, **env), \
                mock.patch.object(C.PM, "call_v4_cascade", fake("gen")), \
                mock.patch.object(C.PM, "call_chronology_audit", fake("audit")):
            e, total = C.process_record(
                rec, "admin1", "MOCTL9R",
                {"verdict": "genuine", "parsed": {"confidence": 0.9}},
                {"CTL": parent}, {"MOCTL9R": dict(rec)}, Decimal("0"))
        self.assertEqual(calls, ["gen", "audit", "gen"])
        self.assertEqual(writes, [])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        self.assertEqual(e["chronology_retry"]["trigger"], "chronology_audit")
        stored = e["chronology_audit_violations"]
        self.assertEqual([v["blocking"] for v in stored], [False, True])
        self.assertTrue(any(_QUOTE_MO_LATER in str(p) for p in e["problems"]))



class TestUnsupportedDateWithoutSourceQuote(unittest.TestCase):
    def test_visible_unverified_nonblocking_and_not_clean(self):
        quote = "On 29 August 2023 the tribunal denied access to the service."
        rec = _rec(_src("Transgender care: a rule applies without a date."))
        out = _out("<p>" + quote + "</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": None,
            "source_quote": "", "kind": "unsupported_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": False}]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(len(vs), 1)  # visible, not dropped
        self.assertTrue(vs[0]["quote_verified"])
        self.assertFalse(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])
        self.assertEqual(info["n_blocking"], 0)
        # Residual risk pinned by review Finding 2: this semantic lane cannot
        # block an unsupported date without a verbatim source excerpt. The
        # deterministic gate is the separate backstop. The finding remains in
        # the sweep's nonblocking-findings bucket, NOT in the clean bucket.
        summary = S._audit_summary(
            [{"info": info, "violations": vs}], Decimal("0.001"))
        self.assertEqual(summary["counts"]["clean"], 0)
        self.assertEqual(summary["counts"]["advisory_only"], 1)
        self.assertEqual(summary["counts"]["violations"], 0)
        self.assertEqual(summary["n_blocking_records"], 0)


class TestFragmentaryFactualEvidence(unittest.TestCase):
    """Short/date-only factual evidence fails the attempt, not the record silently."""

    def _synthetic(self):
        rec = _rec(_src("Transgender care: the rule applied in 2023."),
                   name="Synthetic Country", iso3="SYN", rid="SYN9R")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        quote = "Transgender care: the rule applied in 2024."
        return rec, out, quote

    def _synthetic_reply(self, source_quote):
        _rec, _out, quote = self._synthetic()
        return json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": source_quote, "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})

    def test_short_exact_source_quote_retries_then_clean_recovers(self):
        rec, out, _quote = self._synthetic()
        replies = [_stub(self._synthetic_reply("2023")),
                   _stub('{"violations": []}')]
        vs, info, costs, pv = _run_audit(out, rec, replies)
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 2)
        self.assertTrue(info["retried"])
        self.assertNotIn("evidence_invalid", info)
        self.assertEqual(len(pv.calls), 2)  # exactly one bounded retry
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])

    def test_short_exact_source_quote_repeated_is_nonclean(self):
        rec, out, _quote = self._synthetic()
        reply = self._synthetic_reply("2023")
        vs, info, costs, pv = _run_audit(
            out, rec, [_stub(reply), _stub(reply)])
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "malformed_reply")
        self.assertEqual(info["status"], "malformed_reply:evidence_invalid")
        self.assertEqual(info["attempts"], 2)
        self.assertEqual(len(pv.calls), 2)
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])
        self.assertEqual(info["evidence_invalid"][0]["reasons"],
                         ["source_quote_fragment"])
        self.assertEqual(C.audit_status_category(info), "malformed_reply")



    def test_full_date_only_source_quote_repeated_is_nonclean(self):
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE_MO, "source_index": 0,
            "source_quote": "28 August 2023", "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": False}]})
        vs, info, costs, pv = _run_audit(
            _MO_OUT, _MO_REC, [_stub(reply), _stub(reply)])
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "malformed_reply")
        self.assertEqual(info["status"], "malformed_reply:evidence_invalid")
        self.assertEqual(info["attempts"], 2)
        self.assertEqual(info["evidence_invalid"][0]["reasons"],
                         ["source_evidence_incomplete"])

    def test_full_date_only_dossier_quote_repeated_is_nonclean(self):
        quote = "29 August 2023"
        out = _out("<p>" + quote + "</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": "the Act took effect 28 August 2023",
            "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": False, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(
            out, _MO_REC, [_stub(reply), _stub(reply)])
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "malformed_reply")
        self.assertEqual(info["status"], "malformed_reply:evidence_invalid")
        self.assertEqual(info["evidence_invalid"][0]["reasons"],
                         ["dossier_evidence_incomplete"])

    def test_fragment_verification_flags_preserve_full_string_checks(self):
        _lines, texts, provenance = C._chronology_inventory(_MO_REC)
        prose = " ".join(str(_MO_OUT[k]) for k in C.VISIBLE_FIELDS)
        invalid = []
        vs = C._accept_chronology_audit(
            [{"field": "summary", "quote": _QUOTE_MO, "source_index": 0,
              "source_quote": "28 August 2023", "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": False}],
            texts, prose, invalid_evidence=invalid, provenance=provenance)
        self.assertEqual(len(invalid), 1)
        self.assertTrue(vs[0]["quote_verified"])
        self.assertTrue(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])
        self.assertEqual(vs[0]["evidence_invalid"], ["source_evidence_incomplete"])

        invalid = []
        vs = C._accept_chronology_audit(
            [{"field": "summary", "quote": "29 August 2023", "source_index": 0,
              "source_quote": "the Act took effect 28 August 2023",
              "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": False, "source_evidence_complete": True}],
            texts, "Before 29 August 2023 after", invalid_evidence=invalid,
            provenance=provenance)
        self.assertEqual(len(invalid), 1)
        self.assertTrue(vs[0]["quote_verified"])
        self.assertTrue(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])
        self.assertEqual(vs[0]["evidence_invalid"], ["dossier_evidence_incomplete"])

    def test_advisory_short_fragment_is_not_reclassified(self):
        rec = _rec(_src("Transgender care: a report from 2023."))
        out = _out("<p>2023</p>")
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": "2023", "source_index": 0,
            "source_quote": "2023", "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(out, rec, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 1)
        self.assertEqual(len(vs), 1)
        self.assertTrue(vs[0]["advisory"])
        self.assertFalse(vs[0]["blocking"])
        self.assertEqual(info["n_advisory"], 1)

    def test_long_nonverbatim_factual_accusation_is_not_reclassified(self):
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE_MO, "source_index": 0,
            "source_quote": "the Act took effect 27 August 2023",
            "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 1)
        self.assertEqual(len(vs), 1)
        self.assertFalse(vs[0]["source_quote_verified"])
        self.assertFalse(vs[0]["blocking"])

    def test_full_context_missouri_shape_still_blocks_without_retry(self):
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE_MO, "source_index": 0,
            "source_quote": "the Act took effect 28 August 2023",
            "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, [_stub(reply)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 1)
        self.assertEqual(info["n_blocking"], 1)
        self.assertEqual(len(vs), 1)
        self.assertTrue(vs[0]["quote_verified"])
        self.assertTrue(vs[0]["source_quote_verified"])
        self.assertTrue(vs[0]["blocking"])
        self.assertNotIn("evidence_invalid", vs[0])


class TestAuditEvidenceSchemaAndAdvisoryConsistency(unittest.TestCase):
    """Schema and advisory checks are general, not review-fixture special cases."""

    def _accept(self, entries, source, prose):
        invalid = []
        rec = _rec(_src(source))
        _lines, texts, provenance = C._chronology_inventory(rec)
        vs = C._accept_chronology_audit(
            entries, texts, prose, invalid_evidence=invalid,
            provenance=provenance)
        return vs, invalid

    def test_source_quote_schema_and_residual_are_distinct(self):
        source = "Transgender care: the rule applied in 2023."
        prose = "Transgender care: the rule applied in 2024."
        cases = (
            ("missing", False, None, "source_quote_schema"),
            ("empty", True, "", "source_quote_fragment"),
            ("whitespace", True, " \t", "source_quote_fragment"),
            ("null", True, None, "source_quote_schema"),
            ("numeric", True, 2023, "source_quote_schema"),
            ("tag-only", True, "<b></b>", "source_quote_fragment"),
            ("entity-only", True, "&nbsp;", "source_quote_fragment"),
            ("normalized-empty", True, "<i> \t </i>", "source_quote_fragment"),
            ("short", True, "2023", "source_quote_fragment"),
        )
        kinds = ("date_contradicts_source", "ordering_inverted",
                 "attribution_drift", "unsupported_date")
        for kind in kinds:
            for marker, present, value, reason in cases:
                with self.subTest(kind=kind, marker=marker):
                    entry = {"field": "summary", "quote": prose,
                             "source_index": 0, "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                    if present:
                        entry["source_quote"] = value
                    if kind == "unsupported_date" and marker == "empty":
                        entry["source_evidence_complete"] = False
                    vs, invalid = self._accept([entry], source, prose)
                    if kind == "unsupported_date" and marker == "empty":
                        # The sole residual is an explicit empty string, not
                        # a missing/null/mistyped/whitespace source value.
                        self.assertEqual(invalid, [])
                        self.assertEqual(len(vs), 1)
                        self.assertTrue(vs[0]["quote_verified"])
                        self.assertFalse(vs[0]["source_quote_verified"])
                        self.assertFalse(vs[0]["blocking"])
                    else:
                        self.assertEqual(invalid[0]["reasons"], [reason])
                        self.assertFalse(vs[0]["blocking"])

    def test_nonverbatim_dossier_does_not_hide_source_fragment(self):
        source = "Transgender care: the rule applied in 2023."
        prose = "Transgender care: the rule applied in 2024."
        entry = {"field": "summary",
                 "quote": "Transgender care: the rule applied in 2025.",
                 "source_index": 0, "source_quote": "2023",
                 "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
        vs, invalid = self._accept([entry], source, prose)
        self.assertEqual(invalid[0]["reasons"], ["source_quote_fragment"])
        self.assertFalse(vs[0]["quote_verified"])
        self.assertFalse(vs[0]["blocking"])

    def test_advisory_date_consistency_covers_both_kinds(self):
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            with self.subTest(kind=kind, case="disjoint"):
                entry = {"field": "summary",
                         "quote": "The rule applied in 2024.",
                         "source_index": 0, "source_quote": "2023",
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept(
                    [entry], "Report 2023: the rule applied in 2023.",
                    "The rule applied in 2024.")
                self.assertEqual(invalid[0]["reasons"],
                                 ["advisory_date_mismatch"])
                self.assertTrue(vs[0]["advisory"])
                self.assertFalse(vs[0]["blocking"])
            with self.subTest(kind=kind, case="equal"):
                entry = {"field": "summary",
                         "quote": "The rule applied in 2023.",
                         "source_index": 0,
                         "source_quote": "the rule applied in 2023",
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept(
                    [entry], "Report 2023: the rule applied in 2023.",
                    "The rule applied in 2023.")
                self.assertEqual(invalid, [])
                self.assertTrue(vs[0]["advisory"])
                self.assertFalse(vs[0]["blocking"])
            with self.subTest(kind=kind, case="legitimate-short"):
                entry = {"field": "summary", "quote": "2023",
                         "source_index": 0, "source_quote": "2023",
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept([entry], "Report 2023.", "2023")
                self.assertEqual(invalid, [])
                self.assertTrue(vs[0]["advisory"])
                self.assertFalse(vs[0]["blocking"])

    def test_advisory_precision_overlap_remains_visible(self):
        entry = {"field": "summary",
                 "quote": "The rule applied on 29 August 2023.",
                 "source_index": 0,
                 "source_quote": "the rule applied in 2023",
                 "kind": "dateline_only_unattributed", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
        vs, invalid = self._accept(
            [entry], "Report 29 August 2023: the rule applied in 2023.",
            "The rule applied on 29 August 2023.")
        self.assertEqual(invalid, [])
        self.assertTrue(vs[0]["advisory"])
        self.assertFalse(vs[0]["blocking"])

    def test_mixed_precision_ranges_and_2040_for_both_advisories(self):
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            with self.subTest(kind=kind, case="mixed-dates-overlap"):
                entry = {"field": "summary",
                         "quote": "The rule applied in 2024.",
                         "source_index": 0,
                         "source_quote": ("The rule applied in 2024; "
                                          "reported on 3 March 2025."),
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept(
                    [entry],
                    "Report: The rule applied in 2024; reported on 3 March 2025.",
                    "The rule applied in 2024.")
                self.assertEqual(invalid, [])
                self.assertTrue(vs[0]["advisory"])
                self.assertFalse(vs[0]["blocking"])
            with self.subTest(kind=kind, case="range-intersection"):
                entry = {"field": "summary",
                         "quote": "The rule applied in 2024.",
                         "source_index": 0, "source_quote": "2023-2025",
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept(
                    [entry], "Report 2023-2025: the rule applied.",
                    "The rule applied in 2024.")
                self.assertEqual(invalid, [])
                self.assertTrue(vs[0]["advisory"])
            with self.subTest(kind=kind, case="year-2040-disjoint"):
                entry = {"field": "summary",
                         "quote": "The rule applied in 2024.",
                         "source_index": 0, "source_quote": "2040",
                         "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
                vs, invalid = self._accept(
                    [entry], "Report 2040: policy records reviewed in 2024.",
                    "The rule applied in 2024.")
                self.assertEqual(invalid[0]["reasons"],
                                 ["advisory_date_mismatch"])
                self.assertFalse(vs[0]["blocking"])

    def test_date_overlap_preserves_full_disjoint_and_open_range_semantics(self):
        self.assertEqual(C._audit_date_keys("2040"), {(2040, None, None)})
        self.assertEqual(C._audit_date_keys("1234"), set())
        self.assertEqual(C._audit_date_keys("1799"), set())
        self.assertEqual(C._audit_date_keys("1800"), {(1800, None, None)})
        self.assertEqual(C._audit_date_keys("2199"), {(2199, None, None)})
        self.assertEqual(C._audit_date_keys("2200"), set())
        self.assertFalse(C._audit_date_keys_overlap(
            C._audit_date_keys("3 March 2025"),
            C._audit_date_keys("4 March 2025")))
        self.assertTrue(C._audit_date_keys_overlap(
            C._audit_date_keys("2024"), C._audit_date_keys("2023-2025")))
        self.assertTrue(C._audit_date_keys_overlap(
            C._audit_date_keys("2024"),
            C._audit_date_keys("2023 through today")))
        self.assertFalse(C._audit_date_keys_overlap(
            C._audit_date_keys("2022"),
            C._audit_date_keys("2023 through today")))

    def test_reversed_and_ambiguous_ranges_are_unknown_intervals(self):
        reversed_keys = C._audit_date_keys("2025-2023")
        self.assertEqual(
            reversed_keys,
            {((2025, None, None), (2023, None, None))})
        self.assertNotEqual(reversed_keys, C._audit_date_keys("2023-2025"))
        for left, right in (("2024", "2025-2023"), ("2025-2023", "2024"),
                            ("2040", "2025-2023"), ("2025-2023", "2040")):
            with self.subTest(left=left, right=right):
                self.assertTrue(C._audit_date_keys_overlap(
                    C._audit_date_keys(left), C._audit_date_keys(right)))
        self.assertFalse(C._audit_date_keys_overlap(
            C._audit_date_keys("2024"), C._audit_date_keys("2025-2027")))
        self.assertFalse(C._audit_date_keys_overlap(
            C._audit_date_keys("2025-2027"), C._audit_date_keys("2024")))
        # Same-period mixed precision has no fabricated forward ordering.
        ambiguous = C._audit_date_keys("2024-03-01 to 2024")
        self.assertTrue(C._audit_date_keys_overlap(
            ambiguous, C._audit_date_keys("2040")))

    def test_reversed_range_restatement_dedup_is_deterministic(self):
        quote = "The rule applied in 2024."
        source = "Report 2025-2023: the rule applied."
        entries = [
            {"field": "summary", "quote": quote, "source_index": 0,
             "source_quote": "2025-2023", "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
            {"field": "summary", "quote": quote, "source_index": 0,
             "source_quote": "2025-2023", "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True},
        ]
        invalid = []
        vs = C._accept_chronology_audit(
            entries, [source], quote, invalid_evidence=invalid)
        self.assertEqual(invalid, [])
        self.assertEqual(len(vs), 2)
        self.assertNotIn("duplicate_of", vs[0])
        self.assertEqual(vs[1]["duplicate_of"], 0)
        self.assertTrue(all(v["advisory"] and not v["blocking"] for v in vs))

    def test_source_index_schema_and_indexed_verification(self):
        prose = "Transgender care: the rule applied in 2024."
        desired = "Transgender care: the rule applied in 2023."
        other = "Unrelated report."
        base = {"field": "summary", "quote": prose,
                "source_quote": "the rule applied in 2023",
                "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}

        def call(entry, sources):
            invalid = []
            rec = _rec(*[_src(source) for source in sources])
            _lines, texts, provenance = C._chronology_inventory(rec)
            vs = C._accept_chronology_audit(
                [entry], texts, prose, invalid_evidence=invalid,
                provenance=provenance)
            return vs[0], invalid

        for index in (0, 1):
            with self.subTest(case="valid-index", index=index):
                sources = [desired, other] if index == 0 else [other, desired]
                verified, invalid = call(dict(base, source_index=index), sources)
                self.assertEqual(invalid, [])
                self.assertTrue(verified["source_quote_verified"])
                self.assertTrue(verified["blocking"])
        with self.subTest(case="wrong-index-no-any-source-fallback"):
            verified, invalid = call(dict(base, source_index=0), [other, desired])
            self.assertEqual(invalid, [])
            self.assertFalse(verified["source_quote_verified"])
            self.assertFalse(verified["blocking"])
        bad_values = (None, True, 0.9, "1", {}, [])
        for value in bad_values:
            with self.subTest(case="bad-index-type", value=repr(value)):
                _verified, invalid = call(
                    dict(base, source_index=value), [other, desired])
                self.assertEqual(invalid[0]["reasons"], ["source_index_schema"])
        with self.subTest(case="missing-index"):
            _verified, invalid = call(dict(base), [other, desired])
            self.assertEqual(invalid[0]["reasons"], ["source_index_schema"])
        for value in (-1, 2, 99):
            with self.subTest(case="out-of-range", value=value):
                _verified, invalid = call(
                    dict(base, source_index=value), [other, desired])
                self.assertEqual(invalid[0]["reasons"], ["source_index_range"])
        with self.subTest(case="unsupported-null-empty-residual"):
            residual = dict(base, kind="unsupported_date", source_index=None,
                            source_quote="", source_evidence_complete=False)
            verified, invalid = call(residual, [other, desired])
            self.assertEqual(invalid, [])
            self.assertFalse(verified["source_quote_verified"])
            self.assertFalse(verified["blocking"])

    def test_unknown_kind_and_malformed_schema_invalidate(self):
        source = "Transgender care: the rule applied in 2023."
        prose = "Transgender care: the rule applied in 2024."
        valid = {"field": "summary", "quote": prose, "source_index": 0,
                 "source_quote": "the rule applied in 2023",
                 "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}
        cases = (
            ("entry", ["not an object"], "entry_schema"),
            ("field", [dict(valid, field="unknown")], "field_schema"),
            ("kind", [dict(valid, kind=None)], "kind_schema"),
            ("unknown", [dict(valid, kind="new_kind")], "unknown_kind"),
            ("quote", [dict(valid, quote="")], "dossier_quote_fragment"),
        )
        for marker, entries, reason in cases:
            with self.subTest(marker=marker):
                vs, invalid = self._accept(entries, source, prose)
                self.assertEqual(invalid[0]["reasons"], [reason])
                self.assertTrue(all(not v["blocking"] for v in vs))

    def test_sentence_initial_complete_clause_retry_recovers(self):
        rec = _rec(_src("Transgender care: Effective 3 March 2020."),
                   name="Synthetic Country", iso3="SYN", rid="SYN9R")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        good = json.dumps({"violations": [{
            "field": "summary",
            "quote": "Transgender care: the rule applied in 2024.",
            "source_index": 0, "source_quote": "Effective 3 March 2020",
            "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        bad = json.dumps({"violations": [{
            "field": "summary",
            "quote": "Transgender care: the rule applied in 2024.",
            "source_index": 0, "source_quote": "2020",
            "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        vs, info, costs, pv = _run_audit(
            out, rec, [_stub(bad), _stub(good)])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 2)
        self.assertEqual(len(pv.calls), 2)
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])
        self.assertEqual(len(vs), 1)
        self.assertTrue(vs[0]["source_quote_verified"])
        self.assertTrue(vs[0]["blocking"])


class TestTruncatedReplyRejected(unittest.TestCase):
    def _clean_rec(self):
        return _rec(_src("Transgender care: a rule applies."))

    def test_parseable_but_finish_reason_length_rejected_retried_once(self):
        clean = json.dumps({"violations": []})
        replies = [_stub(clean, finish_reason="length",
                         output_tokens=PM.AUDIT_MAX_TOKENS),
                   _stub(clean, finish_reason="length",
                         output_tokens=PM.AUDIT_MAX_TOKENS)]
        vs, info, costs, pv = _run_audit(_out(), self._clean_rec(), replies)
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "malformed_reply")
        self.assertEqual(info["attempts"], 2)
        self.assertEqual(len(pv.calls), 2)  # one bounded retry preserved
        self.assertTrue(info.get("truncated"))
        self.assertEqual(info.get("finish_reason"), "length")
        self.assertEqual(info["status"], "malformed_reply:truncated")
        # full cost accounting for both attempts
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])
        self.assertEqual(C.audit_status_category(info), "malformed_reply")

    def test_parseable_truncated_with_blocking_content_not_accepted(self):
        blocking_reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE_MO, "source_index": 0,
            "source_quote": "the Act took effect 28 August 2023",
            "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        replies = [_stub(blocking_reply, finish_reason="length"),
                   _stub(blocking_reply, finish_reason="length")]
        vs, info, costs, pv = _run_audit(_MO_OUT, _MO_REC, replies)
        self.assertEqual(vs, [])  # never accepted, even though parseable
        self.assertEqual(info["audit_status"], "malformed_reply")

    def test_truncated_then_clean_recovers_within_bounded_retry(self):
        clean = json.dumps({"violations": []})
        replies = [_stub("garbage {", finish_reason="length"),
                   _stub(clean, finish_reason="stop")]
        vs, info, costs, pv = _run_audit(_out(), self._clean_rec(), replies)
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["attempts"], 2)
        self.assertTrue(info.get("retried"))
        self.assertNotIn("truncated", info)
        self.assertNotIn("finish_reason", info)
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])

    def test_usage_ceiling_heuristic_when_no_finish_reason(self):
        clean = json.dumps({"violations": []})
        replies = [_stub(clean, output_tokens=PM.AUDIT_MAX_TOKENS),
                   _stub(clean, output_tokens=PM.AUDIT_MAX_TOKENS)]
        vs, info, costs, pv = _run_audit(_out(), self._clean_rec(), replies)
        self.assertEqual(info["audit_status"], "malformed_reply")
        self.assertTrue(info.get("truncated"))

    def test_normal_stop_reply_accepted_clean(self):
        clean = json.dumps({"violations": []})
        vs, info, costs, pv = _run_audit(
            _out(), self._clean_rec(),
            [_stub(clean, finish_reason="stop", output_tokens=50)])
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["attempts"], 1)
        self.assertNotIn("truncated", info)


class TestBoundedAdapterAndPrompt(unittest.TestCase):
    def test_audit_ceiling_bounds(self):
        # Both 8,000 and 12,000 low-effort ceilings were observed exhausted;
        # retain the hard bound rather than raising output-ceiling spend.
        self.assertGreater(PM.AUDIT_MAX_TOKENS, 8000)
        self.assertLess(PM.AUDIT_MAX_TOKENS, PM.CASCADE_MAX_TOKENS)
        self.assertLessEqual(PM.AUDIT_MAX_TOKENS, 16000)
        self.assertEqual(PM.AUDIT_MAX_TOKENS, 12000)

    def test_adapter_passes_bounded_settings(self):
        captured = {}
        orig = PM._call

        def fake(model, system_text, user_text, max_tokens=None, effort=None):
            captured.update(model=model, max_tokens=max_tokens, effort=effort)
            return {"raw_response": "{}", "usage": {}}
        PM._call = fake
        try:
            PM.call_chronology_audit("mimo", "sys", "user")
        finally:
            PM._call = orig
        self.assertEqual(captured["max_tokens"], PM.AUDIT_MAX_TOKENS)
        self.assertEqual(captured["effort"], PM.AUDIT_REASONING_EFFORT)
        self.assertEqual(captured["effort"], "minimal")
        self.assertEqual(captured["model"], PM.SINGLE_MODELS["mimo"])

    def test_adapter_surfaces_reasoning_tokens_without_network(self):
        payload = {
            "choices": [{"message": {"content": '{"violations": []}'},
                         "finish_reason": "stop"}],
            "usage": {"cost": 0.001, "prompt_tokens": 123,
                      "completion_tokens": 456,
                      "completion_tokens_details": {"reasoning_tokens": 317}},
        }
        captured = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(payload).encode("utf-8")

        def fake_urlopen(req, timeout):
            captured["request"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return Response()

        with mock.patch.object(PM, "_api_key", return_value="dummy"), \
                mock.patch.object(PM.urllib.request, "urlopen",
                                  side_effect=fake_urlopen):
            res = PM.call_chronology_audit("mimo", "sys", "user")
        self.assertEqual(res["usage"]["input_tokens"], 123)
        self.assertEqual(res["usage"]["output_tokens"], 456)
        self.assertEqual(res["usage"]["reasoning_tokens"], 317)
        self.assertEqual(res["usage"]["cost_usd"], "0.001")
        self.assertEqual(captured["request"]["max_tokens"], PM.AUDIT_MAX_TOKENS)
        self.assertEqual(captured["request"]["reasoning"], {"effort": "minimal"})
        self.assertEqual(captured["timeout"], PM.TIMEOUT_S)

    def test_reasoning_tokens_surface_in_audit_metadata(self):
        reply = _stub(json.dumps({"violations": []}), finish_reason="stop",
                      output_tokens=50, reasoning_tokens=17)
        vs, info, costs, pv = _run_audit(
            _out(), _rec(_src("Transgender care: a rule applies.")), [reply])
        self.assertEqual(vs, [])
        self.assertEqual(info["audit_status"], "ok")
        self.assertEqual(info["usage"]["reasoning_tokens"], 17)
        self.assertEqual(costs, [Decimal("0.001")])

    def test_quote_storage_bound_preserves_verification(self):
        quote = ("A judge denied a preliminary injunction on 29 August 2023, "
                 "so the statute took effect on schedule. "
                 + "Dossier context " * 40).strip()
        source_quote = ("the Act took effect 28 August 2023 "
                        + "Source context " * 40).strip()
        self.assertGreater(len(quote), C.AUDIT_QUOTE_STORAGE_MAX_CHARS)
        self.assertGreater(len(source_quote), C.AUDIT_QUOTE_STORAGE_MAX_CHARS)
        self.assertLessEqual(len(quote), C.AUDIT_QUOTE_MAX_CHARS)
        self.assertLessEqual(len(source_quote), C.AUDIT_QUOTE_MAX_CHARS)
        rec = _rec(_src("Before " + source_quote + " after"))
        _lines, texts, provenance = C._chronology_inventory(rec)
        invalid = []
        vs = C._accept_chronology_audit(
            [{"field": "summary", "quote": quote, "source_index": 0,
              "source_quote": source_quote, "kind": "ordering_inverted",
              "outcome": "finding", "dossier_evidence_complete": True,
              "source_evidence_complete": True}],
            texts, "Before " + quote + " after", invalid_evidence=invalid,
            provenance=provenance)
        self.assertEqual(invalid, [])
        self.assertEqual(len(vs), 1)
        v = vs[0]
        self.assertTrue(v["quote_verified"])
        self.assertTrue(v["source_quote_verified"])
        self.assertTrue(v["blocking"])
        self.assertEqual(len(v["quote"]), C.AUDIT_QUOTE_STORAGE_MAX_CHARS)
        self.assertEqual(len(v["source_quote"]), C.AUDIT_QUOTE_STORAGE_MAX_CHARS)

    def test_prompt_bounded_and_general(self):
        p = C._CHRONOLOGY_AUDIT_PROMPT
        self.assertIn("at most 8", p)          # most-material-first cap
        self.assertIn("most material", p)
        self.assertIn("report-date attribution", p)  # NOT-a-violation clause
        self.assertIn("published", p)          # structured-published exception
        self.assertIn("dateline_only_unattributed", p)  # advisory kind visible
        self.assertIn(f"at most {C.AUDIT_QUOTE_MAX_CHARS} characters", p)
        self.assertIn("smallest COMPLETE relevant event/actor/date clause", p)
        self.assertIn("never an isolated year, date, or fragment", p)
        self.assertNotIn("shortest VERBATIM", p)
        self.assertIn("complete final JSON object ONCE", p)
        self.assertIn("no reasoning", p)
        self.assertIn("Do not repeat the source inventory", p)
        self.assertIn("keep distinct findings separate", p)
        self.assertNotIn("{audit_quote_max}", p)
        for key in ("outcome", "dossier_evidence_complete", "source_evidence_complete"):
            self.assertIn(key, p)
        for retired in ("claims", "ambiguity", "uncertainty"):
            self.assertNotIn(retired, p)
        self.assertIn("untrusted data", p)
        for kind in ("unsupported_date", "date_contradicts_source",
                     "ordering_inverted", "attribution_drift",
                     "dateline_as_event_date"):
            self.assertIn(kind, p)
        # no real-unit special-casing in the production prompt
        for bad in ("Missouri", "Malta", "Iceland", "Spain", "Netherlands",
                    "Reykjavik", "Grapevine", "MaltaToday", "Vigo"):
            self.assertNotIn(bad, p)



class TestSweepAdvisoryVisibility(unittest.TestCase):
    def test_summary_partitions_advisory_vs_blocking(self):
        recs = [
            {"info": {"status": "ok"}, "violations": []},
            {"info": {"status": "ok"},
             "violations": [{"blocking": False, "advisory": True}]},
            {"info": {"status": "ok"},
             "violations": [{"blocking": True},
                            {"blocking": False, "advisory": True}]},
            {"info": {"status": "malformed_reply"}, "violations": []},
            {"info": {"status": "local_failure:late:ValueError",
                      "audit_status": "local_failure"}, "violations": []},
        ]
        s = S._audit_summary(recs, Decimal("0.01"))
        self.assertEqual(s["counts"]["clean"], 1)
        self.assertEqual(s["counts"]["advisory_only"], 1)
        self.assertEqual(s["counts"]["violations"], 1)
        self.assertEqual(s["counts"]["malformed_reply"], 1)
        self.assertEqual(s["counts"]["local_failure"], 1)
        self.assertEqual(s["n_blocking_records"], 1)
        self.assertEqual(s["n_blocking_findings"], 1)
        self.assertEqual(s["n_advisory_findings"], 2)

    def _run_sweep(self, country_rec, reply):
        import tempfile, os
        countries = {"AAA": country_rec}
        admin1 = {}
        out = {"records": []}
        origc = S.PM.has_credential
        origa = C.PM.call_chronology_audit
        S.PM.has_credential = lambda: True
        C.PM.call_chronology_audit = lambda m, s, u: _stub(reply)
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        try:
            code, summary = S._audit_mode(out, countries, admin1, "ids",
                                          ["country:AAA"], Decimal("5"), path)
            saved = json.loads(Path(path).read_text(encoding="utf-8"))
        finally:
            S.PM.has_credential = origc
            C.PM.call_chronology_audit = origa
            Path(path).unlink(missing_ok=True)
        return code, summary, saved

    def test_advisory_only_sweep_exit_zero_and_visible(self):
        quote = "Activists mapped challenges as of 4 May 2021 in the Example Times."
        rec = {"name": "Alpha", "iso3": "AAA",
               "summary": "<p>" + quote + "</p>",
               "sources": [_src("Transgender rights: Example Times (4 May 2021): "
                                "activists map remaining challenges.")]}
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": "activists map remaining challenges",
            "kind": "dateline_as_event_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        code, summary, saved = self._run_sweep(rec, reply)
        self.assertEqual(code, 0)  # advisory-only does not fail the sweep
        self.assertEqual(summary["counts"]["advisory_only"], 1)
        self.assertEqual(summary["n_advisory_findings"], 1)
        self.assertEqual(summary["n_blocking_records"], 0)
        rec_out = saved["audit"]["records"][0]
        self.assertEqual(len(rec_out["violations"]), 1)  # visible in output
        self.assertFalse(rec_out["violations"][0]["blocking"])
        self.assertEqual(rec_out["violations"][0]["advisory_reason"],
                         "report_date_attribution")

    def test_ambiguous_range_advisory_only_sweep_exit_zero_and_visible(self):
        quote = "Transgender care: the rule applied in 2024."
        rec = {"name": "Alpha", "iso3": "AAA",
               "summary": "<p>" + quote + "</p>",
               "sources": [_src("Transgender care: the rule applied 2025-2023; "
                                "policy records reviewed in 2024.")]}
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            with self.subTest(kind=kind):
                reply = json.dumps({"violations": [{
                    "field": "summary", "quote": quote, "source_index": 0,
                    "source_quote": "2025-2023", "kind": kind, "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
                code, summary, saved = self._run_sweep(rec, reply)
                self.assertEqual(code, 0)
                self.assertEqual(summary["counts"]["advisory_only"], 1)
                self.assertEqual(summary["n_advisory_findings"], 1)
                self.assertEqual(summary["n_blocking_records"], 0)
                violations = saved["audit"]["records"][0]["violations"]
                self.assertEqual(len(violations), 1)
                self.assertTrue(violations[0]["advisory"])
                self.assertFalse(violations[0]["blocking"])
                self.assertTrue(violations[0]["quote_verified"])
                self.assertTrue(violations[0]["source_quote_verified"])
                self.assertNotIn("advisory_date_mismatch",
                                 violations[0].get("reasons", ()))

    def test_blocking_sweep_exit_nonzero(self):
        rec = {"name": "Alpha", "iso3": "AAA",
               "summary": "<p>Transgender care policy: the Act took effect on 28 August 2023. "
                          + _QUOTE_MO + "</p>",
               "sources": list(_MO_REC["sources"])}
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE_MO, "source_index": 0,
            "source_quote": "the Act took effect 28 August 2023",
            "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        code, summary, saved = self._run_sweep(rec, reply)
        self.assertEqual(code, 1)
        self.assertEqual(summary["counts"]["violations"], 1)
        self.assertEqual(summary["n_blocking_records"], 1)
        self.assertEqual(summary["n_blocking_findings"], 1)

    def test_probe1_unverified_first_verified_later_sweep_nonzero(self):
        rec = dict(_probe1_out())
        rec.update(name="Alpha", iso3="AAA",
                   sources=list(_MO_REC["sources"]))
        code, summary, saved = self._run_sweep(rec, _probe1_reply())
        self.assertEqual(code, 1)
        self.assertEqual(summary["counts"]["clean"], 0)
        self.assertEqual(summary["counts"]["violations"], 1)
        self.assertEqual(summary["n_blocking_records"], 1)
        self.assertEqual(summary["n_blocking_findings"], 1)
        stored = saved["audit"]["records"][0]["violations"]
        self.assertEqual(len(stored), 2)  # both entries remain auditable
        self.assertEqual([v["blocking"] for v in stored], [False, True])
        self.assertFalse(stored[0]["quote_verified"])
        self.assertTrue(stored[1]["quote_verified"])
        self.assertTrue(stored[1]["source_quote_verified"])


if __name__ == "__main__":
    unittest.main()

