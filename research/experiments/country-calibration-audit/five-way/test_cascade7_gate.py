#!/usr/bin/env python3
"""Offline CASCADE-7 regression tests: generalized forced-inclusion
lane (suffix/file/date/manifest parameterization, CASCADE-6 behavior
intact), the general unverifiable-source quarantine in blind
derivation (excluded from blindSourceSummaries, retained in visible
sources[], identity-leak/banned-vocab detection unchanged), and the
forced-lane re-derivation on a carrier-shaped record. Stubs/mocks
only: no network, no credentials, no model/API calls.
Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade7_gate.py -q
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
import source_relevance as SR  # noqa: E402
import consolidate_record as CR  # noqa: E402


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


# Carrier-shaped record: one verified trans source + one unverifiable
# source (keep=null AND on_topic=null) with a zero-vocab summary.
UNVER_URL = "https://example.org/unverifiable-statute.pdf"
REC = {
    "name": "Testland Province", "iso3": "TST", "rec_id": "rid7",
    "sources": [
        {"url": "https://example.org/a", "title": "A",
         "summary": "Transgender people face violence in this province."},
        {"url": UNVER_URL, "title": "Statute PDF",
         "summary": "Criminal code article text with no readable body."},
        {"url": "https://example.org/c", "title": "C",
         "summary": "Same-sex conduct is legal but gender recognition is absent."},
    ],
}
UNVER_VERDICTS = {UNVER_URL: {"keep": None, "on_topic": None}}


class TestUnverifiableVerdictMap(unittest.TestCase):
    def test_is_unverifiable_requires_both_null(self):
        self.assertTrue(SR.is_unverifiable_verdict(
            {"keep": None, "on_topic": None}))
        self.assertFalse(SR.is_unverifiable_verdict(
            {"keep": None, "on_topic": True}))
        self.assertFalse(SR.is_unverifiable_verdict(
            {"keep": True, "on_topic": None}))
        self.assertFalse(SR.is_unverifiable_verdict(
            {"keep": False, "on_topic": False}))
        self.assertFalse(SR.is_unverifiable_verdict({"keep": None}))
        self.assertFalse(SR.is_unverifiable_verdict(None))
        self.assertFalse(SR.is_unverifiable_verdict("x"))

    def test_unverifiable_urls_from_mapping_and_iterable(self):
        v = {UNVER_URL: {"keep": None, "on_topic": None},
             "https://example.org/keep": {"keep": True, "on_topic": True}}
        self.assertEqual(SR.unverifiable_verdict_urls(v), {UNVER_URL})
        lst = [{"url": UNVER_URL, "keep": None, "on_topic": None}]
        self.assertEqual(SR.unverifiable_verdict_urls(lst), {UNVER_URL})
        self.assertEqual(SR.unverifiable_verdict_urls(None), set())
        self.assertEqual(SR.unverifiable_verdict_urls({}), set())

    def test_unverifiable_not_flagged_but_zero_hit_still_flagged(self):
        # unverifiable carrier passes source_relevance_problems...
        self.assertEqual(SR.source_relevance_problems(
            REC["sources"], verdicts=UNVER_VERDICTS), [])
        # ...while a zero-hit source with NO verdict still flags
        # (detection not weakened), and off-topic still flags.
        orphan = {"url": "https://example.org/orphan",
                  "summary": "Heritage consultation court note."}
        self.assertEqual(len(SR.source_relevance_problems(
            [orphan], verdicts=UNVER_VERDICTS)), 1)
        self.assertEqual(len(SR.source_relevance_problems(
            [orphan], verdicts={orphan["url"]:
                                {"keep": False, "on_topic": False}})), 1)


class TestRelevantClaimsQuarantine(unittest.TestCase):
    def test_unverifiable_excluded_from_writer_inventory(self):
        kept, dropped = CR.relevant_claims(REC, verdicts=UNVER_VERDICTS)
        urls = [s["url"] for s in kept]
        self.assertNotIn(UNVER_URL, urls)
        self.assertEqual(urls, ["https://example.org/a",
                                "https://example.org/c"])
        self.assertTrue(any("unverifiable-quarantine" in r
                            for _, r in dropped))
        # visible sources[] retained untouched
        self.assertEqual([s["url"] for s in REC["sources"]],
                         ["https://example.org/a", UNVER_URL,
                          "https://example.org/c"])


class TestCascadeBlindClaimsQuarantine(unittest.TestCase):
    def _patched(self, fn):
        orig = SR.load_link_review_verdicts
        SR.load_link_review_verdicts = lambda *a, **k: dict(UNVER_VERDICTS)
        try:
            return fn()
        finally:
            SR.load_link_review_verdicts = orig

    def test_unverifiable_excluded_from_blind_claims(self):
        claims = self._patched(lambda: C._blind_source_claims(REC))
        self.assertEqual(len(claims), 2)
        self.assertTrue(claims[0].startswith("[0]"))
        self.assertTrue(claims[1].startswith("[2]"))
        self.assertFalse(any("Criminal code article" in c for c in claims))

    def test_derive_skips_unverifiable_and_costs(self):
        reply = _stub_reply('{"claims": ["Blind claim A.", "Blind claim C."]}')
        costs = []

        def run():
            return self._patched(lambda: C.derive_blind_source_summaries(
                REC, lambda c: costs.append(c)))

        (merged, info), calls = _with_cascade_stub([reply], run)
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["claims"], 2)
        self.assertEqual(merged, ["Blind claim A.", "Blind claim C."])
        self.assertEqual(costs, [Decimal("0.001")])
        self.assertFalse(any("Criminal code" in u for u in calls))


class TestDeriveCountMismatchRetry(unittest.TestCase):
    """CASCADE-7 repair (general): derive_blind_source_summaries makes
    ONE bounded retry per batch on a wrong-count reply (explicit
    expected-count reminder), both calls cost-accounted; a correct
    retry is accepted and merged counts still match the screened
    claims. A persistently wrong count still rejects (no partial
    write path). Offline: stubbed provider only."""

    def test_wrong_count_then_correct_retry_accepted(self):
        wrong = _stub_reply('{"claims": ["only one"]}')
        right = _stub_reply('{"claims": ["Blind claim A.", "Blind claim C."]}', cost="0.002")
        costs = []
        (merged, info), calls = _with_cascade_stub(
            [wrong, right],
            lambda: C.derive_blind_source_summaries(
                REC, lambda c: costs.append(c)))
        self.assertEqual(info["status"], "ok")
        self.assertEqual(merged, ["Blind claim A.", "Blind claim C."])
        self.assertEqual(len(calls), 2)
        self.assertIn("exactly 2", calls[1])
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.002")])

    def test_persistent_wrong_count_still_rejects(self):
        wrong = _stub_reply('{"claims": ["only one"]}')
        costs = []
        (merged, info), calls = _with_cascade_stub(
            [wrong, wrong, wrong],
            lambda: C.derive_blind_source_summaries(
                REC, lambda c: costs.append(c)))
        self.assertIsNone(merged)
        self.assertEqual(info["status"], "count_mismatch")
        self.assertEqual(len(calls), 2)  # initial + one bounded retry
        self.assertEqual(costs, [Decimal("0.001"), Decimal("0.001")])


class TestDetectionUnchanged(unittest.TestCase):
    """Identity-leak / banned-vocab detection must be unchanged by the
    quarantine: a leaking blind mirror still fails even on a carrier
    record, and banned vocab still routes to repair."""

    REC = {"name": "Kirinyaga", "iso3": "KEN", "rec_id": "rid1",
           "summary": "<p>local rules apply here</p>"}
    CTRY = {"KEN": {"name": "Kenya"}}

    def test_identity_leak_still_detected(self):
        probs = C.blind_gate(
            {"blindSourceSummaries": ["life in Kirinyaga is documented"]},
            "admin1", self.REC, self.CTRY, {})
        self.assertTrue(any(p.startswith("blindSourceSummaries:")
                            for p in probs), probs)

    def test_banned_vocab_still_detected_and_routed(self):
        out = {"blindSummary": "the federal framework applies",
               "blindSourceSummaries": ["a report documents strict rules"]}
        self.assertEqual(C.blind_gate(out, "admin1", self.REC,
                                      self.CTRY, {}), [])
        self.assertTrue(C.check_blind_problems(out, "admin1", "rid1"))
        leaking = C._leaking_fields(out, "admin1", self.REC, self.CTRY, {})
        self.assertIn("blindSummary", leaking)

    def test_clean_blind_on_carrier_passes_gates(self):
        out = {"blindSummary": "This state/province has strict rules.",
               "blindSourceSummaries": ["a report documents strict rules"]}
        self.assertEqual(C.blind_gate(out, "admin1", self.REC,
                                      self.CTRY, {}), [])
        self.assertEqual(C.check_blind_problems(out, "admin1", "rid1"), [])


class TestCascade7LaneIdentity(unittest.TestCase):
    def test_run_id_suffix_and_date(self):
        self.assertEqual(
            C._run_id("cascade7"),
            "dossier-quality-cascade-adm1-cascade7-20261226" if C._ADM1
            else "dossier-quality-cascade-cascade7-20261226")
        # CASCADE-6 identity intact (regression)
        self.assertEqual(
            C._run_id("cascade6"),
            "dossier-quality-cascade-adm1-cascade6-20261225" if C._ADM1
            else "dossier-quality-cascade-cascade6-20261225")
        self.assertEqual(C._run_id("cascade5"),
                         "dossier-quality-cascade-adm1-cascade5-20261130"
                         if C._ADM1 else
                         "dossier-quality-cascade-cascade5-20261130")

    def test_manifest_name_parameterized(self):
        self.assertEqual(C._manifest_name("cascade7"),
                         "dossier-quality-manifest-adm1-cascade7.json"
                         if C._ADM1 else
                         "dossier-quality-manifest-cascade7.json")
        self.assertEqual(C._manifest_name("cascade6"),
                         "dossier-quality-manifest-adm1-cascade6.json"
                         if C._ADM1 else
                         "dossier-quality-manifest-cascade6.json")

    def test_forced_lane_constants(self):
        self.assertTrue(str(C.CASCADE7_FORCED).endswith(
            "research/cascade7-forced-inclusion.json"))
        self.assertTrue(str(C.CASCADE6_FORCED).endswith(
            "research/cascade6-forced-inclusion.json"))
        # legacy CASCADE6 alias not rebound to cascade7
        self.assertIn("cascade6", str(C.CASCADE6_FORCED))
        self.assertNotIn("cascade7", str(C.CASCADE6_FORCED))

    def test_cascade7_forced_file_shape(self):
        forced = json.loads(C.CASCADE7_FORCED.read_text(encoding="utf-8"))
        entries = forced["entries"] if isinstance(forced, dict) else forced
        self.assertEqual(len(entries), 74)
        kinds = [e["kind"] for e in entries]
        self.assertEqual(kinds.count("country"), 25)
        self.assertEqual(kinds.count("admin1"), 49)
        allowed = {"prose_references_corrected",
                   "blind_rederive_nonparallel", "restored_source",
                   "unverifiable_quarantine"}
        for e in entries:
            self.assertIn(e["kind"], ("country", "admin1"))
            self.assertTrue(e["rec_id"])
            self.assertTrue(e["reasons"])
            self.assertTrue(set(e["reasons"]) <= allowed, e)
        unver = {(e["kind"], e["rec_id"]) for e in entries
                 if "unverifiable_quarantine" in e["reasons"]}
        self.assertEqual(unver, {
            ("country", "MEX"), ("country", "DZA"),
            ("admin1", "31927357B41082348713023"),
            ("admin1", "27671186B50148357657004")})
        restored = {(e["kind"], e["rec_id"]) for e in entries
                    if "restored_source" in e["reasons"]}
        self.assertEqual(restored,
                         {("admin1", "36201628B47630810559445")})

    def test_cascade6_forced_file_still_intact(self):
        forced = json.loads(C.CASCADE6_FORCED.read_text(encoding="utf-8"))
        entries = forced["entries"] if isinstance(forced, dict) else forced
        self.assertTrue(entries)
        for e in entries:
            self.assertIn(e["kind"], ("country", "admin1"))
            self.assertTrue(e["rec_id"])
            self.assertTrue(e["reasons"])


class TestRerate7FocalLoading(unittest.TestCase):
    """RERATE7 scope is the focal file (no hard-coded lists); frozen
    partners derive from the frozen presync snapshot. Offline: reads
    only local focal/frozen JSON, makes no rerate/model calls.
    Skips when the CASCADE-7 focal file / frozen snapshots are absent
    (fresh checkout) so the gate suite stays hermetic."""

    def test_focal_loading_and_frozen_partners(self):
        import os, subprocess
        focal_path = Path("/tmp/wcape-forensics/focal-cascade7.json")
        frozen_path = HERE / "runs" / "dossier-quality-rerate-cascade7-20261226" / "frozen-presync.json"
        if not focal_path.exists() or not frozen_path.exists():
            self.skipTest("cascade7 focal/frozen artifacts not present")
        doc = json.loads(focal_path.read_text(encoding="utf-8"))
        focals = doc["focals"]
        self.assertEqual(doc["total"], len(focals))
        self.assertEqual(doc["counts"]["country"] + doc["counts"]["adm1"], doc["total"])
        frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
        # every focal has a frozen seed entry (country: value, adm1: prev_final)
        for f in focals:
            if f["kind"] == "country":
                self.assertIn(f["rec_id"], frozen["countries"])
                self.assertIsInstance(frozen["countries"][f["rec_id"]], (int, float))
            else:
                self.assertIn(f["rec_id"], frozen["admin1"])
                self.assertIsInstance(frozen["admin1"][f["rec_id"]]["prev_final"], (int, float))
        # RERATE7 selection logic in-process (env set before import of a
        # fresh interpreter so module-level _ADM1/RERATE7 bind correctly):
        # country lane yields only country focals, adm1 lane only adm1.
        for extra_argv, kind, n_expected in (([], "country", doc["counts"]["country"]),
                                             (["adm1"], "admin1", doc["counts"]["adm1"])):
            env = dict(os.environ, RERATE7="1", OPENROUTER_KEY="dummy")
            code = (
                "import dossier_quality_rerate as R; "
                "fs = R._rerate7_focals(); "
                "assert R.RERATE7 and R._active_focals(), R.RUN_ID; "
                "assert all(f['kind']==%r for f in fs), fs[:3]; "
                "assert len(fs)==%d, len(fs); "
                "assert R.RUN_ID.endswith('cascade7-20261226'), R.RUN_ID; "
                "assert 'cascade7' in R.AGGREGATE.name, R.AGGREGATE; "
                "print(R.RUN_ID, len(fs))" % (kind, n_expected))
            # extra argv after -c lands in sys.argv[1:] at import, so the
            # module-level _ADM1 lane binding is exercised for real.
            out = subprocess.run([sys.executable, "-c", code] + extra_argv,
                                 cwd=str(HERE), env=env, capture_output=True,
                                 text=True, timeout=60)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
