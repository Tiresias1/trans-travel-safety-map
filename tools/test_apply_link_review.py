#!/usr/bin/env python3
"""Offline tests for tools/apply_link_review.py (general per-URL verdict
applier). Tmp fixtures only: no network, no real-data mutation.
Run: python3 tools/test_apply_link_review.py
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import apply_link_review as ALR  # noqa: E402

DROP = "https://example.org/khoi-heritage-case#gsc.tab=0"
DROP_BASE = "https://example.org/khoi-heritage-case"
KEEP = "https://example.org/trans-stadium-incident"
UNVER = "https://example.org/blocked-page"
OTHER = "https://example.org/unreviewed-source"

VERDICTS = {
    DROP_BASE: {"url": DROP_BASE, "keep": False, "on_topic": False,
                "context_only": False, "rewritten_summary": None,
                "note": "off-topic"},
    KEEP: {"url": KEEP, "keep": True, "on_topic": True,
           "context_only": False,
           "rewritten_summary": "REWRITTEN (must NOT be applied)",
           "note": "keep"},
    UNVER: {"url": UNVER, "keep": None, "on_topic": None,
            "context_only": False, "rewritten_summary": None,
            "note": "unverifiable"},
}


def make_rec(sources=None, blind=None, prose="The Khoi heritage ruling "
             "shaped consultation law."):
    rec = {
        "name": "Testland",
        "summary": f"<p>{prose}</p>",
        "displaySummary": "<p>Display prose.</p>",
        "blindSummary": "<p>Blind prose.</p>",
        "sources": sources if sources is not None else [
            {"url": DROP, "title": "Khoi Heritage Case",
             "summary": "Khoi consultation rights heritage case."},
            {"url": KEEP, "title": "Stadium Incident",
             "summary": "Original keep summary, accurate."},
            {"url": UNVER, "summary": "Blocked page summary."},
            {"url": OTHER, "summary": "Unreviewed."},
        ],
        "needsIntake": False,
    }
    if blind is not None:
        rec["blindSourceSummaries"] = blind
    return rec


class TestApplyRecord(unittest.TestCase):
    def test_keep_false_pruned_below_two_sets_needs_intake(self):
        rec = make_rec(sources=[
            {"url": DROP, "summary": "Khoi heritage."},
            {"url": KEEP, "summary": "original"}])
        self.assertTrue(ALR.apply_record(rec, VERDICTS))
        self.assertEqual([s["url"] for s in rec["sources"]], [KEEP])
        self.assertTrue(rec["needsIntake"])

    def test_keep_true_retained_unchanged_no_rewrite(self):
        rec = make_rec()
        ALR.apply_record(rec, VERDICTS)
        kept = {s["url"]: s for s in rec["sources"]}
        self.assertIn(KEEP, kept)
        self.assertEqual(kept[KEEP]["summary"],
                         "Original keep summary, accurate.")

    def test_unverifiable_left_in_place(self):
        rec = make_rec()
        ALR.apply_record(rec, VERDICTS)
        urls = [s["url"] for s in rec["sources"]]
        self.assertIn(UNVER, urls)
        self.assertIn(OTHER, urls)  # unreviewed also untouched
        self.assertNotIn(DROP, urls)

    def test_blind_mirror_lockstep_only_when_parallel(self):
        rec = make_rec(blind=["b-drop", "b-keep", "b-unver", "b-other"])
        ALR.apply_record(rec, VERDICTS)
        self.assertEqual(rec["blindSourceSummaries"],
                         ["b-keep", "b-unver", "b-other"])
        self.assertEqual(len(rec["blindSourceSummaries"]),
                         len(rec["sources"]))

    def test_nonparallel_blind_untouched(self):
        rec = make_rec(blind=["only-one-blind-entry"])
        ALR.apply_record(rec, VERDICTS)
        self.assertEqual(rec["blindSourceSummaries"],
                         ["only-one-blind-entry"])
        self.assertNotIn(DROP, [s["url"] for s in rec["sources"]])

    def test_prose_fields_never_mutated(self):
        rec = make_rec(blind=["b-drop", "b-keep", "b-unver", "b-other"])
        before = {k: copy.deepcopy(rec[k]) for k in
                  ("summary", "displaySummary", "blindSummary")}
        ALR.apply_record(rec, VERDICTS)
        for k, v in before.items():
            self.assertEqual(rec[k], v, k)

    def test_all_pruned_lands_empty_and_needs_intake(self):
        rec = make_rec(sources=[{"url": DROP_BASE, "summary": "x"}])
        ALR.apply_record(rec, VERDICTS)
        self.assertEqual(rec["sources"], [])
        self.assertTrue(rec["needsIntake"])

    def test_on_topic_context_only_retained(self):
        # on_topic=true context_only is record-relative ("wrong
        # jurisdiction for that one record"), never globally off-topic:
        # retained unchanged even though keep=false.
        v = dict(VERDICTS)
        v[KEEP] = {"url": KEEP, "keep": False, "on_topic": True,
                   "context_only": True,
                   "rewritten_summary": "REWRITTEN (must NOT)"}
        rec = make_rec(sources=[{"url": KEEP, "summary": "s"},
                                {"url": OTHER, "summary": "o"}])
        ALR.apply_record(rec, v)
        self.assertEqual([s["url"] for s in rec["sources"]], [KEEP, OTHER])
        self.assertEqual(rec["sources"][0]["summary"], "s")
        e = ALR.record_entry("X", "country", rec, v)
        self.assertEqual(e["pruned_urls"], [])
        self.assertEqual(e["retained_context_only_urls"], [KEEP])
        self.assertEqual(e["retained_on_topic_urls"], [KEEP])

    def test_on_topic_false_pruned_even_without_context_only_flag(self):
        # keep=false AND on_topic=false is content-intrinsic off-topic:
        # pruned (and <2 sets needsIntake) regardless of context_only.
        v = dict(VERDICTS)
        v[KEEP] = {"url": KEEP, "keep": False, "on_topic": False,
                   "context_only": False}
        rec = make_rec(sources=[{"url": KEEP, "summary": "s"},
                                {"url": OTHER, "summary": "o"}])
        ALR.apply_record(rec, v)
        self.assertEqual([s["url"] for s in rec["sources"]], [OTHER])
        self.assertTrue(rec["needsIntake"])

    def test_keep_true_on_topic_false_retained_not_pruned(self):
        # Pruning requires keep=false AND on_topic=false jointly;
        # an inconsistent keep=true/on_topic=false verdict is not
        # pruned by this applier (it also does not rescue the
        # relevance gate -- see test_source_relevance).
        v = dict(VERDICTS)
        v[KEEP] = {"url": KEEP, "keep": True, "on_topic": False,
                   "context_only": False}
        rec = make_rec(sources=[{"url": KEEP, "summary": "s"},
                                {"url": OTHER, "summary": "o"}])
        ALR.apply_record(rec, v)
        self.assertEqual([s["url"] for s in rec["sources"]], [KEEP, OTHER])
        e = ALR.record_entry("Y", "country", make_rec(
            sources=[{"url": KEEP, "summary": "s"}]), v)
        self.assertEqual(e["pruned_urls"], [])
        self.assertEqual(e["retained_on_topic_urls"], [])


class TestUrlMatching(unittest.TestCase):
    def test_fragment_normalization(self):
        self.assertEqual(ALR.normalize_url(DROP), DROP_BASE)
        v = ALR.find_verdict(DROP, VERDICTS)
        self.assertIsNotNone(v)
        self.assertIs(v["keep"], False)

    def test_prefix_match_both_directions(self):
        # verdict URL is a prefix of the stored source URL
        vmap = {"https://example.org/a": {"keep": False}}
        hit = ALR.find_verdict("https://example.org/a/deeper/page", vmap)
        self.assertEqual(hit, {"keep": False})
        # stored source URL is a prefix of the verdict URL
        hit2 = ALR.find_verdict("https://example.org/a", vmap)
        self.assertEqual(hit2, {"keep": False})
        self.assertIsNone(ALR.find_verdict("https://example.org/zzz", vmap))

    def test_gsc_tab_fragment(self):
        url = KEEP + "#gsc.tab=0"
        self.assertIs(ALR.find_verdict(url, VERDICTS)["keep"], True)


class TestScopeAndDryRun(unittest.TestCase):
    def _seed_review_dir(self, d):
        rd = Path(d) / "link_review"
        rd.mkdir()
        for i, (u, v) in enumerate(VERDICTS.items()):
            (rd / f"seed{i}.json").write_text(json.dumps(v))
        return rd

    def test_record_entry_and_prose_flag(self):
        rec = make_rec(blind=["b1", "b2", "b3", "b4"])
        e = ALR.record_entry("AAA", "country", rec, VERDICTS)
        self.assertEqual(e["key"], "AAA")
        self.assertEqual(e["kind"], "country")
        self.assertEqual(e["pruned_urls"], [DROP])
        self.assertEqual(e["kept_reviewed_urls"], [KEEP])
        self.assertEqual(e["retained_context_only_urls"], [])
        self.assertEqual(e["retained_on_topic_urls"], [KEEP])
        self.assertEqual(e["unverifiable_urls"], [UNVER])
        self.assertEqual(e["sources_before"], 4)
        self.assertEqual(e["sources_after"], 3)
        self.assertFalse(e["needsIntake"])
        self.assertTrue(e["blind_parallel"])
        # "Khoi" from the pruned source appears in prose summary
        self.assertTrue(e["prose_references_pruned"])
        self.assertIn("Khoi", e["prose_matched_tokens"])

    def test_prose_flag_false_when_no_overlap(self):
        rec = make_rec(prose="Ordinary prose about roads and schools.")
        rec["sources"][0] = {"url": DROP_BASE, "title": "Erzurum Ruling",
                             "summary": "Erzurum council minutes."}
        e = ALR.record_entry("BBB", "admin1", rec, VERDICTS)
        self.assertFalse(e["prose_references_pruned"])

    def test_unreviewed_record_no_entry(self):
        rec = make_rec(sources=[{"url": OTHER, "summary": "o"}])
        self.assertIsNone(ALR.record_entry("CCC", "country", rec, VERDICTS))

    def test_build_scope_totals_and_unverifiable_carriers(self):
        countries = {"AAA": make_rec()}
        admin1 = {"adm1key123": make_rec(sources=[
            {"url": UNVER, "summary": "blocked"}])}
        scope = ALR.build_scope(countries, admin1, VERDICTS)
        t = scope["totals"]
        self.assertEqual(t["records_carrying_reviewed"], 2)
        self.assertEqual(t["records_affected"], 1)
        self.assertEqual(t["sources_pruned"], 1)
        self.assertEqual(t["records_carrying_unverifiable"], 2)
        carriers = scope["unverifiable_carriers"][UNVER]
        keys = {(c["kind"], c["key"]) for c in carriers}
        self.assertEqual(keys, {("country", "AAA"),
                                ("admin1", "adm1key123")})
        # build_scope must not mutate
        self.assertEqual(len(countries["AAA"]["sources"]), 4)

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            countries = {"AAA": make_rec(blind=["a", "b", "c", "d"])}
            admin1 = {"k1": make_rec(sources=[{"url": UNVER,
                                               "summary": "x"}])}
            cp, ap = d / "countries.json", d / "admin1.json"
            cp.write_text(json.dumps(countries))
            ap.write_text(json.dumps(admin1))
            before = (cp.read_bytes(), ap.read_bytes())
            rd = self._seed_review_dir(d)
            rc = ALR.main(["--dry-run", "--review-dir", str(rd),
                           "--countries", str(cp),
                           "--admin1", str(ap),
                           "--scope-out", str(d / "scope.json")])
            self.assertEqual(rc, 0)
            self.assertEqual((cp.read_bytes(), ap.read_bytes()), before)
            self.assertTrue((d / "scope.json").exists())

    def test_apply_mode_writes_tmp_fixtures(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            countries = {"AAA": make_rec(blind=["a", "b", "c", "d"])}
            cp, ap = d / "countries.json", d / "admin1.json"
            cp.write_text(json.dumps(countries))
            ap.write_text(json.dumps({}))
            rd = self._seed_review_dir(d)
            rc = ALR.main(["--apply", "--review-dir", str(rd),
                           "--countries", str(cp),
                           "--admin1", str(ap),
                           "--scope-out", str(d / "scope.json")])
            self.assertEqual(rc, 0)
            out = json.loads(cp.read_text())
            urls = [s["url"] for s in out["AAA"]["sources"]]
            self.assertNotIn(DROP, urls)
            self.assertIn(KEEP, urls)
            self.assertEqual(out["AAA"]["blindSourceSummaries"],
                             ["b", "c", "d"])

    def test_load_verdicts_excludes_underscore(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "abc123.json").write_text(json.dumps(
                {"url": KEEP, "keep": True}))
            (d / "_summary.json").write_text(json.dumps(
                {"url": "https://example.org/nope", "keep": True}))
            v = ALR.load_verdicts(d)
            self.assertEqual(set(v), {KEEP})


if __name__ == "__main__":
    unittest.main(verbosity=2)
