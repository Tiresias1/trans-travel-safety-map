"""Machine-checkable pipeline invariants (see research/PIPELINE_INVARIANTS.md).

These tests guard against regressions of defects fixed in Nov 2026:
name-collision score sync, missing operative-parent overrides, and
record-meta/score references leaking into source summaries.
"""
import json
import re
import sys
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research" / "experiments"
                        / "country-calibration-audit" / "five-way"))
import harness as H  # noqa: E402  (shared neutralizer + renderer)


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class TestPipelineInvariants(unittest.TestCase):
    def test_invariants_doc_exists(self):
        self.assertTrue((ROOT / "research" / "PIPELINE_INVARIANTS.md").exists())

    def test_florida_name_collision_not_resynced(self):
        # Two divisions named Florida (USA, URY) must not share provenance
        # source or score; a name-keyed sync would make them identical.
        a = load("admin1.json")
        fl = [r for r in a.values() if r.get("name") == "Florida"]
        self.assertGreaterEqual(len(fl), 2)
        usa = next(r for r in fl if r.get("iso3") == "USA")
        ury = next(r for r in fl if r.get("iso3") == "URY")
        self.assertNotEqual(usa.get("score"), ury.get("score"))
        self.assertNotEqual(
            usa.get("derivedFrom", {}).get("source"),
            ury.get("derivedFrom", {}).get("source"),
        )

    def test_occupied_regions_have_operative_parent(self):
        a = load("admin1.json")
        for sid in [
            "14850775B24260608407062",  # Crimea
            "14850775B70667807354554",  # Sevastopol
            "14850775B15615817748403",  # Donetsk
            "14850775B31033086218351",  # Luhansk
        ]:
            rec = a[sid]
            self.assertEqual(rec.get("operativeParent"), "RUS", sid)
            self.assertTrue(rec.get("operativeParentNote"), sid)
            # real dossiers, not stubs
            self.assertGreater(len(rec.get("summary", "")), 800, sid)
            self.assertGreater(len(rec.get("blindSummary", "")), 800, sid)

    def test_no_record_meta_in_sources(self):
        # First-line regex guard; paraphrases need the periodic LLM audit.
        pat = re.compile(
            r"for this record|record's (national )?score|"
            r"baseline behind|the claim this record relies on|"
            r"this record rests|supplies this record",
            re.I,
        )
        for fn in ("countries.json", "admin1.json"):
            d = load(fn)
            for rid, rec in d.items():
                if not isinstance(rec, dict):
                    continue
                texts = [
                    s.get("summary", "")
                    for s in rec.get("sources", []) or []
                    if isinstance(s, dict)
                ] + list(rec.get("blindSourceSummaries", []) or [])
                for t in texts:
                    self.assertIsNone(pat.search(t), f"{fn}:{rid}: {t[:120]}")


