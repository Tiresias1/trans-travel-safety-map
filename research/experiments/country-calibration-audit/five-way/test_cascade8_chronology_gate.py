#!/usr/bin/env python3
"""Offline CASCADE-8 regression tests: chronology grounding (prompt rule +
`published` inventory field, deterministic full-date gate with the design's
normalization tolerances, advisory-only years, parent-context support for
ADM1, bounded GROUNDING CORRECTION retry, cheap-model semantic chronology
audit with high-confidence-only blocking). Stubs/mocks only: no network, no
credentials, no model/API calls, no data writes.
Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade8_chronology_gate.py -q
"""
from __future__ import annotations
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))

import harness as H  # noqa: E402
import dossier_quality_cascade as C  # noqa: E402
import consolidate_record as CR  # noqa: E402


def _usable_verdict(url):
    return {"url": url, "keep": True, "on_topic": True,
            "context_only": False, "rewritten_summary": "Synthetic usable text",
            "text_truncated": False, "note": "", "model": "mock",
            "spend": None}


_TEST_VERDICT_URLS = ["https://example.org/a","https://example.org/2024/jul/24/report","https://example.org/news/20220630-update","https://example.org/g","https://example.org/d","https://example.org/e"]
_ORIGINAL_AUDIT_VERDICT_MAP = None


def setUpModule():
    global _ORIGINAL_AUDIT_VERDICT_MAP
    _ORIGINAL_AUDIT_VERDICT_MAP = C._audit_verdict_map
    C._audit_verdict_map = lambda: {
        url: _usable_verdict(url) for url in _TEST_VERDICT_URLS}


def tearDownModule():
    C._audit_verdict_map = _ORIGINAL_AUDIT_VERDICT_MAP


def _src(summary, url="https://example.org/a", published=None,
         title="Report"):
    d = {"url": url, "title": title, "summary": summary}
    if published is not None:
        d["published"] = published
    return d


def _rec(*sources, name="Testland Province", iso3="TST", rid="rid8"):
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


def _stub_reply(content, cost="0.001"):
    return {"raw_response": json.dumps(
        {"choices": [{"message": {"content": content}}]}),
        "usage": {"cost_usd": cost, "input_tokens": 1, "output_tokens": 1}}


