/* The Map page (#map). build_dashboard.py drops this file into docs/index.html;
   the figures are in docs/map.json (scripts/map_data.py) and the outlines in
   docs/map-areas.json (scripts/map_areas.py), both fetched the first time Map
   opens, with the libraries in docs/lib/ -- the tracker pages carry none of it.

   Agreed with her (map draft 8-10 Dec 2026, built into the site 10 Dec):
   - a page of its own; the trackers stay the home page;
   - one pin per TEDUH project, coloured by the tracker filter's status (grey =
     its newest reading is older than today); TEDUH's location unless she has
     set her own (data/map_pins/<code>, from "Set the pin"); pins outside
     Malaysia or the project's state go in "Not on map";
   - areas are the Market page's (KL and JB by mukim, else district), shaded by
     NAPIC's typical RM psf or DOSM's household income; tapping one opens its
     figures. No price / income ratio; income shows where the area's typical
     household sits, B40 / M40 / T20, in Malaysia and in its state -- exact
     DOSM figures only, never an estimated district split;
   - her calls, 10 Dec 2026: Google Maps as the base map (its key is served by
     the sign-in Worker from Cloudflare, never in the repository; without it,
     or if Google refuses it, the free OpenFreeMap streets stand in); a circle
     around any spot listing her projects inside it; the rail lines running
     today from the official timetables (scripts/rail.py), with each project's
     nearest station (straight line, within 5 km). NAPIC and DOSM give no exact
     locations, so prices and income stay by area -- never by circle.
   - a phone gets the panel as a bottom sheet: peek, half, full.
   - her calls, 14 Dec 2026: the page opens on Klang Valley, with Klang Valley
     | Johor buttons on the map (REGIONS, shared with the Market page's small
     map); tapping an area zooms into it as well as showing its figures; and
     the search box at the top of the site searches the map while Map is open
     (search()): her projects, areas, rail stations (zoom there with a 1 km
     circle), trackers, and every project matching the words (developers).
     Site data only -- no place or address search.
   - her calls, 15 Dec 2026 ("the map is small and half, blocked by the
     panel"): the page opens full screen (Home, the search box and Exit on a
     bar across the top; Exit is remembered on that device), and the panel is
     hidden until asked for -- a Panel button shows it, Hide panel hides it,
     also remembered. A pick shows a small card on the map instead (area,
     circle, or a tracker / name filter) with More to open the panel. */
