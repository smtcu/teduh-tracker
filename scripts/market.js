/* The Market page: NAPIC's recorded home sales. build_dashboard.py drops this
   file into docs/index.html; the figures are in docs/market.json, fetched the
   first time Market opens so the tracker pages stay as light as before.

   Agreed with her 8 Dec 2026 (see scripts/napic.py):
   - its own page, by area: KL and Johor Bahru by mukim, the rest by district;
   - "typical" is the median; RM psf is on built-up (landed) or the unit's own
     area (high-rise); quarters under 20 sales are drawn pale;
   - NAPIC's file holds far fewer sales from Q4 2024 on, so counts are not a
     trend -- said on the page, under the chart;
   - her projects appear only once she confirms a match. Each candidate shows
     its checks; her answer is a file in data/napic_resolved/ made on GitHub's
     new-file page (like Resolve), and the push rebuilds the site.
   - DOSM household income (scripts/dosm.py) is a section of this page and
     follows the area picker: KL and Johor Bahru mukims take their district's
     figure, since DOSM goes no finer. "Typical price / a year's income" uses
     the median-multiple bands (her call: keep them). Income is the newest
     survey not after the period picked, so 2024 prices meet 2024 income and
     the latest quarters say how far apart the two are. No parliament seats
     (her call): NAPIC sales cannot be placed in a seat. */
