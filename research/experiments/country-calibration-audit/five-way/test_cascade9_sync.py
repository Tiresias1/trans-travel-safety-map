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
import contextlib, copy, importlib, io, json, os, shutil, statistics, sys, tempfile, types, unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import build_data as BD  # noqa: E402
import cascade9_focal as C9F  # noqa: E402
import cascade9_freeze as C9Z  # noqa: E402
import cascade9_sync_guard as C9S  # noqa: E402
from test_cascade9_focal_freeze import Fixture, FakeHarness, COMMIT  # noqa: E402

DATE = "20270115"

_ENV_KEYS = ("RERATE3", "RERATE4", "RERATE5", "RERATE6", "RERATE7", "RERATE8",
             "RERATE9", "FOCAL7_PATH", "FOCAL8_PATH", "FOCAL9_PATH",
             "CASCADE9_RUN_DATE", "CASCADE9_PREP_PATH")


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
    return {"kind": kind, "rec_id": rid, "name": f"Name-{rid}",
            "seed_previous_final": seed, "rerate_final": final,
            "n_pairs_expected": 6, "n_pairs_ok": 6 if fully else 4,
            "n_pairs_completed": 6, "fully_rerated": fully, "cost_usd": "0.01"}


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

    def test_final_application_domain_rejects_before_write(self):
        m = _fresh_module("sync_rerate_finals_broader", self.env)
        before = self.cpath.read_bytes()
        focals = m.load_focal_ids(self.focal_path, "country")
        for field in ("seed_previous_final", "rerate_final"):
            for value in (-0.25, 5.0, float("nan"), float("inf"), True, "0.5"):
                with self.subTest(field=field, value=repr(value)):
                    finals = {"AAA": _final("AAA", "country", 0.15),
                              "BBB": _final("BBB", "country", 0.55)}
                    finals["AAA"][field] = value
                    with self.assertRaisesRegex(C9F.PrepError, r"\[0,1\]"):
                        m.sync("country", self.cpath, finals, focals)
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


def _load_rerate_module(case, fixture, adm1=False):
    argv = ["dossier_quality_rerate.py"] + (["adm1"] if adm1 else [])
    old_argv = sys.argv
    sys.argv = argv
    case.addCleanup(setattr, sys, "argv", old_argv)
    module = _fresh_module("dossier_quality_rerate", {
        "RERATE9": "1", "FOCAL9_PATH": str(fixture.frozen_paths()["tracked_focal"]),
        "CASCADE9_RUN_DATE": DATE, "CASCADE9_PREP_PATH": str(fixture.frozen_paths()["prep"]),
        "OPENROUTER_KEY": "dummy"})
    kind = "admin1" if adm1 else "country"
    paths = fixture.frozen_paths()
    module.HERE = fixture.fw
    module.ROOT = fixture.root
    module.RUN_DIR = fixture.fw / "runs" / C9F.rerate_run_ids(DATE)[kind]
    module.MANIFEST = C9F.manifest_paths(fixture.fw)[kind]
    module.AGGREGATE = (fixture.fw / "analysis" /
                        ("dossier_quality_rerate_adm1_cascade9.json" if adm1
                         else "dossier_quality_rerate_cascade9.json"))
    module.AGGREGATE.parent.mkdir(parents=True, exist_ok=True)
    module._FOCAL9 = paths["tracked_focal"]
    module._PREP9 = paths["prep"]
    def validate(**kwargs):
        kwargs.update(commit=COMMIT, baseline_loader=fixture.loader,
                      expected_baseline_md5=fixture.expected_md5,
                      dependency_lister=fixture.dependency_lister, prep_path=paths["prep"])
        return C9Z.validate_frozen_for_rerate(**kwargs)
    module.C9Z = types.SimpleNamespace(validate_frozen_for_rerate=validate)
    harness = FakeHarness()
    module.H = types.SimpleNamespace(
        COUNTRIES_PATH=fixture.root / "data/countries.json",
        ADMIN1_PATH=fixture.root / "data/admin1.json",
        render_country_dossier=harness.render_country_dossier,
        render_admin1_dossier=harness.render_admin1_dossier,
        neutralize=harness.neutralize,
        find_identity_leaks=lambda *args: [],
        assert_user_text_clean=lambda *args: None,
        load_countries=lambda: json.loads((fixture.root / "data/countries.json").read_text()),
        load_admin1=lambda: json.loads((fixture.root / "data/admin1.json").read_text()))
    real_v4 = module.V4
    module.V4 = types.SimpleNamespace(build=lambda key: [{"_system": "synthetic"}],
                                      sha=real_v4.sha)
    real_ga = module.GA
    names = ("DIRECTIVE", "build_dossier", "combined_user", "pick_model_balanced",
             "alpha_for_update", "_rng_state_from_json", "_rng_state_to_json", "_do_one")
    module.GA = types.SimpleNamespace(**{name: getattr(real_ga, name) for name in names})
    return module


