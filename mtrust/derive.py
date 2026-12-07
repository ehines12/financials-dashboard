"""Turn raw parsed fields into monthly metrics with provenance (reported vs calculated)."""
RANGES = {'gco': (0, 40), 'nco': (-5, 35), 'dq30': (0, 25), 'dq60': (0, 20), 'dq90': (0, 15), 'mpr': (1, 100),
          'yield_gross': (2, 60), 'yield_net': (-10, 60), 'xs': (-30, 50), 'prin': (0.2, 400),
          'roll_c30': (0, 15), 'roll_30_60': (0, 100), 'roll_60_90': (0, 100), 'roll_90_co': (0, 200)}
def mdiff(a, b):
    ya, ma = map(int, a.split('-')); yb, mb = map(int, b.split('-'))
    return (ya - yb) * 12 + (ma - mb)
def _sum(g, keys):
    vals = [g.get(k) for k in keys]
    if any(v is None for v in vals[:3]): return None  # need at least the first three buckets
    return sum(v for v in vals if v is not None)
def denom(g):
    """End-of-month total receivables (principal + finance charges) used as the delinquency denominator."""
    if g.get('totrec_eom'): return g['totrec_eom']
    if g.get('totrec_eom_k'): return g['totrec_eom_k'] * 1000
    if g.get('prin_eom') and g.get('fcr_eom'):                  # WFN: principal + finance charge receivables
        return g['prin_eom'] + g['fcr_eom']
    if g.get('cur') is not None and g.get('d30') is not None:   # Citi: current + all buckets = total receivables
        return sum(g.get(k) or 0 for k in ('cur', 'd1', 'd30', 'd60', 'd90', 'd120', 'd150', 'd180'))
    return None
def per_month(g):
    v, c = {}, set()
    def put(k, x, calc=False):
        if x is None: return
        lo, hi = RANGES[k]
        if not (lo <= x <= hi): return
        v[k] = round(x, 4); (c.add(k) if calc else None)
    put('gco', g.get('gco_r')); put('nco', g.get('nco_r'))
    if g.get('nco_r') is None and g.get('gco_amt') is not None and g.get('rec_amt') is not None and g.get('prin_bom') and g.get('_nco_from_amounts'):
        put('nco', 100 * 12 * (g['gco_amt'] - g['rec_amt']) / g['prin_bom'], True)
    if g.get('nco_r') is None and g.get('gco_r') is not None and g.get('rec_r') is not None:
        put('nco', g['gco_r'] - g['rec_r'], True)
    put('mpr', g.get('mpr_r'))
    if 'mpr' not in v and g.get('prin_coll') and g.get('prin_bom') and g.get('prin_eom') and \
            abs(g['prin_eom'] / g['prin_bom'] - 1) <= 0.15:  # account additions/removals distort collections/BOP
        put('mpr', 100 * g['prin_coll'] / g['prin_bom'], True)
    put('yield_gross', g.get('yield_gross_r')); put('yield_net', g.get('yield_net_r')); put('xs', g.get('xs_r'))
    if g.get('prin_eom'): put('prin', g['prin_eom'] / 1e9)
    D = denom(g)
    b30 = _sum(g, ['d30', 'd60', 'd90', 'd120', 'd150', 'd180'])
    if b30 is None and g.get('d30plus') is not None: b30 = g['d30plus']
    b60 = _sum(g, ['d60', 'd90', 'd120', 'd150', 'd180'][:5]) if g.get('d60') is not None and g.get('d90') is not None and g.get('d120') is not None else None
    b90 = sum(g.get(k) or 0 for k in ('d90', 'd120', 'd150', 'd180')) if g.get('d90') is not None and g.get('d120') is not None else (g.get('d90plus'))
    p = lambda ks: sum(g[k] for k in ks if g.get(k) is not None) if all(g.get(k) is not None for k in ks[:2]) else None
    P30 = ['p30', 'p60', 'p90plus'] if g.get('p90plus') is not None and g.get('p90') is None else ['p30', 'p60', 'p90', 'p120', 'p150', 'p180']
    P60, P90 = P30[1:], P30[2:]
    # 30+
    if g.get('p30plus_r') is not None: put('dq30', g['p30plus_r'])
    elif g.get('p30') is not None and g.get('p60') is not None: put('dq30', p(P30), True)
    elif b30 is not None and D: put('dq30', 100 * b30 / D, True)
    # 60+
    if g.get('p60plus_r') is not None: put('dq60', g['p60plus_r'])
    elif g.get('p60') is not None and (g.get('p90') is not None or g.get('p90plus') is not None): put('dq60', p(P60), True)
    elif b60 is not None and D: put('dq60', 100 * b60 / D, True)
    # 90+
    if g.get('p90plus') is not None and g.get('p90') is None: put('dq90', g['p90plus'])
    elif g.get('p90') is not None and g.get('p120') is not None: put('dq90', p(P90), True)
    elif b90 is not None and D: put('dq90', 100 * b90 / D, True)
    raw = {'prin': g.get('prin_eom'), 'D': D, 'b30': b30, 'd30': g.get('d30'), 'd60': g.get('d60'), 'd90': g.get('d90'), 'gco_amt': g.get('gco_amt')}
    return v, c, raw
def rolls(rows):
    """rows: list of dicts with 'm' and 'raw' (sorted by month). Adds calculated roll rates in place."""
    idx = {r['m']: r for r in rows}
    def prev(m, k):
        y, mo = map(int, m.split('-')); mo -= k
        while mo <= 0: mo += 12; y -= 1
        return idx.get(f'{y:04d}-{mo:02d}')
    for r in rows:
        a, p1, p3 = r['raw'], prev(r['m'], 1), prev(r['m'], 3)
        def put(k, x):
            if x is None: return
            lo, hi = RANGES[k]
            if lo <= x <= hi: r['v'][k] = round(x, 3); r['c'].add(k)
        if p1 and p1['raw'].get('prin') and a.get('prin') and abs(a['prin'] / p1['raw']['prin'] - 1) > 0.15:
            r['roll_note'] = 'principal receivables changed >15% vs prior month (account additions/removals); roll rates not computed'
            continue
        if p1:
            b = p1['raw']
            if a['d30'] is not None and b['D'] and b['b30'] is not None and (b['D'] - b['b30']) > 0:
                put('roll_c30', 100 * a['d30'] / (b['D'] - b['b30']))
            if a['d60'] is not None and b['d30']: put('roll_30_60', 100 * a['d60'] / b['d30'])
            if a['d90'] is not None and b['d60']: put('roll_60_90', 100 * a['d90'] / b['d60'])
        if p3 and a['gco_amt'] is not None and p3['raw']['d90']:
            put('roll_90_co', 100 * a['gco_amt'] / p3['raw']['d90'])
