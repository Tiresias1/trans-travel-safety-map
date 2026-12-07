#!/usr/bin/env python3
"""Leak-repair lane for the ADM1 rerun (2026-12-04).

Discovers every ADM1 unit whose rendered dossier fails the blinded
prompt-leak gate (harness.find_identity_leaks + assert_user_text_clean),
plus every parent country dossier (rendered as the rerate parent-anchor
partner) that fails the same gate, and repairs the underlying blind
fields by model re-blinding (leak_repair_reblind.rewrite_field, mimo,
one attempt per segment, no retries) -- the leak_repair_20261130.py
pattern, generalised to ADM1 + parent scope. Numeric score-like values
failing assert_user_text_clean are removed by a minimal numeric rewrite
preserving every risk fact (NRU pattern).

A unit's rewrites apply only if the rendered dossier then passes both
gates; otherwise rolled back. Originals backed up to
analysis/leak_repair_adm1_backup_20261130.json BEFORE overwrite.
Scores never touched. Seam: per-field, per-record; parent blind fields
are repaired once even when many divisions share them. Sequential.
Credential read only by provider_models.
"""
from __future__ import annotations

import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import global_adm1_iterative as GA  # noqa: E402
import harness as H  # noqa: E402
import leak_repair_20261130 as LC  # noqa: E402  (rewrite_numbers reuse)
import leak_repair_reblind as LR  # noqa: E402
import provider_models as PM  # noqa: E402

RUN_DIR = HERE / "runs" / "leak-repair-adm1-20261130"
BACKUP_PATH = HERE / "analysis" / "leak_repair_adm1_backup_20261130.json"
REWRITES_PATH = RUN_DIR / "reblinds.jsonl"
RUN_ID = "leak-repair-adm1-20261130"
BLIND_FIELDS = ["blindSummary", "blindTangential", "blindLocalsOnly",
                "blindOutOfScope", "blindSourceSummaries"]