def _ok_result(calls):
    calls.append(1)
    return {"status": "ok", "A_rating": 0.25, "B_rating": 0.75, "cost_usd": "0.01"}


def _complete_rerates(case, fixture):
    modules = []
    for adm1 in (False, True):
        module = _load_rerate_module(case, fixture, adm1)
        calls = []
        module.GA._do_one = lambda *args, **kwargs: _ok_result(calls)
        with contextlib.redirect_stdout(io.StringIO()):
            result = module.main()
        if result != 0:
            raise AssertionError(f"synthetic complete rerate failed: adm1={adm1}, rc={result}")
        modules.append(module)
    return modules


def _load_sync_modules(case, fixture):
    paths = fixture.frozen_paths()
    env = {"RERATE9": "1", "FOCAL9_PATH": str(paths["tracked_focal"]),
           "CASCADE9_RUN_DATE": DATE, "CASCADE9_PREP_PATH": str(paths["prep"]),
           "OPENROUTER_KEY": "dummy"}
    country = _fresh_module("sync_rerate_finals_broader", env)
    admin1 = _fresh_module("adm1_sync_finals", env)
    country_aggregate = fixture.fw / "analysis/dossier_quality_rerate_cascade9.json"
    admin1_aggregate = fixture.fw / "analysis/dossier_quality_rerate_adm1_cascade9.json"
    for module in (country, admin1):
        module.ROOT = fixture.root
        module.HERE = fixture.fw
        module.FOCAL9 = paths["tracked_focal"]
        module.PREP9 = paths["prep"]
    country.AGG = country_aggregate
    country.ADM1_AGG9 = admin1_aggregate
    admin1.AGG = admin1_aggregate
    admin1.COUNTRY_AGG9 = country_aggregate
    old_admin1_path = admin1.H.ADMIN1_PATH
    admin1.H.ADMIN1_PATH = fixture.root / "data/admin1.json"
    case.addCleanup(setattr, admin1.H, "ADMIN1_PATH", old_admin1_path)
    original_verify = C9S.verify_joint_handoff
    def verify(**kwargs):
        kwargs.update(commit=COMMIT, baseline_loader=fixture.loader,
                      expected_baseline_md5=fixture.expected_md5,
                      dependency_lister=fixture.dependency_lister)
        return original_verify(**kwargs)
    C9S.verify_joint_handoff = verify
    case.addCleanup(setattr, C9S, "verify_joint_handoff", original_verify)
    return country, admin1


def _reset_rerate(module, manifest_bytes):
    for path in module.RUN_DIR.iterdir():
        if path.name == "frozen-presync.json":
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    module.AGGREGATE.unlink(missing_ok=True)
    module.MANIFEST.write_bytes(manifest_bytes)


