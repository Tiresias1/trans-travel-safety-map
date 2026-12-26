#!/usr/bin/env python3
"""Offline CASCADE-6 regression tests: forced-inclusion scope reading,
blindSourceSummaries derivation (screen + strict count + cost accounting,
count-mismatch rejects), extended blind gate over blindSourceSummaries,
and leak-repair routing for the list field. Stubs only: no network, no
credentials, no model/API calls.
Run: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_cascade6_gate
"""
from __future__ import annotations
import json, sys, unittest
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import dossier_quality_cascade as C  # noqa: E402


def _stub_reply(content, cost="0.001"):
    return {"raw_response": json.dumps({"choices": [{"message": {"content": content}}]}),
            "usage": {"cost_usd": cost, "input_tokens": 1, "output_tokens": 1}}


def _with_cascade_stub(replies, fn):
    calls = []

    def fake(_model, _system, user):
        calls.append(user)
        return replies[min(len(calls) - 1, len(replies) - 1)]

    orig = C.PM.call_v4_cascade
    C.PM.call_v4_cascade = fake
    try:
        return fn(), calls
    finally:
        C.PM.call_v4_cascade = orig


REC = {
    "name": "Testland Province", "iso3": "TST",
    "sources": [
        {"url": "https://example.org/a", "title": "A",
         "summary": "Transgender people face violence in this province."},
        {"url": "https://example.org/b", "title": "B",
         "summary": "A 403 Forbidden error page was returned by the server."},
        {"url": "https://example.org/c", "title": "C",
         "summary": "Same-sex conduct is legal but gender recognition is absent."},
    ],
}


class TestBlindSourceClaimsScreen(unittest.TestCase):
    def test_dead_source_never_derives(self):
        claims = C._blind_source_claims(REC)
        # index 1 is the dead-source summary: quarantined from derivation
        self.assertEqual(len(claims), 2)
        self.assertTrue(claims[0].startswith("[0]"))
        self.assertTrue(claims[1].startswith("[2]"))


class TestDeriveBlindSourceSummaries(unittest.TestCase):
    def test_ok_same_count_cost_accounted(self):
        reply = _stub_reply('{"claims": ["Blind claim A.", "Blind claim C."]}')
        costs = []
        (merged, info), calls = _with_cascade_stub(
            [reply], lambda: C.derive_blind_source_summaries(
                REC, lambda c: costs.append(c)))
        self.assertEqual(info["status"], "ok")
        self.assertEqual(merged, ["Blind claim A.", "Blind claim C."])
        self.assertEqual(len(calls), 1)
        self.assertEqual(costs, [Decimal("0.001")])

    def test_count_mismatch_rejects(self):
        reply = _stub_reply('{"claims": ["Only one."]}')
        (merged, info), _calls = _with_cascade_stub(
            [reply], lambda: C.derive_blind_source_summaries(
                REC, lambda c: None))
        self.assertIsNone(merged)
        self.assertEqual(info["status"], "count_mismatch")

    def test_no_screened_claims_rejects_without_call(self):
        rec = {"name": "X", "iso3": "XXX", "sources": [
            {"url": "https://example.org/d", "summary":
             "A 403 Forbidden error page was returned by the server."}]}
        (merged, info), calls = _with_cascade_stub(
            [_stub_reply('{"claims": []}')],
            lambda: C.derive_blind_source_summaries(rec, lambda c: None))
        self.assertIsNone(merged)
        self.assertEqual(info["status"], "no_screened_claims")
        self.assertEqual(calls, [])


class TestBlindGateBlindSourceSummaries(unittest.TestCase):
    def test_bss_identity_leak_rejects(self):
        rec = {"name": "Kirinyaga", "iso3": "KEN", "summary": "<p>x</p>"}
        probs = C.blind_gate(
            {"blindSourceSummaries": ["life in Kirinyaga is documented"]},
            "admin1", rec, {"KEN": {"name": "Kenya"}}, {})
        self.assertTrue(any(p.startswith("blindSourceSummaries:")
                            for p in probs), probs)

    def test_bss_clean_passes(self):
        rec = {"name": "Kirinyaga", "iso3": "KEN", "summary": "<p>x</p>"}
        probs = C.blind_gate(
            {"blindSummary": "This state/province has strict rules.",
             "blindSourceSummaries": ["a report documents strict rules"]},
            "admin1", rec, {"KEN": {"name": "Kenya"}}, {})
        self.assertEqual(probs, [])


