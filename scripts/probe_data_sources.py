"""Which of EPIQ's underlying data can we reach ourselves?  (test only)

Follow-up to the EdgeProp EPIQ deck (8 Dec 2026). Three questions, limited
to Kuala Lumpur, the Klang Valley (Selangor, Putrajaya) and Johor:

  Part A  TEDUH -- does the unit list carry a price ("Price From", sold by
          price band) and does the project detail carry a completion date?
          Every field TEDUH sends is listed for six small tracked projects.
  Part B  NAPIC / JPPH -- the government transaction data. Opens NAPIC's
          sites in a real browser, follows links about transactions or open
          data, and records each page's forms (are KL / Selangor / Johor
          choices?) and every data call the page makes.
  Part C  OpenDOSM -- household income and population by district, DUN and
          parliament. Finds the dataset names on the public catalogue, then
          asks the free API for each and counts the KL / Selangor /
          Putrajaya / Johor rows.

It writes nothing to the repository: the result is the run's Summary page
and a downloadable artifact. Nothing here is used by the daily pipeline.

  Part D  (follow-up) TEDUH sizes per unit type, and every unit's price
          counted sold / unsold by price band.
  Part E  (follow-up) NAPIC's open-data page clicked, and the Q3 2026
          transaction tables for Johor, Selangor, KL and Putrajaya opened.

  Part F  (follow-up) the data inside NAPIC's open-data Tableau file:
          columns, row count, dates, KL / Selangor / Putrajaya / Johor rows.

  Part G  (follow-up) saves the six projects' TEDUH detail and unit lists
          to probe_units.json, for the price mockup (contact details dropped).

  Part H  (follow-up) NAPIC's home sales for KL, Selangor, Putrajaya and
          Johor, gzipped into the log, for the NAPIC draft page.
  Part O  (map draft) geoBoundaries district and mukim shapes, and TEDUH's
          location for the first code of every tracked project.
  Part P  (map draft) base map: OpenStreetMap tile policy, OpenFreeMap.
  Part Q  (map draft) the draft opened in a browser, screenshots in the log.
  Part S  (map) rail lines: the official GTFS timetables on data.gov.my for
          Rapid KL rail and KTM -- lines, colours, track shapes, stations --
          and OpenStreetMap's railways under construction (Klang Valley,
          Johor Bahru). RAILDATA log line: the feeds, gzipped.
  Part R  DOSM income by percentile, for B40 / M40 / T20.
  Part I  (follow-up) OpenDOSM household income, poverty and spending for
          the four states, into the log, for the income draft.
  Part T  (21 Dec 2026) Bank Negara and NAPIC as plain downloads from
          GitHub: the loans CSV and Excel table, the BNM website and API,
          NAPIC's publication list and one table. Results also go out as
          ::notice lines, which the GitHub API shows as the run's annotations.

Usage:  python scripts/probe_data_sources.py report.md [parts, e.g. g]
"""
import collections
import csv
import io
import json
import math
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# Small tracked projects (under 926 units, so TEDUH's out-of-disk 500s do
# not get in the way), two per region.
TEDUH_CODES = [
    ("31078-1", "The Batai", "Kuala Lumpur"),
    ("31274-1", "Aosis Mont Kiara", "Kuala Lumpur"),
    ("30366-1", "Residensi Ambien", "Klang Valley"),
    ("13074-4", "Residensi Hana", "Klang Valley"),
    ("31451-1", "Residensi Tiara", "Johor"),
    ("31139-1", "Mutiara Kempas", "Johor"),
]
TEDUH = "https://teduh.kpkt.gov.my"
TEDUH_PAUSE = 5          # slower than the scrape's 1.1s

STATES = ("johor", "selangor", "kuala lumpur", "putrajaya")
WANTED = re.compile(r"harga|price|siap|complet|vp\b|milik|jangka|tarikh|psf|"
                    r"keluasan|size|sqft|kaki|jenis|type", re.I)

# napic2 did not resolve and the bare addresses redirect to /ms (run of
# 8 Dec 2026), so start on the pages the redirects land on.
NAPIC_STARTS = ["https://napic.jpph.gov.my/ms", "https://napic.jpph.gov.my/en",
                "https://napic.jpph.gov.my/portal"]
NAPIC_LINK = re.compile(r"transaksi|transaction|data terbuka|open data|"
                        r"carian|harga rumah|house price", re.I)
NAPIC_MAX_PAGES = 8

DOSM_API = "https://api.data.gov.my/data-catalogue"
DOSM_CATALOGUE = "https://open.dosm.gov.my/data-catalogue"
# Guesses, used alongside whatever the catalogue page itself lists.
DOSM_GUESSES = ["hh_income_district", "hies_district", "population_district",
                "hh_income_parlimen", "hies_parlimen", "hies_dun",
                "population_parlimen", "population_dun"]
DOSM_WORDS = re.compile(r"income|hies|population|household|poverty", re.I)
DOSM_AREA = re.compile(r"district|parlimen|dun|mukim", re.I)
DOSM_PAUSE = 16          # the API allows a few requests a minute without a key
DOSM_MAX = 10

out = []


def say(line=""):
    print(line, flush=True)
    out.append(line)


def get(url, accept="application/json", timeout=60):
    """Return (status, content type, body text, seconds) without raising."""
    req = Request(url, headers={"User-Agent": UA, "Accept": accept})
    t = time.time()
    try:
        with urlopen(req, timeout=timeout) as r:
            return (r.status, r.headers.get("Content-Type", "?"),
                    r.read().decode("utf-8", "replace"), time.time() - t)
    except HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        return e.code, (e.headers or {}).get("Content-Type", "?"), body, time.time() - t
    except (URLError, TimeoutError, OSError) as e:
        return None, "?", f"{type(e).__name__}: {e}", time.time() - t


def flatten(obj, prefix="", acc=None):
    """{path: example value} for every leaf; list items share one path."""
    if acc is None:
        acc = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            flatten(v, f"{prefix}.{k}" if prefix else k, acc)
    elif isinstance(obj, list):
        for v in obj[:50]:
            flatten(v, prefix + "[]", acc)
    else:
        if prefix not in acc or acc[prefix] in (None, ""):
            acc[prefix] = obj
    return acc


def short(v, n=60):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "..."


# --------------------------------------------------------------- Part A ----
def part_a():
    say("## Part A -- TEDUH: is there a price or a completion date?")
    say(f"Six small tracked projects, one request every {TEDUH_PAUSE}s. "
        "Fields whose name looks like price, completion, size or type are **bold**.")
    say()
    unit_fields, detail_fields = {}, {}
    for code, name, region in TEDUH_CODES:
        say(f"### {code} {name} ({region})")
        for kind, path, store in (("detail", f"/api/projek-swasta/{code}", detail_fields),
                                  ("units", f"/api/unit-projek-swasta/{code}", unit_fields)):
            st, ct, body, secs = get(TEDUH + path)
            say(f"- {kind} `{path}` -> **{st}**, {len(body):,} chars, {secs:.1f}s")
            if st != 200:
                say(f"  - {body[:300].replace(chr(10), ' ')}")
            else:
                try:
                    flat = flatten(json.loads(body))
                except Exception:
                    say(f"  - not JSON: {body[:200]}")
                    flat = {}
                for k, v in flat.items():
                    store.setdefault(k, set()).add(code)
                    if k not in store.get("_ex", {}):
                        store.setdefault("_ex", {})[k] = v
            time.sleep(TEDUH_PAUSE)
        say()
    for title, store in (("Project detail fields", detail_fields),
                         ("Unit list fields", unit_fields)):
        ex = store.pop("_ex", {})
        say(f"### {title} ({len(store)})")
        say("| field | in how many of 6 | example |")
        say("|---|---|---|")
        for k in sorted(store):
            label = f"**{k}**" if WANTED.search(k) else k
            say(f"| {label} | {len(store[k])} | `{short(ex.get(k))}` |")
        say()