class TestCascade9RerateResults(unittest.TestCase):
    def test_actual_unknown_charge_status_is_terminal(self):
        import global_adm1_iterative as GA
        with tempfile.TemporaryDirectory(prefix="cascade9-unknown-charge-") as tmp:
            model = next(iter(GA.PM.SINGLE_MODELS))
            response = {"usage": {}, "raw_response": "{}"}
            with mock.patch.object(GA.PM, "call_v4", return_value=response) as call:
                result = GA._do_one(Path(tmp), 1, model, "A", "B", "system", "user")
            self.assertEqual(result["status"], "stopped_unknown_charge")
            self.assertEqual(call.call_count, 1)

    def test_country_and_adm1_failure_coverage_and_valid_complete_results(self):
        for adm1 in (False, True):
            with self.subTest(kind="admin1" if adm1 else "country"), tempfile.TemporaryDirectory(
                    prefix="cascade9-rerate-results-") as tmp:
                fixture = Fixture(tmp)
                if adm1:
                    fixture.make_single_admin1_change()
                    fixture.run_focal()
                    fixture.run_freeze()
                else:
                    fixture.integrated()
                module = _load_rerate_module(self, fixture, adm1)
                manifest_bytes = module.MANIFEST.read_bytes()
                kind = "admin1" if adm1 else "country"
                paths = fixture.frozen_paths()
                frozen = json.loads(paths["country_frozen"].read_text())
                focal = json.loads(paths["tracked_focal"].read_text())
                identity = C9F.cascade9_identity(
                    frozen, paths["tracked_focal"].read_bytes(),
                    paths["country_frozen"].read_bytes(), paths["prep"].read_bytes())
                def run_result(result_function):
                    _reset_rerate(module, manifest_bytes)
                    calls = []
                    module.GA._do_one = lambda *args, **kwargs: result_function(calls)
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = module.main()
                    aggregate = json.loads(module.AGGREGATE.read_text())
                    return rc, calls, aggregate
                def validate(aggregate):
                    return C9F.validate_aggregate(aggregate, focal, kind, module.RUN_ID,
                                                  DATE, frozen, identity)

                rc, calls, aggregate = run_result(
                    lambda calls: (calls.append(1) or {"status": "stopped_unknown_charge"}))
                self.assertEqual((rc, len(calls)), (2, 1))
                self.assertIn("stopped_unknown_charge", aggregate["stopped"])
                pu = next(iter(aggregate["per_unit"].values()))
                self.assertEqual((pu["status"], pu["n_pairs_ok"], pu["fully_rerated"]),
                                 ("failed", 0, False))
                with self.assertRaises(C9F.PrepError):
                    validate(aggregate)

                rc, calls, aggregate = run_result(
                    lambda calls: (calls.append(1) or {"status": "rejected", "cost_usd": "0.01"}))
                self.assertEqual((rc, len(calls)), (2, 6))
                pu = next(iter(aggregate["per_unit"].values()))
                self.assertEqual((pu["n_pairs_completed"], pu["n_pairs_ok"], pu["fully_rerated"]),
                                 (6, 0, False))
                with self.assertRaises(C9F.PrepError):
                    validate(aggregate)

                def mixed(calls):
                    calls.append(1)
                    if len(calls) % 2:
                        return {"status": "ok", "A_rating": 0.25, "B_rating": 0.75,
                                "cost_usd": "0.01"}
                    return {"status": "rejected", "cost_usd": "0.01"}
                rc, calls, aggregate = run_result(mixed)
                self.assertEqual((rc, len(calls)), (2, 6))
                pu = next(iter(aggregate["per_unit"].values()))
                self.assertEqual((pu["n_pairs_completed"], pu["n_pairs_ok"], pu["fully_rerated"]),
                                 (6, 3, False))
                with self.assertRaises(C9F.PrepError):
                    validate(aggregate)

                module.MAX_USD_RERATE = Decimal("0.01")
                rc, calls, aggregate = run_result(_ok_result)
                module.MAX_USD_RERATE = Decimal("10.00")
                self.assertEqual((rc, len(calls)), (2, 1))
                self.assertIn("MAX_USD_RERATE", aggregate["stopped"])
                self.assertFalse(next(iter(aggregate["per_unit"].values()))["fully_rerated"])
                with self.assertRaises(C9F.PrepError):
                    validate(aggregate)

                rc, calls, aggregate = run_result(_ok_result)
                self.assertEqual((rc, len(calls)), (0, 6))
                validated = validate(aggregate)
                self.assertEqual(len(validated), 1)
                pu = next(iter(validated.values()))
                self.assertEqual((pu["n_pairs_expected"], pu["n_pairs_completed"],
                                  pu["n_pairs_ok"], pu["fully_rerated"]), (6, 6, 6, True))


