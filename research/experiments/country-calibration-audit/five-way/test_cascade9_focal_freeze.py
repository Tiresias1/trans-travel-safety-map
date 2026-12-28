#!/usr/bin/env python3
"""Offline synthetic + real-renderer CASCADE-9 focal/freeze regressions."""
from __future__ import annotations
import contextlib, copy, importlib, io, json, os, sys, tempfile, unittest
from pathlib import Path
import cascade9_focal as F
import cascade9_freeze as Z
import harness as REAL_H

DATE = "20270115"
COMMIT = "synthetic-base"


def encoded(doc):
    return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")


def write_json(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded(doc))


class FakeHarness:
    """Deterministic renderer mirroring parent field exclusion/source cap."""
    def render_country_dossier(self, iso, countries, include_regimes=True):
        rec = countries[iso]
        return "country|" + "|".join(str(rec.get(f, "")) for f in F.BLIND)

    def render_admin1_dossier(self, sid, iso, admin1, countries):
        rec, parent = admin1[sid], countries.get(iso, {})
        framework = [str(parent.get(f, "")) for f in
                     ("blindSummary", "blindTangential", "blindLocalsOnly")]
        framework.extend(str(x) for x in (parent.get("blindSourceSummaries") or [])[:8])
        own = "|".join(str(rec.get(f, "")) for f in F.BLIND)
        if rec.get("estimated"):
            own += "|estimated"
        return ("PARENT NATIONAL FRAMEWORK\n" + "|".join(framework)
                + "\n\n### DIVISION EVIDENCE\n" + own)

    def neutralize(self, text, rec_name, iso3, parent_name, score_values=(),
                   sibling_names=(), division_repl="this division"):
        return str(text)

    def _replace_terms(self, text, terms, repl):
        for term in terms:
            text = text.replace(term, repl)
        return text


class FakeGA:
    @staticmethod
    def build_dossier(base, summary, has_blind_summary):
        return base if has_blind_summary else base + "|summary|" + summary


