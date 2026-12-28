#!/usr/bin/env python3
"""Offline CASCADE-8 sync regression tests (RERATE8 mode of
sync_rerate_finals_broader.py + adm1_sync_finals.py, mirroring RERATE6).

Tiny synthetic records + mock aggregates in tmp dirs only: no network, no
model calls, no writes under data/. Covers: RERATE8 selects the cascade8
aggregates and takes precedence over RERATE6 (RERATE6 still works); only
focals (per focal-cascade8.json, no hard-coded lists) get new
score/iterativeScore (+ provenance/ratedAt/band); derived fields
(rank/worldRank/countryRank/divisionSpread/lowEndUncertain/band) recompute
cleanly; record-wise verification passes with unexpected=0 and rejects
sources/prose/blind mutations on focals and non-focals alike.

Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade8_sync.py -q
"""
from __future__ import annotations
import copy, importlib, json, os, shutil, statistics, sys, tempfile, unittest
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import build_data as BD  # noqa: E402


def _fresh_module(name, env):
    """Import a sync script fresh so its module-level env flags bind."""
    for k in ("RERATE3", "RERATE4", "RERATE5", "RERATE6", "RERATE7", "RERATE8", "FOCAL7_PATH", "FOCAL8_PATH"):
        os.environ.pop(k, None)
    os.environ.update(env)
    sys.modules.pop(name, None)
    try:
        return importlib.import_module(name)
    finally:
        for k in ("RERATE3", "RERATE4", "RERATE5", "RERATE6", "RERATE7", "RERATE8", "FOCAL7_PATH", "FOCAL8_PATH"):
            os.environ.pop(k, None)


def _rec(rid, score, iso3=None):
    return {
        "name": f"Name-{rid}", "iso3": iso3 or rid, "score": score,
        "iterativeScore": score, "band": BD.band_label(score),
        "summary": f"<p>Prose for {rid}.</p>", "ratedAt": "2026-01-01",
        "scoreProvenance": "prior provenance",
        "sources": [{"url": f"https://example.org/{rid}", "title": "T",
                     "summary": f"Source summary {rid}."}],
        "blindSummary": f"Blind prose {rid}.",
        "blindSourceSummaries": [f"Blind source summary {rid}."],
    }


def _final(rid, kind, final, seed=0.1, fully=True):
    return {"kind": kind, "rec_id": rid, "seed_previous_final": seed,
            "rerate_final": final, "n_pairs_ok": 4, "n_pairs_completed": 6,
            "fully_rerated": fully, "cost_usd": "0.01"}


def _recompute_derived(countries, admin1):
    """Mirror tools/build_data.py derived recomputation on tiny docs."""
    for r in countries.values():
        r["band"] = BD.band_label(r["score"])
    BD.add_ranks(countries, len(countries))
    by_iso = {}
    for r in admin1.values():
        if r.get("inherited") or not isinstance(r.get("score"), (int, float)):
            continue
        by_iso.setdefault(r.get("parentIso3") or r.get("iso3"), []).append(float(r["score"]))
    for iso, scores in by_iso.items():
        c = countries.get(iso)
        if c is not None and len(scores) >= 3:
            c["divisionSpread"] = {"n": len(scores), "min": round(min(scores), 6),
                                   "max": round(max(scores), 6),
                                   "sd": round(statistics.pstdev(scores), 6)}
    for r in admin1.values():
        sc = r.get("score")
        if not isinstance(sc, (int, float)):
            continue
        r["band"] = BD.band_label(sc)
        if sc <= 0.0201:
            r["floorBound"] = True; r["worldRank"] = None; r["countryRank"] = None
            r.pop("lowEndUncertain", None)
        else:
            r.pop("floorBound", None); r.pop("rawEstimate", None)
            if sc < 0.20:
                r["lowEndUncertain"] = True
            else:
                r.pop("lowEndUncertain", None)
    BD.add_ranks(admin1, len(admin1), key="worldRank")
    by_country = {}
    for sid, r in admin1.items():
        by_country.setdefault(r["iso3"], []).append((sid, r))
    for lst in by_country.values():
        lst.sort(key=lambda kv: -kv[1]["score"])
        prev = None; rank = 0
        for i, (sid, r) in enumerate(lst, 1):
            if prev is None or r["score"] != prev:
                rank = i; prev = r["score"]
            r["countryRank"] = rank; r["unitsInCountry"] = len(lst)
    return countries, admin1