class TestCascade9SyncHandoff(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cascade9-sync-handoff-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = Fixture(self.temp.name)
        self.fixture.integrated()
        _complete_rerates(self, self.fixture)
        self.country, self.admin1 = _load_sync_modules(self, self.fixture)
        self.country_path = self.fixture.root / "data/countries.json"
        self.admin1_path = self.fixture.root / "data/admin1.json"
        self.original_country = self.country_path.read_bytes()
        self.original_admin1 = self.admin1_path.read_bytes()
        self.country_agg_path = self.country.AGG
        self.admin1_agg_path = self.admin1.AGG
        self.country_agg_bytes = self.country_agg_path.read_bytes()
        self.admin1_agg_bytes = self.admin1_agg_path.read_bytes()

    def assert_initial_data(self):
        self.assertEqual(self.country_path.read_bytes(), self.original_country)
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)

    def _replayed_rating_mutation(self, original, side, value):
        """Forge one focal while preserving its sequential stored replay."""
        doc = json.loads(original)
        region, pu = next(iter(doc["per_unit"].items()))
        score = pu["seed_previous_final"]
        for entry in doc["iterations"]:
            if entry["focal"] != region:
                continue
            if side == "both":
                entry["A_rating"] = entry["B_rating"] = value
            else:
                entry[side] = value
            rating = (entry["A_rating"] if entry["A_region"] == region
                      else entry["B_rating"])
            update = entry["update"]
            new_score = (1 - update["alpha"]) * score + update["alpha"] * rating
            update.update(rating=rating, old_score=score, new_score=new_score)
            score = new_score
        pu["rerate_final"] = score
        return doc

    def _assert_domain_rejection_at_both_entries(self, path, original, doc):
        path.write_text(json.dumps(doc))
        try:
            for entry_point, module in (("country", self.country), ("ADM1", self.admin1)):
                with self.subTest(entry_point=entry_point):
                    with contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(C9F.PrepError, r"\[0,1\]"):
                            module.main()
                    self.assert_initial_data()
        finally:
            path.write_bytes(original)
        self.assert_initial_data()

    def test_numeric_domain_forgery_rejected_by_both_real_entry_points(self):
        lanes = (("country", self.country_agg_path, self.country_agg_bytes),
                 ("admin1", self.admin1_agg_path, self.admin1_agg_bytes))
        for lane, path, original in lanes:
            for side in ("A_rating", "B_rating"):
                for value in (-0.25, 5.0):
                    with self.subTest(lane=lane, side=side, value=value, replay=True):
                        doc = self._replayed_rating_mutation(original, side, value)
                        self._assert_domain_rejection_at_both_entries(path, original, doc)

            # The independent review's production-entry reproduction: both
            # partner ratings are 5.0 and every sequential update is consistent.
            with self.subTest(lane=lane, side="both", value=5.0, review_reproduction=True):
                doc = self._replayed_rating_mutation(original, "both", 5.0)
                self._assert_domain_rejection_at_both_entries(path, original, doc)

            for side in ("A_rating", "B_rating"):
                for value in (float("nan"), float("inf"), True, "0.5"):
                    with self.subTest(lane=lane, side=side, value=repr(value)):
                        doc = json.loads(original)
                        region = next(iter(doc["per_unit"]))
                        for entry in doc["iterations"]:
                            if entry["focal"] == region:
                                entry[side] = value
                        self._assert_domain_rejection_at_both_entries(path, original, doc)

            for field in ("seed_previous_final", "rerate_final"):
                for value in (-0.25, 5.0, float("nan"), float("inf"), True, "0.5"):
                    with self.subTest(lane=lane, field=field, value=repr(value)):
                        doc = json.loads(original)
                        pu = next(iter(doc["per_unit"].values()))
                        pu[field] = value
                        self._assert_domain_rejection_at_both_entries(path, original, doc)

    def test_missing_partial_other_aggregate_and_out_of_order_never_write(self):
        self.admin1_agg_path.unlink()
        with self.assertRaises(C9F.PrepError):
            self.country.main()
        self.assert_initial_data()
        self.admin1_agg_path.write_bytes(self.admin1_agg_bytes)
        partial = json.loads(self.admin1_agg_bytes)
        partial["per_unit"].pop(next(iter(partial["per_unit"])))
        self.admin1_agg_path.write_text(json.dumps(partial))
        with self.assertRaises(C9F.PrepError):
            self.country.main()
        self.assert_initial_data()
        self.admin1_agg_path.write_bytes(self.admin1_agg_bytes)
        with self.assertRaisesRegex(C9F.PrepError, "out-of-order"):
            self.admin1.main()
        self.assert_initial_data()

    def test_valid_ordered_handoff_and_failure_between_replacements_recovery(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.country.main(), 0)
        post_country = self.country_path.read_bytes()
        self.assertNotEqual(post_country, self.original_country)
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)

        self.country_agg_path.unlink()
        with self.assertRaises(C9F.PrepError):
            self.admin1.main()
        self.assertEqual(self.country_path.read_bytes(), post_country)
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)
        self.country_agg_path.write_bytes(self.country_agg_bytes)
        partial = json.loads(self.country_agg_bytes)
        partial["per_unit"].pop(next(iter(partial["per_unit"])))
        self.country_agg_path.write_text(json.dumps(partial))
        with self.assertRaises(C9F.PrepError):
            self.admin1.main()
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)
        self.country_agg_path.write_bytes(self.country_agg_bytes)

        self.admin1_path.write_bytes(self.original_admin1 + b" ")
        with self.assertRaises(C9F.PrepError):
            self.admin1.main()
        self.assertEqual(self.country_path.read_bytes(), post_country)
        self.admin1_path.write_bytes(self.original_admin1)

        original_atomic = C9F.atomic_replace
        def fail_replace(*args, **kwargs):
            raise C9F.PrepError("injected ADM1 replacement failure")
        C9F.atomic_replace = fail_replace
        try:
            with self.assertRaisesRegex(C9F.PrepError, "injected ADM1"):
                self.admin1.main()
        finally:
            C9F.atomic_replace = original_atomic
        self.assertEqual(self.country_path.read_bytes(), post_country)
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)

        # The approved intermediate state is explicitly recoverable by ADM1 only.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.admin1.main(), 0)
        self.assertEqual(self.country_path.read_bytes(), post_country)
        self.assertNotEqual(self.admin1_path.read_bytes(), self.original_admin1)
        country_doc = json.loads(post_country)
        admin1_doc = json.loads(self.admin1_path.read_text())
        country_agg = json.loads(self.country_agg_bytes)
        admin1_agg = json.loads(self.admin1_agg_bytes)
        for pu in country_agg["per_unit"].values():
            self.assertEqual(country_doc[pu["rec_id"]]["score"], pu["rerate_final"])
            self.assertEqual(country_doc[pu["rec_id"]]["ratedAt"], "2027-01-15")
        for pu in admin1_agg["per_unit"].values():
            rec = admin1_doc[pu["rec_id"]]
            self.assertEqual(rec["score"], pu["rerate_final"])
            self.assertEqual(rec["iterativeScore"], pu["rerate_final"])
            self.assertEqual(rec["scoreProvenance"]["n_pairs_ok"], 6)

    def test_stale_identity_seed_name_hash_and_post_freeze_edits_fail_both_lanes(self):
        def first_per_unit(doc):
            return next(iter(doc["per_unit"].values()))
        mutations = (
            ("seed", lambda doc: first_per_unit(doc).__setitem__("seed_previous_final", 0.999)),
            ("missing-seed", lambda doc: first_per_unit(doc).pop("seed_previous_final")),
            ("name", lambda doc: first_per_unit(doc).__setitem__("name", "Wrong name")),
            ("missing-name", lambda doc: first_per_unit(doc).pop("name")),
            ("frozen-hash", lambda doc: doc.__setitem__("frozen_sha256", "0" * 64)),
            ("focal-hash", lambda doc: doc.__setitem__("focal_sha256", "0" * 64)),
            ("prep-hash", lambda doc: doc.__setitem__("prep_sha256", "0" * 64)),
        )
        for lane, path, original in (("country", self.country_agg_path, self.country_agg_bytes),
                                     ("admin1", self.admin1_agg_path, self.admin1_agg_bytes)):
            for label, mutate in mutations:
                with self.subTest(lane=lane, mutation=label):
                    doc = json.loads(original)
                    mutate(doc)
                    path.write_text(json.dumps(doc))
                    with self.assertRaises(C9F.PrepError):
                        self.country.main()
                    self.assert_initial_data()
                    path.write_bytes(original)

        for lane, path, rid, original in (("country", self.country_path, "C000", self.original_country),
                                          ("admin1", self.admin1_path, "A0000", self.original_admin1)):
            for field in ("blindSummary", "name"):
                with self.subTest(lane=lane, live_field=field):
                    doc = json.loads(original)
                    doc[rid][field] = "post-freeze mismatch"
                    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
                    with self.assertRaises(C9F.PrepError):
                        self.country.main()
                    path.write_bytes(original)
                    self.assert_initial_data()

        with contextlib.redirect_stdout(io.StringIO()):
            self.country.main()
        post_country = self.country_path.read_bytes()
        doc = json.loads(self.admin1_agg_bytes)
        first_per_unit(doc)["seed_previous_final"] = 0.999
        self.admin1_agg_path.write_text(json.dumps(doc))
        with self.assertRaises(C9F.PrepError):
            self.admin1.main()
        self.assertEqual(self.country_path.read_bytes(), post_country)
        self.assertEqual(self.admin1_path.read_bytes(), self.original_admin1)


