"""Assemble the dashboard dataset (web/data/trusts.json) from the cache of parsed 10-D fields."""
import re, datetime as dt
from .parse import flat, h2t, grab, period_from_text
from .specs import SPECS, SCRAMBLED
from .derive import per_month, rolls, mdiff
from .meta import TRUSTS, METRICS

def parse_filing(k, r, texts):
    """r: submissions row (+'exhibits'); texts: list of (filename, html). Returns (record or None, log lines)."""
    log = []
    flats = [(n, flat(h2t(t))) for n, t in texts]
    F = ' ~ '.join(t for _, t in flats)
    if k in SCRAMBLED and re.search(SCRAMBLED[k], F):
        return None, [f"{k} {r['accessionNumber']} ({r['reportDate']}): statement layout separates labels from values (positioned text); month not parsed"]
    g = grab(F, SPECS[k])
    if not g:
        return None, [f"{k} {r['accessionNumber']} ({r['reportDate']}): no pool fields found in exhibits {r.get('exhibits')}; skipped"]
    m = r['reportDate'][:7]
    pm = period_from_text(F)
    if pm and pm != m:
        log.append(f"{k} {r['accessionNumber']}: report date {r['reportDate']} but statement period {pm}; using statement period"
                   + (' (CHECK)' if abs(mdiff(pm, m)) > 1 else ''))
        m = pm
    ex = next((n for n, t in flats if re.search('delinquen', t, re.I)), flats[0][0] if flats else r['primaryDocument'])
    return {'m': m, 'rd': r['reportDate'], 'fd': r['filingDate'], 'acc': r['accessionNumber'], 'ex': ex,
            'exhibits': r.get('exhibits', []), 'g': g}, log

def checks(k, recs):
    """Internal-consistency validation. Drops fields that fail rather than guessing."""
    log, meta = [], TRUSTS[k]
    for x in recs:
        g = x['g']
        names = ('d30', 'd60', 'd90plus') if g.get('d90plus') is not None and g.get('d90') is None else ('d30', 'd60', 'd90', 'd120', 'd150', 'd180')
        if meta.get('total_incl_d1'): names = ('d1',) + names
        bk = [g.get(b) for b in names]
        tot = g.get('d30plus_chk')
        if tot and all(v is not None for v in bk[:3]):
            s = sum(v for v in bk if v is not None)
            if abs(s - tot) > 0.005 * tot:
                log.append(f"{k} {x['m']}: delinquency buckets sum {s:,.0f} != reported total {tot:,.0f}; buckets dropped for this month")
                for b in ('d1', 'd30', 'd60', 'd90', 'd90plus', 'd120', 'd150', 'd180'): g.pop(b, None)
        if g.get('p30plus_r') is not None and g.get('d30plus_chk') and g.get('totrec_eom'):
            if abs(100 * g['d30plus_chk'] / g['totrec_eom'] - g['p30plus_r']) > 0.02:
                log.append(f"{k} {x['m']}: 30+ $ / receivables != reported 30+ % ({100 * g['d30plus_chk'] / g['totrec_eom']:.2f} vs {g['p30plus_r']}); delinquency fields dropped")
                for f in ('p30plus_r', 'd30plus_chk', 'totrec_eom', 'd1', 'd30', 'd60', 'd90', 'd120', 'd150', 'd180'): g.pop(f, None)
        if all(g.get(f) is not None for f in ('gco_r', 'rec_r', 'nco_r')) and abs(g['gco_r'] - g['rec_r'] - g['nco_r']) > 0.05:
            log.append(f"{k} {x['m']}: gross - recoveries != net ({g['gco_r']} - {g['rec_r']} vs {g['nco_r']}); loss rates dropped")
            for f in ('gco_r', 'rec_r', 'nco_r'): g.pop(f, None)
        if g.get('prin_eom') and g.get('prin_bom') and not (0.4 <= g['prin_eom'] / g['prin_bom'] <= 2.5):
            log.append(f"{k} {x['m']}: end-of-month principal {g['prin_eom']:,.0f} vs beginning {g['prin_bom']:,.0f} (implausible jump); end-of-month value dropped")
            g.pop('prin_eom', None)
        if meta.get('nco_from_amounts'): g['_nco_from_amounts'] = True
    return log