const MAP = (() => {
  const $q = s => document.querySelector(s);
  const H = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const E = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
  const fmt = n => n == null ? '–' : Math.round(n).toLocaleString('en-MY');
  const rm = n => n == null ? '–' : (n >= 1e6 ? 'RM ' + (n / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'm' : 'RM ' + Math.round(n / 1000) + 'k');
  const pct = v => v == null ? '–' : Math.round(v * 100) + '%';
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const fdate = d => d ? (+d.slice(8, 10)) + ' ' + MON[+d.slice(5, 7) - 1] + ' ' + d.slice(0, 4) : '–';
  const kmf = k => k < 1 ? Math.round(k * 1000 / 50) * 50 + ' m' : k.toFixed(1) + ' km';
  const LIB = 'lib/';
  const FILES = { leaflet: LIB + 'leaflet-1.9.4.js', leafletCss: LIB + 'leaflet-1.9.4.css', mutant: LIB + 'leaflet-googlemutant-0.16.0.js',
                  maplibre: LIB + 'maplibre-gl-5.24.1.js', maplibreCss: LIB + 'maplibre-gl-5.24.1.css', mll: LIB + 'leaflet-maplibre-gl-0.1.4.js' };

  /* ---- status: the tracker filter's words; grey = an older reading ---- */
  const ST = { selling: ['Selling', '#2a78d6'], stalled: ['No sales in 4 weeks', '#eb6834'],
               soldout: ['Sold out', '#199e70'], nocode: ['No TEDUH code', '#a4abb6'], stale: ['Older reading', '#a4abb6'] };
  const stOf = p => p.stale ? 'stale' : (ST[p.status] ? p.status : 'selling');

  /* ---- Klang Valley | Johor: each framed on where her projects are (the rest
     is a zoom out away). The Market page's small map uses the same two. ---- */
  const REGIONS = [['kv', 'Klang Valley', ['Kuala Lumpur', 'Selangor', 'Putrajaya'],
                    k => /^(Kuala Lumpur|Putrajaya)\|/.test(k) || /^Selangor\|(Petaling|Hulu Langat|Gombak|Klang|Sepang)$/.test(k)],
                   ['jh', 'Johor', ['Johor'], k => /^Johor\|(Johor Bahru · |Kulai$)/.test(k)]];
  const regionOf = key => (REGIONS.find(r => r[2].includes(String(key || '').split('|')[0])) || REGIONS[0])[0];

  let D = null, A = null, map = null, ready = null, sheetAt = 0, gmKey = null, gmRefused = false;
  const blank = () => ({ tab: 'areas', asort: 'shade', base: '', shade: 'psf', b: 'all', per: 'latest', pins: true, fill: true, rail: true,
                         area: null, sort: 'pct', q: '', open: null, shown: 60, sel: null, circle: null, cname: '', r: 2, drawing: false, reg: 'kv',
                         f: { tracker: new Set(), status: new Set(), kind: new Set(), state: new Set(), year: new Set(),
                              sold: new Set(), size: new Set(), price: new Set(), station: new Set() } });
  let S = blank();
  /* Kept per device, not in the address: full screen (on unless she exits it)
     and the panel (hidden unless she opens it). */
  const pref = (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : v === '1'; } catch (e) { return d; } };
  const keep = (k, v) => { try { localStorage.setItem(k, v ? '1' : '0'); } catch (e) {} };
  let FULL = pref('teduh.mapfull', true), PANEL = pref('teduh.mappanel', false);
  const phone = () => innerWidth <= 760;

  /* ---- loading: libraries, the page's data, Google ---- */
  const loaded = {};
  function loadJS(src) {
    if (loaded[src]) return loaded[src];
    return (loaded[src] = new Promise((res, rej) => {
      const s = document.createElement('script'); s.src = src; s.async = true;
      s.onload = () => res(); s.onerror = () => { delete loaded[src]; rej(new Error('could not load ' + src)); };
      document.head.appendChild(s);
    }));
  }
  function loadCSS(href) {
    if (loaded[href]) return loaded[href];
    return (loaded[href] = new Promise(res => {
      const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = href; l.onload = l.onerror = () => res();
      document.head.appendChild(l);
    }));
  }
  const getJSON = (url, v) => fetch(url + '?v=' + encodeURIComponent(v || ''), { credentials: 'same-origin' })
    .then(r => { if (!r.ok) throw new Error(url + ': ' + r.status); return r.json(); });
  /* The outlines, fetched once for the Map page and the Market page's picker. */
  let aP = null;
  const areasJSON = () => aP || (aP = getJSON('map-areas.json', (DATA.map || {}).av).catch(e => { aP = null; throw e; }));
  function outlines() { return Promise.all([loadCSS(FILES.leafletCss), loadJS(FILES.leaflet), areasJSON()]).then(r => r[2]); }
  /* The key comes from the sign-in Worker (Cloudflare secret GOOGLE_MAPS_KEY).
     No Worker (a local copy) or no secret: no key, and the free map is used. */
  function keyOf() {
    return loadJS('maps-key.js').then(() => window.GMAPS_KEY || '', () => '');
  }
  let gP = null;
  function gmLoad() {
    if (gP) return gP;
    gP = new Promise((res, rej) => {
      if (!gmKey) { rej(new Error('Google Maps is not set up yet.')); return; }
      const t = setTimeout(() => rej(new Error('Google Maps did not answer. Showing the free map.')), 15000);
      /* Google calls this when it refuses the key (wrong website restriction,
         billing off, Maps JavaScript API not enabled). */
      window.gm_authFailure = () => {
        gmRefused = true;
        baseErr = 'Google refused the map key, so the free map is shown. In Google Cloud, check the key allows this site’s address and the Maps JavaScript API.';
        if (S.base === 'google' || S.base === 'satellite') useBase('free');
      };
      window.__mpGmReady = () => {
        const lib = window.google && google_maps_import();
        Promise.resolve(lib).then(() => loadJS(FILES.mutant)).then(() => { clearTimeout(t); res(); }, e => { clearTimeout(t); rej(e); });
      };
      loadJS('https://maps.googleapis.com/maps/api/js?key=' + encodeURIComponent(gmKey) + '&v=weekly&loading=async&callback=__mpGmReady')
        .catch(() => { clearTimeout(t); rej(new Error('Google Maps could not load. Showing the free map.')); });
    });
    gP.catch(() => { gP = null; });
    return gP;
  }
  const google_maps_import = () => window.google.maps && window.google.maps.importLibrary ? window.google.maps.importLibrary('maps') : null;

  function open() {
    if (!ready) {
      $q('#mpwrap').hidden = true;
      $q('#mpload').hidden = false;
      $q('#mpload').textContent = 'Loading the map…';
      const M = DATA.map || {};
      ready = Promise.all([loadCSS(FILES.leafletCss), loadJS(FILES.leaflet), getJSON('map.json', M.v), areasJSON(), keyOf()])
        .then(([, , d, a, key]) => { D = d; A = a; gmKey = key; show(); build(); })
        .catch(e => { ready = null; $q('#mpload').textContent = 'The map could not load: ' + e.message + '. Try again in a moment.'; throw e; });
    }
    ready.then(() => { show(); map.invalidateSize(); drawCircle(); toolState(); restyle(); drawRail(); drawPins(); render(); }, () => {});
  }
  function show() { $q('#mpload').hidden = true; $q('#mpwrap').hidden = false; fit(); }

  /* ---- filters: the tracker filter's groups, plus tracker, sold %, size, price, station ---- */
  const BANDS = {
    sold: [['Under 25%', p => p.pct < .25], ['25–49%', p => p.pct >= .25 && p.pct < .5], ['50–74%', p => p.pct >= .5 && p.pct < .75], ['75–99%', p => p.pct >= .75 && p.pct < 1], ['100%', p => p.pct >= 1]],
    size: [['Under 300', p => p.units < 300], ['300–599', p => p.units >= 300 && p.units < 600], ['600–999', p => p.units >= 600 && p.units < 1000], ['1,000+', p => p.units >= 1000]],
    price: [['Under RM500k', p => p.price != null && p.price < 5e5], ['RM500k–1m', p => p.price >= 5e5 && p.price < 1e6], ['RM1m–2m', p => p.price >= 1e6 && p.price < 2e6], ['RM2m+', p => p.price >= 2e6]],
    station: [['Under 500 m', p => p.rail && p.rail.km < .5], ['500 m – 1 km', p => p.rail && p.rail.km >= .5 && p.rail.km < 1],
              ['1–2 km', p => p.rail && p.rail.km >= 1 && p.rail.km < 2], ['2–5 km', p => p.rail && p.rail.km >= 2], ['None within 5 km', p => !p.rail]],
  };
  const band = (k, v) => BANDS[k].find(b => b[0] === v)[1];
  const GROUPS = [
    ['tracker', 'Tracker', () => D.trackers.map(t => [t.key, t.label]), (p, v) => p.trackers.includes(v)],
    ['status', 'Status', () => Object.entries(ST).filter(([k]) => k !== 'nocode').map(([k, v]) => [k, v[0]]), (p, v) => stOf(p) === v],
    ['kind', 'Type', () => [['High-rise', 'High-rise'], ['Landed', 'Landed'], ['Mixed', 'Mixed']], (p, v) => p.kind === v],
    ['state', 'State', () => [...new Set(D.projects.map(p => p.state).filter(Boolean))].sort().map(s => [s, s]), (p, v) => p.state === v],
    ['year', 'APDL year', () => [...new Set(D.projects.map(p => (p.apdl || '').slice(0, 4)).filter(Boolean))].sort().reverse().map(y => [y, y]), (p, v) => (p.apdl || '').startsWith(v)],
    ['station', 'Station', () => BANDS.station.map(b => [b[0], b[0]]), (p, v) => band('station', v)(p)],
    ['sold', 'Sold %', () => BANDS.sold.map(b => [b[0], b[0]]), (p, v) => band('sold', v)(p)],
    ['size', 'Units', () => BANDS.size.map(b => [b[0], b[0]]), (p, v) => band('size', v)(p)],
    ['price', 'Price from', () => BANDS.price.map(b => [b[0], b[0]]), (p, v) => band('price', v)(p)],
  ];
  const passes = (p, skip) => {
    if (S.q) { const q = S.q.toLowerCase(); if (![p.name, p.teduh, p.dev, ...p.codes].some(x => (x || '').toLowerCase().includes(q))) return false; }
    for (const [k, , , fn] of GROUPS) {
      if (k === skip || !S.f[k].size) continue;
      if (![...S.f[k]].some(v => fn(p, v))) return false;
    }
    return true;
  };
  const onMap = () => D.projects.filter(p => p.ll);
  const inCircle = p => !S.circle || dist(S.circle, p.ll) <= S.r;
  const view = () => onMap().filter(p => passes(p) && (!S.area || p.area === S.area) && inCircle(p));
  function dist(a, b) {               // km, straight line
    const R = Math.PI / 180, la1 = a[0] * R, la2 = b[0] * R;
    const h = Math.sin((la2 - la1) / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin((b[1] - a[1]) * R / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(h));
  }

  /* ---- shading: NAPIC psf or DOSM income; B40 / M40 / T20 from DOSM's percentiles ---- */
  const GRP = { b40: ['B40', 'bottom 40%'], m40: ['M40', 'middle 40%'], t20: ['T20', 'top 20%'] };
  function groupOf(state, y, v) {
    const g = (D.groups[state] || {})[y]; if (!g || v == null) return null;
    return v <= g.b40.max ? 'b40' : v < g.t20.min ? 'm40' : 't20';
  }
  const grpRange = (g, k) => k === 'b40' ? 'up to RM ' + fmt(g.b40.max) : k === 'm40' ? 'RM ' + fmt(g.m40.min) + ' – ' + fmt(g.m40.max) : 'RM ' + fmt(g.t20.min) + ' and above';
  const gpill = (k, title) => k ? `<span class="gp ${k}"${title ? ` title="${H(title)}"` : ''}>${GRP[k][0]}</span>` : '';
  const incYear = () => { const y = S.per === 'latest' ? 9999 : +S.per; return D.incomeYears.filter(x => x <= y).pop() || D.incomeYears[0]; };
  const perLabel = () => (D.periods.find(p => p[0] === S.per) || D.periods[0] || ['', ''])[1];
  function areaVal(a) {
    const st = ((D.stats[a.key] || {})[S.b] || {}).per;
    const s = st ? st[S.per] : null;
    const inc = (D.income[a.dist] || {})[incYear()];
    if (S.shade === 'income') return inc ? { v: inc.median, n: 99, inc } : null;
    return s ? { v: s.psf, n: s.n, s } : null;
  }
  const BLUES = ['#e3eefb', '#b9d3f3', '#86b3e9', '#4f8fdc', '#2a78d6', '#1b55a3'];
  let breaks = [];
  function makeBreaks() {
    const seen = new Set();                     // income is by district: KL's and JB's mukims count once
    const vs = A.areas.filter(a => { const k = S.shade === 'income' ? a.dist : a.key; if (seen.has(k)) return false; seen.add(k); return true; })
      .map(areaVal).filter(x => x && x.v != null && x.n >= 20).map(x => x.v).sort((a, b) => a - b);
    breaks = vs.length ? [1, 2, 3, 4, 5].map(i => vs[Math.min(vs.length - 1, Math.floor(vs.length * i / 6))]) : [];
  }
  function colourOf(x) {
    if (!x || x.v == null) return null;
    let i = 0; while (i < breaks.length && x.v > breaks[i]) i++;
    return BLUES[i];
  }
  const ownState = a => a.dist.split('|')[0] === a.dist.split('|')[1];
  const grpText = v => { const k = groupOf('Malaysia', incYear(), v); return k ? ' · ' + GRP[k][0] : ''; };
  const valText = (x, a) => x == null || x.v == null ? (S.shade === 'income' ? 'no income figure' : 'not enough sales')
    : S.shade === 'psf' ? 'RM ' + fmt(x.v) + ' psf'
    : 'RM ' + fmt(x.v) + ' a month (median)' + (x.inc.above_malaysia != null ? ' · earns more than ' + x.inc.above_malaysia + '% of households in Malaysia' + grpText(x.v).replace(' · ', ' (') + ')'
      + (!ownState(a) && x.inc.above_state != null ? ', ' + x.inc.above_state + '% in ' + a.state + ' (' + GRP[groupOf(a.state, incYear(), x.v)][0] + ')' : '') : '');
  const shortVal = x => S.shade === 'psf' ? fmt(x.v) + ' psf' : 'RM ' + fmt(x.v) + grpText(x.v);

  /* ---- the map ---- */
  let base = null, baseErr = '', areaLayer = null, labelLayer = null, pinLayer = null, railLayer = null, circleLayer = null;
  const shapes = {};
  const FREE_ATTR = '<a href="https://openfreemap.org" target="_blank" rel="noopener">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/" target="_blank" rel="noopener">OpenMapTiles</a> Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>';
  function build() {
    map = L.map('mpmap', { zoomControl: true, preferCanvas: true, tap: true }).setView([3.0, 102.4], 8);
    map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
    map.attributionControl.addAttribution('Areas: <a href="https://www.geoboundaries.org" target="_blank" rel="noopener">geoBoundaries</a>');
    if (D.rail) map.attributionControl.addAttribution('Rail: <a href="https://data.gov.my" target="_blank" rel="noopener">data.gov.my</a>');
    const pane = (n, z, events) => { map.createPane(n); map.getPane(n).style.zIndex = z; if (!events) map.getPane(n).style.pointerEvents = 'none'; return n; };
    pane('areas', 350, true); pane('circle', 380, false); pane('rail', 420, true); pane('pins', 460, true); pane('labels', 520, false);
    areaLayer = L.geoJSON(A.geo, {
      pane: 'areas', renderer: L.svg({ pane: 'areas' }),
      style: () => ({ weight: 1, color: '#6b7280', fillOpacity: .45 }),
      onEachFeature: (f, lyr) => {
        const a = A.areas.find(x => x.key === f.properties.key); if (!a) return;
        shapes[a.key] = lyr;
        lyr.on('click', e => {
          L.DomEvent.stopPropagation(e);
          if (S.drawing) { setCircle([e.latlng.lat, e.latlng.lng]); return; }
          if (S.area !== a.key) pickArea(a.key);
        });
      }
    }).addTo(map);
    labelLayer = L.layerGroup().addTo(map);
    railLayer = L.layerGroup().addTo(map);
    pinLayer = L.layerGroup().addTo(map);
    circleLayer = L.layerGroup().addTo(map);
    pinRenderer = L.canvas({ pane: 'pins', tolerance: 6 });
    railRenderer = L.canvas({ pane: 'rail', tolerance: 4 });
    map.on('zoomend', () => { labels(); drawRail(); });
    /* The pins and the rail are drawn on canvases above the areas, so a tap on
       an area reaches the map, not its outline (found 14 Dec 2026: no area
       could be tapped). The area under the tap is looked up here. Tapping the
       picked area again keeps it (a tap that only closes a card must not drop
       it); a tap outside every area, or Close, does. */
    map.on('click', e => {
      if (S.drawing) { setCircle([e.latlng.lat, e.latlng.lng]); return; }
      const a = areaAt([e.latlng.lat, e.latlng.lng]);
      if (a) { if (S.area !== a.key) pickArea(a.key); return; }
      if (S.area) pickArea(null);
    });
    /* With a mouse, the area under the pointer is named with its figure --
       for the same reason, looked up here rather than on the outline. */
    if (matchMedia('(hover: hover)').matches) {
      const tip = L.tooltip({ className: 'mptip', direction: 'top', offset: [0, -10] });
      let hov = null;
      const off = () => { if (hov) { map.closeTooltip(tip); hov = null; } };
      map.on('mousemove', e => {
        const onDrawn = [pinRenderer, railRenderer].some(r => r && r._container && r._container.classList.contains('leaflet-interactive'));
        const a = onDrawn || S.drawing ? null : areaAt([e.latlng.lat, e.latlng.lng]);
        if (!a) { off(); return; }
        tip.setLatLng(e.latlng);
        if (a !== hov) { hov = a; tip.setContent(H(a.label) + ' · ' + H(valText(areaVal(a), a))); map.openTooltip(tip); }
      });
      map.on('mouseout zoomstart', off);
    }
    /* The circle tool sits under the zoom buttons. */
    const Tool = L.Control.extend({ options: { position: 'topleft' }, onAdd: () => {
      const b = L.DomUtil.create('button', 'mptool'); b.type = 'button'; b.id = 'mpctool';
      b.title = 'Draw a circle: tap the map where it should be centred';
      L.DomEvent.disableClickPropagation(b);
      b.onclick = () => { S.drawing = !S.drawing; if (S.drawing && phone() && PANEL) sheet(0); toolState(); render(); };
      return b;
    } });
    map.addControl(new Tool());
    /* Klang Valley | Johor, top right: frames the region; a pick stays picked. */
    const Reg = L.Control.extend({ options: { position: 'topright' }, onAdd: () => {
      const d = L.DomUtil.create('div', 'mpreg'); d.id = 'mpreg';
      L.DomEvent.disableClickPropagation(d);
      for (const [k, t] of REGIONS) {
        const b = L.DomUtil.create('button', '', d); b.type = 'button'; b.dataset.r = k; b.textContent = t;
        b.onclick = () => fitRegion(k);
      }
      return d;
    } });
    map.addControl(new Reg());
    const Btn = (pos, id, html, title, fn) => new (L.Control.extend({ options: { position: pos }, onAdd: () => {
      const b = L.DomUtil.create('button', 'mptool'); b.type = 'button'; b.id = id; b.innerHTML = html; b.title = title;
      L.DomEvent.disableClickPropagation(b); b.onclick = fn; return b;
    } }))();
    map.addControl(Btn('topright', 'mppbtn', '&#9776; Panel', 'Show the panel: figures, layers, filters and lists', () => setPanel(true)));
    map.addControl(Btn('topleft', 'mpfbtn', '&#10529; Full screen', 'Fill the screen with the map', () => setFull(true)));
    $q('#mpfbtn').hidden = FULL;
    $q('#mphide').onclick = () => setPanel(false);
    $q('#mpexit').onclick = () => setFull(false);
    $q('#mphome').onclick = () => { route(null); window.render(); scrollTo(0, 0); };   // the page's render, not the map's
    sheetHandle();
    if (!S.base) S.base = gmKey ? 'google' : 'free';
    useBase(S.base);
    drawRail();
    if (S.circle) drawCircle();
    panelState();
    if (S.circle) { S.reg = circleReg(); map.fitBounds(L.latLng(S.circle).toBounds(S.r * 2200), pad(1)); }
    else if (S.area && shapes[S.area]) { S.reg = regionOf(S.area); map.fitBounds(shapes[S.area].getBounds(), pad(1)); }
    else fitRegion(S.reg);
    toolState(); regState();
  }
  /* Room around something being framed: for the card at the bottom, or the
     panel when it is open (on the right; on a phone the sheet at height i). */
  const pad = (i, card = true) => ({ paddingTopLeft: [16, 16],
    paddingBottomRight: [!phone() && PANEL ? 396 : 16, phone() && PANEL ? SHEETS()[i == null ? sheetAt : i] + 12 : card ? 130 : 20] });
  const circleReg = () => S.circle && S.circle[0] < 2.6 ? 'jh' : 'kv';     // Johor is south of 2.6 N
  function fitRegion(k) {
    S.reg = k;
    const core = REGIONS.find(r => r[0] === k)[3];
    const ls = Object.keys(shapes).filter(core).map(x => shapes[x]);
    if (ls.length) map.fitBounds(L.featureGroup(ls).getBounds(), pad(sheetAt === 2 ? 1 : sheetAt, false));
    regState(); hash();
  }
  function regState() {
    const d = $q('#mpreg'); if (!d) return;
    d.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.r === S.reg));
  }
  let pinRenderer = null, railRenderer = null;

  const BASES = () => [...(gmKey && !gmRefused ? [['google', 'Google'], ['satellite', 'Satellite']] : []), ['free', 'Free map'], ['plain', 'Plain']];
  async function useBase(k) {
    S.base = k;
    if (base) { map.removeLayer(base); base = null; }
    if (k === 'google' || k === 'satellite') {
      try {
        await gmLoad();
        if (S.base !== k) return;               // she switched again while Google loaded
        base = L.gridLayer.googleMutant({ type: k === 'satellite' ? 'hybrid' : 'roadmap', maxZoom: 21 }).addTo(map);
        base.bringToBack();
      } catch (e) {
        if (gmKey) baseErr = e.message;
        return useBase('free');
      }
    } else if (k === 'free') {
      try {
        await Promise.all([loadCSS(FILES.maplibreCss), loadJS(FILES.maplibre)]);
        await loadJS(FILES.mll);
        if (S.base !== k) return;
        base = L.maplibreGL({ style: 'https://tiles.openfreemap.org/styles/positron', attribution: FREE_ATTR, interactive: false }).addTo(map);
        const ml = base.getMaplibreMap && base.getMaplibreMap();
        if (ml) ml.on('error', () => { baseErr = 'The street map could not load. Try Plain.'; tag(); });
      } catch (e) { baseErr = 'The street map could not load. Try Plain.'; base = null; }
    }
    restyle(); render();
  }
  const onStreets = () => S.base !== 'plain';

  /* Each area's figure written on the map once the area is big enough on
     screen: name and figure when roomy, the figure alone when not. */
  /* Which areas get a label is unchanged; bigger areas now place first, and a
     label that would overlap one already placed waits until she zooms in, so
     central KL no longer piles its labels on top of each other (redesign). */
  function labels() {
    labelLayer.clearLayers();
    if (!S.fill) return;
    const placed = [], cand = [];
    for (const a of A.areas) {
      const lyr = shapes[a.key]; if (!lyr) continue;
      const b = lyr.getBounds(), p1 = map.latLngToContainerPoint(b.getNorthWest()), p2 = map.latLngToContainerPoint(b.getSouthEast());
      const w = p2.x - p1.x, h = p2.y - p1.y;
      if (w < 46 || h < 22) continue;
      cand.push([a, w, h]);
    }
    cand.sort((x, y) => y[1] * y[2] - x[1] * x[2]);
    for (const [a, w, h] of cand) {
      const x = areaVal(a);
      const v = x && x.v != null ? shortVal(x) : '–';
      const big = w > 100 && h > 40;
      const c = map.latLngToContainerPoint(a.lab), bw = Math.max(v.length * 7.2, big ? a.label.length * 5.8 : 0) + 16, bh = big ? 32 : 20;
      const r = [c.x - bw / 2 - 3, c.y - bh / 2 - 3, c.x + bw / 2 + 3, c.y + bh / 2 + 3];
      if (placed.some(q => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) continue;
      placed.push(r);
      const html = (big ? `<small>${H(a.label)}</small>` : '') + `<b>${H(v)}</b>`;
      labelLayer.addLayer(L.marker(a.lab, { pane: 'labels', interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'mplab', html: `<div>${html}</div>`, iconSize: [0, 0] }) }));
    }
  }
  function restyle() {
    if (!areaLayer) return;
    makeBreaks();
    areaLayer.eachLayer(l => {
      const a = A.areas.find(x => x.key === l.feature.properties.key); if (!a) return;
      const x = areaVal(a), c = colourOf(x), on = S.area === a.key;
      l.setStyle({ fillColor: c || '#ffffff', fillOpacity: !S.fill ? 0 : c ? (x.n < 20 ? .15 : (onStreets() ? .4 : .55)) : .1,
                   weight: on ? 3 : 1, color: on ? '#111827' : '#6b7280', dashArray: c ? null : '3 3' });
      if (on) l.bringToFront();
    });
    legend(); labels();
  }
  function drawPins() {
    if (!pinLayer) return;
    pinLayer.clearLayers();
    if (!S.pins) return;
    for (const p of view()) {
      const c = ST[stOf(p)][1], on = S.sel === p.id;
      const m = L.circleMarker(p.ll, { renderer: pinRenderer, radius: on ? 9 : 6, weight: on ? 3 : 1.5, color: on ? '#111827' : '#fff', fillColor: c, fillOpacity: .95 });
      m.on('click', e => { L.DomEvent.stopPropagation(e); if (S.drawing) { setCircle(p.ll); return; } openCard(p); });
      m.bindTooltip(H(p.name), { className: 'mptip', direction: 'top', offset: [0, -6] });
      pinLayer.addLayer(m);
    }
  }
  /* Rail: Rapid KL along the track; KTM station to station (dashed), since
     KTM's timetable has no track. Stations from zoom 12. */
  function drawRail() {
    if (!railLayer) return;
    railLayer.clearLayers();
    if (!S.rail || !D.rail) return;
    const z = map.getZoom(), lines = [...D.rail.lines].sort((a, b) => (a.drawn === 'track') - (b.drawn === 'track'));
    for (const ln of lines) {
      for (const path of ln.paths) {
        const pl = L.polyline(path, { renderer: railRenderer, color: ln.colour, weight: ln.drawn === 'track' ? (z >= 12 ? 5 : 3.5) : 2.5,
                                      opacity: .9, dashArray: ln.drawn === 'track' ? null : '6 5', interactive: true });
        pl.bindTooltip(H(ln.name) + (ln.drawn === 'track' ? '' : ' (drawn station to station)'), { sticky: true, className: 'mptip' });
        pl.on('click', e => { if (S.drawing) { L.DomEvent.stopPropagation(e); setCircle([e.latlng.lat, e.latlng.lng]); } });
        railLayer.addLayer(pl);
      }
    }
    if (z < 12) return;
    const col = {}; D.rail.lines.forEach(l => { col[l.id] = l; });
    for (const s of D.rail.stations) {
      const ln = col[s.lines[0]] || {};
      const m = L.circleMarker(s.ll, { renderer: railRenderer, radius: z >= 14 ? 5 : 3.5, weight: 2, color: ln.colour || '#555', fillColor: '#fff', fillOpacity: 1 });
      m.bindTooltip(H(s.name) + '<br><small>' + s.lines.map(i => H((col[i] || {}).name || i)).join(', ') + '</small>', { className: 'mptip', direction: 'top', offset: [0, -4] });
      m.on('click', e => { if (S.drawing) { L.DomEvent.stopPropagation(e); setCircle(s.ll); } });
      railLayer.addLayer(m);
    }
  }

  /* ---- the circle: her projects within 1-5 km of a spot ---- */
  const RADII = [1, 2, 3, 5];
  function setCircle(ll, name) {
    S.circle = [Math.round(ll[0] * 1e5) / 1e5, Math.round(ll[1] * 1e5) / 1e5];
    S.cname = name || ''; S.reg = circleReg(); regState();
    S.drawing = false; S.area = null; S.shown = 60; S.tab = 'projects';
    drawCircle(); toolState(); restyle(); drawPins(); render();
    $q('#mpscroll').scrollTop = 0;
    if (phone() && PANEL) sheet(1);
  }
  function drawCircle() {
    circleLayer.clearLayers();
    if (!S.circle) return;
    circleLayer.addLayer(L.circle(S.circle, { pane: 'circle', radius: S.r * 1000, color: '#111827', weight: 2, dashArray: '6 4', fillColor: '#111827', fillOpacity: .06, interactive: false }));
    const c = L.circleMarker(S.circle, { pane: 'pins', radius: 4, color: '#111827', weight: 2, fillColor: '#fff', fillOpacity: 1, interactive: false });
    circleLayer.addLayer(c);
  }
  function clearCircle() { S.circle = null; S.cname = ''; S.drawing = false; circleLayer.clearLayers(); toolState(); restyle(); drawPins(); render(); }
  function toolState() {
    const b = $q('#mpctool'); if (!b) return;
    b.classList.toggle('on', S.drawing);
    b.innerHTML = S.drawing ? 'Tap the map' : (S.circle ? 'Move circle' : 'Circle');
    $q('#mpmap').classList.toggle('mpdraw', S.drawing);
  }
  function circlePanel() {
    const box = $q('#mpcircle');
    if (!S.circle) { box.hidden = true; return; }
    box.hidden = false;
    const ps = view(), here = areaAt(S.circle);
    const unsold = ps.reduce((t, p) => t + Math.max(0, p.units - p.sold), 0);
    box.innerHTML = `<h3><span class="grow">Circle · ${S.r} km around ${S.cname ? H(S.cname) : 'a spot'}</span><a href="#" id="mpcx">Clear</a></h3>
      <div class="mpradii"></div>
      <div class="kp">${[['Your projects', fmt(ps.length), (nFilters() ? 'with the filters' : 'all trackers')],
        ['Units', fmt(ps.reduce((t, p) => t + p.units, 0)), fmt(ps.reduce((t, p) => t + p.sold, 0)) + ' sold'],
        ['Unsold', fmt(unsold), 'units, today'],
        ['Sold this week', fmt(ps.reduce((t, p) => t + Math.max(0, p.wNew || 0), 0)), 'net, Friday to Friday']]
        .map(([t, v, s]) => `<div><small>${t}</small><b>${v}</b><small>${s}</small></div>`).join('')}</div>
      <p class="note">${here ? `The centre is in <a href="#" id="mpcarea">${H(here.label)}</a> — tap for its prices and income. ` : ''}NAPIC prices and DOSM income stay by area: neither gives exact locations. Straight-line distances. Tap <b>Move circle</b>, then the map, to move it.</p>`;
    const rr = box.querySelector('.mpradii');
    rr.append(seg(RADII.map(r => [r, r + ' km']), S.r, r => { S.r = r; drawCircle(); drawPins(); render(); }));
    $q('#mpcx').onclick = e => { e.preventDefault(); clearCircle(); };
    if (here) $q('#mpcarea').onclick = e => { e.preventDefault(); S.circle = null; S.cname = ''; circleLayer.clearLayers(); toolState(); pickArea(here.key); };
  }
  const areaAt = ll => A.areas.find(a => shapes[a.key] && shapes[a.key].getBounds().contains(ll) && inside(shapes[a.key], ll));
  function inside(lyr, ll) {
    const pt = [ll[1], ll[0]];
    const g = lyr.feature.geometry, polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
    const inRing = r => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      if ((r[i][1] > pt[1]) !== (r[j][1] > pt[1]) && pt[0] < (r[j][0] - r[i][0]) * (pt[1] - r[i][1]) / ((r[j][1] - r[i][1]) || 1e-12) + r[i][0]) c = !c; } return c; };
    return polys.some(p => inRing(p[0]) && !p.slice(1).some(inRing));
  }

  /* ---- a project's card ---- */
  const gmaps = ll => 'https://www.google.com/maps/search/?api=1&query=' + ll[0] + ',' + ll[1];
  const gview = ll => 'https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=' + ll[0] + ',' + ll[1];
  const pinLink = (p, ll) => 'https://github.com/' + DATA.repo + '/new/main/data/map_pins?filename=' + encodeURIComponent(p.code)
    + '&value=' + encodeURIComponent((ll ? ll.join(', ') : 'paste the latitude, longitude here') + '\n');
  const stationText = p => p.rail ? `${H(p.rail.name)} · ${kmf(p.rail.km)}<br><small>${p.rail.lines.map(H).join(', ')}</small>` : 'none within 5 km';
  function openCard(p, fly, z) {
    S.sel = p.id;
    const c = E('div', 'pc'), stc = ST[stOf(p)];
    c.innerHTML = `<h4>${H(p.name)}</h4><div class="sub">${H(p.dev)}${p.teduh ? '<br>TEDUH: ' + H(p.teduh) : ''}<br>${H(p.codeDisp)} · ${p.trackerLabels.map(H).join(', ')}</div>
      <span class="st" style="background:${stc[1]}">${stc[0]}${p.stale ? ' · as at ' + fdate(p.stale) : ''}</span>
      <table><tr><td>APDL date</td><td>${fdate(p.apdl)}</td></tr>
      <tr><td>Sold</td><td>${fmt(p.sold)} of ${fmt(p.units)} · ${pct(p.pct)}</td></tr>${p.pct > 1 ? '<tr><td colspan="2" class="warn">TEDUH shows more sold than your total units.</td></tr>' : ''}
      <tr><td>Unsold</td><td>${fmt(Math.max(0, p.units - p.sold))}</td></tr>
      <tr><td>New this week</td><td>${p.wNew > 0 ? '+' : ''}${fmt(p.wNew)}</td></tr>
      <tr><td>4-week pace</td><td>${p.pace == null ? '–' : p.pace.toFixed(1) + ' a week'}</td></tr>
      ${p.price != null ? `<tr><td>Price from</td><td>${rm(p.price)}</td></tr>` : ''}
      <tr><td>Nearest station</td><td>${D.rail ? stationText(p) : '–'}</td></tr>
      <tr><td>Area</td><td>${H(p.areaLabel || 'outside the four states')}</td></tr></table>
      <div class="acts"><a href="#" class="go" data-a="tracker">Open in ${H(p.trackerLabels[0])}</a></div>
      <div class="acts2"><a href="${gmaps(p.ll)}" target="_blank" rel="noopener">Google Maps ↗</a>
        <a href="#" data-a="sv">Street View</a>
        <a href="${pinLink(p, p.ll)}" target="_blank" rel="noopener" title="Opens GitHub to set this project's pin; committing the file is the answer">Wrong place? Set the pin</a></div>
      <div class="pinby">${p.by === 'you' ? 'Your pin' + (p.pinNote ? ': ' + H(p.pinNote) : '') : 'TEDUH’s location'}</div>`;
    c.querySelector('[data-a=tracker]').onclick = e => { e.preventDefault(); toTracker(p); };
    c.querySelector('[data-a=sv]').onclick = e => { e.preventDefault(); streetView(p); };
    if (fly) map.setView(p.ll, Math.max(map.getZoom(), z || 14), { animate: false });
    L.popup({ maxWidth: 300, autoPanPaddingTopLeft: [10, 10], autoPanPaddingBottomRight: [10, 20] }).setLatLng(p.ll).setContent(c).openOn(map);
    drawPins(); list(); hash();
  }
  function toTracker(p) {
    const row = (typeof ALL !== 'undefined' ? ALL : []).find(x => x.code && x.codes && x.codes[0] === p.code && x.tracker === p.trackers[0]);
    if (row && typeof JUMP === 'function') JUMP(row);
  }
  /* Street View inside the page when Google is loaded; otherwise Google Maps. */
  function streetView(p) {
    const g = window.google && window.google.maps;
    if (!g || !g.StreetViewService || !gmKey || gmRefused) { window.open(gview(p.ll), '_blank', 'noopener'); return; }
    const box = $q('#mpsv'); box.hidden = false;
    box.innerHTML = `<div class="svbar"><b>${H(p.name)}</b> <span class="note">Street View near ${p.by === 'you' ? 'your' : 'TEDUH’s'} pin</span><a href="${gview(p.ll)}" target="_blank" rel="noopener">Open in Google Maps ↗</a><button type="button" id="mpsvx">Close</button></div><div id="mpsvpano"><p class="note">Looking for Street View within 150 m…</p></div>`;
    $q('#mpsvx').onclick = () => { box.hidden = true; box.innerHTML = ''; };
    new g.StreetViewService().getPanorama({ location: { lat: p.ll[0], lng: p.ll[1] }, radius: 150, source: g.StreetViewSource ? g.StreetViewSource.OUTDOOR : undefined }, (data, status) => {
      const host = $q('#mpsvpano'); if (!host) return;
      if (status !== 'OK' || !data) { host.innerHTML = '<p class="note">No Street View within 150 m of the pin. Try Google Maps.</p>'; return; }
      host.innerHTML = '';
      const at = data.location.latLng, R = Math.PI / 180;
      const y = Math.sin((p.ll[1] - at.lng()) * R) * Math.cos(p.ll[0] * R);
      const x = Math.cos(at.lat() * R) * Math.sin(p.ll[0] * R) - Math.sin(at.lat() * R) * Math.cos(p.ll[0] * R) * Math.cos((p.ll[1] - at.lng()) * R);
      new g.StreetViewPanorama(host, { pano: data.location.pano, pov: { heading: (Math.atan2(y, x) / R + 360) % 360, pitch: 8 }, addressControl: false, fullscreenControl: true, motionTracking: false });
    });
  }

  /* ---- the panel ---- */
  function pickArea(k) {
    S.area = k; S.shown = 60;
    if (k) { S.circle = null; S.cname = ''; S.drawing = false; circleLayer.clearLayers(); toolState(); }
    // Her call, 14 Dec 2026: a tap on the map zooms in too, not only a pick from the list.
    if (k && shapes[k]) { S.reg = regionOf(k); regState(); map.fitBounds(shapes[k].getBounds(), { ...pad(1), maxZoom: 15 }); }
    restyle(); drawPins(); render();
    if (k) $q('#mpscroll').scrollTop = 0;
    if (k && phone() && PANEL) sheet(1);
  }
  function render() {
    if (!D || !map) return;
    distPanel(); circlePanel(); count(); layers(); tabs(); filters(); list(); alist(); nomap(); tag(); mcard(); hash();
  }
  function tabs() {
    const t = $q('#mptabs'); t.innerHTML = '';
    for (const [k, txt] of [['areas', `Areas <span class="dim">${A.areas.length}</span>`], ['projects', `Projects <span class="dim">${fmt(view().length)}</span>`]]) {
      const b = E('button', S.tab === k ? 'on' : '', txt); b.type = 'button'; b.onclick = () => { S.tab = k; render(); }; t.append(b);
    }
    $q('#mptabAreas').hidden = S.tab !== 'areas'; $q('#mptabProjects').hidden = S.tab !== 'projects';
  }
  function figs(a) {
    const st = ((D.stats[a.key] || {})[S.b] || {}).per, s = st ? st[S.per] : null;
    const inc = (D.income[a.dist] || {})[incYear()];
    const ps = onMap().filter(p => p.area === a.key && passes(p));
    return { s, inc, price: s ? s.p : null, psf: s ? s.psf : null, n: s ? s.n : 0, income: inc ? inc.median : null,
             mean: inc ? inc.mean : null, grp: groupOf('Malaysia', incYear(), inc ? inc.median : null), grpS: groupOf(a.state, incYear(), inc ? inc.median : null),
             am: inc && inc.above_malaysia != null ? inc.above_malaysia : null, projects: ps.length,
             unsold: ps.reduce((t, p) => t + Math.max(0, p.units - p.sold), 0) };
  }
  const ASORTS = [['shade', 'Same as the shading'], ['price', 'Typical price'], ['psf', 'RM psf'], ['income', 'Household income (median)'],
                  ['mean', 'Household income (mean)'], ['am', 'Above % of Malaysia'], ['projects', 'Your projects'], ['unsold', 'Your unsold units'], ['name', 'Name A–Z']];
  function alist() {
    const sel = $q('#mpasort');
    if (!sel.options.length) { for (const [k, t] of ASORTS) { const o = E('option', '', 'Sort: ' + t); o.value = k; sel.append(o); } sel.onchange = () => { S.asort = sel.value; alist(); hash(); }; }
    sel.value = S.asort;
    const key = S.asort === 'shade' ? { psf: 'psf', income: 'income' }[S.shade] : S.asort;
    const homes = { all: 'all homes', high: 'high-rise', landed: 'landed' }[S.b];
    $q('#mpanote').innerHTML = `Tap an area, here or on the map, for its prices, income, spending and poverty. Prices: NAPIC, ${homes}, ${H(perLabel())}. Income: DOSM ${incYear()} survey.`;
    const rows = A.areas.map(a => [a, figs(a)]).sort((x, y) => {
      if (key === 'name') return x[0].label.localeCompare(y[0].label);
      const u = x[1][key], v = y[1][key];
      if (u == null) return 1; if (v == null) return -1; return v - u || x[0].label.localeCompare(y[0].label);
    });
    const ul = $q('#mpalist'); ul.innerHTML = '';
    for (const [a, f] of rows) {
      const c = colourOf(areaVal(a)) || '#fff';
      const big = key === 'price' ? rm(f.price) : key === 'psf' ? (f.psf ? 'RM ' + fmt(f.psf) + ' psf' : '–') : key === 'income' ? (f.income ? 'RM ' + fmt(f.income) + ' ' + gpill(f.grp) : '–')
        : key === 'mean' ? (f.mean ? 'RM ' + fmt(f.mean) + ' ' + gpill(f.grp) : '–') : key === 'am' ? (f.am != null ? gpill(f.grp) + ' ' + f.am + '%' : '–')
        : key === 'projects' ? fmt(f.projects) + ' projects' : key === 'unsold' ? fmt(f.unsold) + ' unsold' : rm(f.price);
      const li = E('li', S.area === a.key ? 'sel' : '');
      li.innerHTML = `<span class="dt" style="background:${c}"></span><div><div class="nm">${H(a.label)}</div>
        <div class="sub">${a.mukim ? (a.state === 'Johor' ? 'Mukim, Johor Bahru' : 'Mukim, KL') : 'District, ' + H(a.state)} · ${f.n ? fmt(f.n) + ' sales' : 'no sales'}</div>
        <div class="sub">${rm(f.price)}${f.psf ? ' · RM ' + fmt(f.psf) + ' psf' : ''} · income ${f.income ? 'RM ' + fmt(f.income) + ' ' + gpill(f.grp, f.am != null ? 'Earns more than ' + f.am + '% of households in Malaysia' : '') + ' nationally' + (ownState(a) || !f.grpS ? '' : ' · ' + gpill(f.grpS) + ' in ' + H(a.state)) : '–'} · ${fmt(f.projects)} of yours</div></div>
        <div class="fig"><b>${big}</b></div>`;
      li.onclick = () => pickArea(a.key);
      ul.append(li);
    }
  }
  const filterText = () => (S.q ? `"${S.q}"` : '') + GROUPS.filter(([k]) => S.f[k].size)
    .map(([k, t, opts]) => (S.q ? ' · ' : '') + t + ': ' + [...S.f[k]].map(v => (opts().find(o => o[0] === v) || [v, v])[1]).join(' or ')).join(' · ').replace(/^ · /, '');
  const nFilters = () => (S.q ? 1 : 0) + GROUPS.reduce((t, [k]) => t + S.f[k].size, 0);
  function count() {
    const n = view().length, all = onMap().length;
    $q('#mpcount').innerHTML = `<b>${fmt(n)}</b> project${n === 1 ? '' : 's'} on the map` + (n !== all ? ` <span class="note">of ${fmt(all)}</span>` : '')
      + (S.area ? ` <span class="note">in ${H((A.areas.find(a => a.key === S.area) || {}).label)}</span>` : '')
      + (S.circle ? ` <span class="note">within ${S.r} km</span>` : '')
      + (innerWidth <= 760 && sheetAt === 0 ? '<div class="note">Drag up, or tap the bar, for the areas, layers, filters and projects</div>' : '');
  }
  function seg(opts, cur, fn) {
    const s = E('div', 'seg');
    for (const [k, t] of opts) { const b = E('button', cur === k ? 'on' : '', t); b.type = 'button'; b.onclick = () => fn(k); s.append(b); }
    return s;
  }
  function layers() {
    const box = $q('#mplayers'); box.innerHTML = '<h3>Layers</h3>';
    const sw = (t, k, after) => { const l = E('label', 'mpsw'); const i = E('input'); i.type = 'checkbox'; i.checked = S[k];
      i.onchange = () => { S[k] = i.checked; (after || (() => {}))(); restyle(); drawPins(); render(); }; l.append(i, document.createTextNode(t)); return l; };
    const r0 = E('div', 'row'); r0.append(E('span', 'lab', 'Base map'), seg(BASES(), S.base, k => { baseErr = ''; useBase(k); }));
    box.append(r0);
    if (!gmKey) box.append(E('p', 'note', 'Google Maps is not switched on yet: it needs its key in Cloudflare. The free map is shown until then.'));
    box.append(sw('Project pins', 'pins'));
    if (D.rail) box.append(sw('Rail lines (LRT, MRT, Monorail, BRT, KTM)', 'rail', drawRail));
    const r1 = E('div', 'row'); r1.append(sw('Shade areas by', 'fill'));
    r1.append(seg([['psf', 'RM psf'], ['income', 'Household income']], S.shade, k => { S.shade = k; restyle(); render(); }));
    box.append(r1);
    if (S.shade !== 'income') {
      const r2 = E('div', 'row'); r2.append(E('span', 'lab', 'Homes'), seg([['all', 'All'], ['high', 'High-rise'], ['landed', 'Landed']], S.b, k => { S.b = k; restyle(); render(); }));
      box.append(r2);
    }
    const r3 = E('div', 'row'); r3.append(E('span', 'lab', 'Period'));
    const sel = E('select'); for (const [k, t] of D.periods) { const o = E('option', '', H(t)); o.value = k; o.selected = k === S.per; sel.append(o); }
    sel.onchange = () => { S.per = sel.value; restyle(); render(); }; r3.append(sel); box.append(r3);
    box.append(E('div', 'legend', '')); legend();
  }
  function legend() {
    const lg = document.querySelector('#mplayers .legend'); if (!lg) return;
    let h = '';
    if (S.pins) h += Object.entries(ST).filter(([k]) => k !== 'nocode').map(([, v]) => `<span><i class="dot" style="background:${v[1]}"></i>${v[0]}</span>`).join('') + '<span class="br"></span>';
    if (S.fill) {
      const f = v => 'RM ' + fmt(v);
      h += BLUES.map((c, i) => `<span><i style="background:${c}"></i>${i === 0 ? 'under ' + f(breaks[0]) : i === BLUES.length - 1 ? f(breaks[i - 1]) + '+' : f(breaks[i - 1]) + '–' + f(breaks[i])}</span>`).join('');
      h += '<span><i style="background:#fff;border:1px dashed #6b7280"></i>no figure</span><span class="br"></span>';
    }
    if (S.rail && D.rail) {
      // Each Rapid KL and KTM Komuter line by its colour; KTM's long-distance
      // services (ETS, Ekspres Rakyat Timuran, the shuttles) as one entry.
      const ln = l => `<i class="ln${l.drawn === 'stations' ? ' dash' : ''}" style="--c:${l.colour}"></i>`;
      h += D.rail.lines.filter(l => l.kind !== 'KTM Intercity').map(l => `<span>${ln(l)}${H(l.name)}</span>`).join('');
      const ic = D.rail.lines.filter(l => l.kind === 'KTM Intercity');
      if (ic.length) h += `<span>${ic.map(ln).filter((x, i, a) => a.indexOf(x) === i).join('')}KTM intercity: ${ic.map(l => H(l.name.replace(/^KTM /, ''))).join(', ')}</span>`;
    }
    lg.innerHTML = h;
    const n = document.querySelector('#mplayers .lnote') || E('p', 'note lnote');
    n.innerHTML = (!S.fill ? '' : S.shade === 'psf' ? `NAPIC recorded sales, ${H(perLabel())}. Pale = under 20 sales. KL and Johor Bahru by mukim, the rest by district. Built-up psf for landed, the unit's own area for high-rise.`
      : `DOSM median monthly household income, ${incYear()} survey. KL and Johor Bahru mukims take their district's figure. B40 / M40 / T20 on the map: the national band the area's typical household falls in; tap an area for where it sits in its state too.`)
      + (S.rail && D.rail ? ' Rail: lines running today, from the official timetables; KTM lines are drawn station to station (dashed) because KTM publishes no track.' : '');
    lg.after(n);
  }
  function filters() {
    const box = $q('#mpfilters'); box.innerHTML = '<h3>Filter</h3>';
    const q = E('input'); q.type = 'search'; q.placeholder = 'Name, TEDUH name, code or developer'; q.value = S.q;
    q.oninput = () => { S.q = q.value.trim(); S.shown = 60; drawPins(); count(); list(); tag(); tabs(); circlePanel(); };
    box.append(q);
    const g = E('div', 'fgroups');
    for (const [k, t] of GROUPS) {
      if (k === 'station' && !D.rail) continue;
      if (k === 'price' && !D.projects.some(p => p.price != null)) continue;
      const n = S.f[k].size;
      const c = E('button', 'chip' + (S.open === k ? ' on' : ''), H(t) + (n ? ` <b>${n}</b>` : '')); c.type = 'button';
      c.onclick = () => { S.open = S.open === k ? null : k; filters(); };
      g.append(c);
    }
    box.append(g);
    if (S.open) {
      const [k, , opts, fn] = GROUPS.find(x => x[0] === S.open);
      const b = E('div', 'fbody row');
      const pool = onMap().filter(p => passes(p, k) && (!S.area || p.area === S.area) && inCircle(p));
      for (const [v, t] of opts()) {
        const n = pool.filter(p => fn(p, v)).length;
        if (!n && !S.f[k].has(v)) continue;
        const c = E('button', 'chip sm' + (S.f[k].has(v) ? ' on' : ''), `${H(t)} <span class="dim">${n}</span>`); c.type = 'button';
        c.onclick = () => { S.f[k].has(v) ? S.f[k].delete(v) : S.f[k].add(v); S.shown = 60; drawPins(); render(); };
        b.append(c);
      }
      if (k === 'station') b.append(E('p', 'note', 'Straight-line distance from the pin to the nearest LRT, MRT, Monorail, BRT or KTM station.'));
      box.append(b);
    }
    if (nFilters()) {
      const t = E('div', 'ticked', H(filterText()));
      const a = E('a', '', 'Clear'); a.href = '#'; a.onclick = e => { e.preventDefault(); for (const k in S.f) S.f[k].clear(); S.q = ''; drawPins(); render(); };
      t.append(a); box.append(t);
    }
  }
  const SORTS = [['pct', 'Sold %', p => p.pct > 1 ? null : p.pct], ['week', 'New this week', p => p.wNew], ['pace', '4-week pace', p => p.pace], ['units', 'Total units', p => p.units],
                 ['unsold', 'Unsold', p => p.units - p.sold], ['apdl', 'APDL date (newest)', p => p.apdl], ['price', 'Price from', p => p.price],
                 ['station', 'Nearest station', p => p.rail ? -p.rail.km : null], ['near', 'Closest to the circle', p => S.circle ? -dist(S.circle, p.ll) : null], ['name', 'Name A–Z', p => p.name]];
  function list() {
    const sel = $q('#mpsort');
    sel.innerHTML = '';
    for (const [k, t] of SORTS) {
      if (k === 'near' && !S.circle) continue;
      if (k === 'station' && !D.rail) continue;
      const o = E('option', '', 'Sort: ' + t); o.value = k; sel.append(o);
    }
    sel.onchange = () => { S.sort = sel.value; list(); hash(); };
    if (S.sort === 'near' && !S.circle) S.sort = 'pct';
    sel.value = S.sort;
    const [, , key] = SORTS.find(s => s[0] === S.sort);
    const dir = S.sort === 'name' ? 1 : -1;
    const v = view().sort((a, b) => { const x = key(a), y = key(b);
      if (x == null || x === '') return 1; if (y == null || y === '') return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * dir || a.name.localeCompare(b.name); });
    const ul = $q('#mplist'); ul.innerHTML = '';
    for (const p of v.slice(0, S.shown)) {
      const li = E('li', S.sel === p.id ? 'sel' : '');
      const right = S.sort === 'week' ? `<b>${p.wNew > 0 ? '+' : ''}${fmt(p.wNew)}</b><br>this week` : S.sort === 'pace' ? `<b>${p.pace == null ? '–' : p.pace.toFixed(1)}</b><br>a week`
        : S.sort === 'unsold' ? `<b>${fmt(p.units - p.sold)}</b><br>unsold` : S.sort === 'apdl' ? `<b>${fdate(p.apdl)}</b><br>APDL` : S.sort === 'price' ? `<b>${rm(p.price)}</b><br>from`
        : S.sort === 'station' ? `<b>${p.rail ? kmf(p.rail.km) : '–'}</b><br>to a station` : S.sort === 'near' ? `<b>${kmf(dist(S.circle, p.ll))}</b><br>from the centre`
        : `<b>${pct(p.pct)}</b><br>${fmt(p.sold)} / ${fmt(p.units)}`;
      li.innerHTML = `<span class="dt" style="background:${ST[stOf(p)][1]}"></span><div><div class="nm">${H(p.name)}</div><div class="sub">${p.pct > 1 ? '<b class="warn">More sold than its total — check</b> · ' : ''}${H(p.trackerLabels[0])}${p.trackerLabels.length > 1 ? ' +' + (p.trackerLabels.length - 1) : ''} · ${H(p.areaLabel || p.state || '')}${p.rail ? ' · ' + H(p.rail.name) + ' ' + kmf(p.rail.km) : ''}</div><div class="bar"><i style="width:${Math.min(100, p.pct * 100)}%;background:${ST[stOf(p)][1]}"></i></div></div><div class="fig">${right}</div>`;
      li.onclick = () => { if (phone()) sheet(0); openCard(p, true); };
      ul.append(li);
    }
    const m = $q('#mpmore'); m.hidden = v.length <= S.shown; m.textContent = `Show ${Math.min(100, v.length - S.shown)} more of ${fmt(v.length - S.shown)}`;
    m.onclick = () => { S.shown += 100; list(); };
  }
  function nomap() {
    const off = D.projects.filter(p => !p.ll && passes(p));
    const body = $q('#mpnmbody');
    $q('#mpnmh').innerHTML = `<span class="grow">Not on map (${off.length})</span><span>${body.hidden ? '▸' : '▾'}</span>`;
    $q('#mpnmh').onclick = () => { body.hidden = !body.hidden; nomap(); };
    const ul = $q('#mpnomap'); ul.innerHTML = '';
    if (body.hidden) return;
    for (const p of off) {
      ul.append(E('li', '', `<div><div class="nm">${H(p.name)}</div><div class="sub">${H(p.codeDisp)} · ${H(p.trackerLabels[0])} · ${H(p.why)}</div></div>
        <div class="fig"><a href="${pinLink(p, null)}" target="_blank" rel="noopener" title="Opens GitHub to set this project's pin; committing the file is the answer">Set the pin</a></div>`));
    }
  }
  function distPanel() {
    const box = $q('#mpdist');
    const a = S.area && A.areas.find(x => x.key === S.area);
    if (!a) { box.hidden = true; return; }
    box.hidden = false;
    const s = b => ((((D.stats[a.key] || {})[b] || {}).per) || {})[S.per];
    const y = incYear(), inc = (D.income[a.dist] || {})[y];
    const cell = (t, v, sub, w) => `<div${w ? ' class="w"' : ''}><small>${t}</small><b>${v}</b>${sub ? `<small>${sub}</small>` : ''}</div>`;
    const ps = view();
    const since = () => { const y0 = D.incomeYears[0], i0 = (D.income[a.dist] || {})[y0]; if (!inc || !i0 || y === y0) return '';
      const c = (inc.median / i0.median - 1) * 100; return ` · ${c >= 0 ? '+' : ''}${c.toFixed(0)}% since ${y0}`; };
    const incomeCell = () => {
      if (!inc) return cell('Household income', '–', 'no DOSM figure for ' + y, true);
      const g = (D.groups[a.state] || {})[y], k = groupOf(a.state, y, inc.median), kn = groupOf('Malaysia', y, inc.median);
      const src = inc.state_level ? `State figure (DOSM has no ${y} district row)` : a.mukim ? `${H(a.dist.split('|')[1])} district figure (DOSM goes no finer)` : 'District figure';
      const nat = g && g.national;
      return `<div class="w"><small>Household income · ${H(a.label)} · ${y} survey</small>
        <b>RM ${fmt(inc.median)} a month</b>
        <small>Typical (median) household${since()}. Average (mean): RM ${fmt(inc.mean)}. ${src}.</small>
        <div class="pos">${inc.above_malaysia != null ? `<span>${gpill(kn)}earns more than <b>${inc.above_malaysia}%</b> of households in Malaysia</span>` : ''}
          ${!ownState(a) && inc.above_state != null ? `<span>${gpill(k)}more than <b>${inc.above_state}%</b> of households in ${H(a.state)}</span>` : ''}</div>
        ${nat ? `<small>Across ${H(a.state)}, by Malaysia's lines: <b>${nat.b40}% B40 · ${nat.m40}% M40 · ${nat.t20}% T20</b>.</small>` : ''}</div>`;
    };
    box.innerHTML = `<h3><span class="grow">${a.mukim ? 'Mukim' : 'District'} · ${H(a.state)}</span><a href="#" id="mpdx">Close</a></h3><h2>${H(a.label)}</h2>
      <div class="kp">${cell('Typical high-rise sale', s('high') ? rm(s('high').p) : '–', s('high') ? `RM ${fmt(s('high').psf)} psf · ${fmt(s('high').n)} sales` : 'no sales')}
      ${cell('Typical landed sale', s('landed') ? rm(s('landed').p) : '–', s('landed') ? `RM ${fmt(s('landed').psf)} psf · ${fmt(s('landed').n)} sales` : 'no sales')}
      ${incomeCell()}
      ${cell('Household spending', inc && inc.spend ? 'RM ' + fmt(inc.spend) : '–', inc && inc.spend ? 'a month, mean · ' + y + ' survey' : 'not in the ' + y + ' survey')}
      ${cell('Households in poverty', inc && inc.poverty != null ? inc.poverty.toFixed(1) + '%' : '–', inc && inc.poverty != null ? 'below the poverty line · ' + y : '')}
      ${cell('Middle half of sales', s(S.b) ? rm(s(S.b).p25) + ' – ' + rm(s(S.b).p75) : '–', s(S.b) ? `${({ all: 'all homes', high: 'high-rise', landed: 'landed' })[S.b]} · ${fmt(s(S.b).n)} sales` : 'no sales')}
      ${cell('Your projects here', fmt(ps.length), `${fmt(ps.reduce((t, p) => t + Math.max(0, p.units - p.sold), 0))} unsold · ${fmt(ps.reduce((t, p) => t + Math.max(0, p.wNew || 0), 0))} sold this week`)}</div>
      ${groupsTable(a, inc, y)}
      <p class="note">${H(perLabel())}. ${DATA.napic ? '<a href="#" id="mpmk">Full figures on the Market page →</a>' : ''}</p>`;
    $q('#mpdx').onclick = e => { e.preventDefault(); pickArea(null); };
    const mk = $q('#mpmk');
    if (mk) mk.onclick = e => { e.preventDefault(); route('market'); history.replaceState(null, '', '#market?area=' + encodeURIComponent(a.key)); readView(); FOCUS = null; window.render(); scrollTo(0, 0); };
  }
  /* B40 / M40 / T20: DOSM publishes income by percentile for states and
     Malaysia only; the area's own median household is marked in each. */
  function groupsTable(a, inc, y) {
    const g = (D.groups[a.state] || {})[y], n = (D.groups.Malaysia || {})[y];
    if (!g) return '';
    const r = v => 'RM ' + fmt(v), med = inc ? inc.median : null;
    const at = groupOf(a.state, y, med), an = groupOf('Malaysia', y, med);
    const row = k => `<tr><td>${GRP[k][0]} <small>${GRP[k][1]}</small></td><td class="${at === k ? 'hit' : ''}">${grpRange(g, k)}</td><td>${r(g[k].mean)}</td><td class="${an === k ? 'hit' : ''}">${n ? grpRange(n, k) : '–'}</td></tr>`;
    return `<table class="grp"><caption>Household income groups · ${y} survey</caption>
      <tr><th>Group</th><th>${H(a.state)}</th><th>Average</th><th>Malaysia</th></tr>
      ${row('b40')}${row('m40')}${row('t20')}</table>
      <p class="note">A month. DOSM gives the groups by state and for Malaysia, not by district.${med != null ? ` Highlighted: the band this area's typical household (${r(med)}) falls in, in ${H(a.state)} and in Malaysia.` : ''} Average = the mean income of the group's households in ${H(a.state)}.</p>`;
  }
  /* The pin colours on show and how many of each, for the tag and the card. */
  function pinKey() {
    if (!S.pins) return '';
    const n = {}; view().forEach(p => { const k = stOf(p); n[k] = (n[k] || 0) + 1; });
    return '<div class="pk">' + Object.keys(ST).filter(k => n[k]).map(k => `<span><i style="background:${ST[k][1]}"></i>${ST[k][0]} <b>${fmt(n[k])}</b></span>`).join('') + '</div>';
  }
  function tag() {
    const n = D.projects.filter(p => !p.ll && passes(p)).length;
    $q('#mptag').innerHTML = (baseErr ? `<b class="warn">${H(baseErr)}</b><br>` : '')
      + (S.drawing ? '<b>Tap the map</b> where the circle should be centred<br>' : S.area || S.circle ? '' : '<b>Tap a shaded area</b> for its income and prices<br>')
      + `${S.shade === 'psf' ? 'Typical RM psf' : 'Household income'}${S.fill ? '' : ' (off)'} · ${fmt(view().length)} pins` + (n ? ` · ${n} not on map` : '') + pinKey();
  }

  /* ---- the search box at the top of the site, while Map is open (her call,
     14 Dec 2026). Site data only: her projects, areas, rail stations,
     trackers, and every project matching the words (which is how a developer
     is found -- TEDUH's SPV names rarely carry the group's name). Best match
     first: the whole name, then its start, then the start of a word in it. ---- */
  const norm = x => String(x || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/['’`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  function score(text, q) {
    const t = norm(text); if (!t || !q) return null;
    return t === q ? 0 : t.startsWith(q) ? 1 : (' ' + t).includes(' ' + q) ? 2 : t.includes(q) ? 3 : null;
  }
  const best = (q, ...xs) => xs.reduce((b, x) => { const v = score(x, q); return v != null && (b == null || v < b) ? v : b; }, null);
  function search(raw) {
    if (!D || !map) return null;
    const q = norm(raw); if (q.length < 2) return [];
    const out = [], take = (xs, n) => xs.sort((a, b) => a.sc - b.sc || a.n.localeCompare(b.n)).slice(0, n);
    const kindOf = a => a.mukim ? (a.state === 'Johor' ? 'Mukim in Johor Bahru' : 'Mukim in KL') : a.state === 'Putrajaya' ? 'Putrajaya' : 'District in ' + a.state;
    out.push(...take(A.areas.map(a => ({ sc: best(q, a.label), n: a.label, d: kindOf(a) + ' · zoom in, with its prices and income', go: () => goArea(a.key) }))
      .filter(h => h.sc != null), 3));
    if (D.rail) {
      const col = {}; D.rail.lines.forEach(l => { col[l.id] = l.name; });
      out.push(...take(D.rail.stations.map(st => ({ sc: best(q, st.name, st.name + ' station'), n: st.name + ' station',
        d: st.lines.map(i => col[i] || i).join(', ') + ' · zoom in, with your projects within 1 km', go: () => goStation(st) }))
        .filter(h => h.sc != null), 3));
    }
    const onm = onMap();
    out.push(...take(D.trackers.map(t => ({ t, sc: best(q, t.label, t.key) })).filter(h => h.sc != null)
      .map(({ t, sc }) => ({ sc, n: t.label + ' tracker', d: fmt(onm.filter(p => p.trackers.includes(t.key)).length) + ' projects on the map · show them all', go: () => goTracker(t.key) })), 2));
    const ps = D.projects.map(p => ({ p, sc: best(q, p.name, p.teduh, ...p.codes), dv: score(p.dev, q) }))
      .filter(h => h.sc != null || h.dv != null);
    out.push(...take(ps.filter(h => h.sc != null).map(({ p, sc }) => ({ sc: sc + .5, n: p.name,
      d: (p.ll ? '' : 'Not on the map (' + p.why + ') · ') + [p.teduh && norm(p.teduh) !== norm(p.name) ? p.teduh : '', p.codeDisp, p.trackerLabels[0]].filter(Boolean).join(' · '),
      go: () => goProject(p) })), 5));
    out.sort((a, b) => a.sc - b.sc);
    const all = ps.filter(h => h.p.ll);
    if (all.length > 1 || (all.length === 1 && all[0].sc == null))
      out.push({ sc: 9, n: 'Every project matching “' + raw.trim() + '”', d: fmt(all.length) + ' on the map · names, TEDUH names, developers and codes', go: () => goMatch(raw.trim()) });
    return out.slice(0, 10);
  }
  function fitPins(ps) {
    if (ps.length) map.fitBounds(L.latLngBounds(ps.map(p => p.ll)), { ...pad(1), maxZoom: 15 });
  }
  function freshView(tab) {            // a search pick starts from a clean map, except the layers she chose
    S.area = null; S.circle = null; S.cname = ''; S.drawing = false; S.shown = 60; S.sel = null; S.tab = tab;
    circleLayer.clearLayers(); map.closePopup(); toolState();
  }
  function goArea(k) { freshView('areas'); pickArea(k); }   // places keep her filters; a tracker or name replaces them
  function goStation(st) { freshView('projects'); S.r = 1; setCircle(st.ll, st.name + ' station'); map.fitBounds(L.latLng(st.ll).toBounds(S.r * 2200), pad(1)); }
  function goTracker(k) {
    freshView('projects'); S.q = ''; for (const x in S.f) S.f[x].clear(); S.f.tracker.add(k);
    restyle(); drawPins(); render(); fitPins(view()); if (phone() && PANEL) sheet(1);
  }
  function goMatch(text) {
    freshView('projects'); S.q = text; for (const x in S.f) S.f[x].clear();
    restyle(); drawPins(); render(); fitPins(view()); if (phone() && PANEL) sheet(1);
  }
  function goProject(p) {
    if (!p.ll) { toTracker(p); return; }
    if (!passes(p) || (S.area && p.area !== S.area) || !inCircle(p)) { S.q = ''; for (const x in S.f) S.f[x].clear(); freshView(S.tab); }
    S.reg = regionOf(p.area || p.state); regState();
    restyle(); render();
    if (phone() && PANEL) sheet(0);
    openCard(p, true, 15);
  }

  /* ---- the address carries the view, so it can be bookmarked or sent ---- */
  function hash() {
    if (tracker !== 'map') return;
    const b = blank(), u = new URLSearchParams();
    for (const k of ['shade', 'b', 'per', 'sort', 'tab', 'asort']) if (S[k] !== b[k] && S[k]) u.set(k === 'b' ? 'homes' : k, S[k]);
    if (S.base === 'plain' || S.base === 'satellite') u.set('base', S.base);       // the default (Google, else the free map) is not written
    if (!S.rail) u.set('rail', '0');
    if (S.area) u.set('area', S.area);
    if (S.circle) { u.set('c', S.circle.join(',')); u.set('r', S.r); if (S.cname) u.set('at', S.cname); }
    if (!S.area && !S.circle && S.reg !== b.reg) u.set('reg', S.reg);
    if (S.q) u.set('q', S.q);
    for (const [k, v] of Object.entries(S.f)) if (v.size) u.set(k, [...v].join(','));
    const h = '#map' + (u.toString() ? '?' + u.toString() : '');
    if (h !== location.hash) { history.replaceState(null, '', h); shownHash = h; }
  }
  function readHash() {
    const keepBase = S.base;
    S = blank(); S.base = keepBase;
    const i = location.hash.indexOf('?'); if (i < 0) return;
    const q = new URLSearchParams(location.hash.slice(i + 1));
    if (q.get('shade')) S.shade = q.get('shade') === 'income' ? 'income' : 'psf';
    if (q.get('homes')) S.b = q.get('homes');
    for (const k of ['per', 'sort', 'tab', 'base']) if (q.get(k)) S[k] = q.get(k);
    if (q.get('asort') && ASORTS.some(o => o[0] === q.get('asort'))) S.asort = q.get('asort');
    if (q.get('area')) S.area = q.get('area');
    if (q.get('rail') === '0') S.rail = false;
    if (q.get('q')) S.q = q.get('q');
    const c = (q.get('c') || '').split(',').map(Number);
    if (c.length === 2 && c.every(isFinite)) { S.circle = c; S.r = RADII.includes(+q.get('r')) ? +q.get('r') : 2; S.cname = q.get('at') || ''; }
    if (REGIONS.some(r => r[0] === q.get('reg'))) S.reg = q.get('reg');
    for (const k in S.f) if (q.get(k)) q.get(k).split(',').forEach(v => S.f[k].add(v));
  }

  /* ---- phone: bottom sheet (peek / half / full) ---- */
  const SHEETS = () => { const h = $q('#mpmap').getBoundingClientRect().height; return [132, Math.round(h * .5), Math.round(h - 6)]; };
  function sheet(i) {
    sheetAt = i; setTimeout(count, 0);
    if (i === 0) $q('#mpscroll').scrollTop = 0;
    $q('#mpwrap').style.setProperty('--sheet', SHEETS()[i] + 'px');
    $q('#mptag').hidden = i === 2;
    setTimeout(() => map && map.invalidateSize(), 220);
  }
  function sheetHandle() {
    const h = $q('#mphandle'), pn = $q('#mppanel'); let y0 = null, h0;
    h.addEventListener('pointerdown', e => { y0 = e.clientY; h0 = pn.getBoundingClientRect().height; pn.classList.add('drag'); h.setPointerCapture(e.pointerId); });
    h.addEventListener('pointermove', e => { if (y0 == null) return; $q('#mpwrap').style.setProperty('--sheet', Math.max(90, Math.min(SHEETS()[2], h0 + y0 - e.clientY)) + 'px'); });
    h.addEventListener('pointerup', e => {
      if (y0 == null) return; pn.classList.remove('drag');
      const moved = y0 - e.clientY, cur = h0 + moved; y0 = null;
      if (Math.abs(moved) < 6) { sheet((sheetAt + 1) % 3); return; }
      const s = SHEETS(); let best = 0; s.forEach((v, i) => { if (Math.abs(v - cur) < Math.abs(s[best] - cur)) best = i; }); sheet(best);
    });
  }
  /* The map fills the window below the bar above it. */
  function fit() {
    const w = $q('#mpwrap'); if (!w || w.hidden) return;
    if (document.body.classList.contains('mpfull')) { w.style.height = ''; return; }    // the window, under the bar
    const top = w.getBoundingClientRect().top + scrollY;
    w.style.height = Math.max(phone() ? 380 : 520, innerHeight - top - 12) + 'px';
  }
  function resize() {
    if (!map || tracker !== 'map') return;
    fit(); if (phone() && PANEL) sheet(sheetAt); map.invalidateSize(); labels();
  }

  /* ---- full screen and the panel (her calls, 15 Dec 2026) ---- */
  let swHome = null;
  /* Called by the page's render() every time: full screen only on Map. The
     site's search box moves onto the bar while it is, and back after. */
  function chrome(onMap) {
    const on = !!onMap && FULL, sw = document.querySelector('.searchwrap'), slot = $q('#mptopq');
    document.body.classList.toggle('mpfull', on);
    if (sw && slot) {
      if (on && sw.parentNode !== slot) { swHome = { p: sw.parentNode, n: sw.nextSibling }; slot.appendChild(sw); }
      if (!on && swHome && sw.parentNode === slot) { swHome.p.insertBefore(sw, swHome.n); swHome = null; }
    }
    const f = $q('#mpfbtn'); if (f) f.hidden = FULL;
    if (map && onMap) { fit(); map.invalidateSize(); }
  }
  function setFull(v) {
    FULL = v; keep('teduh.mapfull', v);
    chrome(true); if (!v) scrollTo(0, 0);
    setTimeout(() => { if (map) { fit(); map.invalidateSize(); if (PANEL && phone()) sheet(sheetAt); } }, 60);
  }
  function setPanel(v) {
    PANEL = v; keep('teduh.mappanel', v);
    panelState(); render();
    if (v) $q('#mpscroll').scrollTop = 0;
  }
  function panelState() {
    $q('#mpwrap').classList.toggle('pnl', PANEL);
    const b = $q('#mppbtn'); if (b) b.hidden = PANEL;
    if (phone()) { if (PANEL) sheet(sheetAt || 1); else { $q('#mpwrap').style.setProperty('--sheet', '0px'); $q('#mptag').hidden = false; } }
  }
  /* The card: what a pick shows while the panel is hidden. */
  function mcard() {
    const c = $q('#mpcard'), a = S.area && A.areas.find(x => x.key === S.area), ps = view();
    const unsold = ps.reduce((t, p) => t + Math.max(0, p.units - p.sold), 0);
    const yours = `${fmt(ps.length)} of your project${ps.length === 1 ? '' : 's'}${ps.length ? ' · ' + fmt(unsold) + ' unsold' : ''}`;
    let h = '', more = 'Figures and list';
    if (S.circle) {
      h = `<div class="ct"><b>${S.r} km around ${S.cname ? H(S.cname) : 'a spot'}</b><span class="note"></span><button type="button" data-a="x" title="Clear the circle">&times;</button></div>
        <div class="cl">${yours} · ${fmt(ps.reduce((t, p) => t + p.units, 0))} units · ${fmt(ps.reduce((t, p) => t + Math.max(0, p.wNew || 0), 0))} sold this week</div>`;
    } else if (a) {
      const s = b => ((((D.stats[a.key] || {})[b] || {}).per) || {})[S.per], inc = (D.income[a.dist] || {})[incYear()];
      const g = inc ? groupOf('Malaysia', incYear(), inc.median) : null;
      const sale = (t, b) => s(b) ? `${t} <b>${rm(s(b).p)}</b> · RM ${fmt(s(b).psf)} psf` : `${t} –`;
      h = `<div class="ct"><b>${H(a.label)}</b><span class="note">${a.mukim ? 'Mukim' : 'District'} · ${H(a.state)}</span><button type="button" data-a="x" title="Close">&times;</button></div>
        <div class="cl">Typical sale: ${sale('high-rise', 'high')} · ${sale('landed', 'landed')}</div>
        <div class="cl">${inc ? `Household income <b>RM ${fmt(inc.median)}</b> a month${g ? ' ' + gpill(g) : ''}` : 'No DOSM income figure'} · ${yours}</div>`;
      more = 'More figures';
    } else if (nFilters()) {
      h = `<div class="ct"><b>${fmt(ps.length)} project${ps.length === 1 ? '' : 's'}</b><span class="note">${H(filterText())}</span><button type="button" data-a="x" title="Clear">&times;</button></div>`;
      more = 'See the list';
    }
    c.hidden = !h || PANEL;
    $q('#mptag').hidden = !c.hidden || (PANEL && phone() && sheetAt === 2);
    if (c.hidden) return;
    c.innerHTML = h + pinKey() + `<div class="ca"><button type="button" class="mpbtn go" data-a="more">${more} &rsaquo;</button></div>`;
    L.DomEvent.disableClickPropagation(c); L.DomEvent.disableScrollPropagation(c);
    c.querySelector('[data-a=more]').onclick = () => { if (!S.area && !S.circle) S.tab = 'projects'; setPanel(true); };
    c.querySelector('[data-a=x]').onclick = () => {
      if (S.circle) clearCircle(); else if (S.area) pickArea(null);
      else { for (const k in S.f) S.f[k].clear(); S.q = ''; drawPins(); render(); }
    };
  }
  return { open, readHash, resize, outlines, search, chrome, REGIONS, regionOf };
})();
