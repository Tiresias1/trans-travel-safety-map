#!/usr/bin/env python3
"""Tests for research_wave_v2.py — offline, synthetic samples built in-test.

No dependency on /tmp frame paths: every sample is constructed inline.
The 60/40/30 test builds a synthetic frame with exactly those counts to
match the frozen frame's shape; all other tests use small frames.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOL = HERE / "research_wave_v2.py"
sys.path.insert(0, str(HERE))
import research_wave_v2 as RW          # noqa: E402

SEED = 20261230


def country_item(i, tertile=2):
    iso = f"C{i:03d}"
    return {"iso3": iso, "name": f"Country {i}", "band": "Elevated Risk",
            "score": 0.5, "sources_count": 10, "source_tertile": tertile,
            "stratum": f"country|band=Elevated Risk|srcTertile=T{tertile}",
            "deterministic_include": []}


def dossier_item(i):
    return {"id": f"D{i:03d}", "iso3": f"P{i % 7:03d}",
            "name": f"Division {i}", "band": "Reduced Risk", "score": 0.6,
            "sources_count": 4, "source_tertile": 2,
            "stratum": f"adm1-dossier|parent=P{i % 7:03d}|band=Reduced Risk",
            "parent_research_backed": True}


def inherited_item(i):
    return {"id": f"I{i:03d}", "iso3": f"P{i % 5:03d}",
            "name": f"Inherited {i}", "band": "High Risk", "score": 0.3,
            "stratum": f"adm1-inherited|parent=P{i % 5:03d}|band=High Risk",
            "parent_band": None, "parent_score": None,
            "deterministic_include": []}


def make_sample(tmp_path, n_countries=3, n_dossier=2, n_inherited=2,
                seed=SEED, mutate=None):
    doc = {"seed": seed,
           "selections": {
               "countries": [country_item(i) for i in range(n_countries)],
               "adm1_dossier": [dossier_item(i) for i in range(n_dossier)],
               "adm1_inherited": [inherited_item(i)
                                  for i in range(n_inherited)]},
           "link_frame_counts": {"sampled_countries": n_countries}}
    if mutate is not None:
        mutate(doc)
    path = Path(tmp_path) / "sample.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def run_cli(sample, out, seed=None):
    cmd = [sys.executable, str(TOOL), "--sample", str(sample),
           "--out", str(out)]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    return subprocess.run(cmd, capture_output=True, text=True)


def read_out(out):
    raw = Path(out).read_bytes()
    return raw, json.loads(raw)

# --------------------------------------------------------------------------- #
# 1. counts match the sample (60/40/30 frame shape)
# --------------------------------------------------------------------------- #

def test_counts_match_sample_60_40_30(tmp_path):
    sample = make_sample(tmp_path, n_countries=60, n_dossier=40,
                         n_inherited=30)
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode == 0, res.stderr
    raw, doc = read_out(out)
    assert doc["tool"] == "research_wave_v2.py"
    assert doc["counts"] == {"countries": 60, "adm1_dossier": 40,
                             "adm1_inherited": 30, "tasks": 130}
    assert len(doc["tasks"]) == 130
    assert doc["_count_marker"] == 130
    # _count_marker is the last top-level field in the file text
    assert list(doc.keys())[-1] == "_count_marker"
    assert raw.rindex(b'"_count_marker"') > raw.rindex(b'"tasks"')


# --------------------------------------------------------------------------- #
# 2. deterministic order: kind blocks in fixed order, frame order preserved
# --------------------------------------------------------------------------- #

def test_order_stable_and_deterministic(tmp_path):
    sample = make_sample(tmp_path, n_countries=4, n_dossier=3, n_inherited=2)
    out1, out2 = tmp_path / "m1.json", tmp_path / "m2.json"
    assert run_cli(sample, out1).returncode == 0
    assert run_cli(sample, out2).returncode == 0
    raw1, doc1 = read_out(out1)
    raw2, _ = read_out(out2)
    assert raw1 == raw2, "same sample must produce byte-identical manifests"
    kinds = [t["kind"] for t in doc1["tasks"]]
    assert kinds == (["country"] * 4 + ["adm1-dossier"] * 3
                     + ["adm1-inherited"] * 2)
    # within each kind block the frame's own list order is preserved
    assert [t["rec_id"] for t in doc1["tasks"][:4]] == \
        [f"C{i:03d}" for i in range(4)]
    assert [t["rec_id"] for t in doc1["tasks"][4:7]] == \
        [f"D{i:03d}" for i in range(3)]
    assert [t["rec_id"] for t in doc1["tasks"][7:]] == \
        [f"I{i:03d}" for i in range(2)]


# --------------------------------------------------------------------------- #
# 3. firewall flag on every task; no V1 name/score copied into tasks
# --------------------------------------------------------------------------- #

def test_firewall_flag_on_every_task_and_no_v1_facts(tmp_path):
    sample = make_sample(tmp_path, n_countries=3, n_dossier=2, n_inherited=2)
    out = tmp_path / "manifest.json"
    assert run_cli(sample, out).returncode == 0
    _, doc = read_out(out)
    assert doc["tasks"], "expected tasks"
    for t in doc["tasks"]:
        assert t["requirements"]["firewall_no_v1_facts"] is True
        assert t["output_contract"]["firewall_no_v1_facts"] is True
        blob = json.dumps(t)
        assert "Country 0" not in blob and "Division 0" not in blob \
            and "Inherited 0" not in blob, "V1 names must not enter tasks"
        assert "score" not in t and "name" not in t
        assert set(t) == {"task_id", "kind", "rec_id", "iso3", "band",
                          "stratum", "requirements", "output_contract"}


# --------------------------------------------------------------------------- #
# 4. fail closed on truncated / malformed samples; nothing written
# --------------------------------------------------------------------------- #

def test_truncated_json_fails_closed(tmp_path):
    sample = make_sample(tmp_path)
    sample.write_text(sample.read_text(encoding="utf-8")[:200],
                     encoding="utf-8")
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode != 0
    assert not out.exists(), "failed run must write nothing"


def test_missing_selections_fails_closed(tmp_path):
    sample = make_sample(tmp_path, mutate=lambda d: d.pop("selections"))
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode != 0
    assert not out.exists()
    assert "selections" in res.stderr


def test_missing_item_key_fails_closed(tmp_path):
    def mutate(d):
        del d["selections"]["countries"][0]["source_tertile"]
    sample = make_sample(tmp_path, mutate=mutate)
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode != 0
    assert not out.exists()
    assert "source_tertile" in res.stderr


def test_missing_list_fails_closed(tmp_path):
    def mutate(d):
        del d["selections"]["adm1_inherited"]
    sample = make_sample(tmp_path, mutate=mutate)
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode != 0
    assert not out.exists()


def test_duplicate_task_id_fails_closed(tmp_path):
    def mutate(d):
        d["selections"]["countries"][1]["iso3"] = \
            d["selections"]["countries"][0]["iso3"]
    sample = make_sample(tmp_path, mutate=mutate)
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode != 0
    assert not out.exists()
    assert "duplicate task_id" in res.stderr


# --------------------------------------------------------------------------- #
# 5. min_sources: country 8, thin-tertile waiver 6, adm1 6
# --------------------------------------------------------------------------- #

def test_min_sources_and_thin_data_waiver(tmp_path):
    def mutate(d):
        d["selections"]["countries"][0]["source_tertile"] = 1   # thin
        d["selections"]["countries"][1]["source_tertile"] = 2
        d["selections"]["countries"][2]["source_tertile"] = 3
    sample = make_sample(tmp_path, n_countries=3, n_dossier=1, n_inherited=1,
                         mutate=mutate)
    out = tmp_path / "manifest.json"
    assert run_cli(sample, out).returncode == 0
    _, doc = read_out(out)
    tasks = {t["task_id"]: t for t in doc["tasks"]}
    thin = tasks["country:C000"]
    assert thin["requirements"]["min_operative_sources"] == 6
    assert thin["requirements"]["thin_data_waiver"] is True
    assert thin["output_contract"]["min_sources"] == 6
    for cid in ("country:C001", "country:C002"):
        assert tasks[cid]["requirements"]["min_operative_sources"] == 8
        assert tasks[cid]["requirements"]["thin_data_waiver"] is False
        assert tasks[cid]["output_contract"]["min_sources"] == 8
    for tid in ("adm1-dossier:D000", "adm1-inherited:I000"):
        assert tasks[tid]["requirements"]["min_operative_sources"] == 6
        assert tasks[tid]["requirements"]["thin_data_waiver"] is False
        assert tasks[tid]["output_contract"]["min_sources"] == 6


# --------------------------------------------------------------------------- #
# 6. task shape: kinds, rec_id, iso3 (parent for adm1), Addendum B flags
# --------------------------------------------------------------------------- #

def test_task_shape_and_addendum_b_flags(tmp_path):
    sample = make_sample(tmp_path, n_countries=1, n_dossier=1, n_inherited=1)
    out = tmp_path / "manifest.json"
    assert run_cli(sample, out).returncode == 0
    _, doc = read_out(out)
    c, d, i = doc["tasks"]
    assert (c["kind"], c["rec_id"], c["iso3"], c["task_id"]) == \
        ("country", "C000", "C000", "country:C000")
    assert (d["kind"], d["rec_id"], d["task_id"]) == \
        ("adm1-dossier", "D000", "adm1-dossier:D000")
    assert d["iso3"] == "P000", "adm1 iso3 is the PARENT country code"
    assert (i["kind"], i["rec_id"], i["task_id"]) == \
        ("adm1-inherited", "I000", "adm1-inherited:I000")
    assert i["iso3"] == "P000"
    for t in doc["tasks"]:
        req = t["requirements"]
        assert req["entry_border_checklist_required"] is True
        assert req["absence_claims_need_search_log"] is True
        assert req["contradiction_materiality_filter"] is True
        assert req["source_type_diversity"]["secondary_compilations_alone_insufficient"] is True
        oc = t["output_contract"]
        assert oc["sources_all_dict_url_summary"] is True
        assert oc["blindSourceSummaries_parallel"] is True
        assert oc["entry_border_checklist_required"] is True
        assert oc["absence_claims_need_search_log"] is True
        assert oc["contradiction_materiality_filter"] is True
        assert "blindSummary" in oc["required_fields"]
        assert "sources" in oc["required_fields"]
        assert "blindSourceSummaries" in oc["required_fields"]


# --------------------------------------------------------------------------- #
# 7. seed: default from the sample frame; --seed override recorded
# --------------------------------------------------------------------------- #

def test_seed_default_and_override(tmp_path):
    sample = make_sample(tmp_path, seed=SEED)
    out1 = tmp_path / "m1.json"
    assert run_cli(sample, out1).returncode == 0
    _, doc1 = read_out(out1)
    assert doc1["seed"] == SEED
    out2 = tmp_path / "m2.json"
    assert run_cli(sample, out2, seed=777).returncode == 0
    _, doc2 = read_out(out2)
    assert doc2["seed"] == 777
    # sample_sha256 recorded and stable
    assert doc1["sample_sha256"] == doc2["sample_sha256"]
    assert len(doc1["sample_sha256"]) == 64


# --------------------------------------------------------------------------- #
# 8. manifest generator only: no network capability in the module
# --------------------------------------------------------------------------- #

def test_no_network_capability(tmp_path):
    src = TOOL.read_text(encoding="utf-8")
    for forbidden in ("urllib", "socket", "http.client", "requests",
                      "fetch(", "urlopen"):
        assert forbidden not in src, f"manifest generator must not fetch: {forbidden}"


# --------------------------------------------------------------------------- #
# 9. in-process main() agrees with the CLI; fail-closed writes nothing
# --------------------------------------------------------------------------- #

def test_in_process_main_and_fail_closed(tmp_path, capsys):
    sample = make_sample(tmp_path, n_countries=2, n_dossier=1, n_inherited=1)
    out = tmp_path / "manifest.json"
    rc = RW.main(["--sample", str(sample), "--out", str(out)])
    assert rc == 0
    _, doc = read_out(out)
    assert doc["counts"]["tasks"] == 4
    # fail-closed path: corrupt the sample, nothing is written
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    out2 = tmp_path / "manifest2.json"
    rc = RW.main(["--sample", str(bad), "--out", str(out2)])
    assert rc == 1
    assert not out2.exists()
    assert "FAIL CLOSED" in capsys.readouterr().err

# --------------------------------------------------------------------------- #
# 10. real-frame shape: deterministic_include may be null (non-include)
# --------------------------------------------------------------------------- #

def test_null_deterministic_include_accepted(tmp_path):
    def mutate(d):
        d["selections"]["countries"][0]["deterministic_include"] = None
        d["selections"]["countries"][1]["deterministic_include"] = \
            ["frozen-anchor"]
        d["selections"]["adm1_inherited"][0]["deterministic_include"] = None
    sample = make_sample(tmp_path, n_countries=2, n_dossier=1, n_inherited=1,
                        mutate=mutate)
    out = tmp_path / "manifest.json"
    res = run_cli(sample, out)
    assert res.returncode == 0, res.stderr
    _, doc = read_out(out)
    assert doc["counts"]["tasks"] == 4
