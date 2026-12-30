#!/usr/bin/env python3
"""Stage V2 pilot records from the 130 verified research lanes ($0, fail-closed).

Rules (Addendum E): V1 iterativeScore-else-score seeds by iso3/rec_id
(read-only, never rendered); estimated from task kind; countries omit the
optional blind fields (renderer-supported absence); ADM1 optional fields
copied from dossier sections and stored harness-neutralized (= rendered
form); country blindSummary/blindSourceSummaries genericize OTHER-country
plain identity terms only (own terms never touched). Fail-closed: any
shape violation, own/peer leak, user-text impurity, or [Sx] drift aborts
without writing. Atomic writes (temp+fsync+rename).
Usage: stage_v2.py OUTDIR [--apply]
"""
import json, re, sys, os, hashlib
from pathlib import Path
BASE = Path('/tmp/kort-recreation-20261229')
V2 = Path('/home/meme/kóði/kort-recreate-v2')
sys.path.insert(0, str(V2 / 'research/experiments/country-calibration-audit/five-way'))
sys.path.insert(0, str(V2 / 'research/experiments/recreate-v2-20261230'))
import harness as H  # noqa: E402
import focal_v2 as F2  # noqa: E402

def atomic_write(path: Path, obj) -> str:
    data = (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8')
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)
    return hashlib.sha256(data).hexdigest()

SEC_RE = re.compile(r'^##\s+(?!#)(.+)$', re.M)
def sections(txt: str):
    ms = list(SEC_RE.finditer(txt)); out = {}
    for i, m in enumerate(ms):
        end = ms[i+1].start() if i + 1 < len(ms) else len(txt)
        out.setdefault(m.group(1).strip(), txt[m.end():end])
    return out

def findsec(sec, prefix: str) -> str:
    for h, b in sec.items():
        hh = '## ' + h
        if hh == prefix or hh.startswith(prefix + ' ') or hh.startswith(prefix + ' (') or hh.startswith(prefix + ':'):
            return b.strip()
    return ''

def v1_seed(rec):
    for k in ('iterativeScore', 'score'):
        v = rec.get(k)
        if v is not None:
            return v, k
    return None, None

