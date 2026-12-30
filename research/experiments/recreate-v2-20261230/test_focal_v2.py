#!/usr/bin/env python3
"""Tests for focal_v2.py — synthetic 8-country / 12-ADM1 fixture built in-test.

Fixture layout (dict-of-dicts, the data/*.json shape). All seed scores are
exact binary fractions (denominators are powers of two) so score
differences and ties are exact in floating point:
  countries AAA..HHH with seed scores 0.125, 0.25, ..., 1.0 (step 0.125)
  ADM1 (sid -> iso3, score, estimated):
    AAA-1/2/3 dossier (0.1875/0.25/0.3125), AAA-9 estimated (0.4375)
    BBB-1/2/3 dossier (0.3125/0.375/0.4375), BBB-9 estimated (0.5)
    CCC-1/2/3/4 dossier (0.40625/0.4375/0.46875/0.5)
  => 8 countries, 10 dossier ADM1, 2 estimated ADM1; every dossier ADM1 has
     at least 2 non-estimated siblings, so every dossier focal gets exactly
     parent + 2 siblings = 3 partners.
Output unit (orchestrator Option-B ruling): one element per
(focal, partner, repeat) triple. Expected elements (repeats=2):
  8*3*2 + 10*3*2 + 2*1*2 = 112  (48 country + 60 admin1 + 4 parent-anchor).
All tests invoke the real CLI via subprocess (honest exit codes + file
effects), never by weakening a gate.
"""
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOL = HERE / "focal_v2.py"
RUN_DATE = "20261230"
SEED = 20261230

COUNTRY_SCORES = {"AAA": 0.125, "BBB": 0.25, "CCC": 0.375, "DDD": 0.5,
                  "EEE": 0.625, "FFF": 0.75, "GGG": 0.875, "HHH": 1.0}
ADM1 = {
    "AAA-1": ("AAA", 0.1875, False), "AAA-2": ("AAA", 0.25, False),
    "AAA-3": ("AAA", 0.3125, False), "AAA-9": ("AAA", 0.4375, True),
    "BBB-1": ("BBB", 0.3125, False), "BBB-2": ("BBB", 0.375, False),
    "BBB-3": ("BBB", 0.4375, False), "BBB-9": ("BBB", 0.5, True),
    "CCC-1": ("CCC", 0.40625, False), "CCC-2": ("CCC", 0.4375, False),
    "CCC-3": ("CCC", 0.46875, False), "CCC-4": ("CCC", 0.5, False),
}
EXPECTED_COUNTS = {"countries": 8, "adm1_dossier": 10, "adm1_estimated": 2,
                   "pairings": 112}


def country_rec(iso, score):
    return {"name": f"Country {iso}", "iterativeScore": score, "score": score,
            "blindSummary": f"blind summary {iso}",
            "sources": [{"url": f"https://example.org/{iso}",
                         "summary": f"source summary {iso}"}],
            "blindSourceSummaries": [f"blind source summary {iso}"]}


def adm1_rec(sid, iso, score, estimated):
    return {"name": f"Region {sid}", "iso3": iso, "iterativeScore": score,
            "score": score, "estimated": estimated,
            "blindSummary": f"blind summary {sid}",
            "sources": [{"url": f"https://example.org/{sid}",
                         "summary": f"source summary {sid}"}],
            "blindSourceSummaries": [f"blind source summary {sid}"]}


def default_countries():
    return {k: country_rec(k, v) for k, v in COUNTRY_SCORES.items()}


def default_admin1():
    return {k: adm1_rec(k, *v) for k, v in ADM1.items()}


def write_fixture(dirpath, countries=None, admin1=None, countries_shape="dict"):
    """Build the fixture files in-test; returns (countries_path, admin1_path)."""
    dirpath = Path(dirpath)
    dirpath.mkdir(parents=True, exist_ok=True)
    countries = default_countries() if countries is None else countries
    admin1 = default_admin1() if admin1 is None else admin1
    cpath = dirpath / "countries.json"
    apath = dirpath / "admin1.json"
    if countries_shape == "dict":
        cpath.write_text(json.dumps(countries), encoding="utf-8")
    elif countries_shape == "list":
        cpath.write_text(json.dumps(
            [dict(rec, id=k) for k, rec in countries.items()]),
            encoding="utf-8")
    else:
        raise ValueError(countries_shape)
    apath.write_text(json.dumps(admin1), encoding="utf-8")
    return cpath, apath


