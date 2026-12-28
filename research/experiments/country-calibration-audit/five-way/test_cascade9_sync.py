#!/usr/bin/env python3
"""Offline CASCADE-9 sync regression tests (RERATE9 mode of
sync_rerate_finals_broader.py + adm1_sync_finals.py, mirroring RERATE8,
plus RERATE9 module constants in dossier_quality_rerate.py).

Tiny synthetic records + mock aggregates in tmp dirs only: no network, no
model calls, no writes under data/. Covers: RERATE9 selects the cascade9
aggregates and takes precedence over RERATE8 (RERATE8 still works); only
focals (per focal-cascade9.json, no hard-coded lists) get new
score/iterativeScore (+ provenance/ratedAt/band); derived fields
(rank/worldRank/countryRank/divisionSpread/lowEndUncertain/band) recompute
cleanly; record-wise verification passes with unexpected=0 and rejects
sources/prose/blind mutations on focals and non-focals alike.

Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade9_sync.py -q
"""
from __future__ import annotations
import copy, importlib, json, os, shutil, statistics, sys, tempfile, unittest
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import build_data as BD  # noqa: E402
import cascade9_focal as C9F  # noqa: E402

DATE = "20270115"

_ENV_KEYS = ("RERATE3", "RERATE4", "RERATE5", "RERATE6", "RERATE7", "RERATE8",
             "RERATE9", "FOCAL7_PATH", "FOCAL8_PATH", "FOCAL9_PATH",
             "CASCADE9_RUN_DATE")