class TestCascade9ValidNumericBoundaries(unittest.TestCase):
    def _assert_exact_boundary_handoff(self, boundary):
        with tempfile.TemporaryDirectory(prefix="cascade9-valid-boundary-") as tmp:
            fixture = Fixture(tmp)
            for doc in (fixture.base_c, fixture.cur_c, fixture.base_a, fixture.cur_a):
                for rec in doc.values():
                    rec["score"] = boundary
                    rec["iterativeScore"] = boundary
            fixture.expected_md5 = {
                "data/countries.json": C9F.md5_bytes(C9F.encoded(fixture.base_c)),
                "data/admin1.json": C9F.md5_bytes(C9F.encoded(fixture.base_a)),
            }
            fixture.integrated()
            _complete_rerates(self, fixture)
            country, admin1 = _load_sync_modules(self, fixture)
            paths_and_docs = []
            for path in (country.AGG, admin1.AGG):
                doc = json.loads(path.read_text())
                for region, pu in doc["per_unit"].items():
                    score = pu["seed_previous_final"]
                    self.assertEqual(score, boundary)
                    for entry in doc["iterations"]:
                        if entry["focal"] != region:
                            continue
                        entry["A_rating"] = entry["B_rating"] = boundary
                        update = entry["update"]
                        new_score = ((1 - update["alpha"]) * score
                                     + update["alpha"] * boundary)
                        update.update(rating=boundary, old_score=score, new_score=new_score)
                        score = new_score
                    pu["rerate_final"] = score
                    self.assertEqual(score, boundary)
                path.write_text(json.dumps(doc))
                paths_and_docs.append(doc)

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(country.main(), 0)
                self.assertEqual(admin1.main(), 0)
            country_doc = json.loads((fixture.root / "data/countries.json").read_text())
            admin1_doc = json.loads((fixture.root / "data/admin1.json").read_text())
            for doc, synced in ((paths_and_docs[0], country_doc),
                                (paths_and_docs[1], admin1_doc)):
                for pu in doc["per_unit"].values():
                    rec = synced[pu["rec_id"]]
                    self.assertEqual(pu["rerate_final"], boundary)
                    self.assertEqual(rec["score"], pu["rerate_final"])
                    self.assertEqual(rec["iterativeScore"], pu["rerate_final"])

    def test_zero_boundary_exact_replay_and_joint_sync(self):
        self._assert_exact_boundary_handoff(0.0)

    def test_one_boundary_exact_replay_and_joint_sync(self):
        self._assert_exact_boundary_handoff(1.0)