class _TmpCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade8-sync-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        # Country focals AAA/BBB; admin1 focals A1/A2. CCC/A1X are fully
        # rerated in the mock aggregates but NOT focals (must be ignored
        # under RERATE8). BBB/A2 focals are not fully rerated.
        self.focal_path = self.tmp / "focal-cascade8.json"
        self.focal_path.write_text(json.dumps({"focals": [
            {"kind": "country", "rec_id": "AAA"}, {"kind": "country", "rec_id": "BBB"},
            {"kind": "admin1", "rec_id": "A1"}, {"kind": "admin1", "rec_id": "A2"},
        ]}), encoding="utf-8")
        self.countries = {"AAA": _rec("AAA", 0.10), "BBB": _rec("BBB", 0.50),
                          "CCC": _rec("CCC", 0.70)}
        # AAA has 3 divisions (divisionSpread), A1 focal moves below 0.20.
        self.admin1 = {"A1": _rec("A1", 0.30, "AAA"), "A2": _rec("A2", 0.45, "AAA"),
                       "A3": _rec("A3", 0.60, "AAA"), "A1X": _rec("A1X", 0.80, "BBB")}
        _recompute_derived(self.countries, self.admin1)
        self.cpath = self.tmp / "countries.json"
        self.apath = self.tmp / "admin1.json"
        self.cpath.write_text(json.dumps(self.countries), encoding="utf-8")
        self.apath.write_text(json.dumps(self.admin1), encoding="utf-8")
        self.env = {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path),
                    "OPENROUTER_KEY": "dummy"}