class Fixture:
    def __init__(self, root):
        self.root = Path(root)
        self.fw = self.root / "fw"
        self.tmp = self.root / "tmp"
        self.tmp.mkdir(parents=True)
        self.base_c = {}
        for i in range(233):
            rid = f"C{i:03d}"
            score = round(0.1 + (i % 800) / 1000, 6)
            self.base_c[rid] = {
                "name": f"Country {i}", "score": score, "iterativeScore": score,
                "summary": f"visible country {i}", "blindSummary": f"country blind {i}",
                "blindTangential": f"country tangential {i}",
                "blindSourceSummaries": [f"source {i}-{j}" for j in range(9)],
            }
        self.base_a = {}
        for i in range(3241):
            rid = f"A{i:04d}"
            score = round(0.05 + (i % 900) / 1000, 6)
            self.base_a[rid] = {
                "name": f"Division {i}", "iso3": f"C{i % 233:03d}",
                "score": score, "iterativeScore": score if i % 2 == 0 else None,
                "summary": f"visible division {i}", "blindSummary": f"division blind {i}",
                "blindLocalsOnly": f"division locals {i}",
            }
        self.base_a["A0001"]["blindSummary"] = ""
        self.base_a["A0001"]["summary"] = "old fallback summary"
        self.cur_c, self.cur_a = copy.deepcopy(self.base_c), copy.deepcopy(self.base_a)
        self.dependency_bytes = {}
        self._write_dependencies()
        self.expected_md5 = {
            "data/countries.json": F.md5_bytes(encoded(self.base_c)),
            "data/admin1.json": F.md5_bytes(encoded(self.base_a)),
        }

    def _write_dependencies(self):
        for rel in F.FW_DEPENDENCIES:
            logical = F.FW_PREFIX + rel
            data = (F.ROOT / logical).read_bytes()
            path = self.fw / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.dependency_bytes[logical] = data
        for logical in F.ROOT_DEPENDENCIES:
            data = (F.ROOT / logical).read_bytes()
            path = self.root / logical
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.dependency_bytes[logical] = data
        # Two discovered batches cover every synthetic country for real H integration.
        for batch in range(2):
            doc = {rid: {"blindDiversity": f"synthetic regimes {rid}"}
                   for i, rid in enumerate(self.base_c) if i % 2 == batch}
            path = self.fw / f"frozen/diversity/batch-{batch}.json"
            write_json(path, doc)
            self.dependency_bytes[F.FW_PREFIX + "frozen/diversity/" + path.name] = path.read_bytes()

    def loader(self, root, commit, path):
        if path == "data/countries.json":
            return encoded(self.base_c)
        if path == "data/admin1.json":
            return encoded(self.base_a)
        return self.dependency_bytes[path]

    def dependency_lister(self, root, commit):
        return [key for key in self.dependency_bytes
                if key.startswith(F.FW_PREFIX + "frozen/diversity/")]

    def write_working(self):
        write_json(self.root / "data/countries.json", self.cur_c)
        write_json(self.root / "data/admin1.json", self.cur_a)

    def write_scope(self, entries):
        write_json(self.fw / "research/cascade9-forced-inclusion.json", {"entries": entries})
        ids = F.regen_run_ids(DATE)
        for kind, filename in (("country", "dossier-quality-manifest-cascade9.json"),
                               ("admin1", "dossier-quality-manifest-adm1-cascade9.json")):
            records = [{"kind": kind, "rec_id": e["rec_id"], "name": e["name"],
                        "status": "written"} for e in entries if e["kind"] == kind]
            write_json(self.fw / "research" / filename,
                       {"run_id": ids[kind], "records": records})

    def make_render_changes(self):
        self.cur_c["C000"]["blindSummary"] = "changed country blind"
        self.cur_a["A0000"]["blindSummary"] = "changed own division blind"
        self.cur_a["A0233"]["blindSummary"] = "changed non-reg division blind"
        self.cur_a["A0001"]["summary"] = "new fallback summary"
        self.cur_a["A0002"]["summary"] = "visible-only division change"
        self.cur_c["C003"]["summary"] = "visible-only country change"
        entries = [
            {"kind": "country", "rec_id": "C000", "name": "Country 0", "reasons": ["test"]},
            {"kind": "admin1", "rec_id": "A0000", "name": "Division 0", "reasons": ["test"]},
        ]
        self.write_working(); self.write_scope(entries)
        return entries

    def make_single_admin1_change(self):
        self.cur_a["A0000"]["blindSummary"] = "changed own division blind"
        entries = [{"kind": "admin1", "rec_id": "A0000", "name": "Division 0",
                    "reasons": ["test"]}]
        self.write_working(); self.write_scope(entries)
        return entries

    def run_focal(self, harness=None, replace_func=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return F.run(root=self.root, fw=self.fw, tmp_dir=self.tmp, commit=COMMIT,
                         baseline_loader=self.loader, expected_baseline_md5=self.expected_md5,
                         harness=harness or FakeHarness(), ga=FakeGA(),
                         environ={"CASCADE9_RUN_DATE": DATE}, replace_func=replace_func,
                         dependency_lister=self.dependency_lister)

    def run_freeze(self, replace_func=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return Z.freeze(root=self.root, fw=self.fw, tmp_dir=self.tmp, commit=COMMIT,
                            baseline_loader=self.loader, expected_baseline_md5=self.expected_md5,
                            environ={"CASCADE9_RUN_DATE": DATE}, replace_func=replace_func,
                            dependency_lister=self.dependency_lister)

    def frozen_paths(self):
        return Z.paths(self.fw, self.tmp, DATE)

    def integrated(self):
        self.make_render_changes()
        focal = self.run_focal()
        frozen = self.run_freeze()
        return focal, frozen

class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cascade9-focal-freeze-test-")
        self.addCleanup(self.temp.cleanup)
        self.fixture = Fixture(self.temp.name)

    def assert_no_focal(self, f=None):
        f = f or self.fixture
        p = F.focal_paths(f.fw, f.tmp)
        self.assertFalse(p["tmp"].exists())
        self.assertFalse(p["tracked"].exists())
        self.assertFalse(p["count"].exists())

    def assert_no_frozen(self, f=None):
        f = f or self.fixture
        p = f.frozen_paths()
        self.assertFalse(p["country_frozen"].exists())
        self.assertFalse(p["adm1_frozen"].exists())
        self.assertFalse(p["prep"].exists())


class FocalFreezeTests(FixtureCase):
    def test_default_prep_directory_is_repository_local(self):
        self.assertEqual(F.TMP_DIR, F.HERE / "analysis" / "cascade9-prep")
        self.assertEqual(F.TMP_DIR.relative_to(F.HERE), Path("analysis/cascade9-prep"))
        self.assertEqual(F.HERE.relative_to(F.ROOT), Path(F.FW_PREFIX.rstrip("/")))
        self.assertEqual(F.focal_paths(F.HERE)["count"],
                         F.TMP_DIR / "focal9-count.txt")

    def test_full_integration_exact_scope_hashes_and_empty_lane(self):
        f = self.fixture
        focal, frozen = f.integrated()
        self.assertEqual(focal["total"], 16)
        self.assertEqual((focal["n_country"], focal["n_admin1"]), (1, 15))
        self.assertEqual(focal["counts_by_category"], {
            "admin1:blind-only-own": 2,
            "admin1:parent-framework-children": 12,
            "admin1:regenerated": 1,
            "country:regenerated": 1,
        })
        self.assertEqual(focal["regen_set"], ["admin1:A0000", "country:C000"])
        self.assertEqual(focal["run_date"], DATE)
        self.assertEqual(focal["ratedAt"], "2027-01-15")
        self.assertEqual(len(frozen["countries"]), 233)
        self.assertEqual(len(frozen["admin1"]), 3241)
        self.assertEqual(frozen["focal_total"], 16)
        self.assertEqual(frozen["focal_ids"]["countries"], ["C000"])
        self.assertEqual(len(frozen["focal_ids"]["admin1"]), 15)
        diversity = [key for key in frozen["dependency_sha256"] if "/diversity/" in key]
        self.assertEqual(len(diversity), 2)
        p = f.frozen_paths()
        self.assertEqual(p["tmp_focal"].read_bytes(), p["tracked_focal"].read_bytes())
        self.assertEqual(p["country_frozen"].read_bytes(), p["adm1_frozen"].read_bytes())
        self.assertEqual(p["count"].read_bytes(), F.count_text(focal))
        Z.validate_frozen_for_rerate(
            root=f.root, fw=f.fw, frozen_path=p["country_frozen"],
            focal_path=p["tracked_focal"], run_date=DATE, commit=COMMIT,
            prep_path=p["prep"], baseline_loader=f.loader,
            expected_baseline_md5=f.expected_md5,
            dependency_lister=f.dependency_lister)

        # A separate existing records:[] country manifest is a valid empty lane.
        with tempfile.TemporaryDirectory(prefix="cascade9-empty-lane-") as other:
            empty = Fixture(other)
            empty.make_single_admin1_change()
            focal2 = empty.run_focal()
            frozen2 = empty.run_freeze()
            self.assertEqual((focal2["n_country"], focal2["n_admin1"]), (0, 1))
            manifest = F.read_json(F.manifest_paths(empty.fw)["country"])
            self.assertEqual(manifest["records"], [])
            self.assertEqual(frozen2["focal_total"], 1)

    def test_missing_manifest_at_focal_writes_zero_outputs(self):
        f = self.fixture
        f.make_single_admin1_change()
        F.manifest_paths(f.fw)["country"].unlink()
        with self.assertRaises(F.PrepError):
            f.run_focal()
        self.assert_no_focal()

    def test_extra_written_and_missing_forced_are_rejected(self):
        f = self.fixture
        f.make_render_changes()
        path = F.manifest_paths(f.fw)["country"]
        doc = F.read_json(path)
        doc["records"].append({"kind": "country", "rec_id": "C001",
                               "name": "Country 1", "status": "written"})
        write_json(path, doc)
        with self.assertRaisesRegex(F.PrepError, "extra="):
            f.run_focal()
        self.assert_no_focal()

    def test_missing_forced_write_is_rejected(self):
        f = self.fixture
        f.make_render_changes()
        path = F.manifest_paths(f.fw)["admin1"]
        doc = F.read_json(path)
        doc["records"][0]["status"] = "rejected"
        write_json(path, doc)
        with self.assertRaises(F.PrepError):
            f.run_focal()
        self.assert_no_focal()

    def test_forced_manifest_and_working_names_must_agree(self):
        f = self.fixture
        entries = f.make_render_changes()
        entries[0]["name"] = "Wrong forced name"
        f.write_scope(entries)
        with self.assertRaisesRegex(F.PrepError, "name mismatch"):
            f.run_focal()
        self.assert_no_focal()

        with tempfile.TemporaryDirectory(prefix="cascade9WrongManifest-") as other:
            g = Fixture(other)
            g.make_render_changes()
            path = F.manifest_paths(g.fw)["country"]
            doc = F.read_json(path)
            doc["records"][0]["name"] = "Wrong manifest name"
            write_json(path, doc)
            with self.assertRaisesRegex(F.PrepError, "name mismatch"):
                g.run_focal()
            self.assert_no_focal(g)

    def test_dependency_add_remove_and_byte_change_fail_closed(self):
        for mutation in ("byte", "remove", "add"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory(
                    prefix="cascade9-dependency-") as other:
                f = Fixture(other)
                f.make_single_admin1_change()
                batch = f.fw / "frozen/diversity/batch-0.json"
                if mutation == "byte":
                    batch.write_bytes(batch.read_bytes() + b" ")
                elif mutation == "remove":
                    batch.unlink()
                else:
                    write_json(f.fw / "frozen/diversity/new-batch.json", {})
                with self.assertRaises(F.PrepError):
                    f.run_focal()
                self.assert_no_focal(f)

    def test_stale_focal_count_and_run_artifacts_write_no_new_outputs(self):
        for artifact in ("count", "result"):
            with self.subTest(artifact=artifact), tempfile.TemporaryDirectory(
                    prefix="cascade9-stale-") as other:
                f = Fixture(other)
                f.make_single_admin1_change()
                if artifact == "count":
                    (f.tmp / "focal9-count.txt").write_text("stale")
                else:
                    run = f.fw / "runs" / F.rerate_run_ids(DATE)["country"]
                    run.mkdir(parents=True)
                    (run / "result-iter0001.json").write_text("stale")
                with self.assertRaises(F.PrepError):
                    f.run_focal()
                p = F.focal_paths(f.fw, f.tmp)
                self.assertFalse(p["tmp"].exists())
                self.assertFalse(p["tracked"].exists())

class TransactionTests(FixtureCase):
    def test_focal_fault_injection_rolls_back_every_destination(self):
        for fail_at in range(3):
            with self.subTest(fail_at=fail_at), tempfile.TemporaryDirectory(
                    prefix="cascade9-focal-rollback-") as other:
                f = Fixture(other)
                f.make_single_admin1_change()
                calls = []
                def flaky(src, dst):
                    calls.append(Path(dst).name)
                    if len(calls) == fail_at + 1:
                        raise OSError("injected destination failure")
                    return os.replace(src, dst)
                with self.assertRaisesRegex(F.PrepError, "rolled back"):
                    f.run_focal(replace_func=flaky)
                self.assert_no_focal(f)
                self.assertEqual(len(calls), fail_at + 1)
                recovered = f.run_focal()
                self.assertEqual(recovered["total"], 1)

    def test_freeze_fault_injection_rolls_back_every_destination_and_marker_last(self):
        f = self.fixture
        f.make_single_admin1_change()
        f.run_focal()
        for fail_at in range(3):
            with self.subTest(fail_at=fail_at):
                calls = []
                def flaky(src, dst):
                    calls.append(Path(dst).name)
                    if len(calls) == fail_at + 1:
                        raise OSError("injected destination failure")
                    return os.replace(src, dst)
                with self.assertRaisesRegex(F.PrepError, "rolled back"):
                    f.run_freeze(replace_func=flaky)
                self.assert_no_frozen()
        calls = []
        def recording(src, dst):
            calls.append(Path(dst).name)
            return os.replace(src, dst)
        f.run_freeze(replace_func=recording)
        self.assertEqual(calls, ["frozen-presync.json", "frozen-presync.json",
                                 "cascade9-rerate-prep.json"])

    def test_atomic_replace_restores_existing_bytes_on_failure(self):
        path = Path(self.temp.name) / "existing.json"
        path.write_bytes(b"original")
        def fail_after_replace(src, dst):
            os.replace(src, dst)
            raise OSError("post-write verification failure")
        with self.assertRaises(F.PrepError):
            F.atomic_replace(path, b"replacement", replace_func=fail_after_replace)
        self.assertEqual(path.read_bytes(), b"original")


class PostFreezeTests(FixtureCase):
    def test_marker_focal_dependency_data_and_date_changes_fail(self):
        f = self.fixture
        focal, frozen = f.integrated()
        p = f.frozen_paths()
        original_focal = p["tracked_focal"].read_bytes()
        original_frozen = p["country_frozen"].read_bytes()
        original_data = (f.root / "data/countries.json").read_bytes()
        original_dep = (f.fw / "harness.py").read_bytes()

        p["tracked_focal"].write_bytes(original_focal + b" ")
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_marker(p["country_frozen"], p["tracked_focal"], DATE, COMMIT)
        p["tracked_focal"].write_bytes(original_focal)

        doc = F.read_json(p["country_frozen"])
        doc["status"] = "not-ready"
        write_json(p["country_frozen"], doc)
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_marker(p["country_frozen"], p["tracked_focal"], DATE, COMMIT)
        p["country_frozen"].write_bytes(original_frozen)

        (f.fw / "harness.py").write_bytes(original_dep + b"\n# post-freeze edit\n")
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_for_rerate(
                root=f.root, fw=f.fw, frozen_path=p["country_frozen"],
                focal_path=p["tracked_focal"], run_date=DATE, commit=COMMIT,
                prep_path=p["prep"], baseline_loader=f.loader,
                expected_baseline_md5=f.expected_md5,
                dependency_lister=f.dependency_lister)
        (f.fw / "harness.py").write_bytes(original_dep)

        (f.root / "data/countries.json").write_bytes(original_data + b" ")
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_for_rerate(
                root=f.root, fw=f.fw, frozen_path=p["country_frozen"],
                focal_path=p["tracked_focal"], run_date=DATE, commit=COMMIT,
                prep_path=p["prep"], baseline_loader=f.loader,
                expected_baseline_md5=f.expected_md5,
                dependency_lister=f.dependency_lister)
        (f.root / "data/countries.json").write_bytes(original_data)

        doc = F.read_json(p["country_frozen"])
        doc["run_date"] = "20270116"
        write_json(p["country_frozen"], doc)
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_marker(p["country_frozen"], p["tracked_focal"], DATE, COMMIT)

    def test_frozen_map_count_and_live_roster_changes_fail(self):
        f = self.fixture
        f.integrated()
        p = f.frozen_paths()
        original = p["country_frozen"].read_bytes()
        doc = F.read_json(p["country_frozen"])
        doc["countries"].pop("C000")
        write_json(p["country_frozen"], doc)
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_marker(p["country_frozen"], p["tracked_focal"], DATE, COMMIT)
        p["country_frozen"].write_bytes(original)
        live = F.read_json(f.root / "data/countries.json")
        live["C001"]["name"] = "Changed roster"
        write_json(f.root / "data/countries.json", live)
        with self.assertRaises(F.PrepError):
            Z.validate_frozen_for_rerate(
                root=f.root, fw=f.fw, frozen_path=p["country_frozen"],
                focal_path=p["tracked_focal"], run_date=DATE, commit=COMMIT,
                prep_path=p["prep"], baseline_loader=f.loader,
                expected_baseline_md5=f.expected_md5,
                dependency_lister=f.dependency_lister)

    def test_frozen_map_numeric_domain_and_inclusive_boundaries(self):
        f = self.fixture
        focal, frozen = f.integrated()
        invalid_values = (-0.25, 5.0, float("nan"), float("inf"), True, "0.5")
        for kind, rid in (("country", "C000"), ("admin1", "A0000")):
            for value in invalid_values:
                with self.subTest(kind=kind, value=repr(value)):
                    doc = copy.deepcopy(frozen)
                    if kind == "country":
                        doc["countries"][rid] = value
                    else:
                        doc["admin1"][rid]["prev_final"] = value
                    with self.assertRaisesRegex(F.PrepError, r"\[0,1\]"):
                        Z.validate_frozen_maps(doc)
                    with self.assertRaisesRegex(F.PrepError, r"\[0,1\]"):
                        F.expected_rerate_coverage(focal, doc, kind)
            for boundary in (0.0, 1.0):
                with self.subTest(kind=kind, boundary=boundary):
                    doc = copy.deepcopy(frozen)
                    if kind == "country":
                        doc["countries"][rid] = boundary
                    else:
                        doc["admin1"][rid]["prev_final"] = boundary
                    Z.validate_frozen_maps(doc)
                    coverage = F.expected_rerate_coverage(focal, doc, kind)
                    self.assertEqual(coverage[rid]["seed"], boundary)

        countries = copy.deepcopy(f.base_c)
        countries["C000"]["score"] = countries["C000"]["iterativeScore"] = 5.0
        with self.assertRaisesRegex(F.PrepError, r"\[0,1\]"):
            Z.frozen_score_maps(countries, f.base_a)
        admin1 = copy.deepcopy(f.base_a)
        admin1["A0000"]["score"] = admin1["A0000"]["iterativeScore"] = -0.25
        with self.assertRaisesRegex(F.PrepError, r"\[0,1\]"):
            Z.frozen_score_maps(f.base_c, admin1)


class RendererTests(FixtureCase):
    def test_parent_category_uses_rendered_component_exclusion_and_eight_source_cap(self):
        f = self.fixture
        f.make_single_admin1_change()
        # Change only parent blindOutOfScope + source item 9, and toggle a
        # child's estimated flag. The child render changes, parent framework does not.
        f.cur_c["C000"]["blindOutOfScope"] = "new out-of-scope parent text"
        f.cur_c["C000"]["blindSourceSummaries"][8] = "ninth source changed"
        f.cur_a["A0000"]["estimated"] = True
        f.write_working()
        focal = f.run_focal()
        child = next(item for item in focal["focals"] if item["rec_id"] == "A0000")
        self.assertTrue(child["harness_diff"])
        self.assertFalse(child["parent_framework_changed"])
        self.assertEqual(child["category"], "regenerated")  # own forced regen takes precedence

        # Non-regenerated child makes the category assertion unambiguous.
        with tempfile.TemporaryDirectory(prefix="cascade9-parent-category-") as other:
            g = Fixture(other)
            g.make_single_admin1_change()
            g.cur_c["C000"]["blindOutOfScope"] = "new out-of-scope parent text"
            g.cur_c["C000"]["blindSourceSummaries"][8] = "ninth source changed"
            g.cur_a["A0233"]["estimated"] = True
            g.write_working()
            doc = g.run_focal()
            child = next(item for item in doc["focals"] if item["rec_id"] == "A0233")
            self.assertFalse(child["parent_framework_changed"])
            self.assertEqual(child["category"], "other")
            self.assertNotIn("A0233", doc["parent_framework_children"])

            # Item 8 is inside the cap and must change the actual parent component.
            g2_root = Path(other) / "eighth"
            g2_root.mkdir()
            h = Fixture(g2_root)
            h.make_single_admin1_change()
            h.cur_c["C000"]["blindSourceSummaries"][7] = "eighth source changed"
            h.cur_a["A0233"]["estimated"] = True
            h.write_working()
            doc2 = h.run_focal()
            child2 = next(item for item in doc2["focals"] if item["rec_id"] == "A0233")
            self.assertTrue(child2["parent_framework_changed"])
            self.assertEqual(child2["category"], "parent-framework-children")

    def test_actual_harness_parent_component_excludes_out_of_scope_and_caps_sources(self):
        f = self.fixture
        sid, iso = "A0000", "C000"
        before = REAL_H.render_admin1_dossier(sid, iso, f.base_a, f.base_c)
        cur_c, cur_a = copy.deepcopy(f.cur_c), copy.deepcopy(f.cur_a)
        cur_c[iso]["blindOutOfScope"] = "changed excluded field"
        cur_c[iso]["blindSourceSummaries"][8] = "changed ninth source"
        cur_a[sid]["estimated"] = True
        after = REAL_H.render_admin1_dossier(sid, iso, cur_a, cur_c)
        self.assertNotEqual(before, after)
        self.assertEqual(F._parent_framework(before), F._parent_framework(after))
        cur_c[iso]["blindSourceSummaries"][7] = "changed eighth source"
        capped = REAL_H.render_admin1_dossier(sid, iso, cur_a, cur_c)
        self.assertNotEqual(F._parent_framework(before), F._parent_framework(capped))

    def test_real_country_and_admin1_renderer_integration(self):
        f = self.fixture
        f.make_single_admin1_change()
        old_dir = REAL_H.DIVERSITY_DIR
        old_neutralize = REAL_H.neutralize
        old_replace = REAL_H._replace_terms
        REAL_H.DIVERSITY_DIR = f.fw / "frozen/diversity"
        try:
            focal = f.run_focal(harness=REAL_H)
        finally:
            REAL_H.DIVERSITY_DIR = old_dir
            REAL_H.neutralize = old_neutralize
            REAL_H._replace_terms = old_replace
        self.assertEqual(focal["total"], 1)
        self.assertEqual(focal["focals"][0]["rec_id"], "A0000")
        self.assertEqual(focal["focals"][0]["category"], "regenerated")
        self.assertIn("### DIVISION EVIDENCE", REAL_H.render_admin1_dossier(
            "A0000", "C000", f.cur_a, f.cur_c))


class ReratePreflightTests(FixtureCase):
    def _module(self, f):
        keys = ("RERATE9", "FOCAL9_PATH", "CASCADE9_RUN_DATE", "OPENROUTER_KEY")
        old_env = {key: os.environ.get(key) for key in keys}
        old_argv = sys.argv
        old_module = sys.modules.pop("dossier_quality_rerate", None)
        def restore():
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            sys.argv = old_argv
            sys.modules.pop("dossier_quality_rerate", None)
            if old_module is not None:
                sys.modules["dossier_quality_rerate"] = old_module
        self.addCleanup(restore)
        os.environ.update({"RERATE9": "1", "FOCAL9_PATH": str(f.frozen_paths()["tracked_focal"]),
                           "CASCADE9_RUN_DATE": DATE, "OPENROUTER_KEY": "dummy"})
        sys.argv = ["dossier_quality_rerate.py"]
        m = importlib.import_module("dossier_quality_rerate")
        m.HERE = f.fw
        m.ROOT = f.root
        m.RUN_DIR = f.fw / "runs" / F.rerate_run_ids(DATE)["country"]
        m.MANIFEST = F.manifest_paths(f.fw)["country"]
        m.AGGREGATE = f.fw / "analysis/dossier_quality_rerate_cascade9.json"
        m._FOCAL9 = f.frozen_paths()["tracked_focal"]
        m._PREP9 = f.frozen_paths()["prep"]
        original_validate = m.C9Z.validate_frozen_for_rerate
        def validate(**kwargs):
            kwargs.update(commit=COMMIT, baseline_loader=f.loader,
                          expected_baseline_md5=f.expected_md5,
                          dependency_lister=f.dependency_lister,
                          prep_path=f.frozen_paths()["prep"])
            return original_validate(**kwargs)
        m.C9Z.validate_frozen_for_rerate = validate
        self.addCleanup(lambda: setattr(m.C9Z, "validate_frozen_for_rerate", original_validate))
        return m

    def test_valid_frozen_only_run_dir_passes_without_launch(self):
        f = self.fixture
        f.integrated()
        m = self._module(f)
        frozen, focal, data = m._preflight_cascade9()
        self.assertEqual(frozen["run_date"], DATE)
        self.assertEqual(focal["run_date"], DATE)
        self.assertFalse((m.RUN_DIR / "writer.lock").exists())
        self.assertFalse(m.AGGREGATE.exists())

    def test_every_stale_run_artifact_fails_before_mkdir_lock_or_provider(self):
        f = self.fixture
        f.integrated()
        m = self._module(f)
        for name in ("result-iter0001.json", "attempt-iter0001.json",
                     "content-iter0001.txt", "writer.lock", "pair-history.json",
                     "unexpected-directory"):
            with self.subTest(name=name):
                path = m.RUN_DIR / name
                if name == "unexpected-directory":
                    path.mkdir()
                else:
                    path.write_text("stale")
                with self.assertRaises(F.PrepError):
                    m.main()
                self.assertFalse(m.AGGREGATE.exists())
                self.assertEqual({p.name for p in m.RUN_DIR.iterdir()},
                                 {"frozen-presync.json", name})
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink()

    def test_missing_manifest_and_stale_aggregate_do_not_launch(self):
        f = self.fixture
        f.integrated()
        m = self._module(f)
        m.MANIFEST.unlink()
        with self.assertRaises(FileNotFoundError):
            m.main()
        self.assertEqual([p.name for p in m.RUN_DIR.iterdir()], ["frozen-presync.json"])

        with tempfile.TemporaryDirectory(prefix="cascade9-rerate-agg-") as other:
            g = Fixture(other)
            g.integrated()
            n = self._module(g)
            n.AGGREGATE.parent.mkdir(parents=True, exist_ok=True)
            n.AGGREGATE.write_text("stale")
            with self.assertRaises(F.PrepError):
                n.main()
            self.assertEqual([p.name for p in n.RUN_DIR.iterdir()], ["frozen-presync.json"])

    def test_missing_prep_marker_fails_before_lock_write_or_provider(self):
        f = self.fixture
        f.integrated()
        m = self._module(f)
        manifest_before = m.MANIFEST.read_bytes()
        p = f.frozen_paths()
        p["prep"].unlink()  # Remove only the final commit marker after a valid freeze.
        calls = []
        original_do_one = m.GA._do_one
        m.GA._do_one = lambda *args, **kwargs: calls.append(1)
        self.addCleanup(setattr, m.GA, "_do_one", original_do_one)
        with self.assertRaisesRegex(F.PrepError, "missing final rerate prep commit marker"):
            m.main()
        self.assertEqual(calls, [])
        self.assertFalse(m.AGGREGATE.exists())
        self.assertFalse((m.RUN_DIR / "writer.lock").exists())
        self.assertEqual(m.MANIFEST.read_bytes(), manifest_before)
        self.assertEqual([path.name for path in m.RUN_DIR.iterdir()], ["frozen-presync.json"])

    def test_stale_mismatched_marker_and_other_snapshot_fail_closed(self):
        f = self.fixture
        f.integrated()
        m = self._module(f)
        p = f.frozen_paths()
        original_prep = p["prep"].read_bytes()
        for field in ("run_date", "post_regen_sha256", "frozen_sha256"):
            with self.subTest(field=field):
                doc = json.loads(original_prep)
                if field == "run_date":
                    doc[field] = "20270116"
                elif field == "post_regen_sha256":
                    doc[field] = dict(doc[field])
                    doc[field]["data/countries.json"] = "0" * 64
                else:
                    doc[field] = {"country": "0" * 64, "admin1": "0" * 64}
                write_json(p["prep"], doc)
                with self.assertRaises(F.PrepError):
                    m._preflight_cascade9()
                self.assertFalse((m.RUN_DIR / "writer.lock").exists())
                p["prep"].write_bytes(original_prep)
        original_other = p["adm1_frozen"].read_bytes()
        p["adm1_frozen"].write_bytes(original_other + b" ")
        with self.assertRaises(F.PrepError):
            m._preflight_cascade9()
        p["adm1_frozen"].write_bytes(original_other)

    def test_interruption_between_snapshot_and_marker_destinations_rejects_launch(self):
        f = self.fixture
        f.make_single_admin1_change()
        f.run_focal()
        calls = []
        def interrupted(src, dst):
            calls.append(Path(dst).name)
            if Path(dst).name == "cascade9-rerate-prep.json":
                raise KeyboardInterrupt("synthetic interruption before marker commit")
            return os.replace(src, dst)
        with self.assertRaises(KeyboardInterrupt):
            f.run_freeze(replace_func=interrupted)
        self.assertEqual(calls, ["frozen-presync.json", "frozen-presync.json",
                                 "cascade9-rerate-prep.json"])
        p = f.frozen_paths()
        self.assertTrue(p["country_frozen"].is_file())
        self.assertTrue(p["adm1_frozen"].is_file())
        self.assertFalse(p["prep"].exists())
        m = self._module(f)
        with self.assertRaisesRegex(F.PrepError, "missing final rerate prep commit marker"):
            m.main()
        self.assertFalse(m.AGGREGATE.exists())
        self.assertFalse((m.RUN_DIR / "writer.lock").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