# --------------------------------------------------------------- Part B ----
def part_b():
    say("## Part B -- NAPIC / JPPH transaction data")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        say(f"Playwright not available: {e}")
        return
    calls = []

    def on_response(r):
        if r.request.resource_type in ("xhr", "fetch"):
            try:
                size = len(r.body())
            except Exception:
                size = -1
            calls.append((r.request.method, r.url, r.status, size,
                          r.headers.get("content-type", "?")))

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(user_agent=UA)
        pg.on("response", on_response)
        queue, seen = [], set()
        for start in NAPIC_STARTS:
            try:
                resp = pg.goto(start, wait_until="domcontentloaded", timeout=60000)
                pg.wait_for_timeout(5000)
                say(f"- start `{start}` -> **{resp.status if resp else '?'}**, "
                    f"now {pg.url}, title {pg.title()!r}")
            except Exception as e:
                say(f"- start `{start}` failed: {type(e).__name__}: {str(e)[:200]}")
                continue
            links = pg.eval_on_selector_all(
                "a[href]", "els => els.map(e => [e.innerText.trim(), e.href])")
            hits = [(t, h) for t, h in links if NAPIC_LINK.search(f"{t} {h}")]
            pdfs = [h for _, h in links if h.lower().endswith(".pdf")]
            say(f"  - {len(links)} links, {len(hits)} about transactions / open data, "
                f"{len(pdfs)} PDFs")
            for t, h in hits[:15]:
                say(f"    - {t[:60]!r} -> {h}")
                # The site's own links carry no language and land on /en/,
                # where the Malay-named pages 404 (run of 8 Dec 2026).
                h = re.sub(r"^(https://napic\.jpph\.gov\.my)/(?!ms/|en/)", r"\1/ms/", h)
                if h not in seen and h.startswith("http"):
                    seen.add(h)
                    queue.append(h)
        say()
        for url in queue[:NAPIC_MAX_PAGES]:
            del calls[:]
            say(f"### `{url}`")
            try:
                resp = pg.goto(url, wait_until="domcontentloaded", timeout=60000)
                pg.wait_for_timeout(5000)
                say(f"- **{resp.status if resp else '?'}**, now {pg.url}, title {pg.title()!r}")
                text = pg.inner_text("body")[:400].replace("\n", " | ")
                say(f"- page text starts: {text}")
                forms = pg.eval_on_selector_all(
                    "select", "els => els.map(e => [e.name || e.id, "
                    "Array.from(e.options).map(o => o.text.trim())])")
                for nm, opts in forms[:10]:
                    found = [o for o in opts if any(s in o.lower() for s in STATES)]
                    say(f"- choice `{nm}`: {len(opts)} options; ours: {found[:6]}")
                inputs = pg.eval_on_selector_all(
                    "input:not([type=hidden])",
                    "els => els.map(e => e.name || e.id || e.placeholder)")
                if inputs:
                    say(f"- text boxes: {inputs[:15]}")
                frames = [f.url for f in pg.frames if f.url != pg.url][:5]
                if frames:
                    say(f"- embedded frames (often a Power BI / ArcGIS viewer): {frames}")
            except Exception as e:
                say(f"- failed: {type(e).__name__}: {str(e)[:200]}")
            try:
                files = pg.eval_on_selector_all(
                    "a[href]", "els => els.map(e => [e.innerText.trim(), e.href])"
                    ".filter(x => /\\.(pdf|xlsx?|csv|zip)(\\?|$)|download|muat/i.test(x[1]))")
                for t, h in files[:10]:
                    say(f"- file link {t[:50]!r} -> {h}")
            except Exception:
                pass
            boring = ("google", "jpphbot", "announcement", "latest-archives",
                      "/location", "/contact/")
            if "data-transaksi" in url:
                say("- whole page text: " + pg.inner_text("body")[:2500].replace("\n", " | "))
                for t, h in pg.eval_on_selector_all(
                        "a[href]", "els => els.map(e => [e.innerText.trim(), e.href])")[40:120]:
                    say(f"  - link {t[:60]!r} -> {h}")
            for t, h in (files if "detail-penerbitan" in url else []):
                if h.lower().endswith(".xlsx") and "Malaysia" in h:
                    xlsx_peek(h)
            for method, u, st, size, ct in [c for c in calls
                                            if not any(w in c[1] for w in boring)][:20]:
                say(f"- data call {method} `{u[:200]}` -> **{st}**, {size:,} bytes, {ct}")
            say()
        b.close()


def xlsx_peek(url):
    """Sheet names and the first rows of a NAPIC transaction table."""
    try:
        import io
        import openpyxl
        req = Request(url.replace(" ", "%20"), headers={"User-Agent": UA})
        data = urlopen(req, timeout=120).read()
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        say(f"- **Excel opened**: {len(data):,} bytes, sheets {wb.sheetnames[:30]}")
        for ws in wb.worksheets[:3]:
            say(f"  - sheet {ws.title!r}:")
            for row in ws.iter_rows(max_row=14, values_only=True):
                cells = [str(c)[:30] for c in row[:10] if c not in (None, "")]
                if cells:
                    say(f"    - {cells}")
        hits = [ws.title for ws in wb.worksheets
                if any(w in ws.title.lower() for w in ("johor", "selangor", "kuala", "putra"))]
        say(f"- sheets for our states: {hits}")
    except Exception as e:
        say(f"- could not open the Excel: {type(e).__name__}: {e}")


# --------------------------------------------------------------- Part D ----
BANDS = [(0, 500e3), (500e3, 700e3), (700e3, 1e6), (1e6, 1.5e6), (1.5e6, 3e6), (3e6, 1e12)]


def money(v):
    try:
        return float(re.sub(r"[^0-9.]", "", str(v)) or "nan")
    except ValueError:
        return float("nan")


def part_d():
    say("## Part D -- TEDUH: is size filled in, and does price by band work?")
    say("Per unit type from the project detail (`status.rows`), then every unit's "
        "price from the unit list, counted sold / unsold by price band.")
    say()
    for code, name, region in TEDUH_CODES:
        say(f"### {code} {name} ({region})")
        st, _, body, _ = get(f"{TEDUH}/api/projek-swasta/{code}")
        time.sleep(TEDUH_PAUSE)
        if st != 200:
            say(f"- detail -> **{st}**")
        else:
            d = json.loads(body)
            say(f"- unitSummary: `{short(d.get('unitSummary'), 200)}`")
            say("| type | units | size (keluasan) | price min | price max | rooms | VP | CCC |")
            say("|---|---|---|---|---|---|---|---|")
            for r in (d.get("status") or {}).get("rows") or []:
                say(f"| {r.get('jenis')} | {r.get('unit')} | {r.get('keluasan')} | "
                    f"{r.get('hargaMin')} | {r.get('hargaMax')} | {r.get('bilik')} | "
                    f"{r.get('vp')} | {r.get('ccc')} |")
        st, _, body, _ = get(f"{TEDUH}/api/unit-projek-swasta/{code}")
        time.sleep(TEDUH_PAUSE)
        if st != 200:
            say(f"- units -> **{st}**")
            say()
            continue
        units = [u for g in json.loads(body).get("unitGroups") or [] for u in g.get("units") or []]
        prices = [money(u.get("hargaJualan")) for u in units]
        priced = [p for p in prices if p == p and p > 0]
        spjb_diff = sum(1 for u in units if u.get("hargaJualan") != u.get("hargaSPJB"))
        say(f"- units: {len(units)}; with a selling price: {len(priced)}; "
            f"selling price differs from SPA price on {spjb_diff}")
        if priced:
            say(f"- price from RM {min(priced):,.0f} to RM {max(priced):,.0f}")
        say("| band (RM) | sold | unsold |")
        say("|---|---|---|")
        for lo, hi in BANDS:
            inb = [u for u, p in zip(units, prices) if p == p and lo <= p < hi]
            if inb:
                sold = sum(1 for u in inb if u.get("status") == "sold")
                say(f"| {lo/1e3:,.0f}k - {'' if hi > 1e11 else f'{hi/1e3:,.0f}k'} | {sold} | {len(inb) - sold} |")
        say()


# --------------------------------------------------------------- Part E ----
NAPIC = "https://napic.jpph.gov.my"
OUR_TABLES = re.compile(r"johor|selangor|kuala lumpur|putrajaya", re.I)
DISTRICTS = ("johor bahru", "kulai", "petaling", "hulu langat", "gombak", "klang",
             "sepang", "kuala langat", "putrajaya", "kuala lumpur", "pontian")


