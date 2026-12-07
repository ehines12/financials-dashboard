"""Text extraction for Form 10-D servicer reports: HTML -> text, label/number search."""
import re, html as H
def h2t(s):
    s=re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>','',s)
    s=re.sub(r'(?i)</t[dh]\s*>',' | ',s)
    s=re.sub(r'(?i)<br\s*/?>|</tr\s*>|</p\s*>|</div\s*>|</h\d>|</li>','\n',s)
    s=re.sub(r'<[^>]+>','',s)
    s=H.unescape(s).replace('\xa0',' ').replace('\u200b','')
    out=[]
    for l in s.split('\n'):
        l=re.sub(r'[ \t]+',' ',l)
        l=re.sub(r'(\|\s*)+\|','|',l)
        l=re.sub(r'\s*\|\s*',' | ',l).strip(' |')
        if l: out.append(l)
    return '\n'.join(out)

NUM = r'\(?-?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?'
def flat(text):
    F = ' ~ '.join(l.strip() for l in text.split('\n') if l.strip())
    # re-join labels that the source HTML split across cells/lines (word ~ word), keep numbers separated
    F = re.sub(r'(?<=[A-Za-z:,)\-]) ~ (?=[A-Za-z(])', ' ', F)
    return re.sub(r'(?<=\d) ~ (?=days\b)', ' ', F, flags=re.I)
def _tok(s):
    neg = s.startswith('(') and s.endswith(')')
    v = float(re.sub(r'[^\d.]', '', s))
    return -v if neg else v
def find(F, label, kind='pct', start=0, gap=260, after=None):
    """First number after label. kind: pct (number followed by %), usd (dollar amount: has comma/decimal,
    preferring one preceded by $ if dollar_sign), any. Returns (value, pos) or (None, -1)."""
    if after:
        m0 = re.search(after, F[start:], re.I | re.S)
        if not m0: return None, -1
        start += m0.end()
    label = label.replace(r'\s*~\s*', r'\s*~?\s*')
    m = re.search(label, F[start:], re.I | re.S)
    if not m: return None, -1
    p = start + m.end()
    seg = F[p:p + gap]
    nth = 1
    if '#' in kind: kind, nth = kind.split('#'); nth = int(nth)
    if kind == 'pct':
        mm = re.search(r'(?<![\w.,])(-?\(?\d{1,3}(?:\.\d+)?\)?)\s*(?:~\s*|\|\s*)?%', seg)
    elif kind == 'usd$':
        mm = re.search(r'\$\s*(?:~\s*|\|\s*)?(\(?\d{1,3}(?:,\d{3})*(?:\.\d+)?\)?)', seg)
    elif kind == 'usd':
        mm = re.search(r'(?<![\w.,%-])\$?\s?(\(?\d{1,3}(?:,\d{3})+(?:\.\d+)?\)?|\(?\d+\.\d{2}\)?|0)(?![\d%.]|\s*~?\s*%|\s?days)', seg)
    else:
        mm = re.search(r'(?<![\w.,])(-?\(?\d[\d,]*(?:\.\d+)?\)?)', seg)
    if not mm: return None, -1
    for _ in range(nth - 1):
        q = mm.end()
        mm = re.compile(mm.re.pattern).search(seg, q)
        if not mm: return None, -1
    try: return _tok(mm.group(1)), p + mm.end()
    except ValueError: return None, -1
def grab(F, spec):
    """spec: dict field -> list of (label_regex, kind[, after_regex]) alternatives"""
    out, src = {}, {}
    for k, alts in spec.items():
        for a in alts:
            lab, kind = a[0], a[1]
            after = a[2] if len(a) > 2 else None
            v, p = find(F, lab, kind, after=after)
            if v is not None:
                out[k] = v; break
    return out

MONTHS = {m: i for i, m in enumerate(['january','february','march','april','may','june','july','august','september','october','november','december'], 1)}
def period_from_text(F):
    pats = [r'(?:Month Ending|Due Period Ending|Monthly Period Ending|MONTHLY PERIOD ENDING|Record Date|Monthly Period Ending Date):?\s*[~|]?\s*(?P<mon>[A-Za-z]+)\s+(?P<d>\d{1,2}),\s*(?P<y>\d{4})',
            r'MONTHLY PERIOD:\s*[~|]?\s*(?P<mon>[A-Za-z]+),?\s+(?P<y>\d{4})',
            r'Monthly Period Ending:?\s*[~|]?\s*(?P<mm>\d{1,2})/(?P<d>\d{1,2})/(?P<y>\d{4})']
    best = None
    for p in pats:
        m = re.search(p, F, re.I)
        if not m: continue
        gd = m.groupdict()
        mo = MONTHS.get((gd.get('mon') or '').lower()) or (int(gd['mm']) if gd.get('mm') else None)
        if not mo: continue
        if best is None or m.start() < best[0]: best = (m.start(), f"{int(gd['y']):04d}-{mo:02d}")
    return best[1] if best else None