def _fresh_module(name, env):
    """Import a module fresh so its module-level env flags bind."""
    for k in _ENV_KEYS:
        os.environ.pop(k, None)
    os.environ.update(env)
    sys.modules.pop(name, None)
    try:
        return importlib.import_module(name)
    finally:
        for k in _ENV_KEYS:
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
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade9-sync-test-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        # Country focals AAA/BBB; admin1 focals A1/A2. CCC/A1X are
        # non-focal controls; CASCADE-9 rejects out-of-scope aggregate entries.
        self.focal_path = self.tmp / "focal-cascade9.json"
        self.focal_path.write_text(json.dumps({"focals": [
            {"kind": "country", "rec_id": "AAA", "name": "Name-AAA", "category": "regenerated"},
            {"kind": "country", "rec_id": "BBB", "name": "Name-BBB", "category": "regenerated"},
            {"kind": "admin1", "rec_id": "A1", "name": "Name-A1", "category": "regenerated"},
            {"kind": "admin1", "rec_id": "A2", "name": "Name-A2", "category": "regenerated"},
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
        self.env = {"RERATE9": "1", "FOCAL9_PATH": str(self.focal_path),
                    "CASCADE9_RUN_DATE": DATE, "OPENROUTER_KEY": "dummy"}


class TestRerate9Selection(_TmpCase):
    def test_rerate9_aggregate_precedence_and_rerate8_intact(self):
        c9 = _fresh_module("sync_rerate_finals_broader",
                           dict(self.env, RERATE8="1", RERATE7="1", RERATE6="1"))
        self.assertTrue(c9.RERATE9)
        self.assertEqual(c9.AGG.name, "dossier_quality_rerate_cascade9.json")
        a9 = _fresh_module("adm1_sync_finals",
                           dict(self.env, RERATE8="1", RERATE7="1", RERATE6="1"))
        self.assertEqual(a9.AGG.name, "dossier_quality_rerate_adm1_cascade9.json")
        c8 = _fresh_module("sync_rerate_finals_broader",
                           {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path)})
        self.assertFalse(c8.RERATE9)
        self.assertEqual(c8.AGG.name, "dossier_quality_rerate_cascade8.json")
        a8 = _fresh_module("adm1_sync_finals",
                           {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path)})
        self.assertEqual(a8.AGG.name, "dossier_quality_rerate_adm1_cascade8.json")
        c6 = _fresh_module("sync_rerate_finals_broader",
                           {"RERATE6": "1", "OPENROUTER_KEY": "dummy"})
        self.assertEqual(c6.AGG.name, "dossier_quality_rerate_cascade6.json")

    def test_focal_loading_splits_by_kind(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        self.assertEqual(m.load_focal_ids(self.focal_path, "country"), {"AAA", "BBB"})
        self.assertEqual(m.load_focal_ids(self.focal_path, "admin1"), {"A1", "A2"})
        with self.assertRaises(SystemExit):
            m.load_focal_ids(self.tmp / "missing.json", "country")
        a = _fresh_module("adm1_sync_finals", self.env)
        self.assertEqual(a.load_focal_ids(self.focal_path, "admin1"), {"A1", "A2"})
        with self.assertRaises(SystemExit):
            a.load_focal_ids(self.tmp / "missing.json", "admin1")


class TestCountrySyncRerate9(_TmpCase):
    def test_applies_focals_only_and_verifies(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        before = copy.deepcopy(self.countries)
        finals = {r: _final(r, "country", f) for r, f in
                  (("AAA", 0.15), ("BBB", 0.55))}
        focals = m.load_focal_ids(self.focal_path, "country")
        n = m.sync("country", self.cpath, finals, focals)
        after = json.loads(self.cpath.read_text(encoding="utf-8"))
        self.assertEqual(n, 2)
        self.assertEqual(after["AAA"]["score"], 0.15)
        self.assertEqual(after["AAA"]["iterativeScore"], 0.15)
        self.assertIn("dossier-quality-rerate-cascade9-20270115",
                      after["AAA"]["scoreProvenance"])
        self.assertIn("CASCADE-9 amendment", after["AAA"]["scoreProvenance"])
        self.assertEqual(after["CCC"], before["CCC"])  # non-focal untouched
        self.assertEqual(after["BBB"]["score"], 0.55)
        self.assertEqual(after["AAA"]["ratedAt"], "2027-01-15")
        self.assertEqual(after["BBB"]["ratedAt"], "2027-01-15")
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

    def test_partial_and_out_of_scope_finals_fail_before_write(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        before = self.cpath.read_bytes()
        focals = m.load_focal_ids(self.focal_path, "country")
        partial = {"AAA": _final("AAA", "country", 0.15),
                   "BBB": _final("BBB", "country", 0.99, fully=False)}
        with self.assertRaises(C9F.PrepError):
            m.sync("country", self.cpath, partial, focals)
        self.assertEqual(self.cpath.read_bytes(), before)
        extra = {"AAA": _final("AAA", "country", 0.15),
                 "BBB": _final("BBB", "country", 0.55),
                 "CCC": _final("CCC", "country", 0.05)}
        with self.assertRaises(C9F.PrepError):
            m.sync("country", self.cpath, extra, focals)
        self.assertEqual(self.cpath.read_bytes(), before)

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

    def test_rerate8_sync_still_applies(self):
        m = _fresh_module("sync_rerate_finals_broader",
                          {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path),
                           "OPENROUTER_KEY": "dummy"})
        finals = {"AAA": _final("AAA", "country", 0.15)}
        focals = m.load_focal_ids(self.focal_path, "country")
        n = m.sync("country", self.cpath, finals, focals)
        after = json.loads(self.cpath.read_text(encoding="utf-8"))
        self.assertEqual(n, 1)
        self.assertEqual(after["AAA"]["score"], 0.15)
        self.assertIn("dossier-quality-rerate-cascade8-20261228",
                      after["AAA"]["scoreProvenance"])


class TestCountryMainRerate9(_TmpCase):
    def _run_main(self, module, agg_doc=None, write_agg=True):
        root = self.tmp / "root"
        data = root / "data"
        data.mkdir(parents=True, exist_ok=True)
        (data / "countries.json").write_text(json.dumps(self.countries), encoding="utf-8")
        (data / "admin1.json").write_text(json.dumps(self.admin1), encoding="utf-8")
        if agg_doc is None:
            agg_doc = {
                "run_id": "dossier-quality-rerate-cascade9-" + DATE,
                "run_date": DATE, "stopped": None, "transport_failure": 0,
                "rerate_uncovered": [], "per_unit": {
                    "region-aaa": _final("AAA", "country", 0.15, seed=0.10),
                    "region-bbb": _final("BBB", "country", 0.55, seed=0.50),
                }}
        module.ROOT = root
        module.AGG = self.tmp / "country-aggregate.json"
        if write_agg:
            module.AGG.write_text(json.dumps(agg_doc), encoding="utf-8")
        orig_validate = module.C9Z.validate_frozen_marker
        module.C9Z.validate_frozen_marker = lambda *args, **kwargs: None
        try:
            module.main()
        finally:
            module.C9Z.validate_frozen_marker = orig_validate
        return (json.loads((data / "countries.json").read_text(encoding="utf-8")),
                json.loads((data / "admin1.json").read_text(encoding="utf-8")),
                (data / ".apply.lock").exists())

    def test_country_main_validates_and_does_not_write_admin1(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        countries, admin1, _ = self._run_main(m)
        self.assertEqual(countries["AAA"]["score"], 0.15)
        self.assertEqual(countries["BBB"]["score"], 0.55)
        self.assertEqual(countries["AAA"]["ratedAt"], "2027-01-15")
        self.assertEqual(admin1, self.admin1)

    def test_country_main_missing_and_invalid_aggregates_never_write_or_lock(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        with self.assertRaises(SystemExit):
            self._run_main(m, write_agg=False)
        self.assertFalse((self.tmp / "root/data/.apply.lock").exists())
        invalid = {"run_id": "wrong", "run_date": DATE, "stopped": None,
                   "transport_failure": 0, "rerate_uncovered": [], "per_unit": {}}
        with self.assertRaises(C9F.PrepError):
            self._run_main(m, invalid)
        root = self.tmp / "root/data"
        self.assertEqual(json.loads((root / "countries.json").read_text()), self.countries)
        self.assertEqual(json.loads((root / "admin1.json").read_text()), self.admin1)
        self.assertFalse((root / ".apply.lock").exists())

    def test_country_empty_lane_accepts_only_exact_empty_aggregate(self):
        doc = json.loads(self.focal_path.read_text(encoding="utf-8"))
        doc["focals"] = [x for x in doc["focals"] if x["kind"] != "country"]
        empty_focal = self.tmp / "empty-country-focal.json"
        empty_focal.write_text(json.dumps(doc), encoding="utf-8")
        env = dict(self.env, FOCAL9_PATH=str(empty_focal))
        m = _fresh_module("sync_rerate_finals_broader", env)
        empty_agg = {"run_id": "dossier-quality-rerate-cascade9-" + DATE,
                     "run_date": DATE, "stopped": None, "transport_failure": 0,
                     "rerate_uncovered": [], "per_unit": {}}
        countries, admin1, _ = self._run_main(m, empty_agg)
        self.assertEqual(countries, self.countries)
        self.assertEqual(admin1, self.admin1)
        root = self.tmp / "root" / "data"
        (root / ".apply.lock").unlink()  # remove the successful run's lock
        with self.assertRaises(C9F.PrepError):
            self._run_main(m, dict(empty_agg, per_unit={
                "region-aaa": _final("AAA", "country", 0.15)}))
        self.assertEqual(json.loads((root / "countries.json").read_text()), self.countries)
        self.assertFalse((root / ".apply.lock").exists())


class TestAdm1SyncRerate9(_TmpCase):
    def _run_main(self, module, per_unit=None, append_doc=None, agg_updates=None):
        """Patch paths/marker to tmp copies, run main(), and restore."""
        agg = self.tmp / "dossier_quality_rerate_adm1_cascade9.json"
        if per_unit is None:
            per_unit = {
                "region-a1": _final("A1", "admin1", 0.12, seed=0.30),
                "region-a2": _final("A2", "admin1", 0.55, seed=0.45),
            }
        agg_doc = {"run_id": "dossier-quality-rerate-adm1-cascade9-" + DATE,
                   "run_date": DATE, "stopped": None, "transport_failure": 0,
                   "rerate_uncovered": [], "per_unit": per_unit}
        agg_doc.update(agg_updates or {})
        agg.write_text(json.dumps(agg_doc), encoding="utf-8")
        orig_agg, orig_append = module.AGG, module.AGG_APPEND
        orig_path, orig_load = module.H.ADMIN1_PATH, module.H.load_admin1
        orig_validate = module.C9Z.validate_frozen_marker
        module.AGG = agg
        module.AGG_APPEND = self.tmp / "append.json"
        if append_doc is not None:
            module.AGG_APPEND.write_text(json.dumps(append_doc), encoding="utf-8")
        module.H.ADMIN1_PATH = self.apath
        module.H.load_admin1 = lambda: json.loads(self.apath.read_text(encoding="utf-8"))
        module.C9Z.validate_frozen_marker = lambda *args, **kwargs: None
        try:
            self.assertEqual(module.main(), 0)
        finally:
            module.AGG, module.AGG_APPEND = orig_agg, orig_append
            module.H.ADMIN1_PATH, module.H.load_admin1 = orig_path, orig_load
            module.C9Z.validate_frozen_marker = orig_validate
        return json.loads(self.apath.read_text(encoding="utf-8"))

    def test_applies_focals_only_with_band_and_provenance(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        before = copy.deepcopy(self.admin1)
        after = self._run_main(m)
        self.assertEqual(after["A1"]["score"], 0.12)
        self.assertEqual(after["A1"]["iterativeScore"], 0.12)
        self.assertEqual(after["A1"]["band"], BD.band_label(0.12))
        self.assertEqual(after["A1"]["scoreProvenance"]["source"],
                         "dossier-quality-rerate-adm1-cascade9-20270115")
        self.assertEqual(after["A1"]["scoreProvenance"]["seed_previous_final"], 0.30)
        self.assertEqual(after["A1"]["scoreProvenance"]["rerate_final"], 0.12)
        self.assertEqual(after["A1"]["scoreProvenance"]["n_pairs_ok"], 4)
        self.assertEqual(after["A1X"], before["A1X"])  # non-focal untouched
        self.assertEqual(after["A2"]["score"], 0.55)
        self.assertEqual(after["A1"]["ratedAt"], "2027-01-15")
        self.assertEqual(after["A2"]["ratedAt"], "2027-01-15")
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

    def test_stale_same_key_append_cannot_change_cascade9(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        append = {"run_id": "dossier-quality-rerate-adm1-20201130",
                  "per_unit": {"region-a1": _final("A1", "admin1", 0.99, seed=0.01)}}
        after = self._run_main(m, append_doc=append)
        self.assertEqual(after["A1"]["score"], 0.12)
        self.assertEqual(after["A2"]["score"], 0.55)

    def test_wrong_missing_partial_and_out_of_scope_aggregates_do_not_write(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        valid = {"region-a1": _final("A1", "admin1", 0.12, seed=0.30),
                 "region-a2": _final("A2", "admin1", 0.55, seed=0.45)}
        cases = [
            (None, {"run_id": "wrong"}),
            (None, {"run_date": "20270116"}),
            (None, {"stopped": "budget"}),
            (None, {"transport_failure": 1}),
            (None, {"rerate_uncovered": [{"rec_id": "A1"}]}),
            ({"region-a1": valid["region-a1"]}, None),
            (dict(valid, **{"region-a2": _final("A2", "admin1", 0.55, fully=False)}), None),
            (dict(valid, **{"region-x": _final("A1X", "admin1", 0.02)}), None),
        ]
        for per_unit, updates in cases:
            with self.subTest(updates=updates, per_unit=per_unit):
                self.apath.write_text(json.dumps(self.admin1), encoding="utf-8")
                before = self.apath.read_bytes()
                with self.assertRaises((SystemExit, C9F.PrepError)):
                    self._run_main(m, per_unit=per_unit, agg_updates=updates)
                self.assertEqual(self.apath.read_bytes(), before)

    def test_missing_primary_aggregate_fails_even_if_append_exists(self):
        m = _fresh_module("adm1_sync_finals", self.env)
        m.AGG = self.tmp / "missing-primary.json"
        m.AGG_APPEND = self.tmp / "append.json"
        m.AGG_APPEND.write_text(json.dumps({"per_unit": {}}), encoding="utf-8")
        before = self.apath.read_bytes()
        with self.assertRaises(SystemExit):
            m.main()
        self.assertEqual(self.apath.read_bytes(), before)

    def test_empty_lane_requires_and_accepts_exact_empty_aggregate(self):
        doc = json.loads(self.focal_path.read_text(encoding="utf-8"))
        doc["focals"] = [x for x in doc["focals"] if x["kind"] != "admin1"]
        empty_focal = self.tmp / "empty-admin1-focal.json"
        empty_focal.write_text(json.dumps(doc), encoding="utf-8")
        env = dict(self.env, FOCAL9_PATH=str(empty_focal))
        m = _fresh_module("adm1_sync_finals", env)
        after = self._run_main(m, per_unit={})
        self.assertEqual(after, self.admin1)
        with self.assertRaises(C9F.PrepError):
            self._run_main(m, per_unit={
                "region-a1": _final("A1", "admin1", 0.12, seed=0.30)})
        self.assertEqual(json.loads(self.apath.read_text(encoding="utf-8")), self.admin1)

    def test_historical_append_only_lane_still_applies(self):
        m = _fresh_module("adm1_sync_finals",
                          {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path),
                           "OPENROUTER_KEY": "dummy"})
        m.AGG = self.tmp / "missing-historical-primary.json"
        m.AGG_APPEND = self.tmp / "historical-append.json"
        m.AGG_APPEND.write_text(json.dumps({"per_unit": {
            "region-a1": _final("A1", "admin1", 0.12, seed=0.30)}}), encoding="utf-8")
        orig_path, orig_load = m.H.ADMIN1_PATH, m.H.load_admin1
        m.H.ADMIN1_PATH = self.apath
        m.H.load_admin1 = lambda: json.loads(self.apath.read_text(encoding="utf-8"))
        try:
            self.assertEqual(m.main(), 0)
        finally:
            m.H.ADMIN1_PATH, m.H.load_admin1 = orig_path, orig_load
        after = json.loads(self.apath.read_text(encoding="utf-8"))
        self.assertEqual(after["A1"]["score"], 0.12)
        self.assertEqual(after["A1"]["ratedAt"], "2026-01-01")
        self.assertEqual(after["A2"], self.admin1["A2"])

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


class TestRerate9ModuleConstants(_TmpCase):
    def test_country_and_adm1_constants_and_focal_split(self):
        for argv_tail, expect_id, expect_agg, expect_manifest in (
            (None, "dossier-quality-rerate-cascade9-20270115",
             "dossier_quality_rerate_cascade9.json",
             "dossier-quality-manifest-cascade9.json"),
            ("adm1", "dossier-quality-rerate-adm1-cascade9-20270115",
             "dossier_quality_rerate_adm1_cascade9.json",
             "dossier-quality-manifest-adm1-cascade9.json"),
        ):
            old_argv = sys.argv
            sys.argv = ["dossier_quality_rerate.py"] + ([argv_tail] if argv_tail else [])
            try:
                m = _fresh_module("dossier_quality_rerate",
                                  {"RERATE9": "1", "RERATE8": "1",
                                   "FOCAL9_PATH": str(self.focal_path),
                                   "CASCADE9_RUN_DATE": DATE,
                                   "OPENROUTER_KEY": "dummy"})
            finally:
                sys.argv = old_argv
            self.assertTrue(m.RERATE9)
            self.assertEqual(m.RUN_ID, expect_id)
            self.assertEqual(m.AGGREGATE.name, expect_agg)
            self.assertEqual(m.MANIFEST.name, expect_manifest)
            self.assertEqual(m._FOCAL_CAT, "focal9_category")
            got = m._active_focals()
            want_kind = "admin1" if argv_tail else "country"
            self.assertTrue(got)
            self.assertTrue(all(f["kind"] == want_kind for f in got))
            self.assertTrue(all("focal9_category" in f for f in got))
            self.assertTrue(all(f["sweep_confidence"] == "" for f in got))


if __name__ == "__main__":
    unittest.main(verbosity=2)
