"""NAPIC market data: recorded home sales, and which of her projects they belong to.

Agreed with her 8 Dec 2026 (draft drafts/napic-draft.html):
- NAPIC (JPPH) is about areas, so it has its own page on the site, "Market",
  next to Analysis. Nothing here touches projects.csv, the Excel trackers or
  the PDFs.
- A tracked project is linked to a NAPIC development only when she confirms
  it. The candidates come from her name and TEDUH's registered name, and each
  shows the checks it passes or fails; nothing is linked on a guess.

The source is NAPIC's open-data Tableau Public workbook (a .twbx with a
.hyper extract inside). Only Kuala Lumpur, Selangor, Putrajaya and Johor are
kept, residential sales plus serviced apartments and SOHOs (which NAPIC files
under Commercial). Road names are dropped.

What it writes (all in data/):
  napic_market.json   the Market page: areas, quarterly medians, per-period
                      figures by home type, developments per area
  napic_schemes.csv   one row per NAPIC development, used to find candidates
  napic_source.json   what was read and when, and the file's HTTP stamp, so
                      the daily check only downloads when NAPIC changes it

Her answers are files in data/napic_resolved/<id>, made on GitHub's new-file
page from the site's buttons (like Resolve). Each file holds the match itself
-- answer, tracker, project, NAPIC name, district -- so a confirmed match
survives any later change to how candidates are found.

Known limit (seen 8 Dec 2026): the file holds about a quarter as many sales
per quarter from Q4 2024 on, in every state. Prices still look sound; the
number of sales is not a trend. The page says so.

  python scripts/napic.py check            exit 0 if NAPIC's file changed (or never read), 1 if not
  python scripts/napic.py update [--force] download, rebuild the data files
  python scripts/napic.py update --rows F  rebuild from a JSON dump {"cols", "rows"} (testing)
"""
import csv
import collections
import hashlib
import io
import json
import os
import re
import statistics
import sys
import tempfile
import time
import zipfile
from urllib.request import Request, urlopen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
MARKET = os.path.join(DATA, "napic_market.json")
SCHEMES = os.path.join(DATA, "napic_schemes.csv")
SOURCE = os.path.join(DATA, "napic_source.json")
RESOLVED = os.path.join(DATA, "napic_resolved")
SOURCE_URL = "https://public.tableau.com/workbooks/NewPublishOpenDataMei2024.twb"
UA = "Mozilla/5.0 (compatible; teduh-tracker)"

COLS = ["State", "District", "Mukim", "Sector", "Scheme Name/Area", "Property Type",
        "Valued Floor", "Transaction Date", "Land Area", "Main Floor Area",
        "Transaction Price", "Tenure"]
STATES = {"wp kuala lumpur": "Kuala Lumpur", "selangor": "Selangor",
          "wp putrajaya": "Putrajaya", "johor": "Johor"}
STATE_ORDER = ["Kuala Lumpur", "Selangor", "Putrajaya", "Johor"]
SQFT = 10.7639
HIGH = {"Condominium/Apartment", "Serviced Apartment", "SOHO/SOFO/SOVO", "Flat"}
LOW = {"Low-Cost Flat", "Low-Cost House"}
BUCKETS = ["all", "high", "landed", "low"]
SCHEME_FIELDS = ["state", "district", "area", "scheme", "sales", "first", "last", "high_share",
                 "median_price", "median_psf", "latest_sales", "latest_median_price", "latest_median_psf"]


# ------------------------------------------------------------------ fetch ----
def remote_stamp():
    """NAPIC's file as the server describes it, without downloading it."""
    req = Request(SOURCE_URL, method="HEAD", headers={"User-Agent": UA})
    with urlopen(req, timeout=60) as r:
        h = r.headers
        return {"length": h.get("Content-Length") or "", "modified": h.get("Last-Modified") or "",
                "etag": h.get("ETag") or ""}


