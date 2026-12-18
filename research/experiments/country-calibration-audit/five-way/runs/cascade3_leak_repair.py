#!/usr/bin/env python3
"""CASCADE-3 leak preflight repair: numeric score-bearing value 5.7 in MDA
blind fields (blindSummary + blindSourceSummaries[2]) flagged by
assert_user_text_clean. Reuses leak_repair_20261130.rewrite_numbers (mimo,
one attempt, minimal numeric removal). Backup first; apply only if rendered
country dossier + the 3 written MDA ADM1 dossiers then pass the full gate.
Scores never touched."""
import json, sys
from decimal import Decimal
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import harness as H
import leak_repair_20261130 as LC
import dossier_quality_rerate as R

BACKUP = HERE / "analysis" / "leak_repair_cascade3_backup.json"
countries = H.load_countries(); admin1 = H.load_admin1()
rec = countries["MDA"]
fields = ["blindSummary", "blindTangential", "blindLocalsOnly", "blindOutOfScope", "blindSourceSummaries"]
backup = [{"iso3": "MDA", "field": f, "original": rec.get(f)} for f in fields if rec.get(f) not in (None,"",[])]
BACKUP.write_text(json.dumps({"run_id":"cascade3-leak-repair","entries":backup}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"backup saved entries={len(backup)}")

total = Decimal("0"); rewrites = {}
for f in ["blindSummary"]:
    v = rec.get(f)
    nums = sorted(set(__import__("re").findall(r"\d+\.\d+", v)))
    print(f, "decimals:", nums)
    r = LC.rewrite_numbers(f, v, ["5.7"])
    if r.get("usage",{}).get("cost_usd"): total += Decimal(r["usage"]["cost_usd"])
    print(f, r["status"], r.get("reason",""))
    if r["status"] != "ok":
        print("ABORT no apply"); sys.exit(1)
    rewrites.update(r["rewritten"])
# blindSourceSummaries is a list field: rewrite_numbers expects str value handling? Check: it json-dumps {field: value} and LR-style parse expects str. Handle list by rewriting the single affected element as a string field via same numeric system.
ss = rec.get("blindSourceSummaries")
print("ss type", type(ss), "len", len(ss) if isinstance(ss,list) else None)
if isinstance(ss, list):
    new_ss = list(ss)
    for i, x in enumerate(ss):
        if isinstance(x,str) and "5.7" in x:
            r = LC.rewrite_numbers("blindSourceSummaries", x, ["5.7"])
            if r.get("usage",{}).get("cost_usd"): total += Decimal(r["usage"]["cost_usd"])
            print(f"blindSourceSummaries[{i}]", r["status"], r.get("reason",""))
            if r["status"] != "ok":
                print("ABORT no apply"); sys.exit(1)
            new_ss[i] = r["rewritten"]["blindSourceSummaries"]
    rewrites["blindSourceSummaries"] = new_ss

saved = {k: rec.get(k) for k in rewrites}
rec.update(rewrites)
_CHROME = [("PARENT NATIONAL FRAMEWORK (shared context for every dossier \u2014 no score is given)"),("### DATA STATUS\nThis division's assessment is a flagged estimate from national-level knowledge of its distinct legal system, not a dedicated research dossier. Rate what it supports; do not treat thin data as either safety or danger.")]
def gate(text, rn, pn, iso, sibs):
    for c in _CHROME: text = text.replace(c,"")
    leaks = H.find_identity_leaks(text, rn, pn, iso, sibs)
    try: H.assert_user_text_clean(text,"dossier")
    except Exception as e: leaks += [f"user_text_not_clean:{str(e)[:150]}"]
    return leaks

ok = True
text = H.render_country_dossier("MDA", countries, include_regimes=True)
l = gate(text, "Moldova", "Moldova", "MDA", [])
print("MDA country gate:", l); ok = ok and not l
for sid in ['25212430B37177221829666','25212430B38040597710669','25212430B52468939139965']:
    a = admin1[sid]; iso="MDA"
    sibs=[str(x.get("name")) for x in admin1.values() if x.get("iso3")==iso]
    t = R.admin1_dossier(sid, a, admin1, countries)
    l = gate(t, str(a.get("name")), "Moldova", iso, sibs)
    print(sid, a.get("name"), "gate:", l); ok = ok and not l
if not ok:
    rec.update(saved); print("ROLLBACK: post-rewrite gate failed"); sys.exit(2)
# write countries only (adm1 untouched)
tmp = Path(H.COUNTRIES_PATH).with_suffix(".tmp")
tmp.write_text(json.dumps(countries, ensure_ascii=False, indent=1), encoding="utf-8"); tmp.replace(Path(H.COUNTRIES_PATH))
print(f"APPLIED rewrites={sorted(rewrites)} total_usd={total}")