def _atomic_json(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def admin1_dossier(sid, rec, admin1, countries):
    """Same construction as dossier_quality_rerate.admin1_dossier."""
    base = H.render_admin1_dossier(sid, rec.get("iso3"), admin1, countries)
    if rec.get("blindSummary"):
        assert GA.build_dossier(base, "UNUSED", True) == base
        return base
    iso = str(rec.get("iso3"))
    parent = countries.get(iso) or {}
    parent_name = str(parent.get("name") or "")
    sibs = [str(r.get("name")) for r in admin1.values() if r.get("iso3") == iso]
    score_vals = [rec.get("score"), rec.get("iterativeScore"),
                  parent.get("score"), parent.get("iterativeScore")]
    return GA.build_dossier(
        base,
        H.neutralize(str(rec.get("summary") or ""), str(rec.get("name")),
                     iso, parent_name, score_vals, sibs),
        False)


# Constant renderer chrome: the ADM1 template header contains the word
# "NATIONAL", which collides with the sibling token "national" (e.g.
# "National Capital District", "Northeast Greenland National Park")
# and false-flags every dossier under such a parent. It is identical
# in every rendered dossier and carries no jurisdiction identity, so
# the gate scans dossier content with this exact line removed.
HEADER_LINE = ("### PARENT NATIONAL FRAMEWORK (shared context for every "
               "dossier \u2014 no score is given)")
# Second chrome block: the estimated-record DATA STATUS template also
# carries the word "national" ("national-level knowledge").
CHROME_BLOCKS = [
    HEADER_LINE,
    "### DATA STATUS\nThis division's assessment is a flagged estimate "
    "from national-level knowledge of its distinct legal system, not a "
    "dedicated research dossier. Rate what it supports; do not treat "
    "thin data as either safety or danger.",
]


def gate(text, rec_name, parent_name, iso, sibs):
    for _chrome in CHROME_BLOCKS:
        text = text.replace(_chrome, "")
    leaks = H.find_identity_leaks(text, rec_name, parent_name, iso, sibs)
    try:
        H.assert_user_text_clean(text, "dossier")
        clean_ok = True
    except Exception as e:
        clean_ok = False
        leaks = leaks + [f"user_text_not_clean: {str(e)[:80]}"]
    return leaks, clean_ok


def field_leaks(value, rec_name, parent_name, iso, sibs) -> list[str]:
    if isinstance(value, list):
        out = set()
        for x in value:
            out.update(H.find_identity_leaks(str(x or ""), rec_name,
                                             parent_name, iso, sibs))
        return sorted(out)
    if not isinstance(value, str) or not value.strip():
        return []
    return H.find_identity_leaks(value, rec_name, parent_name, iso, sibs)


def decimals(value) -> list[str]:
    if isinstance(value, list):
        out = set()
        for x in value:
            out.update(re.findall(r"\d+\.\d+", str(x or "")))
        return sorted(out)
    if not isinstance(value, str):
        return []
    return sorted(set(re.findall(r"\d+\.\d+", value)))


def main() -> int:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    countries = H.load_countries()
    admin1 = H.load_admin1()

    # ---- discover gated units (local, no cost) ----
    failing = {}   # sid -> (leaks, rec_name, parent_name, iso, sibs)
    for sid in sorted(admin1):
        rec = admin1[sid]
        iso = str(rec.get("iso3"))
        parent_name = str((countries.get(iso) or {}).get("name") or "")
        sibs = [str(r.get("name")) for r in admin1.values()
                if r.get("iso3") == iso]
        text = admin1_dossier(sid, rec, admin1, countries)
        leaks, clean_ok = gate(text, str(rec.get("name")), parent_name,
                               iso, sibs)
        if leaks or not clean_ok:
            failing[sid] = (leaks, str(rec.get("name")), parent_name,
                            iso, sibs)
    country_failing = {}  # iso -> leaks
    for iso in sorted(countries):
        rec = countries[iso]
        name = str(rec.get("name"))
        text = H.render_country_dossier(iso, countries, include_regimes=True)
        leaks, clean_ok = gate(text, name, name, iso, [])
        if leaks or not clean_ok:
            country_failing[iso] = leaks
    print(f"adm1 failing={len(failing)} country failing={len(country_failing)}",
          flush=True)
    if not failing and not country_failing:
        print("done: no leak-gate failures; nothing to repair", flush=True)
        return 0

    # ---- backup originals before any overwrite ----
    backup = []
    if BACKUP_PATH.exists():
        backup = json.loads(BACKUP_PATH.read_text(encoding="utf-8")).get("entries", [])
    seen = {(b.get("kind"), b.get("id"), b.get("field")) for b in backup}
    for sid in failing:
        for f in BLIND_FIELDS:
            v = admin1[sid].get(f)
            if v not in (None, "", []) and (("admin1", sid, f) not in seen):
                backup.append({"kind": "admin1", "id": sid, "field": f,
                               "original": v})
                seen.add(("admin1", sid, f))
    for iso in country_failing:
        for f in BLIND_FIELDS:
            v = countries[iso].get(f)
            if v not in (None, "", []) and (("country", iso, f) not in seen):
                backup.append({"kind": "country", "id": iso, "field": f,
                               "original": v})
                seen.add(("country", iso, f))
    _atomic_json(BACKUP_PATH, {"run_id": RUN_ID, "entries": backup})

    total = Decimal("0")
    outcomes = {}

    def repair_record(store, rec_id, rec, rec_name, parent_name, iso,
                      sibs, render_fn, kind):
        nonlocal total
        rewrites = {}
        failed = None
        numeric_fields = []
        for f in BLIND_FIELDS:
            v = rec.get(f)
            if v in (None, "", []):
                continue
            leaks = field_leaks(v, rec_name, parent_name, iso, sibs)
            if leaks:
                r = LR.rewrite_field(f, v, leaks)
                if r.get("usage", {}).get("cost_usd"):
                    total += Decimal(r["usage"]["cost_usd"])
                if r["status"] != "ok":
                    failed = r
                    break
                rewrites.update(r["rewritten"])
            elif decimals(v):
                numeric_fields.append(f)
        if failed is None:
            # numeric score-like values: only if the rendered text is
            # actually not clean (avoid touching clean fields)
            text = render_fn()
            try:
                H.assert_user_text_clean(text, "dossier")
                clean_ok = True
            except Exception:
                clean_ok = False
            if not clean_ok:
                for f in numeric_fields:
                    nums = decimals(rec.get(f))
                    if not nums:
                        continue
                    r = LC.rewrite_numbers(f, rec.get(f), nums)
                    if r.get("usage", {}).get("cost_usd"):
                        total += Decimal(r["usage"]["cost_usd"])
                    if r["status"] != "ok":
                        failed = r
                        break
                    rewrites.update(r["rewritten"])
        if failed is not None:
            outcomes[rec_id] = {"kind": kind, "status": failed["status"],
                                "reason": failed.get("reason")}
            print(f"  {kind}:{rec_id} {failed['status']} {failed.get('reason')}",
                  flush=True)
            return
        saved = {k: rec.get(k) for k in rewrites}
        rec.update(rewrites)
        leaks, clean_ok = gate(render_fn(), rec_name, parent_name, iso,
                               sibs)
        if leaks or not clean_ok:
            rec.update(saved)
            outcomes[rec_id] = {"kind": kind, "status": "rejected",
                                "reason": f"post-rewrite gate leaks={leaks}"}
            print(f"  {kind}:{rec_id} rejected leaks={leaks}", flush=True)
            return
        outcomes[rec_id] = {"kind": kind, "status": "ok",
                            "fields": sorted(rewrites)}
        print(f"  {kind}:{rec_id} ok fields={sorted(rewrites)}", flush=True)

    # Countries first: a repaired parent framework can clear many ADM1
    # units, and the country dossier is itself a rerate partner render.
    for iso in sorted(country_failing):
        rec = countries[iso]
        name = str(rec.get("name"))
        repair_record(countries, iso, rec, name, name, iso, [],
                      lambda iso=iso: H.render_country_dossier(
                          iso, countries, include_regimes=True),
                      "country")
    # ADM1 units not already cleared by the parent repair.
    still = {}
    for sid in sorted(failing):
        rec = admin1[sid]
        iso = str(rec.get("iso3"))
        parent_name = str((countries.get(iso) or {}).get("name") or "")
        sibs = [str(r.get("name")) for r in admin1.values()
                if r.get("iso3") == iso]
        text = admin1_dossier(sid, rec, admin1, countries)
        leaks, clean_ok = gate(text, str(rec.get("name")), parent_name,
                               iso, sibs)
        if leaks or not clean_ok:
            still[sid] = (str(rec.get("name")), parent_name, iso, sibs)
    print(f"adm1 still failing after parent repair={len(still)}", flush=True)
    for sid in sorted(still):
        rec = admin1[sid]
        rec_name, parent_name, iso, sibs = still[sid]
        repair_record(admin1, sid, rec, rec_name, parent_name, iso, sibs,
                      lambda sid=sid: admin1_dossier(
                          sid, admin1[sid], admin1, countries),
                      "admin1")

    if any(o.get("status") == "ok" for o in outcomes.values()):
        _atomic_json(Path(H.COUNTRIES_PATH), countries)
        _atomic_json(Path(H.ADMIN1_PATH), admin1)
    with REWRITES_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": RUN_ID, "outcomes": outcomes,
                             "total_usd": str(total)}, ensure_ascii=False) + "\n")
    n_ok = sum(1 for o in outcomes.values() if o.get("status") == "ok")
    print(f"done: outcomes={len(outcomes)} ok={n_ok} total_usd={total}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