class TestGateOnlyLeakRepairListField(unittest.TestCase):
    def test_leaking_fields_includes_bss(self):
        rec = {"name": "Kirinyaga", "iso3": "KEN", "summary": "<p>x</p>"}
        out = {"blindSourceSummaries": ["life in Kirinyaga is documented"]}
        leaking = C._leaking_fields(out, "admin1", rec,
                                    {"KEN": {"name": "Kenya"}}, {})
        self.assertIn("blindSourceSummaries", leaking)


class TestCheckBlindRoutingAndRegate(unittest.TestCase):
    """CASCADE-6 root-cause regression: a check_blind BANNED-vocab hit
    with NO identity leak must still route the field to leak repair
    (identifiers incl. banned surface forms), and the post-repair
    re-gate must include check_blind so nothing failing is written."""

    REC = {"name": "Kirinyaga", "iso3": "KEN", "rec_id": "rid1",
           "summary": "<p>local rules apply here</p>"}
    CTRY = {"KEN": {"name": "Kenya"}}
    # 'federal' is BANNED vocab but not an identity leak for KEN/Kirinyaga.
    OUT = {"blindSummary": "the federal framework applies locally",
           "blindSourceSummaries": ["a report documents strict rules"]}

    def test_banned_only_hit_is_in_leaking_fields(self):
        self.assertEqual(C.blind_gate(self.OUT, "admin1", self.REC,
                                      self.CTRY, {}), [])
        probs = C.check_blind_problems(self.OUT, "admin1", "rid1")
        self.assertTrue(probs, "expected a check_blind failure")
        leaking = C._leaking_fields(self.OUT, "admin1", self.REC,
                                    self.CTRY, {})
        self.assertIn("blindSummary", leaking)

    def test_repair_routes_banned_field_then_regate_clean(self):
        import leak_repair_reblind as LR
        seen = {}
        def fake_rewrite(field, value, identifiers, identity_check=None):
            seen[field] = {"value": value, "identifiers": list(identifiers)}
            cleaned = value.replace("federal", "national")
            still = identity_check(cleaned) if identity_check else []
            seen[field]["still_after"] = still
            return {"status": "ok", "rewritten": {field: cleaned},
                    "usage": {"cost_usd": "0.0005"}}
        orig = LR.rewrite_field
        LR.rewrite_field = fake_rewrite
        costs = []
        try:
            fixed, info = C.gate_only_leak_repair(
                dict(self.OUT), "admin1", self.REC, self.CTRY, {},
                lambda c: costs.append(c))
        finally:
            LR.rewrite_field = orig
        self.assertIsNotNone(fixed, info)
        self.assertIn("blindSummary", seen)
        self.assertTrue(any("federal" in str(i).lower()
                            for i in seen["blindSummary"]["identifiers"]),
                        seen)
        self.assertEqual(seen["blindSummary"]["still_after"], [])
        self.assertEqual(costs, [Decimal("0.0005")])
        # full re-gate incl. check_blind: clean rewrite passes...
        self.assertEqual(C.check_blind_problems(fixed, "admin1", "rid1"), [])
        self.assertEqual(C.blind_gate(fixed, "admin1", self.REC,
                                      self.CTRY, {}), [])
        # ...and the still-banned original would NOT pass the re-gate
        # (this is the write-block the cascade now applies).
        self.assertTrue(C.check_blind_problems(self.OUT, "admin1", "rid1"))


class TestCascade6RunIdentity(unittest.TestCase):
    def test_run_id_suffix_format(self):
        expect = ("dossier-quality-cascade-adm1-cascade6-20261225" if C._ADM1
                  else "dossier-quality-cascade-cascade6-20261225")
        self.assertEqual(C._run_id("cascade6"), expect)

    def test_forced_inclusion_file_shape(self):
        forced = json.loads(C.CASCADE6_FORCED.read_text(encoding="utf-8"))
        entries = forced["entries"] if isinstance(forced, dict) else forced
        self.assertTrue(entries)
        for e in entries:
            self.assertIn(e["kind"], ("country", "admin1"))
            self.assertTrue(e["rec_id"])
            self.assertTrue(e["reasons"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
