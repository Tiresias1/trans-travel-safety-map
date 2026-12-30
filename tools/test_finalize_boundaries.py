#!/usr/bin/env python3
"""Tests for tools/finalize_boundaries.py — synthetic inline GeoJSON fixtures only.

Covers the V2 task contract:
  - drop-list applied (default ATA,TKL; explicit --drop replaces; --drop '' disables;
    admin1 matched on its iso3 property)
  - extra properties dropped, output props EXACTLY the required set
  - missing required property fails closed (exit 1, nothing written)
  - duplicate join key fails closed (finalize AND validate-only modes)
  - null geometry / missing input file fail closed
  - tolerance=0 preserves coordinates exactly; large tolerance reduces vertices
  - validate-only detects geo/data key mismatches and PRI-style iso3 mismatch
    as WARNINGS with exit 0 (warning-only)
  - dry-run writes nothing; --write requires explicit out path; in-place
    overwrite refused

Run: python3 tools/test_finalize_boundaries.py
     python3 -m pytest tools/test_finalize_boundaries.py
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CLI = TOOLS / "finalize_boundaries.py"


def square_ring(x0, y0, size=1.0):
    return [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size],
            [x0, y0 + size], [x0, y0]]


def circle_ring(cx, cy, r, n=64):
    pts = [[cx + r * math.cos(2 * math.pi * i / n),
            cy + r * math.sin(2 * math.pi * i / n)] for i in range(n)]
    pts.append(list(pts[0]))
    return pts


def feature(props, ring):
    return {"type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": props}


def country(iso3, name, x0, **extra):
    props = {"iso3": iso3, "name": name, "island": False}
    props.update(extra)
    return feature(props, square_ring(x0, 0.0))


def admin1(shape_id, iso3, name, x0, code="XX-1"):
    return feature({"shapeID": shape_id, "iso3": iso3, "code": code,
                    "name": name, "island": False}, square_ring(x0, 10.0))


def write_gj(path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}),
                    encoding="utf-8")


def run_cli(*args):
    return subprocess.run([sys.executable, str(CLI)] + [str(a) for a in args],
                          capture_output=True, text=True)


def count_vertices(geom):
    def rec(c):
        if isinstance(c, (int, float)):
            return 0
        if len(c) and isinstance(c[0], (int, float)):
            return 1
        return sum(rec(x) for x in c)
    return rec(geom["coordinates"])


class FinalizeBoundariesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def p(self, name):
        return self.dir / name

    def test_drop_list_applied(self):
        cin = self.p("c_in.geojson")
        write_gj(cin, [country("ABW", "Aruba", 0.0),
                       country("ATA", "Antarctica", 10.0),
                       country("TKL", "Tokelau", 20.0)])
        # default drop list ATA,TKL (dry-run)
        r = run_cli("--countries-in", cin, "--countries-out", self.p("c_out.geojson"))
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.loads(r.stdout)
        layer = s["layers"]["countries"]
        self.assertEqual(s["drop"], ["ATA", "TKL"])
        self.assertEqual(layer["features_in"], 3)
        self.assertEqual(layer["features_out"], 1)
        self.assertEqual(sorted(d["key"] for d in layer["dropped"]), ["ATA", "TKL"])
        for d in layer["dropped"]:
            self.assertTrue(d["reason"])
        # explicit --drop REPLACES the default
        r = run_cli("--countries-in", cin, "--countries-out", self.p("o2"),
                    "--drop", "ABW")
        s = json.loads(r.stdout)
        layer = s["layers"]["countries"]
        self.assertEqual(s["drop"], ["ABW"])
        self.assertEqual(layer["features_out"], 2)
        self.assertEqual([d["key"] for d in layer["dropped"]], ["ABW"])
        # --drop '' disables dropping entirely
        r = run_cli("--countries-in", cin, "--countries-out", self.p("o3"),
                    "--drop", "")
        s = json.loads(r.stdout)
        self.assertEqual(s["layers"]["countries"]["features_out"], 3)
        self.assertEqual(s["layers"]["countries"]["dropped"], [])
        # comma-separated + repeatable forms
        r = run_cli("--countries-in", cin, "--countries-out", self.p("o4"),
                    "--drop", "ATA,TKL", "--drop", "ABW")
        s = json.loads(r.stdout)
        self.assertEqual(s["layers"]["countries"]["features_out"], 0)
        # admin1 drop matches on the iso3 property
        ain = self.p("a_in.geojson")
        write_gj(ain, [admin1("S1", "ATA", "Antarctic unit", 0.0),
                       admin1("S2", "ABW", "Aruba unit", 10.0)])
        r = run_cli("--admin1-in", ain, "--admin1-out", self.p("a_out"))
        self.assertEqual(r.returncode, 0, r.stderr)
        layer = json.loads(r.stdout)["layers"]["admin1"]
        self.assertEqual(layer["features_out"], 1)
        self.assertEqual([d["key"] for d in layer["dropped"]], ["S1"])

    def test_extra_props_dropped(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        write_gj(cin, [country("ABW", "Aruba", 0.0, extra="x", note=1)])
        r = run_cli("--countries-in", cin, "--countries-out", cout, "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(cout.read_text(encoding="utf-8"))
        props = out["features"][0]["properties"]
        self.assertEqual(set(props.keys()), {"iso3", "name", "island"})
        s = json.loads(r.stdout)
        self.assertEqual(s["layers"]["countries"]["extra_properties_dropped"],
                         {"extra": 1, "note": 1})
        self.assertEqual(s["mode"], "write")
        self.assertIn("bytes_out", s["layers"]["countries"])
        # admin1 projection is exactly the 5 required props
        ain = self.p("a_in.geojson")
        aout = self.p("a_out.geojson")
        write_gj(ain, [admin1("S1", "ABW", "Aruba unit", 0.0)])
        f = json.loads(ain.read_text())["features"][0]
        f["properties"]["junk"] = True
        write_gj(ain, [f])
        r = run_cli("--admin1-in", ain, "--admin1-out", aout, "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        props = json.loads(aout.read_text())["features"][0]["properties"]
        self.assertEqual(set(props.keys()), {"shapeID", "iso3", "code", "name", "island"})

    def test_missing_required_prop_fails(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        bad = country("ABW", "Aruba", 0.0)
        del bad["properties"]["name"]
        write_gj(cin, [bad])
        r = run_cli("--countries-in", cin, "--countries-out", cout, "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing required property", r.stderr)
        self.assertFalse(cout.exists(), "fail-closed run must not write output")
        self.assertEqual(json.loads(r.stdout)["status"], "failed")

    def test_duplicate_key_fails(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        write_gj(cin, [country("ABW", "Aruba", 0.0), country("ABW", "Aruba II", 10.0)])
        r = run_cli("--countries-in", cin, "--countries-out", cout, "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("duplicate join key", r.stderr)
        self.assertFalse(cout.exists())
        # admin1 duplicate shapeID also fails
        ain = self.p("a_in.geojson")
        write_gj(ain, [admin1("S1", "ABW", "one", 0.0), admin1("S1", "ABW", "two", 10.0)])
        r = run_cli("--admin1-in", ain, "--admin1-out", self.p("a_out"), "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("duplicate join key", r.stderr)

    def test_null_geometry_and_missing_input_fail(self):
        cin = self.p("c_in.geojson")
        bad = country("ABW", "Aruba", 0.0)
        bad["geometry"] = None
        write_gj(cin, [bad])
        r = run_cli("--countries-in", cin, "--countries-out", self.p("o"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("null geometry", r.stderr)
        r = run_cli("--countries-in", self.p("does_not_exist.geojson"),
                    "--countries-out", self.p("o2"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing countries input file", r.stderr)

    def test_tolerance_zero_preserves_coordinates(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        ring = circle_ring(0.0, 0.0, 1.0, n=64)
        write_gj(cin, [feature({"iso3": "ABW", "name": "Aruba", "island": True}, ring)])
        before = json.loads(cin.read_text())["features"][0]["geometry"]
        r = run_cli("--countries-in", cin, "--countries-out", cout,
                    "--tolerance", "0", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        after = json.loads(cout.read_text())["features"][0]["geometry"]
        self.assertEqual(after, before, "tolerance=0 must be an exact passthrough")

    def test_large_tolerance_reduces_vertices(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        ring = circle_ring(0.0, 0.0, 1.0, n=64)
        write_gj(cin, [feature({"iso3": "ABW", "name": "Aruba", "island": True}, ring)])
        n_in = count_vertices(json.loads(cin.read_text())["features"][0]["geometry"])
        r = run_cli("--countries-in", cin, "--countries-out", cout,
                    "--tolerance", "0.5", "--write")
        self.assertEqual(r.returncode, 0, r.stderr)
        out_feat = json.loads(cout.read_text())["features"][0]
        n_out = count_vertices(out_feat["geometry"])
        self.assertLess(n_out, n_in, f"expected fewer vertices: {n_out} !< {n_in}")
        self.assertGreaterEqual(n_out, 4, "preserve_topology must keep a valid ring")
        s = json.loads(r.stdout)
        self.assertEqual(s["tolerance"], 0.5)
        self.assertEqual(s["layers"]["countries"]["features_out"], 1)

    def test_validate_only_warnings_and_exit_zero(self):
        cin = self.p("c_in.geojson")
        cdaten = self.p("c_data.json")
        write_gj(cin, [country("ABW", "Aruba", 0.0),
                       country("XYZ", "Nowhere", 10.0),
                       country("AAA", "Alpha", 20.0)])
        cdaten.write_text(json.dumps({
            "ABW": {"name": "Aruba"},
            "AAA": {"name": "Beta"},          # name mismatch
            "YYZ": {"name": "Missing"},        # data-not-in-geo
        }), encoding="utf-8")
        ain = self.p("a_in.geojson")
        adaten = self.p("a_data.json")
        write_gj(ain, [admin1("S1", "USA", "Puerto Rico", 0.0, code="US-PR")])
        adaten.write_text(json.dumps({
            "S1": {"iso3": "PRI", "name": "Puerto Rico"},  # PRI-style iso3 mismatch
        }), encoding="utf-8")
        r = run_cli("--validate-only", "--countries-in", cin, "--admin1-in", ain,
                    "--countries-data", cdaten, "--admin1-data", adaten)
        self.assertEqual(r.returncode, 0, r.stderr)  # warning-only -> exit 0
        self.assertIn("WARNING", r.stderr)
        s = json.loads(r.stdout)
        self.assertEqual(s["mode"], "validate-only")
        self.assertEqual(s["status"], "ok")
        types = {(w["layer"], w["type"], w["key"]) for w in s["warnings"]}
        self.assertIn(("countries", "geo-not-in-data", "XYZ"), types)
        self.assertIn(("countries", "data-not-in-geo", "YYZ"), types)
        self.assertIn(("countries", "name-mismatch", "AAA"), types)
        self.assertIn(("admin1", "iso3-mismatch", "S1"), types)
        iso_w = [w for w in s["warnings"] if w["type"] == "iso3-mismatch"][0]
        self.assertEqual(iso_w["geo"], "USA")
        self.assertEqual(iso_w["data"], "PRI")
        cv = s["layers"]["countries"]["validation"]
        self.assertEqual(cv["geo_features"], 3)
        self.assertEqual(cv["data_records"], 3)
        self.assertEqual(cv["geo_not_in_data"], 1)
        self.assertEqual(cv["data_not_in_geo"], 1)
        av = s["layers"]["admin1"]["validation"]
        self.assertEqual(av["field_mismatches"], 1)

    def test_validate_only_duplicate_key_still_fails_closed(self):
        cin = self.p("c_in.geojson")
        cdaten = self.p("c_data.json")
        write_gj(cin, [country("ABW", "Aruba", 0.0), country("ABW", "Aruba II", 10.0)])
        cdaten.write_text(json.dumps({"ABW": {"name": "Aruba"}}), encoding="utf-8")
        r = run_cli("--validate-only", "--countries-in", cin,
                    "--countries-data", cdaten)
        self.assertEqual(r.returncode, 1, "duplicate join keys fail closed in every mode")
        s = json.loads(r.stdout)
        self.assertEqual(s["status"], "failed")
        self.assertIn(("countries", "duplicate-key", "ABW"),
                      {(w["layer"], w["type"], w["key"]) for w in s["warnings"]})

    def test_dry_run_writes_nothing(self):
        cin = self.p("c_in.geojson")
        cout = self.p("c_out.geojson")
        write_gj(cin, [country("ABW", "Aruba", 0.0)])
        r = run_cli("--countries-in", cin, "--countries-out", cout,
                    "--tolerance", "0.1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(cout.exists(), "dry-run must not write the output file")
        s = json.loads(r.stdout)
        self.assertEqual(s["mode"], "dry-run")
        layer = s["layers"]["countries"]
        self.assertIsNone(layer["output"])
        self.assertNotIn("bytes_out", layer)
        self.assertIn("bytes_out_projected", layer)
        self.assertEqual(layer["features_out"], 1)

    def test_write_requires_explicit_out_and_refuses_inplace(self):
        cin = self.p("c_in.geojson")
        write_gj(cin, [country("ABW", "Aruba", 0.0)])
        r = run_cli("--countries-in", cin, "--write")
        self.assertEqual(r.returncode, 2, "argparse error: --write needs --countries-out")
        r = run_cli("--countries-in", cin, "--countries-out", cin, "--write")
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing to overwrite input in place", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
