/* Credit card master trust panel (#trusts). Data: data/trusts.json (fetch_trusts.py, SEC EDGAR Form 10-D).
   Every point links to its source 10-D exhibit; calculated figures are marked "calc.". Never fills gaps. */
(function () {
  const root = document.getElementById('mtPanel');
  if (!root) return;
  const EMB = window.__TRUST_DATA__ || null;
  const CT = 'America/Chicago';
  let D = null, CH = [], SEL = null, AGG = true, YRS = 0;
  const POL = { gco: -1, nco: -1, dq30: -1, dq60: -1, dq90: -1, roll_c30: -1, roll_30_60: -1, roll_60_90: -1, roll_90_co: -1, mpr: 1, yield_gross: 0, yield_net: 0, xs: 1, prin: 0 };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const num = (v, d) => v == null || isNaN(v) ? '–' : v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmtV = (met, v) => met === 'prin' ? '$' + num(v, 1) + 'bn' : num(v, 2) + '%';
  const mlabel = m => { const [y, mo] = m.split('-').map(Number); return new Date(Date.UTC(y, mo - 1, 1)).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' }); };
  const mms = m => { const [y, mo] = m.split('-').map(Number); return Date.UTC(y, mo - 1, 15); };
  const shift = (m, k) => { let [y, mo] = m.split('-').map(Number); mo -= k; while (mo <= 0) { mo += 12; y--; } return `${y}-${String(mo).padStart(2, '0')}`; };
  const exURL = (t, acc, ex) => `https://www.sec.gov/Archives/edgar/data/${t.cik}/${acc.replace(/-/g, '')}/${ex}`;
  const idxURL = (t, acc) => `https://www.sec.gov/Archives/edgar/data/${t.cik}/${acc.replace(/-/g, '')}/${acc}-index.htm`;
  const chg = (met, a, b) => { if (a == null || b == null) return null; return met === 'prin' ? 100 * (a / b - 1) : 100 * (a - b); };
  const fmtChg = (met, c) => c == null ? '–' : (c > 0 ? '+' : c < 0 ? '−' : '±') + (met === 'prin' ? num(Math.abs(c), 1) + '%' : num(Math.abs(c), 0) + 'bp');
  const cls = (met, c) => c == null || Math.abs(c) < 1e-9 ? 'na' : POL[met] === 0 ? 'neu' : (c > 0) === (POL[met] > 0) ? 'good' : 'bad';

  function byMonth(key) {
    if (!byMonth.c) byMonth.c = {};
    if (!byMonth.c[key]) { const o = {}; (D.rows[key] || []).forEach(r => o[r[0]] = r); byMonth.c[key] = o; }
    return byMonth.c[key];
  }
  function cutoff() { if (!YRS) return -Infinity; const d = new Date(); d.setFullYear(d.getFullYear() - YRS); return d.getTime(); }

  function controls() {
    const chips = D.trusts.map(t => `<button class="mtchip${SEL.has(t.key) ? '' : ' off'}" data-k="${t.key}" title="${esc(t.name)} · ${mlabel(t.first)}–${mlabel(t.last)}${t.active ? '' : ' · no longer reporting'}"><i style="background:${t.color}"></i>${esc(t.short)}${t.active ? '' : ' <span class="mtend">ended</span>'}</button>`).join('');
    return `<div class="mtctl"><div class="mtchips">${chips}<button class="mtchip agg${AGG ? '' : ' off'}" data-k="__agg" title="Calculated: principal-receivables-weighted average of the trusts reporting the metric that month"><i class="aggsw"></i>Aggregate (calc.)</button>
      <button class="mtall" data-a="all">All</button><button class="mtall" data-a="none">None</button></div>
      <div class="range mtrange">${[[5, '5Y'], [10, '10Y'], [0, 'Max']].map(([y, l]) => `<button data-y="${y}" class="${YRS === y ? 'on' : ''}">${l}</button>`).join('')}</div></div>`;
  }

  function latestTable() {
    const ts = D.trusts;
    const aggLast = Math.min(...ts.filter(t => t.active).map(t => mms(t.last)));
    let h = `<table class="summary mtlatest"><thead><tr><th>Metric</th>${ts.map(t => `<th class="r" title="${esc(t.name)}"><i class="sw" style="background:${t.color}"></i>${esc(t.short)}<span class="sub">${mlabel(t.last)}${t.active ? '' : (t.end_label ? ' · last parsed' : ' · final')}</span></th>`).join('')}<th class="r">Aggregate<span class="sub">calc., wtd</span></th></tr></thead><tbody>`;
    let grp = null;
    for (const M of D.metrics) {
      if (M.group !== grp) { grp = M.group; h += `<tr class="grp"><td colspan="${ts.length + 2}">${esc(grp)}</td></tr>`; }
      h += `<tr><td title="${esc(M.definition)}">${esc(M.label)}${M.id.startsWith('roll') ? ' <span class="mtc">calc.</span>' : ''}</td>`;
      for (const t of ts) {
        const bm = byMonth(t.key); const r = bm[t.last];
        const v = r && r[4][M.id];
        if (v == null) { h += `<td class="r na" title="not reported / not derivable for ${esc(t.short)} in ${mlabel(t.last)}">n/a</td>`; continue; }
        const calc = r[5].includes(M.id);
        const p1 = bm[shift(t.last, 1)], p12 = bm[shift(t.last, 12)];
        const c1 = chg(M.id, v, p1 && p1[4][M.id]), c12 = chg(M.id, v, p12 && p12[4][M.id]);
        const tip = `${t.short} · ${mlabel(t.last)} · ${calc ? 'CALCULATED from reported figures' : 'as reported'} · 10-D filed ${r[1]} (${r[2]}). MoM/YoY changes are calculated.`;
        h += `<td class="r" title="${esc(tip)}"><a href='${exURL(t, r[2], r[3])}' target='_blank' rel='noopener' class='b'>${fmtV(M.id, v)}</a>${calc ? '<sup class="mtc">c</sup>' : ''}<span class="mtd"><b class="${cls(M.id, c1)}">${fmtChg(M.id, c1)}</b> · <b class="${cls(M.id, c12)}">${fmtChg(M.id, c12)}</b></span></td>`;
      }
      const ap = (D.agg[M.id] || []).filter(p => mms(p[0]) <= aggLast);
      const a = ap[ap.length - 1];
      if (!a) h += '<td class="r na">–</td>';
      else {
        const am = {}; (D.agg[M.id] || []).forEach(p => am[p[0]] = p);
        const c1 = chg(M.id, a[1], am[shift(a[0], 1)] && am[shift(a[0], 1)][1]), c12 = chg(M.id, a[1], am[shift(a[0], 12)] && am[shift(a[0], 12)][1]);
        h += `<td class="r" title="${esc(`CALCULATED: ${M.id === 'prin' ? 'sum' : 'principal-receivables-weighted average'} of ${a[2].length} trusts (${a[2].join(', ')}), ${mlabel(a[0])}. Composition changes move the aggregate.`)}"><span class="b">${fmtV(M.id, a[1])}</span><sup class="mtc">c</sup><span class="mtd"><b class="${cls(M.id, c1)}">${fmtChg(M.id, c1)}</b> · <b class="${cls(M.id, c12)}">${fmtChg(M.id, c12)}</b></span></td>`;
      }
      h += '</tr>';
    }
    h += '</tbody></table>';
    return h;
  }

  function coverage() {
    const mets = D.metrics.map(m => m.id);
    const lab = Object.fromEntries(D.metrics.map(m => [m.id, m.label]));
    const rows = D.trusts.map(t => {
      const miss = mets.filter(m => !t.avail[m]);
      const part = mets.filter(m => t.avail[m] && (t.avail[m][0] > t.first));
      return `<tr><td><i class="sw" style="background:${t.color}"></i><b>${esc(t.short)}</b><div class="mtsub">${esc(t.name)} · <a href='https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${t.cik}&type=10-D&dateb=&owner=include&count=40' target='_blank' rel='noopener'>CIK ${t.cik}</a></div></td>
        <td>${mlabel(t.first)} – ${mlabel(t.last)}<div class="mtsub">${t.n} monthly reports${t.active ? '' : ' · <b class="bad">no longer reporting</b>'}${t.gaps.length ? ` · gaps (not filled): ${t.gaps.map(g => g.split('..').map(mlabel).join('–')).join(', ')}` : ''}${t.end_label ? ` · ${esc(t.end_label)}` : ''}</div></td>
        <td class="wrap">${miss.length ? `<b>Not available:</b> ${miss.map(m => lab[m]).join(', ')}` : 'All metrics'}${part.length ? `<div class="mtsub">Starts later: ${part.map(m => `${lab[m]} (${mlabel(t.avail[m][0])})`).join(', ')}</div>` : ''}${t.notes.length ? `<ul>${t.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}</td></tr>`;
    }).join('');
    return `<table class="summary mtcov"><thead><tr><th>Trust</th><th>Coverage</th><th>Metrics, flags and caveats</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function method() {
    const defs = D.metrics.map(m => `<li><b>${esc(m.label)}</b>: ${esc(m.definition)}</li>`).join('');
    const log = (D.log || []).filter(l => !/using statement period$/.test(l));
    return `<div class="note method"><b>Source.</b> ${esc(D.source)}. Each trust-month links to the 10-D exhibit it was read from (click a value in the table or a point in a chart). Figures are as reported unless marked <span class="mtc">calc.</span>; month-over-month and year-over-year changes, roll rates and the aggregate are always calculated. Months are the servicer report's monthly period (Citi: due period ending ~26th–28th).
      <br><b>Aggregate.</b> Principal-receivables-weighted average across the trusts reporting that metric in that month (weights = each trust's end-of-month principal receivables; principal receivables line = sum). At least two trusts are required. Trusts enter and leave (Dryrock 2012, Synchrony SYCIT 2018, Synchrony CCMNT ends Apr 2023, Discover ends Nov 2025), and issuer definitions differ, so read level shifts in the aggregate with the coverage table.
      <br><b>Roll rates</b> need dollar delinquency buckets in consecutive months; they are skipped when a trust's principal receivables move by more than 15% in a month (account additions/removals). Bucket boundaries differ (e.g. Citi, AmEx, Barclays and Bread report 31–60/61–90/91–120 days; Citi used 35–64/65–94… days before 2016).
      <ul class="mtdefs">${defs}</ul>
      ${log.length ? `<details><summary>Validation log (${log.length} items: fields dropped by consistency checks, re-dated or superseded filings)</summary><ul>${log.map(l => `<li>${esc(l)}</li>`).join('')}</ul></details>` : ''}
      <div class="mtsub">EDGAR is checked at most once a day (new 10-Ds land around the 15th); last check ${D.last_edgar_check_utc ? new Date(D.last_edgar_check_utc).toLocaleString('en-US', { timeZone: CT, month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' }) + ' CT' : 'n/a'}.</div></div>`;
  }

  function buildCharts() {
    CH.forEach(c => c.chart.destroy()); CH = [];
    const grid = root.querySelector('.mtgrid'); grid.innerHTML = '';
    const tmap = Object.fromEntries(D.trusts.map(t => [t.key, t]));
    for (const M of D.metrics) {
      const card = document.createElement('div'); card.className = 'card';
      const calcAll = M.id.startsWith('roll');
      card.innerHTML = `<h3>${esc(M.label)}${M.unit === '%' ? ' (%)' : ' ($bn)'}${calcAll ? ' <span class="mtc">calc.</span>' : ''}</h3><div class="latest mtnote">${esc(M.definition)}</div><div class="cv"><canvas></canvas></div>`;
      grid.appendChild(card);
      const ds = D.trusts.map(t => ({
        label: t.short, _k: t.key, borderColor: t.color, backgroundColor: t.color, borderWidth: 1.4, pointRadius: 0, pointHoverRadius: 3, tension: 0, spanGaps: false,
        _full: (D.rows[t.key] || []).filter(r => r[4][M.id] != null).map(r => ({ x: mms(r[0]), y: r[4][M.id], m: r[0], u: exURL(t, r[2], r[3]), fd: r[1], c: r[5].includes(M.id) })),
      }));
      // break lines across missing months instead of drawing through gaps
      ds.forEach(d => { const out = []; d._full.forEach((p, i) => { if (i && shift(p.m, 1) !== d._full[i - 1].m) out.push({ x: p.x - 1, y: null }); out.push(p); }); d._full = out; });
      const ag = (D.agg[M.id] || []).map(p => ({ x: mms(p[0]), y: p[1], m: p[0], n: p[2] }));
      ds.push({ label: 'Aggregate (calc.)', _k: '__agg', borderColor: '#e6ebf4', backgroundColor: '#e6ebf4', borderDash: [5, 3], borderWidth: 2, pointRadius: 0, pointHoverRadius: 3, tension: 0, _full: ag });
      const chart = new Chart(card.querySelector('canvas'), {
        type: 'line', data: { datasets: ds },
        options: {
          responsive: true, maintainAspectRatio: false, animation: false, parsing: false, normalized: true,
          interaction: { mode: 'nearest', axis: 'x', intersect: false },
          onClick: (e, els) => { const el = els && els[0]; if (!el) return; const p = chart.data.datasets[el.datasetIndex].data[el.index]; if (p && p.u) window.open(p.u, '_blank', 'noopener'); },
          plugins: {
            legend: { display: false }, decimation: { enabled: false },
            tooltip: { callbacks: {
              title: items => items.length ? mlabel(items[0].raw.m || '2000-01') : '',
              label: c => { const p = c.raw; if (c.dataset._k === '__agg') return `Aggregate: ${fmtV(M.id, p.y)} (calc., ${p.n.length} trusts)`; return `${c.dataset.label}: ${fmtV(M.id, p.y)}${p.c || calcAll ? ' (calc.)' : ''} · 10-D filed ${p.fd}`; },
              footer: () => 'Click a point to open its 10-D exhibit' } },
          },
          scales: { x: { type: 'time', grid: { display: false }, ticks: { maxTicksLimit: 8 } }, y: { grid: { color: '#1f2a3e' }, ticks: { maxTicksLimit: 7 } } },
        },
      });
      CH.push({ chart, M });
    }
    applySel();
  }

  function applySel() {
    const cut = cutoff();
    CH.forEach(({ chart }) => {
      chart.data.datasets.forEach(d => {
        const on = d._k === '__agg' ? AGG : SEL.has(d._k);
        d.hidden = !on;
        d.data = d._full.filter(p => p.x >= cut);
      });
      const firsts = chart.data.datasets.filter(d => !d.hidden && d._full.length).map(d => d._full[0].x);
      chart.options.scales.x.min = isFinite(cut) ? cut : (firsts.length ? Math.min(...firsts) : undefined);
      chart.options.scales.x.max = Date.now();
      chart.update('none');
    });
    root.querySelectorAll('.mtchip').forEach(b => b.classList.toggle('off', b.dataset.k === '__agg' ? !AGG : !SEL.has(b.dataset.k)));
    root.querySelectorAll('.mtrange button').forEach(b => b.classList.toggle('on', +b.dataset.y === YRS));
  }

  function render() {
    if (!D || !D.trusts || !D.trusts.length) { root.innerHTML = '<div class="note bad">Master trust data (data/trusts.json) unavailable. Run fetch_trusts.py.</div>'; return; }
    SEL = SEL || new Set(D.trusts.map(t => t.key));
    const latest = D.trusts.filter(t => t.active).map(t => t.last).sort().pop();
    root.innerHTML = `<div class="almeta">${D.trusts.length} trusts · monthly 10-D servicer reports from SEC EDGAR, ${mlabel(D.trusts.map(t => t.first).sort()[0])} – ${mlabel(latest)} · values link to the filing · <span class="mtc">calc.</span> / <sup class="mtc">c</sup> = calculated from reported figures · table cells show the latest month with MoM · YoY change (calculated; bp for rates, % for receivables)</div>
      <div class="sub"><h3 class="subh">Latest month by trust <span class="hint">hover a cell for basis and filing; click a value to open the 10-D exhibit</span></h3><div class="card wide tblcard">${latestTable()}</div></div>
      <div class="sub"><h3 class="subh">Long-term trends <span class="hint">all trusts overlaid; toggle trusts below; dashed = principal-weighted aggregate (calc.)</span></h3>${controls()}<div class="grid c2 mtgrid"></div></div>
      <div class="sub"><h3 class="subh">Coverage &amp; caveats</h3><div class="card wide tblcard">${coverage()}</div>${method()}</div>`;
    root.querySelector('.mtctl').addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.k === '__agg') AGG = !AGG;
      else if (b.dataset.k) { SEL.has(b.dataset.k) ? SEL.delete(b.dataset.k) : SEL.add(b.dataset.k); }
      else if (b.dataset.a) { SEL = b.dataset.a === 'all' ? new Set(D.trusts.map(t => t.key)) : new Set(); }
      else if (b.dataset.y != null) YRS = +b.dataset.y;
      applySel();
    });
    buildCharts();
  }

  async function load() {
    if (EMB) { D = EMB; render(); return; }
    try { const r = await fetch('data/trusts.json?t=' + Date.now(), { cache: 'no-store' }); D = r.ok ? await r.json() : null; } catch (e) { D = null; }
    byMonth.c = null; render();
  }
  load();
})();