def part_e():
    say("## Part E -- NAPIC: the open-data page clicked, and our states' tables")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        say(f"Playwright not available: {e}")
        return
    calls, pages = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=UA, accept_downloads=True)
        ctx.on("page", lambda pg: pages.append(pg))
        pg = ctx.new_page()
        pg.on("response", lambda r: calls.append((r.request.method, r.url, r.status))
              if r.request.resource_type in ("xhr", "fetch", "document") else None)

        say("### Data Transaksi Terbuka, clicked")
        pg.goto(f"{NAPIC}/ms/data-transaksi", wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(5000)
        box = pg.locator("text=Residential, Commercial and Industrial").first
        try:
            html = box.evaluate("e => (e.closest('section,article,.card,.container,div') || e).outerHTML")
            say(f"- the block's HTML: `{html[:2500]}`")
        except Exception as e:
            say(f"- could not read the block: {e}")
        for sel in ("text=Residential, Commercial and Industrial",
                    "main a[href='#'], .content a[href='#'], a[data-toggle], button"):
            del calls[:]
            n_pages = len(pages)
            try:
                pg.locator(sel).first.click(timeout=8000)
                pg.wait_for_timeout(8000)
                say(f"- clicked `{sel}` -> now {pg.url}")
            except Exception as e:
                say(f"- click `{sel}` failed: {type(e).__name__}: {str(e)[:150]}")
            for np in pages[n_pages:]:
                try:
                    np.wait_for_load_state("domcontentloaded", timeout=30000)
                    np.wait_for_timeout(6000)
                    say(f"  - **opened a new tab**: {np.url} -- title {np.title()!r}")
                    say(f"    - text: {np.inner_text('body')[:600].replace(chr(10), ' | ')}")
                except Exception as e:
                    say(f"  - new tab {np.url} did not load: {e}")
            frames = [f.url for f in pg.frames if f.url not in (pg.url, "about:blank")
                      and "google.com/maps" not in f.url]
            if frames:
                say(f"  - frames now on the page: {frames}")
            for m, u, st in calls:
                if not any(w in u for w in ("google", "jpphbot", "announcement",
                                            "latest-archives", "/location", "/contact/")):
                    say(f"  - call {m} `{u[:200]}` -> {st}")
        say()

        say("### The Tableau dashboard behind it: can its data be downloaded?")
        tab = "https://public.tableau.com"
        wb_name = "NewPublishOpenDataMei2024"
        for frame in pg.frames:
            if "tableau.com" in frame.url:
                try:
                    frame.wait_for_timeout(8000)
                    say(f"- dashboard text: {frame.inner_text('body')[:1500].replace(chr(10), ' | ')}")
                except Exception as e:
                    say(f"- could not read the dashboard: {e}")
        for path in (f"/profile/api/workbook/{wb_name}",
                     f"/views/{wb_name}/Dashboard1.csv",
                     f"/workbooks/{wb_name}.twb"):
            st, ct, body, secs = get(tab + path, accept="*/*")
            say(f"- `{path}` -> **{st}**, {len(body):,} chars, {ct}")
            if st == 200:
                say(f"  - starts: `{body[:600].replace(chr(10), ' / ')}`")
            time.sleep(3)
        say()

        say("### Q3 2026 transaction tables for our states")
        found = []
        for pid in range(3820, 3872):
            try:
                pg.goto(f"{NAPIC}/ms/detail-penerbitan?id={pid}",
                        wait_until="domcontentloaded", timeout=45000)
                pg.wait_for_timeout(1500)
                title = pg.inner_text("body")
                # The text runs "Detail Penerbitan |  | Jadual ..." (run of 8 Dec).
                m = re.search(r"Detail Penerbitan[\s|]*([^|]+)", title.replace("\n", "|"))
                t = (m.group(1).strip() if m else "")[:90]
            except Exception as e:
                t = f"(failed {type(e).__name__})"
            links = pg.eval_on_selector_all(
                "a[href]", "els => els.map(e => e.href).filter(h => /\\.xlsx?$/i.test(h))")
            if t and ("Transaksi" in t or "Transaction" in t):
                say(f"- id {pid}: {t}" + (f" -- {len(links)} Excel" if links else ""))
                if OUR_TABLES.search(t) and links:
                    found.append((t, links[0]))
        say()
        b.close()
    for t, url in found[:4]:
        say(f"### {t}")
        peek_state(url)
        say()


def peek_state(url):
    try:
        import io
        import openpyxl
        data = urlopen(Request(url.replace(" ", "%20"), headers={"User-Agent": UA}),
                       timeout=120).read()
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        say(f"- {len(data):,} bytes, {len(wb.sheetnames)} sheets: {wb.sheetnames[:40]}")
        for ws in wb.worksheets:
            rows = [[str(c) for c in r if c not in (None, "")]
                    for r in ws.iter_rows(max_row=60, values_only=True)]
            rows = [r for r in rows if r]
            flat = " ".join(" ".join(r) for r in rows).lower()
            dists = [d for d in DISTRICTS if d in flat]
            say(f"  - sheet {ws.title!r}: {' / '.join(rows[0])[:120] if rows else '(empty)'}"
                + (f" -- districts named: {dists}" if dists else ""))
        first = [ws for ws in wb.worksheets
                 if any(d in " ".join(str(c) for r in ws.iter_rows(max_row=60, values_only=True)
                                       for c in r if c).lower() for d in DISTRICTS)][:1]
        for ws in first:
            say(f"  - first rows of {ws.title!r}:")
            for r in ws.iter_rows(max_row=25, values_only=True):
                cells = [str(c)[:22] for c in r[:10] if c not in (None, "")]
                if cells:
                    say(f"    - {cells}")
    except Exception as e:
        say(f"- could not open: {type(e).__name__}: {e}")


# --------------------------------------------------------------- Part F ----
TABLEAU_TWB = "https://public.tableau.com/workbooks/NewPublishOpenDataMei2024.twb"


def q(conn, sql):
    return conn.execute_list_query(sql)


def part_f():
    say("## Part F -- inside NAPIC's open transaction data file")
    import io
    import os
    import tempfile
    import zipfile
    data = urlopen(Request(TABLEAU_TWB, headers={"User-Agent": UA}), timeout=180).read()
    say(f"- downloaded {len(data):,} bytes")
    zf = zipfile.ZipFile(io.BytesIO(data))
    for info in zf.infolist():
        say(f"  - in the file: `{info.filename}` ({info.file_size:,} bytes)")
    hypers = [i.filename for i in zf.infolist() if i.filename.endswith(".hyper")]
    if not hypers:
        say("- no data extract inside")
        return
    tmp = tempfile.mkdtemp()
    try:
        from tableauhyperapi import HyperProcess, Telemetry, Connection
    except Exception as e:
        say(f"- Tableau's reader is not installed: {e}")
        return
    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hp:
        for name in hypers:
            path = zf.extract(name, tmp)
            say(f"### `{os.path.basename(name)}`")
            with Connection(endpoint=hp.endpoint, database=path) as conn:
                for schema in conn.catalog.get_schema_names():
                    for table in conn.catalog.get_table_names(schema):
                        part_f_table(conn, table)
            say()


def part_f_table(conn, table):
    td = conn.catalog.get_table_definition(table)
    cols = [(str(c.name).strip('"'), str(c.type)) for c in td.columns]
    n = q(conn, f"SELECT COUNT(*) FROM {table}")[0][0]
    say(f"- table {table}: **{n:,} rows**, {len(cols)} columns")
    say("| column | type | distinct | example |")
    say("|---|---|---|---|")
    for c, t in cols:
        try:
            d, ex = q(conn, f'SELECT COUNT(DISTINCT "{c}"), MIN("{c}") FROM {table}')[0]
        except Exception:
            d, ex = "?", "?"
        say(f"| {c} | {t} | {d} | `{str(ex)[:50]}` |")

    def find(*words):
        for c, _ in cols:
            if any(w in c.lower() for w in words):
                return c
        return None
    state = find("state", "negeri")
    date = find("transaction date", "tarikh", "date")
    year = find("year", "tahun")
    district = find("district", "daerah")
    scheme = find("scheme", "skim")
    if date:
        lo, hi = q(conn, f'SELECT MIN("{date}"), MAX("{date}") FROM {table}')[0]
        say(f"- `{date}` runs from **{lo}** to **{hi}**")
    if year:
        rows = q(conn, f'SELECT "{year}", COUNT(*) FROM {table} GROUP BY 1 ORDER BY 1')
        say(f"- rows per `{year}`: {[(str(a), b) for a, b in rows][-12:]}")
    if not state:
        return
    rows = q(conn, f'SELECT "{state}", COUNT(*) FROM {table} GROUP BY 1 ORDER BY 2 DESC')
    say(f"- rows per `{state}`: {[(str(a), b) for a, b in rows]}")
    for want in ("kuala lumpur", "selangor", "putrajaya", "johor"):
        st = [a for a, _ in rows if a and want in str(a).lower()]
        if not st:
            continue
        lit = str(st[0]).replace("'", "''")
        where = f"WHERE \"{state}\" = '{lit}'"
        say(f"### {st[0]}")
        if date:
            lo, hi = q(conn, f'SELECT MIN("{date}"), MAX("{date}") FROM {table} {where}')[0]
            say(f"- dates {lo} .. {hi}")
        if district:
            ds = q(conn, f'SELECT "{district}", COUNT(*) FROM {table} {where} GROUP BY 1 ORDER BY 2 DESC LIMIT 12')
            say(f"- top districts: {[(str(a), b) for a, b in ds]}")
        if scheme:
            ss = q(conn, f'SELECT COUNT(DISTINCT "{scheme}") FROM {table} {where}')[0][0]
            say(f"- distinct `{scheme}` values: {ss:,}")
        order = f'ORDER BY "{date}" DESC' if date else ""
        names = ", ".join(f'"{c}"' for c, _ in cols)
        for r in q(conn, f"SELECT {names} FROM {table} {where} {order} LIMIT 3"):
            say(f"  - `{short(dict(zip([c for c, _ in cols], [str(v) for v in r])), 600)}`")
    for project in ("aosis", "ambien", "mutiara kempas", "residensi hana"):
        if scheme:
            hit = q(conn, f'SELECT COUNT(*) FROM {table} WHERE LOWER("{scheme}") LIKE \'%{project}%\'')[0][0]
            say(f"- rows whose `{scheme}` contains {project!r}: {hit}")


# --------------------------------------------------------------- Part G ----
def part_g():
    """Save the six projects' detail and unit lists whole, for the price mockup."""
    say("## Part G -- the six projects' TEDUH data, saved for the price mockup")
    keep = {}
    for code, name, region in TEDUH_CODES:
        rec = {"name": name, "region": region}
        for kind, path in (("detail", f"/api/projek-swasta/{code}"),
                           ("units", f"/api/unit-projek-swasta/{code}")):
            st, _, body, _ = get(TEDUH + path)
            rec[kind] = json.loads(body) if st == 200 else {"status": st}
            time.sleep(TEDUH_PAUSE)
        # Drop the developer's contact details: the mockup does not need them.
        if isinstance(rec["detail"].get("pemaju"), dict):
            rec["detail"]["pemaju"] = {"nama": rec["detail"]["pemaju"].get("nama")}
        units = [u for g in rec["units"].get("unitGroups") or [] for u in g.get("units") or []]
        same = sum(1 for u in units if u.get("hargaJualan") == u.get("hargaSPJB"))
        say(f"- {code} {name}: {len(units)} units, selling = SPA price on {same}; "
            f"first three: {[(u.get('no'), u.get('hargaJualan'), u.get('hargaSPJB'), u.get('status')) for u in units[:3]]}")
        keep[code] = rec
    with open("probe_units.json", "w", encoding="utf-8") as f:
        json.dump(keep, f, ensure_ascii=False)
    # The same, trimmed, as one log line: the run's download cannot always be
    # fetched from where the mockup is drawn, the log can.
    trim = {}
    for code, rec in keep.items():
        d = rec["detail"]
        trim[code] = {
            "name": rec["name"], "region": rec["region"],
            "teduh": d.get("nama"), "dev": (d.get("pemaju") or {}).get("nama"),
            "pjb": d.get("pjb"), "rows": (d.get("status") or {}).get("rows"),
            "overall": (d.get("status") or {}).get("keseluruhan"),
            "units": [[g.get("jenis"), u.get("no"), u.get("hargaJualan"), u.get("hargaSPJB"),
                       u.get("status"), u.get("kuotaBumi")]
                      for g in rec["units"].get("unitGroups") or [] for u in g.get("units") or []],
        }
    print("MOCKDATA " + json.dumps(trim, ensure_ascii=False), flush=True)
    say("- saved probe_units.json (in the run's download)")
    say()


# --------------------------------------------------------------- Part H ----
H_STATES = ("WP Kuala Lumpur", "Selangor", "WP Putrajaya", "Johor")


def part_h():
    """NAPIC's home sales for KL, Selangor, Putrajaya and Johor, for the draft.

    Every residential sale (plus serviced apartments and SOHOs, which NAPIC
    files under Commercial), gzipped into NAPICDATA log lines: the run's
    download cannot be fetched from where the draft is drawn, the log can.
    Road names are left out (too many, not needed for an area view).
    """
    say("## Part H -- NAPIC home sales for the draft (KL, Selangor, Putrajaya, Johor)")
    import base64, gzip, io, os, tempfile, zipfile
    data = urlopen(Request(TABLEAU_TWB, headers={"User-Agent": UA}), timeout=180).read()
    zf = zipfile.ZipFile(io.BytesIO(data))
    name = [i.filename for i in zf.infolist() if i.filename.endswith(".hyper")][0]
    from tableauhyperapi import HyperProcess, Telemetry, Connection
    tmp = tempfile.mkdtemp()
    path = zf.extract(name, tmp)
    cols = ["State", "District", "Mukim", "Sector", "Scheme Name/Area", "Property Type",
            "Valued Floor", "Transaction Date", "Land Area", "Main Floor Area",
            "Transaction Price", "Tenure"]
    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hp:
        with Connection(endpoint=hp.endpoint, database=path) as conn:
            types = q(conn, 'SELECT "Sector", "Property Type", COUNT(*) FROM "Extract"."Extract" '
                            'GROUP BY 1, 2 ORDER BY 1, 3 DESC')
            say("- sector / property type counts, all Malaysia:")
            for a, b, n in types:
                say(f"  - {a} / {b}: {n:,}")
            states = ", ".join("'" + x + "'" for x in H_STATES)
            sel = ", ".join('"' + c + '"' for c in cols)
            rows = q(conn, f'SELECT {sel} FROM "Extract"."Extract" WHERE "State" IN ({states}) '
                           f'AND ("Sector" = \'Residential\' OR "Property Type" ILIKE \'%serviced%\' '
                           f'OR "Property Type" ILIKE \'%soho%\')')
    clean = [[("" if v is None else str(v).strip()) for v in r] for r in rows]
    say(f"- {len(clean):,} home sales kept")
    blob = gzip.compress(json.dumps({"cols": cols, "rows": clean}, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8"), 9)
    b64 = base64.b64encode(blob).decode("ascii")
    step = 60000
    parts = [b64[i:i + step] for i in range(0, len(b64), step)]
    say(f"- {len(blob):,} bytes gzipped, {len(parts)} NAPICDATA log lines")
    for i, chunk in enumerate(parts):
        print(f"NAPICDATA {i} {len(parts)} {chunk}", flush=True)
    say()


# --------------------------------------------------------------- Part I ----
I_SETS = ["hh_income_state", "hh_income_district", "hh_income_parlimen", "hh_income_dun",
          "hh_poverty_district", "hh_poverty_parlimen", "hies_state", "hies_district"]
I_STATES = ("kuala lumpur", "selangor", "putrajaya", "johor")


def part_i():
    """OpenDOSM household income for KL, Selangor, Putrajaya and Johor, for
    the income draft: every row of each dataset in one DOSMDATA log line."""
    say("## Part I -- OpenDOSM income for the income draft")
    keep = {}
    for ds in I_SETS:
        st, _, body, secs = get(f"{DOSM_API}?id={ds}&limit=20000")
        if st != 200:
            say(f"- `{ds}` -> {st}")
            continue
        rows = json.loads(body)
        mine = [r for r in rows if any(w in str(r.get("state", "")).lower() for w in I_STATES)]
        keep[ds] = mine
        say(f"- `{ds}`: {len(rows):,} rows, {len(mine):,} in the four states; columns {sorted(mine[0]) if mine else []}")
        time.sleep(1)
    print("DOSMDATA " + json.dumps(keep, ensure_ascii=False, separators=(",", ":")), flush=True)
    say()


# --------------------------------------------------------------- Part C ----
def part_c():
    say("## Part C -- OpenDOSM income and population")
    st, ct, body, secs = get(DOSM_CATALOGUE, accept="text/html")
    say(f"- catalogue page `{DOSM_CATALOGUE}` -> **{st}**, {len(body):,} chars, {secs:.1f}s")
    ids = set(re.findall(r"data-catalogue/([a-z0-9_]+)", body)) if st == 200 else set()
    listed = sorted(i for i in ids if DOSM_WORDS.search(i))
    say(f"- {len(ids)} dataset names on the page; income / population ones: {listed}")
    pick = [i for i in listed if DOSM_AREA.search(i)]
    pick += [g for g in DOSM_GUESSES if g not in pick]
    say(f"- asking for (district / DUN / parliament first): {pick[:DOSM_MAX]}")
    say()
    for ds in pick[:DOSM_MAX]:
        url = f"{DOSM_API}?id={ds}&limit=20000"
        st, ct, body, secs = get(url)
        say(f"### `{ds}` -> **{st}**, {len(body):,} chars, {secs:.1f}s")
        if st != 200:
            say(f"- {body[:300].replace(chr(10), ' ')}")
        else:
            try:
                rows = json.loads(body)
            except Exception:
                rows = None
            if not isinstance(rows, list) or not rows:
                say(f"- unexpected reply: {body[:300]}")
            else:
                cols = list(rows[0])
                ours = [r for r in rows
                        if any(s in str(r.get("state", "")).lower() for s in STATES)]
                say(f"- {len(rows):,} rows; columns: {cols}")
                dates = sorted({str(r.get('date', '')) for r in rows if r.get('date')})
                if dates:
                    say(f"- dates: {dates[0]} .. {dates[-1]} ({len(dates)} distinct)")
                say(f"- rows in KL / Selangor / Putrajaya / Johor: {len(ours):,}")
                for key in ("district", "parlimen", "dun"):
                    names = sorted({r[key] for r in ours if r.get(key)})
                    if names:
                        say(f"- {key}s: {len(names)} -- e.g. {names[:8]}")
                for r in ours[:3]:
                    say(f"  - `{short(r, 220)}`")
        say()
        time.sleep(DOSM_PAUSE)

# --------------------------------------------------------------- Part J ----
J_CODES = ["32-16", "31332-1", "835-14", "30946-1", "14523-4", "30635-1", "31100-1", "30727-1"]
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
J_TAGS = [("rail station", 'nwr["railway"="station"]'), ("school", 'nwr["amenity"="school"]'),
          ("hospital / clinic", 'nwr["amenity"~"^(hospital|clinic)$"]'), ("mall", 'nwr["shop"="mall"]'),
          ("park", 'nwr["leisure"="park"]'), ("supermarket", 'nwr["shop"="supermarket"]')]
INFOBANJIR = ["https://publicinfobanjir.water.gov.my/",
              "https://publicinfobanjir.water.gov.my/aras-air/data-paras-air/?state=JHR&lang=en",
              "https://publicinfobanjir.water.gov.my/hujan/data-hujan/?state=JHR&lang=en"]


def j_browser(url, wait_ms=9000):
    """Open a page in Chromium; list every request it makes (the data it
    loads), with status and size for JSON/tiles."""
    from playwright.sync_api import sync_playwright
    seen = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        def on_resp(r):
            ct = r.headers.get("content-type", "")
            if any(w in ct for w in ("json", "image/png", "protobuf", "octet", "html", "csv", "xml")) or "tile" in r.url:
                seen.append((r.status, ct.split(";")[0], r.url))
        pg.on("response", on_resp)
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(wait_ms)
            title, text = pg.title(), pg.inner_text("body")[:1500]
        except Exception as e:
            title, text = f"{type(e).__name__}: {e}", ""
        b.close()
    return title, text, seen


def part_j():
    """Location data: TEDUH coordinates, OpenStreetMap amenities near them,
    JPS Public InfoBanjir. (Climate Central taken out: see part K.)"""
    say("## Part J -- location: TEDUH coordinates, OpenStreetMap, InfoBanjir")
    pts = []
    for code in J_CODES:
        st, _, body, secs = get(f"https://teduh.kpkt.gov.my/api/projek-swasta/{code}")
        if st != 200:
            say(f"- TEDUH `{code}` -> {st}")
            continue
        flat = flatten(json.loads(body))
        geo = {k: v for k, v in flat.items() if not k.startswith("pemaju.")
               and re.search(r"(?i)(^|\.)(lat|latitude|lng|lon|longitude|koordinat\w*|lokasi|alamat\w*|poskod|mukim|daerah)$", k)}
        say(f"- TEDUH `{code}`: {short(geo, 400)}")
        lat = next((v for k, v in geo.items() if re.search(r"(?i)(^|\.)(lat|latitude)$", k) and v), None)
        lng = next((v for k, v in geo.items() if re.search(r"(?i)(^|\.)(lng|lon|longitude)$", k) and v), None)
        if lat and lng:
            pts.append((code, float(lat), float(lng)))
        time.sleep(1.1)
    say(f"- coordinates for {len(pts)} of {len(J_CODES)} codes: {pts}")
    say()
    say("### OpenStreetMap (Overpass) -- amenities within 1 km and 3 km, nearest of each")

    def overpass(ql):
        """POST the query to each public endpoint in turn; (endpoint, json) or (None, last error)."""
        err = ""
        for u in OVERPASS:
            req = Request(u, data=("data=" + quote(ql)).encode(), headers={"User-Agent": UA, "Accept": "*/*",
                          "Content-Type": "application/x-www-form-urlencoded"})
            t = time.time()
            try:
                with urlopen(req, timeout=90) as r:
                    body = r.read().decode("utf-8", "replace")
                return u, json.loads(body), time.time() - t
            except HTTPError as e:
                err = f"{u} -> {e.code} {e.read()[:200]!r}"
            except Exception as e:
                err = f"{u} -> {type(e).__name__}: {str(e)[:200]}"
            say(f"  - {err}")
        return None, err, 0

    for code, lat, lng in pts:
        parts = "".join(f'{q}(around:3000,{lat},{lng});' for _, q in J_TAGS)
        ep, js, secs = overpass(f"[out:json][timeout:60];({parts});out center tags;")
        if not ep:
            say(f"- `{code}`: no endpoint answered ({js})")
            continue
        els = js.get("elements", [])

        def dist(e):
            la = e.get("lat") or e.get("center", {}).get("lat")
            lo = e.get("lon") or e.get("center", {}).get("lon")
            if la is None:
                return 1e9
            return 6371000 * 2 * math.asin(math.sqrt(math.sin(math.radians(la - lat) / 2) ** 2 + math.cos(math.radians(lat))
                   * math.cos(math.radians(la)) * math.sin(math.radians(lo - lng) / 2) ** 2))
        line = []
        for name, q in J_TAGS:
            k, v = re.findall(r'"([^"]+)"', q)[:2]
            hit = [e for e in els if (re.match(v, e.get("tags", {}).get(k, "")) if "~" in q else e.get("tags", {}).get(k) == v)]
            d = sorted((dist(e), e.get("tags", {}).get("name", "(no name)")) for e in hit)
            line.append(f"{name}: {sum(1 for x in d if x[0] <= 1000)} / {len(d)}" + (f", nearest {d[0][1]} {d[0][0]/1000:.1f} km" if d else ""))
        say(f"- `{code}` ({lat:.4f}, {lng:.4f}) via {ep.split('/')[2]}, {secs:.1f}s, {len(els)} things: " + "; ".join(line))
        time.sleep(2)
    say()
    for u in INFOBANJIR:
        say(f"### Browser: `{u[:110]}`")
        title, text, seen = j_browser(u)
        say(f"- title: {title!r}")
        say(f"- text: {text[:700]!r}")
        hosts = collections.Counter(re.sub(r"^https?://([^/]+).*", r"\1", x[2]) for x in seen)
        say(f"- {len(seen)} data responses, hosts: {dict(hosts.most_common(8))}")
        for stt, ct, url in [x for x in seen if "json" in x[1] or "tile" in x[2] or "api" in x[2] or ".php" in x[2]][:25]:
            say(f"  - {stt} {ct} `{url[:220]}`")
        say()

# --------------------------------------------------------------- Part K ----
K_BANJIR = ["https://publicinfobanjir.water.gov.my/index.php/aras-air/data-paras-air/aras-air-data/?state={s}&district=ALL&station=ALL&lang=en",
            "https://publicinfobanjir.water.gov.my/wp-content/themes/shapely/agency/searchresultrainfall.php?state={s}&district=ALL&station=ALL&loginStatus=0&language=1"]
K_JSON = ["https://publicinfobanjir.water.gov.my/wp-content/themes/enlighten/data/latestreadingstrendabc.json",
          "https://publicinfobanjir.water.gov.my/wp-content/themes/enlighten/data/floodalertannouncement.json"]
K_PTS = [("32-16", 3.157199, 101.674417), ("31332-1", 3.133548, 101.724697), ("835-14", 1.499683, 103.813375),
         ("30946-1", 1.485694, 103.810434), ("14523-4", 1.486872, 103.838401), ("30635-1", 1.4943, 103.8029),
         ("31100-1", 1.46305, 103.768443), ("30727-1", 3.106543, 101.465555)]


def k_text(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        try:
            r = pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(4000)
            out = (r.status if r else None, pg.url, pg.inner_text("body"),
                   [a for a in pg.eval_on_selector_all("a", "els => els.map(e => e.innerText.trim() + ' -> ' + e.href)") if re.search(r"(?i)term|licen|use|legal|commercial", a)])
        except Exception as e:
            out = (None, url, f"{type(e).__name__}: {e}", [])
        b.close()
    return out


def part_k():
    """Follow-up on part J: InfoBanjir's station tables, Overpass retried
    slowly. Climate Central was tried once (8 Dec 2026) and taken out: its
    terms forbid automated extraction and commercial use without written
    permission (climatecentral.org/what-we-do/legal)."""
    say("## Part K -- location follow-up")
    say("### InfoBanjir station tables")
    for s_ in ["JHR", "SEL", "WLH"]:
        for tpl in K_BANJIR:
            u = tpl.format(s=s_)
            st, ct, body, secs = get(u, accept="text/html")
            rows = re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", body)
            cells = [[re.sub(r"<[^>]+>|\s+", " ", c).strip() for c in re.findall(r"(?s)<t[dh][^>]*>(.*?)</t[dh]>", r)] for r in rows]
            cells = [c for c in cells if any(c)]
            say(f"- {s_} `{u[:100]}` -> {st}, {len(body)} chars, {len(cells)} rows")
            for c in cells[:4] + cells[-1:]:
                say(f"  - {c[:16]}")
            time.sleep(1)
    for u in K_JSON:
        st, ct, body, secs = get(u)
        say(f"- `{u}` -> {st}, {len(body)} chars: {body[:700]}")
    say()
    say("### OpenStreetMap again, one point at a time, slowly")
    for code, lat, lng in K_PTS:
        ql = f'[out:json][timeout:50];(nwr["railway"="station"](around:3000,{lat},{lng});nwr["amenity"="school"](around:1500,{lat},{lng});nwr["shop"="mall"](around:3000,{lat},{lng}););out center tags;'
        for u in OVERPASS:
            req = Request(u, data=("data=" + quote(ql)).encode(), headers={"User-Agent": UA, "Accept": "*/*",
                          "Content-Type": "application/x-www-form-urlencoded"})
            t = time.time()
            try:
                with urlopen(req, timeout=70) as r:
                    raw = r.read().decode("utf-8", "replace")
                try:
                    els = json.loads(raw).get("elements", [])
                except ValueError:
                    say(f"  - {u.split('/')[2]}: not JSON: {raw[:160]!r}")
                    continue
                say(f"- `{code}` via {u.split('/')[2]} {time.time()-t:.1f}s: {len(els)} things; "
                    f"stations {sorted({e.get('tags', {}).get('name', '?') for e in els if e.get('tags', {}).get('railway') == 'station'})[:6]}")
                break
            except Exception as e:
                say(f"  - {u.split('/')[2]}: {type(e).__name__}: {str(e)[:120]}")
        time.sleep(5)
    say()

# --------------------------------------------------------------- Part M ----
M_CODES = ["31078-1", "31274-1", "30366-1", "13074-4", "31139-1", "31451-1"]
M_KINDS = [("rail", 'nwr["railway"="station"]', 3000), ("rail", 'nwr["public_transport"="station"]["train"="yes"]', 3000),
           ("school", 'nwr["amenity"~"^(school|kindergarten)$"]', 2000), ("college", 'nwr["amenity"~"^(college|university)$"]', 3000),
           ("health", 'nwr["amenity"~"^(hospital|clinic)$"]', 3000), ("mall", 'nwr["shop"="mall"]', 3000),
           ("grocery", 'nwr["shop"="supermarket"]', 2000), ("park", 'nwr["leisure"="park"]["name"]', 2000)]


def part_m():
    """Location data for the project-page draft: TEDUH coordinates,
    OpenStreetMap places within reach, the nearest JPS river stations.
    One MLOCDATA log line."""
    say("## Part M -- location data for the project-page draft")
    out = {"projects": {}, "stations": []}
    for code in M_CODES:
        st, _, body, _ = get(f"https://teduh.kpkt.gov.my/api/projek-swasta/{code}")
        js = json.loads(body) if st == 200 else {}
        if js.get("lat") and js.get("lng"):
            out["projects"][code] = {"lat": float(js["lat"]), "lng": float(js["lng"]), "lokasi": js.get("lokasi"), "osm": None}
        say(f"- TEDUH `{code}` -> {st}: {js.get('lat')}, {js.get('lng')}, {js.get('lokasi')}")
        time.sleep(1.1)
    for code, pr in out["projects"].items():
        lat, lng = pr["lat"], pr["lng"]
        ql = "[out:json][timeout:80];(" + "".join(f"{q}(around:{r},{lat},{lng});" for _, q, r in M_KINDS) + ");out center tags;"
        for attempt in range(3):
            got = None
            for u in OVERPASS:
                req = Request(u, data=("data=" + quote(ql)).encode(), headers={"User-Agent": UA, "Accept": "*/*",
                              "Content-Type": "application/x-www-form-urlencoded"})
                try:
                    with urlopen(req, timeout=100) as r:
                        got = json.loads(r.read().decode("utf-8", "replace"))
                    break
                except Exception as e:
                    say(f"  - `{code}` try {attempt + 1} {u.split('/')[2]}: {type(e).__name__}: {str(e)[:100]}")
            if got:
                break
            time.sleep(20)
        if not got:
            continue
        rows = []
        for e in got.get("elements", []):
            t = e.get("tags", {})
            la = e.get("lat") or e.get("center", {}).get("lat")
            lo = e.get("lon") or e.get("center", {}).get("lon")
            if la is None:
                continue
            kind = ("rail" if t.get("railway") == "station" or t.get("train") == "yes" else
                    "school" if t.get("amenity") in ("school", "kindergarten") else
                    "college" if t.get("amenity") in ("college", "university") else
                    "health" if t.get("amenity") in ("hospital", "clinic") else
                    "mall" if t.get("shop") == "mall" else "grocery" if t.get("shop") == "supermarket" else
                    "park" if t.get("leisure") == "park" else "other")
            d = 6371000 * 2 * math.asin(math.sqrt(math.sin(math.radians(la - lat) / 2) ** 2 + math.cos(math.radians(lat))
                * math.cos(math.radians(la)) * math.sin(math.radians(lo - lng) / 2) ** 2))
            rows.append([kind, t.get("name:en") or t.get("name") or "", round(d), t.get("amenity") or t.get("shop") or t.get("railway") or "",
                         t.get("station") or t.get("network") or t.get("operator") or ""])
        seen, uniq = set(), []
        for r in sorted(rows, key=lambda r: (r[0], r[2])):
            k = (r[0], r[1].lower())
            if r[1] and k in seen:
                continue
            seen.add(k)
            uniq.append(r)
        pr["osm"] = uniq
        say(f"- `{code}`: {len(uniq)} places ({collections.Counter(r[0] for r in uniq)})")
        time.sleep(5)
    st, _, body, _ = get("https://publicinfobanjir.water.gov.my/wp-content/themes/enlighten/data/latestreadingstrendabc.json")
    if st == 200:
        allst = json.loads(body)
        say(f"- InfoBanjir: {len(allst)} stations; one: {short(allst[0], 600)}")
        for code, pr in out["projects"].items():
            near = []
            for s_ in allst:
                try:
                    la, lo = float(s_["c"]), float(s_["d"])
                except (KeyError, ValueError, TypeError):
                    continue
                d = 6371000 * 2 * math.asin(math.sqrt(math.sin(math.radians(la - pr["lat"]) / 2) ** 2 + math.cos(math.radians(pr["lat"]))
                    * math.cos(math.radians(la)) * math.sin(math.radians(lo - pr["lng"]) / 2) ** 2))
                near.append((d, s_))
            near.sort(key=lambda x: x[0])
            pr["stations"] = [dict(s_, dist=round(d)) for d, s_ in near[:4]]
    print("MLOCDATA " + json.dumps(out, ensure_ascii=False, separators=(",", ":")), flush=True)
    say()

# --------------------------------------------------------------- Part N ----
N_PTS = {"31078-1": (3.152, 101.659), "31274-1": (3.170588, 101.646598), "30366-1": (3.083676, 101.698206),
         "13074-4": (3.091459, 101.698508), "31139-1": (1.538921, 103.713422)}


def part_n():
    """InfoBanjir for the project-page draft: the 3 nearest water-level and
    2 nearest rain stations to each sample project, plus the site's
    disclaimer / copyright page. One NBANJIR log line."""
    say("## Part N -- InfoBanjir stations near the sample projects, and its terms")
    st, _, body, _ = get("https://publicinfobanjir.water.gov.my/wp-content/themes/enlighten/data/latestreadingstrendabc.json")
    allst = json.loads(body) if st == 200 else []
    out = {}
    for code, (lat, lng) in N_PTS.items():
        near = []
        for s_ in allst:
            try:
                la, lo = float(s_["c"]), float(s_["d"])
            except (KeyError, ValueError, TypeError):
                continue
            d = 6371000 * 2 * math.asin(math.sqrt(math.sin(math.radians(la - lat) / 2) ** 2 + math.cos(math.radians(lat))
                * math.cos(math.radians(la)) * math.sin(math.radians(lo - lng) / 2) ** 2))
            near.append((d, s_))
        near.sort(key=lambda x: x[0])
        wl = [dict(s_, dist=round(d)) for d, s_ in near if "WL" in s_.get("i", "")][:3]
        rf = [dict(s_, dist=round(d)) for d, s_ in near if "RF" in s_.get("i", "")][:2]
        out[code] = {"wl": wl, "rf": rf}
        say(f"- `{code}`: WL {[(x['b'], x['dist'], x.get('n')) for x in wl]}; RF {[(x['b'], x['dist'], x.get('x')) for x in rf]}")
    print("NBANJIR " + json.dumps(out, ensure_ascii=False, separators=(",", ":")), flush=True)
    for u in ["https://publicinfobanjir.water.gov.my/penafian/", "https://publicinfobanjir.water.gov.my/hakcipta/",
              "https://publicinfobanjir.water.gov.my/dasar-privasi/", "https://publicinfobanjir.water.gov.my/"]:
        st, final, text, links = k_text(u)
        say(f"- `{u}` -> {st}, `{final}`, {len(text)} chars; links {links[:12]}")
        for para in [x.strip() for x in text.split("\n") if re.search(r"(?i)hak cipta|copyright|penafian|disclaimer|kebenaran|permission|komersil|commercial|guna|use", x) and len(x.strip()) > 50][:12]:
            say(f"  > {para[:700]}")
    say()


# --------------------------------------------------------------- Part O ----
GB_API = "https://www.geoboundaries.org/api/current/gbOpen/MYS/{}/"
KL_JB_BOXES = [(101.55, 2.95, 101.80, 3.30), (103.40, 1.25, 104.10, 1.75)]


def o_blob(tag, obj):
    import base64, gzip
    blob = gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
    b64 = base64.b64encode(blob).decode("ascii")
    step = 60000
    chunks = [b64[i:i + step] for i in range(0, len(b64), step)]
    say(f"- {tag}: {len(blob):,} bytes gzipped, {len(chunks)} log lines")
    for i, c in enumerate(chunks):
        print(f"{tag} {i} {len(chunks)} {c}", flush=True)


def o_in_boxes(geom):
    def pts(c):
        if c and isinstance(c[0], (int, float)):
            yield c
        else:
            for x in c:
                yield from pts(x)
    return any(b[0] <= x <= b[2] and b[1] <= y <= b[3]
               for x, y in pts(geom["coordinates"]) for b in KL_JB_BOXES)


def part_o():
    """Map draft: district (ADM2) and mukim (ADM3, KL and JB only) shapes
    from geoBoundaries with their source and licence, then TEDUH's lat/lng
    for the first code of every coded projects.csv row. MAPGEO / MAPPINS
    log lines (gzipped)."""
    import csv
    say("## Part O -- boundaries and project locations for the map draft")
    geo = {}
    for lvl in ("ADM1", "ADM2", "ADM3"):
        st, _, body, _ = get(GB_API.format(lvl))
        if st != 200:
            say(f"- geoBoundaries {lvl} -> {st} {body[:200]}")
            continue
        meta = json.loads(body)
        keep = {k: meta.get(k) for k in ("boundarySource", "boundaryLicense", "licenseDetail", "licenseSource",
                                          "boundaryYearRepresented", "sourceDataUpdateDate", "admUnitCount")}
        say(f"- geoBoundaries {lvl}: {short(keep, 600)}")
        url = meta.get("simplifiedGeometryGeoJSON") or meta.get("gjDownloadURL")
        st2, _, gj, _ = get(url, accept="*/*", timeout=120)
        if st2 != 200:
            say(f"  - download {url} -> {st2}")
            continue
        feats = json.loads(gj).get("features", [])
        if lvl == "ADM3":
            feats = [f for f in feats if o_in_boxes(f["geometry"])]
        say(f"  - {len(feats)} shapes kept: {sorted(f['properties'].get('shapeName', '') for f in feats)[:80]}")
        geo[lvl] = {"meta": keep, "features": feats}
    o_blob("MAPGEO", geo)

    rows = list(csv.DictReader(open("projects.csv", encoding="utf-8")))
    codes = sorted({r["code"].split(",")[0].strip() for r in rows if r["code"].strip()})
    pins, fails, t0 = {}, 0, time.time()
    for i, code in enumerate(codes):
        if time.time() - t0 > 30 * 60:
            say(f"- stopped at {i} of {len(codes)} (time)")
            break
        st, _, body, _ = get(f"{TEDUH}/api/projek-swasta/{code}", timeout=40)
        if st == 200:
            js = json.loads(body)
            pins[code] = [js.get("lat"), js.get("lng"), js.get("lokasi"),
                          js.get("daerah") or (js.get("daerah_projek") if isinstance(js.get("daerah_projek"), str) else None),
                          js.get("negeri") if isinstance(js.get("negeri"), str) else None]
        else:
            fails += 1
            pins[code] = None
            if st == 429:
                time.sleep(30)
        time.sleep(1.5)
    got = sum(1 for v in pins.values() if v and v[0] and v[1])
    say(f"- TEDUH: {len(pins)} codes asked, {got} with a location, {fails} failed")
    o_blob("MAPPINS", pins)
    say()


# --------------------------------------------------------------- Part P ----
def part_p():
    """Base map for the map draft: OpenStreetMap's tile server with and
    without a Referer, OpenFreeMap's terms and its tiles (CORS, no key)."""
    import html as H
    say("## Part P -- base map: OpenStreetMap tiles and OpenFreeMap")
    tile = "https://tile.openstreetmap.org/8/202/126.png"
    for ref in (None, "https://teduh.example.com/"):
        h = {"User-Agent": UA}
        if ref:
            h["Referer"] = ref
        try:
            with urlopen(Request(tile, headers=h), timeout=30) as r:
                say(f"- OSM tile, Referer {ref}: {r.status} {r.headers.get('Content-Type')} {len(r.read())} bytes")
        except HTTPError as e:
            say(f"- OSM tile, Referer {ref}: {e.code} {e.read()[:200]!r}")
        except Exception as e:
            say(f"- OSM tile, Referer {ref}: {type(e).__name__}: {e}")
    for u in ("https://openfreemap.org/", "https://openfreemap.org/tos/", "https://openfreemap.org/quick_start/"):
        st, ct, body, _ = get(u, accept="text/html")
        text = re.sub(r"\s+", " ", H.unescape(re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", body)))
        say(f"- `{u}` -> {st}, {len(text)} chars")
        say("  > " + text[:3500])
    for u in ("https://tiles.openfreemap.org/styles/liberty", "https://tiles.openfreemap.org/styles/positron"):
        req = Request(u, headers={"User-Agent": UA, "Origin": "null"})
        try:
            with urlopen(req, timeout=30) as r:
                js = json.loads(r.read())
                say(f"- `{u}` -> {r.status}, CORS {r.headers.get('Access-Control-Allow-Origin')}, sources {list(js.get('sources', {}))}, {len(js.get('layers', []))} layers")
                src = next(iter(js.get("sources", {}).values()), {})
                tj = src.get("url")
                if tj:
                    with urlopen(Request(tj, headers={"User-Agent": UA, "Origin": "null"}), timeout=30) as r2:
                        t = json.loads(r2.read())
                        say(f"  - tilejson {tj}: tiles {t.get('tiles')}, attribution {t.get('attribution')!r}, CORS {r2.headers.get('Access-Control-Allow-Origin')}")
                        tu = t.get("tiles", [""])[0].replace("{z}", "8").replace("{x}", "202").replace("{y}", "126")
                        with urlopen(Request(tu, headers={"User-Agent": UA, "Origin": "null"}), timeout=30) as r3:
                            say(f"  - tile {tu}: {r3.status} {r3.headers.get('Content-Type')} {len(r3.read())} bytes, CORS {r3.headers.get('Access-Control-Allow-Origin')}")
        except HTTPError as e:
            say(f"- `{u}` -> {e.code}")
        except Exception as e:
            say(f"- `{u}` -> {type(e).__name__}: {e}")
    say()


# --------------------------------------------------------------- Part Q ----
def part_q():
    """Opens drafts/map-draft.html as a file (as the app's preview does) in
    a real browser with the network open, and puts screenshots into the
    log as MAPSHOT lines: does OpenFreeMap's street map draw?"""
    import base64, os
    from playwright.sync_api import sync_playwright
    say("## Part Q -- the map draft in a browser, street map on")
    url = "file://" + os.path.abspath("drafts/map-draft.html")
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
        for name, vp, area in (("desk-all", (1280, 820), None), ("desk-kl", (1280, 820), "Kuala Lumpur|Setapak"),
                               ("desk-jb", (1280, 820), "Johor|Johor Bahru · Tebrau"), ("phone-kl", (390, 844), "Kuala Lumpur|Setapak")):
            pg = b.new_page(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1)
            logs, fails = [], []
            pg.on("console", lambda m: logs.append(f"{m.type}: {m.text[:200]}"))
            pg.on("pageerror", lambda e: logs.append(f"pageerror: {e}"))
            pg.on("requestfailed", lambda r: fails.append(f"{r.url[:100]} {r.failure}"))
            pg.goto(url)
            pg.wait_for_timeout(2500)
            if area:
                pg.evaluate("k => pickArea(k)", area)
            pg.wait_for_timeout(9000)
            info = pg.evaluate("() => ({tag: document.querySelector('#maptag').innerText, attr: (document.querySelector('.leaflet-control-attribution')||{}).innerText, canvas: document.querySelectorAll('.maplibregl-canvas, canvas').length})")
            say(f"- {name}: {info}; console {logs[:8]}; failed requests {fails[:6]}")
            png = pg.screenshot()
            b64 = base64.b64encode(png).decode()
            parts = [b64[i:i + 60000] for i in range(0, len(b64), 60000)]
            for i, c in enumerate(parts):
                print(f"MAPSHOT {name} {i} {len(parts)} {c}", flush=True)
            pg.close()
        b.close()
    say()


# --------------------------------------------------------------- Part R ----
def part_r():
    """DOSM income by percentile (for B40 / M40 / T20): hies_state_percentile
    and hies_malaysia_percentile, KL / Selangor / Putrajaya / Johor and
    Malaysia. One PCTDATA log line."""
    say("## Part R -- DOSM household income by percentile")
    keep = {}
    for ds in ("hies_malaysia_percentile", "hies_state_percentile"):
        st, _, body, _ = get(f"{DOSM_API}?id={ds}&limit=20000", timeout=90)
        if st != 200:
            say(f"- `{ds}` -> {st} {body[:200]}")
            continue
        rows = json.loads(body)
        say(f"- `{ds}`: {len(rows)} rows; columns {list(rows[0]) if rows else []}")
        for r in rows[:6]:
            say(f"  - `{json.dumps(r, ensure_ascii=False)}`")
        rows = [r for r in rows if r.get("state") in (None, "Malaysia", "Johor", "Selangor", "W.P. Kuala Lumpur", "W.P. Putrajaya")]
        keep[ds] = rows
        time.sleep(DOSM_PAUSE)
    print("PCTDATA " + json.dumps(keep, ensure_ascii=False, separators=(",", ":")), flush=True)
    say()


# --------------------------------------------------------------- Part S ----
GTFS = {"rapid-rail-kl": "https://api.data.gov.my/gtfs-static/prasarana?category=rapid-rail-kl",
        "ktmb": "https://api.data.gov.my/gtfs-static/ktmb"}
OVERPASS = "https://overpass-api.de/api/interpreter"
RAIL_BOXES = {"Klang Valley": (2.75, 101.30, 3.35, 101.90), "Johor Bahru": (1.25, 103.40, 1.80, 104.10)}


def part_s():
    """Map: can we draw LRT / MRT / KTM lines and stations ourselves?"""
    import base64, csv, gzip, io, zipfile
    say("## Part S -- rail lines for the map")
    keep = {}
    for name, url in GTFS.items():
        t = time.time()
        try:
            with urlopen(Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                raw, ctype = r.read(), r.headers.get("Content-Type", "?")
        except Exception as e:
            say(f"- `{name}` -> {type(e).__name__}: {e}")
            continue
        say(f"### {name}: {len(raw):,} bytes, {ctype}, {time.time() - t:.1f}s")
        try:
            z = zipfile.ZipFile(io.BytesIO(raw))
        except Exception as e:
            say(f"- not a zip: {e}; starts `{raw[:200]!r}`")
            continue
        tables = {}
        for info in z.infolist():
            if info.filename.startswith("__MACOSX") or not info.filename.endswith(".txt"):
                continue
            rows = list(csv.DictReader(io.StringIO(z.read(info).decode("utf-8-sig", "replace"), newline="")))
            tables[info.filename] = rows
            say(f"- `{info.filename}`: {len(rows):,} rows; columns {list(rows[0]) if rows else []}")
        for f in ("agency.txt", "feed_info.txt"):
            for r in tables.get(f, [])[:3]:
                say(f"  - {f}: `{json.dumps(r, ensure_ascii=False)}`")
        trips = tables.get("trips.txt", [])
        shapes = collections.Counter(r.get("shape_id") for r in tables.get("shapes.txt", []))
        for r in tables.get("routes.txt", []):
            used = sorted({x.get("shape_id") for x in trips if x.get("route_id") == r.get("route_id")} - {None, ""})
            say(f"- route `{r.get('route_id')}` {r.get('route_short_name')!r} {r.get('route_long_name')!r} "
                f"type {r.get('route_type')} colour {r.get('route_color')!r}; "
                f"{len(used)} shapes ({', '.join(f'{u}: {shapes.get(u, 0)} pts' for u in used[:4])})")
        stops = tables.get("stops.txt", [])
        for r in stops[:2]:
            say(f"  - stops.txt: `{short(json.dumps(r, ensure_ascii=False), 300)}`")
        for r in tables.get("routes.txt", [])[:8]:
            say(f"  - routes.txt: `{json.dumps(r, ensure_ascii=False)}`")
        say(f"- stations: {len(stops)}; e.g. " + "; ".join(f"{r.get('stop_name')} ({r.get('stop_lat')}, {r.get('stop_lon')})" for r in stops[:5]))
        keep[name] = {k: tables.get(k, []) for k in ("agency.txt", "feed_info.txt", "routes.txt", "stops.txt", "shapes.txt")}
        keep[name]["trips"] = sorted({(x.get("route_id"), x.get("direction_id"), x.get("shape_id")) for x in trips})
        say()
    for area, (s_, w, n, e) in RAIL_BOXES.items():
        q = f'[out:json][timeout:90];way["railway"="construction"]({s_},{w},{n},{e});out tags geom;'
        st, _, body, secs = get(OVERPASS + "?data=" + quote(q), timeout=120)
        if st != 200:
            say(f"- OpenStreetMap, {area}, under construction -> {st} {body[:200]}")
            continue
        ways = json.loads(body).get("elements", [])
        km = collections.Counter()
        for w_ in ways:
            g = w_.get("geometry") or []
            d = sum(math.hypot((b["lat"] - a["lat"]) * 111.0, (b["lon"] - a["lon"]) * 111.0 * math.cos(math.radians(a["lat"])))
                    for a, b in zip(g, g[1:]))
            tg = w_.get("tags", {})
            km[(tg.get("construction", "?"), tg.get("name") or tg.get("ref") or "(no name)")] += d
        say(f"- OpenStreetMap, {area}: {len(ways)} railway ways under construction ({secs:.1f}s)")
        for (kind, nm), d in km.most_common(15):
            say(f"  - {kind}: {nm} -- {d:.1f} km")
        keep["osm-construction-" + area] = ways
        time.sleep(2)
    blob = base64.b64encode(gzip.compress(json.dumps(keep, ensure_ascii=False, separators=(",", ":")).encode())).decode()
    print("RAILDATA " + blob, flush=True)
    say(f"- RAILDATA log line: {len(blob):,} characters")
    say()


# --------------------------------------------------------------- Part T ----
# From the cloud session on 21 Dec 2026, Bank Negara's Cloudflare answered
# "you have been blocked"; the Crawl4AI connector fetched the same pages. Does
# a plain download from GitHub work, the way a daily step would make it? One
# request each, no retries, and a user agent that says who we are.
T_UA = "Mozilla/5.0 (compatible; teduh-tracker)"
BNM_CSV = "https://data.bnm.gov.my/dataset/loans_purpose_monthly.csv"
BNM_XLSX = "https://data.bnm.gov.my/file/mhs/2026-10/1.12.xlsx"
BNM_SITE = "https://www.bnm.gov.my/publications/mhs"
BNM_API = "https://api.bnm.gov.my/public/opr"
NAPIC_LIST = "https://napic.jpph.gov.my/ms/latest-archives"
NAPIC_FILE = ("https://napic.jpph.gov.my/storage/app/media//3-penerbitan/Shahrul/"
              "Bahagian Inventori Harta Tanah/Laporan Jadual Status Harta Tanah/Q3 2026/"
              "Jadual Status Pasaran Harta Tanah Q3 2026_v1.xls")


def fetch_bytes(url, accept="*/*", timeout=90):
    """Return (status, content type, body bytes, seconds) without raising."""
    req = Request(quote(url, safe=":/?&=%"), headers={"User-Agent": T_UA, "Accept": accept})
    t = time.time()
    try:
        with urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", "?"), r.read(), time.time() - t
    except HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, (e.headers or {}).get("Content-Type", "?"), body, time.time() - t
    except (URLError, TimeoutError, OSError) as e:
        return None, "?", f"{type(e).__name__}: {e}".encode(), time.time() - t


def notice(title, msg):
    msg = msg.replace("%", "%25").replace("\r", "").replace("\n", " ")
    print(f"::notice title={title}::{msg}", flush=True)


def what_came(body):
    text = body[:4000].decode("utf-8", "replace")
    low = text.lower()
    if "cloudflare" in low and any(w in low for w in ("blocked", "attention required", "just a moment")):
        return "Cloudflare block or challenge page"
    return "starts: " + re.sub(r"\s+", " ", text)[:140]


def t_report(title, url, res, verdict):
    st, ct, body, secs = res
    line = f"{st}, {len(body):,} bytes, {ct}, {secs:.1f}s -- {verdict}"
    say(f"- {title} `{url}` -> **{line}**")
    notice(title, line)


def part_t():
    say("## Part T -- Bank Negara and NAPIC, plain downloads from GitHub")
    res = fetch_bytes(BNM_CSV, accept="text/csv,*/*")
    st, _, body, _ = res
    if st == 200 and body.startswith(b"date,"):
        rows = [r for r in csv.DictReader(io.StringIO(body.decode("utf-8", "replace")))
                if r.get("institution") == "banking_system"]
        last = max(r["date"] for r in rows)
        val = {(r["purpose"], k): float(r[k] or 0) for r in rows if r["date"] == last
               for k in ("applied", "approved")}
        ap = val[("residential_property", "applied")] + val[("non_residential_property", "applied")]
        ok = val[("residential_property", "approved")] + val[("non_residential_property", "approved")]
        verdict = (f"the real CSV, newest month {last}: property loans applied RM{ap / 1e9:.1f}bn, "
                   f"approved RM{ok / 1e9:.1f}bn, approval rate {100 * ok / ap:.1f}%")
    else:
        verdict = what_came(body)
    t_report("BNM loans CSV", BNM_CSV, res, verdict)
    time.sleep(2)

    res = fetch_bytes(BNM_XLSX)
    t_report("BNM table 1.12 (Excel)", BNM_XLSX, res,
             "a real Excel file" if res[2][:2] == b"PK" else what_came(res[2]))
    time.sleep(2)

    res = fetch_bytes(BNM_SITE, accept="text/html")
    ok = res[0] == 200 and b"Monthly Highlights" in res[2]
    t_report("BNM website", BNM_SITE, res, "the real page" if ok else what_came(res[2]))
    time.sleep(2)

    res = fetch_bytes(BNM_API, accept="application/vnd.BNM.API.v1+json")
    t_report("BNM API (OPR)", BNM_API, res,
             "JSON: " + res[2][:120].decode("utf-8", "replace") if res[2][:1] in (b"{", b"[") else what_came(res[2]))
    time.sleep(2)

    res = fetch_bytes(NAPIC_LIST, accept="application/json")
    try:
        items = json.loads(res[2])
        verdict = f"{len(items)} publications, newest listed: {items[0].get('title')!r}"
    except Exception:
        verdict = what_came(res[2])
    t_report("NAPIC publication list", NAPIC_LIST, res, verdict)
    time.sleep(2)

    res = fetch_bytes(NAPIC_FILE)
    t_report("NAPIC status table Q3 2026", NAPIC_FILE, res,
             "a real Excel file" if res[2][:4] == bytes.fromhex("d0cf11e0") else what_came(res[2]))
    say()


def main():
    report = sys.argv[1] if len(sys.argv) > 1 else "report.md"
    say("# Data-source probe -- KL, Klang Valley and Johor")
    say(time.strftime("Run at %Y-%m-%d %H:%M UTC", time.gmtime()))
    say()
    only = sys.argv[2].lower() if len(sys.argv) > 2 else "abc"
    for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h, part_i, part_j, part_k, part_m, part_n, part_o, part_p, part_q, part_r, part_s, part_t):
        if part.__name__[-1] not in only:
            continue
        try:
            part()
        except Exception as e:
            say(f"**{part.__name__} stopped:** {type(e).__name__}: {e}")
            say()
    open(report, "w", encoding="utf-8").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
