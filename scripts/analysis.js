/* The Analysis page. build_dashboard.py drops this file into docs/index.html.

   Everything is worked out on the device from the figures already in the page:
   no AI, nothing leaves the site, and no number that is not in DATA.

   The rules she agreed (24 Nov 2026), all in one place:
   - only projects on her trackers are ranked, and every answer says how many;
   - a code on two trackers counts once, unless a developer is named, when it
     counts for that developer;
   - "top" is sold %, sold-out projects included; ties at 100% go to the one
     that sold out faster, other ties to more units sold;
   - time to sell out runs from the first APDL date to the first reading at
     100% after the last one below it. A project already sold out at its first
     reading was never seen selling out, so its time is only "at most" (APDL to
     that reading) and is drawn pale; it ranks by that figure (25 Nov 2026);
   - rows with the same name on one tracker *and in one state* are one project,
     but a year or type only brings in the phases that fit it. The same name in
     two states (Scientex's Daisy and Jasmine) is two projects, and each name
     then carries its state (24 Dec 2026);
   - the page opens on Summary: four weeks to the last Friday against the four
     before, over the projects read at all three Fridays, and every sentence is
     worked out from the figures under it (24 Dec 2026);
   - "no sales" leaves out a project TEDUH itself shows as sold out: her total
     is higher than TEDUH's there, but nothing is left on TEDUH to sell;
   - readings TEDUH got wrong are skipped (GLITCH below), on this page only;
   - "last five years" is calendar years, by APDL date;
   - pace is four weeks, Friday to Friday, unless another period is picked;
   - every total is her total units. A row that shows more sold than its total
     cannot be ranked, so it is left out and named. */
