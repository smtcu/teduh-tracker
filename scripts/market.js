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
     figure, since DOSM goes no finer. It shows income (median and mean),
     spending, poverty, and where the area's median household sits: the per
     cent of households in Malaysia and in its state it out-earns, with the
     B40 / M40 / T20 band that puts it in -- and the state's households split
     by Malaysia's lines. Exact figures only (DOSM's percentiles); a
     district's own B40 / M40 / T20 split is not published and not
     estimated. Her calls, 10 Dec 2026, in place of the "typical price / a
     year's income" ratio shown from 8 Dec. Income is the newest
     survey not after the period picked. No parliament seats (her call):
     NAPIC sales cannot be placed in a seat.
   - her call, 10 Dec 2026: the area can also be picked on a map (plain
     outlines from the Map page's docs/map-areas.json, loaded through
     MAP.outlines() so they come down once). The list stays; the map follows it.
     Klang Valley | Johor only moves the map.
   - her calls, 14 Dec 2026: the small map zooms into the area picked (by the
     list, a tap or the search), with Zoom out and Klang Valley | Johor to go
     back; and the search box at the top of the site searches this page while
     it is open (search()): areas, her projects (each opens the area it is in,
     from the Map page's pin, in market.json "places") and NAPIC's
     developments (opens the area with the list narrowed to it). */
const MK = (() => {
  const $id = id => document.getElementById(id);
  const km = n => n === null || n === undefined ? '–' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'm' : Math.round(n / 1000) + 'k';
  const dmy = s => s ? s.slice(0, 10).split('-').reverse().join('.') : '';
  const BK = [['all', 'All homes'], ['high', 'High-rise'], ['landed', 'Landed'], ['low', 'Low-cost']];
  let D = null, loading = false, failed = false;
  const blank = () => ({ area: 'Kuala Lumpur|*', bk: 'all', per: 'latest', q: '', show: 30, cf: 'all', ct: '', cshow: 10, isort: 'inc', idir: -1 });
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
    const ph = el('h3', '', 'Prices by area'); ph.id = 'mkareah'; body.appendChild(ph);
    const ctl = el('div'); ctl.id = 'mkctl'; body.appendChild(ctl);
    body.appendChild(pickerBox());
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
    const dh = el('h3', '', 'Developments in this area'); dh.id = 'mkdevh'; body.appendChild(dh);
    body.appendChild(el('p', 'note', 'NAPIC’s own names, with at least 2 recorded sales. Most sold first.'));
    const q = el('input'); q.type = 'search'; q.placeholder = 'Search a development, e.g. Mont Kiara'; q.className = 'sgin'; q.value = S.q; q.id = 'mkq';
    q.style.maxWidth = '420px'; q.style.width = '100%'; q.style.marginBottom = '8px';
    q.oninput = () => { S.q = q.value.trim(); S.show = 30; writeHash(); schemes(); };
    body.appendChild(q);
    const ss = el('div', 'mkscroll'), st = el('table'); st.id = 'mkschemes'; ss.appendChild(st); body.appendChild(ss);
    const mb = el('button', 'mkmore'); mb.id = 'mkmore'; mb.hidden = true; body.appendChild(mb);
    body.appendChild(todo());
    controls(); figures(); picker();
  }
  function figures() { writeHash(); kpis(); chart(); types(); income(); schemes(); pickerShow(); }

  /* ---------- the area picker map ---------- */
  let pm = null, pmLayer = null, pmRegion = null, pmFor = null, pmZoomed = false;
  // Klang Valley | Johor are the Map page's (MAP.REGIONS): each opens on where
  // the projects are, the rest a zoom out away.
  const pickKey = k => k.startsWith('Putrajaya|') ? 'Putrajaya|*' : k;   // Putrajaya is one area
  function pickerBox() {
    const box = el('div', 'mkmapbox'); box.id = 'mkmapbox'; box.hidden = true;
    const top = el('div', 'mkmaptop'); top.id = 'mkmaptop';
    const m = el('div'); m.id = 'mkmap';
    box.appendChild(top); box.appendChild(m);
    return box;
  }
  function pmStyle(f) {
    const k = f.properties.key, on = pickKey(k) === S.area || S.area === k.split('|')[0] + '|*';
    return on ? { color: '#111827', weight: 2, fillColor: '#2a78d6', fillOpacity: .55 }
              : { color: '#8a94a3', weight: 1, fillColor: '#dfe6ef', fillOpacity: .75 };
  }
  function picker() {
    if (pm) { pm.remove(); pm = null; }
    if (typeof MAP === 'undefined' || !MAP.outlines || !DATA.map) return;
    MAP.outlines().then(A => {
      const host = $id('mkmap');
      if (!host || pm || tracker !== 'market') return;
      $id('mkmapbox').hidden = false;
      // On a phone one finger keeps scrolling the page; + and - zoom.
      const touch = matchMedia('(pointer: coarse)').matches;
      pm = L.map(host, { scrollWheelZoom: false, dragging: !touch, touchZoom: !touch, doubleClickZoom: false,
                         boxZoom: false, keyboard: false, zoomSnap: .25 });
      pm.attributionControl.setPrefix(false).addAttribution('Areas: <a href="https://www.geoboundaries.org" target="_blank" rel="noopener">geoBoundaries</a>');
      pmLayer = L.geoJSON(A.geo, { style: pmStyle, onEachFeature: (f, lyr) => {
        const k = f.properties.key, [st, a] = k.split('|');
        lyr.bindTooltip(st === 'Putrajaya' ? 'Putrajaya' : label(st, a), { sticky: !touch, direction: 'top' });
        lyr.on('click', () => { S.area = pickKey(k); S.show = 30; controls(); figures(); });
        lyr.on('mouseover', () => lyr.setStyle({ weight: 2.5, color: '#111827' }));
        lyr.on('mouseout', () => pmLayer.resetStyle(lyr));
      } }).addTo(pm);
      pmRegion = pmFor = null; pickerShow();
    }, () => {});
  }
  function fitRegion() {
    const [, , , core] = MAP.REGIONS.find(r => r[0] === pmRegion);
    const ls = pmLayer.getLayers().filter(l => core(l.feature.properties.key));
    if (ls.length) pm.fitBounds(L.featureGroup(ls).getBounds(), { padding: [8, 8], animate: false });
    pmZoomed = false;
  }
  /* A new pick, however it was made, is zoomed into: its neighbours stay at
     the edges for the next tap, and Zoom out goes back to the region. */
  function fitPick() {
    const ls = pmLayer.getLayers().filter(l => pmStyle(l.feature).weight === 2);
    if (!ls.length) { fitRegion(); return; }
    pm.fitBounds(L.featureGroup(ls).getBounds(), { padding: [28, 28], maxZoom: 12, animate: false });
    pmZoomed = true;
  }
  function pickerShow() {
    if (!pm || !pmLayer) return;
    pmLayer.setStyle(pmStyle);
    pmLayer.eachLayer(l => { if (pmStyle(l.feature).weight === 2) l.bringToFront(); });
    if (pmFor !== S.area) { pmFor = S.area; pmRegion = MAP.regionOf(S.area); pm.invalidateSize(); fitPick(); }
    const top = $id('mkmaptop'); top.textContent = '';
    top.appendChild(el('span', '', pmZoomed ? 'Tap a neighbouring area, or' : 'Or tap an area on the map'));
    const box = el('div', 'mkchips');
    if (pmZoomed) {
      const z = el('button', 'mkchip', 'Zoom out');
      z.onclick = () => { fitRegion(); pickerShow(); };
      box.appendChild(z);
    }
    MAP.REGIONS.forEach(([k, t]) => {
      const b = el('button', 'mkchip' + (pmRegion === k && !pmZoomed ? ' on' : ''), t);
      b.onclick = () => { pmRegion = k; fitRegion(); pickerShow(); };
      box.appendChild(b);
    });
    top.appendChild(box);
  }

  /* ---------- the search box at the top of the site, while Market is open ---------- */
  const norm = x => String(x || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/['’`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  function score(text, q) {
    const t = norm(text); if (!t || !q) return null;
    return t === q ? 0 : t.startsWith(q) ? 1 : (' ' + t).includes(' ' + q) ? 2 : t.includes(q) ? 3 : null;
  }
  const best = (q, ...xs) => xs.reduce((b, x) => { const v = score(x, q); return v != null && (b == null || v < b) ? v : b; }, null);
  const areaName = k => { const [st, a] = pickKey(k).split('|'); return label(st, a); };
  function search(raw) {
    if (!D) return null;
    const q = norm(raw); if (q.length < 2) return [];
    const take = (xs, n) => xs.filter(h => h.sc != null).sort((a, b) => a.sc - b.sc || a.n.localeCompare(b.n)).slice(0, n);
    const areas = [];
    for (const [st, list] of Object.entries(D.areas)) {
      areas.push({ sc: best(q, st, 'All of ' + st), n: 'All of ' + st, d: 'State · its prices, and income', go: () => goArea(st + '|*') });
      if (st !== 'Putrajaya') list.forEach(a => areas.push({ sc: best(q, a, a.split(' · ').pop()), n: label(st, a),
        d: (st === 'Kuala Lumpur' || a.includes(' · ') ? 'Mukim' : 'District') + ' · ' + st, go: () => goArea(st + '|' + a) }));
    }
    const mine = (D.places || []).map(([n, t, k, tl]) => ({ sc: best(q, n, t), n, k,
      d: 'Your project · ' + tl + ' · ' + (k.endsWith('|*') ? 'no map pin yet, so all of ' + k.split('|')[0] : 'in ' + areaName(k)),
      go: () => goArea(k) })).filter(h => D.stats[pickKey(h.k)]);       // outside the four states: not on this page
    const devs = [];
    for (const [k, rows] of Object.entries(D.schemes)) rows.forEach(r => {
      const sc = score(r[0], q);
      if (sc != null) devs.push({ sc: sc + .5, n: r[0], d: 'NAPIC development · ' + areaName(k) + (r[4] ? ' · last sale ' + dmy(r[4]) : ''), go: () => goDev(k, r) });
    });
    const out = [...take(areas, 3), ...take(mine, 4), ...take(devs, 4)].sort((a, b) => a.sc - b.sc);
    return out.slice(0, 10);
  }
  const toSection = id => {
    const h = $id(id); if (!h) return;
    const bar = document.querySelector('.secnav');
    window.scrollTo(0, h.getBoundingClientRect().top + scrollY - (bar ? bar.getBoundingClientRect().height : 0) - 8);
  };
  function goArea(k) {
    S.area = D.stats[pickKey(k)] ? pickKey(k) : 'Kuala Lumpur|*';
    S.q = ''; S.show = 30; const i = $id('mkq'); if (i) i.value = '';
    controls(); figures(); toSection('mkareah');
  }
  function goDev(k, r) {
    S.area = pickKey(k); S.q = r[0]; S.show = 30;
    if (S.bk !== 'all' && r[1] !== S.bk) S.bk = 'all';
    if (!r[5][S.per]) S.per = (D.periods.find(p => r[5][p[0]]) || D.periods[0])[0];   // a period it sold in
    const i = $id('mkq'); if (i) i.value = S.q;
    controls(); figures(); toSection('mkdevh');
  }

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
  /* DOSM publishes B40 / M40 / T20 by state and for Malaysia only. An area's
     median household is placed against both: dosm.py works out the per cent
     of households it out-earns (above_malaysia, above_state), and the band
     comes from the lines below. */
  const SHORT = { 'Kuala Lumpur': 'KL', 'Putrajaya': 'Putrajaya' };
  const GRP = { b40: ['B40', 'bottom 40%'], m40: ['M40', 'middle 40%'], t20: ['T20', 'top 20%'] };
  const bandsOf = (place, y) => ((D.income.groups || {})[place] || {})[y] || null;
  function groupOf(place, y, v) {
    const g = bandsOf(place, y); if (!g || v === null || v === undefined) return null;
    return v <= g.b40.max ? 'b40' : v < g.t20.min ? 'm40' : 't20';
  }
  const gRange = (g, k) => k === 'b40' ? 'up to RM ' + nf(g.b40.max) : k === 'm40' ? 'RM ' + nf(g.m40.min) + ' – ' + nf(g.m40.max) : 'RM ' + nf(g.t20.min) + ' and above';
  const pill = (k, title) => { const p = el('span', 'mkgp ' + (k || ''), k ? GRP[k][0] : '–'); if (title) p.title = title; return p; };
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
    box.appendChild(el('h3', '', 'Household income'));
    const n = el('p', 'note');
    n.textContent = 'DOSM Household Income Survey (' + I.years.join(', ') + ') for ' + where + '.'
      + (S.area.includes('Johor Bahru · ') || (st === 'Kuala Lumpur' && !S.area.endsWith('|*')) ? ' DOSM goes no finer than the district, so every mukim here shows the same income.' : '')
      + (now.state_level ? ' DOSM has no ' + y + ' district row here; the state’s figure is used — the same area.' : '')
      + (y ? ' Showing the ' + y + ' survey, the newest not after the period picked: ' + perLabel + '.' : ' No survey before this period.')
      + (I.read ? ' Read from OpenDOSM ' + dmy(I.read) + '.' : '');
    box.appendChild(n);
    const k = el('div', 'mkkpis');
    const g = y ? bandsOf(st, y) : null, gk = y ? groupOf(st, y, now.median) : null, gn = y ? groupOf('Malaysia', y, now.median) : null;
    const t1 = kpi('Median household income' + (y ? ', ' + y : ''), now.median ? 'RM ' + nf(now.median) : '–', '');
    const s1 = el('div', 's');
    s1.appendChild(document.createTextNode(now.median ? 'a month' + (now.mean ? ' · average (mean) RM ' + nf(now.mean) : '') : 'not in this survey year'));
    if (y && y !== first && now.median && (rec[first] || {}).median) { s1.appendChild(document.createTextNode(' · since ' + first + ': ')); s1.appendChild(chg(rec[first].median, now.median)); }
    t1.appendChild(s1); k.appendChild(t1);
    const k2 = kpi('Compared with Malaysia', gn ? GRP[gn][0] + ' nationally' : '–', now.above_malaysia !== undefined
      ? 'The typical household here earns more than ' + now.above_malaysia + '% of households in Malaysia.' : 'DOSM has no percentiles for this survey');
    k.appendChild(k2);
    const whole = !dk || dk.split('|')[0] === dk.split('|')[1];     // all of a state, or KL / Putrajaya: its own median
    if (!whole && gk) {
      const gmb = bandsOf('Malaysia', y);
      const k3 = kpi('Compared with ' + st, GRP[gk][0] + ' in ' + (SHORT[st] || st), 'It earns more than ' + now.above_state + '% of households in ' + st + '.'
        + (gk !== gn && gmb ? ' ' + st + '’s lines are ' + (g.b40.max > gmb.b40.max ? 'higher' : 'lower') + ' than Malaysia’s, so the two bands differ.' : ''));
      k.appendChild(k3);
    }
    const nat = g && g.national;
    if (nat) k.appendChild(kpi(st + '’s households', nat.b40 + '% · ' + nat.m40 + '% · ' + nat.t20 + '%', 'B40 · M40 · T20 by Malaysia’s lines, ' + y + ' survey'));
    k.appendChild(kpi('Mean household spending', now.spend ? 'RM ' + nf(now.spend) : '–', now.spend && now.mean ? Math.round(now.spend / now.mean * 100) + '% of mean income (RM ' + nf(now.mean) + ')' : 'not in this survey year'));
    k.appendChild(kpi('Absolute poverty', now.poverty !== undefined ? now.poverty + '%' : '–', 'of households'));
    box.appendChild(k);
    if (!y) return;
    // B40 / M40 / T20 for the state and for Malaysia; the area's group is highlighted.
    const gm = bandsOf('Malaysia', y);
    if (g) {
      box.appendChild(el('h3', '', 'Household income groups · ' + y + ' survey'));
      const t = el('table'); t.id = 'mkgrp';
      const hr = el('tr');
      [['Group', 'l'], [st + ', a month', ''], ['Average', ''], ['Malaysia, a month', '']].concat(nat ? [[st + '’s households by Malaysia’s lines', 'hidem']] : [])
        .forEach(([txt, cls]) => hr.appendChild(el('th', cls, txt)));
      const th = el('thead'); th.appendChild(hr); t.appendChild(th);
      const tb = el('tbody');
      ['b40', 'm40', 't20'].forEach(key => {
        const r = el('tr');
        const c = el('td', 'l'); c.appendChild(pill(key)); c.appendChild(el('span', 'sm', GRP[key][1])); r.appendChild(c);
        r.appendChild(el('td', key === gk ? 'ihit' : '', gRange(g, key)));
        r.appendChild(el('td', '', 'RM ' + nf(g[key].mean)));
        r.appendChild(el('td', key === gn ? 'ihit' : '', gm ? gRange(gm, key) : '–'));
        if (nat) r.appendChild(el('td', 'hidem', nat[key] + '%'));
        tb.appendChild(r);
      });
      t.appendChild(tb); const sc = el('div', 'mkscroll'); sc.appendChild(t); box.appendChild(sc);
      box.appendChild(el('p', 'note', 'DOSM gives the groups by state and for Malaysia, not by district.'
        + (gk ? ' Highlighted: the band this area’s typical household (RM ' + nf(now.median) + ' a month) falls in, in ' + st + ' and in Malaysia.' : '')
        + ' Average = the mean income of the group’s households.'
        + (gm ? ' Malaysia: B40 up to RM ' + nf(gm.b40.max) + ', T20 from RM ' + nf(gm.t20.min) + '.' : '')));
    }
    // Every district, for comparison; tap one to move the page there.
    const rows = Object.entries(I.districts).map(([key, v]) => {
      const c = v[y] || {}, o = { key, st: key.split('|')[0], d: key.split('|')[1], inc: c.median || null, mean: c.mean || null, sl: !!c.state_level,
        ch: y !== first && c.median && (v[first] || {}).median ? c.median / v[first].median : null };
      o.grp = groupOf(o.st, y, o.inc); o.gn = groupOf('Malaysia', y, o.inc);
      o.am = c.above_malaysia !== undefined ? c.above_malaysia : null; o.as = c.above_state !== undefined ? c.above_state : null;
      const pr = priceOf(key, o.st, 'all'); o.p_all = pr ? pr[1] : null; o.n_all = pr ? pr[0] : 0;
      return o;
    });
    const sk = S.isort, dir = S.idir;
    rows.sort((a, b) => { const x = a[sk], z = b[sk]; if (x === null) return 1; if (z === null) return -1; return (x > z ? 1 : x < z ? -1 : 0) * dir; });
    box.appendChild(el('h3', '', 'Every district · ' + y + ' survey'));
    const t = el('table'); t.id = 'mkinc';
    const hr = el('tr');
    [['d', 'District', 'l'], ['inc', 'Income'], ['am', 'vs Malaysia'], ['as', 'vs own state'], ['mean', 'Mean', 'hidem'], ['ch', 'Since ' + first, 'hidem'], ['p_all', 'Typical price', 'hidem'], ['n_all', 'Sales', 'hidem']]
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
      [[o.gn, o.am, 'Malaysia'], [o.grp, o.as, o.st]].forEach(([gk2, a, where]) => {
        const gc = el('td', 'nw'); gc.appendChild(pill(gk2, a !== null ? 'earns more than ' + a + '% of households in ' + where : ''));
        if (a !== null) gc.appendChild(document.createTextNode(' ' + a + '%')); r.appendChild(gc);
      });
      r.appendChild(el('td', 'hidem', o.mean ? nf(o.mean) : '–'));
      const c = el('td', 'hidem'); c.appendChild(chg(o.ch ? 1 : null, o.ch)); r.appendChild(c);
      r.appendChild(el('td', 'hidem', o.p_all ? nf(o.p_all) : '–'));
      r.appendChild(el('td', o.n_all < 20 ? 'thin hidem' : 'hidem', nf(o.n_all)));
      r.onclick = () => {
        const [s2, d2] = o.key.split('|');
        S.area = s2 === d2 ? s2 + '|*' : s2 + '|' + (d2 === 'Johor Bahru' ? (D.areas.Johor.find(a => a.startsWith('Johor Bahru · ')) || '*') : d2);
        S.show = 30; controls(); figures(); $id('mkincome').scrollIntoView({ behavior: 'smooth' });
      };
      tb.appendChild(r);
    });
    t.appendChild(tb); const sc = el('div', 'mkscroll'); sc.appendChild(t); box.appendChild(sc);
    box.appendChild(el('p', 'note', 'Income: median a month. vs Malaysia / vs own state: the B40 / M40 / T20 band the district’s typical household falls in, and the per cent of households it earns more than. Typical price: NAPIC, all homes, ' + perLabel + '. '
      + 'Tap a heading to sort, a district to show it on this page (Johor Bahru opens its busiest mukim).'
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

  return { open, readHash, search, resize: () => { if (D && tracker === 'market') chart(); } };
})();
