#!/usr/bin/env python3
"""CASCADE-4 leak preflight: render the 28 newly written ADM1 dossiers
(+ their parents) and run the chrome-stripped leak gate +
assert_user_text_clean, mirroring the CASCADE-3 preflight. Read-only
unless a numeric/user-text defect is found (then stop for repair lane).
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import harness as H
import dossier_quality_rerate as R

rows = [json.loads(l) for l in open(HERE / "runs/dossier-quality-cascade-adm1-cascade4-20261130/results.jsonl") if l.strip()]
written = [r for r in rows if r["status"] == "written"]
countries = H.load_countries(); admin1 = H.load_admin1()
_CHROME = [("PARENT NATIONAL FRAMEWORK (shared context for every dossier \u2014 no score is given)"),
           ("### DATA STATUS\nThis division's assessment is a flagged estimate from national-level knowledge of its distinct legal system, not a dedicated research dossier. Rate what it supports; do not treat thin data as either safety or danger.")]
def gate(text, rn, pn, iso, sibs):
    for c in _CHROME: text = text.replace(c, "")
    leaks = H.find_identity_leaks(text, rn, pn, iso, sibs)
    try: H.assert_user_text_clean(text, "dossier")
    except Exception as e: leaks += [f"user_text_not_clean:{str(e)[:200]}"]
    return leaks

failing = []
for r in written:
    sid = r["rec_id"]; rec = admin1[sid]
    text = R.admin1_dossier(sid, rec, admin1, countries)
    iso = str(rec.get("iso3")); parent = str((countries.get(iso) or {}).get("name") or "")
    sibs = [str(x.get("name")) for x in admin1.values() if x.get("iso3") == iso]
    leaks = gate(text, str(rec.get("name")), parent, iso, sibs)
    if leaks:
        print("FAIL", sid, rec.get("name"), leaks); failing.append({"rec_id": sid, "name": rec.get("name"), "leaks": leaks})
    # parent partner dossier
    ptext = H.render_country_dossier(iso, countries, include_regimes=True)
    pleaks = gate(ptext, parent, parent, iso, [])
    if pleaks: print("PARTNERFAIL", iso, pleaks)
print(f"written={len(written)} failing={len(failing)}")
(HERE / "runs/cascade4-leak-preflight.json").write_text(json.dumps({"adm1": {"written": len(written), "failing": failing}}, indent=1))