def url(cik, acc, fn=None):
    a = acc.replace('-', '')
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{a}/" + (fn or f"{acc}-index.htm")

def build_dataset(cache, generated_utc=None):
    out_trusts, rows_out, LOG = [], {}, list(cache.get('log', []))
    seqs = {}
    for k, meta in TRUSTS.items():
        recs = [dict(x, g=dict(x['g'])) for x in cache['trusts'].get(k, {}).get('filings', {}).values() if not x.get('empty')]
        if not recs: continue
        LOG += checks(k, recs)
        by = {}
        for x in sorted(recs, key=lambda x: (x['fd'], x['acc'])):
            if x['m'] in by: LOG.append(f"{k} {x['m']}: two filings for the same month; {by[x['m']]['acc']} superseded by later filing {x['acc']}")
            by[x['m']] = x
        seq = []
        for m in sorted(by):
            x = by[m]; v, c, raw = per_month(x['g'])
            seq.append({'m': m, 'fd': x['fd'], 'acc': x['acc'], 'ex': x['ex'], 'v': v, 'c': c, 'raw': raw})
        rolls(seq)
        ms = [r['m'] for r in seq]
        def _add(m, n):
            y, mo = map(int, m.split('-')); t = y * 12 + mo - 1 + n
            return f"{t // 12:04d}-{t % 12 + 1:02d}"
        gaps = []   # missing months, as 'first..last' (inclusive)
        for a, b in zip(ms, ms[1:]):
            if mdiff(b, a) > 1:
                f, l = _add(a, 1), _add(b, -1)
                gaps.append(f if f == l else f"{f}..{l}")
        seqs[k] = seq
        avail = {}
        for met, *_ in METRICS:
            pts = [r['m'] for r in seq if met in r['v']]
            if pts: avail[met] = [pts[0], pts[-1], len(pts)]
        out_trusts.append(dict(key=k, name=meta['name'], short=meta['short'], sponsor=meta['sponsor'], cik=meta['cik'],
                               active=meta['active'], color=meta['color'], pool=meta['pool'], first=ms[0], last=ms[-1],
                               n=len(seq), gaps=gaps, avail=avail, notes=meta.get('notes', []), end_label=meta.get('end_label')))
        rows_out[k] = [[r['m'], r['fd'], r['acc'], r['ex'], r['v'], sorted(r['c'])] + ([r['roll_note']] if r.get('roll_note') else []) for r in seq]
    # issuer-weighted aggregate: weights = end-of-month principal receivables of each trust reporting the metric that month
    agg = {}
    months = sorted({r['m'] for s in seqs.values() for r in s})
    for met, *_ in METRICS:
        if met == 'prin':
            pts = []
            for m in months:
                vals = [(k, r['v']['prin']) for k, s in seqs.items() for r in s if r['m'] == m and 'prin' in r['v']]
                if vals: pts.append([m, round(sum(v for _, v in vals), 3), [k for k, _ in vals]])
            agg[met] = pts; continue
        pts = []
        for m in months:
            w = [(k, r['v'][met], r['v']['prin']) for k, s in seqs.items() for r in s
                 if r['m'] == m and met in r['v'] and 'prin' in r['v']]
            if len(w) >= 2:
                tw = sum(p for _, _, p in w)
                pts.append([m, round(sum(x * p for _, x, p in w) / tw, 4), [k for k, _, _ in w]])
        agg[met] = pts
    return {
        'generated_utc': generated_utc or dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
        'last_edgar_check_utc': cache.get('last_check_utc'),
        'source': 'SEC EDGAR Form 10-D (Regulation AB monthly servicer reports), Exhibit 99.x',
        'metrics': [dict(id=a, label=b, unit=c, group=d, definition=e) for a, b, c, d, e in METRICS],
        'trusts': out_trusts, 'rows': rows_out, 'agg': agg,
        'row_fields': ['month', 'filing_date', 'accession', 'exhibit', 'values', 'calculated', 'note'],
        'log': LOG,
    }