class TestBlindingInvariants(unittest.TestCase):
    """2026-11-21 blinding overhaul: single-render + leak gate."""

    @staticmethod
    def _fixture():
        countries = {"XXX": {
            "name": "Parentland", "score": "0.5",
            "blindSummary": "PARENT BLIND SUMMARY UNIQUEFRAME",
            "blindTangential": "PARENT TANG", "blindLocalsOnly": "PARENT LOC",
            "blindSourceSummaries": []}}
        admin1 = {"XDIV1": {
            "iso3": "XXX", "name": "Regionone", "score": 0.5,
            "summary": "PLAIN SUMMARY SHOULD NOT RENDER",
            "blindSummary": "UNIQUEFACTPHRASE for this division",
            "blindSourceSummaries": [], "blindTangential": "",
            "blindLocalsOnly": "", "blindOutOfScope": ""}}
        return admin1, countries

    def test_no_duplicate_evidence_rendering(self):
        # The rendered dossier contains the blindSummary content exactly
        # once, and the canonical build_dossier appends nothing for a
        # record that has a blindSummary (single-render rule).
        admin1, countries = self._fixture()
        dossier = H.render_admin1_dossier("XDIV1", "XXX", admin1, countries)
        self.assertEqual(dossier.count("UNIQUEFACTPHRASE"), 1)
        self.assertNotIn("PLAIN SUMMARY SHOULD NOT RENDER", dossier)
        import global_adm1_iterative as GA
        local = H.neutralize(admin1["XDIV1"]["blindSummary"], "Regionone",
                             "XXX", "Parentland")
        self.assertEqual(GA.build_dossier(dossier, local, True), dossier)
        appended = GA.build_dossier(dossier, local, False)
        self.assertEqual(appended.count("UNIQUEFACTPHRASE"), 2)  # only when no blind
        self.assertIn("DIVISION LOCAL EVIDENCE", appended)

    def test_neutralize_removes_demonyms_and_institutions(self):
        out = H.neutralize(
            "The Scottish Parliament and Police Scotland in Scotland "
            "(United Kingdom, GBR) ruled.",
            "Scotland", "GBR", "United Kingdom")
        self.assertNotIn("Scottish", out)
        self.assertNotIn("Scotland", out)
        self.assertNotIn("Parliament", out)
        self.assertNotIn("GBR", out)

    def test_leak_gate_on_four_uk_nations(self):
        admin1, countries = H.load_admin1(), H.load_countries()
        gbr = {sid: r for sid, r in admin1.items() if r.get("iso3") == "GBR"}
        self.assertEqual({r.get("name") for r in gbr.values()},
                         {"Scotland", "Wales", "Northern Ireland", "England"})
        siblings = [str(r.get("name") or "") for r in gbr.values()]
        for sid, rec in gbr.items():
            dossier = H.render_admin1_dossier(sid, "GBR", admin1, countries)
            leaks = H.find_identity_leaks(
                dossier, str(rec.get("name") or ""),
                str(countries["GBR"].get("name") or ""), "GBR", siblings)
            self.assertEqual(leaks, [], f"{rec.get('name')}: {leaks}")


class TestDriftMonitor(unittest.TestCase):
    """check_drift: synthetic unit tests + report-only real-data gate."""

    @staticmethod
    def _synthetic():
        countries = {"AAA": {"score": 0.44}, "BBB": {"score": 0.50}}
        admin1 = {
            # group 0.06 above its parent -> must flag
            "a1": {"iso3": "AAA", "score": 0.50},
            "a2": {"iso3": "AAA", "score": 0.50},
            "a3": {"iso3": "AAA", "score": 0.50},
            # group at its parent -> must not flag
            "b1": {"iso3": "BBB", "score": 0.50},
            "b2": {"iso3": "BBB", "score": 0.50},
            "b3": {"iso3": "BBB", "score": 0.50},
        }
        return admin1, countries

    def test_flags_group_above_parent(self):
        import check_drift
        admin1, countries = self._synthetic()
        report = check_drift.compute_drift(admin1, countries, threshold=0.03)
        self.assertEqual(report["flagged"], ["AAA"])
        row = next(r for r in report["rows"] if r["iso3"] == "AAA")
        self.assertAlmostEqual(row["median_deviation"], 0.06)
        self.assertAlmostEqual(row["max_abs_deviation"], 0.06)

    def test_does_not_flag_group_at_parent(self):
        import check_drift
        admin1, countries = self._synthetic()
        report = check_drift.compute_drift(admin1, countries, threshold=0.03)
        self.assertNotIn("BBB", report["flagged"])
        row = next(r for r in report["rows"] if r["iso3"] == "BBB")
        self.assertAlmostEqual(row["median_deviation"], 0.0)

    def test_real_data_report_only(self):
        # Manual/warning-level gate: historical data may flag; never fail.
        import check_drift
        report = check_drift.compute_drift(load("admin1.json"),
                                           load("countries.json"))
        self.assertTrue(report["rows"])
        self.assertIn("median_deviation", report["rows"][0])
        if report["flagged"]:
            warnings.warn(f"drift check flags {len(report['flagged'])} ISO3 "
                          f"groups: {','.join(report['flagged'][:10])}")

    def test_parent_anchor_knobs(self):
        import global_adm1_iterative as GA
        self.assertEqual(GA.PARENT_ANCHOR_FRACTION, 0.0)  # legacy default
        self.assertFalse(GA.SEED_ESTIMATED_AT_PARENT)
        self.assertTrue(GA.is_anchor_iteration(5, 0.20))
        self.assertFalse(GA.is_anchor_iteration(4, 0.20))
        self.assertFalse(GA.is_anchor_iteration(5, 0.0))
        self.assertTrue(GA.is_parent_region(GA.parent_region_for("GBR")))
        # seed provenance covers every seeded record with source + parent
        admin1, countries = self._synthetic()
        prov = GA.build_seed_provenance(
            {"a1": {"iso3": "AAA", "score": 0.50, "iterativeScore": 0.51, "estimated": True}},
            countries, {"a1:Region": 0.50}, {"a1:Region": "AAA"},
            seed_estimated_at_parent=True)
        rec = prov["records"]["a1:Region"]
        self.assertEqual(rec["seed"], 0.44)  # current parent, not shipped 0.51
        self.assertEqual(rec["seed_source"], "parent_current_score")