class _ProviderStub:
    """Context manager replacing C.PM.call_v4_cascade with a scripted stub."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def __enter__(self):
        def fake(_model, _system, user):
            self.calls.append(user)
            r = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
            if isinstance(r, Exception):
                raise r
            return r
        self._orig = C.PM.call_v4_cascade
        self._orig_audit = getattr(C.PM, "call_chronology_audit", None)
        C.PM.call_v4_cascade = fake
        C.PM.call_chronology_audit = fake
        return self

    def __exit__(self, *exc):
        C.PM.call_v4_cascade = self._orig
        if self._orig_audit is not None:
            C.PM.call_chronology_audit = self._orig_audit
        return False


class _Patch:
    """Patch module attributes on dossier_quality_cascade, restoring after."""

    def __init__(self, **kw):
        self.kw = kw
        self._orig = {}

    def __enter__(self):
        for k, v in self.kw.items():
            self._orig[k] = getattr(C, k)
            setattr(C, k, v)
        return self

    def __exit__(self, *exc):
        for k, v in self._orig.items():
            setattr(C, k, v)
        return False


# ---------------------------------------------------------------------------
# Deterministic gate (CR.chronology_grounding_problems)
# ---------------------------------------------------------------------------
MONACO_REC = _rec(
    _src("Transgender rights: the 2011 anti-discrimination bill was replaced "
         "on 18 December 2012 by a text that omitted sexual-orientation "
         "provisions."),
)


class TestDeterministicGate(unittest.TestCase):
    def test_1_monaco_shaped_unsupported_date_flags_with_nearest(self):
        out = _out("<p>The 12 December 2012 replacement omitted the "
                   "provisions altogether.</p>")
        probs = CR.chronology_grounding_problems(out, MONACO_REC)
        self.assertEqual(len(probs), 1, probs)
        self.assertTrue(probs[0].startswith("stage1_chronology:summary:"))
        self.assertIn("12 December 2012", probs[0])
        self.assertIn("nearest source date '18 December 2012'", probs[0])

    def test_2_clean_missouri_shaped_record_passes(self):
        rec = _rec(
            _src("Transgender care: NewsHour report (29 August 2023): the "
                 "attorney general announced on 28 August 2023 that he had "
                 "signed an emergency rule, as earlier reported on 25 November "
                 "2024; a state court denied a preliminary injunction on "
                 "13 January 2026."),
        )
        out = _out("<p>The attorney general announced the rule on 28 August "
                   "2023; a state court denied a preliminary injunction on "
                   "13 January 2026.</p>")
        self.assertEqual(CR.chronology_grounding_problems(out, rec), [])

    def test_3_supported_formats_numeric_url_iso_published(self):
        rec = _rec(
            _src("Transgender report on the closure.",
                 url="https://example.org/2024/jul/24/report"),
            _src("Transgender policy update.",
                 url="https://example.org/news/20220630-update"),
            _src("Transgender guidance.", url="https://example.org/g",
                 published="2022-12-29"),
            _src("Transgender report dated 05/08/2024.",
                 url="https://example.org/d"),
            _src("Transgender notice dated 02.06.2026.",
                 url="https://example.org/e"),
        )
        out = _out("<p>Transgender policy: the report of 24 July 2024, the "
                   "update of 30 June 2022, the guidance of 29 December 2022, "
                   "the report of 5 August 2024 and the notice of 2 June 2026 "
                   "all apply.</p>")
        self.assertEqual(CR.chronology_grounding_problems(out, rec), [])

    def test_4_fragment_relative_christmas_range_tolerances(self):
        rec = _rec(
            _src("Transgender report: an official said on June 19 that the "
                 "rule took effect the next day in 2013."),
            _src("Transgender shelter opened on Christmas Day 2024."),
            _src("Transgender report: protests on February 27-28, 2023."),
            _src("Transgender notice: decision of March 21; the minister "
                 "signed the previous day 2025."),
        )
        out = _out("<p>Transgender policy: 19 June 2013, 20 June 2013, "
                   "25 December 2024, 27 February 2023, 28 February 2023, "
                   "20 March 2025 and 21 March 2025 are all source-stated.</p>")
        self.assertEqual(CR.chronology_grounding_problems(out, rec), [])

    def test_5_decade_plurals_not_flagged(self):
        rec = _rec(_src("Transgender activism since the mid-2010s in the "
                        "region."))
        out = _out("<p>Transgender activism grew in the mid-2010s and late "
                   "1990s.</p>")
        self.assertEqual(CR.chronology_grounding_problems(out, rec), [])
        self.assertEqual(CR.chronology_advisory_years(out, rec), [])

    def test_6_proper_noun_statute_year_advisory_only(self):
        rec = _rec(_src("Transgender protections are discussed under "
                        "equality law."))
        out = _out("<p>The Equality Act 2010 and the Emergency Provisions "
                   "Act of 1952 govern this area; transgender advocacy "
                   "escalated in 2019.</p>")
        # years never block the hard gate
        self.assertEqual(CR.chronology_grounding_problems(out, rec), [])
        adv = CR.chronology_advisory_years(out, rec)
        self.assertTrue(any("year '2019'" in a for a in adv), adv)
        self.assertFalse(any("year '2010'" in a for a in adv), adv)
        self.assertFalse(any("year '1952'" in a for a in adv), adv)

    def test_7_adm1_parent_context_supports_date(self):
        child = _rec(_src("Transgender provincial rules follow the national "
                          "framework."), name="Child Province", iso3="TST",
                     rid="ridchild")
        parent = {"summary": "Transgender national law took effect on "
                             "3 March 2020.",
                  "sources": [_src("Transgender national law text: effective "
                                   "3 March 2020.")]}
        out = _out("<p>Transgender provincial rules took effect on 3 March "
                   "2020.</p>")
        self.assertTrue(CR.chronology_grounding_problems(out, child))
        pctx = CR.chronology_parent_context(parent)
        self.assertEqual(
            CR.chronology_grounding_problems(out, child, pctx), [])
        # dict form also accepted
        self.assertEqual(
            CR.chronology_grounding_problems(out, child, parent), [])

    def test_8_blind_fields_are_checked_too(self):
        out = _out("<p>Transgender policy is otherwise unremarkable.</p>",
                   blindSummary="<p>The replacement of 12 December 2012 "
                                "omitted the provisions.</p>")
        probs = CR.chronology_grounding_problems(out, MONACO_REC)
        self.assertEqual(len(probs), 1, probs)
        self.assertTrue(probs[0].startswith("stage1_chronology:blindSummary:"))


# ---------------------------------------------------------------------------
# Cascade wiring: pre_gate_problems, retry lane, semantic audit
# ---------------------------------------------------------------------------
CASCADE_REC = _rec(
    _src("Transgender policy: the assembly adopted the replacement text on "
         "18 December 2012."),
)


def _entry():
    return {"verdict": "genuine", "parsed": {"confidence": 0.9}}


class TestCascadeChronology(unittest.TestCase):
    def test_9_pre_gate_problems_stage1_chronology_and_clean_out(self):
        bad = _out("<p>Transgender policy: the replacement text was adopted "
                   "on 12 December 2012.</p>")
        probs = C.pre_gate_problems(bad, CASCADE_REC)
        self.assertTrue(any(str(p).startswith("stage1_chronology:")
                            for p in probs), probs)
        clean = _out("<p>Transgender policy: the replacement text was adopted "
                     "on 18 December 2012.</p>")
        self.assertEqual(C.pre_gate_problems(clean, CASCADE_REC), [])

    def test_10_short_circuit_mixed_problem_not_vis_anon_only(self):
        mixed = _out("<p>The parent state adopted the replacement text on "
                     "12 December 2012.</p>")
        probs = C.pre_gate_problems(mixed, CASCADE_REC)
        self.assertTrue(any("blind vocabulary in visible text" in p
                            for p in probs), probs)
        self.assertTrue(any(str(p).startswith("stage1_chronology:")
                            for p in probs), probs)
        self.assertFalse(C._is_vis_anon_only(probs))

    def test_11_identity_leaks_unchanged(self):
        args = ("Beijing Municipality", "China", "CHN", [])
        self.assertTrue(H.find_identity_leaks(
            "life in Beijing Municipality is documented", *args))
        self.assertTrue(H.find_identity_leaks(
            "the China framework applies", *args))
        self.assertTrue(H.find_identity_leaks(
            "Chinese practice here", *args))
        self.assertEqual(H.find_identity_leaks(
            "several islands and territories were compared",
            "Xlandia Province", "Yland", "YLD", []), [])

    def test_12_retry_lane_writes_after_clean_second_reply(self):
        bad = json.dumps(_out(
            "<p>Transgender policy: the replacement text was adopted on "
            "12 December 2012.</p>"))
        clean = json.dumps(_out(
            "<p>Transgender policy: the replacement text was adopted on "
            "18 December 2012.</p>"))
        writes = []
        rec = dict(CASCADE_REC)
        rec["rec_id"] = "rid8"
        countries = {"rid8": dict(rec)}
        with _ProviderStub([_stub_reply(bad), _stub_reply(clean)]) as pv, \
                _Patch(CASCADE3=True, CASCADE4=False, CASCADE5=False,
                       CASCADE6=False, CASCADE7=False, CASCADE8=False,
                       FORCED_SUFFIX=None,
                       apply_write=lambda kind, rid, out: writes.append(
                           (kind, rid, out))):
            e, total = C.process_record(rec, "country", "rid8", _entry(),
                                        countries, {}, Decimal("0"))
        self.assertEqual(len(pv.calls), 2)
        self.assertIn("GROUNDING CORRECTION", pv.calls[1])
        self.assertIn("12 December 2012", pv.calls[1])
        self.assertEqual(len(writes), 1)
        self.assertEqual(e["status"], "written")
        self.assertEqual(e["chronology_retry"]["trigger"],
                         "stage1_chronology")
        self.assertEqual(total, Decimal("0.002"))
        self.assertEqual(Decimal(e["cost_usd"]), Decimal("0.002"))

    def test_13_retry_lane_two_bad_replies_gap_no_write(self):
        bad = json.dumps(_out(
            "<p>Transgender policy: the replacement text was adopted on "
            "12 December 2012.</p>"))
        writes = []
        rec = dict(CASCADE_REC)
        rec["rec_id"] = "rid8"
        countries = {"rid8": dict(rec)}
        with _ProviderStub([_stub_reply(bad), _stub_reply(bad)]) as pv, \
                _Patch(CASCADE3=True, CASCADE4=False, CASCADE5=False,
                       CASCADE6=False, CASCADE7=False, CASCADE8=False,
                       FORCED_SUFFIX=None,
                       apply_write=lambda kind, rid, out: writes.append(
                           (kind, rid, out))):
            e, total = C.process_record(rec, "country", "rid8", _entry(),
                                        countries, {}, Decimal("0"))
        self.assertEqual(len(pv.calls), 2)
        self.assertEqual(writes, [])
        self.assertEqual(e["status"], "rejected")
        self.assertTrue(any(str(p).startswith("stage1_chronology:")
                            for p in e["problems"]), e["problems"])
        self.assertEqual(total, Decimal("0.002"))
        self.assertEqual(Decimal(e["cost_usd"]), Decimal("0.002"))

    def test_14_semantic_audit_high_confidence_blocks_low_logs(self):
        quote = ("the council denied an injunction on 28 August 2023, a day "
                 "after the statute took effect.")
        out = _out("<p>Transgender policy: " + quote + "</p>")
        rec = _rec(_src("Transgender policy: " + quote))
        blocking_reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": quote, "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        costs = []
        info = {}
        with _ProviderStub([_stub_reply(blocking_reply)]) as pv:
            vs = C.chronology_audit_violations(
                out, rec, costs.append, info)
        self.assertEqual(len(pv.calls), 1)
        self.assertIn("Audit the DOSSIER", pv.calls[0])
        self.assertEqual(len(vs), 1)
        self.assertTrue(vs[0]["blocking"])
        self.assertTrue(vs[0]["source_quote_verified"])
        self.assertTrue(vs[0]["quote_verified"])
        self.assertEqual(costs, [Decimal("0.001")])
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["n_blocking"], 1)
        # Low-confidence explicit empty-source residual never blocks. Use the
        # existing complete verbatim clause so this tests the residual, not a
        # placeholder fragment. Missing/null/mistyped source_quote is invalid.
        low_reply = json.dumps({"violations": [{
            "field": "summary", "quote": quote,
            "source_index": None, "source_quote": "",
            "kind": "unsupported_date", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": False}]})
        costs2, info2 = [], {}
        with _ProviderStub([_stub_reply(low_reply)]):
            vs2 = C.chronology_audit_violations(
                out, rec, costs2.append, info2)
        self.assertEqual(len(vs2), 1)
        self.assertTrue(vs2[0]["quote_verified"])
        self.assertFalse(vs2[0]["source_quote_verified"])
        self.assertFalse(vs2[0]["blocking"])
        self.assertEqual(info2["n_blocking"], 0)

    def test_15_semantic_audit_empty_and_malformed_nonblocking(self):
        rec = _rec(_src("Transgender policy: a rule applies."))
        out = _out()
        costs, info = [], {}
        with _ProviderStub([_stub_reply('{"violations": []}')]):
            vs = C.chronology_audit_violations(out, rec, costs.append, info)
        self.assertEqual(vs, [])
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["n_blocking"], 0)
        costs2, info2 = [], {}
        with _ProviderStub([_stub_reply("not json at all {broken")]) as pv2:
            vs2 = C.chronology_audit_violations(
                out, rec, costs2.append, info2)
        self.assertEqual(vs2, [])
        self.assertEqual(info2["status"], "malformed_reply")
        # CASCADE-9: recorded non-clean audit_status + ONE bounded retry,
        # both attempts charged before parsing.
        self.assertEqual(info2["audit_status"], "malformed_reply")
        self.assertEqual(info2["attempts"], 2)
        self.assertEqual(len(pv2.calls), 2)
        self.assertEqual(costs2, [Decimal("0.001"), Decimal("0.001")])

    def test_16_blocking_audit_violation_retry_reaudited_no_write(self):
        # CASCADE-9 corrected expectation: audit blocking -> grounding retry
        # returns the SAME violating dossier -> re-audit still blocking ->
        # NO write (retry budget spent). The CASCADE-8 assertion (written)
        # confirmed the missing re-audit; it is replaced, not weakened.
        quote = ("the council denied an injunction on 28 August 2023, a day "
                 "after the statute took effect.")
        rec = _rec(_src("Transgender policy: " + quote))
        rec["rec_id"] = "rid8"
        clean_json = json.dumps(_out(
            "<p>Transgender policy: " + quote + "</p>"))
        audit_json = json.dumps({"violations": [{
            "field": "summary", "quote": quote, "source_index": 0,
            "source_quote": quote, "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        writes = []
        countries = {"rid8": dict(rec)}
        with _ProviderStub([
                _stub_reply(clean_json), _stub_reply(audit_json),
                _stub_reply(clean_json), _stub_reply(audit_json)]) as pv, \
                _Patch(FORCED_SUFFIX="cascade8",
                       FORCED_MAX_USD=Decimal("10"),
                       CASCADE3=False, CASCADE4=False, CASCADE5=False,
                       CASCADE6=False, CASCADE7=False, CASCADE8=False,
                       derive_blind_source_summaries=lambda r, acc: (
                           ["A regional source summary without names."],
                           {"status": "ok"}),
                       check_blind_problems=lambda out, kind, rid: [],
                       apply_write=lambda kind, rid, out: writes.append(
                           (kind, rid, out))):
            e, total = C.process_record(rec, "country", "rid8", _entry(),
                                        countries, {}, Decimal("0"))
        self.assertEqual(len(pv.calls), 4)
        self.assertIn("Audit the DOSSIER", pv.calls[1])
        self.assertIn("GROUNDING CORRECTION", pv.calls[2])
        self.assertIn("Audit the DOSSIER", pv.calls[3])  # re-audit
        self.assertEqual(e["chronology_retry"]["trigger"],
                         "chronology_audit")
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        self.assertEqual(e["chronology_audit_reaudit"]["n_blocking"], 1)
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertTrue(any(str(p).startswith("stage1_chronology_audit:")
                            for p in e["problems"]), e["problems"])
        self.assertEqual(writes, [])
        # gen + audit + retry-gen + re-audit, each $0.001 accounted
        self.assertEqual(total, Decimal("0.004"))
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                         Decimal("0.002"))
        self.assertEqual(Decimal(e["chronology_retry_cost_usd"]),
                         Decimal("0.001"))

    def test_17_prompt_chronology_keywords_and_published_inventory(self):
        sys_prompt = CR.SYSTEM.lower()
        self.assertIn("chronology grounding", sys_prompt)
        self.assertIn("publication date", sys_prompt)
        self.assertIn("ordering", sys_prompt)
        self.assertIn("causa", sys_prompt)
        rec = _rec(_src("Transgender policy report.",
                        url="https://example.org/a",
                        published="2022-12-29"))
        user = CR.build_user(rec)
        self.assertIn("published 2022-12-29", user)


if __name__ == "__main__":
    unittest.main()