class TestCascade9EmptyLaneHandoff(unittest.TestCase):
    def test_valid_ordered_handoff_with_either_empty_lane(self):
        for empty_kind in ("country", "admin1"):
            with self.subTest(empty=empty_kind), tempfile.TemporaryDirectory(
                    prefix="cascade9-empty-handoff-") as tmp:
                fixture = Fixture(tmp)
                if empty_kind == "country":
                    fixture.make_single_admin1_change()
                else:
                    fixture.cur_c["C000"]["blindOutOfScope"] = "excluded parent change"
                    entries = [{"kind": "country", "rec_id": "C000", "name": "Country 0",
                                "reasons": ["test"]}]
                    fixture.write_working()
                    fixture.write_scope(entries)
                focal = fixture.run_focal()
                fixture.run_freeze()
                self.assertEqual(focal["n_country" if empty_kind == "country" else "n_admin1"], 0)
                _complete_rerates(self, fixture)
                country, admin1 = _load_sync_modules(self, fixture)
                original_country = (fixture.root / "data/countries.json").read_bytes()
                original_admin1 = (fixture.root / "data/admin1.json").read_bytes()
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(country.main(), 0)
                    self.assertEqual(admin1.main(), 0)
                if empty_kind == "country":
                    self.assertEqual((fixture.root / "data/countries.json").read_bytes(),
                                     original_country)
                    self.assertNotEqual((fixture.root / "data/admin1.json").read_bytes(),
                                        original_admin1)
                else:
                    self.assertNotEqual((fixture.root / "data/countries.json").read_bytes(),
                                        original_country)
                    self.assertEqual((fixture.root / "data/admin1.json").read_bytes(),
                                     original_admin1)