def run_cli(cpath, apath, out, run_date=RUN_DATE, seed=SEED, repeats=2):
    cmd = [sys.executable, str(TOOL), "--countries", str(cpath),
           "--admin1", str(apath), "--run-date", str(run_date),
           "--out", str(out)]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    if repeats is not None:
        cmd += ["--repeats", str(repeats)]
    return subprocess.run(cmd, capture_output=True, text=True)


def read_out(out):
    raw = Path(out).read_bytes()
    return raw, json.loads(raw)


def focal_elements(doc, fid):
    return [p for p in doc["pairings"] if p["focal_id"] == fid]


def partner_set(doc, fid):
    return {p["partner_id"] for p in focal_elements(doc, fid)}


def expect_reject(tmp_path, mutate, needle):
    """Mutate the fixture, run the CLI, assert fail-closed + no output."""
    countries = default_countries()
    admin1 = default_admin1()
    mutate(countries, admin1)
    cpath, apath = write_fixture(tmp_path, countries, admin1)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode != 0, "expected nonzero exit"
    assert needle in res.stderr, f"expected {needle!r} in stderr: {res.stderr}"
    assert not out.exists(), "failed run must write nothing"
    return res


def test_counts_marker_and_inputs(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    raw, doc = read_out(out)
    assert doc["tool"] == "focal_v2.py"
    assert doc["run_date"] == RUN_DATE
    assert doc["seed"] == SEED and doc["repeats"] == 2
    assert doc["counts"] == EXPECTED_COUNTS
    assert len(doc["pairings"]) == 112
    assert doc["_count_marker"] == 112 == doc["counts"]["pairings"]
    # marker is the last top-level field, in parse order and in raw text
    assert list(doc.keys())[-1] == "_count_marker"
    text = raw.decode("utf-8")
    assert text.rindex('"_count_marker"') > text.rindex('"pairings"')
    # inputs hashes are sha256 of the CLI-supplied files, keyed by basename
    assert doc["inputs"] == {
        "countries.json": hashlib.sha256(cpath.read_bytes()).hexdigest(),
        "admin1.json": hashlib.sha256(apath.read_bytes()).hexdigest(),
    }
    # element counts per kind: 8*3*2 country, 10*3*2 admin1, 2*1*2 anchor
    kinds = Counter(p["kind"] for p in doc["pairings"])
    assert kinds == {"country": 48, "admin1": 60, "admin1-parent-anchor": 4}
    # one element per (focal, partner, repeat) triple; triples are unique
    triples = {(p["focal_id"], p["partner_id"], p["repeat"])
               for p in doc["pairings"]}
    assert len(triples) == 112
    # per-focal element counts: 6 for country/dossier focals, 2 for estimated
    per_focal = Counter(p["focal_id"] for p in doc["pairings"])
    assert len(per_focal) == 20
    assert per_focal["AAA"] == 6 and per_focal["CCC-2"] == 6
    assert per_focal["AAA-9"] == 2 and per_focal["BBB-9"] == 2
    assert sum(1 for v in per_focal.values() if v == 6) == 18


def test_country_nearest_partners(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    # AAA (0.125): nearest are BBB (.125), CCC (.25), DDD (.375)
    assert partner_set(doc, "AAA") == {"BBB", "CCC", "DDD"}
    # HHH (1.0): nearest are GGG (.125), FFF (.25), EEE (.375)
    assert partner_set(doc, "HHH") == {"GGG", "FFF", "EEE"}
    # DDD (0.5): exact ties at .125 (CCC, EEE) and .25 (BBB, FFF), broken
    # by iso3 ascending
    assert partner_set(doc, "DDD") == {"CCC", "EEE", "BBB"}
    # each partner appears exactly repeats times per focal
    for fid in COUNTRY_SCORES:
        counts = Counter(p["partner_id"] for p in focal_elements(doc, fid))
        assert set(counts.values()) == {2}, fid


def test_admin1_partners_parent_plus_nearest_siblings(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    # CCC-2 (0.4375): siblings CCC-1 (.03125), CCC-3 (.03125), CCC-4 (.0625);
    # the exact .03125 tie is broken by focal_id asc -> CCC-1, CCC-3; plus
    # parent CCC
    assert partner_set(doc, "CCC-2") == {"CCC", "CCC-1", "CCC-3"}
    # AAA-1 (0.1875): estimated AAA-9 is excluded from the sibling pool
    assert partner_set(doc, "AAA-1") == {"AAA", "AAA-2", "AAA-3"}
    # no estimated record ever appears as a dossier focal's partner
    for p in doc["pairings"]:
        if p["kind"] == "admin1":
            assert p["partner_id"] not in ("AAA-9", "BBB-9")


def test_no_self_pair_and_parent_always_present(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    for p in doc["pairings"]:
        assert p["partner_id"] != p["focal_id"], p
        assert isinstance(p["a_is_focal"], bool), p
        if p["kind"] in ("admin1", "admin1-parent-anchor"):
            assert p["focal_iso3"] == ADM1[p["focal_id"]][0]
            assert p["focal_iso3"] in partner_set(doc, p["focal_id"]), p
        else:
            assert p["kind"] == "country"
            assert "focal_iso3" not in p


def test_estimated_parent_anchor_shape(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    pa = [p for p in doc["pairings"] if p["kind"] == "admin1-parent-anchor"]
    assert len(pa) == 4  # 2 estimated focals x 1 partner x 2 repeats
    assert {p["focal_id"] for p in pa} == {"AAA-9", "BBB-9"}
    for p in pa:
        assert p["pairing_kind"] == "parent-anchor"
        assert p["estimated"] is True
        assert p["partner_id"] == p["focal_iso3"]  # parent only
        assert p["repeat"] in (1, 2)
    for p in doc["pairings"]:
        if p["kind"] != "admin1-parent-anchor":
            assert p["estimated"] is False


def test_emission_order_and_pre_sort(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    pairs = doc["pairings"]
    # blocks are contiguous and ordered country -> admin1 -> parent-anchor
    rank = {"country": 0, "admin1": 1, "admin1-parent-anchor": 2}
    kinds_in_order = [rank[p["kind"]] for p in pairs]
    assert kinds_in_order == sorted(kinds_in_order)
    # country block: focals ascending iso3, 6 elements each
    country_block = [p for p in pairs if p["kind"] == "country"]
    assert [p["focal_id"] for p in country_block] == sorted(
        fid for fid in COUNTRY_SCORES for _ in range(6))
    # within a focal: repeat outer (1..R), partners in pre-sort order (inner)
    # AAA (0.125): pre-sort partner order is BBB, CCC, DDD (nearest first)
    aaa = [(p["partner_id"], p["repeat"]) for p in focal_elements(doc, "AAA")]
    assert aaa == [("BBB", 1), ("CCC", 1), ("DDD", 1),
                   ("BBB", 2), ("CCC", 2), ("DDD", 2)]
    # DDD (0.5): pre-sort CCC, EEE (exact .125 tie, iso3 asc), then BBB
    ddd = [(p["partner_id"], p["repeat"]) for p in focal_elements(doc, "DDD")]
    assert ddd == [("CCC", 1), ("EEE", 1), ("BBB", 1),
                   ("CCC", 2), ("EEE", 2), ("BBB", 2)]
    # admin1 dossier block: focals ascending focal_id, 6 elements each
    admin1_block = [p for p in pairs if p["kind"] == "admin1"]
    assert [p["focal_id"] for p in admin1_block] == sorted(
        fid for fid in ADM1 if not ADM1[fid][2] for _ in range(6))
    # CCC-2 pre-sort: [parent CCC] + siblings CCC-1, CCC-3 (exact .03125
    # tie, focal_id asc)
    ccc2 = [(p["partner_id"], p["repeat"]) for p in focal_elements(doc, "CCC-2")]
    assert ccc2 == [("CCC", 1), ("CCC-1", 1), ("CCC-3", 1),
                    ("CCC", 2), ("CCC-1", 2), ("CCC-3", 2)]
    # parent-anchor block last: focals ascending, repeat outer
    pa_block = [p for p in pairs if p["kind"] == "admin1-parent-anchor"]
    assert [(p["focal_id"], p["repeat"]) for p in pa_block] == [
        ("AAA-9", 1), ("AAA-9", 2), ("BBB-9", 1), ("BBB-9", 2)]


def test_determinism_same_seed_byte_identical(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out1, out2 = tmp_path / "o1.json", tmp_path / "o2.json"
    assert run_cli(cpath, apath, out1).returncode == 0
    assert run_cli(cpath, apath, out2).returncode == 0
    assert out1.read_bytes() == out2.read_bytes()


def test_different_seed_changes_only_slot_assignment(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out1, out2 = tmp_path / "o1.json", tmp_path / "o2.json"
    assert run_cli(cpath, apath, out1, seed=SEED).returncode == 0
    assert run_cli(cpath, apath, out2, seed=999).returncode == 0
    raw1, doc1 = read_out(out1)
    raw2, doc2 = read_out(out2)
    assert raw1 != raw2
    assert doc1["counts"] == doc2["counts"]
    e1, e2 = doc1["pairings"], doc2["pairings"]
    assert len(e1) == len(e2) == 112
    diffs = 0
    for a, b in zip(e1, e2):
        # partner sets, emission order, repeats, kinds all seed-independent
        assert a["focal_id"] == b["focal_id"]
        assert a["partner_id"] == b["partner_id"]
        assert a["repeat"] == b["repeat"]
        assert a["kind"] == b["kind"]
        if a["a_is_focal"] != b["a_is_focal"]:
            diffs += 1
        aa, bb = dict(a), dict(b)
        aa.pop("a_is_focal")
        bb.pop("a_is_focal")
        assert aa == bb
    assert diffs > 0  # the seed actually changes A/B slot assignments


@pytest.mark.parametrize("bad,needle", [
    (1.5, "out of [0,1]"),
    (-0.25, "out of [0,1]"),
    (float("nan"), "not finite"),
    (float("inf"), "not finite"),
])
def test_reject_out_of_range_or_nonfinite_seed(tmp_path, bad, needle):
    def mutate(c, a):
        c["AAA"]["iterativeScore"] = bad
    expect_reject(tmp_path, mutate, needle)


def test_reject_bool_score(tmp_path):
    def mutate(c, a):
        c["AAA"]["iterativeScore"] = True
    expect_reject(tmp_path, mutate, "not a bool")


def test_reject_missing_seed_score(tmp_path):
    def mutate(c, a):
        del c["AAA"]["iterativeScore"]
        del c["AAA"]["score"]
    expect_reject(tmp_path, mutate, "no seed score")


def test_reject_bare_string_source_addendum_a(tmp_path):
    def mutate(c, a):
        a["AAA-1"]["sources"] = ["https://example.org/bare-link"]
    expect_reject(tmp_path, mutate, "Addendum A")


def test_reject_nonparallel_blind_source_summaries(tmp_path):
    def mutate(c, a):
        c["AAA"]["blindSourceSummaries"] = []
    expect_reject(tmp_path, mutate, "parallel")


def test_reject_missing_parent(tmp_path):
    def mutate(c, a):
        a["AAA-1"]["iso3"] = "ZZZ"
    expect_reject(tmp_path, mutate, "no parent country record")


def test_reject_empty_blind_summary(tmp_path):
    def mutate(c, a):
        a["AAA-1"]["blindSummary"] = ""
    expect_reject(tmp_path, mutate, "blindSummary")


def test_reject_nonbool_estimated(tmp_path):
    def mutate(c, a):
        a["AAA-1"]["estimated"] = "yes"
    expect_reject(tmp_path, mutate, "estimated flag must be a bool")


@pytest.mark.parametrize("bad_date", ["2026-12-30", "20261340", "2026123",
                                      "20261230 ", "abc", ""])
def test_reject_bad_run_date(tmp_path, bad_date):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out, run_date=bad_date)
    assert res.returncode != 0
    assert "run-date" in res.stderr
    assert not out.exists()


def test_reject_repeats_zero(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out, repeats=0)
    assert res.returncode != 0
    assert not out.exists()


def test_missing_required_flag_fails(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = subprocess.run(
        [sys.executable, str(TOOL), "--countries", str(cpath),
         "--admin1", str(apath), "--out", str(out)],
        capture_output=True, text=True)
    assert res.returncode != 0  # argparse exits 2; nothing written
    assert not out.exists()


def test_failed_run_leaves_no_output_and_no_temp_files(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out, run_date="20261340")
    assert res.returncode != 0
    assert not out.exists()
    leftovers = {p.name for p in tmp_path.iterdir()}
    assert leftovers == {"countries.json", "admin1.json"}


def test_failed_run_does_not_clobber_existing_out(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    out.write_bytes(b"SENTINEL\n")
    res = run_cli(cpath, apath, out, run_date="20261340")
    assert res.returncode != 0
    assert out.read_bytes() == b"SENTINEL\n"


def test_validation_failure_does_not_clobber_existing_out(tmp_path):
    countries = default_countries()
    admin1 = default_admin1()
    admin1["AAA-1"]["sources"] = ["https://example.org/bare-link"]
    cpath, apath = write_fixture(tmp_path, countries, admin1)
    out = tmp_path / "out.json"
    out.write_bytes(b"SENTINEL\n")
    res = run_cli(cpath, apath, out)
    assert res.returncode != 0
    assert "Addendum A" in res.stderr
    assert out.read_bytes() == b"SENTINEL\n"


def test_successful_run_replaces_existing_out(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    out.write_bytes(b"SENTINEL\n")
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    assert doc["counts"] == EXPECTED_COUNTS


def test_list_shape_input_supported(tmp_path):
    cpath, apath = write_fixture(tmp_path, countries_shape="list")
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    assert doc["counts"] == EXPECTED_COUNTS


def test_seed_score_precedence_iterative_over_score(tmp_path):
    countries = default_countries()
    countries["AAA"]["iterativeScore"] = 0.15625
    countries["AAA"]["score"] = 0.99
    admin1 = default_admin1()
    del admin1["AAA-1"]["iterativeScore"]  # falls back to "score"
    cpath, apath = write_fixture(tmp_path, countries, admin1)
    out = tmp_path / "out.json"
    res = run_cli(cpath, apath, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    by_focal = {}
    for p in doc["pairings"]:
        by_focal.setdefault(p["focal_id"], p["seed_score_focal"])
    assert by_focal["AAA"] == 0.15625  # iterativeScore preferred over score
    assert by_focal["AAA-1"] == 0.1875  # score fallback when iterativeScore absent


def test_repeats_flag_and_defaults(tmp_path):
    cpath, apath = write_fixture(tmp_path)
    out = tmp_path / "out.json"
    # defaults: no --seed / --repeats flags passed
    res = run_cli(cpath, apath, out, seed=None, repeats=None)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    assert doc["seed"] == 20261230 and doc["repeats"] == 2
    assert doc["counts"]["pairings"] == 112
    # repeats=3
    out3 = tmp_path / "out3.json"
    res = run_cli(cpath, apath, out3, repeats=3)
    assert res.returncode == 0, res.stderr
    _, doc3 = read_out(out3)
    assert doc3["repeats"] == 3
    assert doc3["counts"]["pairings"] == 8 * 3 * 3 + 10 * 3 * 3 + 2 * 1 * 3
    assert doc3["counts"]["pairings"] == 168
    assert doc3["_count_marker"] == 168