def main() -> int:
    outdir = Path(sys.argv[1]); apply = '--apply' in sys.argv
    errs = []
    man = json.load(open(BASE / 'research-wave-tasks.json'))
    frame = json.load(open(BASE / 'staged-frame-v2.json'))['records']
    vc = json.load(open(V2 / 'data/countries.json'))
    va = json.load(open(V2 / 'data/admin1.json'))
    C, A = {}, {}
    for t in man['tasks']:
        tid = t['task_id']; fr = frame[tid]
        sv = json.load(open(fr['sources_v2_path']))
        sec = sections(open(fr['dossier_path']).read())
        extra = {'blindTangential': findsec(sec, '## Tangential'),
                 'blindLocalsOnly': findsec(sec, '## Locals-only'),
                 'blindOutOfScope': findsec(sec, '## Out of scope')}
        rec = {'blindSummary': sv.get('blindSummary'), 'sources': sv.get('sources'),
               'blindSourceSummaries': list(sv.get('blindSourceSummaries') or []), **extra}
        if t['kind'] == 'country':
            if not fr['validation']['render-country-dossier']['ok']:
                errs.append(f"{tid}: country not renderable in frame"); continue
            seed, sf = v1_seed(vc[t['iso3']])
            rec.update({'__iso3': t['iso3'], '__name': str((vc.get(t['iso3']) or {}).get('name') or ''),
                        '__seed': seed, '__seed_field': sf})
            C[t['iso3']] = rec
        else:
            if not fr['validation'].get('render-admin1-dossier', {}).get('ok'):
                continue  # deferred: parent not staged (Addendum E pilot scope)
            sid = t['rec_id']; seed, sf = v1_seed(va[sid])
            rec.update({'__iso3': t['iso3'], '__name': str((va[sid].get('name') or '')),
                        '__seed': seed, '__seed_field': sf,
                        '__estimated': (t['kind'] == 'adm1-inherited')})
            A[sid] = rec
    for sid, r in A.items():
        for f in ('blindTangential', 'blindLocalsOnly', 'blindOutOfScope'):
            if not r[f]:
                errs.append(f"adm1 {sid}: empty extracted {f}")
    # country other-country genericization (plain terms only; ISO3-code terms excluded)
    plain = {}
    for iso, r in C.items():
        for term in H.country_identity_terms(r['__name'], iso):
            if term == iso:
                continue
            plain.setdefault(term.lower(), set()).add(iso)
    TOK = re.compile(r'[A-Za-zÀ-ɿ]+')
    def genericize(text: str, iso_self: str) -> str:
        if not text:
            return text
        toks = list(TOK.finditer(text)); spans = []; i = 0
        while i < len(toks):
            m = toks[i]; hit = None
            for j in range(len(toks), i, -1):
                phrase = text[toks[i].start():toks[j-1].end()]
                isos = plain.get(phrase.lower())
                if isos and (isos - {iso_self}):
                    hit = (j, sorted(isos - {iso_self})); break
            if hit:
                spans.append((m.start(), toks[hit[0]-1].end(), hit[1])); i = hit[0]
            else:
                i += 1
        if not spans:
            return text
        out, last = [], 0
        for s, e, _isos in spans:
            out.append(text[last:s]); out.append('a neighbouring jurisdiction'); last = e
        out.append(text[last:])
        return ''.join(out)
    for iso, r in C.items():
        orig_bs = r['blindSummary'] or ''; orig_bss = r['blindSourceSummaries']
        r['blindSummary'] = genericize(orig_bs, iso)
        r['blindSourceSummaries'] = [genericize(s, iso) for s in orig_bss]
        if re.findall(r'\[S\d+\]', orig_bs) != re.findall(r'\[S\d+\]', r['blindSummary']):
            errs.append(f"country {iso}: [Sx] drift in blindSummary")
        for k, (o, n) in enumerate(zip(orig_bss, r['blindSourceSummaries'])):
            if re.findall(r'\[S\d+\]', o) != re.findall(r'\[S\d+\]', n):
                errs.append(f"country {iso}: [Sx] drift in blindSourceSummaries[{k}]")
    # ADM1 neutralize (stored fields == rendered fields; renderer is idempotent-safe)
    sibs_by_iso = {}
    for sid, r in A.items():
        sibs_by_iso.setdefault(r['__iso3'], []).append(r['__name'])
    for sid, r in A.items():
        iso = r['__iso3']; par = vc[iso]['name']; sibs = sibs_by_iso[iso]
        vals = [r['__seed'], vc[iso].get('iterativeScore'), vc[iso].get('score')]
        for f in ('blindSummary', 'blindSourceSummaries', 'blindTangential', 'blindLocalsOnly', 'blindOutOfScope'):
            v = r.get(f)
            if isinstance(v, list):
                r[f] = [H.neutralize(x or '', r['__name'], iso, par, vals, sibs) for x in v]
            else:
                r[f] = H.neutralize(v or '', r['__name'], iso, par, vals, sibs)
    Cf, Af = {}, {}
    for iso, r in C.items():
        Cf[iso] = {'name': r['__name'], 'iso3': iso, 'blindSummary': r['blindSummary'],
                   'sources': r['sources'], 'blindSourceSummaries': r['blindSourceSummaries'],
                   'iterativeScore': r['__seed']}
    for sid, r in A.items():
        Af[sid] = {'name': r['__name'], 'iso3': r['__iso3'], 'blindSummary': r['blindSummary'],
                   'sources': r['sources'], 'blindSourceSummaries': r['blindSourceSummaries'],
                   'blindTangential': r['blindTangential'], 'blindLocalsOnly': r['blindLocalsOnly'],
                   'blindOutOfScope': r['blindOutOfScope'], 'estimated': r['__estimated'],
                   'iterativeScore': r['__seed']}
    try:
        for sid in sorted(Af):
            F2.validate_admin1_record(Af[sid], sid, set(Cf))
        for cid in sorted(Cf):
            F2.validate_common_fields(Cf[cid], cid, 'country')
    except Exception as e:
        errs.append(f'focal_v2 shape validation failed: {e}')
    for iso, rec in Cf.items():
        for f in ('blindSummary', 'blindSourceSummaries'):
            vals = [rec[f]] if f == 'blindSummary' else list(rec[f])
            for v in vals:
                h = H.find_identity_leaks(v, rec['name'], rec['name'], iso)
                if h:
                    errs.append(f'country {iso} {f}: own leaks {h}')
                try:
                    H.assert_user_text_clean(v, f'stage:{iso}:{f}')
                except H.HarnessError as e:
                    errs.append(f'country {iso} {f}: user_text_not_clean {e}')
    for sid, rec in Af.items():
        par = vc[rec['iso3']]['name']; sibs = sibs_by_iso[rec['iso3']]
        for f in ('blindSummary', 'blindTangential', 'blindLocalsOnly', 'blindOutOfScope', 'blindSourceSummaries'):
            vals = [rec[f]] if not isinstance(rec[f], list) else list(rec[f])
            for v in vals:
                h = H.find_identity_leaks(v, rec['name'], par, rec['iso3'], sibs)
                if h:
                    errs.append(f'adm1 {sid} {f}: own leaks {h}')
                try:
                    H.assert_user_text_clean(v, f'stage:{sid}:{f}')
                except H.HarnessError as e:
                    errs.append(f'adm1 {sid} {f}: user_text_not_clean {e}')
    # peer proxy (fast): each record's blob scanned once against the union
    # of OTHER countries' plain terms (ISO3-code terms excluded — the
    # combined gate handles uppercase codes; plain-text codes are prose).
    TOK2 = re.compile(r'[A-Za-zÀ-ɿ]+')
    for iso, rec in Cf.items():
        blob = '\n'.join([rec['blindSummary']] + list(rec['blindSourceSummaries']))
        hits = set()
        for tok in TOK2.findall(blob):
            isos = plain.get(tok.lower())
            if isos and (isos - {iso}):
                hits.add(tok)
        if hits:
            errs.append(f'country {iso}: field mentions other-country terms {sorted(hits)}')
    summary = {'countries': len(Cf), 'admin1': len(Af),
               'adm1_dossier': sum(1 for r in Af.values() if not r['estimated']),
               'adm1_estimated': sum(1 for r in Af.values() if r['estimated']),
               'errors': len(errs)}
    if errs:
        print(f'FAIL CLOSED ({len(errs)} errors, nothing written):')
        for e in errs[:40]:
            print(' -', e)
        return 2
    if not apply:
        print('DRY-RUN OK:', json.dumps(summary), '(pass --apply to write)')
        return 0
    outdir.mkdir(parents=True, exist_ok=True)
    hc = atomic_write(outdir / 'staged-countries.json', Cf)
    ha = atomic_write(outdir / 'staged-admin1.json', Af)
    prov = {'countries_sha256': hc, 'admin1_sha256': ha, 'summary': summary,
            'seed_source': 'V1 iterativeScore else score by iso3/rec_id (read-only; never rendered)',
            'estimated_source': 'task kind (adm1-inherited => estimated)',
            'country_optional_fields': 'omitted (renderer-supported absence)',
            'adm1_optional_fields': 'dossier sections, stored harness-neutralized (= rendered form)',
            'country_genericization': 'other-country plain terms in blindSummary/blindSourceSummaries -> "a neighbouring jurisdiction" (Addendum E)'}
    atomic_write(outdir / 'stage-provenance.json', prov)
    print('WROTE:', json.dumps(summary))
    print('countries sha256', hc); print('admin1 sha256', ha)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