class TestAdm1FinalApplicationDomain(_TmpCase):
    def test_final_application_domain_rejects_before_write(self):
        module = _fresh_module("adm1_sync_finals", self.env)
        old_path = module.H.ADMIN1_PATH
        module.H.ADMIN1_PATH = self.apath
        self.addCleanup(setattr, module.H, "ADMIN1_PATH", old_path)
        before = self.apath.read_bytes()
        for field in ("seed_previous_final", "rerate_final"):
            for value in (-0.25, 5.0, float("nan"), float("inf"), True, "0.5"):
                with self.subTest(field=field, value=repr(value)):
                    pu = _final("A1", "admin1", 0.12, seed=0.30)
                    pu[field] = value
                    with self.assertRaisesRegex(C9F.PrepError, r"\[0,1\]"):
                        module._write_sync(copy.deepcopy(self.admin1),
                                           {"region-a1": pu}, {"A1"})
                    self.assertEqual(self.apath.read_bytes(), before)


class TestHistoricalAdm1Sync(_TmpCase):
    def test_historical_append_only_lane_still_applies(self):
        module = _fresh_module("adm1_sync_finals",
                               {"RERATE8": "1", "FOCAL8_PATH": str(self.focal_path),
                                "OPENROUTER_KEY": "dummy"})
        module.AGG = self.tmp / "missing-historical-primary.json"
        module.AGG_APPEND = self.tmp / "historical-append.json"
        module.AGG_APPEND.write_text(json.dumps({"per_unit": {
            "region-a1": _final("A1", "admin1", 0.12, seed=0.30)}}))
        orig_path, orig_load = module.H.ADMIN1_PATH, module.H.load_admin1
        module.H.ADMIN1_PATH = self.apath
        module.H.load_admin1 = lambda: json.loads(self.apath.read_text(encoding="utf-8"))
        try:
            self.assertEqual(module.main(), 0)
        finally:
            module.H.ADMIN1_PATH, module.H.load_admin1 = orig_path, orig_load
        after = json.loads(self.apath.read_text(encoding="utf-8"))
        self.assertEqual(after["A1"]["score"], 0.12)
        self.assertEqual(after["A1"]["ratedAt"], "2026-01-01")
        self.assertEqual(after["A2"], self.admin1["A2"])

    def test_unexpected_mutations_rejected(self):
        module = _fresh_module("adm1_sync_finals", self.env)
        focals = module.load_focal_ids(self.focal_path, "admin1")
        tampered = copy.deepcopy(self.admin1)
        tampered["A1X"]["summary"] = "<p>tampered prose</p>"
        tampered["A1"]["blindSummary"] = "tampered blind"
        found = module.find_unexpected_changes(self.admin1, tampered, focals)
        self.assertEqual(sorted(found), [("A1", "blindSummary"), ("A1X", "summary")])
        with self.assertRaises(SystemExit):
            module.verify_recordwise(self.admin1, tampered, focals)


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
