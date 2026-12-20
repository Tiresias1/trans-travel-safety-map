#!/usr/bin/env python3
"""Offline CASCADE-4 regression tests: numeric length target in
build_user, CASCADE4 scope derivation (gap_no_json + length-collapse
only -- true leaks and prose-validator failures excluded), and
true-leak rejection preserved. No network/credentials/model calls.
Run: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_cascade4_gate
"""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import harness as H  # noqa: E402
import consolidate_record as CR  # noqa: E402


def _rec(summary_len):
    return {"name": "Testland Province", "iso3": "TST",
            "summary": "<p>" + "x " * (summary_len // 2) + "</p>",
            "sources": []}


class TestLengthTarget(unittest.TestCase):
    def test_substantial_summary_gets_numeric_target(self):
        rec = _rec(2000)
        u = CR.build_user(rec, "")
        self.assertIn("LENGTH TARGET", u)
        self.assertIn("2007", u)  # exact char count of the fixture summary
        self.assertIn("1003", u)  # floor = len // 2

    def test_short_summary_no_target(self):
        u = CR.build_user(_rec(100), "")
        self.assertNotIn("LENGTH TARGET", u)

    def test_admin1_truncated_reference_still_gets_true_length(self):
        # ADM1 lane truncates the shown reference to 600 chars, but the
        # target must state the FULL existing length.
        rec = _rec(3000)
        u = CR.build_user(rec, "parent framework text")
        self.assertIn("LENGTH TARGET", u)
        self.assertIn("3007", u)


class TestCascade4ScopeDerivation(unittest.TestCase):
    """Mirror of the CASCADE4 scope predicate over persisted
    CASCADE-3 results: gap_no_json + length-collapse only."""

    def _subset(self, path):
        out = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("status") == "gap_no_json" or (
                    e.get("status") == "rejected" and any(
                        "length_collapse" in str(p)
                        for p in (e.get("problems") or []))):
                out[e["rec_id"]] = e
        return out

    def test_adm1_subset_is_29_gap11_collapse18(self):
        sub = self._subset(HERE / "runs"
                           / "dossier-quality-cascade-adm1-cascade3-20261130"
                           / "results.jsonl")
        self.assertEqual(len(sub), 29)
        self.assertEqual(sum(1 for e in sub.values()
                             if e["status"] == "gap_no_json"), 11)

    def test_country_subset_is_empty(self):
        sub = self._subset(HERE / "runs"
                           / "dossier-quality-cascade-cascade3-20261130"
                           / "results.jsonl")
        self.assertEqual(len(sub), 0)

    def test_true_leak_and_prose_failures_excluded(self):
        sub = self._subset(HERE / "runs"
                           / "dossier-quality-cascade-adm1-cascade3-20261130"
                           / "results.jsonl")
        names = {e.get("name") for e in sub.values()}
        for excluded in ("Kirinyaga", "Delta Amacuro", "Saint John Figtree",
                         "San Fernando", "BEJA", "Inhambane", "Missouri",
                         "Solothurn", "Sipaliwini"):
            self.assertNotIn(excluded, names)


class TestTrueLeaksStillReject(unittest.TestCase):
    def test_exact_focal_and_distinctive_tokens_reject(self):
        self.assertTrue(H.find_identity_leaks(
            "life in Kirinyaga is documented", "Kirinyaga", "Kenya", "KEN", []))
        self.assertTrue(H.find_identity_leaks(
            "the delta region differs", "Delta Amacuro", "Venezuela", "VEN", []))
        self.assertTrue(H.find_identity_leaks(
            "Saint John Figtree parish affairs", "Saint John Figtree",
            "Saint Kitts and Nevis", "KNA", []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