class TestRerate8Selection(_TmpCase):
    def test_rerate8_aggregate_precedence_and_rerate7_intact(self):
        c8 = _fresh_module("sync_rerate_finals_broader",
                           dict(self.env, RERATE7="1", RERATE6="1"))
        self.assertTrue(c8.RERATE8)
        self.assertEqual(c8.AGG.name, "dossier_quality_rerate_cascade8.json")
        a8 = _fresh_module("adm1_sync_finals", dict(self.env, RERATE7="1", RERATE6="1"))
        self.assertEqual(a8.AGG.name, "dossier_quality_rerate_adm1_cascade8.json")
        c7 = _fresh_module("sync_rerate_finals_broader",
                           {"RERATE7": "1", "FOCAL7_PATH": str(self.focal_path)})
        self.assertFalse(c7.RERATE8)
        self.assertEqual(c7.AGG.name, "dossier_quality_rerate_cascade7.json")
        a7 = _fresh_module("adm1_sync_finals",
                           {"RERATE7": "1", "FOCAL7_PATH": str(self.focal_path)})
        self.assertEqual(a7.AGG.name, "dossier_quality_rerate_adm1_cascade7.json")

    def test_focal_loading_splits_by_kind(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        self.assertEqual(m.load_focal_ids(self.focal_path, "country"), {"AAA", "BBB"})
        self.assertEqual(m.load_focal_ids(self.focal_path, "admin1"), {"A1", "A2"})
        with self.assertRaises(SystemExit):
            m.load_focal_ids(self.tmp / "missing.json", "country")


class TestCountrySyncRerate8(_TmpCase):
    def test_applies_focals_only_and_verifies(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        before = copy.deepcopy(self.countries)
        finals = {r: _final(r, "country", f) for r, f in
                  (("AAA", 0.15), ("CCC", 0.05))}
        finals["BBB"] = _final("BBB", "country", 0.99, fully=False)
        focals = m.load_focal_ids(self.focal_path, "country")
        n = m.sync("country", self.cpath, finals, focals)
        after = json.loads(self.cpath.read_text(encoding="utf-8"))
        self.assertEqual(n, 1)
        self.assertEqual(after["AAA"]["score"], 0.15)
        self.assertEqual(after["AAA"]["iterativeScore"], 0.15)
        self.assertIn("dossier-quality-rerate-cascade8-20261228",
                      after["AAA"]["scoreProvenance"])
        self.assertEqual(after["CCC"], before["CCC"])  # non-focal untouched
        self.assertEqual(after["BBB"], before["BBB"])  # partial focal untouched
        for rid in after:
            for f in ("summary", "sources", "blindSummary", "blindSourceSummaries"):
                self.assertEqual(after[rid][f], before[rid][f], (rid, f))
        # derived recomputation (build_data mirror) stays within allowed fields
        admin1 = json.loads(self.apath.read_text(encoding="utf-8"))
        _recompute_derived(after, admin1)
        self.assertEqual(m.verify_recordwise(before, after, focals), {"unexpected": 0})
        self.assertEqual(after["AAA"]["band"], BD.band_label(0.15))
        # ranks recomputed: AAA (0.15) now last behind BBB/CCC
        self.assertGreater(after["AAA"]["rank"], after["BBB"]["rank"])

    def test_unexpected_mutations_rejected(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        focals = {"AAA", "BBB"}
        tampered_focal = copy.deepcopy(self.countries)
        tampered_focal["AAA"]["sources"] = []
        self.assertIn(("AAA", "sources"),
                      m.find_unexpected_changes(self.countries, tampered_focal, focals))
        tampered_other = copy.deepcopy(self.countries)
        tampered_other["CCC"]["blindSummary"] = "rewritten"
        tampered_other["CCC"]["summary"] = "<p>new prose</p>"
        found = m.find_unexpected_changes(self.countries, tampered_other, focals)
        self.assertEqual(sorted(found), [("CCC", "blindSummary"), ("CCC", "summary")])
        with self.assertRaises(SystemExit):
            m.verify_recordwise(self.countries, tampered_other, focals)
        # derived-only changes are accepted
        derived = copy.deepcopy(self.countries)
        derived["CCC"]["rank"] = 99; derived["AAA"]["divisionSpread"] = {"n": 3}
        derived["AAA"]["band"] = "High Risk"
        self.assertEqual(m.find_unexpected_changes(self.countries, derived, focals), [])

    def test_rerate6_sync_still_applies_all_fully_rerated(self):
        m = _fresh_module("sync_rerate_finals_broader",
                          {"RERATE6": "1", "OPENROUTER_KEY": "dummy"})
        finals = {"AAA": _final("AAA", "country", 0.15),
                  "CCC": _final("CCC", "country", 0.05)}
        n = m.sync("country", self.cpath, finals)  # no focal restriction
        after = json.loads(self.cpath.read_text(encoding="utf-8"))
        self.assertEqual(n, 2)
        self.assertEqual(after["CCC"]["score"], 0.05)
        self.assertIn("dossier-quality-rerate-cascade6-20261226",
                      after["CCC"]["scoreProvenance"])


class TestAdm1SyncRerate8(_TmpCase):
    def _run_main(self, module):
        """Patch harness paths to tmp copies, run main(), restore."""
        agg = self.tmp / "dossier_quality_rerate_adm1_cascade8.json"
        per_unit = {
            "region-a1": _final("A1", "admin1", 0.12, seed=0.30),
            "region-a1x": _final("A1X", "admin1", 0.02, seed=0.80),  # non-focal
            "region-a2": _final("A2", "admin1", 0.99, seed=0.45, fully=False),
        }
        agg.write_text(json.dumps({"per_unit": per_unit}), encoding="utf-8")
        orig_agg, orig_append = module.AGG, module.AGG_APPEND
        orig_path, orig_load = module.H.ADMIN1_PATH, module.H.load_admin1
        module.AGG = agg
        module.AGG_APPEND = self.tmp / "no-append.json"
        module.H.ADMIN1_PATH = self.apath
        module.H.load_admin1 = lambda: json.loads(self.apath.read_text(encoding="utf-8"))
        try:
            self.assertEqual(module.main(), 0)
        finally:
            module.AGG, module.AGG_APPEND = orig_agg, orig_append
            module.H.ADMIN1_PATH, module.H.load_admin1 = orig_path, orig_load
        return json.loads(self.apath.read_text(encoding="utf-8"))

    def test_applies_focals_only_with_band_and_provenance(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        before = copy.deepcopy(self.admin1)
        after = self._run_main(m)
        self.assertEqual(after["A1"]["score"], 0.12)
        self.assertEqual(after["A1"]["iterativeScore"], 0.12)
        self.assertEqual(after["A1"]["band"], BD.band_label(0.12))
        self.assertEqual(after["A1"]["scoreProvenance"]["source"],
                         "dossier-quality-rerate-adm1-cascade8-20261228")
        self.assertEqual(after["A1"]["scoreProvenance"]["seed_previous_final"], 0.30)
        self.assertEqual(after["A1X"], before["A1X"])  # non-focal untouched
        self.assertEqual(after["A2"], before["A2"])    # partial focal untouched
        for rid in after:
            self.assertEqual(after[rid]["sources"], before[rid]["sources"])
            self.assertEqual(after[rid]["summary"], before[rid]["summary"])
            self.assertEqual(after[rid]["blindSourceSummaries"],
                             before[rid]["blindSourceSummaries"])
        # derived recomputation stays within allowed fields
        countries = json.loads(self.cpath.read_text(encoding="utf-8"))
        _recompute_derived(countries, after)
        focals = m.load_focal_ids(self.focal_path, "admin1")
        self.assertEqual(m.verify_recordwise(before, after, focals), {"unexpected": 0})
        self.assertTrue(after["A1"]["lowEndUncertain"])  # 0.12 < 0.20
        self.assertIn("divisionSpread", countries["AAA"])

    def test_unexpected_mutations_rejected(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        focals = m.load_focal_ids(self.focal_path, "admin1")
        tampered = copy.deepcopy(self.admin1)
        tampered["A1X"]["summary"] = "<p>tampered prose</p>"
        tampered["A1"]["blindSummary"] = "tampered blind"
        found = m.find_unexpected_changes(self.admin1, tampered, focals)
        self.assertEqual(sorted(found),
                         [("A1", "blindSummary"), ("A1X", "summary")])
        with self.assertRaises(SystemExit):
            m.verify_recordwise(self.admin1, tampered, focals)


if __name__ == "__main__":
    unittest.main(verbosity=2)
