#!/usr/bin/env python3
"""Credit card master trust tracker: incremental Form 10-D pull from SEC EDGAR.

  python fetch_trusts.py            # at most one EDGAR check per 20h; parse only new 10-Ds; rebuild web/data/trusts.json
  python fetch_trusts.py --force    # check EDGAR now regardless of the throttle
  python fetch_trusts.py --rebuild  # no network: rebuild web/data/trusts.json from the committed cache
  python fetch_trusts.py --full COMET Chase   # re-download and re-parse every 10-D for the named trusts (slow; manual only)

Cache of parsed fields per filing: state/master_trusts_cache.json (committed, so history survives runner/cache loss).
Throttle stamp: cache/master_trusts_state.json (not committed). EDGAR fair access: identified User-Agent, <= 5 req/s.
A failure never breaks the rest of the dashboard: the last good trusts.json is kept.
"""
import argparse, datetime as dt, gzip, json, os, re, sys, time, urllib.request
from mtrust.meta import TRUSTS
from mtrust.build import parse_filing, build_dataset

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, 'state', 'master_trusts_cache.json')  # committed; outside the actions/cache paths
STATE = os.path.join(ROOT, 'cache', 'master_trusts_state.json')
OUT = os.path.join(ROOT, 'web', 'data', 'trusts.json')
UA = os.environ.get('SEC_UA') or 'Eric Hines research financials-dashboard master-trust tracker hub@example.com'  # SEC rejects the noreply address (403); set repo variable SEC_UA to override
RAW = os.environ.get('MTRUST_RAW')  # optional local disk cache of raw EDGAR responses (box backfill only)
MIN_GAP_S, THROTTLE_H, BUDGET_S = 0.2, 20, 420
_t = [0.0, 0]
T0 = time.time()

def get(url):
    if RAW:
        import hashlib
        p = os.path.join(RAW, hashlib.md5(url.encode()).hexdigest())
        if os.path.exists(p): return open(p, 'rb').read().decode('utf-8', 'replace')
    if time.time() - T0 > BUDGET_S: raise TimeoutError('time budget for this run used up; will continue next run')
    for i in range(4):
        wait = MIN_GAP_S - (time.time() - _t[0])
        if wait > 0: time.sleep(wait)
        _t[0] = time.time(); _t[1] += 1
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'}), timeout=60).read()
            if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
            if RAW:
                open(p, 'wb').write(b)
            return b.decode('utf-8', 'replace')
        except Exception as e:
            if i == 3 or (hasattr(e, 'code') and e.code in (403, 404)): raise
            time.sleep(3 * (i + 1))

def ten_ds(cik, full=False):
    j = json.loads(get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json'))
    blocks = [j['filings']['recent']] + ([json.loads(get('https://data.sec.gov/submissions/' + f['name'])) for f in j['filings'].get('files', [])] if full else [])
    rows = []
    for f in blocks:
        for i in range(len(f['form'])):
            if f['form'][i] == '10-D':
                rows.append({x: f[x][i] for x in ('form', 'filingDate', 'reportDate', 'accessionNumber', 'primaryDocument')})
    return sorted(rows, key=lambda r: r['filingDate'])

def exhibits(cik, r):
    a = r['accessionNumber'].replace('-', '')
    idx = json.loads(get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{a}/index.json'))
    names = [i['name'] for i in idx['directory']['item']]
    return [n for n in names if re.search(r'\.(htm|html|txt)$', n, re.I) and not n.startswith(r['accessionNumber']) and n != r['primaryDocument']]

def pull(cache, keys, full=False, log=print):
    added = 0
    for k in keys:
        meta = TRUSTS[k]; cik = meta['cik']
        ent = cache['trusts'].setdefault(k, {'filings': {}})
        have = ent['filings']
        try:
            rows = ten_ds(cik, full)
        except Exception as e:
            log(f'{k}: submissions fetch failed: {e}'); continue
        new = [r for r in rows if full or r['accessionNumber'] not in have]
        if not full:  # only filings newer than what we already have (older misses are logged in the build, not re-polled)
            last = max((x['fd'] for x in have.values()), default='0000')
            new = [r for r in new if r['filingDate'] >= last]
        for r in new:
            try:
                r['exhibits'] = exhibits(cik, r)
                a = r['accessionNumber'].replace('-', '')
                texts = [(n, get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{a}/{n}')) for n in r['exhibits']]
                rec, lg = parse_filing(k, r, texts)
                cache.setdefault('log', [])
                for line in lg:
                    if line not in cache['log']: cache['log'].append(line)
                if rec: have[r['accessionNumber']] = rec; added += 1
                else:
                    have[r['accessionNumber']] = {'m': r['reportDate'][:7], 'rd': r['reportDate'], 'fd': r['filingDate'],
                                                  'acc': r['accessionNumber'], 'ex': r['primaryDocument'], 'exhibits': r['exhibits'], 'g': {}, 'empty': True}
            except TimeoutError as e:
                log(f'{k}: {e}'); return added
            except Exception as e:
                log(f"{k} {r['accessionNumber']}: fetch/parse failed: {e}")
        log(f'{k}: {len(new)} new 10-D(s) checked; {len(have)} in cache')
    return added

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--force', action='store_true'); ap.add_argument('--rebuild', action='store_true')
    ap.add_argument('--full', nargs='*')
    a = ap.parse_args()
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {'version': 1, 'trusts': {}}
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    now = dt.datetime.now(dt.timezone.utc)
    changed = False
    if a.full is not None:
        changed = pull(cache, a.full or list(TRUSTS), full=True) > 0
        state['last_check_utc'] = now.isoformat(timespec='seconds')
    elif not a.rebuild:
        last = state.get('last_check_utc')
        due = a.force or not last or (now - dt.datetime.fromisoformat(last)).total_seconds() > THROTTLE_H * 3600
        if due:
            n = pull(cache, [k for k, m in TRUSTS.items() if m['active']])
            state['last_check_utc'] = now.isoformat(timespec='seconds')
            changed = n > 0
            print(f'EDGAR check done: {n} new filing(s) parsed, {_t[1]} request(s)')
        else:
            print(f'EDGAR check skipped (last check {last}; throttle {THROTTLE_H}h)')
    cache['last_check_utc'] = state.get('last_check_utc', cache.get('last_check_utc'))
    os.makedirs(os.path.dirname(STATE), exist_ok=True); os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(state, open(STATE, 'w'))
    if changed or a.full is not None:
        cache['last_check_utc'] = state['last_check_utc']
        tmp = CACHE + '.tmp'; json.dump(cache, open(tmp, 'w'), separators=(',', ':'), sort_keys=True); os.replace(tmp, CACHE)
    if not cache['trusts']:
        print('no cached trust data; nothing to build'); return
    ds = build_dataset(cache)
    ds['last_edgar_check_utc'] = state.get('last_check_utc')
    tmp = OUT + '.tmp'; json.dump(ds, open(tmp, 'w'), separators=(',', ':')); os.replace(tmp, OUT)
    print(f"wrote {OUT}: " + ', '.join(f"{t['key']} {t['first']}..{t['last']}" for t in ds['trusts']))

if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # never fail the dashboard build because of this panel
        print(f'fetch_trusts: ERROR {e!r}; keeping previous trusts.json', file=sys.stderr)
        sys.exit(0)