def load_source():
    try:
        with open(SOURCE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def changed(max_days=30):
    """True when NAPIC's file differs from the one last read, none was read,
    or the last full read is older than max_days. Tableau Public stamps the
    file with the time of each request and an ETag of "0" (seen 8 Dec 2026),
    so only the size says anything; the monthly re-read covers a change that
    keeps the same size."""
    src = load_source()
    old = (src.get("stamp") or {}).get("length") or ""
    new = remote_stamp()
    try:
        age = (time.time() - time.mktime(time.strptime(src.get("read") or "", "%Y-%m-%d"))) / 86400
    except ValueError:
        age = None
    return (not old or new["length"] != old or age is None or age >= max_days), new


def fetch_rows():
    """Every home sale in the four states, straight from the workbook's extract."""
    from tableauhyperapi import HyperProcess, Telemetry, Connection   # installed only when needed
    data = urlopen(Request(SOURCE_URL, headers={"User-Agent": UA}), timeout=300).read()
    zf = zipfile.ZipFile(io.BytesIO(data))
    name = [i.filename for i in zf.infolist() if i.filename.endswith(".hyper")][0]
    path = zf.extract(name, tempfile.mkdtemp())
    sel = ", ".join('"' + c + '"' for c in COLS)
    with HyperProcess(telemetry=Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hp:
        with Connection(endpoint=hp.endpoint, database=path) as conn:
            rows = conn.execute_list_query(
                f'SELECT {sel} FROM "Extract"."Extract" WHERE LOWER(TRIM("State")) IN '
                "('wp kuala lumpur', 'selangor', 'wp putrajaya', 'johor') "
                "AND (\"Sector\" = 'Residential' OR \"Property Type\" ILIKE '%serviced%' "
                "OR \"Property Type\" ILIKE '%soho%')")
    return [[("" if v is None else str(v).strip()) for v in r] for r in rows], len(data)


# ------------------------------------------------------------- aggregate ----
def bucket(t):
    return "low" if t in LOW else "high" if t in HIGH else "landed"


def quarter(d):
    return f"{d[:4]} Q{(int(d[5:7]) - 1) // 3 + 1}"


def area_of(state, district, mukim):
    """KL and Johor Bahru by mukim, everything else by district."""
    if state == "Kuala Lumpur":
        m = re.sub(r"(?i)^mukim\s+", "", mukim).strip().title()
        return "KL City Centre" if m == "Kuala Lumpur Town Centre" else m
    if state == "Johor" and district == "Johor Bahru":
        return "Johor Bahru · " + mukim.strip().title()
    return district


def top(xs):
    """The commonest value; ties go to the first alphabetically, so a re-read
    of the same file writes the same bytes."""
    c = collections.Counter(xs)
    return min(c, key=lambda v: (-c[v], v))


def med(xs):
    return round(statistics.median(xs)) if xs else None


def pct(xs, k):
    if len(xs) < 4:
        return None
    xs = sorted(xs)
    return round(xs[int(round((len(xs) - 1) * k))])


def sales_of(rows):
    out = []
    for r in rows:
        st = STATES.get(r[0].strip().lower())
        try:
            price = float(r[10])
        except ValueError:
            continue
        if not st or price < 10000 or not re.match(r"\d{4}-\d{2}-\d{2}", r[7]):
            continue
        district = re.sub(r"\s+", " ", r[1]).strip().title()
        mfa = float(r[9]) if r[9] else 0.0
        la = float(r[8]) if r[8] else 0.0
        size = mfa if mfa > 0 else la        # landed: built-up; strata: the unit's own area
        psf = price / (size * SQFT) if size >= 20 else None
        if psf is not None and not 30 <= psf <= 6000:
            psf = None
        out.append(dict(st=st, dist=district, ar=area_of(st, district, r[2]), b=bucket(r[5]), t=r[5],
                        s=re.sub(r"\s+", " ", r[4]).strip().upper(), q=quarter(r[7]), d=r[7][:10],
                        p=price, psf=psf, ten=r[11]))
    return out


def build(rows):
    """(market, schemes) from raw rows."""
    sales = sales_of(rows)
    qs = sorted({s["q"] for s in sales})
    latest = qs[-4:]
    years = sorted({q[:4] for q in qs}, reverse=True)
    if latest and latest[0].endswith("Q1"):
        years = years[1:]          # the latest four quarters are already that whole year
    def ylabel(y):
        have = [q for q in qs if q.startswith(y)]
        return y if len(have) == 4 else f"{y} ({have[0][-2:]}–{have[-1][-2:]})"
    periods = [("latest", f"Latest 4 quarters ({latest[0]} – {latest[-1]})", set(latest))] + \
              [(y, ylabel(y), {f"{y} Q{i}" for i in range(1, 5)}) for y in years]
    counts = collections.Counter(s["ar"] for s in sales)
    areas = collections.OrderedDict()
    for st in STATE_ORDER:
        areas[st] = sorted({s["ar"] for s in sales if s["st"] == st}, key=lambda a: (-counts[a], a))
    groups = collections.defaultdict(list)
    for s in sales:
        groups[(s["st"], "*")].append(s)
        groups[(s["st"], s["ar"])].append(s)
    market = {"quarters": qs, "periods": [[k, label] for k, label, _ in periods], "areas": areas,
              "stats": {}, "schemes": {}, "newest": max(s["d"] for s in sales), "sales": len(sales)}
    for (st, ar), ss in sorted(groups.items(), key=lambda g: g[0]):
        key = st + "|" + ar
        o = {}
        for b in BUCKETS:
            sb = [s for s in ss if b == "all" or s["b"] == b]
            if not sb:
                continue
            byq = collections.defaultdict(list)
            for s in sb:
                byq[s["q"]].append(s)
            trend = [[len(byq[q]), med([s["psf"] for s in byq[q] if s["psf"]]), med([s["p"] for s in byq[q]])] for q in qs]
            per = {}
            for pk, _, pq in periods:
                ps = [s for s in sb if s["q"] in pq]
                if not ps:
                    continue
                pr = [s["p"] for s in ps]
                ty = collections.defaultdict(list)
                for s in ps:
                    ty[s["t"]].append(s)
                per[pk] = {"n": len(ps), "p": med(pr), "psf": med([s["psf"] for s in ps if s["psf"]]),
                           "p25": pct(pr, .25), "p75": pct(pr, .75),
                           "types": sorted([[t, len(v), med([x["p"] for x in v]), med([x["psf"] for x in v if x["psf"]])]
                                            for t, v in ty.items()], key=lambda x: (-x[1], x[0]))}
            o[b] = {"trend": trend, "per": per}
        market["stats"][key] = o
        if ar == "*":
            continue
        sc = collections.defaultdict(list)
        for s in ss:
            sc[(s["s"], s["b"])].append(s)
        rows_ = []
        for (name, b), v in sc.items():
            if len(v) < 2 or not name or name in ("NONE", "-"):
                continue
            per = {}
            for pk, _, pq in periods:
                pv = [x for x in v if x["q"] in pq]
                if pv:
                    per[pk] = [len(pv), med([x["p"] for x in pv]), med([x["psf"] for x in pv if x["psf"]])]
            rows_.append([name, b, top(x["t"] for x in v), top(x["ten"] for x in v)[:1],
                          max(x["d"] for x in v), per])
        market["schemes"][key] = sorted(rows_, key=lambda r: (r[0], r[1]))
    # Whole districts (Johor Bahru, KL and Putrajaya included), for the income
    # section: DOSM gives household income by district, never by mukim.
    dist = collections.defaultdict(list)
    for s in sales:
        dist[s["st"] + "|" + s["dist"]].append(s)
    market["districts"] = {}
    for k in sorted(dist):
        o = {}
        for b in BUCKETS:
            sb = [s for s in dist[k] if b == "all" or s["b"] == b]
            per = {pk: [len(ps), med([s["p"] for s in ps])] for pk, _, pq in periods
                   for ps in [[s for s in sb if s["q"] in pq]] if ps}
            if per:
                o[b] = per
        market["districts"][k] = o
    # One row per development, whatever its home types, for finding her projects.
    dev = collections.defaultdict(list)
    for s in sales:
        dev[(s["st"], s["dist"], s["ar"], s["s"])].append(s)
    schemes = []
    for (st, dist, ar, name), v in sorted(dev.items()):
        if not name or name in ("NONE", "-"):
            continue
        lv = [x for x in v if x["q"] in set(latest)]
        schemes.append({"state": st, "district": dist, "area": ar, "scheme": name, "sales": len(v),
                        "first": min(x["d"] for x in v), "last": max(x["d"] for x in v),
                        "high_share": round(sum(1 for x in v if x["b"] == "high" or x["t"] == "Low-Cost Flat") / len(v), 2),
                        "median_price": med([x["p"] for x in v]), "median_psf": med([x["psf"] for x in v if x["psf"]]) or "",
                        "latest_sales": len(lv), "latest_median_price": med([x["p"] for x in lv]) or "",
                        "latest_median_psf": med([x["psf"] for x in lv if x["psf"]]) or ""})
    return market, schemes


def save(market, schemes, stamp, nbytes):
    with open(MARKET, "w", encoding="utf-8") as f:
        json.dump(market, f, ensure_ascii=False, separators=(",", ":"))
    with open(SCHEMES, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SCHEME_FIELDS)
        w.writeheader()
        w.writerows(schemes)
    with open(SOURCE, "w", encoding="utf-8") as f:
        json.dump({"url": SOURCE_URL, "read": time.strftime("%Y-%m-%d", time.gmtime()), "bytes": nbytes,
                   "stamp": stamp, "sales": market["sales"], "newest": market["newest"],
                   "first_quarter": market["quarters"][0], "last_quarter": market["quarters"][-1]}, f, indent=1)
        f.write("\n")


def load_schemes(path=SCHEMES):
    try:
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


# -------------------------------------------------------------- matching ----
EXPAND = {"TMN": "TAMAN", "BDR": "BANDAR", "PSRN": "PANGSAPURI", "KONDO": "KONDOMINIUM",
          "RES": "RESIDENSI", "RESIDENCE": "RESIDENSI", "RESIDENCES": "RESIDENSI", "JLN": "JALAN",
          "SG": "SUNGAI", "BKT": "BUKIT", "KG": "KAMPUNG", "SRI": "SERI", "APT": "APARTMENT",
          "APARTMENTS": "APARTMENT", "SUITE": "SUITES", "TOWERS": "TOWER", "HEIGHT": "HEIGHTS",
          "GARDEN": "GARDENS", "PARKS": "PARK"}
# Words that say what kind of building it is, not which one. Place words
# (INDAH, PERDANA, JAYA...) are NOT here: "Bestari Indah" and "Bestari
# Perdana" are different places. Phase numbers are kept too: MHP3 must not
# match "MH Platinum 2".
GENERIC = {"RESIDENSI", "TAMAN", "BANDAR", "PANGSAPURI", "KONDOMINIUM", "APARTMENT", "SERVIS", "SERVICED",
           "SUITES", "THE", "AT", "DI", "DAN", "AND", "OF", "FASA", "PHASE", "BLOK", "BLOCK",
           "SOHO", "SOFO", "SOVO", "CONDOMINIUM", "CONDO", "HOMES", "HOME", "PARCEL",
           "PERUMAHAN", "SKIM", "PROJEK", "RUMAH", "TERES", "KEDIAMAN", "TINGKAT",
           "SDN", "BHD", "LOT", "PT", "MUKIM", "MK", "DAERAH", "UNIT", "UNITS", "TYPE", "JENIS", "TR"}
ROMAN = {"I": "1", "II": "2", "III": "3", "IV": "4", "V": "5", "VI": "6"}
HIGH_TEDUH = {"Rumah Pangsa/Kondo", "Pangsapuri Servis", "Pangsapuri Suite", "Soho", "Suite Homes"}


def words(s):
    s = (s or "").upper().replace("&", " AND ").replace("'", "").replace("’", "").replace("-", " ")
    s = re.sub(r"\(.*?\)", " ", s)
    return [EXPAND.get(t, t) for t in re.findall(r"[A-Z0-9]+", s)]


def key(s):
    return frozenset(ROMAN.get(t, t) for t in words(s)
                     if t not in GENERIC and (len(t) > 1 or t.isdigit() or t in ROMAN))


def scheme_keys(name):
    """Keys for the whole name (and bracketed aliases), and for its parts."""
    alias = re.findall(r"\((.*?)\)", name)
    whole = [k for k in (key(v) for v in [name] + alias) if k]
    parts = [k for k in (key(v) for v in re.split(r"\s+@\s+|,|\s+-\s+", name) if v.strip()) if k]
    return whole, parts


def state_of(s):
    s = (s or "").lower()
    return ("Kuala Lumpur" if "kuala lumpur" in s else "Putrajaya" if "putrajaya" in s
            else "Selangor" if "selangor" in s else "Johor" if "johor" in s else None)


def cand_id(tracker, project, scheme, district):
    return hashlib.sha1("|".join([tracker, project, scheme, district]).encode("utf-8")).hexdigest()[:12]


def fmt_date(iso):
    return ".".join(reversed(iso.split("-"))) if iso else ""


def candidates(projects, index, unit_types, schemes):
    """Possible NAPIC developments for each tracked project, with the checks
    each passes. projects: projects.csv rows; index: code -> projects_index
    row; unit_types: code -> set of TEDUH unit types; schemes: napic_schemes rows."""
    prepared = []
    for s in schemes:
        whole, parts = scheme_keys(s["scheme"])
        prepared.append((s, whole, parts))
    by_state = collections.defaultdict(list)
    for t in prepared:
        by_state[t[0]["state"]].append(t)
    out, seen = [], set()
    for p in projects:
        codes = [c.strip() for c in (p.get("code") or "").split(",") if c.strip()]
        if not codes or (p["tracker"], p["project"]) in seen:
            continue
        seen.add((p["tracker"], p["project"]))
        ix = [index[c] for c in codes if c in index]
        st = next((state_of(i.get("negeri")) for i in ix if state_of(i.get("negeri"))), None)
        if not st:
            continue
        dist = next((i["daerah"].strip().title() for i in ix if (i.get("daerah") or "").strip() not in ("", "-")), "")
        reg = sorted({i["projek_nama"].strip().upper() for i in ix if (i.get("projek_nama") or "").strip()})
        ts = set().union(*[unit_types.get(c, set()) for c in codes])
        phigh = (len(ts & HIGH_TEDUH) / len(ts)) if ts else None
        units = int(re.sub(r"\D", "", p.get("total_units") or "") or 0)
        apdl = (p.get("apdl") or "")[:10]
        names = [("your name", p["project"]), ("your name", p["project"].split("@")[0])] + \
                [("TEDUH's registered name", n) for n in reg] + \
                [("TEDUH's registered name", a) for n in reg for a in re.findall(r"\((.*?)\)", n)]
        best = {}
        for src, n in names:
            nk = key(n)
            if not nk:
                continue
            for s, whole, parts in by_state[st]:
                if any(sk == nk for sk in whole) and (len(nk) >= 2 or len(next(iter(nk))) >= 6):
                    how = "same name"
                elif any(sk == nk or (len(nk) >= 2 and nk <= sk) or (len(nk) == 1 and nk <= sk and len(sk) <= 2)
                         for sk in whole + parts):
                    how = "all words"
                else:
                    continue
                score = 2 if how == "same name" else 1
                ticks = [[True, ("Same name as " if how == "same name" else "All the words of ") + src
                          + " “" + n.strip() + "”"]]
                if dist:
                    ok = s["district"].lower() == dist.lower()
                    score += 1 if ok else -2
                    ticks.append([ok, f"Same district ({dist})" if ok else
                                  f"Different district: TEDUH {dist}, NAPIC {s['district']}"])
                hs = float(s["high_share"] or 0)
                if phigh is not None:
                    kind = lambda h: "high-rise" if h >= .5 else "landed"
                    ok = (phigh >= .5) == (hs >= .5)
                    score += 1 if ok else -2
                    ticks.append([ok, f"Same kind of home ({kind(phigh)})" if ok else
                                  f"Different kind of home: TEDUH {kind(phigh)}, NAPIC {kind(hs)}"])
                if apdl:
                    ok = s["first"] >= apdl
                    score += 0 if ok else -2
                    ticks.append([ok, f"First NAPIC sale on record {fmt_date(s['first'])}, after the APDL date {fmt_date(apdl)}"
                                  if ok else f"NAPIC has sales from {fmt_date(s['first'])}, before the APDL date "
                                  f"{fmt_date(apdl)}: probably an older phase or the whole township"])
                n_sales = int(s["sales"])
                if units:
                    ok = n_sales <= units
                    score += 0 if ok else -2
                    ticks.append([ok, f"{n_sales:,} NAPIC sales, within the project's {units:,} units" if ok else
                                  f"{n_sales:,} NAPIC sales, more than the project's {units:,} units: probably the whole township"])
                k = (s["scheme"], s["district"])
                if k not in best or best[k]["score"] < score:
                    best[k] = {"id": cand_id(p["tracker"], p["project"], s["scheme"], s["district"]),
                               "score": score, "napic": s["scheme"], "district": s["district"], "area": s["area"],
                               "sales": n_sales, "first": s["first"], "last": s["last"],
                               "median_price": int(s["median_price"] or 0) or None,
                               "allpass": how == "same name" and all(t[0] for t in ticks), "ticks": ticks}
        cands = [c for c in sorted(best.values(), key=lambda c: (-c["score"], -c["sales"])) if c["score"] >= 2][:3]
        if cands:
            out.append({"tracker": p["tracker"], "project": p["project"], "codes": ",".join(codes),
                        "registered": reg, "district": dist, "state": st, "candidates": cands})
    return out


# --------------------------------------------------------------- answers ----
def read_answers(folder=RESOLVED):
    """id -> {answer, tracker, project, napic, district}. A file is 'accept' or
    'dismiss' on its first line, then key=value lines describing the match."""
    out = {}
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name.startswith(".") or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            lines = [l.strip() for l in f.read().splitlines() if l.strip()]
        if not lines or lines[0].lower() not in ("accept", "dismiss"):
            continue
        rec = {"answer": lines[0].lower()}
        for l in lines[1:]:
            if "=" in l:
                k, v = l.split("=", 1)
                rec[k.strip()] = v.strip()
        out[name] = rec
    return out


def answer_text(answer, tracker, project, napic, district):
    return f"{answer}\ntracker={tracker}\nproject={project}\nnapic={napic}\ndistrict={district}\n"


def page_data(projects, index, unit_types, schemes=None, answers=None, labels=None):
    """What the Market page needs beyond napic_market.json: the candidates
    still to answer and her confirmed matches with their NAPIC figures."""
    schemes = load_schemes() if schemes is None else schemes
    answers = read_answers() if answers is None else answers
    labels = labels or {}
    if not schemes:
        return {"toConfirm": [], "confirmed": []}
    cands = candidates(projects, index, unit_types, schemes)
    sch = {(s["scheme"], s["district"]): s for s in schemes}
    tracked = {(p["tracker"], p["project"]) for p in projects}
    confirmed = []
    for aid, a in answers.items():
        if a["answer"] != "accept" or (a.get("tracker"), a.get("project")) not in tracked:
            continue
        s = sch.get((a.get("napic"), a.get("district")))
        if not s:
            continue
        confirmed.append({"id": aid, "tracker": a["tracker"], "tlabel": labels.get(a["tracker"], a["tracker"]),
                          "project": a["project"], "napic": s["scheme"], "district": s["district"], "area": s["area"],
                          "state": s["state"], "sales": int(s["sales"]), "first": s["first"], "last": s["last"],
                          "median_price": int(s["median_price"] or 0) or None,
                          "median_psf": int(s["median_psf"] or 0) or None,
                          "latest_sales": int(s["latest_sales"] or 0),
                          "latest_median_price": int(s["latest_median_price"] or 0) or None,
                          "latest_median_psf": int(s["latest_median_psf"] or 0) or None})
    todo = []
    for c in cands:
        left = [x for x in c["candidates"] if x["id"] not in answers]
        if left:
            c = dict(c, candidates=left, tlabel=labels.get(c["tracker"], c["tracker"]))
            todo.append(c)
    confirmed.sort(key=lambda r: (r["tlabel"], r["project"]))
    return {"toConfirm": todo, "confirmed": confirmed}


# ------------------------------------------------------------------ main ----
def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "check":
        try:
            ch, stamp = changed()
        except Exception as e:          # noqa: BLE001 -- a failed check must not cost the morning run
            print(f"NAPIC check failed: {type(e).__name__}: {e}")
            return 1
        print("NAPIC's file has changed (or was never read): " + json.dumps(stamp) if ch
              else "NAPIC's file is unchanged.")
        return 0 if ch else 1
    if cmd == "update":
        if "--rows" in argv:
            with open(argv[argv.index("--rows") + 1], encoding="utf-8") as f:
                rows = json.load(f)["rows"]
            stamp, nbytes = load_source().get("stamp") or {}, load_source().get("bytes") or 0
        else:
            stamp = remote_stamp()
            rows, nbytes = fetch_rows()
        market, schemes = build(rows)
        save(market, schemes, stamp, nbytes)
        print(f"NAPIC: {market['sales']:,} home sales, {market['quarters'][0]} to {market['quarters'][-1]}, "
              f"newest {market['newest']}; {len(schemes):,} developments.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
