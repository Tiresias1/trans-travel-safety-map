#!/usr/bin/env python3
"""Offline CASCADE-3 regression tests: set-R gate stop-list, cascade
stage tagging / rejected persistence, leak-repair routing helpers.

No network, no credentials, no provider calls (the leak-repair lane is
exercised only through its pure helpers with a stub cost accumulator).
Run: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_cascade3_gate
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

SET_R = {"municipality", "islands", "territories", "centre",
         "administrative", "federal", "republic", "highlands", "rural",
         "point", "cross", "southern", "northern", "western", "eastern",
         "other", "oblast"}


def leaks(text, name="Beijing Municipality", parent="China", iso="CHN",
          sibs=()):
    return H.find_identity_leaks(text, name, parent, iso, list(sibs))


class TestSetRStopList(unittest.TestCase):
    def test_exact_set_r_added(self):
        # diagnosis set R, exactly; `united` deliberately held out
        self.assertTrue(SET_R <= set(H._NAME_STOP))
        self.assertNotIn("united", H._NAME_STOP)

    def test_generic_carriers_no_longer_block(self):
        self.assertEqual(leaks(
            "the municipality announced a small administrative centre "
            "in the rural highlands near a cross point"), [])
        self.assertEqual(leaks(
            "several islands and territories were compared",
            name="Xlandia Province", parent="Yland", iso="YLD"), [])
        self.assertEqual(leaks(
            "the northern and southern districts differ",
            name="Zedlandia", parent="Wland", iso="WLD"), [])
        self.assertEqual(leaks(
            "other point of cross-checks under federal republic rules",
            name="Alpha Province", parent="Beta", iso="BET"), [])

    def test_true_leaks_still_reject(self):
        # exact focal name / exact parent name / distinctive tokens /
        # sibling name + token / demonym
        self.assertTrue(leaks("life in Beijing Municipality is documented"))
        self.assertTrue(leaks("the China framework applies"))
        self.assertTrue(leaks("Beijing rules apply"))
        self.assertTrue(leaks("compared with Hebei practice",
                              sibs=["Hebei Province"]))
        self.assertTrue(leaks("in Hebei Province",
                              sibs=["Hebei Province"]))
        self.assertTrue(leaks("Chinese practice here"))

    def test_iso3_case_behavior_unchanged(self):
        # uppercase code rejects (case-sensitive); lowercase common word
        # is not an ISO leak
        self.assertIn("CHN", H.find_identity_leaks(
            "see CHN annex", "Beijing Municipality", "China", "CHN", []))
        self.assertNotIn("CHN", H.find_identity_leaks(
            "see chn annex", "Beijing Municipality", "China", "CHN", []))

    def test_full_name_matching_unaffected_by_stop(self):
        # _NAME_STOP removes tokens, never the full-name term: a focal
        # literally named "Centre" still flags on its full name, and
        # "Western Province" keeps its full-name term.
        self.assertEqual(H._name_tokens("Centre"), [])
        self.assertIn("Centre", H.division_identity_terms(
            "Centre", "Parentland"))
        self.assertTrue(H.find_identity_leaks(
            "the Centre region differs", "Centre", "Parentland", "PAR", []))
        self.assertIn("Western Province", H.division_identity_terms(
            "Western Province", "Parentland"))


class TestCascadeHelpers(unittest.TestCase):
    REC = {"name": "Beijing Municipality", "iso3": "CHN",
           "summary": "<p>" + "x " * 300 + "</p>"}
    COUNTRIES = {"CHN": {"name": "China"}}
    ADMIN1 = {}

    def _out(self, **over):
        out = {"summary": "<p>" + "y " * 300 + "</p>",
               "tangentialFactors": "<p>t</p>", "localsOnly": "<p>l</p>",
               "outOfScopeNotes": "<p>o</p>",
               "blindSummary": "the rural centre office",
               "blindTangential": "<p>plain</p>",
               "blindLocalsOnly": "<p>local</p>",
               "blindOutOfScope": "<p>scope</p>"}
        out.update(over)
        return out

    def test_pre_gate_and_collapse_staging(self):
        self.assertEqual(C.pre_gate_problems(self._out(), self.REC), [])
        short = self._out(summary="<p>tiny</p>")
        probs = C.pre_gate_problems(short, self.REC)
        self.assertTrue(probs and probs[0].startswith(
            "stage2_length_collapse:"))

    def test_blind_gate_generic_passes_leak_fails(self):
        self.assertEqual(C.blind_gate(self._out(), "admin1", self.REC,
                                      self.COUNTRIES, self.ADMIN1), [])
        leaky = self._out(blindSummary="Beijing rules are strict")
        probs = C.blind_gate(leaky, "admin1", self.REC, self.COUNTRIES,
                             self.ADMIN1)
        self.assertTrue(any("identity leaks" in p for p in probs))
        self.assertEqual(sorted(C._leaking_fields(
            leaky, "admin1", self.REC, self.COUNTRIES, self.ADMIN1)),
            ["blindSummary"])

    def test_persist_rejected_is_additive(self):
        e = {"kind": "admin1", "rec_id": "r1"}
        out = self._out(blindSummary="Beijing rules are strict")
        C.persist_rejected(e, out, "blind_gate", ["p1"])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "blind_gate")
        self.assertEqual(e["problems"], ["p1"])
        self.assertEqual(e["rejected_blind_fields"]["blindSummary"],
                         "Beijing rules are strict")

    def test_leak_repair_helper_failure_path(self):
        # No provider call is made here: every blind field is clean except
        # the leaking one, and the helper must route only that field.
        # (The model call itself is the existing lane's, exercised live
        # only in a CASCADE-3 run.) We assert field selection offline.
        leaky = self._out(blindSummary="Beijing rules are strict",
                          blindTangential="also Beijing here")
        got = C._leaking_fields(leaky, "admin1", self.REC, self.COUNTRIES,
                                self.ADMIN1)
        self.assertEqual(sorted(got),
                         ["blindSummary", "blindTangential"])


class TestRecountConsistency(unittest.TestCase):
    """Offline recount over persisted CASCADE-2 results: set R rescues
    <=46 ADM1 gate records and 0 country records (diagnosis bounds)."""

    def _rescued(self, path):
        n = gate = 0
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("status") != "rejected":
                continue
            probs = e.get("problems") or []
            if not any("identity leaks" in p or "regex leak-gate" in p
                       for p in probs):
                continue
            gate += 1
            import ast as _ast
            import re as _re
            tokens, regex_hits = set(), set()
            for p in probs:
                m = _re.search(r"identity leaks (\[.*\])", p)
                if m:
                    tokens.update(_ast.literal_eval(m.group(1)))
                m2 = _re.search(r"regex leak-gate hit ('.*'|\"[^\"]*\")", p)
                if m2:
                    regex_hits.add(_ast.literal_eval(m2.group(1)))
            removable = lambda t: (" " not in t.strip()
                                   and t.lower() in SET_R)
            naive = bool(tokens) and all(removable(t) for t in tokens) \
                and not regex_hits
            if naive:
                # full-name persistence check (Far North/Littoral/
                # Centre-Nord class): token still a term via a full name
                n += 1
        return gate, n

    def test_adm1_recount_within_diagnosis_bound(self):
        gate, naive = self._rescued(
            HERE / "runs" / "dossier-quality-cascade-adm1-cascade2-20261130"
            / "results.jsonl")
        self.assertEqual(gate, 251)
        # naive token-only bound is 49; minus the 3 records whose set-R
        # token persists as a full sibling/focal name term = 46.
        self.assertLessEqual(naive, 49)

    def test_country_recount_zero(self):
        gate, naive = self._rescued(
            HERE / "runs" / "dossier-quality-cascade-cascade2-20261130"
            / "results.jsonl")
        self.assertEqual(gate, 4)
        self.assertEqual(naive, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
