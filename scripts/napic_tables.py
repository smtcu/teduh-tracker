"""NAPIC's quarterly tables: unsold homes, launches and how fast they sell, the
homes pipeline, and the full count of recorded home sales.

Agreed with her 21 Dec 2026 (draft drafts/market-supply-draft.html):
- The Market page gets three tabs, Prices | Supply | Buyers, under its one
  area picker. These tables feed Supply and the full sale counts on Prices.
- Johor, Kuala Lumpur and Selangor, from Q1 2020 ("just cover the data from
  2020"). Malaysia's own totals are kept where the same file has them, for
  comparison.
- Serviced apartments and SOHOs are counted with homes on the Supply tab
  (NAPIC files them under commercial property), switchable.

This is separate from scripts/napic.py, which reads NAPIC's Tableau open-data
file (sale by sale, for prices). These are NAPIC's published Excel tables,
free downloads from napic.jpph.gov.my, one set per quarter:

  status    Jadual Status Pasaran Harta Tanah: unsold completed / being built /
            not started, by district and type (Tables 3, 5, 7 for homes;
            9, 11, 13 for SOHOs and serviced apartments)
  launch    Jadual Unit Kediaman Baharu Dilancarkan dan Prestasi Jualan:
            units launched per quarter by district, type and price, and how
            many sold within 3 / 6 / 9 / 12 months
  launch_sa the same for serviced apartments (published from Q3 2026 only)
  stock     Jadual Stok Harta Kediaman: existing homes, completions, starts,
            being built, approved; completions, starts and new approvals are
            January to date
  tx        Jadual Transaksi Harta Tanah <state>: home sales by district and
            type. Twice a year; the Q1 file holds Q1 and Q4 of the year
            before and Q1, the Q3 file Q3 of the year before and Q2 and Q3,
            so every quarter is covered.
  hpi       Jadual Penerbitan MHPI: the house price index (2010 = 100) and
            average price by state, every quarter since 2019 -- only the
            newest file is read. NAPIC publishes no Putrajaya index.

The daily step (watch-launches.yml) runs `check`, and `update` only when NAPIC
lists a file not read yet: it lists the last two years, downloads only the
new files and reads them on top of data/napic_quarterly.json, which gives the
same result as reading everything again. A file for a quarter older than one
already read (a re-issued table) makes it read every file again.

File names change every quarter, so the list always comes from NAPIC's own
archive search (the page's onFilterArchives form), never from a guessed name.
Where the archive lists a quarter twice, the file in that quarter's own folder
wins, then NAPIC's amended issue ("Pindaan"): its "2022 Q1 Johor" entry also
links the 2021 Q1 file.

Every file is checked against NAPIC's own totals before its figures are used:
types add up to the Total column, districts add up to the state's row, price
bands add up to the TOTAL band, and the like -- and the file must hold the
quarter it is listed under. A state's figures from a file that does not tie
are left out, and named in data/napic_quarterly.json "checks" and in the log.
Nothing is estimated or filled in. The first full read (21 Dec 2026: 124
files, 2020 Q1 to 2026 Q3) left out 13; every one is a sum in NAPIC's own
table that does not add up, most of them Malaysia's row.

NAPIC revises: a quarter's launches and sales are re-published in later files
(Klang's Q3 2020 launches read 81, then 71, then 101), so the newest file's
reading is kept. Launches use two layouts: 9 months (to 2024 Q3) and 12
months (from 2024 Q4), whose closing "LAUNCHED IN" label is sometimes a year
stale, so the rows' own quarter is used. Unsold completed homes were
"overhang" in NAPIC's English titles until 2025 Q1; the Malay title (SIAP
DIBINA TIDAK TERJUAL) did not change then, and the figures show no break.

  python scripts/napic_tables.py check     exit 0 if NAPIC lists a file not read yet, 1 if not
  python scripts/napic_tables.py update    read the new files on top of data/napic_quarterly.json
  python scripts/napic_tables.py list [--from 2020]          the files NAPIC lists
  python scripts/napic_tables.py fetch DIR [--from 2020]     download them all into DIR
  python scripts/napic_tables.py build --cache DIR [--out F] read them all, write data/napic_quarterly.json
"""
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UA = "Mozilla/5.0 (compatible; teduh-tracker)"
BASE = "https://napic.jpph.gov.my/ms/archives/"
PAUSE = 2.0                       # seconds between requests to NAPIC
STATES = ["Kuala Lumpur", "Selangor", "Johor"]

# archive category -> kinds of file wanted from it
CATEGORIES = {
    "laporan-status-harta-tanah": ("status", "launch", "launch_sa"),
    "inventori-harta-tanah": ("stock",),
    "jadual-data-transaksi-harta-tanah": ("tx",),
    "indeks-harga-rumah-malaysia": ("hpi",),
}


def kind_of(name):
    """What a listed document is, from its title; None for ones not wanted."""
    n = name.lower()
    if "pangsapuri khidmat" in n and "dilancarkan" in n:
        return "launch_sa"
    if "dilancarkan" in n and "prestasi jualan" in n and not re.search(r"siap dibina|dalam pembinaan|belum dibina", n):
        return "launch"
    if "jadual status pasaran" in n:
        return "status"
    if "jadual stok harta kediaman" in n:
        return "stock"
    if "transaksi harta tanah" in n:
        return "tx"
    if "jadual penerbitan mhpi" in n:
        return "hpi"
    return None


def state_of(name):
    n = name.lower()
    if "johor" in n:
        return "Johor"
    if "selangor" in n:
        return "Selangor"
    if "kuala lumpur" in n or "wpkl" in n:
        return "Kuala Lumpur"
    return None


