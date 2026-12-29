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
     developments (opens the area with the list narrowed to it).
   - her calls, 21 Dec 2026: three tabs under the one area picker,
     Prices | Supply | Buyers (the tab is in the address, tab=supply).
     Prices is the page as it was, plus NAPIC's full count of recorded home
     sales beside this file's thinner count ("show both") and the house
     price index by state. Supply is NAPIC's quarterly tables from 2020 Q1
     (scripts/napic_tables.py): launches and how fast they sell, unsold
     units by stage, homes in the pipeline, every area in the state, with a
     quarter picker and an All | Homes | Serviced apartments switch that
     starts on All. Buyers is the DOSM income section plus Bank Negara's
     loan approvals for Malaysia, homes only and all property
     (scripts/bnm.py). Those figures are docs/market-tables.json, fetched with
     market.json. NAPIC's tables stop at the district, so Johor Bahru's
     mukims show the district's figure, said so; Putrajaya is not read.
     A quarter whose NAPIC table does not add up to NAPIC's own totals is a
     gap, with the reason -- exact figures or none, as with DOSM. */
const MK = (() => {
  const $id = id => document.getElementById(id);
  const km = n => n === null || n === undefined ? '–' : n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'm' : Math.round(n / 1000) + 'k';
  const dmy = s => s ? s.slice(0, 10).split('-').reverse().join('.') : '';
  const BK = [['all', 'All homes'], ['high', 'High-rise'], ['landed', 'Landed'], ['low', 'Low-cost']];
  let D = null, T = null, loading = false, failed = false;
  const blank = () => ({ area: 'Kuala Lumpur|*', bk: 'all', per: 'latest', q: '', show: 30, cf: 'all', ct: '', cshow: 10, isort: 'inc', idir: -1,
                         tab: 'prices', sq: '', kind: 'all', esort: null, edir: -1 });
  const HASHKEYS = ['tab', 'area', 'bk', 'per', 'q', 'sq', 'kind'];
  const TABS = [['prices', 'Prices'], ['supply', 'Supply'], ['buyers', 'Buyers']];
  let S = blank();
  const label = (st, a) => a === '*' ? 'All of ' + st
    : st === 'Kuala Lumpur' && a !== 'KL City Centre' ? 'Mukim ' + a + ', KL' : a.replace(' · ', ' · Mukim ');

  function readHash() {
    S = blank();
    const i = location.hash.indexOf('?'); if (i < 0) return;
    const u = new URLSearchParams(location.hash.slice(i + 1));
    HASHKEYS.forEach(k => { if (u.get(k)) S[k] = u.get(k); });
  }
  function writeHash() {
    const u = new URLSearchParams();
    const b = blank();
    HASHKEYS.forEach(k => { if (S[k] && S[k] !== b[k]) u.set(k, S[k]); });
    const h = '#market' + (String(u) ? '?' + u : '');
    if (h !== location.hash) { history.replaceState(null, '', h); shownHash = h; }
  }

  function open() {
    if (D) { draw(); return; }
    const body = $id('mkbody');
    if (failed) { body.textContent = ''; body.appendChild(el('p', 'note', 'NAPIC’s figures could not be loaded. Reload the page to try again.')); return; }
    if (loading) return;
    loading = true;
    const get = (f, v) => fetch(f + '?v=' + encodeURIComponent(v || ''), { credentials: 'same-origin' })
      .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
    const tv = (DATA.napic || {}).tv;
    Promise.all([get('market.json', (DATA.napic || {}).v),
                 tv ? get('market-tables.json', tv).catch(() => null) : null])   // the tables cost their cards only
      .then(([j, t]) => { D = j; T = t; loading = false; if (tracker === 'market') draw(); })
      .catch(() => { failed = true; loading = false; if (tracker === 'market') open(); });
  }

  /* ---------- layout, built once per open ---------- */
  function draw() {
    if (!D.stats[S.area]) S.area = 'Kuala Lumpur|*';
    if (!D.periods.some(p => p[0] === S.per)) S.per = 'latest';
    if (!TABS.some(t => t[0] === S.tab)) S.tab = 'prices';
    if (S.sq && !(N() && N().quarters.includes(S.sq))) S.sq = '';
    if (!KINDS.some(k => k[0] === S.kind)) S.kind = 'all';
    const body = $id('mkbody'); body.textContent = '';
    const tb = el('div', 'mktabs'); tb.id = 'mktabs'; tb.setAttribute('role', 'tablist'); tb.setAttribute('aria-label', 'Market');
    body.appendChild(tb);
    body.appendChild(mine());
    const ph = el('h3', '', 'Prices by area'); ph.id = 'mkareah'; body.appendChild(ph);
    const ctl = el('div'); ctl.id = 'mkctl'; body.appendChild(ctl);
    body.appendChild(pickerBox());
    const fl = el('div', 'mkflag'); fl.id = 'mkflag'; fl.hidden = true; body.appendChild(fl);

    // Prices: the page as it was, plus NAPIC's full sale count and the price index
    const P = el('div'); P.id = 'mkp'; body.appendChild(P);
    const k = el('div', 'mkkpis'); k.id = 'mkkpis'; P.appendChild(k);
    const pf = el('h3', '', 'Typical price per sq ft, by quarter'); pf.id = 'mkpsf'; P.appendChild(pf);
    P.appendChild(el('p', 'note', 'Median RM psf of built-up (landed) or unit area (high-rise). Pale bars have fewer than 20 sales: read them loosely.'));
    P.appendChild(el('div', 'mkwarn', 'NAPIC’s open data holds far fewer sales from Q4 2024 onwards (about a quarter of the earlier count, in every state), so it seems to carry only part of the recent sales. Prices are still shown; the number of sales is not a trend to read.'));
    const sc = el('div', 'mkscroll'), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.id = 'mkchart'; svg.setAttribute('height', '230'); sc.appendChild(svg); P.appendChild(sc);
    const lg = el('div', 'mkleg');
    [['var(--blue)', '20 or more sales'], ['var(--track,#cde2fb)', 'fewer than 20']].forEach(([c, t]) => { const s = el('span'), i = el('i'); i.style.background = c; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    P.appendChild(lg);
    const kh = el('h3', '', 'By home type'); kh.id = 'mkkinds'; P.appendChild(kh);
    const tn = el('p', 'note'); tn.id = 'mktypenote'; P.appendChild(tn);
    const ts = el('div', 'mkscroll'), tt = el('table'); tt.id = 'mktypes'; ts.appendChild(tt); P.appendChild(ts);
    const sb = el('div'); sb.id = 'mksales'; P.appendChild(sb);
    const hb = el('div'); hb.id = 'mkhpi'; P.appendChild(hb);
    const dh = el('h3', '', 'Developments in this area'); dh.id = 'mkdevh'; P.appendChild(dh);
    P.appendChild(el('p', 'note', 'NAPIC’s own names, with at least 2 recorded sales. Most sold first.'));
    const q = el('input'); q.type = 'search'; q.placeholder = 'Search a development, e.g. Mont Kiara'; q.className = 'sgin'; q.value = S.q; q.id = 'mkq';
    q.style.maxWidth = '420px'; q.style.width = '100%'; q.style.marginBottom = '8px';
    q.oninput = () => { S.q = q.value.trim(); S.show = 30; writeHash(); schemes(); };
    P.appendChild(q);
    const ss = el('div', 'mkscroll'), st = el('table'); st.id = 'mkschemes'; ss.appendChild(st); P.appendChild(ss);
    const mb = el('button', 'mkmore'); mb.id = 'mkmore'; mb.hidden = true; P.appendChild(mb);

    // Supply: NAPIC's quarterly tables
    const SP = el('div'); SP.id = 'mks'; body.appendChild(SP);
    // Buyers: DOSM income, then Bank Negara
    const B = el('div'); B.id = 'mkb'; body.appendChild(B);
    if (D.income) { const ib = el('div'); ib.id = 'mkincome'; B.appendChild(ib); }
    const bb = el('div'); bb.id = 'mkbnm'; B.appendChild(bb);
    const ob = el('div'); ob.id = 'mkopr'; B.appendChild(ob);

    body.appendChild(todo());
    controls(); figures(); picker();
  }
  function figures() {
    writeHash(); tabbar(); flag(); pickerShow();
    const t = S.tab;
    [['mkp', 'prices'], ['mks', 'supply'], ['mkb', 'buyers'], ['mkmine', 'prices'], ['mktodo', 'prices']]
      .forEach(([id, on]) => { const e = $id(id); if (e) e.hidden = t !== on; });
    $id('mkareah').textContent = (TABS.find(x => x[0] === t) || TABS[0])[1] + ' by area';
    const src = D.source || {};
    $id('mksub').textContent = t === 'supply'
      ? 'NAPIC’s quarterly tables (JPPH), ' + (N() ? N().quarters[0] + ' to ' + N().quarters[N().quarters.length - 1] : '') + ': new launches and how fast they sell, unsold units, and homes in the pipeline, for Kuala Lumpur, Selangor and Johor.'
        + (N() ? ' Every figure is NAPIC’s own, checked against NAPIC’s printed totals (' + nf(N().checks) + ' checks); a quarter whose table does not add up is left out, not guessed.' : '')
      : t === 'buyers'
      ? 'Who can buy: household income for the area from DOSM; how much of what was asked for the banks lent, and the OPR and SBR home-loan rates are priced on, from Bank Negara.'
      : 'Recorded home sales from NAPIC’s open data (JPPH): Kuala Lumpur, Selangor, Putrajaya and Johor, '
        + D.quarters[0] + ' to ' + D.quarters[D.quarters.length - 1] + ' (' + nf(D.sales) + ' sales, newest ' + dmy(D.newest) + ').'
        + ' Resale and new homes together — NAPIC does not mark which. These are the prices homes changed hands at, not asking prices.'
        + (src.read ? ' Last read ' + dmy(src.read) + '.' : '');
    if (t === 'prices') { kpis(); chart(); types(); salesCard(); hpiCard(); schemes(); }
    else if (t === 'supply') supply();
    else { income(); bnmCard(); oprCard(); }
    nav();
  }
  /* Buttons to each set of figures on the open tab, in the bar that stays on
     top (the row a tracker page has), with the other two tabs beside the menu
     above them. Her call, 29 Dec 2026. A section that is not there for this
     area gets no button. */
  const NAV = {
    prices: [['mkmine', 'Your projects'], ['mkareah', 'By area'], ['mkpsf', 'Price per sq ft'], ['mkkinds', 'Home types'], ['mksales', 'Homes sold'],
             ['mkhpi', 'Price index'], ['mkdevh', 'Developments'], ['mktodo', 'To confirm']],
    supply: [['mkareah', 'By area'], ['mksum', 'Summary'], ['mkunsold', 'Unsold'], ['mklaunch', 'Launches'], ['mkpace', 'How fast they sell'],
             ['mkask', 'Asking prices'], ['mkstage', 'Stages and pipeline'], ['mkevery', 'Every area']],
    buyers: [['mkareah', 'By area'], ['mkincome', 'Household income'], ['mkgroups', 'Income groups'], ['mkdist', 'Every district'],
             ['mkbnm', 'Bank loans'], ['mkopr', 'OPR and SBR']]
  };
  function nav() {
    const row = document.querySelector('#secnav .sn2'); if (!row) return;
    const at = row.scrollLeft; row.textContent = '';
    NAV[S.tab].filter(([id]) => { const t = $id(id); return t && t.firstChild && t.offsetParent; }).forEach(([id, t]) => {
      const a = el('a', '', t); a.href = '#' + id;
      a.onclick = e => { e.preventDefault(); toSection(id, true); };
      row.appendChild(a);
    });
    const r1 = document.querySelector('#secnav .sn1');
    r1.querySelectorAll('.mkgo').forEach(b => b.remove());
    TABS.filter(([k]) => k !== S.tab).forEach(([k, t]) => {
      const b = el('button', 'ghost home mkgo', t); b.type = 'button'; b.title = 'Open the ' + t + ' tab';
      b.onclick = () => { S.tab = k; controls(); figures(); row.scrollLeft = 0; toSection('mkareah'); };
      r1.appendChild(b);
    });
    row.scrollLeft = at; navh(); spyTabs();
  }
  function tabbar() {
    const h = $id('mktabs'); h.textContent = '';
    TABS.forEach(([k, t]) => {
      const b = el('button', 'mktab' + (S.tab === k ? ' on' : ''), t);
      b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(S.tab === k));
      b.onclick = () => { if (S.tab === k) return; S.tab = k; controls(); figures(); const r = document.querySelector('#secnav .sn2'); if (r) r.scrollLeft = 0; };
      h.appendChild(b);
    });
  }
  /* Johor Bahru's mukims and Putrajaya, said once above whatever the tab shows */
  function flag() {
    const f = $id('mkflag'), [st, a] = S.area.split('|');
    f.textContent = ''; f.hidden = true;
    if (S.tab === 'supply' && st === 'Johor' && a.startsWith('Johor Bahru · ')) {
      f.hidden = false;
      f.appendChild(document.createTextNode('Figures on this tab are for the whole of '));
      f.appendChild(el('b', '', 'Johor Bahru district'));
      f.appendChild(document.createTextNode(': NAPIC’s quarterly tables go no finer than the district. ' + a.replace('Johor Bahru · ', '') + ' is one of its seven mukims.'));
    } else if (S.tab === 'supply' && N() && !napKey(S.area)) {
      f.hidden = false;
      f.textContent = 'NAPIC’s quarterly tables are read for Kuala Lumpur, Selangor and Johor only, so this tab has nothing for ' + st + '. Pick an area in one of those three.';
    }
  }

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
  const toSection = (id, smooth) => {
    const h = $id(id); if (!h) return;
    const bar = document.querySelector('.secnav');
    window.scrollTo({ top: h.getBoundingClientRect().top + scrollY - (bar ? bar.getBoundingClientRect().height : 0) - 8, behavior: smooth ? 'smooth' : 'auto' });
  };
  function goArea(k) {
    S.area = D.stats[pickKey(k)] ? pickKey(k) : 'Kuala Lumpur|*';
    S.q = ''; S.show = 30; const i = $id('mkq'); if (i) i.value = '';
    controls(); figures(); toSection('mkareah');
  }
  function goDev(k, r) {
    S.area = pickKey(k); S.q = r[0]; S.show = 30; S.tab = 'prices';      // the list is on Prices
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
    row.appendChild(s);
    if (S.tab === 'prices') row.appendChild(chips(BK, 'bk'));
    h.appendChild(row);
    const r2 = el('div', 'mkctl');
    if (S.tab !== 'supply') r2.appendChild(chips(D.periods, 'per'));     // Buyers: income is the newest survey not after it
    else if (N()) {
      const qs = el('select'); qs.setAttribute('aria-label', 'Quarter');
      N().quarters.slice().reverse().forEach((q, i) => { const o = el('option', '', q + (i ? '' : ' · newest')); o.value = i ? q : ''; qs.appendChild(o); });
      qs.value = S.sq; qs.onchange = () => { S.sq = qs.value; figures(); };
      r2.appendChild(qs); r2.appendChild(chips(KINDS, 'kind'));
    }
    h.appendChild(r2);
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
  function kpi(k, v, s) { const d = el('div', 'mkkpi'); d.appendChild(el('div', 'k', k)); d.appendChild(el('div', 'v' + (v.length > 14 ? ' long' : ''), v.replace(/\//g, '/\u200b'))); if (s) d.appendChild(el('div', 's', s)); return d; }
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
        mk('rect', { x: x + bw * .14, y: H - B - h, width: bw * .72, height: h, rx: 2, fill: cnt >= 20 ? 'var(--blue)' : 'var(--track,#cde2fb)' });
      }
      if (D.quarters[i].endsWith('Q1')) mk('text', { x: x + bw / 2, y: H - B + 15, 'text-anchor': 'middle' }).textContent = D.quarters[i].slice(0, 4);
      onHit(mk('rect', { x, y: 0, width: bw, height: H, class: 'hit' }), e => showTip(e, psf
        ? [{ color: 'var(--blue)', value: 'RM ' + nf(psf), label: 'per sq ft' }, { value: nf(cnt), label: cnt < 20 ? 'sales, too few to rely on' : 'sales' }]
        : [{ value: 'No figure', label: nf(cnt || 0) + ' sales' }], D.quarters[i]));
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

  /* ---------- NAPIC's quarterly tables: the Supply tab, and two cards on Prices ---------- */
  const N = () => T && T.napic;
  const KINDS = [['all', 'All'], ['homes', 'Homes'], ['sa', 'Serviced apartments']];
  const KW = { all: 'units', homes: 'homes', sa: 'serviced apartments' };
  const BANDS = ['Under 100k', '100k–200k', '200k–300k', '300k–400k', '400k–500k', '500k–600k', '600k–700k', '700k–800k', '800k–900k', '900k–1m', 'Over 1m'];
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const pct = (a, b) => b ? (a / b * 100).toFixed(1) + '%' : '–';
  const esc = x => String(x).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const qEnd = q => MON[+q.slice(-1) * 3 - 1] + ' ' + q.slice(0, 4);                       // 2026 Q3 -> Sep 2026
  const qYtd = q => q.endsWith('Q1') ? q : 'Jan–' + MON[+q.slice(-1) * 3 - 1] + ' ' + q.slice(0, 4);
  const sqOf = () => S.sq || N().quarters[N().quarters.length - 1];
  const isNum = v => typeof v === 'number' && isFinite(v);
  /* the NAPIC table key for a Market area: Johor Bahru's mukims take the
     district; Putrajaya (and anything else not read) has none */
  function napKey(area) {
    const [st, a] = area.split('|'), A = N() && N().areas[st];
    if (!A) return null;
    if (a === '*') return st + '|*';
    if (st === 'Johor' && a.startsWith('Johor Bahru · ')) return 'Johor|Johor Bahru';
    return A.includes(a) ? area : null;
  }
  const napName = nk => { const [st, a] = nk.split('|'); return a === '*' ? 'all of ' + st : st === 'Johor' && a === 'Johor Bahru' ? 'Johor Bahru district' : label(st, a); };
  const saFrom = () => N().quarters.find(q => Object.values(N().launch[q] || {}).some(e => e.sa)) || '';
  /* [launched, sold within 3, 6, 9, 12 months] for a kind, as far as NAPIC has
     followed that quarter's launches; null when NAPIC has no such table */
  function lv(nk, q, k) {
    const e = (N().launch[q] || {})[nk]; if (!e) return null;
    const parts = (k === 'homes' ? [e.landed, e.high] : k === 'sa' ? [e.sa] : [e.landed, e.high, e.sa]).filter(Boolean);
    if (!parts.length) return null;
    const n = Math.min(...parts.map(p => p.length));
    return Array.from({ length: n }, (_, i) => parts.reduce((t, p) => t + p[i], 0));
  }
  const homesOnly = (nk, q, k) => k === 'all' && !((N().launch[q] || {})[nk] || {}).sa;
  function uv(nk, q, stage, k) {                // unsold units of a kind: NAPIC's [landed, high-rise, serviced apt, SOHO]
    const u = ((N().unsold[q] || {})[nk] || {})[stage]; if (!u) return null;
    return k === 'homes' ? u[0] + u[1] : k === 'sa' ? u[2] : u[0] + u[1] + u[2] + u[3];
  }
  /* A quarter NAPIC's own sums ruled out: said plainly, with its own numbers */
  function gapWhy(q, kind, st) {
    const f = (N().left_out || []).find(x => x.file === q + ' ' + kind && x.state === st);
    const m = f && /(\d+) against NAPIC's (\d+)/.exec(f.why);
    return 'NAPIC’s ' + st + ' table for ' + q + ' does not add up'
      + (m ? ' (its rows come to ' + nf(+m[1]) + ', its own total says ' + nf(+m[2]) + ')' : ' to its own totals')
      + ', so that quarter is left out rather than guessed.';
  }

  /* ---------- charts: one axis, thin marks, a tooltip on every quarter ---------- */
  function niceScale(vals, zero) {
    const v = vals.filter(isNum); if (!v.length) return null;
    let lo = zero ? 0 : Math.min(...v), hi = Math.max(...v);
    if (hi === lo) hi = lo + 1;
    const raw = (hi - lo) / 4, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
    const st = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
    return { lo: Math.floor(lo / st) * st, hi: Math.ceil(hi / st) * st, st };
  }
  const evPt = e => e.touches ? e.touches[0] : e;
  /* xs: the labels along the bottom; series: [{name, color, vals}] (null = a gap).
     opt: type 'bars' | 'lines', yfmt, tfmt, xlab(x, i), marks [{i, text,
     f (how far into slot i, 0-1), color}], pick (index shaded), tip(i) ->
     extra tooltip rows, title(i), ends (name the lines at their right end),
     step (lines hold their level and change at the slot's left edge), aria. */
  function qchart(host, xs, series, opt) {
    host.classList.add('mkc');
    host._draw = () => {
      host.textContent = '';
      const n = xs.length, sc = niceScale(series.flatMap(s => s.vals), opt.type === 'bars');
      if (!n || !sc) { host.appendChild(el('p', 'note', 'Nothing to draw here.')); return; }
      const W = Math.max(host.clientWidth || 600, 320), H = opt.h || 220, L = 52, T = 22, B = 26;
      // lines are named at their right end when there is room; the legend above names them too
      const endText = (sr) => { let i = sr.vals.length - 1; while (i >= 0 && !isNum(sr.vals[i])) i--; return i < 0 ? null : { i, t: sr.name + ' ' + (opt.tfmt || nf)(sr.vals[i]) }; };
      const endW = Math.max(0, ...series.map(sr => { const e = endText(sr); return e ? e.t.length * 6.6 + 12 : 0; }));
      const ends = opt.type === 'lines' && opt.ends && W >= 480 && endW <= W * .3, R = ends ? endW : 10;
      const pw = W - L - R, ph = H - T - B, step = pw / n;
      const X = i => L + (i + .5) * step, Y = v => T + (sc.hi - v) / (sc.hi - sc.lo) * ph;
      const yf = opt.yfmt || nf;
      let g = '<svg width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(opt.aria || '') + '">';
      if (opt.pick !== undefined && opt.pick >= 0) g += '<rect x="' + (L + opt.pick * step) + '" y="' + T + '" width="' + step + '" height="' + ph + '" fill="var(--blue)" opacity=".1"/>';
      for (let v = sc.lo; v <= sc.hi + sc.st / 2; v += sc.st)
        g += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v) + '" y2="' + Y(v) + '" stroke="var(--grid,#ddd)"/><text x="' + (L - 6) + '" y="' + (Y(v) + 4) + '" text-anchor="end">' + esc(yf(v)) + '</text>';
      xs.forEach((x, i) => { const t = opt.xlab ? opt.xlab(x, i) : ''; if (t) g += '<text x="' + X(i) + '" y="' + (H - 8) + '" text-anchor="middle">' + esc(t) + '</text>'; });
      (opt.marks || []).forEach(m => {
        if (m.i < 0) return;
        const x = L + (m.i + (m.f || 0)) * step;
        g += '<line x1="' + x.toFixed(1) + '" x2="' + x.toFixed(1) + '" y1="' + (T - (m.text ? 12 : 0)) + '" y2="' + (T + ph) + '" stroke="' + (m.color || 'var(--orange)') + '" stroke-dasharray="3 3"/>'
          + (m.text ? '<text x="' + (x + (m.i > n * .7 ? -4 : 4)) + '" y="' + (T - 6) + '"' + (m.i > n * .7 ? ' text-anchor="end"' : '') + '>' + esc(m.text) + '</text>' : '');
      });
      if (opt.type === 'bars') {
        const k = series.length, gap = 2, bw = Math.max(1.5, Math.min(14, (step * .78 - gap * (k - 1)) / k)), gw = bw * k + gap * (k - 1);
        series.forEach((sr, j) => sr.vals.forEach((v, i) => {
          if (!isNum(v) || v <= 0) return;
          const x = X(i) - gw / 2 + j * (bw + gap), y = Y(v), h = Y(sc.lo) - y, r = Math.min(4, bw / 2, h);
          g += '<path fill="' + sr.color + '" d="M' + x.toFixed(1) + ',' + (y + h).toFixed(1) + 'v' + (r - h).toFixed(1) + 'a' + r + ',' + r + ' 0 0 1 ' + r + ',-' + r
            + 'h' + (bw - 2 * r).toFixed(1) + 'a' + r + ',' + r + ' 0 0 1 ' + r + ',' + r + 'v' + (h - r).toFixed(1) + 'z"/>';
        }));
      } else {
        series.forEach(sr => {
          let d = '', pen = false;
          if (opt.step) sr.vals.forEach((v, i) => {      // hold the level; change at the slot's left edge
            if (!isNum(v)) { pen = false; return; }
            d += pen ? (v !== sr.vals[i - 1] ? 'H' + (L + i * step).toFixed(1) + 'V' + Y(v).toFixed(1) : '') : 'M' + X(i).toFixed(1) + ',' + Y(v).toFixed(1);
            if (pen && (i === n - 1 || !isNum(sr.vals[i + 1]))) d += 'H' + X(i).toFixed(1);
            pen = true;
          });
          else sr.vals.forEach((v, i) => { if (!isNum(v)) { pen = false; return; } d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1); pen = true; });
          g += '<path d="' + d + '" fill="none" stroke="' + sr.color + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>';
          sr.vals.forEach((v, i) => { if (isNum(v) && !isNum(sr.vals[i - 1]) && !isNum(sr.vals[i + 1])) g += '<circle cx="' + X(i) + '" cy="' + Y(v) + '" r="3" fill="' + sr.color + '"/>'; });
        });
        if (ends) {
          const lab = series.map(sr => { const e = endText(sr); return e && { y: Y(sr.vals[e.i]), t: e.t }; }).filter(Boolean);
          lab.sort((a, b) => a.y - b.y);
          for (let i = 1; i < lab.length; i++) if (lab[i].y - lab[i - 1].y < 15) lab[i].y = lab[i - 1].y + 15;
          lab.forEach(x => g += '<text class="ink" x="' + (W - R + 6) + '" y="' + (x.y + 4) + '">' + esc(x.t) + '</text>');
        }
        g += '<g class="xh" style="display:none"><line y1="' + T + '" y2="' + (T + ph) + '" stroke="var(--muted)" stroke-dasharray="3 3"/>'
          + series.map((sr, j) => '<circle r="4.5" fill="' + sr.color + '" stroke="var(--surface)" stroke-width="2" data-j="' + j + '"/>').join('') + '</g>';
      }
      xs.forEach((x, i) => { g += '<rect class="hit" data-i="' + i + '" x="' + (L + i * step) + '" y="' + T + '" width="' + step + '" height="' + ph + '" fill="transparent"/>'; });
      const box = el('div', 'mkscroll'); box.innerHTML = g + '</svg>'; host.appendChild(box);
      const xh = box.querySelector('.xh'), tf = opt.tfmt || nf;
      const show = e => {
        const i = +e.target.dataset.i;
        const rows = series.map(sr => ({ color: sr.color, value: isNum(sr.vals[i]) ? tf(sr.vals[i]) : '–', label: sr.name })).concat(opt.tip ? opt.tip(i) : []);
        showTip(evPt(e), rows, opt.title ? opt.title(i) : xs[i]);
        if (xh) {
          xh.style.display = ''; const ln = xh.querySelector('line'); ln.setAttribute('x1', X(i)); ln.setAttribute('x2', X(i));
          xh.querySelectorAll('circle').forEach(c => { const v = series[+c.dataset.j].vals[i]; c.style.display = isNum(v) ? '' : 'none'; if (isNum(v)) { c.setAttribute('cx', X(i)); c.setAttribute('cy', Y(v)); } });
        }
      };
      box.querySelectorAll('rect.hit').forEach(r => {
        r.addEventListener('pointermove', show); r.addEventListener('pointerdown', show);
        r.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') { hideTip(); if (xh) xh.style.display = 'none'; } });
      });
    };
    host._draw();
  }
  /* launched (blue) beside sold (orange), one pair per price band */
  function hbars(host, rows, soldLab) {
    host.classList.add('mkc');
    host._draw = () => {
      host.textContent = '';
      const W = Math.max(host.clientWidth || 600, 300), LW = 86, RW = 126, rowH = 30, bh = 10, gap = 2;
      const H = rows.length * rowH + 4, max = Math.max(1, ...rows.map(r => r.a)), x = v => v / max * (W - LW - RW);
      const bar = (x0, y, w, c) => w < .5 ? '' : w <= 4 ? '<rect x="' + x0 + '" y="' + y + '" width="' + w + '" height="' + bh + '" fill="' + c + '"/>'
        : '<path fill="' + c + '" d="M' + x0 + ',' + y + 'h' + (w - 4) + 'a4,4 0 0 1 4,4v' + (bh - 8) + 'a4,4 0 0 1 -4,4h' + (4 - w) + 'z"/>';
      let g = '<svg width="' + W + '" height="' + H + '" role="img" aria-label="Launches by asking price">';
      rows.forEach((r, i) => {
        const y = i * rowH + 3, wa = x(r.a), wb = x(r.b);
        g += '<text x="' + (LW - 8) + '" y="' + (y + bh + 4) + '" text-anchor="end">' + esc(r.label) + '</text>'
          + '<line x1="' + LW + '" x2="' + LW + '" y1="' + (y - 2) + '" y2="' + (y + 2 * bh + gap + 2) + '" stroke="var(--rule,#ccc)"/>'
          + bar(LW, y, wa, 'var(--blue)') + bar(LW, y + bh + gap, wb, 'var(--orange)')
          + (r.a ? '<text class="ink" x="' + (LW + wa + 6) + '" y="' + (y + bh + 4) + '">' + nf(r.a) + '<tspan dx="4">· ' + pct(r.b, r.a) + ' sold</tspan></text>'
            : '<text x="' + (LW + 6) + '" y="' + (y + bh + 4) + '">none</text>')
          + '<rect class="hit" data-i="' + i + '" x="0" y="' + (y - 3) + '" width="' + W + '" height="' + rowH + '" fill="transparent"/>';
      });
      const box = el('div', 'mkscroll'); box.innerHTML = g + '</svg>'; host.appendChild(box);
      box.querySelectorAll('rect.hit').forEach(h => {
        const r = rows[+h.dataset.i];
        const f = e => showTip(evPt(e), [{ color: 'var(--blue)', value: nf(r.a), label: 'launched' }, { color: 'var(--orange)', value: nf(r.b) + (r.a ? ' (' + pct(r.b, r.a) + ')' : ''), label: soldLab.toLowerCase() }], 'RM ' + r.label);
        h.addEventListener('pointermove', f); h.addEventListener('pointerdown', f);
        h.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') hideTip(); });
      });
    };
    host._draw();
  }
  function legend(items) {
    const lg = el('div', 'mkleg');
    items.forEach(([c, t, dash]) => {
      const s = el('span'), i = el('i');
      if (dash) { i.style.cssText = 'height:0;width:14px;border-radius:0;border-top:2px dashed ' + c + ';vertical-align:3px'; }
      else i.style.background = c;
      s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s);
    });
    return lg;
  }
  function tableBox(rowsHtml, id, open) {
    const d = el('details'); if (open) d.open = true;
    d.appendChild(el('summary', '', 'Show as a table'));
    const sc = el('div', 'mkscroll'), t = el('table'); if (id) t.id = id; t.innerHTML = rowsHtml; sc.appendChild(t); d.appendChild(sc);
    return d;
  }
  const yearAtQ1 = x => x.endsWith('Q1') ? x.slice(0, 4) : '';
  const cell = (v, cls) => '<td' + (cls ? ' class="' + cls + '"' : '') + '>' + v + '</td>';

  /* ---------- the Supply tab ---------- */
  function supply() {
    const box = $id('mks'); box.textContent = '';
    if (!N()) { box.appendChild(el('p', 'note', 'NAPIC’s quarterly tables could not be loaded. Reload the page to try again.')); return; }
    const nk = napKey(S.area); if (!nk) return;                 // the flag above says why
    const st = nk.split('|')[0], sk = st + '|*', isState = nk === sk, q = sqOf(), k = S.kind, Q = N().quarters, qi = Q.indexOf(q);
    const where = napName(nk), sa0 = saFrom();
    const card = (title, sub) => { const c = el('div', 'mksec'); c.appendChild(el('h3', '', title)); if (sub) c.appendChild(el('p', 'note', sub)); box.appendChild(c); return c; };

    // the figures for the quarter picked
    const l = lv(nk, q, k), lh = lv(nk, q, 'homes'), ls = lv(nk, q, 'sa'), l3 = lv(sk, q, k), lm = lv('Malaysia|*', q, k);
    const U = (N().unsold[q] || {})[nk], Sp = (N().stock[q] || {})[nk];
    const ub = s2 => nf(U[s2][0] + U[s2][1]) + ' homes · ' + nf(U[s2][2]) + ' serviced apts' + (U[s2][3] ? ' · ' + nf(U[s2][3]) + ' SOHO' : '');
    const c0 = card('Supply in ' + where + ', ' + q, 'Launches and unsold follow the switch above (' + KINDS.find(x => x[0] === k)[1] + '); homes being built and approved are homes only — NAPIC counts serviced apartments with commercial property. Unsold is at the end of ' + qEnd(q) + '.');
    c0.id = 'mksum';
    const kp = el('div', 'mkkpis');
    kp.appendChild(kpi('Launched in ' + q, l ? nf(l[0]) : '–',
      !l ? (k === 'sa' && sa0 && q < sa0 ? 'NAPIC lists serviced-apartment launches from ' + sa0 : 'not in NAPIC’s table')
        : k === 'all' ? (ls ? nf(lh[0]) + ' homes · ' + nf(ls[0]) + ' serviced apts' : 'homes only: serviced-apartment launches are listed from ' + sa0) : KW[k]));
    kp.appendChild(kpi('Sold within 3 months', l && l.length > 1 ? pct(l[1], l[0]) : '–',
      l && l.length > 1 ? nf(l[1]) + ' of ' + nf(l[0]) + (isState || !l3 ? '' : ' · ' + (SHORT[st] || st) + ' ' + pct(l3[1], l3[0])) + (lm ? ' · Malaysia ' + pct(lm[1], lm[0]) : '') : ''));
    kp.appendChild(kpi('Completed, unsold', U ? nf(uv(nk, q, 'c', k)) : '–', U ? (k === 'all' ? ub('c') : KW[k]) : 'left out for ' + q));
    kp.appendChild(kpi('Being built, unsold', U ? nf(uv(nk, q, 'u', k)) : '–', U ? (k === 'all' ? ub('u') : KW[k]) : 'left out for ' + q));
    kp.appendChild(kpi('Homes being built', Sp ? nf(Sp.inc[0]) : '–', Sp ? nf(Sp.inc[1]) + ' of them high-rise' : 'left out for ' + q));
    kp.appendChild(kpi('Homes approved, not started', Sp ? nf(Sp.pl[0]) : '–', Sp ? nf(Sp.pl[1]) + ' of them high-rise' : 'left out for ' + q));
    c0.appendChild(kp);
    if (!U) c0.appendChild(el('div', 'mkwarn', 'Unsold: ' + gapWhy(q, 'status', st)));
    if (!Sp) c0.appendChild(el('div', 'mkwarn', 'Homes being built and approved: ' + gapWhy(q, 'stock', st)));

    // over time
    const c1 = card('Completed and unsold, end of each quarter', 'Follows the switch. The quarter picked is shaded; tap or point at a quarter for its figures.');
    c1.id = 'mkunsold';
    const uq = (fn) => Q.map(x => { const u = ((N().unsold[x] || {})[nk] || {}).c; return u ? fn(u) : null; });
    const useries = k === 'homes' ? [{ name: 'Homes', color: 'var(--blue)', vals: uq(u => u[0] + u[1]) }]
      : k === 'sa' ? [{ name: 'Serviced apartments', color: 'var(--blue)', vals: uq(u => u[2]) }]
      : [{ name: 'Homes', color: 'var(--blue)', vals: uq(u => u[0] + u[1]) }, { name: 'Serviced apts and SOHOs', color: 'var(--orange)', vals: uq(u => u[2] + u[3]) }];
    if (useries.length > 1) c1.appendChild(legend(useries.map(s2 => [s2.color, s2.name])));
    const h1 = el('div'); c1.appendChild(h1);
    qchart(h1, Q, useries, { type: 'lines', xlab: yearAtQ1, pick: qi, ends: true, aria: 'Completed and unsold units by quarter',
      marks: [{ i: Q.indexOf('2025 Q2'), text: 'name changed' }],
      tip: i => ((N().unsold[Q[i]] || {})[nk] ? [] : [{ value: 'left out', label: 'NAPIC’s table does not add up' }]) });
    const gaps = Q.filter(x => !(N().unsold[x] || {})[nk]);
    c1.appendChild(el('p', 'note', 'NAPIC renamed this in its English tables from 2025 Q2 (“overhang” became “unsold completed”) and in its Malay ones from 2026 Q2; the count runs on without a break, so it is one line.'
      + (gaps.length ? ' Gap: ' + gaps.join(', ') + ' — NAPIC’s ' + st + ' table for that quarter does not add up to its own totals, so it is left out.' : '')));
    c1.appendChild(tableBox('<tr><th class="l">Quarter end</th>' + useries.map(s2 => '<th>' + esc(s2.name) + '</th>').join('') + '</tr>'
      + Q.map((x, i) => '<tr><td class="l">' + qEnd(x) + '</td>' + useries.map(s2 => cell(nf(s2.vals[i]))).join('') + '</tr>').reverse().join('')));

    const c2 = card('Launched, and sold within 3 months, by quarter', 'Each quarter’s new launches (' + KW[k] + ') and how many of them sold by the end of that quarter.'
      + (k === 'all' && sa0 ? ' Serviced apartments are in NAPIC’s launch tables from ' + sa0 + '; before that, All is homes only.' : ''));
    c2.id = 'mklaunch';
    const lq = Q.map(x => lv(nk, x, k));
    const lser = [{ name: 'Launched', color: 'var(--blue)', vals: lq.map(v => v ? v[0] : null) }, { name: 'Sold within 3 months', color: 'var(--orange)', vals: lq.map(v => v && v.length > 1 ? v[1] : null) }];
    c2.appendChild(legend(lser.map(s2 => [s2.color, s2.name])));
    const h2 = el('div'); c2.appendChild(h2);
    qchart(h2, Q, lser, { type: 'bars', xlab: yearAtQ1, pick: qi, aria: 'Launches and sales within 3 months by quarter',
      tip: i => { const v = lq[i]; return v && v.length > 1 ? [{ value: pct(v[1], v[0]), label: 'sold within 3 months' }] : []; } });
    c2.appendChild(tableBox('<tr><th class="l">Launched in</th><th>Launched</th><th>Sold within<br>3 months</th><th>Share</th></tr>'
      + Q.map((x, i) => { const v = lq[i]; return '<tr><td class="l">' + x + (homesOnly(nk, x, k) && v ? ' <span class="mktag">homes only</span>' : '') + '</td>' + cell(v ? nf(v[0]) : '–') + cell(v && v.length > 1 ? nf(v[1]) : '–') + cell(v && v.length > 1 ? pct(v[1], v[0]) : '–') + '</tr>'; }).reverse().join('')));

    // how fast launches sell
    const c3 = card('How fast launches sell', 'Each row is one quarter’s launches (' + KW[k] + '): the share sold within 3, 6, 9 and 12 months of launch, as NAPIC’s later tables report it.'
      + ' The last column' + (isState ? '' : 's put') + (isState ? ' puts' : '') + ' the newest age side by side for ' + (isState ? '' : st + ' and for ') + 'Malaysia.');
    c3.id = 'mkpace';
    const last = Q.length - 1, rowsQ = Q.slice(Math.max(0, qi - 7), qi + 1).reverse();
    let h = '<tr><th class="l">Launched in</th><th>' + KW[k][0].toUpperCase() + KW[k].slice(1) + '</th>' + [3, 6, 9, 12].map(m => '<th>' + m + ' months</th>').join('')
      + (isState ? '' : '<th>' + esc(SHORT[st] || st) + '<br>same age</th>') + '<th>Malaysia<br>same age</th></tr>';
    let any = false, star = false;
    rowsQ.forEach(x => {
      const v = lv(nk, x, k); if (!v) return;
      any = true;
      const reached = last - Q.indexOf(x), vs = lv(sk, x, k), vm = lv('Malaysia|*', x, k), a = v.length - 1;
      const same = w => w && w.length > a && a > 0 ? pct(w[a], w[0]) : '–';
      const ho = homesOnly(nk, x, k); if (ho) star = true;
      h += '<tr' + (x === q ? ' class="isel"' : '') + '><td class="l">' + x + '</td>' + cell(nf(v[0]) + (ho ? '*' : ''))
        + [0, 1, 2, 3].map(j => j > reached ? cell('·', 'thin') : j + 1 < v.length ? cell(pct(v[j + 1], v[0])) : cell('–', 'thin')).join('')
        + (isState ? '' : cell(same(vs))) + cell(same(vm)) + '</tr>';
    });
    if (any) { const sc = el('div', 'mkscroll'), t = el('table'); t.innerHTML = h; sc.appendChild(t); c3.appendChild(sc); }
    else c3.appendChild(el('p', 'note', 'NAPIC has no launch table of this kind for these quarters' + (k === 'sa' && sa0 ? ': serviced apartments are listed from ' + sa0 + ' launches.' : '.')));
    c3.appendChild(el('p', 'note', '“·” = that age has not been reached yet. “–” = not in NAPIC’s tables: until 2023 they followed each quarter’s launches for 9 months, from 2024 for 12, and a table that did not add up is left out.'
      + (star ? ' * homes only: serviced apartments are listed from ' + sa0 + '.' : '')
      + ' NAPIC prints its own percentages; these are worked out from its counts, because a few printed ones are wrong.'));

    // launches by price, for the quarter picked
    const e = (N().launch[q] || {})[nk] || {};
    const pick = k === 'homes' ? [e.pb] : k === 'sa' ? [e.pb_sa] : [e.pb, e.pb_sa];
    const used = pick.filter(Boolean);
    const c4 = card('Launches by asking price, ' + q, '');
    c4.id = 'mkask';
    if (!used.length) c4.appendChild(el('p', 'note', 'NAPIC gives no price breakdown of ' + KW[k] + ' launched here in ' + q + (k === 'sa' && sa0 ? ' (serviced apartments are listed from ' + sa0 + ')' : '') + '.'));
    else {
      const len = Math.min(...used.flatMap(o => Object.values(o).map(a => a.length)));
      const rows = BANDS.map(b => { const v = [0, 0]; used.forEach(o => { const a = o[b] || []; v[0] += a[0] || 0; v[1] += a[len - 1] || 0; }); return { label: b, a: v[0], b: v[1] }; });
      const age = (len - 1) * 3, soldLab = len > 1 ? 'Sold within ' + age + ' months' : 'Sold';
      c4.querySelector('.note') || c4.appendChild(el('p', 'note', ''));
      c4.querySelector('.note').textContent = KW[k][0].toUpperCase() + KW[k].slice(1) + ' launched in ' + q + ', by asking price (RM). Orange = sold by NAPIC’s newest reading, ' + age + ' months after launch.'
        + (k === 'all' && !e.pb_sa ? ' Homes only: serviced apartments are listed from ' + sa0 + '.' : '');
      c4.appendChild(legend([['var(--blue)', 'Launched'], ['var(--orange)', soldLab]]));
      const h4 = el('div'); c4.appendChild(h4); hbars(h4, rows, soldLab);
      c4.appendChild(tableBox('<tr><th class="l">Price (RM)</th><th>Launched</th><th>' + soldLab + '</th><th>Share sold</th></tr>'
        + rows.map(r => '<tr><td class="l">' + r.label + '</td>' + cell(nf(r.a)) + cell(nf(r.b)) + cell(pct(r.b, r.a)) + '</tr>').join('')));
    }

    // unsold by stage, and the pipeline, side by side on a wide screen
    const two = el('div', 'mktwo'); two.id = 'mkstage'; box.appendChild(two);
    const c5 = el('div', 'mksec'); two.appendChild(c5);
    c5.appendChild(el('h3', '', 'Unsold, by stage, end of ' + qEnd(q)));
    c5.appendChild(el('p', 'note', 'Every unsold unit NAPIC counts here, whatever the switch says.'));
    if (!U) c5.appendChild(el('p', 'note', gapWhy(q, 'status', st)));
    else {
      const tot = [0, 0, 0, 0];
      let u = '<tr><th class="l"></th><th>Landed</th><th>High-rise</th><th>Serviced<br>apts</th><th>SOHO</th><th>Total</th></tr>';
      [['c', 'Completed'], ['u', 'Being built'], ['n', 'Not started']].forEach(([s2, nm]) => {
        const r = U[s2] || [0, 0, 0, 0]; r.forEach((x, i) => tot[i] += x);
        u += '<tr><td class="l">' + nm + '</td>' + r.map(x => cell(nf(x))).join('') + cell(nf(r.reduce((a, b) => a + b, 0))) + '</tr>';
      });
      u += '<tr class="tot"><td class="l">All unsold</td>' + tot.map(x => cell(nf(x))).join('') + cell(nf(tot.reduce((a, b) => a + b, 0))) + '</tr>';
      const sc = el('div', 'mkscroll'), t = el('table'); t.innerHTML = u; sc.appendChild(t); c5.appendChild(sc);
      c5.appendChild(el('p', 'note', 'High-rise = condominiums, apartments and flats (low-cost flats too). Landed includes low-cost houses.'));
    }
    const c6 = el('div', 'mksec'); two.appendChild(c6);
    c6.appendChild(el('h3', '', 'Homes in the pipeline, ' + q));
    c6.appendChild(el('p', 'note', 'Homes only: NAPIC counts serviced apartments with commercial property.'));
    if (!Sp) c6.appendChild(el('p', 'note', gapWhy(q, 'stock', st)));
    else {
      const na = cell('·', 'thin'), qv = v => v ? nf(v[0]) : '–';
      const p = '<tr><th class="l"></th><th>' + q + '</th><th>' + qYtd(q).replace(' ', '<br>') + '</th><th>At end<br>' + qEnd(q) + '</th><th>of which<br>high-rise</th></tr>'
        + '<tr class="grp"><td class="l" colspan="5">Homes now</td></tr>'
        + [['Existing homes', Sp.ex], ['Being built', Sp.inc], ['Approved, not started', Sp.pl]].map(([nm, v]) => '<tr><td class="l">' + nm + '</td>' + na + na + cell(nf(v[0])) + cell(nf(v[1])) + '</tr>').join('')
        + '<tr class="grp"><td class="l" colspan="5">Moving through</td></tr>'
        + [['Completed', 'co'], ['Construction started', 'st'], ['Newly approved', 'np']].map(([nm, key]) => '<tr><td class="l">' + nm + '</td>' + cell(qv(Sp[key + '_q'])) + cell(nf(Sp[key][0])) + na + cell(nf(Sp[key][1])) + '</tr>').join('');
      const sc = el('div', 'mkscroll'), t = el('table'); t.innerHTML = p; sc.appendChild(t); c6.appendChild(sc);
      c6.appendChild(el('p', 'note', 'NAPIC’s stock table runs from January to date; one quarter alone is that table minus the one before'
        + (q.endsWith('Q1') ? '' : ' (“–” where the one before is not shown)') + '. “Of which high-rise” is for the January-to-date and end figures.'));
    }

    every(nk, st, q, k);
  }
  /* every area in the state, the quarter and kind picked; tap a heading to sort, a row to pick it */
  function every(nk, st, q, k) {
    const c = el('div', 'mksec'); c.id = 'mkevery'; $id('mks').appendChild(c);
    c.appendChild(el('h3', '', 'Every area in ' + st + ', ' + q));
    c.appendChild(el('p', 'note', 'Launches and unsold follow the switch; homes being built, approved and sold are homes only. Tap a heading to sort, an area to pick it.'));
    const rowOf = key => { const v = lv(key, q, k), ss = ((N().sales[q] || {})[key] || [])[3], so = (N().stock[q] || {})[key];
      return { key, name: key.endsWith('|*') ? st + ' total' : key.split('|')[1], l: v ? v[0] : null, s3: v && v.length > 1 && v[0] ? v[1] / v[0] : null,
        uc: uv(key, q, 'c', k), uu: uv(key, q, 'u', k), inc: so ? so.inc[0] : null, pl: so ? so.pl[0] : null, sales: ss === undefined ? null : ss }; };
    const cols = [['name', 'Area', 'l'], ['l', 'Launched'], ['s3', 'Sold in<br>3 months'], ['uc', 'Completed,<br>unsold'], ['uu', 'Being built,<br>unsold'],
                  ['inc', 'Homes<br>being built'], ['pl', 'Homes<br>approved'], ['sales', 'Home<br>sales']];
    const rows = N().areas[st].map(a => rowOf(st + '|' + a));
    if (S.esort) rows.sort((a, b) => { const x = a[S.esort], z = b[S.esort];
      if (typeof x === 'string') return S.edir * x.localeCompare(z);
      return (x === null) - (z === null) || S.edir * ((x || 0) - (z || 0)); });
    rows.push(Object.assign(rowOf(st + '|*'), { tot: 1 }));
    const t = el('table'); t.className = 'mkevery';
    const hr = el('tr');
    cols.forEach(([key, txt, cls]) => {
      const th = el('th', (cls || '') + ' s'); th.innerHTML = txt + (S.esort === key ? (S.edir > 0 ? ' ▲' : ' ▼') : '');
      th.onclick = () => { if (S.esort !== key) { S.esort = key; S.edir = key === 'name' ? 1 : -1; } else if (S.edir === (key === 'name' ? 1 : -1)) S.edir = -S.edir; else S.esort = null; supply(); };
      hr.appendChild(th);
    });
    const th = el('thead'); th.appendChild(hr); t.appendChild(th);
    const tb = el('tbody');
    rows.forEach(r => {
      const tr = el('tr', r.tot ? 'tot' : r.key === nk ? 'isel' : '');
      cols.forEach(([key, , cls]) => tr.appendChild(el('td', cls || '', key === 'name' ? r.name : key === 's3' ? (r.s3 === null ? '–' : (r.s3 * 100).toFixed(1) + '%') : nf(r[key]))));
      if (!r.tot) {
        tr.style.cursor = 'pointer';
        tr.onclick = () => {
          const a = r.key.split('|')[1];
          S.area = st === 'Johor' && a === 'Johor Bahru' ? (r.key === nk ? S.area : 'Johor|' + (D.areas.Johor.find(x => x.startsWith('Johor Bahru · ')) || '*')) : r.key;
          S.show = 30; controls(); figures(); toSection('mkareah');
        };
      }
      tb.appendChild(tr);
    });
    t.appendChild(tb); const sc = el('div', 'mkscroll'); sc.appendChild(t); c.appendChild(sc);
    const pre = (N().preliminary || []).includes(q + '|' + st);
    c.appendChild(el('p', 'note', 'Home sales: NAPIC’s full count for ' + q + (pre ? ', preliminary' : '') + '. Johor Bahru opens its busiest mukim.'));
  }

  /* ---------- Prices: NAPIC's full sale count beside the sales with price details ---------- */
  function fileCount(nk, q) {                   // the Market file's sales, all kinds; Johor Bahru district = its mukims added up
    const i = D.quarters.indexOf(q); if (i < 0) return null;
    const keys = nk === 'Johor|Johor Bahru' ? D.areas.Johor.filter(a => a.startsWith('Johor Bahru · ')).map(a => 'Johor|' + a) : [nk];
    let n = 0;
    for (const key of keys) { const tr = ((D.stats[key] || {}).all || {}).trend; if (!tr || !tr[i]) return null; n += tr[i][0]; }
    return n;
  }
  const WITHP = 'Sales with price details (NAPIC open data)';      // her call, 29 Dec 2026: was "This page's file"
  function salesCard() {
    const box = $id('mksales'); if (!box) return; box.textContent = '';
    if (!N()) return;
    const nk = napKey(S.area), st = S.area.split('|')[0];
    box.appendChild(el('h3', '', 'Recorded home sales: NAPIC’s full count'));
    if (!nk) { box.appendChild(el('p', 'note', 'NAPIC’s quarterly tables are read for Kuala Lumpur, Selangor and Johor only, so there is no full count for ' + st + ' here.')); return; }
    const Q = N().quarters, last = Q.length - 1, jb = nk === 'Johor|Johor Bahru';
    const napv = Q.map(x => { const r = (N().sales[x] || {})[nk]; return r ? r[3] : null; }), file = Q.map(x => fileCount(nk, x));
    const pre = x => (N().preliminary || []).includes(x + '|' + st);
    box.appendChild(el('p', 'note', 'Homes sold in ' + napName(nk) + ' by quarter, from NAPIC’s ' + st + ' transaction tables, beside the sales with price details in NAPIC’s open data, which the prices on this page are worked out from.'
      + (jb ? ' NAPIC’s table stops at the district, so both counts here are for the whole of Johor Bahru district (the open data’s seven mukims added up).' : '')
      + ' ' + Q[last] + (pre(Q[last]) ? ' (preliminary)' : '') + ': ' + nf(napv[last]) + ' homes sold in NAPIC’s full count, ' + nf(file[last]) + ' with price details' + (napv[last] && file[last] !== null ? ' (' + pct(file[last], napv[last]) + ')' : '') + '.'));
    const ser = [{ name: 'NAPIC’s full count', color: 'var(--blue)', vals: napv }, { name: WITHP, color: 'var(--orange)', vals: file }];
    box.appendChild(legend(ser.map(s2 => [s2.color, s2.name])));
    const h = el('div'); box.appendChild(h);
    qchart(h, Q, ser, { type: 'bars', xlab: yearAtQ1, aria: 'Recorded home sales by quarter, NAPIC’s full count against the sales with price details',
      tip: i => (napv[i] && file[i] !== null ? [{ value: pct(file[i], napv[i]), label: 'with price details, as a share of the full count' }] : []).concat(pre(Q[i]) ? [{ value: 'preliminary', label: 'NAPIC revises it in its next table' }] : []) });
    box.appendChild(el('p', 'note', 'The sales with price details also include serviced apartments and SOHOs, which NAPIC’s full count leaves out, so the real gap is wider than this. They start in ' + D.quarters[0] + '. NAPIC marks its newest figures preliminary and revises them in the next table.'));
    box.appendChild(tableBox('<tr><th class="l">Quarter</th><th>Landed</th><th>High-rise</th><th>Plots and<br>others</th><th>NAPIC’s<br>full count</th><th>With price<br>details</th><th>Share of<br>full count</th></tr>'
      + Q.map((x, i) => { const r = (N().sales[x] || {})[nk] || [null, null, null, null];
        return '<tr><td class="l">' + x + (pre(x) ? ' <span class="mktag">preliminary</span>' : '') + '</td>' + r.map(v => cell(nf(v))).join('') + cell(nf(file[i])) + cell(file[i] !== null && r[3] ? pct(file[i], r[3]) : '–') + '</tr>'; }).reverse().join('')));
  }
  function hpiCard() {
    const box = $id('mkhpi'); if (!box) return; box.textContent = '';
    const H = N() && N().hpi; if (!H || !H.index || !H.index.Malaysia) return;
    const st = S.area.split('|')[0], has = !!H.index[st], Q = H.quarters, last = Q.length - 1;
    box.appendChild(el('h3', '', 'House price index'));
    box.appendChild(el('p', 'note', has ? st + ', ' + Q[last] + ': index ' + H.index[st][last].toFixed(1) + ', all-house price RM ' + nf(H.price[st][last]) + '. Malaysia: ' + H.index.Malaysia[last].toFixed(1) + ', RM ' + nf(H.price.Malaysia[last]) + '. By state only, so every area in ' + st + ' shows the same line.'
      : 'NAPIC publishes no index for ' + st + ', so only Malaysia is drawn.'));
    const ser = (has ? [{ name: SHORT[st] || st, color: 'var(--blue)', vals: H.index[st], p: H.price[st] }] : []).concat([{ name: 'Malaysia', color: 'var(--orange)', vals: H.index.Malaysia, p: H.price.Malaysia }]);
    if (ser.length > 1) box.appendChild(legend(ser.map(s2 => [s2.color, s2.name])));
    const h = el('div'); box.appendChild(h);
    qchart(h, Q, ser, { type: 'lines', xlab: yearAtQ1, ends: true, tfmt: v => v.toFixed(1), aria: 'House price index by quarter',
      tip: i => ser.map(s2 => ({ value: 'RM ' + nf(s2.p[i]), label: s2.name + ' all-house price' })).concat(Q[i] === H.preliminary ? [{ value: 'preliminary' }] : []) });
    box.appendChild(tableBox('<tr><th class="l">Quarter</th>' + ser.map(s2 => '<th>' + esc(s2.name) + '<br>index</th><th>' + esc(s2.name) + '<br>price (RM)</th>').join('') + '</tr>'
      + Q.map((x, i) => '<tr><td class="l">' + x + (x === H.preliminary ? ' <span class="mktag">preliminary</span>' : '') + '</td>' + ser.map(s2 => cell(s2.vals[i].toFixed(1)) + cell(nf(s2.p[i]))).join('') + '</tr>').reverse().join('')));
    box.appendChild(el('p', 'note', 'Malaysian House Price Index (2010 = 100) and NAPIC’s all-house price for the same quarter, from NAPIC’s MHPI tables. ' + (H.preliminary ? H.preliminary + ' is preliminary.' : '')));
  }

  /* ---------- Buyers: Bank Negara's loan approvals (Malaysia only) ---------- */
  const monthName = m => MON[+m.slice(5, 7) - 1] + ' ' + m.slice(0, 4);
  const bn = v => 'RM ' + (v / 1e9).toFixed(1) + 'bn';
  function bnmCard() {
    const box = $id('mkbnm'); if (!box) return; box.textContent = '';
    box.appendChild(el('h3', '', 'Bank loan approvals, Malaysia'));
    const B = T && T.bnm;
    if (!B || !B.months || !B.months.length) { box.appendChild(el('p', 'note', 'Bank Negara’s loan figures are not read yet; the morning launch watch reads them once a week.')); return; }
    const M = B.months, n = M.length, h = B.homes, o = B.nonres;
    const homes = M.map((_, i) => h.approved[i] / h.applied[i] * 100);
    const allp = M.map((_, i) => (h.approved[i] + o.approved[i]) / (h.applied[i] + o.applied[i]) * 100);
    box.appendChild(el('p', 'note', 'Loans the banks approved in the month as a share of the loans applied for in the same month, by ringgit amount, for the whole banking system. Malaysia only: Bank Negara gives no state figures, so this does not follow the area picker.'));
    const kp = el('div', 'mkkpis'), i = n - 1;
    kp.appendChild(kpi('Home loans approved, ' + monthName(M[i]), homes[i].toFixed(1) + '%', bn(h.approved[i]) + ' of ' + bn(h.applied[i]) + ' applied for'));
    kp.appendChild(kpi('All property loans approved, ' + monthName(M[i]), allp[i].toFixed(1) + '%', bn(h.approved[i] + o.approved[i]) + ' of ' + bn(h.applied[i] + o.applied[i]) + ' applied for'));
    const y1 = M.indexOf((+M[i].slice(0, 4) - 1) + M[i].slice(4));    // the same month a year before, if Bank Negara has it
    if (y1 >= 0) kp.appendChild(kpi('Home loans, a year earlier (' + monthName(M[y1]) + ')', homes[y1].toFixed(1) + '%', 'all property ' + allp[y1].toFixed(1) + '%'));
    box.appendChild(kp);
    const ser = [{ name: 'Homes', color: 'var(--blue)', vals: homes }, { name: 'All property', color: 'var(--orange)', vals: allp }];
    // OPR changes inside these months, drawn on the day they were decided
    const oc = oprDecisions().filter(d => d[1] && M.includes(d[0].slice(0, 7)));
    const marks = oc.map(d => ({ i: M.indexOf(d[0].slice(0, 7)), f: (+d[0].slice(8) - 1) / daysIn(d[0]), color: 'var(--muted)' }));
    box.appendChild(legend(ser.map(s2 => [s2.color, s2.name]).concat(oc.length ? [['var(--muted)', 'OPR changed', true]] : [])));
    const ch = el('div'); box.appendChild(ch);
    qchart(ch, M, ser, { type: 'lines', ends: true, yfmt: v => v + '%', tfmt: v => v.toFixed(1) + '%', title: j => monthName(M[j]),
      xlab: m => m.endsWith('-01') ? m.slice(0, 4) : '', aria: 'Share of property loans approved, by month', marks,
      tip: j => [{ value: bn(h.approved[j]) + ' of ' + bn(h.applied[j]), label: 'homes' }, { value: bn(h.approved[j] + o.approved[j]) + ' of ' + bn(h.applied[j] + o.applied[j]), label: 'all property' }]
        .concat(oc.filter(d => d[0].slice(0, 7) === M[j]).map(d => ({ value: oprMove(d), label: 'OPR, ' + dlong(d[0]) }))) });
    box.appendChild(tableBox('<tr><th class="l">Month</th><th>Homes:<br>applied</th><th>approved</th><th>share</th><th>All property:<br>applied</th><th>approved</th><th>share</th></tr>'
      + M.map((m, j) => '<tr><td class="l">' + monthName(m) + '</td>' + cell(bn(h.applied[j])) + cell(bn(h.approved[j])) + cell(homes[j].toFixed(1) + '%')
        + cell(bn(h.applied[j] + o.applied[j])) + cell(bn(h.approved[j] + o.approved[j])) + cell(allp[j].toFixed(1) + '%') + '</tr>').reverse().join('')));
    box.appendChild(el('p', 'note', 'Homes = loans to buy residential property. All property adds non-residential property (shops, offices, factories, land); it is the figure the papers quote. The shares are worked out from Bank Negara’s amounts. '
      + (oc.length ? 'Dashed lines: the days the OPR changed (see below). ' : '')
      + 'Source: Bank Negara Malaysia, loans by purpose (data.bnm.gov.my)' + (B.read ? ', read ' + dmy(B.read) : '') + '. Data and information are subject to Terms of Use for BNM Datasets.'));
  }

  /* ---------- Buyers: the OPR and the SBR (her call, 21 Dec 2026) ----------
     Every Monetary Policy Committee decision from Bank Negara's API, one
     point per meeting. The SBR is the OPR at every bank from 1 Aug 2022, so
     one line carries both; before that each bank set its own Base Rate,
     which is not published, so the SBR is shown from then only. The coming
     meeting dates are kept by hand (data/bnm_mpc_dates.csv), from Bank
     Negara's November statement. */
  const oprDecisions = () => (T && T.opr && T.opr.decisions) || [];
  const daysIn = d => new Date(Date.UTC(+d.slice(0, 4), +d.slice(5, 7), 0)).getUTCDate();
  const dlong = d => +d.slice(8, 10) + ' ' + MON[+d.slice(5, 7) - 1] + ' ' + d.slice(0, 4);
  const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const pc2 = v => v.toFixed(2) + '%';
  const sgn = v => (v > 0 ? '+' : '−') + Math.abs(v).toFixed(2);
  const oprMove = d => !d[1] ? 'held at ' + pc2(d[2]) : (d[1] > 0 ? 'raised ' : 'cut ') + Math.abs(d[1]).toFixed(2) + ' to ' + pc2(d[2]);
  const OPR_FROM = '2020';                      // her window for the Market tabs
  function oprCard() {
    const box = $id('mkopr'); if (!box) return; box.textContent = '';
    box.appendChild(el('h3', '', 'OPR and SBR, Malaysia'));
    const O = T && T.opr, all = oprDecisions();
    if (!O || !all.length) { box.appendChild(el('p', 'note', 'Bank Negara’s OPR decisions are not read yet; the morning launch watch reads them every day.')); return; }
    const sbr0 = O.sbr_from || '2022-08-01', last = all[all.length - 1];
    const D2 = all.filter(d => d[0] >= OPR_FROM), n = D2.length;
    box.appendChild(el('p', 'note', 'The OPR is Bank Negara’s Overnight Policy Rate, decided by its Monetary Policy Committee six times a year. The SBR (Standardised Base Rate) is what new floating-rate home loans are priced on: since ' + dlong(sbr0) + ' it is the OPR, at every bank. Malaysia only: it does not follow the area picker.'));
    // the tiles: today, the last change, the next decision
    const kp = el('div', 'mkkpis');
    kp.appendChild(kpi('OPR and SBR today', pc2(last[2]), 'SBR = OPR at every bank since ' + dlong(sbr0)));
    let lc = all.length - 1; while (lc > 0 && !all[lc][1]) lc--;
    const held = all.length - 1 - lc;
    if (all[lc][1]) kp.appendChild(kpi('Last change, ' + dlong(all[lc][0]), sgn(all[lc][1]),
      'from ' + pc2(all[lc][2] - all[lc][1]) + ' to ' + pc2(all[lc][2]) + (held ? ' · held at the ' + held + ' meeting' + (held > 1 ? 's' : '') + ' since' : '')));
    const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);    // Malaysia's date
    const nx = (O.next || [])[0];
    if (nx) {
      const wd = DAYS[new Date(nx[0] + 'T00:00:00Z').getUTCDay()];
      kp.appendChild(kpi('Next decision', dlong(nx[0]),
        nx[0] < today ? 'decided; Bank Negara’s list adds it a few days later' : nx[0] === today ? 'today, statement at 3pm' : wd + ', statement at 3pm'));
    } else kp.appendChild(kpi('Next decision', '–', 'Bank Negara’s next meeting dates are not entered yet'));
    box.appendChild(kp);
    // one point per meeting since 2020, the level held between meetings
    const xs = D2.map(d => d[0]), sbrAt = xs.findIndex(d => d >= sbr0);
    const ser = [{ name: 'OPR', color: 'var(--blue)', vals: D2.map(d => d[2]) }];
    box.appendChild(legend([['var(--blue)', 'OPR (and SBR, from ' + MON[+sbr0.slice(5, 7) - 1] + ' ' + sbr0.slice(0, 4) + ')'], ['var(--muted)', 'SBR starts', true]]));
    const ch = el('div'); box.appendChild(ch);
    qchart(ch, xs, ser, { type: 'lines', step: true, ends: true, yfmt: pc2, tfmt: pc2, aria: 'OPR at each Monetary Policy Committee meeting since 2020',
      xlab: (x, i) => i === 0 || x.slice(0, 4) !== xs[i - 1].slice(0, 4) ? x.slice(0, 4) : '',
      title: i => 'MPC meeting, ' + dlong(xs[i]),
      marks: sbrAt > 0 ? [{ i: sbrAt, color: 'var(--muted)' }] : [],
      tip: i => [{ value: oprMove(D2[i]), label: 'decision' },
        { value: xs[i] >= sbr0 ? pc2(D2[i][2]) : 'not yet', label: xs[i] >= sbr0 ? 'SBR' : 'SBR (each bank had its own Base Rate)' }] });
    box.appendChild(tableBox('<tr><th class="l">Meeting</th><th class="l">Decision</th><th>OPR after</th><th>SBR</th></tr>'
      + D2.map(d => '<tr><td class="l">' + dlong(d[0]) + '</td><td class="l">' + (d[1] ? '<b>' + (d[1] > 0 ? 'raised ' : 'cut ') + Math.abs(d[1]).toFixed(2) + '</b>' : 'held') + '</td>'
        + cell(pc2(d[2])) + cell(d[0] >= sbr0 ? pc2(d[2]) : '–') + '</tr>').reverse().join('')));
    box.appendChild(el('p', 'note', 'One step along the line per meeting, six a year; it holds its level until the OPR changes. Tap or hover for any meeting. A home loan’s rate is the SBR plus the bank’s own spread, which stays fixed for the life of the loan unless the borrower’s credit risk changes. '
      + 'Banks apply a change a few days after the decision (after the 9 Jul 2025 cut: Maybank on 11 Jul, CIMB on 14 Jul, HSBC on 17 Jul). Before ' + dlong(sbr0) + ' each bank set its own Base Rate, which Bank Negara does not publish as a series. '
      + 'Source: Bank Negara Malaysia, OPR decisions (api.bnm.gov.my), newest ' + dlong(last[0]) + (nx && nx[1] ? '; next meeting dates from ' + nx[1].replace(/^Bank Negara Malaysia, /, 'Bank Negara’s ') : '') + '.'));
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
      const gh = el('h3', '', 'Household income groups · ' + y + ' survey'); gh.id = 'mkgroups'; box.appendChild(gh);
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
    const eh = el('h3', '', 'Every district · ' + y + ' survey'); eh.id = 'mkdist'; box.appendChild(eh);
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
        S.show = 30; controls(); figures(); toSection('mkincome', true);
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
      j.href = '#'; j.onclick = e => { e.preventDefault(); toSection('mktodo', true); };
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

  /* Charts are redrawn to the new width; tables and open "Show as a table"
     boxes stay as they are. A phone's address bar showing or hiding changes
     the height only, so that redraws nothing. */
  let lastW = 0;
  function resize() {
    if (!D || tracker !== 'market' || innerWidth === lastW) return;
    lastW = innerWidth;
    if (S.tab === 'prices') chart();
    document.querySelectorAll('#sec-market .mkc').forEach(h => { if (h._draw && h.offsetParent) h._draw(); });
  }

  return { open, readHash, search, resize };
})();