const AN = (() => {
  const $id = id => document.getElementById(id);
  const nil = v => v === null || v === undefined;
  const norm = t => (t || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(/['‘’`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
  const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const days = (a, b) => (new Date(b + 'T00:00:00Z') - new Date(a + 'T00:00:00Z')) / 864e5;
  const listOf = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
  const plural = (n, w) => nf(n) + ' ' + w + (n === 1 ? '' : 's');
  const THIS_YEAR = +DATA.todayDate.slice(0, 4);
  const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];

  const DEVS = TRACKERS.filter(t => t.kind === 'developer'), AREAS = TRACKERS.filter(t => t.kind === 'area');
  const labelOf = k => (TRACKERS.find(t => t.key === k) || {}).label || k;
  const STATES = [...new Set(ALL.flatMap(p => (p.state || '').split(' / ')))].filter(Boolean).sort();
  const GROUPS = [];
  AREAS.forEach(t => ALL.forEach(p => {
    if (p.tracker === t.key && p.group && !GROUPS.some(g => g.key === t.key + '|' + p.group)) GROUPS.push({ key: t.key + '|' + p.group, label: p.group });
  }));
  const YEARS = [...new Set(ALL.map(p => (p.apdl || '').slice(0, 4)).filter(Boolean))].sort().reverse();

  /* ---------- which rows ---------- */
  const codesOf = new Map();          // 'a:johor' / 'g:johor|JBCC' -> its codes
  AREAS.forEach(t => codesOf.set('a:' + t.key, new Set(ALL.filter(p => p.tracker === t.key).flatMap(p => p.codes))));
  GROUPS.forEach(g => codesOf.set('g:' + g.key, new Set(ALL.filter(p => p.tracker + '|' + p.group === g.key).flatMap(p => p.codes))));
  /* One row per code. The area tracker's row wins, so her own name is the one shown. */
  const ONCE = (() => {
    const seen = new Set();
    return [...ALL].sort((a, b) => (a.trackerKind === 'developer') - (b.trackerKind === 'developer')).filter(p => {
      if (p.codes.some(c => seen.has(c))) return false;
      p.codes.forEach(c => seen.add(c)); return true;
    });
  })();
  const placeName = v => v.startsWith('s:') ? v.slice(2) : v.startsWith('a:') ? labelOf(v.slice(2)) + ' tracker' : v.split('|')[1];
  const inPlace = (p, v) => v.startsWith('s:') ? (p.state || '').split(' / ').includes(v.slice(2))
    : v.startsWith('a:') ? (p.tracker === v.slice(2) || p.codes.some(c => codesOf.get(v) && codesOf.get(v).has(c)))
    : (p.tracker + '|' + p.group === v.slice(2) || p.codes.some(c => codesOf.get(v) && codesOf.get(v).has(c)));
  const whyOut = p => !p.codes.length ? 'nocode' : nil(p.todaySold) ? 'noread' : !p.units ? 'nounits' : p.todaySold > p.units ? 'over' : '';
  const baseKey = p => p.tracker + '|' + p.name.trim().toLowerCase();
  const nameStates = new Map();       // the states one name is used in
  ALL.forEach(p => { if (!p.codes.length || !p.state) return; const k = baseKey(p); if (!nameStates.has(k)) nameStates.set(k, new Set()); nameStates.get(k).add(p.state); });
  const inTwo = p => (nameStates.get(baseKey(p)) || new Set()).size > 1;
  const nameKey = p => baseKey(p) + (inTwo(p) ? '|' + (p.state || '').toLowerCase() : '');
  const showName = p => p.name.trim() + (inTwo(p) && p.state ? ' (' + p.state + ')' : '');
  const phaseCount = new Map();
  ALL.forEach(p => { if (!whyOut(p)) phaseCount.set(nameKey(p), (phaseCount.get(nameKey(p)) || 0) + 1); });

  /* ---------- readings ---------- */
  /* Readings TEDUH got wrong, by code: every reading from-to is skipped and the
     one before it stands. Armani Hallson KLCC fell from 1,095 to 602 and came
     back to 1,109 in one day; she confirmed it was a glitch (24 Dec 2026). */
  const GLITCH = { '30256-2': ['2026-11-22', '2026-12-15'] };
  /* Days TEDUH was down, marked under the weekly chart. */
  const DOWN = [{ from: '2026-11-15', to: '2026-11-17', text: 'TEDUH maintenance' }];
  const reads = new Map();
  const readsOf = p => {
    if (!reads.has(p)) {
      const m = new Map(); p.weekly.forEach(x => m.set(x.d, x.v)); p.series.forEach(x => m.set(x.d, x.v));
      const bad = p.codes.map(c => GLITCH[c]).find(Boolean);
      reads.set(p, [...m].filter(x => !bad || x[0] < bad[0] || x[0] > bad[1]).sort((a, b) => a[0] < b[0] ? -1 : 1));
    }
    return reads.get(p);
  };
  /* Units sold as at a date: the last reading on or before it. Nothing yet but
     not launched yet either = 0; nothing yet and already launched = unknown. */
  const at = (p, d) => {
    let v = null;
    for (const [k, x] of readsOf(p)) { if (k > d) break; v = x; }
    return v === null && p.apdl && p.apdl > d ? 0 : v;
  };
  const soldIn = (p, a, b) => { const x = at(p, a), y = at(p, b); return x === null || y === null ? null : y - x; };
  function period(S) {
    const last = DATA.weekLatest, today = DATA.todayDate, per = S.per || 'w4';
    let m;
    if (per === 'w0') {
      const prev = DATA.weeks.filter(w => w < today && w !== today).pop() || last;
      return { from: prev, to: today, label: 'since ' + fdate(prev) };
    }
    if ((m = /^w(\d+)$/.exec(per))) { const from = addDays(last, -7 * m[1]); return { from, to: last, label: 'in the ' + m[1] + ' weeks to ' + fdate(last) }; }
    if ((m = /^m(\d\d?)$/.exec(per))) {        // m0 this month so far, m1 the month before
      const d = new Date(today.slice(0, 7) + '-01T00:00:00Z'); d.setUTCMonth(d.getUTCMonth() - +m[1]);
      return monthPeriod(d.toISOString().slice(0, 7));
    }
    if ((m = /^M(\d{4}-\d\d)$/.exec(per))) return monthPeriod(m[1]);
    if ((m = /^c(\d{4}-\d\d-\d\d)_(\d{4}-\d\d-\d\d)$/.exec(per))) return { from: m[1], to: m[2], label: 'from ' + fdate(m[1]) + ' to ' + fdate(m[2]) };
    return period({ per: 'w4' });
  }
  function monthPeriod(ym) {
    const first = ym + '-01', d = new Date(first + 'T00:00:00Z'); d.setUTCMonth(d.getUTCMonth() + 1);
    const end = addDays(d.toISOString().slice(0, 10), -1), to = end < DATA.todayDate ? end : DATA.todayDate;
    const nm = MONTHS[+ym.slice(5) - 1]; const M = nm[0].toUpperCase() + nm.slice(1) + ' ' + ym.slice(0, 4);
    return { from: addDays(first, -1), to, label: 'in ' + M + (to === end ? '' : ' so far') };
  }

  /* ---------- what is being asked ---------- */
  const blank = () => ({ a: 'summary', n: 10, by: 'pct', dir: -1, dev: new Set(), place: new Set(), type: '', y0: '', y1: '', name: [],
    per: 'w4', pm: 'fast', gby: 'dev', ents: [], picks: [], sv: 'year', ly: 'pct', pr: 'date' });
  let S = blank();

  const fitsName = (p, list) => !list.length || list.some(n => norm(p.name).includes(n) || norm(showName(p)) === n || norm(p.teduhName).includes(n) || p.codes.includes(n.replace(/ /g, '-')));
  function rowsFor(Q) {
    let L = Q.dev.size ? ALL.filter(p => Q.dev.has(p.tracker)) : ONCE;
    if (Q.place.size) L = L.filter(p => [...Q.place].some(v => inPlace(p, v)));
    if (Q.type) L = L.filter(p => p.kind === Q.type);
    if (Q.y0) L = L.filter(p => p.apdl && p.apdl.slice(0, 4) >= Q.y0);
    if (Q.y1) L = L.filter(p => p.apdl && p.apdl.slice(0, 4) <= Q.y1);
    return L.filter(p => fitsName(p, Q.name));
  }
  function combine(list) {
    const m = new Map();
    list.forEach(p => { const k = nameKey(p); if (!m.has(k)) m.set(k, []); m.get(k).push(p); });
    return [...m].map(([key, rows]) => {
      const units = rows.reduce((a, p) => a + p.units, 0), sold = rows.reduce((a, p) => a + p.todaySold, 0);
      const ap = rows.map(p => p.apdl).filter(Boolean).sort(), dv = [...new Set(rows.map(p => p.developer).filter(Boolean))];
      const kinds = [...new Set(rows.map(p => p.kind).filter(Boolean))];
      return { key, rows, name: showName(rows[0]), tracker: rows[0].tracker, dev: dv.length === 1 ? dv[0] : rows[0].trackerLabel,
        units, sold, unsold: units - sold, pct: sold / units, apdl: ap[0] || '', phases: rows.length, all: phaseCount.get(key) || rows.length,
        state: [...new Set(rows.map(p => p.state).filter(Boolean))].join(' / '), kind: kinds.length > 1 ? 'Mixed' : kinds[0] || '',
        perMonth: ap[0] ? sold / Math.max(1, days(ap[0], DATA.todayDate) / 30.44) : null };
    });
  }
  function pool(Q) {
    const L = rowsFor(Q), ok = L.filter(p => !whyOut(p));
    const left = { nocode: 0, noread: 0, nounits: 0, over: [] };
    L.forEach(p => { const w = whyOut(p); if (w === 'over') left.over.push(p); else if (w) left[w]++; });
    return { list: combine(ok), phases: ok.length, left };
  }
  /* Sales in the period, for a list of projects. A project is only measured if
     every one of its phases has a reading at the start of the period. */
  function paced(list, per) {
    const out = [], short = [];
    const weeks = days(per.from, per.to) / 7;
    list.forEach(g => {
      const v = g.rows.map(p => soldIn(p, per.from, per.to));
      if (v.some(nil)) { short.push(g); return; }
      const inP = v.reduce((a, b) => a + b, 0), pw = weeks > 0 ? inP / weeks : 0;
      const since = g.rows.reduce((a, p) => a + (p.todayNew || 0), 0);
      out.push({ ...g, inP, pw, since, months: g.unsold > 0 && pw > 0 ? g.unsold / (pw * 365.25 / 12 / 7) : null });
    });
    return { out, short };
  }

  /* Time to sell out, for a combined project that is 100% sold: the first
     reading at 100% after the last one below it (a cancellation that drops it
     back resets the date). seen = a reading below 100% came first, so the date
     is known to the reading; otherwise it was sold out at its first reading and
     the time is at most APDL to that reading. */
  const outMemo = new Map();
  function soldOutOf(g) {
    if (g.sold < g.units || !g.apdl) return null;
    const k = g.rows.map(p => p.codes.join(',')).join('|');
    if (!outMemo.has(k)) {
      const dates = [...new Set(g.rows.flatMap(p => readsOf(p).map(x => x[0])))].sort();
      let end = null, seen = false, any = false;
      dates.forEach(d => {
        const v = g.rows.map(p => at(p, d)); if (v.some(nil)) return;
        const s = v.reduce((a, b) => a + b, 0);
        if (s < g.units) { end = null; seen = true; } else if (end === null) end = d;
        any = true;
      });
      if (!any) outMemo.set(k, null);
      else { if (end === null) end = DATA.todayDate;      // today's figure is 100%, the readings lag
        outMemo.set(k, { end, seen, months: Math.max(0, days(g.apdl, end) / 30.44) }); }
    }
    const o = outMemo.get(k); return o && { end: o.end, seen: o.seen, months: o.months };
  }
  /* Faster sell-out first; a seen date beats an "at most" on the same figure. */
  const fasterOut = dir => (a, b) => (a.months - b.months) * (dir < 0 ? 1 : -1) || (b.seen - a.seen) || (b.sold - a.sold) || a.name.localeCompare(b.name);

  /* ---------- words ---------- */
  const yearText = Q => !Q.y0 && !Q.y1 ? '' : Q.y0 === Q.y1 ? 'launched ' + Q.y0 : Q.y0 && Q.y1 ? 'launched ' + Q.y0 + '–' + Q.y1
    : Q.y0 ? 'launched from ' + Q.y0 : 'launched up to ' + Q.y1;
  /* A project's own name when the text is exactly one project, else the words in quotes. */
  const properName = n => { for (const g of BYKEY.values()) if (norm(g.name) === n) return g.name; return '“' + n + '”'; };
  function scopeText(Q, bare) {
    const who = [...Q.dev].map(labelOf), where = [...Q.place].map(placeName);
    const bits = [];
    if (Q.type) bits.push(Q.type.toLowerCase());
    if (Q.name.length) bits.push(listOf(Q.name.map(properName)));
    if (who.length) bits.push(listOf(who));
    if (where.length) bits.push((who.length || bits.length ? 'in ' : '') + listOf(where));
    let t = bits.join(' ') || 'all your trackers';
    if (Q.type && !who.length && !where.length && !Q.name.length) t = Q.type.toLowerCase() + ', all your trackers';
    if (bare && !who.length && !where.length && !Q.type && !Q.name.length) return yearText(Q);
    return t + (yearText(Q) ? ', ' + yearText(Q) : '');
  }
  function leftText(left, short) {
    const o = [];
    if (left.over.length) o.push(listOf(left.over.map(p => p.name + ' (' + nf(p.todaySold) + ' sold on a total of ' + nf(p.units) + ', so the total needs checking)')));
    if (left.nocode) o.push(plural(left.nocode, 'row') + ' with no TEDUH code');
    if (left.noread) o.push(plural(left.noread, 'row') + ' with no TEDUH reading');
    if (left.nounits) o.push(plural(left.nounits, 'row') + ' with no total units');
    if (short && short.length) o.push(plural(short.length, 'project') + ' not read at the start of the period');
    return o.length ? ' Left out: ' + o.join('; ') + '.' : '';
  }
  const among = (n, ph) => 'Among ' + plural(n, 'tracked project') + (ph > n ? ' (' + nf(ph) + ' phases)' : '') + ', as at ' + fdate(DATA.todayDate) + '.';
  const COMB = ' Phases with the same name are added together; only phases that fit the filters count.';
  const EARLY = ' Only projects on your trackers count. Older launches that sold out before tracking began are not on them, so early years read low.';
  const num = (v, d) => nil(v) ? '–' : v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
  const plus = v => nil(v) ? '–' : (v > 0 ? '+' : '') + nf(v);
  const FMT = { int: nf, pct: pf, dec: v => num(v, 1), date: v => v ? fdate(v) : '–', text: v => v || '–', plus };
  const COL = {
    rank: { h: '#', t: 'int', f: (g, i) => i + 1 }, name: { h: 'Project', t: 'name', f: g => g.name },
    sold: { h: 'Sold', t: 'int', f: g => g.sold }, units: { h: 'Total units', t: 'int', f: g => g.units },
    unsold: { h: 'Unsold', t: 'int', f: g => g.unsold }, pct: { h: 'Sold %', t: 'pct', f: g => g.pct },
    apdl: { h: 'APDL', t: 'date', f: g => g.apdl }, perMonth: { h: 'Sold per month since APDL', t: 'dec', f: g => g.perMonth },
    dev: { h: 'Developer', t: 'text', f: g => g.dev }, state: { h: 'State', t: 'text', f: g => g.state }, kind: { h: 'Type', t: 'text', f: g => g.kind },
    outM: { h: 'Months to sell out', t: 'dec', f: g => g.months }, outD: { h: 'Sold out by', t: 'date', f: g => g.end },
    outK: { h: 'How known', t: 'text', f: g => g.seen ? 'Seen selling out' : 'At most: already sold out at first reading' },
    inP: { h: 'Sold in period', t: 'plus', f: g => g.inP }, pw: { h: 'Per week', t: 'dec', f: g => g.pw }, months: { h: 'Months left', t: 'dec', f: g => g.months },
  };
  const goneOnTeduh = g => g.rows.every(p => p.price && p.price.units > 0 && p.price.sold >= p.price.units);
  const cols = keys => keys.split(' ').map(k => COL[k]);
  const BY = { pct: 'sold %', sold: 'units sold', perMonth: 'units sold per month since APDL', soldOut: 'time to sell out' };
  const ranker = (k, dir) => (a, b) => {
    const x = a[k], y = b[k];
    if (nil(x) || nil(y)) return nil(x) - nil(y);
    return (x - y) * dir || (b.sold - a.sold) || a.name.localeCompare(b.name);
  };
  const cut = (list, n) => n > 0 ? list.slice(0, n) : list;

  /* ---------- the answers ----------
     Each returns {head, line, note, cols, rows, chart}. */
  const ANSWERS = {
    top(Q) {
      if (Q.by === 'soldOut') return soldOutTop(Q);
      /* Ties at 100%: the one that sold out faster first. */
      const byPct = (a, b) => { if (a.pct >= 1 && b.pct >= 1) { const x = soldOutOf(a), y = soldOutOf(b); if (x && y) return fasterOut(-1)({ ...a, ...x }, { ...b, ...y }); } return ranker('pct', Q.dir)(a, b); };
      const P = pool(Q), L = cut(P.list.slice().sort(Q.by === 'pct' ? byPct : ranker(Q.by, Q.dir)), Q.n), st = scopeText(Q);
      const val = g => Q.by === 'pct' ? pf(g.pct) + ' sold (' + nf(g.sold) + ' of ' + nf(g.units) + ')'
        : Q.by === 'sold' ? nf(g.sold) + ' units sold (of ' + nf(g.units) + ')' : num(g.perMonth, 1) + ' units a month';
      const head = (Q.dir < 0 ? 'Top ' : 'Lowest ') + (Q.n > 0 ? Math.min(Q.n, L.length) : 'all ' + L.length) + ' by ' + BY[Q.by] + ': ' + st;
      const line = !L.length ? '' : L[0].name + (Q.dir < 0 ? ' leads at ' : ' is lowest at ') + val(L[0])
        + (L.length > 1 ? ', then ' + listOf(L.slice(1, 3).map(g => g.name + ' (' + (Q.by === 'pct' ? pf(g.pct) : Q.by === 'sold' ? nf(g.sold) : num(g.perMonth, 1)) + ')')) : '') + '.';
      return { head, line, note: among(P.list.length, P.phases) + (Q.by === 'pct' ? ' Sold-out projects are included; ties at 100% go to the one that sold out faster, other ties to more units sold.' : ' Sold-out projects are included; ties go to the one with more units sold.') + (Q.by === 'perMonth' ? ' Per month runs from the first APDL date to today, so a project that sold out long ago reads low.' : '') + COMB + leftText(P.left),
        cols: cols('rank name sold units pct perMonth apdl dev state'), rows: L,
        chart: h => bars(h, L, g => Q.by === 'pct' ? g.pct : g[Q.by], { max: Q.by === 'pct' ? 1 : 0, track: Q.by === 'pct', text: g => Q.by === 'pct' ? pf(g.pct) : Q.by === 'sold' ? nf(g.sold) : num(g.perMonth, 1), label: BY[Q.by] }) };
    },
    pace(Q) {
      const P = pool(Q), per = period(Q), { out, short } = paced(P.list, per), st = scopeText(Q);
      /* Launched inside the period: too new to call slow or stalled (the tracker
         filter says the same), so those two lists leave them out. */
      const fresh = g => g.rows.every(p => p.apdl > per.from), weak = Q.pm === 'slow' || Q.pm === 'stalled';
      const young = weak ? out.filter(g => g.unsold > 0 && fresh(g)) : [];
      const gone = weak ? out.filter(g => g.unsold > 0 && !fresh(g) && g.inP <= 0 && goneOnTeduh(g)) : [];
      const open = out.filter(g => g.unsold > 0 && !(weak && fresh(g)) && !gone.includes(g));
      const seen = weak ? out.filter(g => !fresh(g) && !gone.includes(g)) : out;
      const defs = {
        fast: ['Fastest selling', () => out.filter(g => g.inP > 0).sort(ranker('inP', -1))],
        slow: ['Slowest selling', () => open.slice().sort((a, b) => (a.inP - b.inP) || (b.unsold - a.unsold))],
        /* Same test as the tracker filter: nothing in the period, and nothing since. */
        stalled: ['No sales', () => open.filter(g => g.inP <= 0 && !(per.to === DATA.weekLatest && g.since > 0)).sort((a, b) => b.unsold - a.unsold)],
        left: ['Closest to selling out at this pace', () => open.filter(g => g.months !== null).sort((a, b) => a.months - b.months)],
      };
      const [title, make] = defs[Q.pm], full = make(), L = cut(full, Q.n);
      const tail = full.length > L.length && Q.pm === 'stalled' ? ' ' + plural(full.length, 'project') + ' in all; the ' + L.length + ' with most unsold are shown.' : '';
      const line = !L.length ? '' : Q.pm === 'fast' ? L[0].name + ' sold the most ' + per.label + ': ' + plural(L[0].inP, 'unit') + (L.length > 1 ? ', then ' + listOf(L.slice(1, 3).map(g => g.name + ' (' + g.inP + ')')) : '') + '.'
        : Q.pm === 'slow' ? L[0].name + ' sold ' + plural(L[0].inP, 'unit') + ' ' + per.label + ', with ' + nf(L[0].unsold) + ' still unsold.'
        : Q.pm === 'stalled' ? plural(full.length, 'project') + ' of ' + nf(seen.length) + ' sold nothing ' + per.label + ', holding ' + nf(full.reduce((a, g) => a + g.unsold, 0)) + ' unsold units.'
        : L[0].name + ' would sell its last ' + nf(L[0].unsold) + ' units in ' + num(L[0].months, 1) + ' months at its pace ' + per.label + '.';
      let note = among(seen.length, seen.reduce((a, g) => a + g.phases, 0)) + ' Sales are net of cancellations, ' + per.label + ' (' + fdate(per.from, true) + ' reading to ' + fdate(per.to, true) + ').'
        + (Q.pm === 'left' ? ' Months left is unsold units at the same weekly pace; a short period makes it jumpy.' : '') + COMB + (young.length ? ' Not counted: ' + plural(young.length, 'project') + ' launched inside the period.' : '') + (gone.length ? ' Not counted: ' + plural(gone.length, 'project') + ' that TEDUH shows as sold out, so nothing is left there to sell.' : '') + leftText(P.left, short) + tail;
      if (!out.length && short.length) {
        const first = short.flatMap(g => g.rows).map(p => (readsOf(p)[0] || [''])[0]).filter(Boolean).sort()[0];
        note = 'No readings that far back: the earliest for these projects is ' + fdate(first) + '. Pick a shorter period.';
      }
      const un = Q.pm === 'stalled', lf = Q.pm === 'left';
      return { head: title + (Q.n > 0 && L.length > 1 && !un ? ' (' + L.length + ')' : '') + ': ' + st + ', ' + per.label, line, note,
        cols: cols('rank name inP pw unsold months sold units pct apdl dev'), rows: L,
        chart: h => bars(h, L, g => un ? g.unsold : lf ? g.months : Math.max(0, g.inP), { text: g => un ? nf(g.unsold) : lf ? num(g.months, 1) : plus(g.inP), label: un ? 'unsold units' : lf ? 'months left' : 'units sold in the period' }) };
    },
    groups(Q) {
      const ents = Q.ents.length ? Q.ents : Q.gby === 'state' ? STATES.map(s => 's:' + s) : DEVS.map(t => 'd:' + t.key);
      const per = period(Q), over = [];
      const rows = ents.map(e => {
        const q = { ...Q, dev: new Set(e.startsWith('d:') ? [e.slice(2)] : Q.dev), place: new Set(e.startsWith('d:') ? Q.place : [e]) };
        const P = pool(q), pc = paced(P.list, per); over.push(...P.left.over);
        const units = P.list.reduce((a, g) => a + g.units, 0), sold = P.list.reduce((a, g) => a + g.sold, 0);
        return { key: e, name: e.startsWith('d:') ? labelOf(e.slice(2)) : placeName(e), n: P.list.length, units, sold, unsold: units - sold,
          pct: units ? sold / units : null, short: pc.short.length,
          /* Mostly not read yet when the period began: no figure, rather than one or two projects' sales standing for all. */
          inP: pc.out.length && pc.short.length * 2 <= P.list.length ? pc.out.reduce((a, g) => a + g.inP, 0) : null };
      }).filter(r => Q.ents.length || r.n).sort(ranker(Q.by === 'perMonth' ? 'pct' : Q.by, -1));
      const kindWord = Q.ents.length ? '' : Q.gby === 'state' ? 'States' : 'Developers';
      const q2 = { ...Q, dev: Q.gby === 'dev' && !Q.ents.length ? new Set() : Q.dev };
      const some = q2.dev.size || Q.place.size || Q.type || Q.y0 || Q.y1 || Q.name.length;
      const head = (kindWord || listOf(ents.map(e => e.startsWith('d:') ? labelOf(e.slice(2)) : placeName(e)))) + ' compared'
        + (some ? ': ' + scopeText(q2, true) : '') + (Q.by === 'inP' ? (some ? ', ' : ': ') + 'units sold ' + per.label : '');
      const f = rows[0], by = Q.by === 'sold' ? 'sold' : Q.by === 'units' ? 'units' : Q.by === 'unsold' ? 'unsold' : Q.by === 'inP' ? 'inP' : 'pct';
      const say = r => by === 'pct' ? pf(r.pct) : by === 'inP' ? plus(r.inP) : nf(r[by]);
      const word = { pct: 'sold %', sold: 'units sold', units: 'units launched', unsold: 'unsold units', inP: 'units sold ' + per.label }[by];
      const line = !f ? '' : f.name + ' is highest by ' + word + ' at ' + say(f) + (by === 'pct' ? ' (' + nf(f.sold) + ' of ' + nf(f.units) + ')' : '')
        + (rows.length > 1 ? ', then ' + listOf(rows.slice(1, 3).map(r => r.name + ' (' + say(r) + ')')) : '') + '.';
      const shorts = rows.reduce((a, r) => a + (r.inP === null ? 0 : r.short), 0), noPer = rows.filter(r => r.n && r.inP === null).map(r => r.name);
      const ov = [...new Set(over)];
      return { head, line, note: 'As at ' + fdate(DATA.todayDate) + '. Net sold counts sales ' + per.label + ', less units put back to unsold' + (shorts ? ', without ' + plural(shorts, 'project') + ' not read at its start' : '') + '.'
          + (noPer.length ? ' No net sold figure for ' + listOf(noPer) + ': most of ' + (noPer.length > 1 ? 'their' : 'its') + ' projects were first read after that period began.' : '')
          + (Q.ents.length > 1 && Q.ents.some(e => !e.startsWith('d:')) ? ' Places can overlap, so these do not add up to a total.' : '') + EARLY + leftText({ over: ov }),
        cols: [COL.rank, { h: 'Name', t: 'text', f: r => r.name }, { h: 'Projects', t: 'int', f: r => r.n }, { h: 'Units launched', t: 'int', f: r => r.units },
          COL.sold, COL.unsold, COL.pct, { h: 'Net sold in period', t: 'plus', f: r => r.inP }], rows,
        noTable: true, chart: h => rankTable(h, rows, by, ents.every(e => e.startsWith('d:')) ? 'Developer' : kindWord ? 'State' : ents.some(e => e.startsWith('d:')) ? 'Name' : 'Place',
          'Net sold' + (/^w[1-9]/.test(Q.per) ? ', ' + Q.per.slice(1) + ' weeks' : Q.per === 'w0' ? ' since ' + fdate(per.from, true) : ' in period')) };
    },
    projects(Q) {
      const per = period(Q);
      const L = Q.picks.map(k => BYKEY.get(k)).filter(Boolean).map(g => paced([g], per).out[0] || { ...g, inP: null, pw: null, months: null });
      const best = L.slice().sort(ranker('pct', -1))[0];
      return { head: L.length ? listOf(L.map(g => g.name)) : 'Compare projects', line: L.length > 1 ? best.name + ' is the most sold at ' + pf(best.pct) + ' (' + nf(best.sold) + ' of ' + nf(best.units) + '); '
          + listOf(L.filter(g => g !== best).map(g => g.name + ' is at ' + pf(g.pct))) + '.' : '',
        note: L.length ? 'As at ' + fdate(DATA.todayDate) + '. Sold in period is ' + per.label + ', net of cancellations.' + (L.some(g => g.phases > 1) ? ' Phases with the same name are added together.' : '') : 'Add two to six projects above.',
        cols: cols('name sold units unsold pct inP pw months perMonth apdl kind state dev'), rows: L,
        chart: h => L.length && lines(h, L, Q.ly, per) };
    },
    supply(Q) {
      if (Q.sv === 'unsold') {
        const P = pool(Q), L = cut(P.list.filter(g => g.unsold > 0).sort((a, b) => b.unsold - a.unsold || a.name.localeCompare(b.name)), Q.n);
        const tot = P.list.reduce((a, g) => a + g.unsold, 0);
        return { head: 'Most unsold units: ' + scopeText(Q), line: L.length ? L[0].name + ' has the most unsold, ' + nf(L[0].unsold) + ' of ' + nf(L[0].units) + ' units'
            + (L.length > 1 ? ', then ' + listOf(L.slice(1, 3).map(g => g.name + ' (' + nf(g.unsold) + ')')) : '') + '. In all, ' + nf(tot) + ' units are unsold.' : '',
          note: among(P.list.length, P.phases) + ' A licensed unit not yet released for sale counts as unsold.' + COMB + leftText(P.left),
          cols: cols('rank name unsold units sold pct apdl dev state'), rows: L, chart: h => stack(h, L) };
      }
      const L = rowsFor(Q), noDate = L.filter(p => !p.apdl && !whyOut(p)).length, left = pool(Q).left;
      const yrs = [...new Set(L.filter(p => p.apdl).map(p => p.apdl.slice(0, 4)))].sort();
      const rows = yrs.map(y => {
        const P = pool({ ...Q, y0: y, y1: y }), units = P.list.reduce((a, g) => a + g.units, 0), sold = P.list.reduce((a, g) => a + g.sold, 0);
        return { name: y, n: P.list.length, ph: P.phases, units, sold, unsold: units - sold, pct: units ? sold / units : null };
      }).filter(r => r.n);
      const T = rows.reduce((a, r) => ({ ph: a.ph + r.ph, units: a.units + r.units, sold: a.sold + r.sold }), { ph: 0, units: 0, sold: 0 });
      const top = rows.slice().sort((a, b) => b.units - a.units)[0];
      return { head: 'Launches by year: ' + scopeText(Q), line: rows.length ? nf(T.units) + ' units launched' + (rows.length > 1 ? ' in ' + rows[0].name + '–' + rows[rows.length - 1].name + ', most in ' + top.name + ' (' + nf(top.units) + ')' : ' in ' + rows[0].name) + '; '
          + nf(T.sold) + ' sold (' + pf(T.sold / T.units) + '), ' + nf(T.units - T.sold) + ' unsold.' : '',
        note: 'By APDL date, as at ' + fdate(DATA.todayDate) + '. A project launched in phases counts in each year it launched one.' + EARLY + (noDate ? ' ' + plural(noDate, 'row') + ' with no APDL date not shown.' : '') + leftText(left),
        cols: [{ h: 'Year', t: 'text', f: r => r.name }, { h: 'Projects', t: 'int', f: r => r.n }, { h: 'Phases', t: 'int', f: r => r.ph }, { h: 'Units launched', t: 'int', f: r => r.units }, COL.sold, COL.unsold, COL.pct],
        rows, chart: h => yearCols(h, rows) };
    },
  };

  /* Top by time to sell out: only projects at 100% today. */
  function soldOutTop(Q) {
    const P = pool(Q), st = scopeText(Q);
    const all = P.list.map(g => { const o = soldOutOf(g); return o && { ...g, ...o }; }).filter(Boolean);
    const L = cut(all.slice().sort(fasterOut(Q.dir)), Q.n), notYet = P.list.length - all.length, seenN = all.filter(g => g.seen).length;
    const mo = g => (g.seen ? '' : '≤ ') + num(g.months, 1);
    const head = (Q.dir < 0 ? 'Fastest ' : 'Slowest ') + (Q.n > 0 ? Math.min(Q.n, L.length) : 'all ' + L.length) + ' to sell out: ' + st;
    const line = !L.length ? '' : L[0].name + ' sold out ' + (L[0].seen ? 'in ' : 'within ') + num(L[0].months, 1) + ' months of its APDL date (' + fdate(L[0].apdl) + (L[0].seen ? ', sold out by ' : ', already sold out at its first reading on ') + fdate(L[0].end) + ')'
      + (L.length > 1 ? ', then ' + listOf(L.slice(1, 3).map(g => g.name + ' (' + mo(g) + ' months)')) : '') + '.';
    const note = 'Among ' + plural(all.length, 'sold-out project') + ', as at ' + fdate(DATA.todayDate) + '; ' + nf(seenN) + ' of them sold out while tracked.'
      + ' Time runs from the first APDL date to the first reading at 100%.'
      + (all.length > seenN ? ' A pale bar (≤) was already sold out at its first reading, so it is the most it can have taken: TEDUH does not say when a unit sold, and its true place may be higher.' : '')
      + ' Ties go to the one seen selling out, then more units sold.'
      + (notYet ? ' Not sold out yet, so not ranked: ' + plural(notYet, 'project') + '.' : '') + COMB + leftText(P.left);
    return { head, line, note, cols: cols('rank name outM outK outD apdl units dev state'), rows: L, chart: h => timeline(h, L) };
  }

  /* Every project once, for Compare projects. */
  const BYKEY = new Map(combine(ONCE.filter(p => !whyOut(p))).map(g => [g.key, g]));
  const KEYFOR = new Map();           // any tracker's row -> the key it is compared under
  BYKEY.forEach((g, k) => g.rows.forEach(p => p.codes.forEach(c => KEYFOR.set(c, k))));

  /* ---------- charts ---------- */
  const CW = h => Math.max(300, Math.min(1240, h.clientWidth || innerWidth - 64));
  const CHART_MAX = 20;
  function hot(svg, x, y, w, h, show) {
    const r = sv('rect', { x, y, width: w, height: h, class: 'hit', tabindex: 0 });
    r.addEventListener('pointermove', show); r.addEventListener('pointerleave', hideTip);
    r.addEventListener('focus', () => { const b = r.getBoundingClientRect(); show({ clientX: b.left + b.width / 2, clientY: b.top + 8 }); });
    r.addEventListener('blur', hideTip);
    svg.appendChild(r); return r;
  }
  function frame(host, n, rw) {
    const W = CW(host), narrow = W < 560, LW = narrow ? 128 : 250, BH = 18, GAP = 13;
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${n * (BH + GAP) + 6}`, role: 'img' });
    host.appendChild(svg);
    return { W, LW, BH, GAP, PW: Math.max(80, W - LW - rw), svg, cut: narrow ? 17 : 36 };
  }
  const rowLabel = (c, y, t) => { const l = sv('text', { x: c.LW - 10, y: y + c.BH / 2 + 4, 'text-anchor': 'end', class: 'clab' }); l.textContent = trunc(t, c.cut); c.svg.appendChild(l); };
  const rowValue = (c, x, y, t) => { const v = sv('text', { x, y: y + c.BH / 2 + 4, class: 'vlab' }); v.textContent = t; c.svg.appendChild(v); };
  const gTip = g => [{ value: pf(g.pct), label: 'sold', color: 'var(--blue)' }, { value: nf(g.sold) + ' of ' + nf(g.units), label: 'units' }, { value: nf(g.unsold), label: 'unsold' }];
  function bars(host, list, val, o) {
    const L = list.slice(0, CHART_MAX), max = o.max || Math.max(1e-9, ...L.map(val)), c = frame(host, L.length, 66);
    L.forEach((g, i) => {
      const y = i * (c.BH + c.GAP) + 3, w = Math.max(2, Math.min(1, Math.max(0, val(g) || 0) / max) * c.PW);
      rowLabel(c, y, (i + 1) + '. ' + g.name);
      if (o.track) c.svg.appendChild(sv('rect', { x: c.LW, y, width: c.PW, height: c.BH, rx: 4, fill: 'var(--track)' }));
      c.svg.appendChild(sv('rect', { x: c.LW, y, width: w, height: c.BH, rx: 4, fill: 'var(--blue)', class: 'mark' }));
      rowValue(c, c.LW + (o.track ? c.PW : w) + 8, y, o.text(g));
      hot(c.svg, 0, y - c.GAP / 2, c.W, c.BH + c.GAP, e => showTip(e, (o.track ? [] : [{ value: o.text(g), label: o.label, color: 'var(--blue)' }]).concat(gTip(g)), g.name));
    });
    if (list.length > L.length) host.appendChild(el('p', 'note', 'The chart shows the first ' + CHART_MAX + '; the table has all ' + list.length + '.'));
  }
  function stack(host, list) {
    const L = list.slice(0, CHART_MAX);
    if (!L.length) return;
    const lg = el('div', 'lg');
    [['var(--blue)', 'Sold'], ['var(--track)', 'Unsold']].forEach(([col, t]) => { const s = el('span'), i = el('i', 'sw'); i.style.background = col; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    host.appendChild(lg);
    const c = frame(host, L.length, 112), max = Math.max(1, ...L.map(g => g.units));
    L.forEach((g, i) => {
      const y = i * (c.BH + c.GAP) + 3, full = Math.max(2, g.units / max * c.PW), s = g.units ? g.sold / g.units * full : 0;
      rowLabel(c, y, g.name);
      c.svg.appendChild(sv('rect', { x: c.LW, y, width: full, height: c.BH, rx: 4, fill: 'var(--track)', class: 'mark' }));
      if (s > 3) c.svg.appendChild(sv('rect', { x: c.LW, y, width: Math.max(2, s - (g.sold < g.units ? 2 : 0)), height: c.BH, rx: 4, fill: 'var(--blue)', class: 'mark' }));
      rowValue(c, c.LW + full + 8, y, nf(g.sold) + ' / ' + nf(g.units));
      hot(c.svg, 0, y - c.GAP / 2, c.W, c.BH + c.GAP, e => showTip(e, gTip(g), g.name));
    });
    if (list.length > L.length) host.appendChild(el('p', 'note', 'The chart shows the first ' + CHART_MAX + '; the table has all ' + list.length + '.'));
  }
  /* APDL date to sell-out, one bar per project on a shared calendar. Solid:
     seen selling out. Pale with a dashed edge: at most (already sold out at
     the first reading). */
  function timeline(host, list) {
    const L = list.slice(0, CHART_MAX);
    if (!L.length) return;
    const lg = el('div', 'lg');
    [['var(--blue)', 'Seen selling out while tracked', ''], ['var(--track)', 'Already sold out at first reading (at most)', '1px dashed var(--blue)']].forEach(([col, t, bd]) => {
      const s = el('span'), i = el('i', 'sw'); i.style.background = col; if (bd) { i.style.border = bd; i.style.boxSizing = 'border-box'; } s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    host.appendChild(lg);
    const W = CW(host), narrow = W < 560, LW = narrow ? 128 : 250, BH = 18, GAP = 13, TOP = 22, RW = 64, PW = Math.max(80, W - LW - RW);
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${TOP + L.length * (BH + GAP) + 6}`, role: 'img' });
    host.appendChild(svg);
    const t = d => Date.parse(d + 'T00:00:00Z');
    const y0 = +L.map(g => g.apdl).sort()[0].slice(0, 4), y1 = +L.map(g => g.end).sort().pop().slice(0, 4) + 1;
    const t0 = t(y0 + '-01-01'), t1 = t(y1 + '-01-01'), X = d => LW + (t(d) - t0) / (t1 - t0) * PW;
    const every = Math.max(1, Math.ceil((y1 - y0) / (narrow ? 4 : 8)));
    for (let y = y0; y <= y1; y += every) {
      const x = X(y + '-01-01');
      svg.appendChild(sv('line', { x1: x, x2: x, y1: TOP - 4, y2: TOP + L.length * (BH + GAP), class: 'gl' }));
      if (y < y1 || every === 1) { const k = sv('text', { x: x + 3, y: 13, class: 'tk' }); k.textContent = y; svg.appendChild(k); }
    }
    L.forEach((g, i) => {
      const y = TOP + i * (BH + GAP) + 3, a = X(g.apdl), w = Math.max(3, X(g.end) - a);
      const l = sv('text', { x: LW - 10, y: y + BH / 2 + 4, 'text-anchor': 'end', class: 'clab' }); l.textContent = trunc((i + 1) + '. ' + g.name, narrow ? 17 : 36); svg.appendChild(l);
      svg.appendChild(sv('rect', g.seen ? { x: a, y, width: w, height: BH, rx: 4, fill: 'var(--blue)', class: 'mark' }
        : { x: a + .5, y: y + .5, width: w - 1, height: BH - 1, rx: 4, fill: 'var(--track)', stroke: 'var(--blue)', 'stroke-width': 1, 'stroke-dasharray': '3 2', class: 'mark' }));
      const v = sv('text', { x: a + w + 6, y: y + BH / 2 + 4, class: 'vlab' }); v.textContent = (g.seen ? '' : '≤ ') + num(g.months, 1) + ' mo'; svg.appendChild(v);
      hot(svg, 0, y - GAP / 2, W, BH + GAP, e => showTip(e, [
        { value: (g.seen ? '' : '≤ ') + num(g.months, 1), label: g.seen ? 'months to sell out' : 'months at most', color: 'var(--blue)' },
        { value: fdate(g.apdl), label: 'APDL' }, { value: fdate(g.end), label: g.seen ? 'sold out by' : 'first reading, already sold out' },
        { value: nf(g.units), label: 'units' }], g.name));
    });
    if (list.length > L.length) host.appendChild(el('p', 'note', 'The chart shows the first ' + CHART_MAX + '; the table has all ' + list.length + '.'));
  }
  /* A project keeps its colour when another is removed. */
  const slot = new Map();
  const slotOf = k => { if (!slot.has(k)) { const used = new Set(S.picks.filter(x => x !== k).map(x => slot.get(x))); let i = 1; while (used.has(i) && i < 6) i++; slot.set(k, i); } return slot.get(k); };
  /* Only the picked period (26 Nov 2026, her call): every reading inside it,
     daily where there is one. Sold % is the running figure; units are sold
     since the period's first reading, so the line ends on Sold in period. */
  function lines(host, L, mode, per) {
    const dates = [...new Set(DATA.weeks.concat(DATA.todayDate, per.from, per.to, L.flatMap(g => g.rows.flatMap(p => readsOf(p).map(x => x[0])))))]
      .filter(d => d >= per.from && d <= per.to).sort();
    const sumAt = (g, d) => { const v = g.rows.map(p => at(p, d)); return v.some(nil) ? null : v.reduce((a, b) => a + b, 0); };
    const ser = L.map(g => { const base = sumAt(g, per.from); return { g, col: 'var(--s' + slotOf(g.key) + ')', pts: dates.map(d => {
      if (g.rows.every(p => p.apdl > d)) return null;       // the line starts at launch
      const s = sumAt(g, d); if (s === null) return null;
      return mode === 'pct' ? s / g.units : base === null ? null : s - base;
    }) }; });
    const first = dates.findIndex((_, i) => ser.some(s => s.pts[i] !== null));
    if (first < 0) return;
    const D = dates.slice(first); ser.forEach(s => { s.pts = s.pts.slice(first); });
    const lg = el('div', 'lg');
    ser.forEach(s => { const x = el('span'), i = el('i', 'swl'); i.style.background = s.col; x.appendChild(i); x.appendChild(document.createTextNode(s.g.name)); lg.appendChild(x); });
    host.appendChild(lg);
    const W = CW(host), H = 260, PL = 48, PR = 58, PT = 10, PB = 26;
    /* Over a few weeks sold % moves a point or two, so its axis spans the
       figures rather than 0-100%; units start at 0, the period's start. */
    const all = ser.flatMap(s => s.pts).filter(v => v !== null), pct = mode === 'pct';
    const lo0 = pct ? Math.min(...all) : Math.min(0, ...all), hi0 = pct ? Math.max(...all) : Math.max(1, ...all);
    const nice = r => { const m = Math.pow(10, Math.floor(Math.log10(r))); return [1, 2, 2.5, 5, 10].map(k => k * m).find(k => k >= r); };
    const step = pct ? Math.max(.01, nice(Math.max(.01, hi0 - lo0) / 4)) : Math.max(1, nice((hi0 - lo0) / 4));
    const lo = Math.max(0, Math.floor(lo0 / step + 1e-9) * step), hi = Math.max(lo + step, Math.ceil(hi0 / step - 1e-9) * step);
    const fm = v => pct ? (step < .05 ? (v * 100).toFixed(step < .02 ? 1 : 0) : Math.round(v * 100)) + '%' : plus(Math.round(v));
    const t0 = +new Date(D[0]), t1 = +new Date(D[D.length - 1]) || t0 + 1;
    const X = d => PL + (t1 === t0 ? 0 : (+new Date(d) - t0) / (t1 - t0)) * (W - PL - PR), Y = v => PT + (1 - (v - lo) / (hi - lo)) * (H - PT - PB);
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${H}`, role: 'img' });
    for (let v = lo; v <= hi + 1e-9; v += step) {
      svg.appendChild(sv('line', { x1: PL, x2: W - PR, y1: Y(v), y2: Y(v), class: 'gl' }));
      const t = sv('text', { x: PL - 8, y: Y(v) + 4, 'text-anchor': 'end', class: 'tk' }); t.textContent = fm(v); svg.appendChild(t);
    }
    const nT = Math.min(D.length, W < 560 ? 3 : 6);
    if (nT < 2) { const t = sv('text', { x: X(D[0]), y: H - 6, 'text-anchor': 'start', class: 'tk' }); t.textContent = fdate(D[0], true); svg.appendChild(t); }
    for (let k = 0; nT > 1 && k < nT; k++) {
      const d = D[Math.round(k * (D.length - 1) / (nT - 1))], t = sv('text', { x: X(d), y: H - 6, 'text-anchor': k === 0 ? 'start' : k === nT - 1 ? 'end' : 'middle', class: 'tk' });
      t.textContent = fdate(d, true); svg.appendChild(t);
    }
    const ends = [];
    ser.forEach(s => {
      let path = '', pen = false;
      s.pts.forEach((v, i) => { if (v === null) { pen = false; return; } path += (pen ? 'L' : 'M') + X(D[i]).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true; });
      svg.appendChild(sv('path', { d: path, fill: 'none', stroke: s.col, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      const li = s.pts.length - 1;
      if (s.pts[li] !== null) { svg.appendChild(sv('circle', { cx: X(D[li]), cy: Y(s.pts[li]), r: 4, fill: s.col, stroke: 'var(--surface)', 'stroke-width': 2 })); ends.push({ y: Y(s.pts[li]), t: fm(s.pts[li]) }); }
    });
    ends.sort((a, b) => a.y - b.y).forEach((e, i) => { if (i && e.y < ends[i - 1].y + 14) e.y = ends[i - 1].y + 14; });
    ends.forEach(e => { const t = sv('text', { x: W - PR + 9, y: e.y + 4, class: 'vlab' }); t.textContent = e.t; svg.appendChild(t); });
    const hair = sv('line', { y1: PT, y2: H - PB, class: 'ax', opacity: 0 }); svg.appendChild(hair);
    D.forEach((d, i) => {
      const a = i ? (X(D[i - 1]) + X(d)) / 2 : PL, b = i < D.length - 1 ? (X(d) + X(D[i + 1])) / 2 : W - PR;
      const r = hot(svg, a, PT, Math.max(1, b - a), H - PT - PB, e => {
        hair.setAttribute('x1', X(d)); hair.setAttribute('x2', X(d)); hair.setAttribute('opacity', 1);
        showTip(e, ser.map(s => ({ value: s.pts[i] === null ? 'no reading' : mode === 'pct' ? pf(s.pts[i]) : plus(s.pts[i]) + ' since ' + fdate(per.from, true), label: s.g.name, color: s.col })), fdate(d));
      });
      ['pointerleave', 'blur'].forEach(ev => r.addEventListener(ev, () => hair.setAttribute('opacity', 0)));
    });
    host.appendChild(svg);
  }

  /* ---------- Compare, New launches and Launches by year (24 Dec 2026) ----------
     Items 4-6 of drafts/visual-draft.html, her call. */
  /* The compared names as one ranked list. The bar is always the figure being
     ranked, so its lengths run in order; a minus runs left of the zero line. */
  const GROUP_FIRST = 12;
  let grpAll = false;
  const spanOf = (v, lo, hi) => ({ left: (Math.min(v, 0) - lo) / (hi - lo) * 100, width: Math.abs(v) / (hi - lo) * 100 });
  function rankTable(host, rows, by, first, sold) {
    const F = { pct: ['Sold %', r => r.pct, v => nil(v) ? '–' : pf(v)], n: ['Projects', r => r.n, nf], units: ['Units launched', r => r.units, nf],
      sold: ['Sold', r => r.sold, nf], unsold: ['Unsold', r => r.unsold, nf], inP: [sold, r => r.inP, v => nil(v) ? '–' : signed(v)] };
    const rest = ['pct', 'n', 'units', 'sold', 'unsold', 'inP'].filter(k => k !== by), phone = ['pct', 'inP', 'unsold'].filter(k => k !== by).slice(0, 2);
    const vals = rows.map(r => F[by][1](r) || 0), lo = Math.min(0, ...vals), hi = by === 'pct' ? 1 : Math.max(lo + 1, ...vals);
    const sc = el('div', 'rkwrap'), tb = el('table', 'plist rkt'), th = el('thead'), hr = el('tr'), bd = el('tbody');
    const tone = (td, k, r) => { if (k === 'inP' && r.inP) td.classList.add(r.inP > 0 ? 'up' : 'dn'); return td; };
    hr.appendChild(el('th', 'l', first)); hr.appendChild(el('th', 'l pb1', F[by][0])); hr.appendChild(el('th', '', ''));
    rest.forEach(k => hr.appendChild(el('th', phone.includes(k) ? '' : 'wideonly', F[k][0])));
    th.appendChild(hr); tb.appendChild(th);
    const short = !grpAll && rows.length > GROUP_FIRST + 2;
    (short ? rows.slice(0, GROUP_FIRST) : rows).forEach(r => {
      const tr = el('tr'), v = F[by][1](r); tr.appendChild(el('td', 'l nm', r.name));
      const b = el('td', 'l'), t = el('div', 'plbar' + (by === 'pct' ? '' : ' nt')), i = el('i'), s = spanOf(v || 0, lo, hi);
      i.style.marginLeft = s.left + '%'; i.style.width = s.width + '%'; if (v < 0) i.style.background = 'var(--orange)';
      t.appendChild(i); b.appendChild(t); tr.appendChild(b);
      tr.appendChild(tone(el('td', 'rkv', F[by][2](v)), by, r));
      rest.forEach(k => tr.appendChild(tone(el('td', phone.includes(k) ? '' : 'wideonly', F[k][2](F[k][1](r))), k, r)));
      bd.appendChild(tr);
    });
    tb.appendChild(bd); sc.appendChild(tb); host.appendChild(sc);
    if (rows.length > GROUP_FIRST + 2) { const m = el('button', 'ghost', short ? 'Show all ' + rows.length : 'Show the first ' + GROUP_FIRST); m.style.marginTop = '12px';
      m.onclick = () => { grpAll = short; host.textContent = ''; rankTable(host, rows, by, first, sold); }; host.appendChild(m); }
  }
  /* New launches: sold % against months on sale. A tap shows the nearest circle,
     since the ones near 0% sit close together. */
  function speed(host, L) {
    const lg = el('div', 'lg');
    [['var(--blue)', '', 'Has sales'], ['var(--surface)', '1.5px solid var(--muted)', 'No sales yet']].forEach(([col, bd, t]) => { const s = el('span'), i = el('i', 'sw'); i.style.cssText = 'border-radius:50%;box-sizing:border-box;background:' + col + (bd ? ';border:' + bd : ''); s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    lg.appendChild(el('span', '', 'Bigger circle = more units')); host.appendChild(lg);
    const W = CW(host), sm = W < 520, H = sm ? 380 : 430, PL = 42, PR = 14, PT = 16, PB = 40, MAX = NEW_DAYS / 30.44 + .05;
    const X = m => PL + (W - PL - PR) * Math.min(MAX, m) / MAX, Y = v => PT + (H - PT - PB) * (1 - v), rad = u => Math.min(26, Math.max(4, Math.sqrt(u) * (sm ? .24 : .32)));
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'New launches: months since the permit against sold percent' });
    const txt = (x, y, s, c, a) => { const e = sv('text', { x, y, 'text-anchor': a || 'middle', class: c }); e.textContent = s; svg.appendChild(e); return e; };
    [0, .25, .5, .75, 1].forEach(v => { svg.appendChild(sv('line', { x1: PL, x2: W - PR, y1: Y(v), y2: Y(v), class: 'gl' })); txt(PL - 7, Y(v) + 4, v * 100 + '%', 'tk', 'end'); });
    for (let m = 0; m <= 6; m++) txt(X(m), H - 20, m, 'tk');
    txt((PL + W - PR) / 2, H - 3, 'Months since the permit (APDL)', 'tk');
    const P = L.map(g => { const m = days(g.apdl, DATA.todayDate) / 30.44; return { g, m, x: X(m), y: Y(g.pct), r: rad(g.units) }; });
    P.slice().sort((a, b) => b.r - a.r).forEach(p => svg.appendChild(sv('circle', { cx: p.x, cy: p.y, r: p.r, class: 'mark', fill: p.g.sold ? 'var(--blue)' : 'var(--surface)', 'fill-opacity': p.g.sold ? .78 : .6, stroke: p.g.sold ? 'var(--surface)' : 'var(--muted)', 'stroke-width': 1.5 })));
    /* Names for the best sold only, each put where it covers no circle and no other name. */
    const cv = document.createElement('canvas').getContext('2d'); cv.font = '12px ' + getComputedStyle(document.body).fontFamily;
    const used = [];
    P.slice().sort((a, b) => b.g.pct - a.g.pct || b.g.units - a.g.units).slice(0, sm ? 4 : 8).forEach(p => {
      const n = trunc(p.g.name.length > 30 ? p.g.name.split(' @ ')[0] : p.g.name, 30), tw = cv.measureText(n).width + 2, rr = p.r + 5; let best = null;
      [[p.x + rr, p.y + 4, 'start'], [p.x - rr, p.y + 4, 'end'], [p.x, p.y - rr - 2, 'middle'], [p.x, p.y + rr + 11, 'middle'], [W, p.y - rr - 2, 'end']].forEach(([x, y, a], i) => {
        const x0 = a === 'start' ? x : a === 'end' ? x - tw : x - tw / 2, b = [x0, x0 + tw, y - 11, y + 3];
        const bad = i + (b[0] < PL || b[1] > W + 1 || b[3] > Y(0) + 6 ? 50 : 0) + 50 * used.filter(u => b[0] < u[1] && u[0] < b[1] && b[2] < u[3] && u[2] < b[3]).length
          + 50 * P.filter(q => { const dx = Math.max(b[0] - q.x, 0, q.x - b[1]), dy = Math.max(b[2] - q.y, 0, q.y - b[3]); return dx * dx + dy * dy < q.r * q.r; }).length;
        if (!best || bad < best.bad) best = { bad, x, y, a, b };
      });
      if (best.bad < 50) { used.push(best.b); txt(best.x, best.y, n, 'slab', best.a); }
    });
    const ring = sv('circle', { r: 0, fill: 'none', stroke: 'var(--ink)', 'stroke-width': 2, opacity: 0 }); svg.appendChild(ring);
    const hit = sv('rect', { x: 0, y: 0, width: W, height: H, class: 'hit' }), off = () => ring.setAttribute('opacity', 0);
    onHit(hit, e => {
      const q = svg.getBoundingClientRect(), k = W / q.width, x = (e.clientX - q.left) * k, y = (e.clientY - q.top) * k;
      const near = P.map(p => { const d = Math.hypot(p.x - x, p.y - y); return { p, d, out: Math.max(0, d - p.r) }; }).sort((a, b) => a.out - b.out || a.d - b.d)[0];
      if (!near || near.out > 28) { off(); hideTip(); return; }
      const { g, m } = near.p; ring.setAttribute('cx', near.p.x); ring.setAttribute('cy', near.p.y); ring.setAttribute('r', near.p.r + 3); ring.setAttribute('opacity', 1);
      document.addEventListener('pointerdown', off, { capture: true, once: true });   // the next tap clears it
      showTip(e, [{ value: pf(g.pct), label: 'sold (' + nf(g.sold) + ' of ' + nf(g.units) + ')', color: 'var(--blue)' }, { value: num(m, 1), label: 'months since the permit' }, { value: fdate(g.apdl), label: 'APDL' }], g.name + (g.state ? ', ' + g.state : ''));
    });
    hit.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') off(); });
    svg.appendChild(hit); host.appendChild(svg);
  }
  /* The newest years one by one (ten, eight on a phone) and everything older as
     one column, with a gap left for a year that launched nothing. */
  function foldYears(rows, keep) {
    const add = (L, name) => { const s = k => L.reduce((a, r) => a + r[k], 0), units = s('units'), sold = s('sold'); return { name, units, sold, unsold: units - sold, pct: units ? sold / units : null }; };
    const y1 = +rows[rows.length - 1].name, y0 = +rows[0].name, from = y1 - y0 > keep ? y1 - keep + 1 : y0, out = [];
    if (from > y0) out.push(add(rows.filter(r => +r.name < from), 'Up to ' + (from - 1)));
    for (let y = from; y <= y1; y++) out.push(add(rows.filter(r => +r.name === y), String(y)));
    return out;
  }
  /* The one or two launch years that hold most of what is unsold. */
  function unsoldYears(rows) {
    const T = rows.reduce((a, r) => a + r.unsold, 0), o = rows.slice().sort((a, b) => b.unsold - a.unsold);
    if (rows.length < 3 || !T) return '';
    const L = o[0].unsold / T >= .5 ? o.slice(0, 1) : o.slice(0, 2), share = L.reduce((a, r) => a + r.unsold, 0) / T;
    return share < .5 ? '' : listOf(L.map(r => r.name).sort()) + ' launches hold ' + whole(share) + ' of the unsold units';
  }
  const whole = v => v > 0 && v < .005 ? '<1%' : v < 1 && v >= .995 ? '99%' : Math.round(v * 100) + '%';
  function yearCols(host, rows) {
    const L = foldYears(rows, CW(host) < 520 ? 8 : 10), t1 = unsoldYears(rows); if (t1) host.appendChild(el('h4', 'ansub', t1));
    const lg = el('div', 'lg');
    [['var(--blue)', 'Sold'], ['var(--track)', 'Unsold']].forEach(([col, t]) => { const s = el('span'), i = el('i', 'sw'); i.style.background = col; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    lg.appendChild(el('span', '', '% = sold')); host.appendChild(lg);
    const W = CW(host), sm = W < 520, PL = sm ? 0 : 48, PH = 230, base = PH + 26, H = base + 36, max = Math.max(1, ...L.map(r => r.units)), k = PH / max, step = (W - PL) / L.length, bw = Math.min(56, step * .66);
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Units launched by year, sold and unsold' });
    const txt = (x, y, s, c, a) => { const e = sv('text', { x, y, 'text-anchor': a || 'middle', class: c }); if (sm) e.style.fontSize = '11px'; e.textContent = s; svg.appendChild(e); };
    const m10 = Math.pow(10, Math.floor(Math.log10(max / 3))), tick = Math.max(1, [1, 2, 2.5, 5, 10].map(v => v * m10).find(v => v >= max / 4));
    for (let v = 0; v <= max; v += tick) {
      svg.appendChild(sv('line', { x1: PL, x2: W, y1: base - v * k, y2: base - v * k, class: v ? 'gl' : 'ax' }));
      if (!sm) txt(PL - 8, base - v * k + 4, v >= 1000 ? num(v / 1000, v % 1000 ? 1 : 0) + 'k' : nf(v), 'tk', 'end');
    }
    L.forEach((r, i) => {
      const cx = PL + step * (i + .5), a = r.sold * k, u = r.unsold * k, x = cx - bw / 2;
      if (r.sold) svg.appendChild(sv('rect', { x, y: base - Math.max(1, a), width: bw, height: Math.max(1, a), rx: 2, fill: 'var(--blue)', class: 'mark' }));
      if (r.unsold) svg.appendChild(sv('rect', { x, y: base - a - u - (r.sold ? 2 : 0), width: bw, height: Math.max(1, u), rx: 3, fill: 'var(--track)', class: 'mark' }));
      if (r.units) txt(cx, base - a - u - 9, whole(r.pct), 'vlab');
      const y = r.name.split(' to ');
      if (y.length > 1) { txt(cx, base + 17, 'Up to', 'tk'); txt(cx, base + 31, y[1], 'tk'); } else txt(cx, base + 17, r.name, 'tk');
      const hit = sv('rect', { x: PL + step * i, y: 0, width: step, height: H, class: 'hit' });
      onHit(hit, e => showTip(e, r.units ? [{ value: nf(r.units), label: 'units launched' }, { value: nf(r.sold), label: 'sold (' + pf(r.pct) + ')', color: 'var(--blue)' }, { value: nf(r.unsold), label: 'unsold', color: 'var(--track)' }] : [{ value: 'No launches', label: '' }], r.name));
      svg.appendChild(hit);
    });
    host.appendChild(svg);
  }

  /* ---------- Summary, Price and New launches (24 Dec 2026) ---------- */
  const noYears = Q => ({ ...Q, y0: '', y1: '' });
  const signed = v => (v > 0 ? '+' : v < 0 ? '−' : '') + nf(Math.abs(v));
  const minus = v => v < 0 ? '−' + nf(-v) : nf(v);
  const PRICE_FROM = String(THIS_YEAR - 2), NEW_DAYS = 183, FEW = 200;
  const newFrom = () => addDays(DATA.todayDate, -NEW_DAYS);
  const kept = c => ({ h: c[0], t: c[1], f: c[2] });
  function launched(Q) {
    const P = pool(noYears(Q)), from = newFrom(), all = P.list.filter(g => g.apdl && g.apdl >= from);
    return { P, from, all, units: all.reduce((a, g) => a + g.units, 0), sold: all.reduce((a, g) => a + g.sold, 0), none: all.filter(g => !g.sold) };
  }
  /* A plain table of our own: heads are strings ("<" in front = left-aligned),
     cells are strings, or {g} for a project's name, or {d} for a coloured change. */
  function table(host, heads, rows, cls) {
    const sc = el('div', 'scroll antab ' + (cls || '')), tb = el('table'), th = el('thead'), hr = el('tr'), bd = el('tbody');
    const left = heads.map(h => h[0] === '<');
    heads.forEach((h, i) => hr.appendChild(el('th', left[i] ? 'l' : '', left[i] ? h.slice(1) : h)));
    th.appendChild(hr); tb.appendChild(th);
    rows.forEach(r => { const tr = el('tr'); r.forEach((c, i) => {
      const td = el('td', left[i] ? 'l' : '');
      if (c && c.g) { td.classList.add('nm'); const b = el('button', 'anlink', c.g.name); b.title = 'Open on the ' + labelOf(c.g.tracker) + ' tracker'; b.onclick = () => goTo(c.g); td.appendChild(b); td.appendChild(el('span', 'sotag', c.g.state || labelOf(c.g.tracker))); }
      else if (c && typeof c === 'object') { td.textContent = signed(c.d); if (c.d) td.classList.add(c.d > 0 ? 'up' : 'dn'); }
      else td.textContent = c;
      tr.appendChild(td); }); bd.appendChild(tr); });
    tb.appendChild(bd); sc.appendChild(tb); host.appendChild(sc);
  }
  /* Units added and units put back to unsold, by week ending Friday, from the
     day-to-day readings. A project counts from its second reading. */
  function weeklyMoves(rows, n) {
    const last = DATA.weekLatest, W = [];
    for (let i = n - 1; i >= 0; i--) W.push({ to: addDays(last, -7 * i), from: addDays(last, -7 * i - 7), up: 0, down: 0 });
    rows.forEach(p => { const R = readsOf(p); for (let i = 1; i < R.length; i++) {
      const v = R[i][1] - R[i - 1][1]; if (!v) continue;
      const w = W.find(x => R[i][0] > x.from && R[i][0] <= x.to); if (w) { if (v > 0) w.up += v; else w.down -= v; }
    } });
    return W;
  }
  /* fit: drawn to the width it has, naming only the best week, the newest and
     any week TEDUH was down (Home). Otherwise every bar is named. */
  function moves(host, W, fit) {
    const lg = el('div', 'lg');
    [['var(--blue)', 'Added to sold'], ['var(--orange)', 'Put back to unsold']].forEach(([col, t]) => { const s = el('span'), i = el('i', 'sw'); i.style.background = col; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    host.appendChild(lg);
    const box = el('div', 'anwk' + (fit ? ' fit' : '')); host.appendChild(box);
    const w = fit ? CW(host) : Math.max(600, CW(host)), up = Math.max(1, ...W.map(x => x.up)), dn = Math.max(0, ...W.map(x => x.down)), k = 170 / (up + dn), top = 20, base = top + up * k, H = base + dn * k + 54;
    const svg = sv('svg', { width: '100%', viewBox: `0 0 ${w} ${H}`, role: 'img', 'aria-label': 'Units added to sold and put back to unsold, by week' }), step = w / W.length, bw = Math.min(56, step * .62);
    svg.appendChild(sv('line', { x1: 0, x2: w, y1: base, y2: base, class: 'gl' }));
    W.forEach((x, i) => {
      const d = DOWN.find(q => q.to > x.from && q.from <= x.to), last = W.length - 1 - i;
      const cx = step * (i + .5), t = (y, s, c, at) => { const e = sv('text', { x: at || cx, y, 'text-anchor': 'middle', class: c }); e.textContent = s; svg.appendChild(e); };
      svg.appendChild(sv('rect', { x: cx - bw / 2, y: base - x.up * k, width: bw, height: Math.max(1, x.up * k), rx: 3, fill: 'var(--blue)', class: 'mark' }));
      if (x.down) svg.appendChild(sv('rect', { x: cx - bw / 2, y: base + 2, width: bw, height: Math.max(1, x.down * k), rx: 3, fill: 'var(--orange)', class: 'mark' }));
      if (!fit || !last || x.up === up || d) t(base - x.up * k - 5, nf(x.up), 'vlab');
      if (x.down && !fit) t(base + x.down * k + 15, nf(x.down), 'vlab');
      if (!fit || last % (w < 420 ? 3 : w < 640 ? 2 : 1) === 0) t(H - 18, fdate(x.to, true), 'tk', fit ? Math.min(w - 19, Math.max(19, cx)) : cx);
      if (d) t(H - 4, d.text, 'tk', Math.min(w - 58, Math.max(58, cx)));
      hot(svg, step * i, 0, step, H, e => showTip(e, [{ value: nf(x.up), label: 'added to sold', color: 'var(--blue)' }, { value: nf(x.down), label: 'put back to unsold', color: 'var(--orange)' }, { value: signed(x.up - x.down), label: 'net' }], 'Week to ' + fdate(x.to)));
    });
    box.appendChild(svg);
  }
  /* Four weeks to the last Friday against the four before, over the projects
     read on all three Fridays. Summary and Home both use this one. */
  const sumOf = (L, k) => L.reduce((a, g) => a + g[k], 0);
  function fourWeeks(P) {
    const to = DATA.weekLatest, mid = addDays(to, -28), from = addDays(to, -56);
    const net = (g, a, b) => { const v = g.rows.map(p => soldIn(p, a, b)); return v.some(nil) ? null : v.reduce((x, y) => x + y, 0); };
    const all = P.list.map(g => { const cur = net(g, mid, to), prev = net(g, from, mid); return { ...g, cur, prev, diff: nil(cur) || nil(prev) ? null : cur - prev }; });
    const both = all.filter(g => g.diff !== null), cur = sumOf(both, 'cur'), prev = sumOf(both, 'prev'), diff = cur - prev;
    return { to, mid, from, all, both, cur, prev, diff, ch: prev > 0 ? diff / prev : null };
  }
  /* The figure boxes. A box with a view opens Analysis on it. */
  function tile(k, l, v, s, a, go) { const b = el(a ? 'button' : 'div', 'ankpi'); b.appendChild(el('span', '', l)); b.appendChild(el('b', '', v)); b.appendChild(el('span', '', s)); if (a) b.onclick = () => go(a); k.appendChild(b); }
  /* Home: this week's figures before anything is opened (her call, 24 Dec 2026,
     from drafts/visual-draft.html). The same sums as Summary, over every tracker
     with a code on two of them counted once; "since" runs from the last Friday
     before today, so on a Friday it is the whole week. */
  function home() {
    const Q = blank(), P = pool(Q), F = fourWeeks(P), L = launched(Q), per = period({ per: 'w0' }), now = paced(P.list, per).out;
    const units = sumOf(P.list, 'units'), sold = sumOf(P.list, 'sold'), day = fdate(per.from, true), moved = now.filter(g => g.inP).length;
    const go = a => openAnalysis(Object.assign(blank(), a));
    const k = $id('hometiles'); k.textContent = '';
    tile(k, 'Net units sold since ' + day, plus(sumOf(now, 'inP')), plural(moved, 'project') + ' moved', { a: 'pace', pm: 'fast', per: 'w0' }, go);
    tile(k, 'Net units sold, 4 weeks to ' + fdate(F.to, true), nf(F.cur), nf(F.prev) + ' the 4 weeks before', { a: 'summary' }, go);
    tile(k, 'Unsold units', nf(units - sold), pf(sold / units) + ' of ' + nf(units) + ' sold', { a: 'supply', sv: 'unsold' }, go);
    tile(k, 'Launched in the last 6 months', nf(L.all.length), L.all.length ? pf(L.sold / L.units) + ' of their units sold' : 'no launches', { a: 'launch' }, go);
    const c = $id('homewk'); c.textContent = ''; moves(c, weeklyMoves(P.list.flatMap(g => g.rows), 12), true);
    $id('homebesth').textContent = 'Selling most since ' + day;
    const tb = $id('homebest'), bd = el('tbody'); tb.textContent = '';
    const best = now.filter(g => g.inP > 0).sort(ranker('inP', -1)).slice(0, 6);
    best.forEach(g => { const tr = el('tr'), n = el('td', 'l nm'), b = el('button', 'anlink', g.name);
      b.title = 'Open on the ' + labelOf(g.tracker) + ' tracker'; b.onclick = () => goTo(g);
      n.appendChild(b); n.appendChild(el('small', '', g.state || labelOf(g.tracker))); tr.appendChild(n); tr.appendChild(newTd('', g.inP)); bd.appendChild(tr); });
    if (!best.length) { const tr = el('tr'); tr.appendChild(el('td', 'l', 'No sales recorded yet since ' + day + '.')); bd.appendChild(tr); }
    tb.appendChild(bd);
  }
  ANSWERS.summary = Q0 => {
    const Q = noYears(Q0), P = pool(Q), st = scopeText(Q), sum = sumOf, { to, mid, from, all, both, cur, prev, diff, ch } = fourWeeks(P);
    const steady = diff === 0 || (ch !== null && Math.abs(ch) <= .05);
    const chText = ch === null ? '' : ' (' + (diff < 0 ? '−' : '+') + num(Math.abs(ch) * 100, 1) + '%)';
    const head = (steady ? 'Sales held steady' : diff > 0 ? 'Sales rose' : 'Sales fell') + ' over the last four weeks: ' + st;
    const pts = [plural(both.length, 'project') + ' sold ' + nf(cur) + ' units net in the four weeks to ' + fdate(to) + ', against ' + nf(prev) + ' in the four weeks before' + chText + '.'];
    /* One project behind most of the change, if there is one. */
    const big = both.filter(g => g.diff && Math.sign(g.diff) === Math.sign(diff)).sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff))[0];
    if (big && both.length > 5 && Math.abs(diff) >= 10 && Math.abs(big.diff) >= Math.abs(diff) / 2)
      pts.push('The biggest part of that is ' + big.name + ': ' + minus(big.cur) + ' against ' + minus(big.prev) + '. Without it, sales were ' + nf(cur - big.cur) + ' against ' + nf(prev - big.prev) + '.');
    const cutBy = key => { const m = new Map(); all.forEach(g => { const k = g[key]; if (!k) return; if (!m.has(k)) m.set(k, { k, cur: 0, prev: 0, unsold: 0 }); const r = m.get(k); r.unsold += g.unsold; if (g.diff !== null) { r.cur += g.cur; r.prev += g.prev; } }); return [...m.values()].sort((a, b) => b.cur - a.cur || b.unsold - a.unsold); };
    const states = cutBy('state'), kinds = cutBy('kind');
    if (states.length > 1) {
      const o = states.slice().sort((a, b) => (b.cur - b.prev) - (a.cur - a.prev)), u = o[0], d = o[o.length - 1], b = [];
      if (u.cur > u.prev) b.push(u.k + ' rose the most, ' + minus(u.cur) + ' against ' + minus(u.prev));
      if (d.cur < d.prev) b.push(d.k + ' fell the most, ' + minus(d.cur) + ' against ' + minus(d.prev));
      if (b.length) pts.push(b.join('; ') + '.');
    }
    const sell = all.filter(g => g.cur > 0).sort((a, b) => b.cur - a.cur), sT = sum(sell, 'cur');
    if (sell.length > 20) pts.push('The ten best sellers made ' + pf(sum(sell.slice(0, 10), 'cur') / sT) + ' of the ' + nf(sT) + ' units sold by ' + plural(sell.length, 'project') + '.');
    const stalled = ANSWERS.pace({ ...Q, pm: 'stalled', per: 'w4', n: 0 }).rows, L = launched(Q);
    const why = g => { const day = g.rows.flatMap(p => readsOf(p).filter(x => x[0] > mid && x[0] <= to).map(x => [x[0], x[1] - (at(p, addDays(x[0], -1)) || 0)])).sort((a, b) => a[1] - b[1])[0];
      return !g.prev && g.sold === at4(g) ? 'First sales recorded' : g.pct >= .95 && g.diff < 0 ? pf(g.pct) + ' sold, little left' : g.diff < 0 && day && day[1] <= -40 ? nf(-day[1]) + ' put back to unsold on ' + fdate(day[0], true) : g.cur < 0 ? 'More put back than sold' : !g.prev && g.cur > 0 ? 'No sales the 4 weeks before' : ''; };
    const at4 = g => g.rows.every(p => at(p, mid) === 0) ? g.sold : -1;
    const movers = both.filter(g => g.unsold > 0 || g.diff > 0), up = movers.filter(g => g.diff > 0).sort((a, b) => b.diff - a.diff || b.cur - a.cur).slice(0, 6), down = movers.filter(g => g.diff < 0).sort((a, b) => a.diff - b.diff || a.cur - b.cur).slice(0, 6);
    const rowsUsed = P.list.flatMap(g => g.rows), glitch = P.list.filter(g => g.rows.some(p => p.codes.some(c => GLITCH[c])));
    const hs = ['Last 4 wks', 'Before', 'Change'];
    return { head, points: pts, line: pts.join(' '), noTable: true,
      note: among(P.list.length, P.phases) + ' Sales are net of units put back to unsold. The comparison uses only projects read on ' + fdate(from, true) + ', ' + fdate(mid, true) + ' and ' + fdate(to, true) + '.'
        + glitch.map(g => ' ' + g.name + '’s wrong TEDUH readings (' + g.rows.flatMap(p => p.codes).filter(c => GLITCH[c]).map(c => fdate(GLITCH[c][0], true) + ' to ' + fdate(GLITCH[c][1], true)).join(', ') + ') are skipped.').join('') + leftText(P.left),
      cols: cols('rank name').concat([kept(['Last 4 weeks', 'plus', g => g.cur]), kept(['4 weeks before', 'plus', g => g.prev]), kept(['Change', 'plus', g => g.diff])], cols('sold units unsold pct apdl dev state kind')),
      rows: all.slice().sort((a, b) => nil(a.cur) - nil(b.cur) || b.cur - a.cur || b.sold - a.sold),
      chart: h => {
        const k = el('div', 'ankpis'); h.appendChild(k);
        const go = a => { Object.assign(S, { y0: '', y1: '', n: 10 }, a); fixBy(); show(); };
        const units = sum(P.list, 'units'), sold = sum(P.list, 'sold');
        tile(k, 'Net units sold, last 4 weeks', nf(cur), nf(prev) + ' the 4 weeks before' + chText, { a: 'pace', pm: 'fast', per: 'w4' }, go);
        tile(k, 'Unsold units', nf(units - sold), 'of ' + nf(units) + '; ' + pf(sold / units) + ' sold', { a: 'supply', sv: 'unsold' }, go);
        tile(k, 'Projects with no sales in 4 weeks', nf(stalled.length), 'holding ' + nf(sum(stalled, 'unsold')) + ' unsold units', { a: 'pace', pm: 'stalled', per: 'w4' }, go);
        tile(k, 'Launched in the last 6 months', nf(L.all.length), L.all.length ? pf(L.sold / L.units) + ' sold (' + nf(L.sold) + ' of ' + nf(L.units) + ' units)' : 'no launches', { a: 'launch' }, go);
        h.appendChild(el('h4', 'ansub', 'Units added and put back, each week')); moves(h, weeklyMoves(rowsUsed, 12));
        const two = el('div', 'antwo'); h.appendChild(two);
        [['By state', 'State', states], ['By type', 'Type', kinds]].forEach(([t, h1, R]) => { const d = el('div'); d.appendChild(el('h4', 'ansub', t)); table(d, ['<' + h1].concat(hs, 'Unsold now'), R.map(r => [r.k, minus(r.cur), minus(r.prev), { d: r.cur - r.prev }, nf(r.unsold)])); two.appendChild(d); });
        [['Speeding up', up], ['Slowing down', down]].forEach(([t, R]) => { if (!R.length) return; h.appendChild(el('h4', 'ansub', t)); table(h, ['<Project'].concat(hs, 'Sold %', '<Why'), R.map(g => [{ g }, minus(g.cur), minus(g.prev), { d: g.diff }, pf(g.pct), why(g)])); });
      } };
  };
  ANSWERS.launch = Q0 => {
    const Q = noYears(Q0), L = launched(Q), st = scopeText(Q), BIG = 100;
    const list = L.all.filter(g => g.units >= BIG).sort((a, b) => b.pct - a.pct || b.sold - a.sold || b.units - a.units), rows = cut(list, Q.n), small = L.all.length - list.length;
    return { head: 'New launches, last 6 months: ' + st,
      line: !L.all.length ? '' : plural(L.all.length, 'project') + ' launched ' + nf(L.units) + ' units; ' + nf(L.sold) + ' are sold (' + pf(L.sold / L.units) + ').' + (L.none.length ? ' ' + plural(L.none.length, 'project') + ' with ' + nf(L.none.reduce((a, g) => a + g.units, 0)) + ' units ' + (L.none.length === 1 ? 'has' : 'have') + ' no sales recorded yet.' : ''),
      note: 'First APDL on or after ' + fdate(L.from) + ', as at ' + fdate(DATA.todayDate) + '. Listed by sold %' + (small ? '; ' + plural(small, 'project') + ' under ' + BIG + ' units ' + (small === 1 ? 'is' : 'are') + ' counted above but not listed' : '') + '. A project whose first phase is older is not a new launch.' + leftText(L.P.left),
      cols: cols('rank name apdl units sold unsold pct dev state kind'), rows,
      chart: h => { speed(h, list); h.appendChild(el('p', 'note', 'Higher is better sold; further left is newer. ' + (list.length > 1 ? 'All ' + list.length + ' projects of ' + BIG + ' units or more are drawn' : 'The one project of ' + BIG + ' units or more is drawn') + (rows.length < list.length ? '; the table has the ' + rows.length + ' most sold.' : '.'))); } };
  };
  /* Units by TEDUH's list price. Units and sold are TEDUH's own counts. */
  ANSWERS.price = Q0 => {
    const Q = Q0.y0 || Q0.y1 ? Q0 : { ...Q0, y0: PRICE_FROM }, P = pool(Q), B = DATA.bandWeeks, w4 = Q.pr === 'w4' && !!B.from;
    const m = new Map(); let noPrice = 0, late = 0;
    P.list.flatMap(g => g.rows).forEach(p => {
      if (!p.price || !p.price.bands.length) { noPrice++; return; }
      if (!p.state || !p.kind) return;
      const k = p.state + '|' + p.kind; if (!m.has(k)) m.set(k, { name: p.state + ' ' + p.kind.toLowerCase(), n: 0, units: 0, b: new Map() });
      const c = m.get(k); c.n++; const cell = l => { if (!c.b.has(l)) c.b.set(l, { units: 0, sold: 0, w4: 0 }); return c.b.get(l); };
      p.price.bands.forEach(b => { const x = cell(b.label); x.units += b.n; x.sold += b.sold; c.units += b.n; });
      if (p.price.sold4) p.price.sold4.forEach(([l, v]) => { cell(l).w4 += v; });
      else if (B.from && p.apdl > B.from) p.price.bands.forEach(b => { cell(b.label).w4 += b.sold; }); else if (B.from) late++;
    });
    const C = [...m.values()].sort((a, b) => b.units - a.units).slice(0, 6), rows = [];
    C.forEach(c => DATA.priceBands.forEach(l => { const x = c.b.get(l); if (x && x.units) rows.push({ name: c.name, band: l, units: x.units, sold: x.sold, unsold: x.units - x.sold, pct: x.sold / x.units, w4: x.w4 }); }));
    const ok = rows.filter(r => r.units >= FEW), best = ok.slice().sort((a, b) => w4 ? b.w4 - a.w4 : b.pct - a.pct)[0], low = ok.slice().sort((a, b) => a.pct - b.pct)[0];
    const odd = [...new Set(P.list.flatMap(g => g.rows).filter(p => p.price && (p.price.odd_eg || []).some(x => x[0] === 'list')).map(p => p.name))];
    const nextAt = B.saved.length ? addDays(B.saved[0], 28) : '';
    const say = r => r.name + ' at ' + r.band;
    return { head: (w4 ? 'Sold in the last 4 weeks, by price: ' : 'Sold to date, by price: ') + scopeText(Q), noTable: true,
      line: !best ? '' : w4 ? say(best) + ' sold the most, ' + nf(best.w4) + ' units.' : say(best) + ' is the most sold, at ' + pf(best.pct) + ' (' + nf(best.sold) + ' of ' + nf(best.units) + ')' + (low && low !== best ? '; ' + say(low) + ' is the least, at ' + pf(low.pct) + ' (' + nf(low.sold) + ' of ' + nf(low.units) + ')' : '') + '.',
      note: 'List price in RM, from TEDUH’s unit lists, as at ' + fdate(DATA.todayDate) + '. Units here are TEDUH’s count, so totals can differ from your own.' + (C.length < m.size ? ' The ' + C.length + ' largest groups of ' + m.size + ' are shown.' : '')
        + (w4 ? ' Sales are net, ' + fdate(B.from, true) + ' to ' + fdate(B.to, true) + (late ? ', without ' + plural(late, 'phase') + ' not saved at the start' : '') + '.' : ' Sold to date mixes older and newer projects.' + (!B.from && nextAt ? ' What sold in the last 4 weeks can be shown from ' + fdate(nextAt) + '; prices have been saved every Friday since ' + fdate(B.saved[0]) + '.' : ''))
        + (noPrice ? ' ' + plural(noPrice, 'phase') + ' with no prices left out.' : '')
        + (odd.length ? ' Units with a price typed wrong on TEDUH are left out: ' + listOf(odd) + '.' : ''),
      cols: [{ h: 'Group', t: 'text', f: r => r.name }, { h: 'List price (RM)', t: 'text', f: r => r.band }, { h: 'Units', t: 'int', f: r => r.units }, COL.sold, COL.unsold, COL.pct].concat(B.from ? [{ h: 'Sold in last 4 weeks', t: 'plus', f: r => r.w4 }] : []), rows,
      chart: h => {
        const sc = el('div', 'scroll antab anheat'), tb = el('table'), th = el('thead'), hr = el('tr'), bd = el('tbody'), max = Math.max(1, ...ok.map(r => r.w4));
        hr.appendChild(el('th', 'l', 'List price (RM)')); C.forEach(c => { const t = el('th', '', c.name); t.title = plural(c.n, 'phase'); hr.appendChild(t); }); th.appendChild(hr); tb.appendChild(th);
        DATA.priceBands.forEach(l => { const tr = el('tr'); tr.appendChild(el('td', 'l', l)); C.forEach(c => {
          const x = c.b.get(l), td = el('td');
          if (!x || !x.units) td.textContent = '–'; else if (x.units < FEW) { td.className = 'few'; td.textContent = 'under ' + FEW + ' units'; }
          else { td.appendChild(el('b', '', w4 ? minus(x.w4) : pf(x.sold / x.units))); td.appendChild(el('small', '', nf(x.units - x.sold) + ' unsold'));
            td.style.background = 'color-mix(in srgb,var(--blue) ' + Math.round((w4 ? Math.max(0, x.w4) / max : x.sold / x.units) * 42) + '%,var(--surface))'; }
          tr.appendChild(td); }); bd.appendChild(tr); });
        tb.appendChild(bd); sc.appendChild(tb); h.appendChild(sc);
      } };
  };

  /* ---------- reading a typed question ----------
     Longest known phrase first, then numbers and dates, then filler. Anything
     left is named back to her and nothing is run. */
  const FILLER = new Set(('the a an of in at on to for by with from and or is are was were be been do does did has have had me my our i we you please show list give tell what whats which who where '
    + 'how many much that this those these it its their all any project projects development developments developer developers unit units sale sales sell sells selling sold '
    + 'launched launch launching been being so far currently now right than as per each within between during over tracker trackers tracked there most more data figures number numbers '
    + 'among under can could would see get find compared have rank ranked ranking performing performance property properties').split(' '));
  const ALIAS = { spsetia: ['sp setia', 's p setia', 'setia'], simedarby: ['sime', 'sime darby property'], ecoworld: ['eco world', 'ecoworld'], mahsing: ['mah sing'], uem: ['uem', 'uem sunrise'],
    skyworld: ['sky world'], mbworld: ['mb world', 'mbw'], chinhin: ['chin hin'], cpiland: ['cpi', 'cpi land'], trinitygroup: ['trinity'], tslaw: ['ts law', 'tslaw'], majesticgen: ['majestic'],
    setiaawan: ['setia awan'], gamuda: ['gamuda'], platinumvictory: ['platinum victory', 'pv'], lbs: ['lbs bina'], brdb: ['brdb'], ksl: ['ksl'] };
  const PLACE_ALIAS = { 's:Kuala Lumpur': ['kl', 'wilayah persekutuan'], 's:Penang': ['pulau pinang'], 's:Negeri Sembilan': ['n9', 'ns', 'n sembilan'], 's:Melaka': ['malacca'],
    'a:status13': ['klang valley', 'kv'], 'a:seputeh': ['seputeh', 'seputeh hills'], 'a:ukay': ['ukay'], 'a:johor': ['johor tracker', 'johor area tracker', 'johor area'] };
  const TYPE_ALIAS = { Landed: ['landed', 'landed house', 'landed houses', 'terrace', 'terraces', 'terrace house', 'terrace houses', 'semi d', 'bungalow', 'bungalows', 'townhouse', 'townhouses'],
    'High-rise': ['high rise', 'highrise', 'high rises', 'condo', 'condos', 'condominium', 'condominiums', 'apartment', 'apartments', 'serviced apartment', 'serviced apartments', 'service apartment', 'service apartments', 'soho'] };
  /* phrase -> what it asks for. Checked longest first, so "most unsold" beats "unsold". */
  const CMD = {
    'top:': ['top', 'best', 'best selling', 'top selling', 'highest', 'leading', 'top performing', 'best performing', 'most sold'],
    'low:': ['bottom', 'worst', 'lowest', 'worst selling', 'least sold'],
    'by:pct': ['sold percentage', 'percentage sold', 'percentage', 'percent', 'percent sold', 'sold percent', 'take up', 'take up rate', 'takeup', 'sell through'],
    'by:sold': ['units sold', 'by units sold', 'most units sold', 'by units', 'by volume', 'biggest seller', 'biggest sellers', 'number of units sold'],
    'by:soldOut': ['time to sell out', 'time taken to sell out', 'time taken to fully sell', 'time to fully sell', 'time taken to sell off', 'time to sell off', 'fastest to sell out', 'quickest to sell out', 'fastest sold out', 'sold out fastest', 'took to sell out'],
    'by:soldOutSlow': ['longest to sell out', 'slowest to sell out', 'slowest sold out', 'took longest to sell out'],
    'by:perMonth': ['per month', 'a month', 'monthly', 'units per month', 'sold per month'],
    'pm:fast': ['fastest', 'fastest selling', 'fast selling', 'sold the most', 'most sales', 'sold most', 'selling fastest', 'selling the most', 'fast movers', 'movers', 'pace', 'speed', 'momentum'],
    'pm:slow': ['slowest', 'slowest selling', 'slow selling', 'slow', 'selling slowest', 'slow movers', 'sold the least'],
    'pm:stalled': ['stalled', 'no sales', 'no sale', 'sold nothing', 'not selling', 'not moving', 'zero sales', 'stuck', 'without sales', 'didnt sell', 'did not sell'],
    'pm:left': ['months left', 'sell out', 'selling out', 'sold out soon', 'closest to selling out', 'nearest to selling out', 'how long to sell', 'time to sell', 'months to sell out', 'about to sell out', 'almost sold out', 'nearly sold out'],
    'sv:unsold': ['unsold', 'most unsold', 'most unsold units', 'unsold units', 'unsold stock', 'remaining', 'remaining units', 'stock', 'overhang', 'units left', 'balance units', 'left unsold'],
    'sv:year': ['by year', 'each year', 'per year', 'every year', 'yearly', 'year by year', 'launches', 'supply', 'how many launched', 'how many launches', 'units launched', 'projects launched'],
    'view:summary': ['summary', 'overview', 'whats new', 'what changed'],
    'view:price': ['price', 'prices', 'price band', 'price bands', 'price range', 'by price', 'by price band'],
    'view:launch': ['new launches', 'newly launched', 'latest launches', 'recent launches'],
    'cmp:': ['compare', 'comparison', 'compared with', 'compare with', 'versus', 'vs', 'against', 'side by side', 'difference between'],
    'gby:dev': ['by developer', 'each developer', 'which developer', 'developers compared', 'compare developers', 'top developers', 'best developers', 'best developer', 'which developers', 'all developers', 'between developers'],
    'gby:state': ['by state', 'each state', 'which state', 'compare states', 'states', 'which states', 'all states', 'top states', 'best state'],
  };
  const WORDNUM = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, twelve: 12, fifteen: 15, twenty: 20 };
  let LEX = null;
  function lexicon() {
    if (LEX) return LEX;
    LEX = new Map();
    const put = (ph, kind, v) => { const k = norm(ph); if (!k) return; const e = LEX.get(k); if (!e) LEX.set(k, [{ kind, v }]); else if (!e.some(x => x.kind === kind && x.v === v)) e.push({ kind, v }); };
    const reserved = new Set();
    Object.entries(CMD).forEach(([v, ps]) => ps.forEach(ph => { put(ph, 'cmd', v); reserved.add(norm(ph)); }));
    DEVS.forEach(t => [t.label, t.key].concat(ALIAS[t.key] || []).forEach(ph => { put(ph, 'dev', t.key); reserved.add(norm(ph)); }));
    STATES.forEach(s => { put(s, 'place', 's:' + s); reserved.add(norm(s)); });
    Object.entries(PLACE_ALIAS).forEach(([v, ps]) => ps.forEach(ph => { put(ph, 'place', v); reserved.add(norm(ph)); }));
    GROUPS.filter(g => g.label !== 'Others').forEach(g => { put(g.label, 'place', 'g:' + g.key); reserved.add(norm(g.label)); });
    Object.entries(TYPE_ALIAS).forEach(([v, ps]) => ps.forEach(ph => { put(ph, 'type', v); reserved.add(norm(ph)); }));
    /* Project names, and the shorter ways of saying them. */
    const GENERIC = new Set('residensi residence residences the taman pangsapuri bandar rumah menara project phase ph suites suite condo plaza city park garden gardens hills heights homes eco new'.split(' '));
    const ok = k => k.length > 2 && !reserved.has(k) && !FILLER.has(k) && !GENERIC.has(k) && !/^\d+$/.test(k) && !(k in WORDNUM) && !MONTHS.includes(k);
    const variants = nm => {
      const out = new Set(), raw = [nm, nm.replace(/\(.*?\)|\[.*?\]/g, ' '), nm.split('@')[0], nm.split(/[([]/)[0]];
      (nm.match(/\(([^)]+)\)/g) || []).forEach(x => { raw.push(x); raw.push(x.split('@')[0]); });
      raw.forEach(r => { const k = norm(r); out.add(k); const w = k.split(' '); while (w.length > 1 && GENERIC.has(w[0])) { w.shift(); out.add(w.join(' ')); } });
      return [...out].filter(ok);
    };
    const addAs = (p, key) => [p.name, p.teduhName || ''].forEach(nm => nm && variants(nm).forEach(v => put(v, 'proj', key)));
    ALL.forEach(p => { if (whyOut(p)) return; const key = KEYFOR.get(p.codes[0]); if (key) addAs(p, key); });
    ALL.forEach(p => p.codes.forEach(c => { const key = KEYFOR.get(c); if (key) put(c, 'proj', key); }));
    /* Townships: the words several project names start with. */
    const pre = new Map();
    ONCE.forEach(p => { const w = norm(p.name).split(' '); for (let n = 1; n < Math.min(w.length, 4); n++) { const k = w.slice(0, n).join(' '); if (!pre.has(k)) pre.set(k, new Set()); pre.get(k).add(nameKey(p)); } });
    /* A first word or two only one project uses ("ParkCity", "Causewayz") is that project. */
    pre.forEach((set, k) => { if (set.size === 1 && ok(k) && k.length > 3 && !LEX.has(k)) { const key = [...set][0]; if (BYKEY.has(key)) put(k, 'proj', key); } });
    pre.forEach((set, k) => { if (set.size > 1 && ok(k) && !k.split(' ').every(w => GENERIC.has(w) || FILLER.has(w)) && (k.includes(' ') || k.length > 4) && !GENERIC.has(k.split(' ').pop())) put(k, 'town', k); });
    return LEX;
  }
  function parse(text) {
    const lex = lexicon(), orig = text.trim();
    const t = norm(text.replace(/(\d)\s*[-–—]\s*(\d)/g, '$1 to $2').replace(/%/g, ' percent '));
    const w = t ? t.split(' ') : [], used = new Array(w.length).fill(false);
    const got = { dev: [], place: [], type: [], proj: [], town: [], cmd: new Set(), y0: '', y1: '', per: '', n: 0 }, chips = [];
    const order = [];              // entities in the order typed, for Compare
    let i = 0;
    const join = (a, b) => w.slice(a, b).join(' ');
    const eat = (a, b) => { for (let k = a; k < b; k++) used[k] = true; };
    const isY = x => /^(19|20)\d\d$/.test(x || '');
    const numOf = x => /^\d{1,3}$/.test(x || '') ? +x : WORDNUM[x] || 0;
    while (i < w.length) {
      /* time and counts */
      const rest = join(i, i + 6); let m;
      const take = n => { eat(i, i + n); i += n; };
      if ((m = /^((?:19|20)\d\d) (?:to|until|till|through|and) ((?:19|20)\d\d)\b/.exec(rest))) { [got.y0, got.y1] = [m[1], m[2]].sort(); take(3); continue; }
      if (/^between (19|20)\d\d and (19|20)\d\d\b/.test(rest)) { [got.y0, got.y1] = [w[i + 1], w[i + 3]].sort(); take(4); continue; }
      if (['since', 'from', 'after'].includes(w[i]) && isY(w[i + 1]) && !(w[i + 2] === 'to' && isY(w[i + 3]))) { got.y0 = w[i] === 'after' ? String(+w[i + 1] + 1) : w[i + 1]; take(2); continue; }
      if (['before', 'until', 'till'].includes(w[i]) && isY(w[i + 1])) { got.y1 = w[i] === 'before' ? String(+w[i + 1] - 1) : w[i + 1]; take(2); continue; }
      if ((m = /^(?:last|past|recent|previous)( \w+)? (years?|weeks?|months?|days?)\b/.exec(rest))) {
        const word = (m[1] || '').trim(), n = word ? numOf(word) : 1, u = m[2].replace(/s$/, '');
        if (n && u !== 'day') {
          if (u === 'year') { if (word) { got.y0 = String(THIS_YEAR - n + 1); got.y1 = String(THIS_YEAR); } else got.y0 = got.y1 = String(THIS_YEAR - 1); }
          else if (u === 'week') got.per = 'w' + n;
          else if (!word) got.per = 'm1';
          else got.per = 'w' + Math.round(n * 365.25 / 12 / 7);
          take(word ? 3 : 2); continue;
        }
      }
      /* "sold nothing in 4 weeks", "5 years": the same as "last 4 weeks". */
      if (numOf(w[i]) && /^(years?|weeks?|months?)$/.test(w[i + 1] || '')) {
        const n = numOf(w[i]), u = w[i + 1].replace(/s$/, '');
        if (u === 'year') { got.y0 = String(THIS_YEAR - n + 1); got.y1 = String(THIS_YEAR); } else got.per = 'w' + (u === 'week' ? n : Math.round(n * 365.25 / 12 / 7));
        take(2); continue;
      }
      if (w[i] === 'this' && ['year', 'week', 'month'].includes(w[i + 1])) { if (w[i + 1] === 'year') got.y0 = got.y1 = String(THIS_YEAR); else got.per = w[i + 1] === 'week' ? 'w0' : 'm0'; take(2); continue; }
      if (isY(w[i])) { if (!got.y0) got.y0 = got.y1 = w[i]; else if (w[i] > got.y1) got.y1 = w[i]; else got.y0 = w[i]; take(1); continue; }
      /* longest known phrase */
      let hit = null, len = 0;
      for (let n = Math.min(9, w.length - i); n > 0; n--) { const e = lex.get(join(i, i + n)); if (e) { hit = e; len = n; break; } }
      const num = numOf(w[i]);
      if (num && !(hit && len > 1)) { if (['projects', 'project', 'best', 'top', 'fastest', 'slowest', 'developers', 'worst'].includes(w[i + 1]) || ['top', 'best', 'bottom', 'worst', 'first', 'fastest', 'slowest', 'lowest', 'highest', 'unsold', 'leading'].includes(w[i - 1])) { got.n = num; take(1); continue; } }
      const mon = w[i].length > 2 ? MONTHS.findIndex(x => x === w[i] || (x.slice(0, 3) === w[i]) || (w[i] === 'sept' && x === 'september')) : -1;
      if (mon >= 0 && !(hit && len > 1) && (w[i] !== 'may' || isY(w[i + 1]) || w[i - 1] === 'in')) {
        const y = isY(w[i + 1]) ? +w[i + 1] : (mon + 1 <= +DATA.todayDate.slice(5, 7) ? THIS_YEAR : THIS_YEAR - 1);
        got.per = 'M' + y + '-' + String(mon + 1).padStart(2, '0'); take(isY(w[i + 1]) ? 2 : 1); continue;
      }
      if (hit) {
        const pick = ['cmd', 'dev', 'place', 'type', 'proj', 'town'].map(k => hit.filter(h => h.kind === k)).find(a => a.length);
        const kind = pick[0].kind, ph = join(i, i + len);
        if (kind === 'cmd') pick.forEach(h => got.cmd.add(h.v));
        else if (kind === 'proj' && pick.length === 1) { got.proj.push(pick[0].v); order.push('p:' + pick[0].v); }
        else if (kind === 'proj' || kind === 'town') { got.town.push(ph); order.push('t:' + ph); }
        else { got[kind].push(pick[0].v); if (kind === 'dev') order.push('d:' + pick[0].v); if (kind === 'place') order.push(pick[0].v); }
        eat(i, i + len); i += len; continue;
      }
      if (FILLER.has(w[i]) || (w[i] === 'year' && isY(w[i + 1])) || w[i] === 'years' && isY(w[i + 1])) used[i] = true;
      i++;
    }
    /* What was understood, as chips. */
    [...new Set(got.dev)].forEach(v => chips.push(labelOf(v)));
    [...new Set(got.place)].forEach(v => chips.push(placeName(v)));
    [...new Set(got.type)].forEach(v => chips.push(v));
    [...new Set(got.proj)].forEach(v => chips.push(BYKEY.get(v).name));
    [...new Set(got.town)].forEach(v => chips.push('“' + v + '”'));
    const unknown = w.filter((x, k) => !used[k]);
    const yq = { y0: got.y0, y1: got.y1 };
    if (got.y0 || got.y1) chips.push(yearText(yq));
    if (got.per) chips.push(period({ per: got.per }).label);
    if (got.n) chips.push(got.n + ' rows');

    const base = () => { const q = blank();
      got.dev.forEach(v => q.dev.add(v)); got.place.forEach(v => q.place.add(v));
      q.type = [...new Set(got.type)].length === 1 ? got.type[0] : ''; q.y0 = got.y0; q.y1 = got.y1;
      q.name = [...new Set(got.town.concat(got.proj.map(k => norm(BYKEY.get(k).name))))];
      if (got.n) q.n = got.n; if (got.per) q.per = got.per;
      [...got.cmd].forEach(c => { const [k, v] = c.split(':'); if (k === 'by') q.by = v; if (k === 'low') q.dir = 1; });
      if (q.by === 'soldOutSlow') { q.by = 'soldOut'; q.dir = 1; }
      return q; };
    const projQ = () => { const q = base(); q.a = 'projects'; q.picks = [...new Set(got.proj)].slice(0, 6); q.name = []; return q; };
    const groupQ = ents => { const q = base(); q.a = 'groups'; q.ents = ents; if (ents.length) { q.dev = new Set(); q.place = new Set(); } return q; };
    const mk = (a, x) => Object.assign(base(), { a }, x);
    const cmd = k => [...got.cmd].filter(c => c.startsWith(k + ':')).map(c => c.split(':')[1])[0];
    const ents = [...new Set(order.filter(e => /^[dsag]:/.test(e)))], devsN = new Set(got.dev).size, plN = new Set(got.place).size;
    const isCmp = got.cmd.has('cmp:') || got.cmd.has('gby:dev') || got.cmd.has('gby:state');
    let q = null;
    if (got.cmd.has('gby:dev')) { q = groupQ([]); q.gby = 'dev'; q.dev = new Set(); if (cmd('pm') === 'fast') q.by = 'inP'; if (cmd('sv') === 'unsold') q.by = 'unsold'; }
    else if (got.cmd.has('gby:state')) { q = groupQ([]); q.gby = 'state'; q.place = new Set(); if (cmd('pm') === 'fast') q.by = 'inP'; if (cmd('sv') === 'unsold') q.by = 'unsold'; }
    else if (got.cmd.has('cmp:')) {
      if (new Set(got.proj).size > 1 && !ents.length && !got.town.length) q = projQ();
      else if (!got.proj.length && !got.town.length && ents.length > 1) {
        /* "compare UEM and Ecoworld in Johor": two developers, one place to look in. */
        if (devsN > 1 && plN === 1) { q = groupQ([...new Set(got.dev)].map(v => 'd:' + v)); q.place = new Set(got.place); }
        else if (plN > 1 && devsN === 1) { q = groupQ([...new Set(got.place)]); q.dev = new Set(got.dev); }
        else q = groupQ(ents);
      }
    }
    else if (cmd('pm')) q = mk('pace', { pm: cmd('pm') });
    else if (cmd('sv')) q = mk('supply', { sv: cmd('sv') });
    else if (cmd('view')) q = mk(cmd('view'), {});
    else if ((got.cmd.has('top:') || got.cmd.has('low:')) && got.per) q = mk('pace', { pm: got.cmd.has('low:') ? 'slow' : 'fast' });
    else if (got.cmd.has('top:') || got.cmd.has('low:') || (cmd('by') && !unknown.length)) q = mk('top', {});
    else if (got.per && !got.proj.length) q = mk('pace', { pm: 'fast' });
    if (new Set(got.type).size > 1) q = null;
    const sug = [];
    const add = (label, qq) => { if (sug.length < 4) sug.push({ label, q: qq }); };
    if (new Set(got.proj).size > 1) { add('Compare ' + listOf([...new Set(got.proj)].slice(0, 6).map(k => BYKEY.get(k).name)), projQ()); add('Pace of these projects', mk('pace', { pm: 'fast' })); }
    if (ents.length > 1) add('Compare ' + listOf(ents.map(e => e.startsWith('d:') ? labelOf(e.slice(2)) : placeName(e))), groupQ(ents));
    const b = base(), sc = scopeText(b);
    if (chips.length && new Set(got.type).size < 2) { add('Top 10 by sold %: ' + sc, mk('top', {})); add('Fastest selling: ' + sc, mk('pace', { pm: 'fast' })); add('Launches by year: ' + sc, mk('supply', { sv: 'year' })); add('Most unsold: ' + sc, mk('supply', { sv: 'unsold' })); }
    else if (!chips.length) { add('Summary, all your trackers', blank()); add('Top 10 by sold %, all your trackers', Object.assign(blank(), { a: 'top' })); add('No sales in 4 weeks', Object.assign(blank(), { a: 'pace', pm: 'stalled' })); add('Developers compared', Object.assign(blank(), { a: 'groups' })); }
    return { text: orig, q: unknown.length ? null : q, unknown, chips, sug };
  }

  /* ---------- the address ---------- */
  function write() {
    const u = new URLSearchParams(), d = blank(), put = (k, v, dv) => { if (String(v) !== String(dv)) u.set(k, v); };
    put('a', S.a, ''); put('n', S.n, d.n); put('by', S.by, d.by); put('dir', S.dir, d.dir); put('type', S.type, ''); put('y', S.y0 || S.y1 ? S.y0 + '_' + S.y1 : '', '');
    put('dev', [...S.dev].join(','), ''); put('in', [...S.place].join(','), ''); put('name', S.name.join('~'), '');
    put('per', S.per, d.per); put('pm', S.pm, d.pm); put('gby', S.gby, d.gby); put('ents', S.ents.join(','), ''); put('picks', S.picks.join('~'), ''); put('sv', S.sv, d.sv); put('ly', S.ly, d.ly); put('pr', S.pr, d.pr);
    history.replaceState(null, '', '#analysis?' + u.toString());
  }
  function readHash() {
    S = blank();
    const i = location.hash.indexOf('?'); if (i < 0) return;
    const u = new URLSearchParams(location.hash.slice(i + 1)), g = k => u.get(k) || '';
    const oneOf = (v, list, dv) => list.includes(v) ? v : dv;
    S.a = oneOf(g('a'), Object.keys(ANSWERS), 'summary'); if (/^\d{1,3}$/.test(g('n'))) S.n = +g('n');
    S.by = oneOf(g('by'), ['pct', 'sold', 'perMonth', 'soldOut', 'units', 'unsold', 'inP'], 'pct'); S.dir = g('dir') === '1' ? 1 : -1;
    S.type = oneOf(g('type'), ['Landed', 'High-rise', 'Mixed'], '');
    const y = g('y').split('_'); if (/^\d{4}$/.test(y[0])) S.y0 = y[0]; if (/^\d{4}$/.test(y[1] || '')) S.y1 = y[1];
    const okPlace = v => v.startsWith('s:') ? STATES.includes(v.slice(2)) : codesOf.has(v);
    const okDev = k => DEVS.some(t => t.key === k);
    g('dev').split(',').filter(okDev).forEach(v => S.dev.add(v)); g('in').split(',').filter(okPlace).forEach(v => S.place.add(v));
    S.name = g('name').split('~').map(norm).filter(Boolean); if (/^(w\d+|m\d+|M\d{4}-\d\d|c[\d-]{10}_[\d-]{10})$/.test(g('per'))) S.per = g('per');
    S.pm = oneOf(g('pm'), ['fast', 'slow', 'stalled', 'left'], 'fast'); S.gby = oneOf(g('gby'), ['dev', 'state'], 'dev');
    S.ents = g('ents').split(',').filter(e => e.startsWith('d:') ? okDev(e.slice(2)) : e && okPlace(e)); S.picks = g('picks').split('~').filter(k => BYKEY.has(k)).slice(0, 6);
    S.sv = oneOf(g('sv'), ['year', 'unsold'], 'year'); S.ly = oneOf(g('ly'), ['pct', 'units'], 'pct'); S.pr = oneOf(g('pr'), ['date', 'w4'], 'date'); fixBy();
  }
  const BYS = { top: ['pct', 'sold', 'perMonth', 'soldOut'], groups: ['pct', 'sold', 'units', 'unsold', 'inP'] };
  function fixBy() { if (BYS[S.a] && !BYS[S.a].includes(S.by)) S.by = 'pct'; }

  /* ---------- controls ---------- */
  function select(host, label, opts, val, on) {
    const l = el('label', 'anf'); l.appendChild(el('span', '', label));
    const s = el('select', 'ssel'); opts.forEach(([v, t]) => { const o = el('option', '', t); o.value = v; s.appendChild(o); });
    s.value = String(val); s.onchange = () => on(s.value); l.appendChild(s); host.appendChild(l); return s;
  }
  function adder(host, label, groups, has, on) {
    const l = el('label', 'anf'); l.appendChild(el('span', '', label));
    const s = el('select', 'ssel'); const o0 = el('option', '', 'Any…'); o0.value = ''; s.appendChild(o0);
    groups.forEach(([g, opts]) => { const og = document.createElement('optgroup'); og.label = g; opts.forEach(([v, t]) => { if (has(v)) return; const o = el('option', '', t); o.value = v; og.appendChild(o); }); if (og.children.length) s.appendChild(og); });
    s.onchange = () => { if (s.value) on(s.value); }; l.appendChild(s); host.appendChild(l); return s;
  }
  const chip = (host, text, off) => { const b = el('button', 'chip anchip', text + ' ×'); b.setAttribute('aria-label', 'Remove ' + text); b.onclick = off; host.appendChild(b); };
  const TABS = [['summary', 'Summary'], ['price', 'Price'], ['launch', 'New launches'], ['top', 'Top projects'], ['pace', 'Pace'], ['groups', 'Compare developers / places'], ['projects', 'Compare projects'], ['supply', 'Launches and unsold']];
  const DEV_OPTS = DEVS.map(t => [t.key, t.label]);
  const PLACE_GROUPS = [['States', STATES.map(s => ['s:' + s, s])], ['Your areas', AREAS.map(t => ['a:' + t.key, t.label + ' tracker'])], ['Johor groups', GROUPS.map(g => ['g:' + g.key, g.label])]];
  let boxes = innerWidth >= 640;
  function controls() {
    const tabs = $id('antabs'); tabs.textContent = '';
    TABS.forEach(([k, t]) => { const b = el('button', 'chip', t); b.setAttribute('aria-pressed', String(S.a === k)); b.onclick = () => { S.a = k; fixBy(); show(); }; tabs.appendChild(b); });
    const c = $id('anctl'); c.textContent = '';
    /* Folded on a phone, where the boxes would push the answer off the screen.
       Compare projects opens itself until there is something to compare. */
    const open_ = boxes || (S.a === 'projects' && S.picks.length < 2);
    const fold = el('button', 'chip anfold', open_ ? 'Hide boxes ▴' : 'Change boxes ▾');
    fold.setAttribute('aria-expanded', String(open_));
    fold.onclick = () => { boxes = !open_; controls(); };
    tabs.appendChild(fold);
    if (!open_) return;
    const row = el('div', 'anrow'), chips = el('div', 'chips anchips');
    const set = (k, v) => { S[k] = v; show(); };
    const N = () => select(row, 'Show', [[5, '5'], [10, '10'], [20, '20'], [50, '50'], [0, 'All']].concat([5, 10, 20, 50, 0].includes(S.n) ? [] : [[S.n, String(S.n)]]), S.n, v => set('n', +v));
    const PER = () => {
      const o = [['w0', 'This week so far'], ['w4', 'Last 4 weeks'], ['w8', 'Last 8 weeks'], ['w12', 'Last 12 weeks'], ['m0', 'This month so far'], ['m1', 'Last month']], custom = S.per.startsWith('c');
      if (!custom && !o.some(x => x[0] === S.per)) o.push([S.per, period(S).label]);
      o.push(['c', 'Pick dates…']);
      select(row, 'Period', o, custom ? 'c' : S.per, v => { if (v === 'c') { const p = period(S); S.per = 'c' + p.from + '_' + p.to; } else S.per = v; show(); });
      if (custom) {
        const p = period(S), wk = [...new Set(DATA.weeks.concat(DATA.todayDate, p.from, p.to))].sort().reverse().map(d => [d, fdate(d)]);
        select(row, 'From', wk, p.from, v => { S.per = 'c' + [v, p.to].sort().join('_'); show(); });
        select(row, 'To', wk, p.to, v => { S.per = 'c' + [p.from, v].sort().join('_'); show(); });
      }
    };
    if (S.a === 'top') { N(); select(row, 'Rank by', [['pct', 'Sold %'], ['sold', 'Units sold'], ['perMonth', 'Sold per month since APDL'], ['soldOut', 'Time to sell out']], S.by, v => set('by', v)); select(row, 'Order', S.by === 'soldOut' ? [[-1, 'Fastest first'], [1, 'Slowest first']] : [[-1, 'Highest first'], [1, 'Lowest first']], S.dir, v => set('dir', +v)); }
    if (S.a === 'launch') N();
    if (S.a === 'price' && DATA.bandWeeks.from) select(row, 'Show', [['date', 'Sold to date'], ['w4', 'Sold in the last 4 weeks']], S.pr, v => set('pr', v));
    if (S.a === 'pace') { select(row, 'Show', [['fast', 'Fastest selling'], ['slow', 'Slowest selling'], ['stalled', 'No sales'], ['left', 'Closest to selling out']], S.pm, v => set('pm', v)); PER(); N(); }
    if (S.a === 'supply') { select(row, 'Show', [['year', 'Launches by year'], ['unsold', 'Most unsold units']], S.sv, v => set('sv', v)); if (S.sv === 'unsold') N(); }
    if (S.a === 'groups') {
      adder(row, 'Compare', [['Developers', DEVS.map(t => ['d:' + t.key, t.label])]].concat(PLACE_GROUPS), v => S.ents.includes(v), v => { S.ents.push(v); show(); });
      if (!S.ents.length) select(row, 'or all', [['dev', 'Developers'], ['state', 'States']], S.gby, v => set('gby', v));
      select(row, 'Rank by', [['pct', 'Sold %'], ['sold', 'Units sold'], ['units', 'Units launched'], ['unsold', 'Unsold units'], ['inP', 'Sold in period']], S.by, v => set('by', v)); PER();
      S.ents.forEach(e => chip(chips, e.startsWith('d:') ? labelOf(e.slice(2)) : placeName(e), () => { S.ents = S.ents.filter(x => x !== e); show(); }));
    }
    if (S.a === 'projects') {
      const l = el('label', 'anf anwide'); l.appendChild(el('span', '', 'Add a project (' + S.picks.length + ' of 6)'));
      const q = el('input', 'sgin'); q.type = 'search'; q.setAttribute('list', 'anplist'); q.placeholder = 'Type a project name'; q.autocomplete = 'off'; q.disabled = S.picks.length >= 6;
      const dl = document.createElement('datalist'); dl.id = 'anplist';
      const opts = new Map();
      BYKEY.forEach((g, k) => { if (S.picks.includes(k)) return; const t = g.name + ' · ' + labelOf(g.tracker); opts.set(t, k); const o = document.createElement('option'); o.value = t; dl.appendChild(o); });
      const pickIt = () => { const k = opts.get(q.value); if (k) { S.picks.push(k); show(); const n = document.querySelector('#anctl input[list]'); if (n) n.focus({ preventScroll: true }); } };
      q.oninput = pickIt; l.appendChild(q); row.appendChild(l); row.appendChild(dl); PER();
      select(row, 'Chart', [['pct', 'Sold %'], ['units', 'Units sold in period']], S.ly, v => set('ly', v));
      S.picks.forEach(k => chip(chips, BYKEY.get(k).name, () => { S.picks = S.picks.filter(x => x !== k); slot.delete(k); show(); }));
    }
    if (S.a !== 'projects') {
      const devOn = !(S.a === 'groups' && (S.ents.some(e => e.startsWith('d:')) || (!S.ents.length && S.gby === 'dev')));
      const plOn = !(S.a === 'groups' && (S.ents.some(e => !e.startsWith('d:')) || (!S.ents.length && S.gby === 'state')));
      if (devOn) adder(row, 'Developer', [['Developers', DEV_OPTS]], v => S.dev.has(v), v => { S.dev.add(v); show(); });
      if (plOn) adder(row, 'Place', PLACE_GROUPS, v => S.place.has(v), v => { S.place.add(v); show(); });
      const yearOn = S.a !== 'summary' && S.a !== 'launch';
      if (yearOn) { select(row, 'Launched from', [['', S.a === 'price' ? PRICE_FROM + ' (usual)' : 'Any year']].concat(YEARS.map(y => [y, y])), S.y0, v => { S.y0 = v; if (S.y1 && v > S.y1) S.y1 = v; show(); });
      select(row, 'to', [['', 'Any year']].concat(YEARS.map(y => [y, y])), S.y1, v => { S.y1 = v; if (v && S.y0 > v) S.y0 = v; show(); }); }
      select(row, 'Type', [['', 'Any'], ['Landed', 'Landed'], ['High-rise', 'High-rise'], ['Mixed', 'Mixed']], S.type, v => set('type', v));
      if (devOn) [...S.dev].forEach(v => chip(chips, labelOf(v), () => { S.dev.delete(v); show(); }));
      if (plOn) [...S.place].forEach(v => chip(chips, placeName(v), () => { S.place.delete(v); show(); }));
      S.name.forEach(v => chip(chips, properName(v), () => { S.name = S.name.filter(x => x !== v); show(); }));
    }
    c.appendChild(row); if (chips.children.length) c.appendChild(chips);
  }

  /* ---------- the answer ---------- */
  let last = null;
  const cell = (c, r, i) => c.t === 'name' ? c.f(r, i) : FMT[c.t](c.f(r, i));
  function goTo(g) {
    const p = g.rows[0]; route(p.tracker); FOCUS = pkey(p); pickedKey = pkey(p); render();
    const row = [...document.querySelectorAll('#table tr[data-proj]')].find(x => x.dataset.proj === pkey(p));
    if (row) { row.scrollIntoView({ block: 'center' }); row.classList.add('found'); setTimeout(() => row.classList.remove('found'), 2400); }
  }
  function answer() {
    const out = $id('anout'); out.textContent = '';
    const A = ANSWERS[S.a](S); last = A;
    out.appendChild(el('h3', 'anhead', A.head));
    if (A.points) { const u = el('ul', 'anpts'); A.points.forEach(t => u.appendChild(el('li', '', t))); out.appendChild(u); }
    else if (A.line) out.appendChild(el('p', 'anline', A.line));
    if (!A.rows.length && S.a !== 'projects') out.appendChild(el('p', 'anline', 'No tracked project fits.'));
    out.appendChild(el('p', 'note', A.note));
    if (!A.rows.length) return;
    const bar = el('div', 'anbtns'), btn = (t, f) => { const b = el('button', 'ghost', t); b.onclick = () => f(b); bar.appendChild(b); };
    if (A.line) btn('Copy sentence', b => copy(A.head + '. ' + A.line, b));
    btn('Copy table', b => copy([A.cols.map(c => c.h)].concat(A.rows.map((r, i) => A.cols.map(c => cell(c, r, i)))).map(r => r.join('\t')).join('\n'), b));
    btn('Download Excel', () => download(A));
    out.appendChild(bar);
    const ch = el('div', 'anchart'); out.appendChild(ch); A.chart(ch);
    if (A.noTable) return;             // the tables are in the chart; the rows are for Copy and Excel
    const tb = el('table'), hr = el('tr'), th = el('thead'), bd = el('tbody');
    const leftAl = c => c.t === 'name' || c.t === 'text';
    A.cols.forEach(c => hr.appendChild(el('th', leftAl(c) ? 'l' : '', c.h))); th.appendChild(hr); tb.appendChild(th);
    A.rows.forEach((r, i) => {
      const tr = el('tr');
      A.cols.forEach(c => {
        const td = el('td', leftAl(c) ? 'l' : '');
        if (c.t === 'name') {
          td.classList.add('nm'); const b = el('button', 'anlink', r.name); b.title = 'Open on the ' + labelOf(r.tracker) + ' tracker'; b.onclick = () => goTo(r); td.appendChild(b);
          if (r.all > 1) td.appendChild(el('span', 'sotag', r.phases === r.all ? r.phases + ' phases' : r.phases + ' of ' + r.all + ' phases')).title = r.rows.map(p => p.codeDisp + ' · ' + nf(p.todaySold) + ' of ' + nf(p.units)).join('\n');
          if (r.units && r.sold >= r.units) td.appendChild(el('span', 'sotag', 'Sold out'));
        } else td.textContent = cell(c, r, i);
        tr.appendChild(td);
      });
      bd.appendChild(tr);
    });
    tb.appendChild(bd); const sc = el('div', 'scroll tall antab'); sc.appendChild(tb); out.appendChild(sc);
  }
  function copy(text, b) {
    const was = b.textContent, done = ok => { b.textContent = ok ? 'Copied' : 'Could not copy'; setTimeout(() => { b.textContent = was; }, 1600); };
    const old = () => { const t = el('textarea'); t.value = text; t.style.position = 'fixed'; t.style.opacity = '0'; document.body.appendChild(t); t.select(); let ok = false; try { ok = document.execCommand('copy'); } catch (e) {} t.remove(); done(ok); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(() => done(true), old); else old();
  }

  /* ---------- a small .xlsx, written by hand ----------
     Five XML files in an uncompressed zip: enough for one sheet, no library. */
  const CRC = (() => { const t = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  const crc = u => { let c = 0xFFFFFFFF; for (let i = 0; i < u.length; i++) c = CRC[(c ^ u[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  function zip(files) {
    const enc = new TextEncoder(), parts = [], dir = []; let off = 0;
    const le = (n, b) => { const a = []; for (let i = 0; i < b; i++) a.push((n >>> (8 * i)) & 255); return a; };
    files.forEach(([name, text]) => {
      const nm = enc.encode(name), data = enc.encode(text), head = [...le(20, 2), ...le(0x0800, 2), ...le(0, 2), ...le(0, 2), ...le(0x21, 2), ...le(crc(data), 4), ...le(data.length, 4), ...le(data.length, 4), ...le(nm.length, 2), ...le(0, 2)];
      const loc = new Uint8Array([...le(0x04034b50, 4), ...head]); parts.push(loc, nm, data);
      dir.push(new Uint8Array([...le(0x02014b50, 4), ...le(20, 2), ...head, ...le(0, 2), ...le(0, 2), ...le(0, 2), ...le(0, 4), ...le(off, 4)]), nm);
      off += loc.length + nm.length + data.length;
    });
    const dl = dir.reduce((a, x) => a + x.length, 0);
    return new Blob([...parts, ...dir, new Uint8Array([...le(0x06054b50, 4), ...le(0, 4), ...le(files.length, 2), ...le(files.length, 2), ...le(dl, 4), ...le(off, 4), ...le(0, 2)])], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }
  function xlsx(A) {
    const X = s => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    const ref = (c, r) => { let s = ''; for (let n = c + 1; n; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s + r; };
    const str = (c, r, v, st) => `<c r="${ref(c, r)}" t="inlineStr"${st ? ` s="${st}"` : ''}><is><t xml:space="preserve">${X(v)}</t></is></c>`;
    const n = (c, r, v, st) => `<c r="${ref(c, r)}" s="${st}"><v>${v}</v></c>`;
    /* s: 1 bold, 2 whole number, 3 percent, 4 one decimal, 5 date */
    const serial = iso => Math.round(Date.parse(iso + 'T00:00:00Z') / 864e5) + 25569;
    const rows = [`<row r="1">${str(0, 1, A.head, 1)}</row>`, `<row r="2">${str(0, 2, A.line || '')}</row>`, `<row r="3">${str(0, 3, A.note)}</row>`];
    rows.push(`<row r="5">${A.cols.map((c, i) => str(i, 5, c.h, 1)).join('')}</row>`);
    A.rows.forEach((r, k) => {
      const R = 6 + k;
      rows.push(`<row r="${R}">${A.cols.map((c, i) => { const v = c.f(r, k);
        if (nil(v) || v === '') return '';
        return c.t === 'int' || c.t === 'plus' ? n(i, R, v, 2) : c.t === 'pct' ? n(i, R, v, 3) : c.t === 'dec' ? n(i, R, v, 4) : c.t === 'date' ? n(i, R, serial(v), 5) : str(i, R, v); }).join('')}</row>`);
    });
    const wide_ = A.cols.map((c, i) => `<col min="${i + 1}" max="${i + 1}" width="${c.t === 'name' ? 42 : c.t === 'text' ? 28 : 14}" customWidth="1"/>`).join('');
    const ns = 'http://schemas.openxmlformats.org/', hd = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
    return zip([
      ['[Content_Types].xml', `${hd}<Types xmlns="${ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`],
      ['_rels/.rels', `${hd}<Relationships xmlns="${ns}package/2006/relationships"><Relationship Id="rId1" Type="${ns}officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
      ['xl/workbook.xml', `${hd}<workbook xmlns="${ns}spreadsheetml/2006/main" xmlns:r="${ns}officeDocument/2006/relationships"><sheets><sheet name="Analysis" sheetId="1" r:id="rId1"/></sheets></workbook>`],
      ['xl/_rels/workbook.xml.rels', `${hd}<Relationships xmlns="${ns}package/2006/relationships"><Relationship Id="rId1" Type="${ns}officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="${ns}officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
      ['xl/styles.xml', `${hd}<styleSheet xmlns="${ns}spreadsheetml/2006/main"><numFmts count="3"><numFmt numFmtId="166" formatCode="#,##0.0"/><numFmt numFmtId="164" formatCode="0.0%"/><numFmt numFmtId="165" formatCode="dd mmm yyyy"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`],
      ['xl/worksheets/sheet1.xml', `${hd}<worksheet xmlns="${ns}spreadsheetml/2006/main"><cols>${wide_}</cols><sheetData>${rows.join('')}</sheetData></worksheet>`],
    ]);
  }
  function download(A) {
    const a = el('a'); a.href = URL.createObjectURL(xlsx(A));
    a.download = 'TEDUH ' + A.head.replace(/[^\w %&,–-]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80) + ' ' + DATA.todayDate + '.xlsx';
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  /* ---------- asking ---------- */
  function readBack(r) {
    const box = $id('anread'); box.textContent = ''; box.hidden = !r;
    if (!r) return;
    if (r.q) { box.className = 'anread ok'; box.appendChild(el('span', '', 'Read as: ')); box.appendChild(el('b', '', ANSWERS[r.q.a](r.q).head)); return; }
    box.className = 'anread';
    const line = (t, list) => { const p = el('p'); p.appendChild(el('b', '', t + ' ')); p.appendChild(document.createTextNode(list)); box.appendChild(p); };
    if (r.chips.length) line('Understood:', r.chips.join(' · '));
    if (r.unknown.length) line('Not understood:', '“' + [...new Set(r.unknown)].join('”, “') + '”');
    else line('', 'I can’t tell which analysis you want.');
    if (r.sug.length) {
      box.appendChild(el('p', '', 'Did you mean:'));
      const c = el('div', 'chips'); r.sug.forEach(s => { const b = el('button', 'chip', s.label); b.onclick = () => { S = s.q; fixBy(); readBack(null); show(); }; c.appendChild(b); }); box.appendChild(c);
    }
  }
  function ask(text) {
    if (!text.trim()) return;
    const r = parse(text);
    if (r.q) { S = r.q; fixBy(); }
    readBack(r);
    $id('anex').hidden = true;
    /* Not understood: the last answer goes too, so it cannot pass for this one's. */
    if (r.q) show(true); else { controls(); $id('anout').textContent = ''; secnav(); }
  }
  const EXAMPLES = ['Summary Johor', 'New launches in KL', 'Price in Selangor', 'Top 10 UEM last five years', 'Top 10 KL 2026', 'Fastest selling in Johor last 4 weeks', 'Fastest to sell out', 'Ecoworld no sales', 'Compare UEM vs Ecoworld vs SP Setia 2022-2026', 'Launches in KL by year'];
  function examples() {
    const c = $id('anex'); if (c.children.length) return;
    EXAMPLES.forEach(t => { const b = el('button', 'chip', t); b.onclick = () => { $id('anq').value = t; ask(t); }; c.appendChild(b); });
  }
  /* Once a box is changed, "Read as" no longer describes what is on screen. */
  function show(asked) { if (asked !== true) readBack(null); write(); controls(); answer(); secnav(); }
  function open() { examples(); controls(); answer(); }
  const submit = input => e => { e.preventDefault(); ask(input.value); };
  $id('anform').onsubmit = submit($id('anq'));
  $id('homeask').onsubmit = e => {
    e.preventDefault(); const t = $id('homeq').value; if (!t.trim()) return;
    route('analysis'); S = blank(); $id('anq').value = t; $id('homeq').value = ''; render(); scrollTo(0, 0); ask(t);
  };
  /* For the trackers: a project's name, or the "Analyse this tracker" button. */
  const keyOf = p => (p.codes || []).map(c => KEYFOR.get(c)).find(Boolean);
  const forProject = p => { const k = keyOf(p); return k ? Object.assign(blank(), { a: 'projects', picks: [k] }) : null; };
  const forTracker = k => { const q = blank(); if (DEVS.some(t => t.key === k)) q.dev.add(k); else if (codesOf.has('a:' + k)) q.place.add('a:' + k); return q; };
  const go = q => { S = q; fixBy(); readBack(null); $id('anex').hidden = true; write(); };
  /* Anything changed from the first view: a box, a typed question, a read-back. */
  const dirty = () => { const i = location.hash.indexOf('?'); return (i >= 0 && location.hash.slice(i + 1) !== '') || !$id('anread').hidden || !!$id('anq').value.trim(); };
  return { open, home, GLITCH, DOWN, readHash, forProject, forTracker, go, dirty, resize: () => { if (last) answer(); }, reset: () => { S = blank(); grpAll = false; readBack(null); $id('anq').value = ''; $id('anex').hidden = false; boxes = innerWidth >= 640; }, parse, ANSWERS, blank, xlsx, get S() { return S; }, set S(v) { S = v; }, show };
})();