def quarter_of(row):
    """'2026 Q3' from an archive row: its year and volume (S1..S4, sometimes Q4 or s3)."""
    m = re.match(r"[SQsq]([1-4])$", (row.get("q") or "").strip())
    if not m:
        m = re.search(r"\b[SQ]([1-4])\s*(\d{4})\b", row["name"])
        return f"{m.group(2)} Q{m.group(1)}" if m else None
    return f"{row['year']} Q{m.group(1)}"


class Napic:
    """One browsing session with NAPIC: the archive search and the downloads."""

    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.last = 0.0

    def _open(self, req, timeout=120):
        wait = self.last + PAUSE - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            return self.op.open(req, timeout=timeout).read()
        finally:
            self.last = time.time()

    def archive(self, slug, year):
        """Every document one archive category lists for one year (all pages)."""
        url = BASE + slug
        page = self._open(urllib.request.Request(url, headers={"User-Agent": UA}), 60).decode("utf-8", "replace")
        sk = re.search(r'name="_session_key" type="hidden" value="([^"]+)"', page).group(1)
        tok = re.search(r'name="_token" type="hidden" value="([^"]+)"', page).group(1)
        out, pages, p = [], 1, 1
        while p <= pages:
            body = urllib.parse.urlencode({"_session_key": sk, "_token": tok, "Filter[keyword]": "",
                                           "Filter[year]": str(year), "Filter[volume]": "",
                                           "Filter[negeri]": "", "Filter[page]": str(p)}).encode()
            req = urllib.request.Request(url, data=body, headers={
                "User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "X-CSRF-TOKEN": tok,
                "X-OCTOBER-REQUEST-HANDLER": "onFilterArchives",
                "X-OCTOBER-REQUEST-PARTIALS": "archives/table&archives/paginate",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
            j = json.loads(self._open(req, 60))
            for tr in re.findall(r"<tr.*?</tr>", j.get("archives/table", ""), re.S):
                tds = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<td.*?</td>", tr, re.S)]
                a = re.search(r'href="([^"]+)"', tr)
                if len(tds) > 3 and a:
                    out.append({"name": tds[1], "year": tds[2], "q": tds[3], "url": html.unescape(a.group(1))})
            pages = max(pages, len(re.findall(r'<option value="\d+"', j.get("archives/paginate", ""))) or 1)
            p += 1
        return out

    def download(self, url):
        safe = urllib.parse.quote(url, safe=":/?&=%")
        return self._open(urllib.request.Request(safe, headers={"User-Agent": UA}), 300)


def listing(nap, first_year, last_year):
    """The wanted files, one per (kind, quarter, state): newest-listed wins on duplicates."""
    files = {}
    for slug, kinds in CATEGORIES.items():
        for y in range(last_year, first_year - 1, -1):
            for row in nap.archive(slug, y):
                k = kind_of(row["name"])
                if k not in kinds:
                    continue
                q = quarter_of(row)
                st = state_of(row["name"]) if k == "tx" else None
                if q is None or (k == "tx" and st not in STATES) or not re.search(r"\.xlsx?$", row["url"], re.I):
                    continue
                key = (k, q, st)
                files.setdefault(key, []).append(dict(row, kind=k, quarter=q, state=st))
    out = []
    for key in sorted(files, key=lambda k: (k[1], k[0], k[2] or "")):
        # The archive sometimes lists a quarter twice, once linking last year's file
        # (2022 Q1 Johor -> ".../2021 S1/5.JOHORQ12021.xls"); prefer the file kept in
        # its own quarter's folder. build() still checks the file holds its quarter.
        y, n = key[1][:4], key[1][-1]
        c = sorted(files[key], key=lambda f: (f"/{y} S{n}/" not in f["url"] and f"/{y} Q{n}/" not in f["url"],
                                              "pindaan" not in f["url"].lower(),     # NAPIC's amended issue
                                              y not in f["url"]))
        out.append(dict(c[0], others=[f["url"] for f in c[1:] if f["url"] != c[0]["url"]]))
    # The price index file carries every quarter since 2019: only the newest is read.
    hpi = [f for f in out if f["kind"] == "hpi"]
    return [f for f in out if f["kind"] != "hpi"] + hpi[-1:]


def cache_name(f):
    ext = f["url"].rsplit(".", 1)[-1].lower()
    return f"{f['quarter'].replace(' ', '')}-{f['kind']}{'-' + f['state'].replace(' ', '') if f['state'] else ''}.{ext}"


# ------------------------------------------------------------- reading ----
# Areas as the Market page names them. KL is by mukim, the rest by district
# (NAPIC's quarterly tables go no finer; Johor Bahru's mukims are not split).
AREAS = {
    "Kuala Lumpur": ["Ampang", "Batu", "Cheras", "KL City Centre", "Kuala Lumpur", "Petaling", "Setapak", "Ulu Kelang"],
    "Selangor": ["Gombak", "Hulu Langat", "Hulu Selangor", "Klang", "Kuala Langat", "Kuala Selangor", "Petaling",
                 "Sabak Bernam", "Sepang"],
    "Johor": ["Batu Pahat", "Johor Bahru", "Kluang", "Kota Tinggi", "Kulai", "Mersing", "Muar", "Pontian",
              "Segamat", "Tangkak"],
}
RENAME = {   # NAPIC's spellings, old and new -> the Market page's (matched without case or spaces)
    "Seksyen 1-100": "KL City Centre", "Bandar Kuala Lumpur": "KL City Centre",
    "Kuala Lumpur Town Centre": "KL City Centre", "Hulu Kelang": "Ulu Kelang", "Hulu Klang": "Ulu Kelang",
    "Kulaijaya": "Kulai", "Ledang": "Tangkak", "Ulu Langat": "Hulu Langat", "Ulu Selangor": "Hulu Selangor",
}


def _squash(n):
    return re.sub(r"[^a-z0-9]", "", n.lower())


_NAMES = {_squash(a): a for st in AREAS.values() for a in st}
_NAMES.update({_squash(k): v for k, v in RENAME.items()})
IGNORE_AREAS = {"Bandar Petaling Jaya"}     # an empty row in NAPIC's KL tables since 2026


def state_name(text):
    """'Johor' for JOHOR, W.P. KUALA LUMPUR, WILAYAH PERSEKUTUAN KUALA LUMPUR Q3 2026 ...; 'Malaysia'; None for others."""
    t = re.sub(r"\s+Q[1-4]\s+\d{4}\s*P?$", "", str(text).strip()).upper()
    t = re.sub(r"[^A-Z ]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if t == "MALAYSIA":
        return "Malaysia"
    for st in STATES:
        if t.endswith(st.upper()):
            return st
    return None


def is_state_row(text):
    """A state heading (all capitals in every table) as opposed to a district."""
    t = re.sub(r"\s+Q[1-4]\s+\d{4}\s*P?$", "", str(text).strip())
    return bool(t) and t == t.upper() and re.search(r"[A-Z]{3}", t) is not None


def area_name(text):
    n = re.sub(r"\s*-\s*", "-", re.sub(r"^Mukim\s+", "", str(text).strip(), flags=re.I))
    n = re.sub(r"\s+", " ", n)
    return _NAMES.get(_squash(n), n)


def num(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return v
    t = str(v).strip().replace(",", "").rstrip("*").strip()     # "357*": a footnote mark
    try:
        return float(t)
    except ValueError:
        return 0           # ND, -, blank


def text(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""


def high_rise(type_name):
    t = type_name.lower()
    return any(w in t for w in ("flat", "condominium", "apartment"))


def band(label):
    """NAPIC's price-range wording, any year -> 'Under 100k', '100k–200k' ... 'Over 1m'."""
    t = label.lower().replace(",", "").replace(" ", "")
    if "less" in t or "below" in t:
        return "Under 100k"
    if "above" in t or "morethan" in t:
        return "Over 1m"
    m = re.findall(r"\d+", t)
    if len(m) >= 2:
        lo, hi = int(m[0]) // 1000, int(m[1]) // 1000
        return f"{lo}k–{'1m' if hi >= 1000 else str(hi) + 'k'}"
    return None


BANDS = ["Under 100k", "100k–200k", "200k–300k", "300k–400k", "400k–500k", "500k–600k", "600k–700k",
         "700k–800k", "800k–900k", "900k–1m", "Over 1m"]


def read_book(path):
    """{sheet name: [row lists]} for .xls (xlrd) and .xlsx (openpyxl)."""
    if path.lower().endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = {n: [list(r) for r in wb[n].iter_rows(values_only=True)] for n in wb.sheetnames}
        wb.close()
        return out
    import xlrd
    b = xlrd.open_workbook(path, on_demand=True)
    out = {}
    for n in b.sheet_names():
        sh = b.sheet_by_name(n)
        out[n] = [sh.row_values(i) for i in range(sh.nrows)]
    b.release_resources()
    return out


def sheet(book, *names):
    for n in book:
        if n.strip().upper() in names:
            return book[n]
    return None


class Checks:
    """Ties checked in one file, by state. A state with any failure is left out of that file."""

    def __init__(self, label):
        self.label, self.failed, self.count = label, {}, 0

    def tie(self, state, what, got, want):
        self.count += 1
        if round(got) != round(want):
            self.failed.setdefault(state, []).append(f"{what}: {round(got)} against NAPIC's {round(want)}")

    def fail(self, state, what):
        self.count += 1
        self.failed.setdefault(state, []).append(what)


def key(st, a):
    return f"{st}|{a}"


def known(st, a, chk):
    if st == "Malaysia" or a == "*":
        return True
    if a in IGNORE_AREAS:
        return False
    if a not in AREAS[st]:
        chk.fail(st, f"area name not recognised: {a!r}")
        return False
    return True


# ---- status: unsold completed (3/9), being built (5/11), not started (7/13)
def parse_status(book, chk):
    out = {}
    for stage, rt, ct in (("c", "TABLE 3", "TABLE 9"), ("u", "TABLE 5", "TABLE 11"), ("n", "TABLE 7", "TABLE 13")):
        for t, part in ((rt, "res"), (ct, "com")):
            rows = sheet(book, t)
            if rows is None:
                chk.fail("all", f"{t} missing")
                continue
            hi = next(i for i, r in enumerate(rows) if text(r[0]).lower().startswith("state"))
            hdr = [text(c) for c in rows[hi]]
            if part == "res":
                tot = next(j for j, h in enumerate(hdr) if h.lower() == "total")
                cols = [(j, high_rise(h)) for j, h in enumerate(hdr[:tot]) if j > 0 and h]
            else:
                soho = next(j for j, h in enumerate(hdr) if h.upper() == "SOHO")
                sa = next(j for j, h in enumerate(hdr) if h.lower().startswith("serviced"))
            st, sums = None, {}
            for r in rows[hi + 1:]:
                name = text(r[0])
                if not name or name.lower().startswith(("table", "nota", "note", "sumber", "source")):
                    continue
                if is_state_row(name):
                    st = state_name(name)
                    a = "*"
                    if st is None:
                        continue
                elif st in (None, "Malaysia"):
                    continue
                else:
                    a = area_name(name)
                    if not known(st, a, chk):
                        continue
                node = out.setdefault(key(st, a), {}).setdefault(stage, [0, 0, 0, 0])
                if part == "res":
                    land = sum(num(r[j]) for j, h in cols if not h)
                    high = sum(num(r[j]) for j, h in cols if h)
                    chk.tie(st, f"{t} {a}: types against Total", land + high, num(r[tot]))
                    node[0], node[1] = int(land), int(high)
                    vals = (land, high)
                else:
                    node[2], node[3] = int(num(r[sa])), int(num(r[soho]))
                    vals = (num(r[sa]), num(r[soho]))
                if a != "*" and st != "Malaysia":
                    s0 = sums.setdefault(st, [0, 0])
                    s0[0] += vals[0]
                    s0[1] += vals[1]
            for s2, (x, y) in sums.items():
                node = out.get(key(s2, "*"), {}).get(stage)
                if node is None:
                    chk.fail(s2, f"{t}: no state row")
                    continue
                a0, a1 = (0, 1) if part == "res" else (2, 3)
                chk.tie(s2, f"{t}: districts against the state row", x + y, node[a0] + node[a1])
    return out


# ---- launches, both layouts
def _cohort(label):
    m = re.search(r"Q([1-4])\s*(\d{4})", label.upper())
    return f"{m.group(2)} Q{m.group(1)}" if m else None


def age_of(cohort, file_q):
    (y1, q1), (y2, q2) = [(int(x[:4]), int(x[-1])) for x in (cohort, file_q)]
    return (y2 - y1) * 4 + (q2 - q1)


def parse_launch(book, file_q, chk, sa=False):
    """{key: {cohort: {'landed'|'high'|'sa': [launched, sold 3m, 6m ...], 'pb': {band: [...]}}}}"""
    out = {}
    for sh_name in ["MALAYSIA"] + [s.upper() for s in STATES]:
        rows = sheet(book, sh_name, "W.P. " + sh_name, "WP " + sh_name)
        if rows is None:
            chk.fail("all", f"sheet {sh_name} missing")
            continue
        st_sheet = "Malaysia" if sh_name == "MALAYSIA" else state_name(sh_name)
        hi = next(i for i, r in enumerate(rows) if text(r[0]).lower().startswith(("state", "district")))
        new = "price" in text(rows[hi][2]).lower()          # today's: District | Year & Quarter | Price Range
        (_parse_launch_new if new else _parse_launch_old)(rows, hi, st_sheet, file_q, chk, out, sa)
    return out


def _blocks(hdr, start):
    blocks, cur = [], None
    for j in range(start, len(hdr)):
        h = text(hdr[j])
        if h:
            cur = [h, j]
            blocks.append(cur)
    return blocks


def _add(out, k, cohort, kind, b, vals, n):
    node = out.setdefault(k, {}).setdefault(cohort, {})
    if kind is not None:
        v = node.setdefault(kind, [0] * n)
        for i in range(n):
            v[i] += vals[i]
    else:
        v = node.setdefault("pb", {}).setdefault(b, [0] * n)
        for i in range(n):
            v[i] += vals[i]


def _finish_launch(out, st_sheet, file_q, chk, subtot, label):
    """Districts add up to the state; bands add up to types; cut to the ages reached."""
    if st_sheet != "Malaysia":
        dist = {}
        for k, coh in out.items():
            st, a = k.split("|")
            if st != st_sheet or a == "*":
                continue
            for c, node in coh.items():
                for kind, v in node.items():
                    if kind == "pb":
                        continue
                    d = dist.setdefault(c, {}).setdefault(kind, [0] * len(v))
                    for i, x in enumerate(v):
                        d[i] += x
        st_node = out.setdefault(key(st_sheet, "*"), {})
        for c, kinds in dist.items():
            for kind, v in kinds.items():
                have = st_node.get(c, {}).get(kind)
                if have is None:
                    st_node.setdefault(c, {})[kind] = list(v)       # today's layout: the state is the districts' sum
                else:
                    chk.tie(st_sheet, f"launches {c} {kind}: districts against the state", v[0], have[0])
    for (k, c), (l0, s0) in subtot.items():
        node = out.get(k, {}).get(c, {})
        got = [sum(v[i] for kk, v in node.items() if kk != "pb") for i in (0, 1)] if node else [0, 0]
        chk.tie(k.split("|")[0], f"launches {c} {k.split('|')[1]}: types against NAPIC's {label}", got[0], l0)
        chk.tie(k.split("|")[0], f"launches {c} {k.split('|')[1]}: sold in 3 months against NAPIC's {label}", got[1], s0)
    for k, coh in out.items():
        if k.split("|")[0] != st_sheet:
            continue
        for c, node in coh.items():
            n = 2 + age_of(c, file_q)          # launched + every age reached
            pb = node.get("pb", {})
            tl = [sum(v[i] for v in pb.values()) for i in range(2)]
            ty = [sum(v[i] for kk, v in node.items() if kk != "pb") for i in range(2)]
            if pb and tl != ty:
                chk.tie(st_sheet, f"launches {c} {k}: price bands against types", tl[0] + tl[1], ty[0] + ty[1])
            for kk in list(node):
                if kk == "pb":
                    node[kk] = {b: [int(x) for x in v[:n]] for b, v in node[kk].items()}
                else:
                    node[kk] = [int(x) for x in node[kk][:n]]


def _parse_launch_new(rows, hi, st_sheet, file_q, chk, out, sa):
    """12-month layout: District | Year & Quarter | Price Range, then 9 columns per type:
    launched, sold in 3 months, %, 6 months, %, 9 months, %, 12 months, %."""
    blocks = _blocks(rows[hi], 3)
    subtot, area, cohort = {}, None, None
    for r in rows[hi + 2:]:
        c0, c1, c2 = text(r[0]), text(r[1]), text(r[2]) if len(r) > 2 else ""
        if c0:
            if is_state_row(c0) or c1.upper().startswith("TOTAL"):
                area = None
                continue
            area = "*" if st_sheet == "Malaysia" else area_name(c0)
            cohort = None
        if area is None:
            continue
        if re.match(r"Q[1-4] \d{4}", c1):
            cohort = _cohort(c1)
        elif c1.upper().startswith("LAUNCHED IN"):
            # Closes the block above it. Its own label is sometimes a year stale
            # ("LAUNCHED IN Q1 2024" under Q1 2025 rows), so the rows' quarter is used.
            gt = next(b for b in blocks if "total" in b[0].lower())
            if area == "*" or area not in IGNORE_AREAS:
                subtot[(key(st_sheet, area), cohort or _cohort(c1))] = (num(r[gt[1]]), num(r[gt[1] + 1]))
            cohort = None
            continue
        elif c1.upper().startswith("TOTAL"):
            cohort = None
            continue
        if not cohort or not c2 or c2.lower() == "total":
            continue
        if area != "*" and not known(st_sheet, area, chk):
            continue
        k = key(st_sheet, area)
        b = band(c2)
        if b is None:
            chk.fail(st_sheet, f"price range not recognised: {c2!r}")
            continue
        for name, j in blocks:
            vals = [num(r[j + o]) if j + o < len(r) else 0 for o in (0, 1, 3, 5, 7)]
            if "total" in name.lower():
                _add(out, k, cohort, None, b, vals, 5)
            else:
                _add(out, k, cohort, "sa" if sa else ("high" if high_rise(name) else "landed"), None, vals, 5)
    _finish_launch(out, st_sheet, file_q, chk, subtot, "LAUNCHED IN row")


def _parse_launch_old(rows, hi, st_sheet, file_q, chk, out, sa):
    """9-month layout (2020 to ...): sections per state / district and launch quarter,
    a price range, then rows 'Qn YYYY' (units launched) and 'Within N Months' (sold);
    2 columns per type: units, %."""
    blocks = _blocks(rows[hi], 4)
    subtot, area, cohort, b = {}, None, None, None
    tot_rows = {}
    for r in rows[hi + 2:]:
        c0, c1, c2 = text(r[0]), text(r[1]), text(r[2])
        if c0:
            up = c0.upper()
            if up.startswith("LAUNCHED IN"):
                cohort = _cohort(c0)
                continue
            if up.startswith("LAUNCHED WITHIN"):
                cohort = None
                continue
            if is_state_row(c0):
                s2 = state_name(c0)
                area = "*" if s2 == st_sheet else None
            else:
                area = area_name(c0)
                if area in IGNORE_AREAS or not known(st_sheet, area, chk):
                    area = None
            cohort = None
            continue
        if area is None or cohort is None:
            continue
        if c1:
            b = "TOTAL" if c1.upper() == "TOTAL" else band(c1)
            if b is None:
                chk.fail(st_sheet, f"price range not recognised: {c1!r}")
        if not c2 or b is None:
            continue
        if re.match(r"Q[1-4] \d{4}", c2):
            idx = 0
        else:
            m = re.match(r"Within (\d+) Months", c2, re.I)
            if not m:
                continue
            idx = int(m.group(1)) // 3
        k = key(st_sheet, area)
        for name, j in blocks:
            v = num(r[j]) if j < len(r) else 0
            vals = [0] * 5
            vals[idx] = v
            if "total" in name.lower():
                if b == "TOTAL":
                    tot_rows.setdefault((k, cohort), [0] * 5)[idx] = v
                else:
                    _add(out, k, cohort, None, b, vals, 5)
            elif b != "TOTAL":
                _add(out, k, cohort, "sa" if sa else ("high" if high_rise(name) else "landed"), None, vals, 5)
    for (k, c), v in tot_rows.items():
        subtot[(k, c)] = (v[0], v[1])
    _finish_launch(out, st_sheet, file_q, chk, subtot, "TOTAL row")


# ---- stock: existing, completions (Jan to date), being built, starts (Jan to date), approved, newly approved (Jan to date)
SECTIONS = {"EXISTING STOCK": "ex", "COMPLETIONS": "co", "INCOMING SUPPLY": "inc", "STARTS": "st",
            "PLANNED SUPPLY": "pl", "NEW PLANNED SUPPLY": "np"}


def parse_stock(book, chk):
    out = {}
    for n, rows in book.items():
        if not n.strip().upper().startswith("TABLE"):
            continue
        title = " ".join(text(c) for r in rows[:4] for c in r if text(c)).upper()
        if "SUMMARY" in title or "RINGKASAN" in title:
            st = "Malaysia"
        else:
            st = next((s for s in STATES if re.search(r"\bIN (WILAYAH PERSEKUTUAN |W\.P\. )?" + s.upper() + r"\b", title)), None)
            if st is None:
                continue
        hi = next((i for i, r in enumerate(rows) if text(r[0]).lower().startswith("review period")), None)
        if hi is None:
            continue
        hdr = [text(c) for c in rows[hi]]
        tot = next(j for j, h in enumerate(hdr) if h.lower() == "total")
        cols = [(j, high_rise(h)) for j, h in enumerate(hdr[:tot]) if j > 1 and h]
        sec, sums = None, {}
        for r in rows[hi + 1:]:
            cells = [text(c) for c in r if text(c)]
            if not cells:
                continue
            if len(cells) == 1 and not re.match(r"^[\d.]+$", cells[0]):
                sec = SECTIONS.get(cells[0].upper())
                continue
            name = text(r[1])
            if sec is None or not name:
                continue
            if st == "Malaysia":
                if state_name(name) != "Malaysia":
                    continue
                a = "*"
            elif is_state_row(name):
                if state_name(name) != st:
                    continue
                a = "*"
            else:
                a = area_name(name)
                if not known(st, a, chk):
                    continue
            land = sum(num(r[j]) for j, h in cols if not h)
            high = sum(num(r[j]) for j, h in cols if h)
            chk.tie(st, f"stock {sec} {a}: types against Total", land + high, num(r[tot]))
            out.setdefault(key(st, a), {})[sec] = [int(land + high), int(high)]
            if a != "*":
                s0 = sums.setdefault(sec, 0)
                sums[sec] = s0 + land + high
        if st != "Malaysia":
            for sec2, v in sums.items():
                have = out.get(key(st, "*"), {}).get(sec2)
                if have is None:
                    chk.fail(st, f"stock {sec2}: no state row")
                else:
                    chk.tie(st, f"stock {sec2}: districts against the state row", v, have[0])
    return out


# ---- transactions: sheet n.5, home sales by type and district, three quarters
def parse_tx(book, state, chk):
    """{quarter: {key: [landed, high-rise, plots and others, total]}}, and the quarters marked preliminary."""
    rows = next((r for n, r in book.items() if re.match(r"^\s*\d+\.5\s*$", n)), None)
    if rows is None:
        chk.fail(state, "sheet n.5 missing")
        return {}, set()
    hi, off = next((i, j) for i, r in enumerate(rows) for j in range(min(3, len(r)))
                   if text(r[j]).lower() in ("property type", "pro_type", "type"))
    rows = [list(r[off:]) for r in rows]          # some years start in column B
    hdr = [text(c) for c in rows[hi]]
    cols = [(j, h) for j, h in enumerate(hdr) if j > 1 and h]
    quarters, prelim, out, typ, k = [], set(), {}, None, 0
    totals = {}
    for r in rows[hi + 1:]:
        if all(text(c) == "" for c in r[2:]):
            continue
        if text(r[0]):
            if text(r[0]).lower().startswith(("p-", "p -", "nota", "note", "source", "sumber")):
                break
            typ, k = text(r[0]), 0
        lab = text(r[1])
        if lab.upper().startswith("Q"):
            q = _cohort(lab)
            quarters.append(q)
            if re.search(r"\d\s*P$", lab.upper()):          # "Q3 2026 P" and "Q3 2026P"
                prelim.add(q)
        if typ is None or k >= 3 or k >= len(quarters):
            continue
        q = quarters[k]
        k += 1
        is_total = typ.lower() == "total"
        kind = None if is_total else ("other" if typ.lower().startswith(("vacant", "others")) else
                                      "high" if high_rise(typ) else "landed")
        dist_sum = 0
        for j, h in cols:
            if h.lower() == "total":
                a = "*"
            else:
                a = area_name(h)
                if not known(state, a, chk):
                    continue
                dist_sum += num(r[j])
            v = num(r[j])
            node = out.setdefault(q, {}).setdefault(key(state, a), [0, 0, 0, 0])
            if is_total:
                totals[(q, a)] = v
            else:
                node[{"landed": 0, "high": 1, "other": 2}[kind]] += v
            if h.lower() == "total":
                chk.tie(state, f"sales {q} {typ}: districts against Total", dist_sum, v)
    for (q, a), v in totals.items():
        node = out[q][key(state, a)]
        chk.tie(state, f"sales {q} {a}: types against Total", node[0] + node[1] + node[2], v)
        node[3] = v
    out = {q: {kk: [int(x) for x in v] for kk, v in d.items()} for q, d in out.items()}
    if len(set(quarters)) != 3:
        chk.fail(state, f"expected 3 quarters, found {quarters[:6]}")
    return out, prelim


# ---- house price index: Table I (index, 2010 = 100) and Table II (average price), by state
HPI_PLACES = ["Malaysia"] + STATES       # NAPIC publishes no Putrajaya index


def parse_hpi(book, chk):
    """{"index": {place: {quarter: value}}, "price": {...}} for Malaysia and the three states."""
    out = {}
    for t, what in (("TABLE I", "index"), ("TABLE II", "price")):
        rows = sheet(book, t)
        if rows is None:
            chk.fail("all", f"{t} missing")
            continue
        yi = next(i for i, r in enumerate(rows) if text(r[0]) == "State")
        cols, y = [], None
        for j in range(1, len(rows[yi + 1])):
            if j < len(rows[yi]) and text(rows[yi][j]):
                y = text(rows[yi][j])[:4]
            qv = text(rows[yi + 1][j])
            if re.match(r"Q[1-4]", qv) and y:
                cols.append((j, f"{y} {qv[:2]}"))
        got = {}
        for r in rows[yi + 2:]:
            place = text(r[0])
            if place in HPI_PLACES and place not in got:     # the first block is the all-house one
                got[place] = {q: round(num(r[j]), 2) for j, q in cols if j < len(r) and text(r[j])}
        for place in HPI_PLACES:
            v = got.get(place)
            if not v:
                chk.fail(place, f"{t}: no row")
                continue
            qs = sorted(v)
            want = []
            q = qs[0]
            while q <= qs[-1]:
                want.append(q)
                q = f"{q[:4]} Q{int(q[-1]) + 1}" if not q.endswith("Q4") else f"{int(q[:4]) + 1} Q1"
            chk.count += 1
            if qs != want or any(x <= 0 for x in v.values()):
                chk.fail(place, f"{t}: quarters missing or not positive")
        out[what] = got
    return out


def own_quarter(book, kind, got):
    """The newest quarter a file says it holds, to catch a file listed under the wrong quarter."""
    if kind == "status":
        rows = sheet(book, "TABLE 3") or []
        return _cohort(" ".join(text(c) for r in rows[:4] for c in r))
    if kind == "stock":
        qs = {_cohort(text(r[0])) for n, rows in book.items() if n.strip().upper().startswith("TABLE")
              for r in rows if r and re.match(r"^Q[1-4] \d{4}$", text(r[0]))}
    elif kind == "tx":
        qs = set(got)
    elif kind == "hpi":
        qs = set((got.get("index") or {}).get("Malaysia") or {})
    else:
        qs = {c for coh in got.values() for c in coh}
    return max(qs, default=None)


# --------------------------------------------------------------- build ----
def prev_q(q):
    y, n = int(q[:4]), int(q[-1])
    return f"{y - 1} Q4" if n == 1 else f"{y} Q{n - 1}"


YTD = ("co", "st", "np")       # stock sections NAPIC counts from January


def fkey(f):
    return (f["quarter"], f["kind"], f["state"] or "")


def newest(files, kind, state=""):
    return max((f["quarter"] for f in files if f["kind"] == kind and (f["state"] or "") == state), default="")


def build(files, cache, first, base=None):
    """Read `files` (downloaded into `cache`) on top of `base`, the last
    data/napic_quarterly.json, or from nothing. Every rule is the same either
    way: a newer file's reading of a launch quarter or a sales quarter
    replaces an older one, so reading the new files on top of the old result
    gives the same bytes as reading them all again -- as long as no file is
    older than one already read (update() checks that and reads everything)."""
    import copy
    files = [f for f in files if int(f["quarter"][:4]) >= first]
    b = copy.deepcopy(base) if base else {}
    unsold, launch, stock, sales = (b.get(k, {}) for k in ("unsold", "launch", "stock", "sales"))
    prelim, hpi = set(b.get("preliminary", [])), b.get("hpi")
    report, n_checks = b.get("checks", {}).get("left_out", []), b.get("checks", {}).get("count", 0)
    done = {fkey(f): f for f in b.get("files", [])}
    seen_launch = {}            # (cohort, key, kind) -> age of the reading kept
    for c, d in launch.items():
        for k, node in d.items():
            if "landed" in node:
                seen_launch[(c, k, "launch")] = len(node["landed"]) - 2
            if "sa" in node:
                seen_launch[(c, k, "launch_sa")] = len(node["sa"]) - 2
    seen_sales = {(tq, k.split("|")[0]): newest(done.values(), "tx", k.split("|")[0])
                  for tq, d in sales.items() for k in d}      # (quarter, state) -> file quarter kept
    for f in sorted(files, key=fkey):
        label = f"{f['quarter']} {f['kind']}{' ' + f['state'] if f['state'] else ''}"
        path = os.path.join(cache, cache_name(f))
        chk = Checks(label)
        done[fkey(f)] = {"quarter": f["quarter"], "kind": f["kind"], "state": f["state"] or "", "url": f["url"]}
        if not os.path.exists(path):
            report.append({"file": label, "state": "all", "left_out": True, "why": ["not downloaded"]})
            continue
        try:
            book = read_book(path)
            if f["kind"] == "status":
                got = parse_status(book, chk)
            elif f["kind"] in ("launch", "launch_sa"):
                got = parse_launch(book, f["quarter"], chk, sa=f["kind"] == "launch_sa")
            elif f["kind"] == "stock":
                got = parse_stock(book, chk)
            elif f["kind"] == "hpi":
                got = parse_hpi(book, chk)
            else:
                st = next(s for s in STATES if s.replace(" ", "").lower() == f["state"].replace(" ", "").lower())
                got, pre = parse_tx(book, st, chk)
        except Exception as e:                                     # a layout this reader does not know
            report.append({"file": label, "state": "all", "left_out": True,
                           "why": [f"could not be read: {type(e).__name__}: {e}"]})
            print("  UNREADABLE", label, type(e).__name__, e)
            continue
        held = own_quarter(book, f["kind"], got)
        chk.count += 1
        if held != f["quarter"]:
            chk.fail("all", f"the file holds {held}, not {f['quarter']}")
        n_checks += chk.count
        bad = set(chk.failed)
        if "all" in bad:
            bad = {"all"}
        for st_, why in sorted(chk.failed.items()):
            report.append({"file": label, "state": st_, "left_out": True, "why": why[:12] + (
                [f"... and {len(why) - 12} more"] if len(why) > 12 else [])})

        def ok(k):
            return "all" not in bad and k.split("|")[0] not in bad
        q = f["quarter"]
        if f["kind"] == "status":
            for k, v in got.items():
                if ok(k):
                    unsold.setdefault(q, {})[k] = v
        elif f["kind"] in ("launch", "launch_sa"):
            for k, coh in got.items():
                if not ok(k):
                    continue
                for c, node in coh.items():
                    if int(c[:4]) < first:
                        continue
                    age = age_of(c, q)
                    tag = (c, k, f["kind"])
                    if seen_launch.get(tag, -1) > age:
                        continue
                    seen_launch[tag] = age
                    dst = launch.setdefault(c, {}).setdefault(k, {})
                    if f["kind"] == "launch_sa":
                        dst["sa"] = node.get("sa", [])
                        if "pb" in node:
                            dst["pb_sa"] = node["pb"]
                    else:
                        for kk in ("landed", "high", "pb"):
                            if kk in node:
                                dst[kk] = node[kk]
        elif f["kind"] == "stock":
            for k, v in got.items():
                if ok(k):
                    stock.setdefault(q, {})[k] = v
        elif f["kind"] == "hpi":
            if "all" in bad or "Malaysia" in bad:
                continue
            qs = sorted(q2 for q2 in got["index"]["Malaysia"] if int(q2[:4]) >= first)
            places = [p_ for p_ in HPI_PLACES if p_ not in bad]
            # "Jadual Penerbitan MHPI Q3 2026P.xlsx": NAPIC marks its newest quarter preliminary
            hpi = {"quarters": qs, "preliminary": qs[-1] if re.search(r"\d{4}\s*P(_\w+)?\.xlsx?$", f["url"], re.I) else "",
                   "index": {p_: [got["index"][p_].get(x) for x in qs] for p_ in places},
                   "price": {p_: [round(got["price"][p_].get(x) or 0) for x in qs] for p_ in places}}
        else:
            if st in bad or "all" in bad:
                continue
            for tq, d in got.items():
                if int(tq[:4]) < first:
                    continue
                if seen_sales.get((tq, st), "") > q:
                    continue
                seen_sales[(tq, st)] = q
                for k, v in d.items():
                    sales.setdefault(tq, {})[k] = v
                if tq in pre:
                    prelim.add(f"{tq}|{st}")
                else:
                    prelim.discard(f"{tq}|{st}")
    # Completions, starts and newly approved come from January to date: take each quarter's own.
    for q in sorted(stock):
        for k, v in stock[q].items():
            for s_ in YTD:
                if s_ not in v:
                    continue
                if q.endswith("Q1"):
                    v[s_ + "_q"] = list(v[s_])
                else:
                    p = stock.get(prev_q(q), {}).get(k, {}).get(s_)
                    if p is not None:
                        v[s_ + "_q"] = [v[s_][0] - p[0], v[s_][1] - p[1]]
                    else:
                        v.pop(s_ + "_q", None)
    out = {
        "source": "NAPIC (JPPH) quarterly tables, napic.jpph.gov.my archives",
        "from": f"{first} Q1",
        "areas": AREAS,
        "files": [done[k] for k in sorted(done)],
        "unsold": unsold, "launch": launch, "stock": stock, "sales": sales, "hpi": hpi,
        "preliminary": sorted(prelim),
        "checks": {"count": n_checks, "left_out": report},
    }
    return out


def write_json(path, obj):
    s = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    with open(path, "w") as fh:
        fh.write(s + "\n")


OUT = os.path.join(DATA, "napic_quarterly.json")


def load(path=OUT):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def new_files(listed, base):
    """Files NAPIC lists that the last read did not use (new, or a different address)."""
    have = {fkey(f): f["url"] for f in (base or {}).get("files", [])}
    return [f for f in listed if have.get(fkey(f)) != f["url"]]


def update(first, out=OUT):
    """The daily step: read only the files NAPIC has added since the last
    read, on top of it. A file for an older quarter than one already read
    (NAPIC re-issuing a table) means reading everything again, so the result
    is the same as a full read. Returns the number of files read."""
    import tempfile
    base = load(out)
    nap = Napic()
    this_year = time.gmtime().tm_year
    newest_q = max((f["quarter"] for f in (base or {}).get("files", [])), default="")
    since = max(first, int(newest_q[:4]) - 1) if base and newest_q else first
    listed = listing(nap, since, this_year)
    todo = new_files(listed, base)
    if not todo:
        print(f"napic tables: nothing new on NAPIC's list since {since}")
        return 0
    full = base is None or any(f["kind"] != "hpi" and f["quarter"] < newest(base["files"], f["kind"], f["state"] or "")
                               for f in todo)
    if full:
        print("napic tables: an older quarter changed (or nothing read yet), so every file is read again")
        listed = listing(nap, first, this_year)
        todo, base = listed, None
    cache = tempfile.mkdtemp(prefix="napic_")
    for f in todo:
        print("  get", f["quarter"], f["kind"], f["state"] or "", f["url"].rsplit("/", 1)[-1])
        with open(os.path.join(cache, cache_name(f)), "wb") as fh:
            fh.write(nap.download(f["url"]))
    before = len((base or {}).get("checks", {}).get("left_out", []))
    res = build(todo, cache, first, base)
    write_json(out, res)
    for r in res["checks"]["left_out"][0 if full else before:]:
        print("  LEFT OUT", r["file"], r["state"], "|", "; ".join(r["why"][:3]))
    print(f"napic tables: read {len(todo)} file(s); {len(res['files'])} files, {res['checks']['count']} checks, "
          f"{len(res['checks']['left_out'])} left out -> {out}")
    return len(todo)


def main(argv):
    if not argv or argv[0] not in ("list", "fetch", "build", "check", "update"):
        print(__doc__)
        return 2
    first = int(argv[argv.index("--from") + 1]) if "--from" in argv else 2020
    if argv[0] == "build":
        cache = argv[argv.index("--cache") + 1] if "--cache" in argv else os.path.join(ROOT, ".napic_cache")
        with open(os.path.join(cache, "files.json")) as fh:
            files = json.load(fh)
        out = build(files, cache, first)
        dst = argv[argv.index("--out") + 1] if "--out" in argv else OUT
        write_json(dst, out)
        ch = out["checks"]
        print(f"{len(out['files'])} files, {ch['count']} checks, {len(ch['left_out'])} left out -> {dst}")
        for r in ch["left_out"]:
            print("  LEFT OUT", r["file"], r["state"], "|", "; ".join(r["why"][:3]))
        return 0
    if argv[0] == "update":
        update(first, argv[argv.index("--out") + 1] if "--out" in argv else OUT)
        return 0
    nap = Napic()
    if argv[0] == "check":
        # exit 0 when NAPIC lists a file the last read did not use; 1 when nothing is new
        base = load()
        newest_q = max((f["quarter"] for f in (base or {}).get("files", [])), default="")
        since = max(first, int(newest_q[:4]) - 1) if newest_q else first
        todo = new_files(listing(nap, since, time.gmtime().tm_year), base)
        for f in todo:
            print("new on NAPIC's list:", f["quarter"], f["kind"], f["state"] or "", f["url"].rsplit("/", 1)[-1])
        if not todo:
            print("napic tables: nothing new on NAPIC's list")
        return 0 if todo else 1
    files = listing(nap, first, time.gmtime().tm_year)
    if argv[0] == "list":
        for f in files:
            print(f["quarter"], f["kind"], f["state"] or "", f["url"])
            for o in f["others"]:
                print("    also listed:", o)
        print(len(files), "files")
        return 0
    d = argv[1]
    os.makedirs(d, exist_ok=True)
    json.dump(files, open(os.path.join(d, "files.json"), "w"), indent=1)
    for f in files:
        p = os.path.join(d, cache_name(f))
        if not os.path.exists(p):
            open(p, "wb").write(nap.download(f["url"]))
            print("got", cache_name(f), os.path.getsize(p))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