class TestUKRebuildRules(unittest.TestCase):
    """2026-11-30 UK-rebuild rules: political/deviation signals,
    cross-division source attribution, parent-content repair, and
    generalised dominant-division attribution (tools/consolidate_record.py)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "tools"))
        import consolidate_record as CR
        cls.CR = CR

    def test_political_deviation_signal_detected(self):
        # (a) blocked/attempted/overridden reforms are stance signals.
        blocked = ("A Gender Recognition Reform (Scotland) Bill passed in "
                   "December 2022 by 86-39 was blocked by the UK government "
                   "under section 35 of the Scotland Act 1998, the first ever "
                   "use of that power, and never took effect.")
        self.assertTrue(self.CR.has_political_deviation_signal(blocked))
        self.assertFalse(self.CR.has_political_deviation_signal(
            "Same-sex marriage is legal since 2014."))
        self.assertFalse(self.CR.has_political_deviation_signal(""))

    def test_political_signal_rule_in_prompt(self):
        for phrase in ("POLITICAL/DEVIATION SIGNALS", "DIRECTION OF PREEMPTION",
                       "CROSS-DIVISION SOURCE ATTRIBUTION", "PARENT-CONTENT REPAIR",
                       "DOMINANT-DIVISION ATTRIBUTION"):
            self.assertIn(phrase, self.CR.SYSTEM)

    def test_cross_division_source_eligibility(self):
        # (b) a source about division X is eligible for X regardless of filing.
        scot = ("Judge Lady Ross ruled Scotland's prison service guidance "
                "unlawful; sex segregation must rest on a lawful basis.")
        self.assertTrue(self.CR.cross_division_eligible(scot, "Scotland"))
        self.assertFalse(self.CR.cross_division_eligible(
            "British Transport Police amended strip-search policy.", "Scotland"))
        self.assertFalse(self.CR.cross_division_eligible(scot, ""))

    def test_parent_content_repair_trigger(self):
        # (c) an operative division fact in parent text triggers repair;
        # a bare extent mention does not.
        parent = ("Custody practice in Scotland has been litigated "
                  "directly: on 19 June 2026 Judge Lady Ross ruled the "
                  "Scottish Prison Service's guidance unlawful.")
        self.assertTrue(self.CR.division_specific_fact_in_parent(
            parent, "Scotland"))
        extent_only = "Northern Ireland is still assessing the ruling."
        self.assertFalse(self.CR.division_specific_fact_in_parent(
            extent_only, "Scotland"))
        self.assertFalse(self.CR.division_specific_fact_in_parent("", "Scotland"))

    def test_dominant_division_generalised(self):
        # (d) majority-population + governing-majority, not UK-named.
        self.assertTrue(self.CR.dominant_division_applies(0.85, True))
        self.assertFalse(self.CR.dominant_division_applies(0.40, True))
        self.assertFalse(self.CR.dominant_division_applies(0.85, False))
        self.assertFalse(self.CR.dominant_division_applies(None, True))
        # prompt states the rule generally (England is the instance)
        norm = " ".join(self.CR.SYSTEM.split())
        self.assertIn("the England/United Kingdom case is the instance", norm)
        self.assertIn("carried by", norm)


if __name__ == "__main__":
    unittest.main()