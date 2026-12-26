#!/usr/bin/env python3
"""W1 merge: drop keep=false, rewrite claims (exact or prefix URL match),
append verified adds (dedup). Accepts both output schemas:
{who, verdicts, adds} and {records:[{who, verdicts, adds}...]}.
Mutates data/countries.json + data/admin1.json records in place: `sources`
plus `blindSourceSummaries` (when it mirrors `sources` 1:1) and `needsIntake`.
A correct drop verdict ALWAYS lands, even when pruning leaves <2 sources:
the pruned list is written and needsIntake is set (the old floor branch set
the flag but never wrote the pruned list, silently retaining dropped
sources — the Western Cape failure class).
Usage: apply_links.py"""
import json, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
# Loaded lazily in main(): importing this module (tests) must have no
# side effects on data/*.json. CLI behaviour is unchanged.
C = A = None

def resolve(who):
    if who and who.startswith('country:'): return C.get(who[8:])
    if who and '/' in who:
        iso, nm = who.split('/', 1)
        return next((x for x in A.values() if x.get('iso3')==iso and x.get('name')==nm), None)
    return None

def find(url, have):
    if not url: return None
    for h in have:
        if h == url: return h
    for h in have:
        if h.startswith(url) or url.startswith(h): return h
    return None

def merge_one(u, rec, stats):
    srcs = [dict(s) if isinstance(s, dict) else {'url': s} for s in rec['sources']]
    have = [s['url'] for s in srcs]
    by_url = {}
    for v in u.get('verdicts') or []:
        vu = v.get('url')
        if isinstance(vu, dict): vu = vu.get('url')
        if not isinstance(vu, str): continue
        v['url'] = vu
        m = find(vu, have)
        if m is not None: by_url[m] = v
    if not by_url: return False
    kept = []
    for s in srcs:
        v = by_url.get(s['url'])
        # Drop ONLY an explicit keep=False. keep=None (unverifiable:
        # blocked/unreadable cache) and absent verdicts are retained —
        # unverifiable must never be pruned as off-topic.
        if v is None or v.get('keep') is not False:
            if v and v.get('rewritten_summary'): s['summary'] = v['rewritten_summary']
            if v: stats['checked'] += 1
            kept.append(s)
        else: stats['dropped'] += 1
    hset = {s['url'] for s in kept}
    for a in u.get('adds') or []:
        if a.get('verified') and a.get('url') and not find(a['url'], hset):
            kept.append({k: a[k] for k in ('url','title','published','summary') if a.get(k)})
            hset.add(a['url']); stats['added'] += 1
    # Mirror maintenance: blindSourceSummaries parallels sources 1:1 on
    # records where this applier owns that pairing. Drop the blind mirrors
    # of dropped sources (matched by position/URL) so a pruned source can
    # never survive in blind inventory; leave non-parallel lists untouched
    # (they are not this applier's to rewrite).
    blind = rec.get('blindSourceSummaries')
    if isinstance(blind, list) and len(blind) == len(srcs):
        kept_blind = [b for s, b in zip(srcs, blind) if s['url'] in hset]
    else:
        kept_blind = None
    rec['sources'] = kept
    if kept_blind is not None and len(kept_blind) == len(kept):
        rec['blindSourceSummaries'] = kept_blind
    if len(kept) < 2:
        rec['needsIntake'] = True
        stats['floor'] += 1
    else:
        rec['needsIntake'] = bool(u.get('needs_intake'))
    stats['ap'] += 1
    return True

def main():
    global C, A
    C = json.load(open(ROOT/'data/countries.json'))
    A = json.load(open(ROOT/'data/admin1.json'))
    stats = {'ap':0, 'skip':0, 'checked':0, 'dropped':0, 'added':0, 'floor':0}
    for f in sorted((ROOT/'data/link_out').glob('*.json')):
        try: d = json.load(open(f))
        except Exception: continue
        for u in (d.get('records') or [d]):
            rec = resolve(u.get('who'))
            if rec is None or not isinstance(rec.get('sources'), list) or not (u.get('verdicts') or []):
                stats['skip'] += 1; continue
            merge_one(u, rec, stats)
    for p, obj in ((ROOT/'data/countries.json', C), (ROOT/'data/admin1.json', A)):
        t = p.with_suffix('.json.tmp'); t.write_text(json.dumps(obj, ensure_ascii=False, indent=1)); os.replace(t, p)
    print(f"W1 merged: {stats['ap']} records | verdicts landed {stats['checked']} | dropped {stats['dropped']} | added {stats['added']} | floor->intake {stats['floor']} | skipped {stats['skip']}")

if __name__ == '__main__':
    main()