const MK = (() => {
  const $id = id => document.getElementById(id);
  const km = n => n === null || n === undefined ? '–' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'm' : Math.round(n / 1000) + 'k';
  const dmy = s => s ? s.slice(0, 10).split('-').reverse().join('.') : '';
  const BK = [['all', 'All homes'], ['high', 'High-rise'], ['landed', 'Landed'], ['low', 'Low-cost']];
  let D = null, loading = false, failed = false;
  const blank = () => ({ area: 'Kuala Lumpur|*', bk: 'all', per: 'latest', q: '', show: 30, cf: 'all', ct: '', cshow: 10, isort: 'r_all', idir: -1 });
  let S = blank();
  const label = (st, a) => a === '*' ? 'All of ' + st
    : st === 'Kuala Lumpur' && a !== 'KL City Centre' ? 'Mukim ' + a + ', KL' : a.replace(' · ', ' · Mukim ');

  function readHash() {
    S = blank();
    const i = location.hash.indexOf('?'); if (i < 0) return;
    const u = new URLSearchParams(location.hash.slice(i + 1));
    ['area', 'bk', 'per', 'q'].forEach(k => { if (u.get(k)) S[k] = u.get(k); });
  }
  function writeHash() {
    const u = new URLSearchParams();
    const b = blank();
    ['area', 'bk', 'per', 'q'].forEach(k => { if (S[k] && S[k] !== b[k]) u.set(k, S[k]); });
    const h = '#market' + (String(u) ? '?' + u : '');
    if (h !== location.hash) { history.replaceState(null, '', h); shownHash = h; }
  }

  function open() {
    if (D) { draw(); return; }
    const body = $id('mkbody');
    if (failed) { body.textContent = ''; body.appendChild(el('p', 'note', 'NAPIC’s figures could not be loaded. Reload the page to try again.')); return; }
    if (loading) return;
    loading = true;
    fetch('market.json?v=' + encodeURIComponent((DATA.napic || {}).v || ''), { credentials: 'same-origin' })
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(j => { D = j; loading = false; if (tracker === 'market') draw(); })
      .catch(() => { failed = true; loading = false; if (tracker === 'market') open(); });
  }

  /* ---------- layout, built once per open ---------- */
  function draw() {
    if (!D.stats[S.area]) S.area = 'Kuala Lumpur|*';
    if (!D.periods.some(p => p[0] === S.per)) S.per = 'latest';
    const body = $id('mkbody'); body.textContent = '';
    const src = D.source || {};
    $id('mksub').textContent = 'Recorded home sales from NAPIC’s open data (JPPH): Kuala Lumpur, Selangor, Putrajaya and Johor, '
      + D.quarters[0] + ' to ' + D.quarters[D.quarters.length - 1] + ' (' + nf(D.sales) + ' sales, newest ' + dmy(D.newest) + ').'
      + ' Resale and new homes together — NAPIC does not mark which. These are the prices homes changed hands at, not asking prices.'
      + (src.read ? ' File read ' + dmy(src.read) + '.' : '');
    body.appendChild(mine());
    body.appendChild(el('h3', '', 'Prices by area'));
    const ctl = el('div'); ctl.id = 'mkctl'; body.appendChild(ctl);
    const k = el('div', 'mkkpis'); k.id = 'mkkpis'; body.appendChild(k);
    body.appendChild(el('h3', '', 'Typical price per sq ft, by quarter'));
    body.appendChild(el('p', 'note', 'Median RM psf of built-up (landed) or unit area (high-rise). Pale bars have fewer than 20 sales: read them loosely.'));
    body.appendChild(el('div', 'mkwarn', 'NAPIC’s file holds far fewer sales from Q4 2024 onwards (about a quarter of the earlier count, in every state), so it seems to carry only part of the recent sales. Prices are still shown; the number of sales is not a trend to read.'));
    const sc = el('div', 'mkscroll'), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.id = 'mkchart'; svg.setAttribute('height', '230'); sc.appendChild(svg); body.appendChild(sc);
    const lg = el('div', 'mkleg');
    [['var(--blue)', '20 or more sales'], ['var(--track,#cde2fb)', 'fewer than 20']].forEach(([c, t]) => { const s = el('span'), i = el('i'); i.style.background = c; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    body.appendChild(lg);
    body.appendChild(el('h3', '', 'By home type'));
    const tn = el('p', 'note'); tn.id = 'mktypenote'; body.appendChild(tn);
    const ts = el('div', 'mkscroll'), tt = el('table'); tt.id = 'mktypes'; ts.appendChild(tt); body.appendChild(ts);
    if (D.income) { const ib = el('div'); ib.id = 'mkincome'; body.appendChild(ib); }
    body.appendChild(el('h3', '', 'Developments in this area'));
    body.appendChild(el('p', 'note', 'NAPIC’s own names, with at least 2 recorded sales. Most sold first.'));
    const q = el('input'); q.type = 'search'; q.placeholder = 'Search a development, e.g. Mont Kiara'; q.className = 'sgin'; q.value = S.q;
    q.style.maxWidth = '420px'; q.style.width = '100%'; q.style.marginBottom = '8px';
    q.oninput = () => { S.q = q.value.trim(); S.show = 30; writeHash(); schemes(); };
    body.appendChild(q);
    const ss = el('div', 'mkscroll'), st = el('table'); st.id = 'mkschemes'; ss.appendChild(st); body.appendChild(ss);
    const mb = el('button', 'mkmore'); mb.id = 'mkmore'; mb.hidden = true; body.appendChild(mb);
    body.appendChild(todo());
    controls(); figures();
  }
  function figures() { writeHash(); kpis(); chart(); types(); income(); schemes(); }

  function controls() {
    const h = $id('mkctl'); h.textContent = '';
    const row = el('div', 'mkctl'), s = el('select'); s.setAttribute('aria-label', 'Area');
    for (const [st, list] of Object.entries(D.areas)) {
      const g = document.createElement('optgroup'); g.label = st;
      ['*'].concat(st === 'Putrajaya' ? [] : list).forEach(a => { const o = el('option', '', label(st, a)); o.value = st + '|' + a; g.appendChild(o); });
      s.appendChild(g);
    }
    s.value = S.area; s.onchange = () => { S.area = s.value; S.show = 30; figures(); };
    row.appendChild(s); row.appendChild(chips(BK, 'bk')); h.appendChild(row);
    const r2 = el('div', 'mkctl'); r2.appendChild(chips(D.periods, 'per')); h.appendChild(r2);
  }
  function chips(list, k) {
    const box = el('div', 'mkchips');
    list.forEach(([v, t]) => {
      const b = el('button', 'mkchip' + (S[k] === v ? ' on' : ''), t);
      b.onclick = () => { S[k] = v; S.show = 30; controls(); figures(); };
      box.appendChild(b);
    });
    return box;
  }
  const cur = () => (D.stats[S.area] || {})[S.bk];
  function kpi(k, v, s) { const d = el('div', 'mkkpi'); d.appendChild(el('div', 'k', k)); d.appendChild(el('div', 'v' + (v.length > 14 ? ' long' : ''), v)); if (s) d.appendChild(el('div', 's', s)); return d; }
  function kpis() {
    const h = $id('mkkpis'); h.textContent = '';
    const c = cur(), p = c && c.per[S.per];
    if (!p) { h.appendChild(el('p', 'note', 'No recorded sales of this kind here in this period.')); return; }
    h.appendChild(kpi('Typical price', 'RM ' + km(p.p), 'median of ' + nf(p.n) + ' sales'));
    h.appendChild(kpi('Middle half', p.p25 ? km(p.p25) + ' – ' + km(p.p75) : '–', 'half of the sales fall in this range'));
    h.appendChild(kpi('Typical RM psf', p.psf ? 'RM ' + nf(p.psf) : '–', 'median price per sq ft'));
    const ty = p.types[0];
    h.appendChild(kpi('Most sold type', ty ? ty[0].replace(/ - .*? Storey/, '-storey').replace(' 1/2', '') : '–',
      ty ? nf(ty[1]) + ' sales, RM ' + km(ty[2]) + ' typical' : ''));
  }
  function chart() {
    const svg = $id('mkchart'); if (!svg) return; svg.textContent = '';
    const c = cur(); if (!c) return;
    const W = Math.max(svg.parentNode.clientWidth, 560), H = 230, L = 44, B = 30, T = 16;
    svg.setAttribute('width', W); svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const vals = c.trend.map(t => t[1]).filter(v => v); if (!vals.length) return;
    const max = Math.ceil(Math.max(...vals) / 100) * 100, n = D.quarters.length, bw = (W - L - 6) / n;
    const ns = 'http://www.w3.org/2000/svg', mk = (t, a) => { const e = document.createElementNS(ns, t); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
    for (let i = 0; i <= 4; i++) {
      const y = H - B - (H - B - T) * i / 4;
      mk('line', { x1: L, x2: W - 4, y1: y, y2: y, stroke: 'var(--grid,#d8d7cf)', 'stroke-width': 1 });
      mk('text', { x: L - 6, y: y + 4, 'text-anchor': 'end' }).textContent = nf(max * i / 4);
    }
    const cut = D.quarters.indexOf('2024 Q4');
    if (cut >= 0) {
      const x = L + cut * bw;
      mk('line', { x1: x, x2: x, y1: T - 8, y2: H - B, stroke: 'var(--orange)', 'stroke-dasharray': '3 3' });
      mk('text', { x: x + 4, y: T }).textContent = 'fewer records from here';
    }
    c.trend.forEach(([cnt, psf], i) => {
      const x = L + i * bw;
      if (psf) {
        const h = (H - B - T) * psf / max;
        const r = mk('rect', { x: x + bw * .14, y: H - B - h, width: bw * .72, height: h, rx: 2, fill: cnt >= 20 ? 'var(--blue)' : 'var(--track,#cde2fb)' });
        const t = document.createElementNS(ns, 'title'); t.textContent = `${D.quarters[i]}: RM ${nf(psf)} psf, ${nf(cnt)} sales`; r.appendChild(t);
      }
      if (D.quarters[i].endsWith('Q1')) mk('text', { x: x + bw / 2, y: H - B + 15, 'text-anchor': 'middle' }).textContent = D.quarters[i].slice(0, 4);
    });
  }
  function types() {
    const t = $id('mktypes'); t.textContent = '';
    const c = cur(), p = c && c.per[S.per];
    $id('mktypenote').textContent = (D.periods.find(x => x[0] === S.per) || ['', ''])[1] + '. Typical = median.';
    if (!p) return;
    const hr = el('tr'); [['Home type', 'l'], ['Sales'], ['Typical price'], ['Typical RM psf']].forEach(([x, k]) => hr.appendChild(el('th', k || '', x)));
    const th = el('thead'); th.appendChild(hr); t.appendChild(th);
    const tb = el('tbody');
    p.types.forEach(([ty, n, pr, psf]) => {
      const r = el('tr'); r.appendChild(el('td', 'l', ty)); r.appendChild(el('td', n < 20 ? 'thin' : '', nf(n)));
      r.appendChild(el('td', '', 'RM ' + nf(pr))); r.appendChild(el('td', '', psf ? nf(psf) : '–')); tb.appendChild(r);
    });
    t.appendChild(tb);
  }
  function schemes() {
    const t = $id('mkschemes'); if (!t) return; t.textContent = '';
    const [st, a] = S.area.split('|'), Q = S.q.toUpperCase();
    const keys = a === '*' ? D.areas[st].map(x => st + '|' + x) : [S.area];
    const rows = [];
    keys.forEach(k => (D.schemes[k] || []).forEach(r => {
      if (S.bk !== 'all' && r[1] !== S.bk) return;
      const p = r[5][S.per]; if (!p) return;
      if (Q && !r[0].includes(Q)) return;
      rows.push([r, p, k.split('|')[1]]);
    }));
    rows.sort((x, y) => y[1][0] - x[1][0] || x[0][0].localeCompare(y[0][0]));
    const hr = el('tr');
    [['Development (NAPIC name)', 'l'], ['Type', 'l hidem'], ['Sales'], ['Typical price'], ['RM psf'], ['Last sale', 'hidem']].forEach(([x, k]) => hr.appendChild(el('th', k || '', x)));
    const th = el('thead'); th.appendChild(hr); t.appendChild(th);
    const tb = el('tbody');
    rows.slice(0, S.show).forEach(([r, p, ar]) => {
      const tr = el('tr'), nm = el('td', 'l nm', r[0]);
      nm.appendChild(el('span', 'sm', (a === '*' ? label(st, ar) + ' · ' : '') + (r[3] === 'F' ? 'Freehold' : 'Leasehold')));
      tr.appendChild(nm); tr.appendChild(el('td', 'l hidem', r[2]));
      tr.appendChild(el('td', p[0] < 5 ? 'thin' : '', nf(p[0]))); tr.appendChild(el('td', '', 'RM ' + nf(p[1])));
      tr.appendChild(el('td', '', p[2] ? nf(p[2]) : '–')); tr.appendChild(el('td', 'hidem', dmy(r[4])));
      tb.appendChild(tr);
    });
    if (!rows.length) { const tr = el('tr'), td = el('td', 'l thin', 'None in this period.'); td.colSpan = 6; tr.appendChild(td); tb.appendChild(tr); }
    t.appendChild(tb);
    const m = $id('mkmore'); m.hidden = rows.length <= S.show;
    m.textContent = 'Show ' + Math.min(50, rows.length - S.show) + ' more of ' + nf(rows.length - S.show);
    m.onclick = () => { S.show += 50; schemes(); };
  }

  /* ---------- DOSM household income, for the area picked ---------- */
  const SHORT = { 'Kuala Lumpur': 'KL', 'Putrajaya': 'Putrajaya' };
  const band = r => r === null ? '' : r <= 3 ? 'ib1' : r <= 4 ? 'ib2' : r <= 5 ? 'ib3' : 'ib4';
  const r1 = r => r === null ? '–' : r.toFixed(1);
  const BANDN = { ib1: 'Affordable', ib2: 'Moderately unaffordable', ib3: 'Seriously unaffordable', ib4: 'Severely unaffordable' };
  function distOf(area) {                       // the DOSM district an area sits in; null = the whole state
    const [st, a] = area.split('|');
    if (st === 'Kuala Lumpur' || st === 'Putrajaya') return st + '|' + st;
    if (a === '*') return null;
    if (a.startsWith('Johor Bahru · ')) return 'Johor|Johor Bahru';
    return area;
  }
  function incomeYear(per) {                    // the newest survey not after the period
    const ys = D.income.years, y = per === 'latest' ? 9999 : parseInt(per, 10);
    const ok = ys.filter(x => +x <= y);
    return ok.length ? ok[ok.length - 1] : null;
  }
  function priceOf(dk, st, b) {                 // [sales, median] for a district (or the state) in the period
    if (dk) return ((D.districts[dk] || {})[b] || {})[S.per] || null;
    const p = ((D.stats[st + '|*'] || {})[b] || {}).per; const x = p && p[S.per];
    return x ? [x.n, x.p] : null;
  }
  function ratio(pr, inc) { return pr && inc && pr[0] >= 20 ? Math.round(pr[1] / (inc * 12) * 10) / 10 : null; }
  function chg(a, b) {
    if (!a || !b) return el('span', 'thin', '–');
    const p = (b / a - 1) * 100; return el('span', p >= 0 ? 'up' : 'dn', (p >= 0 ? '+' : '') + p.toFixed(1) + '%');
  }
  function income() {
    const box = $id('mkincome'); if (!box) return; box.textContent = '';
    const I = D.income, st = S.area.split('|')[0], dk = distOf(S.area), y = incomeYear(S.per);
    const perLabel = (D.periods.find(x => x[0] === S.per) || ['', ''])[1];
    const first = I.years[0];
    const rec = (dk ? I.districts[dk] : I.states[st]) || {}, now = y && rec[y] || {};
    const where = dk ? dk.split('|')[1] + (dk.split('|')[0] === dk.split('|')[1] ? '' : ' district') : 'all of ' + st;
    box.appendChild(el('h3', '', 'Household income and affordability'));
    const n = el('p', 'note');
    n.textContent = 'DOSM Household Income Survey (' + I.years.join(', ') + ') for ' + where + '.'
      + (S.area.includes('Johor Bahru · ') || (st === 'Kuala Lumpur' && !S.area.endsWith('|*')) ? ' DOSM goes no finer than the district, so every mukim here shows the same income.' : '')
      + (now.state_level ? ' DOSM has no ' + y + ' district row here; the state’s figure is used — the same area.' : '')
      + (y ? ' Prices: ' + perLabel + '; income: ' + y + ' survey.' + (S.per === 'latest' || +S.per > +y ? ' Incomes have risen since ' + y + ', so the ratios read a little high.' : '') : ' No survey before this period.')
      + (I.read ? ' Read from OpenDOSM ' + dmy(I.read) + '.' : '');
    box.appendChild(n);
    const k = el('div', 'mkkpis');
    const kk = (a, b, c, cls) => { const d = kpi(a, b, c); if (cls) d.classList.add(cls); k.appendChild(d); return d; };
    const sinceNode = el('div', 's');
    if (y && y !== first) { sinceNode.appendChild(document.createTextNode('since ' + first + ': ')); sinceNode.appendChild(chg((rec[first] || {}).median, now.median)); }
    else sinceNode.textContent = 'the first survey by district';
    const t1 = kk('Median household income' + (y ? ', ' + y : ''), now.median ? 'RM ' + nf(now.median) : '–', '');
    t1.querySelector('.s') ? t1.querySelector('.s').replaceWith(sinceNode) : t1.appendChild(sinceNode);
    kk('Mean household spending', now.spend ? 'RM ' + nf(now.spend) : '–', now.spend && now.mean ? Math.round(now.spend / now.mean * 100) + '% of mean income (RM ' + nf(now.mean) + ')' : 'not in this survey year');
    kk('Absolute poverty', now.poverty !== undefined ? now.poverty + '%' : '–', 'of households');
    [['all', 'Price ÷ income, all homes'], ['high', 'High-rise'], ['landed', 'Landed']].forEach(([b, t]) => {
      const pr = priceOf(dk, st, b), r = ratio(pr, now.median);
      kk(t, r === null ? '–' : r1(r) + '×', !pr ? 'no sales'
        : r === null ? 'RM ' + km(pr[1]) + ' typical · ' + nf(pr[0]) + ' sales' + (pr[0] < 20 ? ' (too few)' : '')
        : b !== 'all' ? BANDN[band(r)] + ' · RM ' + km(pr[1]) + ' typical · ' + nf(pr[0]) + ' sales'
        : BANDN[band(r)] + ': the typical home (RM ' + km(pr[1]) + ') costs ' + r1(r) + ' years of the median household’s whole income (RM '
          + nf(now.median * 12) + ' a year) · ' + nf(pr[0]) + ' sales', band(r));
    });
    box.appendChild(k);
    const bl = el('div', 'mkbands');
    [['ib1', '3.0 or under: affordable'], ['ib2', '3.1–4.0: moderately unaffordable'], ['ib3', '4.1–5.0: seriously unaffordable'], ['ib4', 'over 5.0: severely unaffordable']]
      .forEach(([c, t]) => bl.appendChild(el('span', c, t)));
    box.appendChild(bl);
    box.appendChild(el('p', 'note', 'Typical home price (NAPIC median) ÷ a year’s median household income (DOSM, × 12). Bands: the median multiple (Demographia), also used for Malaysia by Khazanah Research Institute. A ratio needs at least 20 sales.'));
    if (!y) return;
    // Every district, for comparison; tap one to move the page there.
    const rows = Object.entries(I.districts).map(([key, v]) => {
      const c = v[y] || {}, o = { key, st: key.split('|')[0], d: key.split('|')[1], inc: c.median || null, sl: !!c.state_level,
        ch: c.median && (v[first] || {}).median ? c.median / v[first].median : null };
      ['all', 'high', 'landed'].forEach(b => { const pr = priceOf(key, o.st, b); o['p_' + b] = pr ? pr[1] : null; o['n_' + b] = pr ? pr[0] : 0; o['r_' + b] = ratio(pr, o.inc); });
      return o;
    });
    const sk = S.isort, dir = S.idir;
    rows.sort((a, b) => { const x = a[sk], z = b[sk]; if (x === null) return 1; if (z === null) return -1; return (x > z ? 1 : x < z ? -1 : 0) * dir; });
    box.appendChild(el('h3', '', 'Every district · ' + perLabel));
    const t = el('table'); t.id = 'mkinc';
    const hr = el('tr');
    [['d', 'District', 'l'], ['inc', 'Income ' + y], ['ch', 'Since ' + first, 'hidem'], ['p_all', 'Typical price', 'hidem'], ['r_all', 'All homes'], ['r_high', 'High-rise'], ['r_landed', 'Landed'], ['n_all', 'Sales', 'hidem']]
      .forEach(([key, txt, cls]) => {
        const h = el('th', cls || '', txt + (key === sk ? (dir > 0 ? ' ▲' : ' ▼') : ''));
        h.onclick = () => { if (S.isort === key) S.idir = -S.idir; else { S.isort = key; S.idir = key === 'd' ? 1 : -1; } income(); };
        hr.appendChild(h);
      });
    const th = el('thead'); th.appendChild(hr); t.appendChild(th);
    const tb = el('tbody');
    rows.forEach(o => {
      const r = el('tr', o.key === dk ? 'isel' : ''); r.dataset.k = o.key;
      const nm = el('td', 'l', o.d); if (o.d !== o.st) nm.appendChild(el('span', 'sm', SHORT[o.st] || o.st)); r.appendChild(nm);
      r.appendChild(el('td', '', o.inc ? nf(o.inc) + (o.sl ? '*' : '') : '–'));
      const c = el('td', 'hidem'); c.appendChild(chg(o.ch ? 1 : null, o.ch)); r.appendChild(c);
      r.appendChild(el('td', 'hidem', o.p_all ? nf(o.p_all) : '–'));
      ['all', 'high', 'landed'].forEach(b => { const c = el('td', band(o['r_' + b]), r1(o['r_' + b])); if (o['r_' + b] !== null) c.title = BANDN[band(o['r_' + b])]; r.appendChild(c); });
      r.appendChild(el('td', o.n_all < 20 ? 'thin hidem' : 'hidem', nf(o.n_all)));
      r.onclick = () => {
        const [s2, d2] = o.key.split('|');
        S.area = s2 === d2 ? s2 + '|*' : s2 + '|' + (d2 === 'Johor Bahru' ? (D.areas.Johor.find(a => a.startsWith('Johor Bahru · ')) || '*') : d2);
        S.show = 30; controls(); figures(); $id('mkincome').scrollIntoView({ behavior: 'smooth' });
      };
      tb.appendChild(r);
    });
    t.appendChild(tb); const sc = el('div', 'mkscroll'); sc.appendChild(t); box.appendChild(sc);
    box.appendChild(el('p', 'note', 'Tap a heading to sort, a district to show it on this page (Johor Bahru opens its busiest mukim).'
      + (rows.some(o => o.sl) ? ' * the state’s figure: DOSM has no ' + y + ' district row for it.' : '')));
  }

  /* ---------- her projects: confirmed matches, and candidates to answer ---------- */
  const ghLink = (c, o, answer) => 'https://github.com/' + DATA.repo + '/new/main/data/napic_resolved?filename=' + encodeURIComponent(c.id)
    + '&value=' + encodeURIComponent(answer + '\ntracker=' + o.tracker + '\nproject=' + o.project + '\nnapic=' + c.napic + '\ndistrict=' + c.district + '\n');
  function mine() {
    const box = el('div'); box.id = 'mkmine';
    box.appendChild(el('h3', '', 'Your projects in NAPIC'));
    box.appendChild(el('p', 'note', 'Only matches you have confirmed. NAPIC lists a development once its sales are on record, so most new launches are not in it yet.'));
    if (!D.confirmed.length) box.appendChild(el('p', 'note', 'Nothing confirmed yet.'));
    else {
      const t = el('table'), hr = el('tr');
      [['Project', 'l'], ['NAPIC name', 'l hidem'], ['Sales'], ['Typical price'], ['RM psf'], ['Latest 4 quarters', 'hidem'], ['Last sale', 'hidem']].forEach(([x, k]) => hr.appendChild(el('th', k, x)));
      const th = el('thead'); th.appendChild(hr); t.appendChild(th); const tb = el('tbody');
      D.confirmed.forEach(c => {
        const r = el('tr'), pn = el('td', 'l nm', c.project);
        pn.appendChild(el('span', 'sm', c.tlabel + ' · ' + c.napic + ' · ' + c.district)); r.appendChild(pn);
        r.appendChild(el('td', 'l hidem', c.napic)); r.appendChild(el('td', '', nf(c.sales)));
        r.appendChild(el('td', '', c.median_price ? 'RM ' + nf(c.median_price) : '–'));
        r.appendChild(el('td', '', c.median_psf ? nf(c.median_psf) : '–'));
        r.appendChild(el('td', 'hidem', c.latest_sales ? nf(c.latest_sales) + ' at RM ' + km(c.latest_median_price) : 'none'));
        r.appendChild(el('td', 'hidem', dmy(c.last)));
        tb.appendChild(r);
      });
      t.appendChild(tb); const sc = el('div', 'mkscroll'); sc.appendChild(t); box.appendChild(sc);
      box.appendChild(el('p', 'note', 'Sales and typical price are every recorded sale since ' + D.quarters[0] + '.'));
    }
    if (D.toConfirm.length) {
      const j = el('a', 'mkjump', D.toConfirm.length + ' possible match' + (D.toConfirm.length === 1 ? '' : 'es') + ' to confirm \u2193');
      j.href = '#'; j.onclick = e => { e.preventDefault(); const t = $id('mktodo'); if (t) t.scrollIntoView({ behavior: 'smooth' }); };
      const pj = el('p', 'note'); pj.appendChild(j); box.appendChild(pj);
    }
    return box;
  }
  function todo() {
    const box = el('div'); box.id = 'mktodo';
    const todo = D.toConfirm;
    if (!todo.length) return box;
    const good = o => o.candidates[0].allpass;
    const h = el('h3', '', 'To confirm · ' + todo.length + ' project' + (todo.length === 1 ? '' : 's')); box.appendChild(h);
    box.appendChild(el('p', 'note', 'Found with your name and TEDUH’s registered name. ✓ = the check passes, ✗ = a reason to doubt it. A NAPIC name with more sales than the project has units, or sales before its APDL date, is usually the wider township or an older phase.'));
    const ctl = el('div', 'mkctl'), ch = el('div', 'mkchips');
    [['all', 'All (' + todo.length + ')'], ['good', 'All checks pass (' + todo.filter(good).length + ')'], ['doubt', 'Some checks fail (' + todo.filter(o => !good(o)).length + ')']].forEach(([k, t]) => {
      const b = el('button', 'mkchip' + (S.cf === k ? ' on' : ''), t); b.onclick = () => { S.cf = k; S.cshow = 10; redrawTodo(); }; ch.appendChild(b);
    });
    ctl.appendChild(ch);
    const ts = el('select'); ts.setAttribute('aria-label', 'Tracker');
    const o0 = el('option', '', 'All trackers'); o0.value = ''; ts.appendChild(o0);
    [...new Map(todo.map(o => [o.tracker, o.tlabel])).entries()].sort((a, b) => a[1].localeCompare(b[1]))
      .forEach(([k, l]) => { const o = el('option', '', l); o.value = k; ts.appendChild(o); });
    ts.value = S.ct; ts.onchange = () => { S.ct = ts.value; S.cshow = 10; redrawTodo(); };
    ctl.appendChild(ts); box.appendChild(ctl);
    const list = todo.filter(o => (S.cf === 'all' || (S.cf === 'good') === good(o)) && (!S.ct || o.tracker === S.ct));
    list.slice(0, S.cshow).forEach(o => {
      const d = el('div', 'mkcand'), ph = el('div');
      ph.appendChild(el('span', 'pn', o.project));
      ph.appendChild(el('span', 'pt', o.tlabel + ' · ' + o.codes + ' · TEDUH: ' + (o.registered.join(' / ') || '–') + (o.district ? ' · ' + o.district : '')));
      d.appendChild(ph);
      o.candidates.forEach(c => {
        const op = el('div', 'mkopt');
        op.appendChild(el('div', 'on', 'NAPIC: ' + c.napic));
        op.appendChild(el('div', 'fig', nf(c.sales) + ' sale' + (c.sales === 1 ? '' : 's') + ', ' + dmy(c.first) + ' to ' + dmy(c.last)
          + (c.median_price ? ' · typical RM ' + nf(c.median_price) : '') + ' · ' + c.district));
        const ul = el('ul', 'ticks'); c.ticks.forEach(([ok, txt]) => ul.appendChild(el('li', ok ? 'y' : 'n', txt))); op.appendChild(ul);
        const opts = el('div', 'mkopts');
        [['Same project', 'accept', 'yes'], ['Not this one', 'dismiss', '']].forEach(([t, ans, cls]) => {
          const a = el('a', cls, t); a.href = ghLink(c, o, ans); a.target = '_blank'; a.rel = 'noopener'; opts.appendChild(a);
        });
        opts.appendChild(el('span', 'mkhint', 'Opens GitHub — tap Commit there to confirm.'));
        op.appendChild(opts); d.appendChild(op);
      });
      box.appendChild(d);
    });
    if (list.length > S.cshow) {
      const m = el('button', 'mkmore', 'Show more (' + (list.length - S.cshow) + ' left)');
      m.onclick = () => { S.cshow += 20; redrawTodo(); }; box.appendChild(m);
    }
    return box;
  }
  function redrawTodo() { const o = $id('mktodo'); if (o) o.replaceWith(todo()); }

  return { open, readHash, resize: () => { if (D && tracker === 'market') chart(); } };
})();
