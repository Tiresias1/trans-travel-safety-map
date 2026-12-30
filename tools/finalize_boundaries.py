#!/usr/bin/env python3
"""Finalize boundary layers: simplify + property projection + deliberate drop-list.

V2 recreation of the MISSING V1 step (reports/06-seams.md, Seam 1): no tool in V1
working tree or git history wrote boundaries/countries.geojson or
boundaries/admin1.geojson from the merged/promoted intermediates. V1 evidence
shows that step simplified ~40x (67.4 MB -> 1.67 MB), renamed the outputs, and
dropped ATA + TKL; the exact tolerance and the drop rationale are unrecoverable
from repo evidence, so V2 makes both explicit, documented CLI decisions here
instead of hiding them in an uncommitted script.

Modes:
  dry-run (default):  full processing + JSON report on stdout; writes NOTHING.
  --write:            additionally writes --countries-out / --admin1-out
                      (explicit output paths required; in-place overwrite of the
                      input is refused).
  --validate-only:    no processing, no writes. Hard-checks the input layers
                      (feature counts, unique join keys, required properties,
                      non-null/non-empty geometries, no absent-or-null required
                      properties) and compares join keys plus
                      name/iso3 fields against data/countries.json (iso3 keys) /
                      data/admin1.json (shapeID keys). Comparison mismatches are
                      reported as WARNINGS (exit 0 when warning-only); they are
                      never silently fixed.

Fail-closed (exit 1 in EVERY mode, including --validate-only): missing or
unparseable input file, null/empty/unparseable geometry, missing (absent or
null) required property on any feature, duplicate join key (iso3 for countries, shapeID for
admin1). Data-comparison mismatches (geo-not-in-data, data-not-in-geo,
name/iso3 mismatch) are WARNINGS, not errors, in --validate-only mode.

Output properties are projected to EXACTLY:
  countries: {iso3, name, island}
  admin1:    {shapeID, iso3, code, name, island}
Extra input properties are dropped (counted in the report). Note this means the
island flag must already be present on the input features (V1 stamped it AFTER
this step via tools/build_island_flags.py; V2 must stamp it BEFORE finalize or
the fail-closed required-property check will fire).

Stdlib + shapely only. No network. Python 3.12+.

Examples (dry-run writes nothing; --write needs explicit, distinct out paths):
  python3 tools/finalize_boundaries.py --countries-in boundaries/countries_promoted.geojson --admin1-in boundaries/admin1_merged.geojson --countries-out /tmp/out/countries.geojson --admin1-out /tmp/out/admin1.geojson --tolerance 0.01
  python3 tools/finalize_boundaries.py --countries-in boundaries/countries_promoted.geojson --countries-out /tmp/out/countries.geojson --tolerance 0.01 --write
  python3 tools/finalize_boundaries.py --validate-only
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_DROP = ("ATA", "TKL")

LAYERS = {
    "countries": {
        "key": "iso3",
        "drop_property": "iso3",
        "required": ("iso3", "name", "island"),
        "default_in": ROOT / "boundaries" / "countries.geojson",
        "default_data": ROOT / "data" / "countries.json",
        "compare": ("name",),
    },
    "admin1": {
        "key": "shapeID",
        "drop_property": "iso3",
        "required": ("shapeID", "iso3", "code", "name", "island"),
        "default_in": ROOT / "boundaries" / "admin1.geojson",
        "default_data": ROOT / "data" / "admin1.json",
        "compare": ("name", "iso3"),
    },
}


def parse_drop(occurrences):
    """Repeatable/comma-separated --drop values; explicit values REPLACE the default."""
    if not occurrences:
        return set(DEFAULT_DROP)
    out = set()
    for occ in occurrences:
        for part in occ.split(","):
            part = part.strip().upper()
            if part:
                out.add(part)
    return out


def _load_json(path, what, errors):
    if not path.is_file():
        errors.append(f"missing {what} file: {path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        errors.append(f"unparseable {what} file {path}: {e}")
        return None


def _check_features(layer, spec, features, errors):
    """Fail-closed hard checks on EVERY input feature. Returns the join keys."""
    keys = []
    for i, f in enumerate(features):
        where = f"{layer}[{i}]"
        if not isinstance(f, dict) or f.get("type") != "Feature":
            errors.append(f"{where}: not a GeoJSON Feature")
            keys.append(None)
            continue
        props = f.get("properties")
        if not isinstance(props, dict):
            errors.append(f"{where}: missing properties object")
            props = {}
        for p in spec["required"]:
            if p not in props or props[p] is None:
                errors.append(f"{where}: missing required property {p!r}")
        geom = f.get("geometry")
        if geom is None:
            errors.append(f"{where}: null geometry")
        else:
            try:
                g = shape(geom)
            except Exception as e:  # shapely raises on malformed coordinates
                errors.append(f"{where}: unparseable geometry: {e}")
            else:
                if g.is_empty:
                    errors.append(f"{where}: empty geometry")
        keys.append(props.get(spec["key"]))
    counts = Counter(k for k in keys if k is not None)
    for k, n in sorted(counts.items(), key=lambda kv: str(kv[0])):
        if n > 1:
            errors.append(f"{layer}: duplicate join key {k!r} ({n} features)")
    return keys


def _finalize_layer(layer, spec, in_path, out_path, drop_set, tolerance, write,
                    errors, lsum):
    lerrors = []
    gj = _load_json(in_path, f"{layer} input", lerrors)
    if gj is None:
        errors.extend(lerrors)
        return
    if gj.get("type") != "FeatureCollection" or not isinstance(gj.get("features"), list):
        errors.extend(lerrors)
        errors.append(f"{layer}: input {in_path} is not a GeoJSON FeatureCollection")
        return
    features = gj["features"]
    _check_features(layer, spec, features, lerrors)
    if lerrors:
        errors.extend(lerrors)
        return  # fail closed before any output work

    kept, dropped = [], []
    extra_props = Counter()
    for i, f in enumerate(features):
        props = f["properties"]
        drop_val = props.get(spec["drop_property"])
        if drop_val in drop_set:
            dropped.append({
                "index": i,
                "key": props.get(spec["key"]),
                spec["drop_property"]: drop_val,
                "reason": (f"{spec['drop_property']}={drop_val} in drop list "
                           f"{sorted(drop_set)} (deliberate V2 decision; V1 dropped "
                           f"ATA+TKL in the unrecorded finalize step)"),
            })
            continue
        for p in props:
            if p not in spec["required"]:
                extra_props[p] += 1
        kept.append(f)

    out_features = []
    for f in kept:
        props = {p: f["properties"][p] for p in spec["required"]}
        geom = f["geometry"]
        if tolerance > 0:
            g = shape(geom).simplify(tolerance, preserve_topology=True)
            if g.is_empty:
                lerrors.append(
                    f"{layer}: simplify(tolerance={tolerance}) collapsed feature "
                    f"key={props[spec['key']]!r} to an empty geometry")
                continue
            geom = mapping(g)
        out_features.append({"type": "Feature", "geometry": geom, "properties": props})
    if lerrors:
        errors.extend(lerrors)
        return

    payload = json.dumps({"type": "FeatureCollection", "features": out_features},
                         ensure_ascii=False)
    lsum.update({
        "input": str(in_path),
        "output": str(out_path) if write else None,
        "features_in": len(features),
        "features_out": len(out_features),
        "dropped": dropped,
        "extra_properties_dropped": dict(sorted(extra_props.items())),
        "bytes_in": in_path.stat().st_size,
    })
    if write:
        if out_path.resolve() == in_path.resolve():
            errors.append(f"{layer}: refusing to overwrite input in place: {out_path} "
                          f"(pass a distinct --{layer}-out)")
            return
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
        lsum["bytes_out"] = out_path.stat().st_size
    else:
        lsum["bytes_out_projected"] = len(payload.encode("utf-8"))


def _validate_layer(layer, spec, in_path, data_path, errors, warnings, lsum):
    lerrors = []
    gj = _load_json(in_path, f"{layer} input", lerrors)
    data = _load_json(data_path, f"{layer} data", lerrors)
    if gj is None or data is None:
        errors.extend(lerrors)
        return
    if gj.get("type") != "FeatureCollection" or not isinstance(gj.get("features"), list):
        errors.extend(lerrors)
        errors.append(f"{layer}: input {in_path} is not a GeoJSON FeatureCollection")
        return
    if not isinstance(data, dict):
        errors.extend(lerrors)
        errors.append(f"{layer}: data file {data_path} is not a JSON object keyed by "
                      f"{spec['key']}")
        return
    features = gj["features"]
    keys = _check_features(layer, spec, features, lerrors)

    geo_keys = [k for k in keys if k is not None]
    geo_set = set(geo_keys)
    data_set = set(data.keys())
    geo_not_in_data = sorted(geo_set - data_set, key=str)
    data_not_in_geo = sorted(data_set - geo_set, key=str)
    dupes = sorted((k for k, n in Counter(geo_keys).items() if n > 1), key=str)
    extra_props = Counter()
    for f in features:
        props = f.get("properties") or {}
        for p in props:
            if p not in spec["required"]:
                extra_props[p] += 1

    for k in geo_not_in_data:
        warnings.append({
            "layer": layer, "type": "geo-not-in-data", "key": k,
            "detail": f"geo feature {k!r} has no record in {data_path}",
        })
    for k in data_not_in_geo:
        warnings.append({
            "layer": layer, "type": "data-not-in-geo", "key": k,
            "detail": f"data record {k!r} has no geo feature in {in_path}",
        })
    for k in dupes:
        warnings.append({
            "layer": layer, "type": "duplicate-key", "key": k,
            "detail": f"duplicate join key {k!r} in {in_path} (also a hard error)",
        })
    field_mismatches = 0
    for f in features:
        props = f.get("properties") or {}
        k = props.get(spec["key"])
        if k not in data:
            continue
        rec = data[k]
        if not isinstance(rec, dict):
            continue
        for field in spec["compare"]:
            gv, dv = props.get(field), rec.get(field)
            if gv != dv:
                field_mismatches += 1
                warnings.append({
                    "layer": layer, "type": f"{field}-mismatch", "key": k,
                    "geo": gv, "data": dv,
                    "detail": (f"{layer} {k!r}: geo {field}={gv!r} but data "
                               f"{field}={dv!r} in {data_path}"),
                })

    lsum["validation"] = {
        "input": str(in_path),
        "data": str(data_path),
        "geo_features": len(features),
        "data_records": len(data),
        "geo_not_in_data": len(geo_not_in_data),
        "data_not_in_geo": len(data_not_in_geo),
        "duplicate_keys": len(dupes),
        "field_mismatches": field_mismatches,
        "geo_not_in_data_keys": geo_not_in_data,
        "data_not_in_geo_keys": data_not_in_geo,
        "duplicate_key_list": dupes,
        "extra_properties_present": dict(sorted(extra_props.items())),
    }
    errors.extend(lerrors)


def build_parser():
    ap = argparse.ArgumentParser(
        description="Finalize boundary layers: simplify + property projection + deliberate drop-list.",
        epilog=("Fail-closed in every mode: missing input file, null/empty geometry, "
                "missing/null required property, duplicate join key -> exit 1. "
                "--validate-only data-comparison mismatches are WARNINGS (exit 0 "
                "when warning-only) and are never silently fixed. Stdlib + shapely "
                "only; no network."),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--countries-in", type=Path, default=None,
                    help="input countries GeoJSON (e.g. the promoted/merged intermediate)")
    ap.add_argument("--admin1-in", type=Path, default=None,
                    help="input admin1 GeoJSON (e.g. the merged intermediate)")
    ap.add_argument("--countries-out", type=Path, default=None,
                    help="output countries GeoJSON (required with --write; distinct from input)")
    ap.add_argument("--admin1-out", type=Path, default=None,
                    help="output admin1 GeoJSON (required with --write; distinct from input)")
    ap.add_argument("--drop", action="append", default=None, metavar="ISO3",
                    help=("ISO3 codes to drop, repeatable and/or comma-separated; matched on "
                          "iso3 (countries) and on the iso3 property (admin1). Default: "
                          "ATA,TKL - V1 dropped Antarctica and Tokelau in the finalize step "
                          "that no committed tool implements (reports/06-seams.md Seam 1) and "
                          "the rationale is unrecoverable, so V2 decides deliberately via this "
                          "flag. Any explicit --drop REPLACES the default; pass --drop '' to "
                          "drop nothing."))
    ap.add_argument("--tolerance", type=float, default=0.0,
                    help=("shapely simplify tolerance in degrees, applied per feature with "
                          "preserve_topology=True; 0 (default) = passthrough, coordinates "
                          "preserved exactly"))
    ap.add_argument("--write", action="store_true",
                    help="actually write --countries-out/--admin1-out; without this flag the "
                         "run is a dry-run report only and writes nothing")
    ap.add_argument("--validate-only", action="store_true",
                    help="no writes, no processing: hard-check inputs and compare join keys + "
                         "name/iso3 against data files, printing mismatches as WARNINGS. With "
                         "no --*-in flags, validates boundaries/countries.geojson and "
                         "boundaries/admin1.geojson against data/countries.json and "
                         "data/admin1.json")
    ap.add_argument("--countries-data", type=Path, default=None,
                    help="countries data JSON keyed by iso3 (default: data/countries.json)")
    ap.add_argument("--admin1-data", type=Path, default=None,
                    help="admin1 data JSON keyed by shapeID (default: data/admin1.json)")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.write and args.validate_only:
        ap.error("--write and --validate-only are mutually exclusive")
    if args.tolerance < 0:
        ap.error("--tolerance must be >= 0")
    drop_set = parse_drop(args.drop)

    selected = []
    if args.countries_in is not None:
        selected.append(("countries", args.countries_in))
    if args.admin1_in is not None:
        selected.append(("admin1", args.admin1_in))
    if args.validate_only and not selected:
        selected = [(name, spec["default_in"]) for name, spec in LAYERS.items()]
    if not selected:
        ap.error("no input layers: pass --countries-in and/or --admin1-in "
                 "(or run --validate-only with no inputs to check boundaries/*.geojson)")

    out_paths = {"countries": args.countries_out, "admin1": args.admin1_out}
    data_paths = {"countries": args.countries_data, "admin1": args.admin1_data}
    if args.write:
        for name, _ in selected:
            if out_paths[name] is None:
                ap.error(f"--write requires an explicit --{name}-out "
                         f"(refusing to guess an output path)")

    mode = "validate-only" if args.validate_only else ("write" if args.write else "dry-run")
    summary = {
        "tool": "tools/finalize_boundaries.py",
        "mode": mode,
        "tolerance": None if args.validate_only else args.tolerance,
        "drop": None if args.validate_only else sorted(drop_set),
        "layers": {},
        "warnings": [],
        "errors": [],
        "status": "ok",
    }
    if args.validate_only:
        summary["note"] = ("validate-only: no processing; drop list and tolerance not "
                           "applied; inputs compared as-is against the data files")
    errors = []
    warnings = []

    for name, in_path in selected:
        spec = LAYERS[name]
        lsum = {}
        summary["layers"][name] = lsum
        if args.validate_only:
            _validate_layer(name, spec, in_path,
                            data_paths[name] or spec["default_data"],
                            errors, warnings, lsum)
        else:
            _finalize_layer(name, spec, in_path, out_paths[name], drop_set,
                            args.tolerance, args.write, errors, lsum)

    summary["warnings"] = warnings
    summary["errors"] = errors
    summary["status"] = "failed" if errors else "ok"

    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    for w in warnings:
        print(f"WARNING: [{w['layer']}] {w['type']}: {w['detail']}", file=sys.stderr)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
