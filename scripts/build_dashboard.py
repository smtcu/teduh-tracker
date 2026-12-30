#!/usr/bin/env python3
"""Build a self-contained TEDUH competitor dashboard (docs/index.html).

Reads projects.csv + data/*.csv and inlines everything as JSON, so the output is
one HTML file with no network calls, no CDN, and no build step.

Usage: python3 scripts/build_dashboard.py
"""
import csv, hashlib, json, os, re, html, sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply_prelaunch_resolutions as PR      # the find-id recipe her answers use
from watch_prelaunch import no_code_rows      # which rows Pre-launch lists
import prelaunch_images as PI                 # the picture-id recipe her "Remove" uses
import prices as PX                            # website-only price panel (8 Dec 2026)
import napic as NP                             # NAPIC market page (8 Dec 2026)
import dosm as DS                              # DOSM income on the Market page
import map_data as MD                          # the Map page (10 Dec 2026)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
MYT = timezone(timedelta(hours=8))

# Two families of tracker. The four area sheets are the ones with their own
# Excel workbook and their own Friday rhythm; every other tracker in
# projects.csv is a competitor watch, one per developer. Those are deliberately
# NOT listed here -- a fourteenth competitor should need rows in projects.csv
# and no code change at all. Its label comes from the tracker_label column, and
# failing that from the key itself.
AREA_TRACKERS = {"seputeh": "Seputeh Hills", "status13": "Klang Valley",
                 "johor": "Johor", "ukay": "Ukay"}

# Kept as a name so anything still importing it keeps working.
TRACKER_LABEL = AREA_TRACKERS

# "Top projects" view, entered from a toggle in the section bar (the page
# opens showing everything): each tracker keeps only the N projects closest
# to selling out -- share of her total units sold as at today's reading
# (weekly record as fallback). Johor is ranked per group because JBCC and
# Permas Jaya are separate sheets; Permas Jaya has four projects, so it shows
# one. Sold-out projects never take a slot -- the charts hide them anyway. The
# ranked projects carry a #1/#2/#3 tag in every view; in Top view the charts
# list them ascending, so the one nearest sold out comes last.
TOP_N_DEFAULT = 3
TOP_N = {("johor", "Permas Jaya"): 1}

# The Cloudflare Worker that serves the "Suggest a project" form (see
# cloudflare-worker/). Leave empty to hide the form entirely.
SUGGEST_URL = "https://teduh-workflow-trigger.marketsurvey.workers.dev"


def logo_version():
    """A short fingerprint of the two header logos, added to their URLs as ?v=.

    worker.js tells browsers to keep the logo for a day, so a new logo under the
    same file name kept showing the old one (19 Nov 2026). A new picture gives a
    new fingerprint, so browsers fetch it at once.
    """
    import hashlib
    h = hashlib.sha1()
    for name in ("logo.png", "logo-dark.png"):
        try:
            with open(os.path.join(ROOT, "docs", "brand", name), "rb") as f:
                h.update(f.read())
        except OSError:
            pass
    return h.hexdigest()[:8]


def tracker_label(key, given=""):
    if key in AREA_TRACKERS:
        return AREA_TRACKERS[key]
    return (given or "").strip() or key.replace("_", " ").replace("-", " ").title()


def tracker_kind(key):
    return "area" if key in AREA_TRACKERS else "developer"


# How long a new TEDUH find (from scripts/watch_developers.py) keeps its +N
# badge on the tracker bar. Two mornings: enough to be seen, gone before it
# turns into decoration. Her call, down from an initial 7.
BADGE_DAYS = 2


def code_range(codes):
    """['10279-5'..'10279-8'] -> '10279-5 ~ 8', so multi-code projects fit their cell.

    Runs of consecutive phases under one developer code are compressed; anything
    that does not chain stays written out in full. Sierra Hijauan's seven codes
    become '10296-3 ~ 9' instead of a string wider than the table.
    """
    out, run = [], []
    state = {"dev": None}   # developer code already shown once in this cell

    def flush():
        if not run:
            return
        dev = run[0][0]
        head = ("%d" % run[0][1]) if dev == state["dev"] else ("%s-%d" % (dev, run[0][1]))
        if len(run) == 1:
            out.append(head)
        else:
            out.append("%s ~ %d" % (head, run[-1][1]))
        state["dev"] = dev
        run.clear()

    for c in codes:
        c = (c or "").strip()
        kod, _, ph = c.rpartition("-")
        if not (kod.isdigit() and ph.isdigit()):
            flush()
            if c:
                out.append(c)
                state["dev"] = None
            continue
        item = (kod, int(ph))
        if run and (run[-1][0] != kod or item[1] != run[-1][1] + 1):
            flush()
        run.append(item)
    flush()
    return ", ".join(out)


# Friendly names for the files the workflow produces. Anything found in
# docs/downloads that is not listed here still gets a link -- it just gets a
# label derived from its filename, so a new developer workbook appears on the
# page the day it is first built rather than the day someone remembers to add
# it here.
DOWNLOAD_LABEL = {
    "TEDUH_Weekly_Report.pdf": "Weekly report, 4 weeks (.pdf)",
    "TEDUH_Daily_Report.pdf": "Daily report, 5 days (.pdf)",
    # "Competitor", not "Developer", in both filenames below. The Friday cleanup
    # step in weekly-teduh.yml globs "*Developer*.xlsx" to find the dated Klang
    # Valley workbook, so anything else carrying that word in its name gets
    # copied over the Klang Valley tracker. That collision has already happened
    # once, with TEDUH_Developers.xlsx.
    "TEDUH_Competitor_Report.pdf": "Developer trackers, 4 weeks (.pdf)",
    "Seputeh_Hills_Teduh_Weekly_Update.xlsx": "Seputeh Hills tracker (.xlsx)",
    "Tduh_Developer_Project_Sales_Status.xlsx": "Klang Valley tracker (.xlsx)",
    "Johor_Teduh_Weekly_Update.xlsx": "Johor tracker (.xlsx)",
    "Ukay_Teduh_Weekly_Update.xlsx": "Ukay tracker (.xlsx)",
    "TEDUH_Competitor_Trackers.xlsx": "Developer trackers, one sheet each (.xlsx)",
    "TEDUH_Unit_Types.xlsx": "Unit types & unit list (.xlsx)",
    "Teduh_Daily_Tracker.xlsx": "Daily tracker (.xlsx)",
}


def human_size(n):
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / 1048576:.1f} MB"


def downloads():
    """Every file actually sitting in docs/downloads, newest build wins.

    Built by listing the directory rather than from a hand-kept list, because
    the hand-kept list is how the Ukay tracker ended up with no download link
    for three weeks. A link that is on the page is a file that exists.

    This does mean build_dashboard.py has to run AFTER the workbook and PDF
    steps in the workflow; run before them and the page describes the previous
    build.
    """
    order = list(DOWNLOAD_LABEL)

    def label(name):
        if name in DOWNLOAD_LABEL:
            return DOWNLOAD_LABEL[name]
        stem, ext = os.path.splitext(name)
        return f"{stem.replace('_', ' ')} ({ext.lstrip('.')})"

    def rank(name):
        return (order.index(name) if name in order else len(order), name.lower())

    out = []
    ddir = os.path.join(DOCS, "downloads")
    if os.path.isdir(ddir):
        for name in sorted(os.listdir(ddir), key=rank):
            path = os.path.join(ddir, name)
            if not os.path.isfile(path) or name.startswith("."):
                continue
            # The Friday step keeps four dated archive copies of each workbook
            # ("20260829_Johor_...xlsx") alongside the stable one it copies them
            # to. Listing all of them would put sixteen near-identical links on
            # the page, so anything beginning with a date is skipped and only
            # the stable copy is offered.
            if re.match(r"^\d{8}", name):
                continue
            out.append({"href": "downloads/" + name, "label": label(name),
                        "size": human_size(os.path.getsize(path))})

    # The raw CSV is copied into docs/data by the workflow's last step, so it is
    # linked whether or not it has been copied yet this run.
    out.append({"href": "data/teduh_daily.csv", "label": "Raw data (.csv)", "size": ""})
    return out


def read(path):
    p = os.path.join(ROOT, path)
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


# Remarks that describe a state the data can outgrow. When the facts say
# otherwise -- MAIA's "Not yet launched" once it has recorded sales, "No TEDUH
# code" once a code is in the row -- the remark is suppressed at build time
# rather than edited in projects.csv, so the file stays exactly as Samantha
# wrote it and the note simply stops printing everywhere at once. Matched on
# the WHOLE remark (lowercased, trailing full stop ignored), never substring:
# a longer remark that merely contains one of these phrases is left alone.
STALE_WHEN_SELLING = {"not yet launched", "not launched yet", "no launch yet"}
STALE_WHEN_CODED = {"no teduh code", "not on teduh", "no info on teduh"}


def stale_remark(project, sold=None, field="remarks"):
    """True when the row's remark describes a state the project has left behind.

    `field` is "note_prefix" for the standing caveat: a placeholder row whose
    caveat reads "Not launched yet." gets a code filled in, and the caveat
    must stop printing beside its sales just as the remark would."""
    r = (project.get(field) or "").strip().rstrip(".").lower()
    if not r:
        return False
    has_code = bool((project.get("code") or "").strip())
    if r in STALE_WHEN_SELLING and has_code and sold:
        return True
    if r in STALE_WHEN_CODED and has_code:
        return True
    return False


def remark_for(project, generated, sold=None):
    """Remarks text: either a fixed override, or a standing caveat plus live numbers.

    `remarks` still wins outright, which is what Seputeh's unit-size notes and
    HillView's sale-scope note rely on. `note_prefix` is the other shape: a
    caveat that has to survive every rebuild while the block numbers after it
    keep updating -- Causewayz's unreleased Block C is the case that matters,
    because without it 1,421 of 3,692 reads as weak sales when 833 of those
    units are simply not on the market. A remark the data has outgrown (see
    stale_remark) is skipped, and the caveat + generated note shows instead.
    """
    override = (project.get("remarks") or "").strip()
    if override == "-":   # "-" = no note at all (The Seed, 17 Nov 2026)
        return ""
    if override and not stale_remark(project, sold):
        return override
    caveat = (project.get("note_prefix") or "").strip()
    if stale_remark(project, sold, "note_prefix"):
        caveat = ""
    return " ".join(part for part in (caveat, generated) if part)


# Pre-launch stages, earliest first. A find's stage is the furthest one its
# source mentions; the Pre-launch view sorts the closest-to-launch rows first.
STAGES = ["Register interest", "Private viewing / VVIP", "Gallery opens",
          "Official launch", "Launched"]


def prelaunch(projects):
    """Every projects.csv row with no TEDUH code, with what the pre-launch
    watch has seen of it: data/prelaunch_finds.csv (signs of life -- an ad, a
    news item, an agent page) and data/prelaunch_pages.csv (pages to keep
    looking at). Rows are matched by tracker + project name, the only key a
    code-less row has. A row leaves this list the day it gets a code; its
    finds stay in the files as the record.

    Finds with a blank project are new projects in one of her areas, not yet
    on any tracker. Her call, 2 Dec 2026: only those for a developer tracker
    come back, separately, as a question for her; the area ones stay in the
    file and go no further."""
    finds = [f for f in read("data/prelaunch_finds.csv")
             if (f.get("status") or "").strip() != "dismissed"]
    pages = read("data/prelaunch_pages.csv")

    def key(tracker, project):
        return ((tracker or "").strip(), (project or "").replace("\n", " ").strip().upper())

    rows, by_name = [], {}
    for p in no_code_rows(projects):
        name = (p.get("project") or "").replace("\n", " ").strip()
        # Horizon 27 sits on both the Ukay and Setia Awan trackers: one row
        # here, carrying both tracker labels.
        r = by_name.get(name.upper())
        if r is None:
            r = {"name": name, "trackers": [], "trackerLabels": [], "keys": [],
                 "developer": (p.get("developer") or "").strip(),
                 "units": to_int(p.get("total_units")),
                 "note": " ".join(x for x in ((p.get("note_prefix") or "").strip(),
                                              (p.get("remarks") or "").strip()) if x),
                 "finds": [], "pages": []}
            by_name[name.upper()] = r
            rows.append(r)
        r["trackers"].append(p["tracker"])
        r["trackerLabels"].append(tracker_label(p["tracker"], p.get("tracker_label", "")))
        r["keys"].append(key(p["tracker"], name))

    owner = {k: r for r in rows for k in r["keys"]}
    images = [{"key": key(i.get("tracker"), i.get("project")), "src": (i.get("image") or "").strip(),
               "page": (i.get("page") or "").strip(), "source": (i.get("source") or "").strip(),
               "id": PI.image_id((i.get("image") or "").strip())}
              for i in read("data/prelaunch_images.csv")
              if (i.get("status") or "").strip() == "ok" and (i.get("image") or "").startswith("https://")]
    removed_pics = PI.removed_ids()
    stage_rank = {s.lower(): i for i, s in enumerate(STAGES)}

    def find_of(f):
        out = {k: (f.get(c) or "").strip() for k, c in (
            ("seen", "seen"), ("source", "source"), ("kind", "kind"), ("url", "url"),
            ("stage", "stage"), ("event", "event_date"), ("adSince", "ad_since"),
            ("permit", "permit"), ("by", "by"), ("ads", "ads"), ("price", "price_from"),
            ("confidence", "confidence"), ("status", "status"), ("note", "note"),
            ("tracker", "tracker"), ("project", "project"))}
        # The id her Accept / Dismiss answer is filed under; the same recipe
        # as scripts/apply_prelaunch_resolutions.py.
        out["id"] = PR.find_id(f)
        return out

    new_in_area = []
    for f in finds:
        if not (f.get("project") or "").strip():
            tk = (f.get("tracker") or "").strip()
            if tk and tk not in AREA_TRACKERS:
                fo = find_of(f)
                # Whether Accept can take a project name from the note -- its
                # own rule, so the banner never shows a name Accept would not
                # add. "Posted 17 Nov: 'Aderyn 1 & 2 are sold out ..." showed
                # a sentence as the name (21 Dec 2026); Accept found none.
                fo["named"] = bool(PR.name_from_note(f.get("note") or "")[0])
                new_in_area.append(fo)
            continue
        r = owner.get(key(f.get("tracker"), f.get("project")))
        if r is not None:
            r["finds"].append(find_of(f))
    for pg in pages:
        r = owner.get(key(pg.get("tracker"), pg.get("project")))
        if r is not None:
            r["pages"].append({k: (pg.get(c) or "").strip() for k, c in (
                ("url", "url"), ("kind", "kind"), ("label", "label"),
                ("via", "found_via"), ("seen", "first_seen"), ("note", "note"))})

    def blankish(v):
        return not v or v.lower().startswith(("not shown", "not stated"))

    def pool(fs):
        """The one line a card shows, from finds newest first: (top, best)."""
        staged = [f for f in fs if f["stage"].lower() in stage_rank]
        best = max(staged, key=lambda f: (stage_rank[f["stage"].lower()], f["seen"]), default=None)
        top = best or (fs[0] if fs else None)
        # The row shows one line, but finds add up: a screenshot gives the
        # launch date, a later ad gives the price. Stage and event date come
        # from the furthest stage; every other column takes the newest find
        # that actually stated something, and the short facts are pooled.
        if top:
            top = dict(top)
            if not top["event"]:
                top["event"] = next((f["event"] for f in fs
                                     if f["stage"] == top["stage"] and f["event"]), "")
            for k in ("adSince", "permit", "by", "ads", "price"):
                if blankish(top[k]):
                    top[k] = next((f[k] for f in fs if not blankish(f[k])), top[k])
            # A news find's headline is one fact; three outlets carrying the
            # same story would repeat it, so only the top find's headline is
            # pooled. The watch's working notes (article date, ticks) belong
            # on the Source line, not among the facts.
            facts = []
            for f in [top] + [f for f in fs if f["kind"] != "news"]:
                for x in f["note"].split(";"):
                    x = x.strip()
                    if x and x not in facts and not x.startswith(("Ticks:", "dated ")):
                        facts.append(x)
            top["note"] = "; ".join(facts)
        return top, best

    for r in rows:
        r["finds"].sort(key=lambda f: f["seen"], reverse=True)
        top, best = pool(r["finds"])
        r["latest"] = top
        r["stageRank"] = stage_rank.get(best["stage"].lower(), -1) if best else -1
        # When each part of the card first showed, so the page can mark what
        # is new for two days (her ask, 2 Dec 2026): the card itself by its
        # first find or page; on an older card, each figure and fact by the
        # day the finds first gave it its current value.
        r["first"] = min([f["seen"][:10] for f in r["finds"] if f["seen"]]
                         + [p["seen"][:10] for p in r["pages"] if p["seen"]], default="")
        since, fact_since, prev = {}, {}, {}
        for d in sorted({f["seen"][:10] for f in r["finds"] if f["seen"]}):
            t, _ = pool([f for f in r["finds"] if f["seen"][:10] <= d])
            for k in ("stage", "event", "price", "ads", "adSince", "permit", "by"):
                if t[k] and not blankish(t[k]) and t[k] != prev.get(k):
                    since[k] = d
            for x in t["note"].split(";"):
                if x.strip():
                    fact_since.setdefault(x.strip(), d)
            prev = t
        facts_now = {x.strip() for x in (top["note"] if top else "").split(";")}
        r["since"] = {k: d for k, d in since.items() if top and top[k] == prev.get(k)}
        r["factSince"] = {x: d for x, d in fact_since.items() if x in facts_now}
        # One building picture, linked to the source site, never copied
        # (scripts/prelaunch_images.py; her rules, 5 Nov 2026). The file is in
        # best-first order; one she removed is skipped here too, so the next
        # rebuild drops it without waiting for the watch.
        pic = next((i for i in images if i["key"] in r["keys"] and i["id"] not in removed_pics), None)
        if pic:
            r["image"] = {k: pic[k] for k in ("src", "page", "source", "id")}
        del r["keys"]
    # Stable sorts, least important first: area trackers before developer
    # ones, then newest sign of life, then furthest stage, and anything seen
    # at all above the rows nothing has turned up for yet.
    order = {k: i for i, k in enumerate(AREA_TRACKERS)}
    rows.sort(key=lambda r: (min(order.get(t, 99) for t in r["trackers"]), r["name"].lower()))
    rows.sort(key=lambda r: r["latest"]["seen"] if r["latest"] else "", reverse=True)
    rows.sort(key=lambda r: (0 if (r["finds"] or r["pages"]) else 1, -r["stageRank"]))
    new_in_area.sort(key=lambda f: f["seen"], reverse=True)
    # The pre-launch checks keep their own clock -- the web watch runs after
    # the morning refresh, the laptop and Google ads checks when she runs
    # them -- so the page says when each last ran, apart from the TEDUH date.
    runs = [{"label": (r.get("label") or "").strip(), "last": (r.get("last_run") or "").strip()}
            for r in read("data/prelaunch_runs.csv")]
    return {"stages": STAGES, "rows": rows, "newInArea": new_in_area, "runs": runs}


# TEDUH's unit types in the three buckets the type filter uses. A townhouse
# (Rumah Bandar) counts as landed; SOHO and suites are high-rise. A type in
# neither set is left out of the bucket and named in the build log.
HIGH_RISE = {"Rumah Pangsa/Kondo", "Pangsapuri Servis", "Pangsapuri Suite", "Soho", "Suite Homes"}
LANDED = {"Rumah Teres", "Rumah Berkembar", "Rumah Sesebuah", "Rumah Kluster", "Rumah Bandar",
          "Rumah Berpagar", "Rumah Berpagar & Berpengawal"}


def type_bucket(names):
    """Landed / High-rise / Mixed for a set of TEDUH unit types, "" when unknown."""
    names = set(names)
    hi, lo = bool(HIGH_RISE & names), bool(LANDED & names)
    return "Mixed" if hi and lo else "High-rise" if hi else "Landed" if lo else ""


def stalled(wpts, today_new, days=28):
    """No sale in the four weeks up to the last Friday reading, nor since it.

    Friday to Friday, so it agrees with the Excel. None when there is no reading
    four weeks back to compare with: too new to say is not the same as stalled.
    """
    if not wpts:
        return None
    from datetime import date, timedelta
    back = (date.fromisoformat(wpts[-1][0]) - timedelta(days=days)).isoformat()
    then = [v for d, v in wpts if d <= back]
    if not then:
        return None
    return wpts[-1][1] - then[-1] <= 0 and not (today_new or 0) > 0


def price_of(row, sold4=None):
    """A prices.py row, trimmed for the page: band labels added, codes dropped."""
    if not row:
        return None
    out = {k: row[k] for k in PX.FIELDS if k not in ("codes", "bands")}
    out["bands"] = [{"label": PX.label(b[0]), "n": b[1], "sold": b[2], "list": b[3],
                     "spa": b[4], "gap": b[5]} for b in row["bands"]]
    if sold4 is not None:           # sold in the last four Fridays, by band
        out["sold4"] = [[PX.label(i), n] for i, n in sold4.items() if n]
    return out


def phase_of(code, r):
    """One code's built % and handover (data/teduh_detail.csv) for the page."""
    return {"code": code, "read": r.get("read", ""), "status": r.get("status", ""),
            "built": float(r["built"]) if r.get("built") else None,
            "firstSpa": r.get("first_spa", ""), "handover": r.get("handover", ""),
            "extension": r.get("extension", ""), "handoverNew": r.get("handover_new", "")}


def build_payload():
    projects = read("projects.csv")
    states = {r["code"]: (r.get("state") or "").strip() for r in read("data/project_places.csv")}
    weekly = read("data/teduh_history.csv")
    utypes = read("data/teduh_unit_types_weekly.csv")
    # The daily classification, for a project whose rules were added since the
    # last Friday. The scraper writes the weekly file on Fridays only, so a new
    # key would otherwise be invisible on the site until then even though it was
    # classified this morning. Used only when the weekly file has nothing.
    utypes_daily = read("data/teduh_unit_types.csv")
    daily = read("data/teduh_daily.csv") or weekly
    # Website-only price columns and panel (agreed 8 Dec 2026; see prices.py).
    price_rows = PX.load(os.path.join(ROOT, "data", "teduh_prices.csv"))
    band_weeks, band_from, band_to, band_sold = PX.week_change(
        os.path.join(ROOT, "data", "teduh_price_bands_weekly.csv"))
    details = {r["code"]: r for r in read("data/teduh_detail.csv")}
    bytype = read("data/teduh_by_type.csv")

    def series_of(rows):
        out = {}
        for r in rows:
            v = to_int(r.get("total_sold"))
            if v is None:
                continue
            out.setdefault(r["code"] or "", {})[r["week"]] = v
        return out

    # Newest block note per project code, for the pinned Remarks column.
    notes = {}
    for r in sorted(weekly + daily, key=lambda x: x.get("week", "")):
        n = (r.get("block_note") or "").strip()
        if n:
            notes[r.get("code", "")] = n

    # Newest registered TEDUH name per code. The search box matches these too,
    # because the licence name and the marketing name rarely agree -- Trinity
    # Sensoria is BAYU CERIA on TEDUH, Dawn KLCC is MENARA SENJA.
    tnames = {}
    for r in sorted(weekly + daily, key=lambda x: x.get("week", "")):
        n = (r.get("teduh_name") or "").strip()
        if n:
            tnames[r.get("code", "")] = n

    wser, dser = series_of(weekly), series_of(daily)

    types, types_date, types_newer = {}, "", 0
    if bytype:
        tdates = {r["week"] for r in bytype}
        # Always the newest reading, so Sold-and-unsold agrees with the live
        # movers figures between Fridays; on a Friday the newest reading IS
        # the weekly record and the card drops back to its weekly label.
        types_date = max(tdates)
        # A project listed in two trackers (Johor + its developer tracker) is
        # scraped once per tracker row, so its type rows appear twice for the
        # same date. Dedupe on (code, group_idx) or the Sold-and-unsold bars
        # double-count exactly those projects.
        seen_groups = set()

        def add_type_row(r):
            gkey = (r["code"], r.get("group_idx", ""))
            if gkey in seen_groups:
                return
            seen_groups.add(gkey)
            types.setdefault(r["code"], []).append(
                {"type": r["unit_type"], "units": to_int(r["units"]) or 0, "sold": to_int(r["sold"]) or 0}
            )

        for r in bytype:
            if r["week"] == types_date:
                add_type_row(r)
        # A tracker added after the last Friday has no rows at the weekly
        # record yet, which left its whole Sold-and-unsold card blank until
        # the next Friday run. Fall back to each missing code's newest
        # reading instead.
        latest_by_code = {}
        for r in bytype:
            if r["code"] not in types:
                if r["week"] > latest_by_code.get(r["code"], ""):
                    latest_by_code[r["code"]] = r["week"]
        for r in bytype:
            if r["week"] == latest_by_code.get(r["code"], None):
                add_type_row(r)
        types_newer = len(latest_by_code)

    # The newest Friday anywhere in the weekly record. Used to seed trackers
    # that have no weekly history of their own yet -- see below.
    known_weeks = {d for s in wser.values() for d in s}
    week_seed = max(known_weeks) if known_weeks else ""
    seeded_weeks = set()

    odd = sorted({g["type"] for gs in types.values() for g in gs} - HIGH_RISE - LANDED)
    if odd:
        print("Unit types in no filter bucket (see HIGH_RISE / LANDED):", ", ".join(odd))

    out = []
    for p in projects:
        codes = [c.strip() for c in (p.get("code") or "").split(",") if c.strip()]
        code = codes[0] if codes else ""
        key = code or f"NOCODE-{p.get('project','')}"
        wpts = sorted(wser.get(key, wser.get(code, {})).items())
        dpts = sorted(dser.get(key, dser.get(code, {})).items())
        units = to_int(p.get("total_units")) or 0
        latest = dpts[-1][1] if dpts else None
        prev = dpts[-2][1] if len(dpts) > 1 else None

        # A tracker added since the last Friday run has daily readings but no
        # weekly record, so every week column would sit empty and the sheet
        # would look broken rather than new. Seed the newest week from today's
        # reading: SOLD fills in, NEW stays blank because there is no earlier
        # week to subtract from. Same idea as the "seeded from existing
        # tracker" rows already sitting in teduh_history.csv.
        seeded = False
        if not wpts and dpts:
            seed_at = week_seed or dpts[-1][0]
            wpts = [(seed_at, latest)]
            seeded_weeks.add(seed_at)
            seeded = True

        # One bar per project on the Sold-and-unsold card. The per-unit-type
        # split produced several near-identical truncated labels for one
        # project, which read as duplicates, so all groups are summed.
        t_units = sum(g["units"] for g in types.get(code, []))
        t_sold = sum(g["sold"] for g in types.get(code, []))

        wLast = wpts[-1][1] if wpts else None
        wPrev = wpts[-2][1] if len(wpts) > 1 else None
        today_new = None if seeded or latest is None or wLast is None else latest - wLast
        # One status per project, for the filter. Sold out uses her total units.
        status = ("nocode" if not code else
                  "soldout" if units and latest is not None and latest >= units else
                  "stalled" if stalled(wpts, today_new) else "selling")
        out.append({
            "state": " / ".join(sorted({states[c] for c in codes if states.get(c)})),
            "kind": type_bucket(g["type"] for c in codes for g in types.get(c, [])),
            "status": status,
            "tracker": p["tracker"],
            "trackerLabel": tracker_label(p["tracker"], p.get("tracker_label", "")),
            "trackerKind": tracker_kind(p["tracker"]),
            "no": to_int(p.get("no")),
            "name": (p.get("project") or "").replace("\n", " ").strip(),
            "code": code,
            "codeDisp": code_range(codes),
            "teduhName": tnames.get(code, ""),
            "developer": (p.get("developer") or "").strip(),
            "apdl": p.get("apdl") or "",
            "units": units,
            "group": (p.get("group") or "").strip(),
            "codes": codes,
            "unitKeys": [k.strip() for k in (p.get("unit_types") or "").split(",") if k.strip()],
            # `key`, not `code`: a project with no TEDUH code is filed under
            # "NOCODE-<project>" in the history, so looking it up by the blank
            # code silently lost its note (The Eclipse). build_trackers.py has
            # always used the NOCODE key, which is why the Excel kept the note
            # while the website dropped it.
            "remarks": remark_for(p, notes.get(key, ""), latest),
            "pin": (p.get("pin") or "").strip().lower() in ("yes", "y", "1", "true"),
            "weekly": [{"d": d, "v": v} for d, v in wpts],
            "series": [{"d": d, "v": v} for d, v in dpts],
            "sold": latest,
            "newSales": (latest - prev) if (latest is not None and prev is not None) else None,
            "pct": (latest / units) if (latest is not None and units) else None,
            "wSold": wLast,
            "wNew": (wLast - wPrev) if (wLast is not None and wPrev is not None) else None,
            "wPct": (wLast / units) if (wLast is not None and units) else None,
            "seeded": seeded,
            "todaySold": latest,
            # A seeded row has wLast == latest by construction, so the honest
            # answer to "how much has moved since the weekly record" is not
            # zero, it is "no weekly record to compare against".
            "todayNew": None if seeded else
                        ((latest - wLast) if (latest is not None and wLast is not None) else None),
            # Sold from TEDUH's listing, total from HER tracker figure -- the
            # same rule as the table and Sell-through. TEDUH's own unit count
            # under-reports completed projects (unsold units vanish from the
            # listing), which made TriTower read 224/224 instead of 224/360.
            "types": [{"type": "", "units": units or t_units, "sold": t_sold}] if t_units else [],
            "price": price_of(price_rows.get(",".join(codes)), band_sold.get(",".join(codes))),
            "phases": [phase_of(c, details[c]) for c in codes if c in details],
        })

    # Rank each tracker (each Johor group) by share of units sold as at today's
    # data -- how close each project is to selling out -- and flag the top N
    # with their rank. Ties break on units sold. Parkland by the River is one
    # row with both phases summed, so it ranks as one project even though its
    # insight tables stay per phase.
    def sold_now(p):
        return p["todaySold"] if p["todaySold"] is not None else (p["wSold"] or 0)

    def pct_now(p):
        return (sold_now(p) / p["units"]) if p["units"] else 0.0

    by_group = {}
    for p in out:
        by_group.setdefault((p["tracker"], p["group"]), []).append(p)
    for (tk, gp), ps in by_group.items():
        n = TOP_N.get((tk, gp), TOP_N_DEFAULT)
        live = [p for p in ps if not (p["units"] and p["todaySold"] is not None and p["todaySold"] >= p["units"])]
        live.sort(key=lambda p: (-pct_now(p), -sold_now(p)))
        for i, p in enumerate(live):
            p["top"] = i < n
            p["rank"] = i + 1 if i < n else None
    for p in out:
        p.setdefault("top", False)
        p.setdefault("rank", None)
        p["soldNow"] = sold_now(p)
        p["pctNow"] = pct_now(p)

    # Unit-type tables, laid out like the Project Sales Insight pages of the report.
    import json as _json
    spec_path = os.path.join(ROOT, "unit_types.json")
    spec = _json.load(open(spec_path, encoding="utf-8")) if os.path.exists(spec_path) else {}
    insight = []
    for pkey, meta in spec.items():
        rows_ = [r for r in utypes if r.get("project_key") == pkey]
        seeded = False
        if not rows_:
            drows = [r for r in utypes_daily if r.get("project_key") == pkey]
            if drows:
                newest = max(r["week"] for r in drows)
                rows_ = [r for r in drows if r["week"] == newest]
                seeded = True
        if not rows_:
            continue
        wks = sorted({r["week"] for r in rows_})
        got = {(r["week"], r["unit_type"]): to_int(r["sold"]) for r in rows_}
        # Today's classification as a live row above the weekly record, the way
        # the main tables carry a Today column. Only when the daily run is
        # newer than the last Friday; a seeded block IS today's run already.
        today_row = None
        if not seeded:
            drows = [r for r in utypes_daily if r.get("project_key") == pkey]
            if drows:
                d = max(r["week"] for r in drows)
                if d > wks[-1]:
                    dgot = {r["unit_type"]: to_int(r["sold"]) for r in drows if r["week"] == d}
                    today_row = {"date": d,
                                 "sold": [dgot.get(t["key"]) for t in meta.get("types", [])]}
        insight.append({
            "key": pkey,
            "label": meta.get("label", pkey),
            "types": meta.get("types", []),
            "weeks": wks,
            "sold": [[got.get((w, t["key"])) for t in meta.get("types", [])] for w in wks],
            "seeded": seeded,
            "today": today_row,
        })

    weeks = sorted(known_weeks | seeded_weeks)
    days = sorted({d for s in dser.values() for d in s})

    # Tracker order drives the switcher: the four area sheets first, in the
    # order they are written above, then the developers alphabetically so the
    # row does not reshuffle every time projects.csv is re-sorted.
    seen, areas, devs = {}, [], []
    for p in out:
        if p["tracker"] in seen:
            continue
        seen[p["tracker"]] = True
        entry = {"key": p["tracker"], "label": p["trackerLabel"], "kind": p["trackerKind"]}
        (areas if entry["kind"] == "area" else devs).append(entry)
    areas.sort(key=lambda t: list(AREA_TRACKERS).index(t["key"]))
    devs.sort(key=lambda t: t["label"].lower())

    # New TEDUH registrations from scripts/watch_developers.py, mapped to the
    # tracker buttons whose developer they belong to. Recent finds badge for
    # BADGE_DAYS. `tracked` says whether the watch has already added the code
    # to projects.csv (it does this itself for developer trackers, once the
    # permit exists) -- the note reads differently for the two states.
    from datetime import timedelta
    cutoff = (datetime.now(MYT).date() - timedelta(days=BADGE_DAYS)).isoformat()
    tracked_codes = {c.strip() for p in projects
                     for c in (p.get("code") or "").split(",") if c.strip()}
    watch = {}
    for r in read("data/teduh_watch.csv"):
        seen = (r.get("first_seen") or "").strip()
        kind = (r.get("kind") or "").strip()
        # A guess (name-match, new-spv) is a question for her, so it stays up
        # until she answers it -- the code reaches projects.csv, or a dismiss
        # (scripts/apply_resolutions.py). Anything else is news: BADGE_DAYS.
        if kind in ("accepted", "dismissed"):
            continue
        if not seen or (seen < cutoff and kind not in ("name-match", "new-spv")):
            continue
        # A name-match or new-SPV notice is a guess for her to confirm. Once
        # its code is in projects.csv -- she accepted it, or it turned out to
        # belong to another tracker (D'Nuri was EXSIM, not BRDB) -- the
        # question is answered and the banner comes down without waiting out
        # BADGE_DAYS.
        if (r.get("kind") or "").strip() in ("name-match", "new-spv") \
                and (r.get("kod_projek") or "").strip() in tracked_codes:
            continue
        for tkey in (r.get("trackers") or "").split(";"):
            tkey = tkey.strip()
            if tkey:
                watch.setdefault(tkey, []).append({
                    "code": r.get("kod_projek", ""),
                    "name": (r.get("nama") or "").strip() or r.get("kod_projek", ""),
                    "pemaju": (r.get("pemaju") or "").strip(),
                    "units": to_int(r.get("units")),
                    "permit": (r.get("permit_mula") or "").strip(),
                    "kind": (r.get("kind") or "").strip(),
                    "label": (r.get("label") or "").strip(),
                    "why": (r.get("why") or "").strip(),
                    "tracked": (r.get("kod_projek") or "").strip() in tracked_codes,
                    "seen": seen,
                })

    # Companies with a developer licence and no project yet (new_developers.py):
    # the ones waiting for her answer, and the ones she approved. They are never
    # rows of a table.
    companies = {}
    for r in read("data/teduh_new_developers.csv"):
        if r["status"] in ("check", "accepted"):
            companies.setdefault(r["tracker"], {"check": [], "accepted": []})[r["status"]].append(
                {"code": r["kod_pemaju"], "name": " ".join(r["nama"].split()), "lic": r["lesen_mula"],
                 "why": r["why"], "ans": r["answered"]})

    return {
        "trackers": areas + devs,
        "watch": watch,
        "companies": companies,
        "prelaunch": prelaunch(projects),
        "repo": os.environ.get("GITHUB_REPOSITORY") or "smtcu/teduh-tracker",
        "downloads": downloads(),
        # %-I (no-leading-zero hour) is Unix-only; strip the zero by hand so the
        # build also runs on Windows.
        "generated": datetime.now(MYT).strftime("%d %b %Y, ")
                     + (datetime.now(MYT).strftime("%I").lstrip("0") or "12")
                     + datetime.now(MYT).strftime(":%M %p") + " MYT",
        "latestDate": days[-1] if days else "",
        "prevDate": days[-2] if len(days) > 1 else "",
        "dates": days,
        "weeks": weeks,
        "weekLatest": weeks[-1] if weeks else "",
        "typesDate": types_date,
        "typesNewer": types_newer,
        "todayDate": days[-1] if days else "",
        "bandWeeks": {"saved": band_weeks, "from": band_from, "to": band_to},
        "priceBands": [PX.label(i) for i in range(len(PX.BANDS))],
        "projects": out,
        "insight": insight,
    }


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#2a78d6">
<title>TEDUH Competitor Tracker</title>
<link rel="icon" type="image/png" href="brand/favicon.png">
<link rel="apple-touch-icon" href="brand/apple-touch-icon.png">
<link rel="manifest" href="manifest.webmanifest">
<meta name="apple-mobile-web-app-title" content="TEDUH Tracker">
<style>
:root{
  color-scheme:light;
  --plane:#f4f4f2; --surface:#fcfcfb; --sunk:#f0efec;
  --ink:#0b0b0b; --ink-2:#42413e; --muted:#6f6e69;
  --grid:#d8d7cf; --rule:#c3c2b7; --border:rgba(11,11,11,.16);
  --blue:#2a78d6; --orange:#eb6834; --track:#cde2fb;
  --check:#7a4fd0; --checkbg:#f1ecfb;
  --gold:#c19044;  /* the yellow in the CPI Land logo */
  --goldsoft:#f6ead4;  /* a light tint of it, for fills */
  --hl:rgba(42,120,214,.09); --pinbg:#eaf2fd;
  --newbg:rgba(235,104,52,.11);  /* a tint of --orange: new on Pre-launch */
  --shadow:0 1px 2px rgba(11,11,11,.05),0 6px 20px rgba(11,11,11,.06);
}
html[data-theme="dark"]{
  color-scheme:dark;
  --plane:#0d0d0d; --surface:#1a1a19; --sunk:#232322;
  --ink:#fff; --ink-2:#d4d3c9; --muted:#9d9c94;
  --grid:#35352f; --rule:#45453f; --border:rgba(255,255,255,.18);
  --blue:#3987e5; --orange:#d95926; --track:#184f95;
  --check:#a585ee; --checkbg:#272038;
  --gold:#c19044;
  --goldsoft:#3d3020;
  --hl:rgba(57,135,229,.16); --pinbg:#16304f;
  --newbg:rgba(217,89,38,.2);
  --shadow:none;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{
  margin:0;background:var(--plane);color:var(--ink);
  font:500 15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;
  -webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%;
}
.wrap{max-width:1280px;margin:0 auto;padding:20px 16px 64px}
header{display:flex;gap:14px;align-items:flex-start;justify-content:space-between;margin-bottom:16px}
h1{font-size:21px;font-weight:750;margin:0;letter-spacing:-.02em;line-height:1.2}
h1.brand{line-height:0}
header>div{min-width:0}
h1.brand img{width:360px;max-width:100%;height:auto;display:block}
h1.brand .logo-dark,html[data-theme="dark"] h1.brand .logo-light{display:none}
html[data-theme="dark"] h1.brand .logo-dark{display:block}
.sub{color:var(--ink-2);font-size:13.5px;margin-top:5px;font-weight:500}
.sub b{color:var(--ink);font-weight:750}
/* Live Malaysia-time clock beside the data date. */
.sub .clock{font-variant-numeric:tabular-nums;white-space:nowrap}
h2{font-size:17px;font-weight:750;margin:0 0 4px;letter-spacing:-.015em}
.note{color:var(--muted);font-size:13px;margin:0 0 16px;font-weight:500}
.card{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:18px;margin-bottom:16px;box-shadow:var(--shadow)}
button,.btn{font:inherit;color:inherit;cursor:pointer}
.ghost{background:var(--surface);border:1.5px solid var(--border);border-radius:10px;padding:9px 15px;font-size:13.5px;font-weight:650;color:var(--ink-2);min-height:40px}
.ghost:hover{background:var(--sunk)}
.hbtns{display:flex;gap:8px;flex:0 0 auto}
@media (max-width:480px){.hbtns{flex-direction:column;gap:6px}.hbtns .ghost{justify-content:center;text-align:center}}
#logout{display:inline-flex;align-items:center;text-decoration:none;white-space:nowrap}
.ghost[aria-pressed="true"]{background:var(--blue);border-color:var(--blue);color:#fff}

/* suggest-a-project form */
.sgrow{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
.sgin{font:inherit;color:inherit;background:var(--sunk);border:1.5px solid var(--border);border-radius:10px;padding:9px 12px;font-size:13.5px;min-height:40px;flex:1 1 160px;min-width:0}
.sgin:focus{outline:none;border-color:var(--blue)}
.sgrow[hidden]{display:none}
.sgrow .ghost{flex:0 0 auto}
.sgopt{display:flex;gap:10px;align-items:baseline;padding:9px 12px;border:1.5px solid var(--border);border-radius:10px;margin-bottom:6px;cursor:pointer;font-size:13.5px;font-weight:600}
.sgopt input{accent-color:var(--blue);flex:none;position:relative;top:1px}
.sgopt.on{border-color:var(--blue);background:var(--hl)}
.sgopt .m{color:var(--muted);font-size:12.5px;font-weight:500}
#sg-msg.ok{color:var(--blue);font-weight:650}
#sg-msg.err{color:var(--orange);font-weight:650}

/* project picker */
.chips{display:flex;flex-wrap:wrap;gap:7px;margin:2px 0 16px}
.chip{background:var(--sunk);border:1.5px solid transparent;border-radius:9px;padding:8px 12px;font-size:13px;font-weight:650;color:var(--ink-2);min-height:38px}
.chip[aria-pressed="true"]{background:var(--blue);color:#fff}
.chips .lbl{width:100%;font-size:11.5px;font-weight:750;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:6px 0 -2px}
.plus{display:inline-block;background:var(--orange);color:#fff;border-radius:999px;font-size:10.5px;font-weight:750;padding:1px 7px;margin-left:7px;vertical-align:1px}
/* Purple = a guess waiting on her (new SPV, name match); orange = added.
   Both keep their colour on the selected button, ringed in white, so the
   two never read alike. */
.plus.check{background:var(--check)}
.ghost[aria-pressed="true"] .plus{box-shadow:0 0 0 1.5px #fff}
.searchwrap{position:relative;margin:0 0 14px;max-width:520px}
#q{width:100%;font:inherit;font-size:13.5px;font-weight:600;color:var(--ink);background:var(--surface);border:1.5px solid var(--border);border-radius:10px;padding:9px 13px;min-height:40px;box-sizing:border-box}
#q::placeholder{color:var(--muted)}
#q:focus{outline:2px solid var(--blue);outline-offset:1px}
.qr{position:absolute;top:calc(100% + 4px);left:0;right:0;background:var(--surface);border:1.5px solid var(--border);border-radius:10px;box-shadow:0 8px 28px rgba(0,0,0,.18);z-index:1300;overflow:hidden}
.qrow{display:block;width:100%;text-align:left;background:none;border:0;border-bottom:1px solid var(--grid);padding:9px 13px;font:inherit;cursor:pointer;color:var(--ink)}
.qrow:last-child{border-bottom:0}
.qrow:hover,.qrow:focus-visible{background:var(--hl)}
.qn{display:block;font-size:13.5px;font-weight:700}
.qd{display:block;font-size:11.5px;color:var(--muted);font-weight:600;margin-top:1px}
.qnone{padding:10px 13px;font-size:12.5px;color:var(--muted);font-weight:600}
@keyframes rowglow{0%{background:rgba(42,120,214,.34)}70%{background:rgba(42,120,214,.18)}100%{background:transparent}}
tr.found td{animation:rowglow 2.4s ease-out}
html[data-theme="dark"] tr.found td{animation-name:rowglowd}
@keyframes rowglowd{0%{background:rgba(57,135,229,.45)}70%{background:rgba(57,135,229,.22)}100%{background:transparent}}
@media (prefers-reduced-motion:reduce){tr.found td{animation:none;background:var(--hl)}}
.watchnote{margin:0 0 12px;display:flex;flex-direction:column;gap:6px}
.watchnote[hidden]{display:none}
/* Orange edge = a find that needs her judgment (name-match, new SPV).
   Blue edge = handled automatically or purely informational. */
.wnrow{border-left:4px solid var(--orange);background:var(--sunk);border-radius:8px;padding:8px 12px;font-size:12.5px;font-weight:600;color:var(--ink-2)}
.wnrow.auto{border-left-color:var(--blue)}
.wnrow.check{border-left-color:var(--check);background:var(--checkbg)}
.wnrow.check b{color:var(--check)}
.wnres{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin-top:6px}
.wnopts{display:contents}
.wnopts[hidden]{display:none}
.wnlink{background:none;border:0;padding:0;font:inherit;font-weight:700;color:var(--check);text-decoration:underline;cursor:pointer}
.wnhint{color:var(--muted);font-weight:500}
.wnrow.check b.plnm{color:var(--ink)}
/* What was compared, under a guess; and the companies with no project yet. */
.wnwhy{margin-top:3px;color:var(--ink-2)}
.corow{margin-top:8px;padding-top:8px;border-top:1px solid var(--border)}
.corow.plextra{display:none}
.coall .corow.plextra{display:block}
.cofoot{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin-top:10px}
.cofoot .wnres{margin-top:0}
.cook{margin:6px 0 0;padding-left:18px;font-weight:500}
.cook[hidden]{display:none}
.plnewmore{margin-top:6px;font-weight:500}
.plnewmore[hidden]{display:none}
.wnrow.plextra{display:none}
#plnew.plall .wnrow.plextra{display:block}
.plnewtog{align-self:flex-start;border:1.5px dashed var(--check);background:transparent;border-radius:9px;font:inherit;font-size:12.5px;font-weight:700;color:var(--check);padding:7px 12px;cursor:pointer}
.plnewmore .plfacts{margin:0 0 4px;padding-left:18px}
.plnewsrc{color:var(--muted)}
.wnrow b{font-weight:750}

.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:15px 16px;box-shadow:var(--shadow)}
.kpi .l{font-size:12.5px;color:var(--ink-2);font-weight:650}
.kpi .v{font-size:30px;font-weight:750;letter-spacing:-.025em;margin-top:4px;line-height:1.12}
.kpi .d{font-size:12.5px;color:var(--muted);margin-top:3px;font-weight:600}
.hero .v{font-size:46px}

svg{display:block;overflow:visible}
/* The weekly chart never paints outside its own box: a value off the axis
   once drew the pace line down over the table and Prices card (Armani
   Hallson KLCC, Dec 2026). The axis now covers every value; this is the
   backstop. */
#weekly svg{overflow:hidden}
.gl{stroke:var(--grid);stroke-width:1}
.ax{stroke:var(--rule);stroke-width:1}
.tk{fill:var(--muted);font-size:11.5px;font-weight:650;font-variant-numeric:tabular-nums}
.vlab{fill:var(--ink);font-size:12.5px;font-weight:750;font-variant-numeric:tabular-nums}
.clab{fill:var(--ink-2);font-size:12.5px;font-weight:600}
.hit{fill:transparent;cursor:pointer}
.mark{transition:opacity .12s}
.mark:hover{opacity:.82}
.lg{display:flex;gap:16px;flex-wrap:wrap;margin:0 0 12px;font-size:12.5px;color:var(--ink-2);font-weight:650}
.lg span{display:inline-flex;align-items:center;gap:7px}
.sw{width:12px;height:12px;border-radius:3px;flex:none}
.swl{width:16px;height:3px;border-radius:2px;flex:none}

/* tables */
.scroll{overflow:auto;border:1.5px solid var(--rule);border-radius:12px;-webkit-overflow-scrolling:touch}
.tall{max-height:70vh}
table{border-collapse:separate;border-spacing:0;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:9px 11px;text-align:right;border-right:1px solid var(--grid);border-bottom:1px solid var(--grid);white-space:nowrap;font-weight:600}
th{color:var(--ink-2);font-weight:750;font-size:11.5px;letter-spacing:.02em;background:var(--sunk);position:sticky;top:0;z-index:3}
/* Row 2 of the header sticks right under row 1. Its height changes with
   font size and zoom, so table() measures it into --r1h; 34px was right on
   desktop but left a 3px slit on phones that rows showed through. */
th.r2{top:var(--r1h,34px)}
th.l,td.l{text-align:left}
td.nm{font-weight:700;color:var(--ink)}
.grpcell{background:var(--sunk);font-weight:800;font-size:11.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--ink-2);border-right:0}
.grpcell span{position:sticky;left:11px;display:inline-block}
.wk{border-left:2px solid var(--rule)}
/* Seeded figures are dotted-underlined so a stand-in never reads as a real
   Friday reading, without shouting louder than the live column. */
td.seed{text-decoration:underline dotted var(--ink-2);text-underline-offset:3px;cursor:help}
.new{background:var(--hl)}
.live{background:rgba(235,104,52,.10)}
html[data-theme="dark"] .live{background:rgba(217,89,38,.18)}
/* The header row is position:sticky, so its background has to be fully opaque --
   a translucent one lets the rows scrolling underneath show straight through it.
   These two columns are tinted, so paint the tint as a gradient layer on top of
   an opaque base instead of as a see-through background colour. Same colour on
   screen, but nothing bleeds through. */
th.new{background-color:var(--sunk);background-image:linear-gradient(var(--hl),var(--hl))}
th.live{background-color:var(--sunk);
  background-image:linear-gradient(rgba(235,104,52,.16),rgba(235,104,52,.16))}
html[data-theme="dark"] th.live{background-color:var(--sunk);
  background-image:linear-gradient(rgba(217,89,38,.26),rgba(217,89,38,.26))}
.live-card{border-left:4px solid var(--orange)}
.livehd{border-left:2px solid var(--orange)!important}
.rem{position:sticky;right:0;z-index:3;background:var(--surface);
  border-left:2px solid var(--rule);max-width:230px;min-width:230px;
  white-space:normal;line-height:1.32;font-weight:600;font-size:11.8px}
th.rem{z-index:5;background:var(--sunk)}
tbody tr:hover td.rem{background:var(--sunk)}
/* Every Remarks cell is sticky at z-index 3, so the rows scrolling up under the
   pinned row painted their remark over its own. Lift the pinned one a level
   (still under the header's REMARKS cell at 5). */
tr.pinned td.rem{background:var(--pinbg);z-index:4}
tr.noterow{display:none}
tr.pinned+tr.noterow td{background:var(--pinbg)}
.ins{margin-top:6px}
.ins h3{font-size:14.5px;font-weight:750;margin:18px 0 2px;letter-spacing:-.01em}
.ins .sz{font-weight:600;color:var(--muted);font-size:11px;display:block}
.ins table{margin-top:8px}
.ins td.lbl,.ins th.lbl{text-align:left;font-weight:750}
.ins tr.tot td{background:var(--sunk);font-weight:750}
.ins tr.sep td{border-top:2px solid var(--rule)}
.ins tr.newweek td{background:var(--hl)}
.ins tr.newweek td.lbl{font-weight:750}
.ins tr.newweek.sep td{border-top:2px solid var(--blue)}
.ins tr.today td,#weekly-t tr.today td{background:rgba(235,104,52,.10)}
html[data-theme="dark"] .ins tr.today td,html[data-theme="dark"] #weekly-t tr.today td{background:rgba(217,89,38,.18)}
.ins tr.today td.lbl,#weekly-t tr.today td.l{font-weight:750}
.ins tr.today.sep td{border-top:2px solid var(--orange)}
.ins tr.older td{background:var(--surface)}
td.live-card{border-left:4px solid var(--orange)}
tbody tr:hover td:not(.stick){background:var(--sunk)}
.stick,.stick2,.stick3,.stick4{position:sticky;background:var(--surface);z-index:2}
tr.pinned td{position:sticky;z-index:3;background:var(--pinbg);
  border-top:2px solid var(--blue);border-bottom:2px solid var(--blue);font-weight:700}
tr.pinned td.stick,tr.pinned td.stick2,tr.pinned td.stick3,tr.pinned td.stick4{z-index:4;background:var(--pinbg)}
tbody tr.pinned:hover td{background:var(--pinbg)}
tr.pinned td.nm::after{content:" \2605";color:var(--blue)}
.stick{left:0;width:38px;min-width:38px}
.stick2{left:38px;width:196px;min-width:196px;max-width:196px;white-space:normal;line-height:1.32}
/* 116px, not 78px. The widest date this column can hold is a May one -- "01 May
   2026" measures 94px at this weight -- and the cell spends 22px of its width on
   padding, so it needs 116. At 78 the year was clipped off every row. */
.stick3{left:234px;width:116px;min-width:116px;max-width:116px}
.stick4{left:350px;width:64px;min-width:64px;max-width:64px;border-right:2px solid var(--rule)}
/* A soft shadow on the inside edge of each frozen block, so it reads as
   frozen panes with the weeks sliding underneath, not as one more column. */
.stick4{box-shadow:5px 0 6px -4px rgba(0,0,0,.16)}
.rem{box-shadow:-5px 0 6px -4px rgba(0,0,0,.16)}
html[data-theme="dark"] .stick4{box-shadow:5px 0 7px -4px rgba(0,0,0,.6)}
html[data-theme="dark"] .rem{box-shadow:-5px 0 7px -4px rgba(0,0,0,.6)}
/* A week with no reading showed as a bare white cell, which looked like a
   rendering gap. A faint dash says "no figure" on purpose. */
#table tbody td:not(.rem):empty::before{content:"\2013";color:var(--muted);font-weight:500}
th.stick3,th.stick2,th.stick4{white-space:normal;line-height:1.25}
th.stick,th.stick2,th.stick3,th.stick4{z-index:4;background:var(--sunk)}
tbody tr:hover .stick,tbody tr:hover .stick2,tbody tr:hover .stick3,
tbody tr:hover .stick4{background:var(--sunk)}
tr:last-child td{border-bottom:0}

.tip{position:fixed;pointer-events:none;opacity:0;transition:opacity .1s;background:var(--surface);border:1.5px solid var(--border);border-radius:10px;padding:10px 12px;box-shadow:0 8px 28px rgba(0,0,0,.2);font-size:12.5px;z-index:50;max-width:250px;font-weight:600}
.tip .tv{font-size:15.5px;font-weight:750;font-variant-numeric:tabular-nums}
.tip .tn{color:var(--ink-2);margin-top:1px;font-weight:600}
.tip .tr{display:flex;align-items:center;gap:8px;margin-top:5px}
.tip .key{width:14px;height:3px;border-radius:2px;flex:none}

.sel{display:none;width:100%;font:inherit;font-weight:650;color:var(--ink);background:var(--surface);
  border:1.5px solid var(--border);border-radius:10px;padding:11px 12px;min-height:44px;margin:2px 0 14px}
.compact .opt{display:none}
#cols[hidden]{display:none}
/* Full table view: the project name and the figures, nothing else. The table
   sits in #table, so these outrank the width rules that show the note lines. */
#table.figs .opt,#table.figs .stick,#table.figs .stick3,#table.figs .stick4,
#table.figs .rem,#table.figs tr.noterow{display:none}
#table.figs .stick2{left:0;border-right:2px solid var(--rule);box-shadow:5px 0 6px -4px rgba(0,0,0,.16)}
html[data-theme="dark"] #table.figs .stick2{box-shadow:5px 0 7px -4px rgba(0,0,0,.6)}
#table.figs tr.focused td.stick2{border-left:3px solid var(--orange)}
/* DEVELOPER is the only free-width column, so the table handed it every spare
   pixel and pushed TODAY underneath the pinned Remarks column. Cap it and let
   it wrap instead -- the figures are what the page is for. */
.dev{max-width:250px;white-space:normal;line-height:1.3}
.tbar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
/* sort + filter (.flab is the focused bar label, so these are .fgl) */
.ssel{font:inherit;font-size:13.5px;font-weight:650;color:var(--ink-2);background:var(--surface);
  border:1.5px solid var(--border);border-radius:10px;padding:8px 11px;min-height:40px;max-width:100%}
.ssel.on{border-color:var(--blue);color:var(--ink)}
.thb{all:unset;cursor:pointer;display:inline;color:inherit;font:inherit;letter-spacing:inherit}
.thb:hover{text-decoration:underline}
.thb:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:3px}
.thb[data-on]{color:var(--blue)}
.fpanel{background:var(--sunk);border-radius:12px;padding:13px 14px 14px;margin:0 0 12px}
.fpanel[hidden],.fsum[hidden]{display:none}
.fpanel .chips{display:flex;margin:0;gap:6px}
.fpanel .chip{background:var(--surface);border-color:var(--border);padding:6px 11px;min-height:36px}
.fpanel .chip i{font-style:normal;font-weight:600;opacity:.65;margin-left:6px}
.fpanel .chip[aria-pressed="true"]{background:var(--blue);border-color:var(--blue)}
.fpanel .chip:disabled{opacity:.4}
.ftop{display:flex;gap:8px;align-items:center}
.ftop .sgin{flex:1 1 auto;max-width:520px;background:var(--surface)}
.ftop .ghost{flex:0 0 auto;margin-left:auto}
.frow{display:flex;gap:6px;flex-wrap:wrap;margin-top:9px}
.fdrop{font:inherit;font-size:13px;font-weight:650;color:var(--ink-2);background:var(--surface);
  border:1.5px solid var(--border);border-radius:9px;padding:6px 11px;min-height:36px;text-align:left}
.fdrop[aria-expanded="true"]{border-color:var(--ink-2)}
.fdrop.on{border-color:var(--blue);color:var(--blue)}
.fpanel .chips{margin-top:9px}
.fsum{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:13px;font-weight:650;color:var(--ink-2);margin:0 0 12px}
.fsum .ghost{padding:5px 11px;min-height:34px;font-size:12.5px}
.secnav .fnav{flex:0 0 auto;border-color:var(--blue);color:var(--blue);padding:6px 11px;font-size:12.5px}
.kpi .d.all{color:var(--ink-2)}
.fempty{padding:22px 14px;font-size:14px;color:var(--ink-2)}
@media(max-width:640px){.tbar .ssel{flex:1 1 200px;min-width:0}}
/* Analysis page. --s1..--s6 are the line colours for Compare projects. */
:root{--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100;--s5:#e87ba4;--s6:#008300}
html[data-theme="dark"]{--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500;--s5:#d55181;--s6:#0ca30c}
.askf{display:flex;gap:8px;margin:0 0 10px}
.askf .sgin{flex:1 1 auto;font-size:15px;min-height:44px}
.askf .ghost{flex:0 0 auto;background:var(--blue);border-color:var(--blue);color:#fff}
#homeask{margin:0 0 22px;max-width:760px}
#sec-analysis .chips{display:flex}
/* Map page (10 Dec 2026; see scripts/map.js) */
#sec-map{padding:10px}
#mpwrap{position:relative;display:block;height:640px;border:1px solid var(--border);border-radius:12px;overflow:hidden;font-size:14px;line-height:1.4}
#mpmap{position:absolute;inset:0;background:#e9edf2;z-index:0}
#mpmap.mpdraw,#mpmap.mpdraw .leaflet-interactive{cursor:crosshair}
#mppanel{position:absolute;top:0;right:0;bottom:0;width:380px;max-width:100%;z-index:1000;background:var(--surface);border-left:1px solid var(--border);box-shadow:-4px 0 18px rgba(0,0,0,.12);display:flex;flex-direction:column;min-height:0}
#mpwrap:not(.pnl) #mppanel{display:none}
#mpwrap.pnl #mpmap .leaflet-right{right:380px}
#mphandle{display:none}
#mpphead{display:flex;align-items:center;justify-content:flex-end;padding:6px 10px 0;flex:none}
#mpphead #mphandle{flex:1}
#sec-map .mpbtn{display:inline-flex;align-items:center;gap:5px;border:1px solid var(--border);background:var(--surface);color:var(--ink);border-radius:8px;padding:5px 11px;font:inherit;font-size:13px;font-weight:650;cursor:pointer;white-space:nowrap}
#mptop{display:none}
#mptop .nar{display:none}
#mpcard{position:absolute;left:10px;bottom:24px;z-index:650;width:min(440px,calc(100% - 20px));box-sizing:border-box;background:var(--surface);color:var(--ink);border:1px solid var(--border);border-radius:12px;box-shadow:0 6px 22px rgba(0,0,0,.18);padding:10px 12px}
#mpcard[hidden]{display:none}
#mpcard .ct{display:flex;align-items:baseline;gap:8px}
#mpcard .ct b{font-size:16px}
#mpcard .ct .note{margin:0;flex:1;min-width:0}
#mpcard .ct button{border:0;background:none;color:var(--muted);font-size:20px;line-height:1;cursor:pointer;padding:0 2px}
#mpcard .cl{font-size:13px;margin-top:3px}
/* What the pin colours mean, on the map itself: the full key is in the panel, which starts hidden. */
#sec-map .pk{display:flex;flex-wrap:wrap;gap:2px 12px;margin-top:4px;font-size:12.5px}
#sec-map .pk i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:-1px}
#mpcard .ca{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
#mpcard .ca .go{background:var(--ink);color:var(--surface);border-color:var(--ink)}
/* Full screen (her call, 15 Dec 2026): the Map page fills the window, with
   Home, the search box and Exit on a bar across the top. */
body.mpfull{overflow:hidden}
body.mpfull #sec-map{position:fixed;inset:0;z-index:1100;margin:0;padding:0;border:0;border-radius:0;max-width:none;box-shadow:none}
body.mpfull #mpwrap{position:absolute;top:52px;left:0;right:0;bottom:0;height:auto!important;border:0;border-radius:0}
body.mpfull #mpload{padding:68px 16px 0;margin:0}
body.mpfull #mptop{display:flex;position:absolute;top:0;left:0;right:0;height:52px;box-sizing:border-box;z-index:1150;align-items:center;gap:8px;padding:0 10px;background:var(--surface);border-bottom:1px solid var(--border)}
body.mpfull #mptopq{flex:1 1 auto;min-width:0;max-width:560px}
body.mpfull #mptopq .searchwrap{margin:0;max-width:none}
body.mpfull #mptopq #q{min-height:38px;padding:7px 12px}
body.mpfull #mptop .sp{flex:1 1 0}

#mpscroll{overflow-y:auto;flex:1;min-height:0;padding:0 0 30px;-webkit-overflow-scrolling:touch}
#sec-map .mpsec{border-bottom:1px solid var(--grid);padding:10px 14px}
#sec-map h3{margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);display:flex;align-items:center;gap:8px;font-weight:750}
#sec-map h3 .grow{flex:1}
#sec-map h3.click{cursor:pointer}
#sec-map .mpcount{font-size:15px}
#sec-map .mpcount b{font-size:18px}
#sec-map .row{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:5px 0}
#sec-map .lab{font-size:12px;color:var(--muted);min-width:62px}
#sec-map .chip{border:1px solid var(--border);background:var(--surface);color:var(--ink-2);border-radius:16px;padding:4px 10px;font:inherit;font-size:13px;cursor:pointer;white-space:nowrap}
#sec-map .chip.on{background:var(--ink);color:var(--surface);border-color:var(--ink)}
#sec-map .chip.sm{font-size:12px;padding:3px 9px}
#sec-map .seg{display:inline-flex;border:1px solid var(--border);border-radius:8px;overflow:hidden;flex-wrap:wrap}
#sec-map .seg button{border:0;background:var(--surface);color:var(--ink-2);padding:5px 10px;font:inherit;font-size:13px;cursor:pointer;border-right:1px solid var(--border)}
#sec-map .seg button:last-child{border-right:0}
#sec-map .seg button.on{background:var(--ink);color:var(--surface)}
#sec-map .mpsw{display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;margin:4px 0}
#sec-map .mpsw input{width:16px;height:16px;margin:0}
#sec-map .legend{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:12px;color:var(--muted);margin-top:6px}
#sec-map .legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:4px;vertical-align:-2px}
#sec-map .legend i.dot{border-radius:50%}
#sec-map .legend i.ln{height:0;width:16px;border-radius:0;border-top:4px solid var(--c);vertical-align:3px}
#sec-map .legend i.ln.dash{border-top-style:dashed;border-top-width:3px}
#sec-map .legend .br{flex-basis:100%;height:0}
#sec-map .note{font-size:12px;color:var(--muted);margin:6px 0 0}
#sec-map .dim{opacity:.6}
#sec-map .warn{color:#d0402b}
#sec-map .fgroups{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
#sec-map .fbody{margin-top:8px}
#sec-map .ticked{font-size:12px;color:var(--muted);margin-top:6px}
#sec-map .ticked a{margin-left:6px}
#sec-map input[type=search]{width:100%;box-sizing:border-box;padding:7px 10px;border:1px solid var(--border);border-radius:8px;font:inherit;font-size:14px;background:var(--surface);color:var(--ink)}
#sec-map select{padding:5px 8px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--ink);font:inherit;font-size:13px;max-width:100%}
#sec-map .mpdist{background:color-mix(in srgb,var(--blue) 6%,var(--surface))}
#sec-map .mpdist h2{margin:0;font-size:17px}
#sec-map .kp{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}
#sec-map .kp>div{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 8px}
#sec-map .kp small{display:block;color:var(--muted);font-size:11px}
#sec-map .kp b{font-size:15px}
#sec-map .kp div.w{grid-column:1/-1}
#sec-map .kp div.w small+small{margin-top:3px}
#sec-map .kp .pos{display:flex;flex-direction:column;gap:3px;margin:5px 0 3px;font-size:13px;color:var(--ink)}
#sec-map .kp .pos b,#sec-map .kp small b{font-size:inherit;display:inline;font-weight:700}
#sec-map .kp .pos .gp{margin:0 4px 0 0}
#sec-map .gp{display:inline-block;border-radius:5px;padding:0 6px;font-size:11px;font-weight:650;line-height:18px}
#sec-map .gp.b40{background:#fdecd6;color:#8a4b00}#sec-map .gp.m40{background:#e3eefb;color:#1b55a3}#sec-map .gp.t20{background:#ddf2e8;color:#0f6a49}
#sec-map .grp{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px;border:1px solid var(--border)}
#sec-map .grp caption{caption-side:top;text-align:left;font-size:12px;font-weight:650;padding:0 0 4px;color:var(--ink)}
#sec-map .grp th{text-align:left;font-size:11px;font-weight:650;color:var(--muted);padding:5px 6px;border-bottom:1px solid var(--border);background:none;position:static}
#sec-map .grp td{padding:5px 6px;border-bottom:1px solid var(--grid)}
#sec-map .grp td,#sec-map .grp th{white-space:normal}
#sec-map .grp td:last-child,#sec-map .grp th:last-child{text-align:right}
#sec-map .grp td.hit{background:color-mix(in srgb,var(--blue) 14%,transparent);font-weight:650}
#sec-map .mplist{list-style:none;margin:0;padding:0}
#sec-map .mplist li{display:grid;grid-template-columns:10px 1fr auto;gap:8px;align-items:center;padding:7px 14px;border-bottom:1px solid var(--grid);cursor:pointer}
#sec-map .mplist li:hover,#sec-map .mplist li.sel{background:color-mix(in srgb,var(--blue) 7%,transparent)}
#sec-map .mplist .dt{width:10px;height:10px;border-radius:50%}
#sec-map .mpalist li{grid-template-columns:12px 1fr auto}
#sec-map .mpalist .dt{width:12px;height:12px;border-radius:3px;border:1px solid #9aa3af}
#sec-map .mplist .nm{font-weight:650;font-size:13px}
#sec-map .mplist .sub{font-size:12px;color:var(--muted)}
#sec-map .mplist .fig{text-align:right;font-size:12px;white-space:nowrap}
#sec-map .mplist .fig b{font-size:13px}
#sec-map .mpnomap li{grid-template-columns:1fr auto;cursor:default}
#sec-map .bar{height:4px;background:var(--grid);border-radius:2px;margin-top:3px;overflow:hidden}
#sec-map .bar i{display:block;height:100%}
#sec-map .mpmore{display:block;margin:8px 14px;padding:7px;text-align:center;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--blue);font:inherit;cursor:pointer;width:calc(100% - 28px)}
#sec-map .mptabs{display:flex;padding:8px 14px;border-bottom:1px solid var(--grid)}
#sec-map .mptabs button{flex:1;border:1px solid var(--border);background:var(--surface);color:var(--ink-2);padding:7px 6px;font:inherit;font-size:14px;cursor:pointer}
#sec-map .mptabs button:first-child{border-radius:8px 0 0 8px}#sec-map .mptabs button:last-child{border-radius:0 8px 8px 0;border-left:0}
#sec-map .mptabs button.on{background:var(--ink);color:var(--surface);border-color:var(--ink)}
#sec-map .mptag{position:absolute;left:10px;bottom:22px;z-index:500;background:rgba(255,255,255,.93);color:#1d2430;border:1px solid #dde2ea;border-radius:8px;padding:4px 8px;font-size:12px;max-width:60%;pointer-events:none}
#sec-map .mptip{font-size:12px;padding:3px 7px}
#sec-map .mplab{background:none;border:0}
#sec-map .mplab div{transform:translate(-50%,-50%);display:inline-block;background:rgba(255,255,255,.88);border-radius:6px;padding:1px 6px;font-size:11px;line-height:1.25;text-align:center;white-space:nowrap;color:#1d2430;box-shadow:0 1px 2px rgba(0,0,0,.15);pointer-events:none}
#sec-map .mplab div b{font-size:12px}
#sec-map .mplab div small{display:block;color:#5d6676;font-size:10px}
#sec-map .mptool[hidden]{display:none}
#sec-map .mptool{display:block;background:#fff;color:#1d2430;border:2px solid rgba(0,0,0,.2);border-radius:6px;padding:5px 9px;font:600 12.5px system-ui,-apple-system,"Segoe UI",sans-serif;cursor:pointer;box-shadow:none;min-width:30px}
#sec-map .mptool.on{background:#111827;color:#fff}
#sec-map .mpreg{display:flex;border:2px solid rgba(0,0,0,.2);border-radius:6px;overflow:hidden;background:#fff}
#sec-map .mpreg button{border:0;background:#fff;color:#1d2430;padding:5px 10px;font:600 12.5px system-ui,-apple-system,"Segoe UI",sans-serif;cursor:pointer}
#sec-map .mpreg button+button{border-left:1px solid #d5dae1}
#sec-map .mpreg button.on{background:#111827;color:#fff}
#sec-map .pc{min-width:230px;color:#1d2430}
#sec-map .pc h4{margin:0 0 2px;font-size:15px}
#sec-map .pc .sub{color:#5d6676;font-size:12px;margin-bottom:6px}
#sec-map .pc table{border-collapse:collapse;width:100%;font-size:13px}
#sec-map .pc td{padding:2px 0;vertical-align:top;border:0;background:none}
#sec-map .pc td:first-child{padding-right:12px;white-space:nowrap;color:#3d4553}
#sec-map .pc td:last-child{text-align:right;font-weight:650}
#sec-map .pc td small{font-weight:400;color:#5d6676}
#sec-map .pc .st{display:inline-block;border-radius:5px;padding:0 6px;font-size:12px;color:#fff;margin-bottom:4px}
#sec-map .pc .acts .go{display:block;margin-top:8px;text-align:center;background:#111827;color:#fff;border-radius:7px;padding:7px;text-decoration:none;font-weight:650}
#sec-map .pc .acts2{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:8px;font-size:12.5px}
#sec-map .pc .pinby{font-size:11px;color:#5d6676;margin-top:6px}
#sec-map .mpradii{margin:2px 0 4px}
#mpsv{position:absolute;inset:0;z-index:1200;background:#111;display:flex;flex-direction:column}
#mpwrap[hidden],#mpsv[hidden]{display:none}
#mpsv .svbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:8px 12px;background:#fff;color:#1d2430;font-size:13px}
#mpsv .svbar button{margin-left:auto;font:inherit;padding:5px 12px;border-radius:8px;border:1px solid #ccc;background:#fff;cursor:pointer}
#mpsv #mpsvpano{flex:1;min-height:0;color:#fff}
#mpsv #mpsvpano .note{color:#ddd;padding:16px}
@media (max-width:760px){
  #sec-map{padding:0;border-radius:12px;overflow:hidden}
  #mpwrap{display:block;border:0;border-radius:0}
  #mppanel{position:absolute;top:auto;left:0;right:0;bottom:0;width:auto;border-left:0;border-top:1px solid var(--border);border-radius:14px 14px 0 0;box-shadow:0 -4px 18px rgba(0,0,0,.12);z-index:1000;height:var(--sheet,132px);transition:height .2s}
  #mpwrap.pnl #mpmap .leaflet-right{right:0}
  #mpphead{padding:0 10px}
  #mptop .wide{display:none}
  #mptop .nar{display:inline}
  #mppanel.drag{transition:none}
  #mphandle{display:block;padding:9px 0 7px;cursor:grab;touch-action:none}
  #mphandle i{display:block;width:40px;height:5px;border-radius:3px;background:#c7ccd4;margin:0 auto}
  #mpwrap.pnl .mptag{bottom:calc(var(--sheet,132px) + 10px)}
}
/* Market page (NAPIC, 8 Dec 2026) */
#sec-market h3{font-size:15px;font-weight:750;margin:22px 0 4px}
#sec-market .mkctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
#sec-market select{font:inherit;font-size:14px;padding:7px 10px;border-radius:10px;border:1px solid var(--border);background:var(--surface);color:var(--ink);max-width:100%}
#sec-market .mkchips{display:flex;flex-wrap:wrap;gap:6px}
#sec-market .mkchip{font:inherit;font-size:13px;font-weight:650;padding:5px 11px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--ink-2);cursor:pointer}
#sec-market .mkchip.on{background:var(--blue);border-color:var(--blue);color:#fff}
#sec-market .mkmapbox{margin:2px 0 14px}
#sec-market .mkmaptop{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;font-size:13px;color:var(--muted)}
#sec-market #mkmap{height:320px;border:1px solid var(--border);border-radius:10px;background:var(--sunk);z-index:0}
@media (max-width:640px){#sec-market #mkmap{height:230px}}
/* auto-fit, and values that may wrap: with auto-fill and nowrap a long figure ran
   under the next box ("M40 nationally", 24 Dec 2026). */
#sec-market .mkkpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0 4px}
#sec-market .mkkpi{background:var(--sunk,rgba(0,0,0,.04));border-radius:12px;padding:10px 12px}
#sec-market .mkkpi .k{font-size:11px;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);font-weight:700}
#sec-market .mkkpi .v{font-size:21px;font-weight:750;margin-top:2px;overflow-wrap:break-word}
#sec-market .mkkpi .s{font-size:12px;color:var(--muted)}
#sec-market .mkkpi .v.long{font-size:16px;white-space:normal;line-height:1.3;margin-top:5px}
#sec-market .mkjump{color:var(--blue);font-weight:650;text-decoration:none}
#sec-market .mkwarn{border-left:3px solid var(--orange);border-radius:8px;padding:8px 12px;font-size:13px;margin:6px 0 10px;background:color-mix(in srgb,var(--orange) 8%,transparent)}
#sec-market .mkscroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
#sec-market table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}
#sec-market th{font-size:11px;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);font-weight:700;text-align:right;padding:7px 9px;border-bottom:1.5px solid var(--rule,var(--border));white-space:nowrap}
#sec-market td{padding:7px 9px;border-bottom:1px solid var(--grid,var(--border));text-align:right;white-space:nowrap}
#sec-market th.l,#sec-market td.l{text-align:left}
#sec-market td.nm{font-weight:650;white-space:normal;min-width:170px}
#sec-market .sm{display:block;font-size:11.5px;color:var(--muted);font-weight:500}
#sec-market .thin{color:var(--muted)}
#sec-market svg text{font:600 11px system-ui,-apple-system,"Segoe UI",sans-serif;fill:var(--muted)}
#sec-market .mkleg{display:flex;gap:14px;font-size:12.5px;color:var(--muted);margin:6px 0 0;flex-wrap:wrap}
#sec-market .mkleg i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
#sec-market .mkmore{font:inherit;font-size:13px;font-weight:650;margin-top:10px;padding:6px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface);color:var(--blue);cursor:pointer}
#sec-market .mkcand{border:1px solid color-mix(in srgb,var(--check,#7a4fd6) 45%,var(--border));border-radius:12px;padding:11px 13px;margin:10px 0}
#sec-market .mkcand .pn{font-weight:750;margin-right:8px}
#sec-market .mkcand .pt{font-size:12.5px;color:var(--muted)}
#sec-market .mkopt{border-top:1px solid var(--grid,var(--border));margin-top:9px;padding-top:9px}
#sec-market .mkopt .on{font-weight:700}
#sec-market .mkopt .fig{font-size:12.5px;color:var(--muted);margin:2px 0 6px}
#sec-market .ticks{list-style:none;margin:0 0 8px;padding:0;font-size:13px}
#sec-market .ticks li{margin:2px 0;padding-left:20px;text-indent:-20px}
#sec-market .ticks .y::before{content:"\2713";color:var(--blue);font-weight:800;display:inline-block;width:20px;text-indent:0}
#sec-market .ticks .n::before{content:"\2717";color:var(--orange);font-weight:800;display:inline-block;width:20px;text-indent:0}
#sec-market .mkopts{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
#sec-market .mkopts a{font-size:13px;font-weight:650;padding:5px 11px;border-radius:10px;border:1px solid var(--border);text-decoration:none;color:var(--ink-2)}
#sec-market .mkopts a.yes{border-color:var(--blue);color:var(--blue)}
#sec-market .mkhint{font-size:12px;color:var(--muted)}
#sec-market .mkgp{display:inline-block;border-radius:6px;padding:0 7px;font-size:12px;font-weight:700;line-height:20px;letter-spacing:0;text-transform:none;margin-left:8px;vertical-align:3px}
#sec-market td .mkgp{margin-left:0;vertical-align:0}
#sec-market td .mkgp + .sm{margin-left:6px}
#sec-market td.ihit{box-shadow:inset 0 0 0 999px color-mix(in srgb,var(--blue) 12%,transparent);font-weight:700}
#sec-market td.nw{white-space:nowrap}
#sec-market .mkgp.b40{background:color-mix(in srgb,var(--orange) 22%,transparent)}
#sec-market .mkgp.m40{background:color-mix(in srgb,var(--blue) 18%,transparent)}
#sec-market .mkgp.t20{background:color-mix(in srgb,#199e70 22%,transparent)}
#sec-market tr.isel td{box-shadow:inset 0 0 0 999px color-mix(in srgb,var(--blue) 10%,transparent);font-weight:700}
#sec-market #mkinc tr[data-k]{cursor:pointer}
#sec-market #mkinc th{cursor:pointer}
#sec-market .up{color:#199e70}#sec-market .dn{color:var(--orange)}
@media (max-width:640px){#sec-market .mkkpis{grid-template-columns:1fr 1fr}#sec-market .mkkpi .v{font-size:17px}#sec-market .hidem{display:none}#sec-market select{width:100%}}
/* Market tabs, Prices | Supply | Buyers (her calls, 21 Dec 2026), and the Supply tab's tables */
#sec-market .mktabs{display:inline-flex;border:1px solid var(--rule,var(--border));border-radius:12px;overflow:hidden;margin:2px 0 4px;background:var(--surface)}
#sec-market .mktab{font:inherit;font-size:15px;font-weight:700;border:0;background:transparent;color:var(--ink-2);padding:0 22px;min-height:40px;cursor:pointer}
#sec-market .mktab+.mktab{border-left:1px solid var(--rule,var(--border))}
#sec-market .mktab.on{background:var(--accent,var(--blue));color:var(--on-accent,#fff)}
#sec-market .mkflag{border-left:4px solid var(--blue);border-radius:10px;padding:8px 12px;font-size:13.5px;margin:4px 0 10px;background:color-mix(in srgb,var(--blue) 8%,transparent)}
#sec-market .mktwo{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 28px}
@media (max-width:900px){#sec-market .mktwo{grid-template-columns:minmax(0,1fr)}}
#sec-market details{margin:8px 0 4px;font-size:13.5px}
#sec-market summary{cursor:pointer;color:var(--blue-ink,var(--blue));font-weight:700;padding:6px 0}
#sec-market tr.tot td{font-weight:700;border-top:1.5px solid var(--rule,var(--border))}
#sec-market tr.grp td{color:var(--muted);font-size:12px;padding-top:12px}
#sec-market th.s{cursor:pointer}
#sec-market .mktag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:9px;background:var(--sunk);color:var(--muted);margin-left:4px;font-weight:600;vertical-align:1px}
#sec-market svg text.ink{fill:var(--ink)}
#sec-market .mkc svg{display:block}
@media (max-width:640px){#sec-market .mktabs{display:flex}#sec-market .mktab{flex:1;padding:0 6px}}
#anex{margin:0 0 14px;gap:6px}
#anex[hidden]{display:none!important}
.anfold{background:none;border-color:var(--border);margin-left:auto}
#anex .chip{padding:5px 10px;min-height:34px;font-size:12.5px}
.anread{background:var(--sunk);border-radius:10px;padding:10px 13px;margin:0 0 14px;font-size:13.5px}
.anread[hidden]{display:none}
.anread p{margin:0 0 6px}
.anread .chips{margin:0}
.anread .chip{background:var(--surface);border-color:var(--border)}
#antabs{border-top:1.5px solid var(--rule);padding-top:14px;margin:0 0 12px}
.anrow{display:flex;gap:8px 10px;flex-wrap:wrap;align-items:flex-end}
.anf{display:flex;flex-direction:column;gap:3px;font-size:12px;font-weight:700;color:var(--ink-2);min-width:0}
.anf .ssel{max-width:230px}
.anf .sgin{flex:none;width:100%}
.anwide{flex:1 1 280px;max-width:420px}
.anchips{margin:10px 0 0}
.anchip{background:var(--pinbg);color:var(--ink)}
#anout{margin-top:18px}
.anhead{font-size:17px;font-weight:750;margin:0 0 6px;letter-spacing:-.01em}
.anline{font-size:15px;margin:0 0 6px}
#anout>.note{margin:0 0 12px}
.anbtns{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}
.anbtns .ghost{padding:6px 12px;min-height:36px;font-size:12.5px}
.anchart{margin:0 0 14px}
.antab td.nm{white-space:normal;min-width:170px}
.ankpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:0 0 14px}
.ankpi{border:1px solid var(--border);border-radius:10px;padding:12px 14px;background:var(--surface);color:var(--ink);font:inherit;text-align:left;display:flex;flex-direction:column;justify-content:flex-start;width:100%}
button.ankpi{cursor:pointer}button.ankpi:hover{border-color:var(--blue)}
#hometiles{margin:16px 0 0;grid-template-columns:repeat(4,minmax(0,1fr))}
@media (max-width:700px){#hometiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
#homejump{display:none;width:100%;margin-top:12px}
@media (max-width:900px){#homejump{display:block}}
.hometwo{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:0 14px;align-items:stretch}
.hometwo h2{font-size:18px}
@media (max-width:900px){.hometwo{grid-template-columns:minmax(0,1fr)}}
.ankpi span{display:block;font-size:12.5px;color:var(--ink-2)}.ankpi b{display:block;font-size:24px;letter-spacing:-.02em;margin:2px 0}
.anpts{margin:0 0 12px;padding-left:20px;font-size:15px;max-width:86ch}.anpts li{margin:6px 0}
.ansub{font-size:14.5px;margin:18px 0 6px}
.antwo{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,470px),1fr));gap:0 20px}
@media (max-width:640px){.ankpis{grid-template-columns:1fr 1fr}.ankpi{padding:10px 11px}.ankpi b{font-size:21px}.antwo .antab td,.antwo .antab th{padding-left:7px;padding-right:7px}}
.anheat td:not(.l){text-align:right;line-height:1.35}.anheat td small{display:block;color:var(--ink-2);font-weight:400;font-size:12px}
.anheat td.few{color:var(--muted);font-weight:400;font-size:12px}
.anwk{overflow-x:auto}.anwk svg{min-width:600px;display:block}.anwk.fit svg{min-width:0}
.anlink{all:unset;cursor:pointer;font-weight:700}
.anlink:hover{text-decoration:underline}
.anlink:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:3px}
.hit:focus-visible{outline:2px solid var(--blue);outline-offset:-2px}
.hit:focus:not(:focus-visible){outline:none}
@media(max-width:640px){
  .anf{flex:1 1 calc(50% - 10px)} .anf .ssel{max-width:100%;width:100%}
  #antabs .chip{padding:6px 10px;font-size:12.5px;min-height:36px}
  .antab td.nm{min-width:130px}
}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}
.bar button{flex:1 1 auto;min-width:150px}
/* Seventeen trackers in one flat row pushed the table below the fold, so they
   are split into a labelled Areas row and a labelled Developers row. The label
   sits in a fixed gutter so both rows of buttons start on the same line. */
.nav{margin-bottom:16px}
.navrow{display:flex;align-items:flex-start;gap:12px}
.navrow+.navrow{margin-top:9px;padding-top:9px;border-top:1.5px solid var(--rule)}
.navlab{flex:none;width:74px;padding-top:12px;font-size:10.5px;font-weight:800;
  letter-spacing:.08em;text-transform:uppercase;color:var(--ink-2)}
.navbtns{flex:1;display:flex;gap:8px;flex-wrap:wrap}
.navbtns button{flex:0 1 auto;min-width:118px}
/* The area sheets are the daily drivers, so their row gets the wider buttons. */
.navrow.areas .navbtns button{flex:1 1 auto;min-width:150px}
@media(max-width:640px){
  .navrow{display:block}
  .navlab{width:auto;padding:0 0 7px}
  .navbtns button{flex:1 1 auto;min-width:calc(50% - 4px)}
  /* Thirteen developers two-up pushed the table most of a screen down the
     page, so on phones they go three-up and lose a little padding. The four
     area sheets stay two-up -- they are the ones tapped every morning. */
  .navrow.devs .navbtns button{min-width:calc(33.333% - 6px);
    font-size:12.5px;padding:8px 5px;min-height:36px}
}
/* Home page: the tracker buttons become tiles with a project count. Inside a
   tracker they are gone, and the sticky bar carries Home + a switcher. */
.homehead{font-size:28px;font-weight:800;letter-spacing:-.02em;margin:8px 0 4px}
#home>.note{font-size:14px;margin-bottom:14px}
/* Home: Areas and Developers are two separate panels, each with its own
   heading, instead of two rows under one small gutter label. */
#home .nav{display:grid;gap:14px}
#home .navrow{display:block;margin:0;padding:14px 16px 16px;border:2px solid var(--gold);
  border-radius:12px;background:var(--surface)}
#home .navrow+.navrow{margin-top:0;border-top:2px solid var(--gold)}
#home .navlab{display:none}
#home .navcap{font-size:12.5px;color:var(--muted);margin:0 0 11px}
/* Home opens on just two choices, Areas and Developers; tapping one reveals
   that group's tracker buttons underneath (tap again to fold it away). */
.homepick{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.homepick button{display:flex;flex-direction:column;align-items:flex-start;gap:4px;text-align:left;
  padding:16px 18px;min-height:84px;border-radius:12px}
.homepick .hp{display:flex;align-items:center;gap:8px;font-size:19px;font-weight:800}
.homepick .hp::after{content:'\25BE';font-size:14px;color:var(--muted);transition:transform .15s}
.homepick button[aria-expanded="true"] .hp::after{transform:rotate(180deg)}
.homepick .hs{font-size:12.5px;font-weight:500;color:var(--muted)}
.homepick button[aria-expanded="true"]{background:var(--goldsoft);border-color:var(--gold);color:var(--ink)}
/* Tracker buttons on the home page take the logo yellow: a tint on hover,
   the light tint while pressed (the tap that opens the tracker). */
#home .navbtns button{border-color:rgba(193,144,68,.55)}
#home .navbtns button:hover{background:rgba(193,144,68,.10);border-color:var(--gold)}
#home .navbtns button:active,#home .homepick button:active{background:var(--goldsoft);border-color:var(--gold);color:var(--ink)}
@media(max-width:640px){.homepick button{padding:13px 14px;min-height:76px}.homepick .hp{font-size:17px}}
#home .navbtns button{display:inline-flex;align-items:center;justify-content:center;gap:6px;flex-wrap:wrap}
#home .navbtns .tn{display:inline-flex;align-items:center;gap:5px}
#home .navbtns .tc{font-size:11px;font-weight:650;color:var(--muted)}
#home .navbtns button[aria-pressed="true"] .tc{color:inherit;opacity:.85}
.secnav .home{flex:0 0 auto;padding:6px 11px;font-size:12.5px}
.secnav .back{border-color:var(--blue);color:var(--blue)}
.pname{font-weight:inherit;text-decoration:underline dotted var(--muted);text-underline-offset:3px}
.pname:hover{text-decoration:underline solid}
.secnav .tsel{flex:0 0 auto;font:inherit;font-size:14px;font-weight:800;color:var(--ink);
  background:var(--surface);border:1.5px solid var(--blue);border-radius:9px;padding:6px 28px 6px 10px;
  max-width:190px;appearance:none;-webkit-appearance:none;cursor:pointer;
  background-image:linear-gradient(45deg,transparent 50%,var(--blue) 50%),linear-gradient(135deg,var(--blue) 50%,transparent 50%);
  background-position:calc(100% - 15px) 52%,calc(100% - 10px) 52%;background-size:5px 5px;background-repeat:no-repeat}
.secnav .sep{flex:0 0 auto;width:1.5px;height:20px;background:var(--rule);margin:0 4px}
#pickedName{margin:2px 0 13px}
#pickedName .pn{display:block;font-size:19px;font-weight:750;letter-spacing:-.015em}
#pickedName .pd{display:block;font-size:13px;font-weight:650;color:var(--muted);margin-top:2px}
.dl{display:flex;gap:10px;flex-wrap:wrap}
.dl[hidden]{display:none}
#dlmore{margin-bottom:10px}
.dl a{text-decoration:none;display:inline-flex;align-items:center;gap:8px}
.dlsz{font-size:11px;font-weight:700;color:var(--ink-2);opacity:.75;
  font-variant-numeric:tabular-nums}
/* Footer box in a light tint of the logo's yellow, edged in the full yellow. */
.foot{color:var(--ink);background:var(--goldsoft);border:1.5px solid var(--gold);font-size:12.5px;margin-top:22px;line-height:1.7;
  font-weight:500;padding:10px 14px;border-radius:10px}
.foot b{font-weight:800}
.hide{display:none!important}

/* Sold-out rows stay in the table, greyed and tagged; the charts drop them. */
tr.soldout td{color:var(--muted)}
.prtag{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:20px;background:var(--goldsoft);
  border:1px solid var(--gold);color:var(--gold);font:750 10px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;
  letter-spacing:.05em;vertical-align:1px;white-space:nowrap;cursor:pointer}
.prtag:hover{background:var(--gold);color:#fff}
.sotag{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:20px;background:var(--sunk);
  border:1px solid var(--rule);color:var(--muted);font-size:10px;font-weight:750;letter-spacing:.05em;
  text-transform:uppercase;vertical-align:1px;white-space:nowrap}
/* A project TEDUH did not answer for today: its figure is the last complete
   reading, tagged with that date so it is never read as today's number.
   From 15 Nov 2026 TEDUH's database ran out of disk and 45 big projects
   stopped answering; the scraper writes no row for them (never a part sum). */
.stag{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:20px;background:transparent;
  border:1px solid var(--orange);color:var(--orange);font-size:10px;font-weight:750;letter-spacing:.05em;
  text-transform:uppercase;vertical-align:1px;white-space:nowrap}
td.stale,tr.stale td{color:var(--muted);font-style:italic}
/* Price columns and panel (website only, 8 Dec 2026). Gold marks the
   TEDUH price group, as in the draft she approved. */
.ext{color:var(--orange);font-weight:650}
.pbars{display:grid;grid-template-columns:auto 1fr auto;gap:8px 10px;align-items:center;font-size:13px;margin:4px 0 8px}
.pbars .lab{white-space:nowrap;color:var(--ink-2);font-weight:600;font-variant-numeric:tabular-nums}
.pbar{display:flex;height:22px;border-radius:6px;overflow:hidden;background:var(--sunk)}
.pbar .sd{background:var(--blue)} .pbar .us{background:var(--track)}
.pbars .cnt{white-space:nowrap;font-variant-numeric:tabular-nums;color:var(--ink-2)}
#prcard h3{font-size:15px;font-weight:750;margin:18px 0 6px}
#prcard .prodd{border-left:3px solid var(--orange);padding:6px 0 6px 10px;margin:0 0 12px;max-width:80ch}
.prtag.odd{border-color:var(--orange);color:var(--orange-ink)}
#prcard .prfoot{font-size:12px;color:var(--muted);margin-top:10px}
#prcard .kpi .v{font-size:22px}
@media (max-width:640px){#prcard .kpi .v{font-size:18px}}

/* Sticky section shortcuts under the tracker buttons. */
.secnav{position:sticky;top:0;z-index:30;display:flex;align-items:center;gap:4px;margin:10px -4px 0;
  padding:7px 4px;background:var(--plane);overflow-x:auto;white-space:nowrap;
  border-bottom:1.5px solid var(--rule);-webkit-overflow-scrolling:touch}
.secnav a{flex:0 0 auto;padding:6px 11px;border-radius:8px;font-size:12.5px;font-weight:700;
  color:var(--ink-2);text-decoration:none}
.secnav a:hover{background:var(--sunk)}
.secnav .sotoggle{flex:0 0 auto;margin-left:auto}
.secnav .sotoggle+.sotoggle{margin-left:4px}
.chip[aria-pressed="true"] .toptag{border-color:#fff;color:#fff}
tr.morerow td{padding:8px 10px;background:var(--sunk);border-right:0}
tr.morerow .ghost{font-size:12px;padding:5px 11px}
.pn .toptag,.ins h3 .toptag{vertical-align:middle}
.ins td.best{background:var(--hl)}
/* Sticky header: opaque base plus the tint, or rows show through it. */
.ins th.best{background-color:var(--sunk);background-image:linear-gradient(var(--hl),var(--hl))}
.ins th.best{color:var(--blue)}
.ins th.best .toptag{margin-left:5px;vertical-align:1px}
.toptag{display:inline-block;margin-left:7px;padding:1px 7px;border-radius:20px;background:transparent;
  border:1px solid var(--blue);color:var(--blue);font-size:10px;font-weight:800;letter-spacing:.05em;
  text-transform:uppercase;vertical-align:1px;white-space:nowrap}

/* A picked search result is outlined in every section until cleared. */
.fbar{stroke:var(--orange);stroke-width:2.5}
.flab{fill:var(--orange);font-weight:800}
tr.focused td.stick{border-left:3px solid var(--orange)}
.fchip{position:fixed;left:50%;transform:translateX(-50%);bottom:14px;z-index:60;display:flex;align-items:center;gap:9px;
  background:var(--surface);border:1.5px solid var(--orange);border-radius:22px;padding:8px 10px 8px 14px;
  font-size:13px;font-weight:700;color:var(--ink);box-shadow:0 6px 22px rgba(0,0,0,.16);max-width:88vw}
/* Both set display:flex, which beats the hidden attribute, so an empty chip
   showed as a small blob and the section bar stayed up on Pre-launch. */
.fchip[hidden],.secnav[hidden]{display:none}
.cmpbar{position:fixed;left:50%;transform:translateX(-50%);bottom:14px;z-index:61;display:flex;align-items:center;gap:8px;
  background:var(--surface);border:1.5px solid var(--blue);border-radius:14px;padding:8px 8px 8px 14px;
  font-size:13px;font-weight:700;color:var(--ink);box-shadow:0 6px 22px rgba(0,0,0,.16);width:max-content;max-width:min(92vw,720px)}
.cmpbar[hidden]{display:none}
.cmpbar .cn{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.cmpbar button{flex:0 0 auto;font:inherit;font-size:13px;border-radius:9px;padding:7px 11px;min-height:36px;cursor:pointer;
  border:1.5px solid var(--border);background:var(--surface);color:var(--ink-2)}
.cmpbar .go{background:var(--blue);border-color:var(--blue);color:#fff}
.cmpbar button:disabled{opacity:.45;cursor:default}
.pname.pick{display:inline-flex;align-items:flex-start;gap:7px;text-decoration:none}
.tickbox{flex:0 0 auto;width:16px;height:16px;margin-top:1px;border:1.5px solid var(--blue);border-radius:4px;background:var(--surface);box-sizing:border-box}
.pname.pick[aria-pressed="true"] .tickbox{background:var(--blue) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='M3.5 8.5l3 3 6-7' fill='none' stroke='%23fff' stroke-width='2.2'/%3E%3C/svg%3E") center/12px no-repeat}
.fchip .fn{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fchip .dot{width:8px;height:8px;border-radius:50%;background:var(--orange);flex:0 0 auto}
.fchip button{border:0;background:var(--sunk);border-radius:50%;width:22px;height:22px;font:inherit;
  cursor:pointer;color:var(--ink-2);line-height:1;flex:0 0 auto}

/* Big trackers swap the chip wall for a searchable dropdown. */
.sel.force{display:block;max-width:520px;margin:2px 0 16px}

@media(max-width:640px){
  .wrap{padding:14px 11px 52px}
  h1{font-size:19px} h2{font-size:16px}
  h1.brand img{height:auto}
  .card{padding:14px;border-radius:12px}
  .kpis{grid-template-columns:repeat(2,1fr);gap:9px}
  .kpi{padding:12px 13px} .kpi .v{font-size:25px} .hero .v{font-size:32px}
  table{font-size:12.5px} th,td{padding:8px 9px}
  th,td{padding:7px 7px}
  .stick{width:26px;min-width:26px}
  .stick2{left:26px;max-width:98px;min-width:98px;font-size:11.5px}
  /* APDL date is dropped on phones -- four frozen columns would leave almost
     nothing for the figures. It is still in the Excel trackers. */
  .stick3{display:none}
  .stick4{left:124px;width:46px;min-width:46px;max-width:46px;font-size:11.5px}
  /* On phones the Remarks column is replaced by a full-width line under each
     project, and the # column is dropped -- together they were leaving 12px of
     338px for the actual figures. */
  .rem{display:none}
  .stick{display:none}
  .stick2{left:0;max-width:112px;min-width:112px}
  .stick4{left:112px}
  tr.noterow{display:table-row}
  /* The pinned row sticks; its note line has to as well (fixHead sets top),
     or the pinned project's remark scrolled away on its own. */
  tr.pinnedNote td{position:sticky;z-index:3}
  tr.noterow td{background:var(--sunk);border-right:0;padding:0}
  tr.noterow .notebox{position:sticky;left:0;width:calc((100vw - 46px) / var(--z,1));
    white-space:normal;line-height:1.35;font-size:11.5px;font-weight:600;
    color:var(--ink-2);padding:7px 10px;box-sizing:border-box}
  tr.noterow .notebox b{font-weight:750;color:var(--muted);letter-spacing:.04em;font-size:10px}
  th{font-size:10.5px;letter-spacing:.01em}
  .sel{display:block} .chips{display:none}
  .scroll.tall{max-height:64vh}
}
/* Phone layouts for the weekly tracker: Cards (one project per card, every
   week one tap away) or the Table, which can be zoomed out to fit more weeks.
   Desktop never sees the switch. */
.seg{display:inline-flex;border:1.5px solid var(--border);border-radius:10px;overflow:hidden;flex:none}
.seg button{border:0;background:var(--surface);font:inherit;font-size:12.5px;font-weight:700;
  color:var(--ink-2);padding:7px 12px;min-height:38px;cursor:pointer}
.seg button+button{border-left:1.5px solid var(--border)}
.seg button[aria-pressed="true"]{background:var(--ink);color:var(--surface)}
#pcards{display:none}
.tbar .vonly{display:none}
.pgrp{font-weight:800;font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--ink-2);margin:16px 2px 7px}
.pgrp:first-child{margin-top:2px}
.pcard{border:1.5px solid var(--rule);border-radius:12px;background:var(--surface);padding:11px 12px 10px;margin-bottom:10px}
.pcard.pinned{border-color:var(--blue);background:var(--pinbg)}
.pcard.focused{border-color:var(--orange);box-shadow:0 0 0 1.5px var(--orange) inset}
.pcard.soldout .pcn,.pcard.soldout td{color:var(--muted)}
.pch{display:flex;justify-content:space-between;align-items:baseline;gap:10px}
.pcn{font-weight:750;font-size:14.5px;line-height:1.3;color:var(--ink)}
.pcu{flex:none;font-size:12px;font-weight:700;color:var(--ink-2);font-variant-numeric:tabular-nums}
.pcm{font-size:11.5px;color:var(--muted);font-weight:600;margin-top:2px;line-height:1.35}
table.pct{margin-top:9px;border:1px solid var(--grid);border-radius:9px;overflow:hidden;font-size:12.5px}
table.pct th{position:static;padding:6px 9px;font-size:10.5px}
table.pct td{padding:7px 9px}
table.pct tr:last-child td{border-bottom:0}
table.pct td.l{font-weight:700;color:var(--ink-2)}
table.pct tr.live td.l{color:var(--orange)}
.pcmore{display:block;width:100%;margin-top:8px;border:1.5px dashed var(--rule);background:transparent;
  border-radius:9px;font:inherit;font-size:12.5px;font-weight:700;color:var(--blue);padding:8px;cursor:pointer}
.pcnote{margin-top:8px;font-size:11.5px;line-height:1.38;font-weight:600;color:var(--ink-2)}
.pcnote b{font-weight:750;color:var(--muted);letter-spacing:.04em;font-size:10px}
.pcall{display:block;width:100%;margin-top:4px}
@media(max-width:640px){
  .tbar .vonly{display:inline-flex}
  .tbar{align-items:center}
  #table table{zoom:var(--z,1)}
  #sec-table.cardmode #table,#sec-table.cardmode #zseg,#sec-table.cardmode #cols,#sec-table.cardmode #figs{display:none}
  #sec-table.cardmode #pcards{display:block}
}
@media print{.ghost,.chips,.tip{display:none!important}.card{break-inside:avoid;box-shadow:none}}
/* Pre-launch view: every tracker row with no TEDUH code, and what the
   pre-launch watch has seen of it. Blue = information (nothing was added);
   purple stays reserved for questions waiting on her. */
.plus.ad{background:var(--blue)}
.wnrow.seen{border-left-color:var(--blue)}
.stg{display:inline-block;padding:1px 8px;border-radius:20px;font-size:11px;font-weight:750;white-space:nowrap;
  border:1px solid var(--rule);background:var(--sunk);color:var(--ink-2)}
.stg.s2,.stg.s3{background:var(--hl);border-color:var(--blue);color:var(--blue)}
.stg.s4{background:var(--blue);border-color:var(--blue);color:#fff}
.ladder{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 12px;font-size:12px;color:var(--muted)}
/* Pre-launch cards: one per project, grouped under its stage. */
.plsech{display:flex;align-items:center;gap:10px;margin:22px 0 10px;font-size:13px;font-weight:750;color:var(--ink-2)}
.plsech .stg{font-size:12.5px;padding:3px 12px}
.plcount{font-size:12px;font-weight:600;color:var(--muted)}
.plgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.plcard{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:16px;
  display:flex;flex-direction:column;gap:9px;box-shadow:var(--shadow);min-width:0}
.plcard.plfocus,.plq.plfocus,.wnrow.plfocus{outline:2px solid var(--blue);outline-offset:2px}
.plimg{display:block;width:calc(100% + 32px);max-width:none;margin:-16px -16px 2px;aspect-ratio:16/9;object-fit:cover;
  border-radius:12px 12px 0 0;background:var(--sunk)}
#pldlg .plimg{width:calc(100% + 48px);margin:-24px -24px 4px;border-radius:0}
/* The close button sits over the picture rather than beside it: a float would
   narrow the card and leave the picture short of the right edge. */
#pldlg .plx{float:none;display:block;margin:10px 12px -44px auto}
.plimg.pllogo{object-fit:contain;padding:18px 28px;background:var(--surface);border-bottom:1px solid var(--grid)}
.plpic{font-size:11.5px;font-weight:600;color:var(--muted);margin-top:-4px}
.plpic a{color:var(--muted)}
.plhead{display:flex;justify-content:space-between;align-items:baseline;gap:10px}
.plhead h3{margin:0;font-size:16.5px;font-weight:780;line-height:1.25;color:var(--ink)}
.pltrk{font-size:11.5px;font-weight:700;color:var(--muted);white-space:nowrap}
.plunits{font-size:12px;font-weight:600;color:var(--muted);margin-top:-5px}
.plwhen{font-size:15px;font-weight:780;color:var(--blue)}
.plstats{display:grid;grid-template-columns:repeat(auto-fit,minmax(88px,1fr));gap:6px}
.plstat{background:var(--sunk);border-radius:8px;padding:6px 9px;min-width:0}
.plstat span{display:block;font-size:10px;font-weight:750;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
.plstat b{display:block;font-size:13px;font-weight:720;color:var(--ink);overflow-wrap:anywhere}
.plfacts{margin:0;padding-left:17px;font-size:13px;font-weight:550;color:var(--ink-2);line-height:1.45}
.plfacts li+li{margin-top:2px}
.plnote{font-size:12px;font-weight:500;color:var(--muted);line-height:1.4}
.plnote b{font-weight:700;color:var(--ink-2)}
.plpages{display:flex;flex-wrap:wrap;gap:5px}
.plpages a{background:var(--hl);color:var(--blue);border-radius:6px;padding:3px 8px;font-size:12px;font-weight:650;
  text-decoration:none;overflow-wrap:anywhere}
.plsrc{border-top:1px solid var(--grid);padding-top:8px;font-size:12.5px}
.plsrc summary{cursor:pointer;font-weight:700;color:var(--ink-2)}
.plsrc a{display:block;margin-top:6px;font-weight:650;color:var(--blue);overflow-wrap:anywhere}
.plev{display:block;font-size:11px;color:var(--muted)}
.plsrc a.pldis{display:inline-block;margin:2px 0 4px;font-size:11px;font-weight:600;color:var(--muted);text-decoration:underline}
.plcard.pltap{cursor:pointer;transition:border-color .12s,transform .12s}
.plcard.pltap:hover,.plcard.pltap:focus-visible{border-color:var(--blue);transform:translateY(-1px)}
.plmore{margin-top:auto;font-size:12px;font-weight:650;color:var(--blue)}
#pldlg{border:none;padding:0;border-radius:16px;width:min(640px,94vw);max-height:90vh;overflow:auto;
  background:var(--surface);color:var(--ink);box-shadow:0 20px 60px rgba(0,0,0,.3)}
#pldlg::backdrop{background:rgba(11,11,11,.5)}
#pldlg .plcard{border:none;box-shadow:none;border-radius:0;padding:24px 24px 22px;gap:11px}
#pldlg .plhead{padding-right:30px}
/* New in the last two days (her ask, 2 Dec 2026), in the orange the trackers
   already use for "added": a new card is ringed and tagged New; on an older
   card, the figures, facts, pages and sources just added are tinted. */
.plcard.plisnew{border-color:var(--orange);box-shadow:0 0 0 1.5px var(--orange),var(--shadow)}
.plcard.plisupd{border-color:var(--orange)}
.plnewtag{display:inline-block;margin-left:8px;vertical-align:2px;background:var(--orange);color:#fff;border-radius:999px;
  font-size:10.5px;font-weight:750;letter-spacing:.02em;padding:1px 8px;white-space:nowrap}
.plstat.plnewv{background:var(--newbg);box-shadow:inset 0 0 0 1.5px var(--orange)}
.plfacts li.plnewv{background:var(--newbg);border-radius:5px;padding:0 5px;margin-left:-5px}
.plfacts li.plnewv::marker{color:var(--orange)}
.plcard>.stg{align-self:flex-start}
.stg.plnewv{box-shadow:0 0 0 2px var(--orange)}
.plwhen.plnewv::after,.plsrc a.plnewv::after{content:"New";display:inline-block;margin-left:7px;vertical-align:2px;
  background:var(--orange);color:#fff;border-radius:999px;font-size:10px;font-weight:750;padding:0 7px}
.plpages a.plnewv{background:var(--newbg);color:var(--ink);box-shadow:inset 0 0 0 1.5px var(--orange)}
#pldlg .plhead h3{font-size:21px}
#pldlg .plwhen{font-size:18px}
#pldlg .stg{align-self:flex-start;font-size:12.5px;padding:3px 12px}
#pldlg .plfacts{font-size:14px}
.plx{position:sticky;top:10px;float:right;margin:10px 12px 0 0;width:34px;height:34px;border-radius:50%;
  border:1px solid var(--border);background:var(--sunk);color:var(--ink);font-size:20px;line-height:1;cursor:pointer;z-index:2}
.plruns{background:var(--sunk);border-radius:10px;padding:9px 13px;margin:0 0 12px;font-size:12.5px;color:var(--ink-2)}
.plruns>b{display:block;font-size:11px;font-weight:750;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
.plrun{display:block;line-height:1.55}
.plrun b{font-weight:750;color:var(--ink)}
.plquiet{display:flex;flex-wrap:wrap;gap:6px}
.plq{background:var(--sunk);border-radius:8px;padding:7px 11px;font-size:13px;font-weight:650;color:var(--ink-2)}
.plq small{display:block;font-size:11px;font-weight:550;color:var(--muted)}
@media(max-width:640px){
  .plgrid{grid-template-columns:1fr}
  .plhead{flex-direction:column;gap:2px}
}
/* ================= Redesign, Dec 2026 (from TEDUH_Interface_Draft.html) =================
   One layer on top of everything above: CPI Land navy + gold, Helvetica, flat panels,
   heavier table text. The rules above stay as they are; these only re-skin them. */
:root{
  --font:"Helvetica Neue",Helvetica,Arial,sans-serif;
  --plane:#EEF2F3; --surface:#FFFFFF; --sunk:#F2F6F7; --sunk-2:#E4EBED;
  --ink:#10232B; --ink-2:#31454E; --muted:#4D616A;
  --grid:#DCE3E6; --rule:#CBD5D9; --border:#CBD5D9;
  --accent:#0A3E51; --on-accent:#FFFFFF; --accent-soft:#E2EDF1;
  --gold:#C19044; --gold-ink:#86601D; --goldsoft:#F7EFDF;
  --orange:#E8622C; --today-ink:#B0441A; --today-bg:#FDF1EB;
  --blue:#2A78D6; --track:#D3E3F7;
  /* Small text in blue or orange: --blue and --orange give 4.06:1 and 3.11:1
     on the light greys, under the 4.5:1 small text needs (21 Dec 2026).
     Text only; charts, bars and borders keep --blue and --orange. */
  --blue-ink:#256BBF; --orange-ink:#BB4414;
  --check:#7A4FD0; --checkbg:#F1ECFB;
  --hl:rgba(42,120,214,.09); --pinbg:#F7EFDF;
  --newbg:rgba(232,98,44,.11);
  --shadow:none;
  --navh:96px;
  --qicon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%234D616A' stroke-width='2' stroke-linecap='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='M20 20l-4-4'/%3E%3C/svg%3E");
}
html[data-theme="dark"]{
  --plane:#0B1A20; --surface:#11242C; --sunk:#16303A; --sunk-2:#1D3A46;
  --ink:#EEF3F5; --ink-2:#C4D2D7; --muted:#A0B2B9;
  --grid:#1E3842; --rule:#284450; --border:#284450;
  --accent:#A3D2E2; --on-accent:#072B38; --accent-soft:#183B48;
  --gold:#D6A75C; --gold-ink:#E6C084; --goldsoft:#2D2A1F;
  --orange:#F07A45; --today-ink:#F6A27C; --today-bg:#2F221D;
  --blue:#5B9CEA; --track:#22405E;
  --blue-ink:var(--blue); --orange-ink:var(--orange);
  --check:#A98CEF; --checkbg:#272038;
  --hl:rgba(91,156,234,.16); --pinbg:#2D2A1F;
  --newbg:rgba(240,122,69,.2);
  --qicon:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23A0B2B9' stroke-width='2' stroke-linecap='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='M20 20l-4-4'/%3E%3C/svg%3E");
}
body{font-family:var(--font);font-weight:400;font-size:15.5px;line-height:1.5}
button,input,select,textarea{font-family:var(--font)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.wrap{max-width:1240px;padding:0 24px 64px}
/* Weights: Helvetica/Arial have regular and bold only, so the old in-between
   weights (500-650) all turned bold. Secondary text goes back to regular. */
.note,.sub,.qd,.kpi .d,.lg,.pcm,.pcnote,.plfacts,.plnote,.plunits,.wnrow,.wnhint,.fsum,.plruns,.plq small,
.homepick .hs,#home .navcap,.dlsz,.plev,.plpic,#pickedName .pd,.mkhint{font-weight:400}
.tk,.clab{font-weight:400}
svg text{font-family:var(--font)}

/* ---- header ---- */
header{align-items:center;padding:18px 0 4px;margin-bottom:12px}
h1.brand img{width:auto;height:34px;max-width:100%}
.sub{font-size:13px;color:var(--muted);margin-top:8px}
.sub b{font-weight:700}
.ghost{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:40px;padding:0 14px;
  border:1px solid var(--rule);border-radius:10px;background:var(--surface);color:var(--ink);font-size:14px;font-weight:700;
  transition:border-color .15s,background-color .15s}
.ghost:hover{background:var(--surface);border-color:var(--accent)}
.ghost[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.ghost svg{width:18px;height:18px;flex:none}
.searchwrap{max-width:560px;margin:0 0 6px}
#q{min-height:46px;padding:0 14px 0 42px;border:1px solid var(--rule);border-radius:12px;font-size:16px;font-weight:400;
  background:var(--surface) var(--qicon) no-repeat 14px 50%/18px 18px}
#q:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.qr{border:1px solid var(--rule);border-radius:12px;box-shadow:0 10px 30px rgba(10,40,52,.16)}
.qn{font-weight:700}

/* ---- panels ---- */
.card{border:1px solid var(--rule);border-radius:16px;padding:22px 24px 24px;margin:16px 0 0;box-shadow:none;scroll-margin-top:calc(var(--navh) + 12px)}
.card>h2,#kpihead{font-size:21px;font-weight:700;line-height:1.25;margin:0 0 6px;letter-spacing:-.01em}
.card>h2+.note,#kpihead+.note{font-size:14.5px;color:var(--ink-2);max-width:78ch;margin:0 0 16px}
.note{font-size:13.5px}
.live-card{border-left:4px solid var(--orange)}
#kpihead{margin:30px 0 6px!important}
.ins h3,#prcard h3,#sec-market h3{font-size:16.5px;font-weight:700;margin:22px 0 10px}

/* ---- sticky section bar: row 1 Home / tracker / actions, row 2 section tabs ---- */
.secnav{display:block;overflow:visible;margin:14px 0 0;padding:0;white-space:normal;
  background:color-mix(in srgb,var(--plane) 90%,transparent);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);
  border-bottom:1px solid var(--rule)}
.secnav .sn1{display:flex;align-items:center;gap:8px;padding:10px 0 2px;overflow-x:auto;scrollbar-width:none}
.secnav .sn2{display:flex;align-items:flex-end;gap:2px;margin-top:6px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.secnav .sn1::-webkit-scrollbar,.secnav .sn2::-webkit-scrollbar{display:none}
.secnav .sn2:empty{display:none}
.secnav .sn1:only-child{padding-bottom:10px}
.secnav .home{flex:0 0 auto;min-height:40px;padding:0 13px;font-size:14px}
.secnav .back{border-color:var(--accent);color:var(--accent)}
.secnav .tsel{min-height:40px;max-width:240px;padding:0 34px 0 12px;font-size:15px;font-weight:700;border:1.5px solid var(--accent);border-radius:10px;
  background-image:linear-gradient(45deg,transparent 50%,var(--accent) 50%),linear-gradient(135deg,var(--accent) 50%,transparent 50%)}
.secnav .sn2 a{flex:0 0 auto;padding:9px 11px 11px;border-radius:0;border-bottom:3px solid transparent;font-size:14px;font-weight:400;color:var(--ink-2)}
.secnav .sn2 a:hover{background:none;color:var(--ink)}
.secnav .sn2 a[aria-current="true"]{color:var(--ink);border-bottom-color:var(--gold)}
.secnav .sn2 .gapx{flex:1 0 16px}
.secnav .sotoggle{align-self:center;margin:0 0 6px 6px;min-height:34px;padding:0 12px;border-radius:999px;font-size:13px}
.secnav .sotoggle+.sotoggle{margin-left:6px}
.secnav .fnav{min-height:40px;border-color:var(--accent);color:var(--accent);font-size:13.5px}
.secnav .short{display:none}

/* ---- controls ---- */
.ssel,.fdrop,.sgin,.sel{border:1px solid var(--rule);border-radius:10px;font-weight:700;color:var(--ink)}
.ssel.on,.fdrop.on{border-color:var(--accent);color:var(--accent)}
.sgin{font-weight:400;background:var(--surface)}
.sgin:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.seg{padding:3px;border:1px solid var(--rule);border-radius:12px;background:var(--sunk);gap:0}
.seg button{min-height:34px;padding:0 13px;border:0!important;border-radius:9px;background:transparent;font-size:13.5px;font-weight:700;color:var(--ink-2)}
.seg button[aria-pressed="true"]{background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--rule),0 1px 2px rgba(10,62,81,.08)}
.chip{border:1px solid var(--rule);border-radius:999px;background:var(--sunk);font-size:14px;font-weight:700;color:var(--ink-2)}
.chip[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.fpanel{border-radius:12px}
.fpanel .chip[aria-pressed="true"]{background:var(--accent);border-color:var(--accent)}
.askf{gap:6px;padding:4px;border:1px solid var(--rule);border-radius:12px;background:var(--surface);max-width:560px}
.askf .sgin{border:0;background:transparent;box-shadow:none;min-height:40px;font-size:16px}
.askf .ghost{background:var(--accent);border-color:var(--accent);color:var(--on-accent);min-height:38px}
.askf:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.plus{font-weight:700}
.tickbox{border-color:var(--accent)}
.pname.pick[aria-pressed="true"] .tickbox{background-color:var(--accent)}

/* ---- Home ---- */
.homehead{margin:26px 0 2px;scroll-margin-top:14px;font-size:clamp(22px,2.6vw,28px);line-height:1.08;font-weight:700;letter-spacing:-.02em;color:var(--accent)}
#home>.note{font-size:14.5px;color:var(--muted)}
.homepick{gap:10px}
.homepick button{min-height:0;padding:14px 16px 15px;border:1px solid var(--rule);border-radius:14px;background:var(--surface);gap:3px}
.homepick .hp{font-size:19px;font-weight:700}
.homepick .hs{font-size:13px}
.homepick button[aria-expanded="true"]{background:var(--surface);border-color:var(--accent);box-shadow:inset 0 -3px 0 var(--gold)}
#home .nav{gap:10px}
#home .navrow{padding:16px;border:1px solid var(--rule);border-radius:16px}
#home .navrow+.navrow{border-top:1px solid var(--rule)}
#home .navcap{font-size:13.5px;color:var(--ink-2)}
#home .navbtns{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
#home .navrow.devs .navbtns{grid-template-columns:repeat(auto-fill,minmax(136px,1fr))}
#home .navbtns button{min-width:0;min-height:44px;border:1px solid var(--rule);border-radius:12px;background:var(--sunk);font-size:14.5px;font-weight:700;color:var(--ink)}
#home .navbtns button:hover{background:var(--surface);border-color:var(--accent)}
#home .navbtns button:active,#home .homepick button:active{background:var(--accent-soft);border-color:var(--accent)}
#home .navbtns button[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
#homeask{margin:12px 0 4px}

/* ---- tiles ---- */
.kpis{gap:10px}
.kpi{border:0;border-radius:10px;background:var(--sunk);padding:12px 14px 13px;box-shadow:none}
.kpi .l{font-size:13px;font-weight:400;color:var(--ink-2)}
.kpi .v{font-size:clamp(23px,2.6vw,30px);font-weight:700;letter-spacing:-.005em;color:var(--accent);margin-top:2px}
.hero .v{font-size:clamp(30px,3.6vw,40px)}
.kpi .d{font-size:13px;color:var(--muted)}
#kpis .kpi{background:var(--surface);border:1px solid var(--rule)}
#prcard .kpi .v{font-size:clamp(19px,2vw,23px)}

/* ---- project list, and Home's best sellers ---- */
#pkpis[hidden],#pickedName[hidden],#plmore[hidden],[data-tbl][hidden]{display:none}
.plsort{align-items:center}.plby{font-size:13.5px;color:var(--muted);margin-right:2px}
.plist{border-collapse:collapse;font-size:14px}
.plist th,.plist td{border-right:0;border-bottom:1px solid var(--grid);padding:9px 10px;vertical-align:middle;background:none;position:static}
.plist th{border-bottom-color:var(--rule);color:var(--muted)}
.plist td.nm{white-space:normal;line-height:1.35}
.plist .l{padding-left:4px}
.plist tr.focused td.pn1{box-shadow:inset 3px 0 0 var(--orange);padding-left:10px}
.plcode{color:var(--muted);font-weight:400;font-size:12.5px;white-space:nowrap}
.plbar{height:12px;min-width:90px;border-radius:4px;background:var(--track);overflow:hidden}
.plbar i{display:block;height:100%;background:var(--blue);border-radius:4px}
.plist tr.soldout .plbar{opacity:.5}
.plist .pb1{width:15%}
@media (max-width:1100px){.plist .pb1{width:10%}.plbar{min-width:60px}.plist th,.plist td{padding-left:7px;padding-right:7px}}
.plbar.nt{background:none}
.rkt{width:100%}.rkt td.nm{min-width:120px}.rkt .pb1{width:34%}.rkt td.rkv{font-weight:700}
@media (max-width:1100px){.rkt .pb1{width:26%}}
@media (max-width:640px){.rkt .wideonly{display:none}.rkt td.nm{min-width:0}.rkt th{white-space:normal;vertical-align:bottom}.plist.rkt th,.plist.rkt td{padding-left:5px;padding-right:5px}.rkt .plbar{min-width:48px}}
.wkb{display:inline-block;vertical-align:middle;overflow:hidden}
.plist.best td{padding:8px 4px}
.plist.best small{display:block;font-weight:400;font-size:12.5px;color:var(--muted)}

/* ---- charts ---- */
.gl{stroke:var(--grid)}
.ax{stroke:var(--rule)}
.tk{fill:var(--muted);font-size:12px}
.vlab{fill:var(--ink);font-weight:700}
.slab{fill:var(--ink);font-size:12px;stroke:var(--surface);stroke-width:4px;stroke-linejoin:round;paint-order:stroke}
.vlab.edge{stroke:var(--surface);stroke-width:4px;stroke-linejoin:round;paint-order:stroke}
.lg{font-size:13px;color:var(--muted)}
.tip{border:1px solid var(--rule);border-radius:12px;box-shadow:0 10px 30px rgba(10,40,52,.18)}
.tip .tv{font-weight:700}

/* ---- tables ---- */
.scroll{border:1px solid var(--rule);border-radius:12px;background:var(--surface)}
table{font-size:13.5px}
th,td{border-right-color:var(--grid);border-bottom-color:var(--grid);font-weight:400;color:var(--ink)}
th{background:var(--sunk);color:var(--ink-2);font-weight:700;font-size:12.5px;letter-spacing:0}
td.nm{font-weight:700}
/* NEW figures (her call, 19 Dec 2026): rise green, fall red, more than 5 a bright pill. */
td.up{color:#15803D;font-weight:700}
td.dn{color:#C62828;font-weight:700}
td .nb{display:inline-block;min-width:2.2em;box-sizing:border-box;padding:1px 7px;border-radius:20px;
  background:#34D27A;color:#053D1F;font-weight:800;text-align:center}
html[data-theme="dark"] td.up{color:#4ADE80}
html[data-theme="dark"] td.dn{color:#FF8A80}
/* Sold out: faded right back, so the projects still selling carry the eye.
   "As at" rows keep their grey; their NEW figures lose the colour too. */
tr.soldout td,.pcard.soldout td,.pcard.soldout table.pct td.l,.pcard.soldout .pcn,.pcard.soldout .pcu,.pcard.soldout .pcm,
.pcard.soldout .pcnote,.pcard.soldout .pcnote b,
tr.soldout td.up,tr.soldout td.dn,.pcard.soldout td.up,.pcard.soldout td.dn{color:color-mix(in srgb,var(--muted) 50%,var(--surface));font-weight:400}
tr.soldout td.nm,.pcard.soldout .pcn{font-weight:700}
td.stale.up,td.stale.dn,tr.stale td.up,tr.stale td.dn{color:var(--muted);font-weight:400}
tr.soldout .nb,.pcard.soldout .nb,td.stale .nb,tr.stale .nb{background:none;color:inherit;padding:0;min-width:0;font-weight:inherit}
tr.soldout td.live,.pcard.soldout tr.live{background:rgba(232,98,44,.04)}
tr.soldout td.new,.pcard.soldout tr.new{background:rgba(42,120,214,.035)}
html[data-theme="dark"] tr.soldout td.live,html[data-theme="dark"] .pcard.soldout tr.live{background:rgba(240,122,69,.07)}
html[data-theme="dark"] tr.soldout td.new,html[data-theme="dark"] .pcard.soldout tr.new{background:rgba(91,156,234,.06)}
tr.soldout .prtag,tr.soldout .toptag,.pcard.soldout .prtag,.pcard.soldout .toptag{opacity:.45}
tr.soldout .pname,.pcard.soldout .pname{text-decoration-color:color-mix(in srgb,var(--muted) 50%,var(--surface))}
.grpcell{font-weight:700;font-size:12px;letter-spacing:.04em;color:var(--ink-2)}
.wk{border-left:2px solid var(--rule)}
.rem{font-weight:400;font-size:12.5px;color:var(--ink-2)}
tr.pinned td{border-top-color:var(--gold);border-bottom-color:var(--gold)}
tr.pinned td.nm::after{color:var(--gold)}
.pbars .lab,.pbars .cnt{font-weight:400}
.ins td.lbl,.ins th.lbl,.ins tr.tot td{font-weight:700}
table.pct td.l{font-weight:700}
/* Table text weight: Helvetica Neue Medium on Apple devices (html.t-medium);
   Arial has no medium, so Windows gets a slight thickening instead (html.t-stroke). */
.t-medium td{font-family:"TableSans",var(--font)}
.t-stroke td{-webkit-text-stroke:.45px currentColor}
.t-stroke :is(td.nm,td.lbl,td b,td strong,td .pname,td .plus,td .toptag,td .prtag,td .sotag,td .stag,td button,
  tr.tot td,tr.pinned td,table.pct td.l,#sec-market td.nm,#sec-market .mkgp,#sec-map .pc td:last-child){-webkit-text-stroke:0}

/* ---- tags ---- */
.toptag{border-color:var(--accent);color:var(--accent);font-weight:700;letter-spacing:.03em}
.prtag{color:var(--gold-ink);border-color:color-mix(in srgb,var(--gold) 55%,transparent);font-family:var(--font);font-weight:700}
.prtag:hover{background:var(--gold);color:#fff}
.sotag,.stag{font-weight:700}

/* ---- notes, downloads, footer ---- */
.wnrow{font-size:13.5px;border-radius:10px;padding:10px 13px}
.wnrow b{font-weight:700}
.wnlink{font-weight:700}
.dl a{min-height:40px}
.foot{margin:24px 0 0;padding:14px 2px 0;background:none;border:0;border-top:1px solid var(--rule);border-radius:0;color:var(--muted);font-size:13px;line-height:1.6}
.foot b{font-weight:700;color:var(--ink)}
.fchip,.cmpbar{border-radius:14px;box-shadow:0 10px 30px rgba(10,40,52,.18)}
.cmpbar .go{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}

/* ---- phone cards (weekly table as cards) ---- */
.pcard{border:1px solid var(--rule);border-radius:14px}
.pcard.pinned{border-color:var(--gold)}
.pcn{font-weight:700;font-size:16px}
.pcu{font-weight:700}
table.pct{border-color:var(--grid);font-size:13.5px}
.pcmore{border:1px dashed var(--rule);border-radius:10px;color:var(--accent);font-weight:700}
.pgrp{font-weight:700;letter-spacing:.05em}

/* ---- Pre-launch ---- */
.plcard{border:1px solid var(--rule);border-radius:16px;box-shadow:none}
.plimg{border-radius:16px 16px 0 0}
.plhead h3{font-size:17px;font-weight:700}
.pltrk{font-weight:700;color:var(--gold-ink)}
.plwhen{font-weight:700;color:var(--accent)}
.plstat{border-radius:10px}
.plstat span{font-size:12px;font-weight:400;letter-spacing:0;text-transform:none;color:var(--muted)}
.plstat b{font-size:14px;font-weight:700}
.plfacts{font-size:14px;color:var(--ink-2)}
.plmore{font-weight:700;color:var(--accent)}
.plcard.pltap:hover,.plcard.pltap:focus-visible{border-color:var(--accent)}
.plcard.plfocus,.plq.plfocus,.wnrow.plfocus{outline-color:var(--accent)}
.plsech{font-size:14px;font-weight:700}
.plcount{font-size:13px;font-weight:400}
.stg{font-weight:700}
.stg.s2,.stg.s3{background:var(--accent-soft);border-color:var(--accent);color:var(--accent)}
.stg.s4{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.plruns{border-radius:12px;font-size:13.5px}
.plruns>b{font-size:12.5px;font-weight:700;letter-spacing:0;text-transform:none}
.plrun b{font-weight:700}
.plq{font-weight:700;border-radius:10px}
.plpages a{background:var(--accent-soft);color:var(--accent);font-weight:700}
.plsrc a{color:var(--accent);font-weight:700}
.plsrc summary{font-weight:700}
#pldlg{border-radius:18px;box-shadow:0 24px 70px rgba(4,25,33,.4)}
#pldlg::backdrop{background:rgba(6,22,28,.55)}
.plnewtag{font-weight:700}

/* ---- Analysis ---- */
.anf{font-weight:700}
.anhead{font-weight:700}
.anchip{background:var(--accent-soft)}

/* ---- Market ---- */
#sec-market select{border-color:var(--rule);font-weight:700;min-height:40px}
#sec-market .mkchip{font-family:var(--font);font-size:14px;font-weight:700;min-height:36px;padding:0 13px;border-color:var(--rule)}
#sec-market .mkchip.on{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
#sec-market #mkmap{border-color:var(--rule);border-radius:12px}
#sec-market .mkkpi{background:var(--sunk);border-radius:10px;padding:12px 14px 13px}
#sec-market .mkkpi .k{font-size:13px;font-weight:400;letter-spacing:0;text-transform:none;color:var(--ink-2)}
#sec-market .mkkpi .v{font-size:clamp(21px,2.2vw,27px);font-weight:700;color:var(--accent)}
#sec-market .mkkpi .s{font-size:13px}
#sec-market .mkwarn{border-left-width:4px;border-radius:10px;font-size:13.5px}
#sec-market table{font-size:13.5px}
#sec-market th{font-size:12.5px;letter-spacing:0;text-transform:none;color:var(--ink-2);font-weight:700;background:var(--sunk)}
#sec-market td.nm{font-weight:700}
#sec-market svg text{font:400 12px var(--font)}
#sec-market .mkmore,#sec-market .mkopts a{font-weight:700;border-color:var(--rule);min-height:36px;display:inline-flex;align-items:center}
#sec-market .mkopts a.yes{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
#sec-market .mkcand{border-radius:14px}
#sec-market .mkjump{color:var(--accent);font-weight:700}

/* ---- Map ---- */
#sec-map .chip.on,#sec-map .seg button.on,#sec-map .mptabs button.on,#mpcard .ca .go{background:var(--accent);color:var(--on-accent);border-color:var(--accent)}
#sec-map .pc .acts .go{background:#0A3E51}
#sec-map .mptool,#sec-map .mpreg button{font-family:var(--font);font-weight:700;font-size:13px}
#sec-map .mptool.on,#sec-map .mpreg button.on{background:#0A3E51;color:#fff}
#sec-map .mplist .nm{font-weight:700}
#sec-map h3{font-size:12.5px;letter-spacing:.02em}
#sec-map .mplab div{font-family:var(--font)}
#sec-map .pc{font-family:var(--font)}
#sec-map .mpdist{background:color-mix(in srgb,var(--accent) 5%,var(--surface))}
#mpcard{border-radius:14px}
body.mpfull #mptop{background:var(--surface);border-bottom:1px solid var(--rule)}
#sec-map .mpbtn{font-family:var(--font);font-weight:700;border-color:var(--rule);border-radius:10px;min-height:36px}

/* ---- phones ---- */
@media(max-width:640px){
  body{font-size:16px;line-height:1.55}
  .wrap{padding:0 14px 52px}
  header{padding-top:14px}
  h1.brand img{height:24px}
  .hbtns{flex-direction:row}
  .card{margin-top:12px;padding:16px 14px 18px;border-radius:14px}
  .card>h2,#kpihead{font-size:19px}
  .card>h2+.note,#kpihead+.note{font-size:15px;line-height:1.55}
  .note{font-size:14px}
  .live-card{border-left-width:3px}
  .homehead{margin-top:24px}
  #plsort .plby{display:none}
  #plsort .seg{width:100%}#plsort .seg button{flex:1 1 auto;padding:0 6px}
  /* A row is two lines: the name, then its figures. */
  #plist,#plist thead,#plist tbody{display:block}
  #plist tr{display:grid;grid-template-columns:minmax(40px,1fr) 52px 50px 98px 50px;align-items:center;border-bottom:1px solid var(--grid);padding:6px 0}
  #plist th,#plist td{border:0;padding:3px}
  #plist td.pn1{grid-column:1/-1}
  #plist tr.focused td.pn1{padding-left:8px}
  #plist th.pn1,#plist th.pp1,#plist .ps1{display:none}
  #plist th.pb1{grid-column:1/3}
  #plist th.pt1{padding-left:0}
  #plist th{white-space:normal;line-height:1.25;background:none}
  #plist .pb1{width:auto}#plist .plbar{min-width:0}
  #plist .wkb{width:94px}
  .homepick{gap:8px}
  .homepick button{padding:12px 13px 13px}
  .homepick .hp{font-size:17px}
  .homepick .hs{font-size:13.5px}
  #home .navrow{padding:14px 12px}
  #home .navbtns,#home .navrow.devs .navbtns{grid-template-columns:repeat(2,minmax(0,1fr))}
  #home .navbtns button,#home .navrow.devs .navbtns button{font-size:15px;min-height:46px;padding:0 8px}
  .secnav{margin-top:12px}
  .secnav .sn1{gap:5px;padding-top:8px}
  .secnav .home{min-height:42px;padding:0 10px;font-size:13.5px}
  .secnav .home.hm{width:42px;padding:0}
  .secnav .hm .lbl{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
  .secnav .long{display:none}
  .secnav .short{display:inline}
  .secnav .tsel{font-size:16px;max-width:none;flex:1 1 auto;min-width:0}
  .secnav.mk .bt{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
  .secnav .sn2 a{padding:11px 11px 12px;font-size:14.5px}
  .kpis{gap:8px}
  .kpi{padding:10px 12px 11px}
  .kpi .l{font-size:13.5px}
  .kpi .v{font-size:22px}
  .hero .v{font-size:28px}
  table{font-size:13px}
  th{font-size:11.5px}
  .seg button{min-height:36px;padding:0 10px;font-size:13.5px}
  .plhead h3{font-size:17px}
  #sec-market .mkkpi .v{font-size:19px}
  #sec-market .mkkpi .k{font-size:13px}
}
/* A tracker button stays on one line: name and badges side by side. The badges
   drop their old 7px margin (the gap spaces them), so the longest, 'Majestic Gen'
   with a badge, fits the narrowest column (136px) with room to spare. */
#home .navbtns button{padding:0 8px}
#home .navbtns .tn{flex-wrap:nowrap;justify-content:center;white-space:nowrap;gap:6px}
#home .navbtns .plus{margin-left:0;padding:1px 6px}
/* only on the smallest phones (320px) can 'Pre-launch' and two badges not fit: wrap there */
@media(max-width:360px){#home .navbtns .tn{flex-wrap:wrap}}
.prtag,.toptag,.sotag,.stag{font-size:11px}
tr.noterow .notebox b,.pcnote b{font-size:11px}
@media(max-width:640px){
  /* logo and buttons on one line, the data date under them, full width */
  header{display:grid;grid-template-columns:1fr auto;align-items:center;gap:0 12px}
  header>div:first-child{display:contents}
  h1.brand{grid-column:1;grid-row:1}
  .hbtns{grid-column:2;grid-row:1}
  .sub{grid-column:1/-1;grid-row:2;margin-top:8px}
  .secnav .home{padding:0 9px;font-size:13px}
  .secnav .tsel{padding-right:30px;font-size:15.5px}
  /* the map credits wrap to two lines on a phone: keep the note above them */
  #mpwrap:not(.pnl) .mptag{bottom:40px}
}
@media print{.secnav{display:none}}

/* ---- Phone, iPad and touch fixes, 21 Dec 2026 (measured on the live site) ---- */
.wnrow.seen .wnlink{color:var(--blue-ink)}
.ins th.best{color:var(--blue-ink)}
.ext{color:var(--orange-ink)}
.plnoname{color:var(--muted);font-weight:600}
/* iPad widths: four frozen columns (414px) plus Remarks pinned on the right
   (230px) left -5px for the figures at 768px and 47px at 820px. Up to 1100px
   each remark goes on a line under its project, as on a phone, and the page
   starts compact (Code and Developer hidden), as every screen now does. */
@media (min-width:641px) and (max-width:1100px){
  .rem{display:none}
  tr.noterow{display:table-row}
  tr.noterow td{background:var(--sunk);border-right:0;padding:0}
  tr.noterow .notebox{position:sticky;left:0;box-sizing:border-box;width:var(--boxw,calc(100vw - 140px));
    white-space:normal;line-height:1.38;font-size:12.5px;font-weight:600;color:var(--ink-2);padding:7px 12px}
  tr.noterow .notebox b{font-weight:750;color:var(--muted);letter-spacing:.04em;font-size:10.5px}
  tr.pinnedNote td{position:sticky;z-index:3}
}
/* Phones: the table's first row began 783px down an 812px screen. The intro
   and the blue Seen lines fold behind "About this table · N seen"; the purple
   Check and orange Auto banners stay open, since they need her. */
.aboutbtn{display:none}
@media (max-width:640px){
  #sec-table:not(.aboutopen) #tblnote,#sec-table:not(.aboutopen) .wnrow.seen{display:none}
  .aboutbtn{display:flex;align-items:center;gap:8px;width:100%;margin:2px 0 10px;min-height:40px;padding:0 12px;
    border:1.5px solid var(--rule);border-radius:10px;background:var(--surface);font:inherit;font-size:14px;
    font-weight:650;color:var(--ink-2);text-align:left;cursor:pointer}
  .aboutn{color:var(--blue-ink);font-weight:750;white-space:nowrap}
  .aboutcar{margin-left:auto;transition:transform .15s}
  #sec-table.aboutopen .aboutcar{transform:rotate(180deg)}
}
/* Touch screens (phone, iPad): bigger places to tap, the layout barely moves.
   At 768px the project name was 18px tall with the RM tag (20px) right under
   it, heading sort buttons 16px, "Pre-launch ›" and "See more" 20px, Market's
   "to confirm" link 15px, map buttons 25-31px. A heading's whole cell sorts. */
@media (pointer:coarse){
  .anlink{position:relative}
  .anlink::after{content:"";position:absolute;left:-4px;right:-4px;top:-5px;bottom:-5px}
  .prtag{position:relative;padding:3px 10px;line-height:18px;margin:4px 0 0 8px;vertical-align:middle}
  .prtag::after{content:"";position:absolute;inset:-4px}
  .thb::after{content:"";position:absolute;inset:0}
  .wnlink{display:inline-block;padding:7px 6px;margin:-7px -2px}
  #sec-market .mkjump{display:inline-block;padding:10px 0}
  /* #sec-...: Leaflet's own stylesheet loads after this one and would win a tie */
  #sec-map .leaflet-touch .leaflet-bar a,#sec-market .leaflet-touch .leaflet-bar a{width:40px;height:40px;line-height:40px;font-size:20px}
  #sec-map .mpreg button,#sec-map .mptool{min-height:36px}
  /* Safari zooms the whole page when a box under 16px gets focus: the
     tracker picker, Sort, Suggest, Analysis's menus, Market and Map search. */
  input,select,textarea{font-size:16px!important}
}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1 class="brand"><img class="logo-light" src="brand/logo.png?v=__LOGO_V__" alt="CPI Land | TEDUH Tracker" width="1100" height="144"><img class="logo-dark" src="brand/logo-dark.png?v=__LOGO_V__" alt="CPI Land | TEDUH Tracker" width="1100" height="144"></h1>
    <div class="sub">Data as at <b id="asat"></b> · refreshed daily · <span class="clock" id="clock"></span></div>
  </div>
  <div class="hbtns">
    <button class="ghost" id="theme">Dark</button>
    <a class="ghost" id="logout" href="/logout">Log out</a>
  </div>
</header>

<div class="searchwrap">
  <input id="q" type="search" placeholder="Search a project, TEDUH name, code or developer…"
         autocomplete="off" spellcheck="false" aria-label="Search projects">
  <div class="qr" id="qr" hidden></div>
</div>

<div id="home" hidden>
  <form class="askf" id="homeask">
    <input class="sgin" id="homeq" type="search" placeholder="Ask: top 10 UEM last five years" autocomplete="off" aria-label="Ask a question about your trackers">
    <button class="ghost" type="submit">Ask</button>
  </form>
  <button type="button" class="ghost" id="homejump">Choose a tracker ↓</button>
  <div class="ankpis" id="hometiles"></div>
  <div class="hometwo">
    <div class="card">
      <h2>Units sold each week, all trackers</h2>
      <div id="homewk"></div>
    </div>
    <div class="card">
      <h2 id="homebesth"></h2>
      <table class="plist best" id="homebest"></table>
    </div>
  </div>
  <h2 class="homehead" id="homepickh">Choose a tracker</h2>
  <p class="note">Select a category for more info.</p>
  <div class="nav" id="ftrack"></div>
</div>

<div class="secnav" id="secnav" hidden></div>

<div id="mainview">
<div class="card" id="sec-table">
  <h2>Weekly tracker</h2>
  <button type="button" class="aboutbtn" id="aboutbtn" aria-expanded="false" aria-controls="tblnote">About this table<span class="aboutn"></span><span class="aboutcar" aria-hidden="true">▾</span></button>
  <p class="note" id="tblnote"></p>
  <div class="watchnote" id="watchnote" hidden></div>
  <div class="tbar">
    <div class="seg vonly" id="vseg"><button data-v="table">Table</button><button data-v="cards">Cards</button></div>
    <div class="seg vonly" id="zseg"><button data-z="1">100%</button><button data-z="0.75">75%</button><button data-z="0.55">55%</button></div>
    <button class="ghost" id="cols">Show all columns</button>
    <button class="ghost" id="figs" aria-pressed="false">Full table view</button>
    <select class="ssel" id="sortSel" aria-label="Sort projects"></select>
    <button class="ghost" id="fbtn" aria-expanded="false" aria-controls="fpanel">Filter</button>
  </div>
  <div class="fpanel" id="fpanel" hidden></div>
  <div class="fsum" id="fsum" hidden></div>
  <div class="scroll tall" id="table"></div>
  <div id="pcards"></div>
</div>

<div class="card" id="sec-weekly">
  <h2>Weekly sales</h2>
  <p class="note" id="wknote"></p>
  <select class="sel" id="pickSel" aria-label="Choose a project"></select>
  <div class="chips" id="picker"></div>
  <div id="pickedName"></div>
  <div class="kpis" id="pkpis" style="margin-bottom:14px"></div>
  <div class="lg" id="wklg"></div>
  <div id="weekly"></div>
  <p class="note" id="wkfoot" hidden></p>
  <button class="ghost" data-tbl="weekly" style="margin-top:12px">Show as table</button>
  <div id="weekly-t" style="display:none;margin-top:12px"></div>
</div>

<div class="card" id="prcard">
  <h2>Prices <span id="prname" style="font-weight:600;color:var(--muted)"></span></h2>
  <p class="note">From TEDUH's unit list, for one project. Prices and bands use the list price, which every unit has; SPA vs list compares the price signed in the SPA (sold units only) with the list price. Built % and handover dates are read about once a week.</p>
  <div id="prices"></div>
</div>

<div class="card hide" id="inscard">
  <h2>Project sales insight</h2>
  <p class="note">Sold units by type, newest week first. The underlying unit-by-unit working is in the downloadable unit-type workbook.</p>
  <div class="ins" id="insight"></div>
</div>

<div class="card" id="sec-list">
  <h2>Project list</h2>
  <p class="note">Every project once: how much is sold, what is left, and what sold each week.</p>
  <div class="tbar plsort" id="plsort" role="group" aria-label="Sort the project list"></div>
  <table class="plist" id="plist"></table>
  <button class="ghost" id="plmore" style="margin-top:12px"></button>
  <p class="note" id="plistnote" style="margin-top:12px"></p>
</div>

<h2 style="margin:26px 0 2px" id="kpihead">Whole portfolio</h2>
<p class="note" id="kpinote"></p>
<div class="kpis" id="kpis"></div>

<div class="card live-card" id="sec-movers">
  <h2>Movement since the last weekly record</h2>
  <p class="note" id="mvnote"></p>
  <div id="movers"></div>
  <button class="ghost" data-tbl="movers" style="margin-top:12px">Show as table</button>
  <div id="movers-t" style="display:none;margin-top:12px"></div>
</div>

</div>

<div class="card" id="sec-prelaunch" hidden>
  <h2>Pre-launch</h2>
  <p class="note">Every tracker row with no TEDUH code yet, and what has been seen of it: ads, agent sites,
    news. Closest to launch first. A row leaves this list the day it gets a code. Nothing here is ever added
    to a tracker by itself. Orange marks a card, or a detail on one, added in the last 2 days.</p>
  <div class="plruns" id="plruns"></div>
  <div class="watchnote" id="plnew" hidden></div>
  <div class="ladder" id="plladder"></div>
  <div class="chips" id="plchips"></div>
  <div id="pltabwrap"></div>
</div>

<div class="card" id="sec-analysis" hidden>
  <h2>Analysis</h2>
  <p class="note">The Summary says what changed. For anything else, type a question or pick a tab and set the boxes. Worked out on this page from your trackers: no AI, and nothing is sent anywhere.</p>
  <form class="askf" id="anform">
    <input class="sgin" id="anq" type="search" placeholder="Ask: top 10 KL 2026" autocomplete="off" aria-label="Ask a question about your trackers">
    <button class="ghost" type="submit">Ask</button>
  </form>
  <div class="chips" id="anex"></div>
  <div class="anread" id="anread" role="status" hidden></div>
  <div class="chips" id="antabs"></div>
  <div id="anctl"></div>
  <div id="anout"></div>
</div>

<div class="card" id="sec-market" hidden>
  <h2 id="mkh2">Market</h2>
  <p class="note" id="mksub">Recorded home sales from NAPIC's open data (JPPH): Kuala Lumpur, Selangor, Putrajaya and Johor. Resale and new homes together -- NAPIC does not mark which. These are the prices homes changed hands at, not asking prices.</p>
  <div id="mkbody"><p class="note">Loading NAPIC's figures…</p></div>
</div>

<div class="card" id="sec-map" hidden>
  <div id="mptop"><button class="mpbtn" id="mphome" type="button" title="Home">&#8962;<span class="wide"> Home</span></button><div id="mptopq"></div><span class="sp"></span><button class="mpbtn" id="mpexit" type="button" title="Exit full screen">&#10530;<span class="wide"> Exit full screen</span><span class="nar"> Exit</span></button></div>
  <p class="note" id="mpload">Loading the map…</p>
  <div id="mpwrap" hidden>
    <div id="mpmap"></div>
    <div class="mptag" id="mptag"></div>
    <div id="mpcard" hidden></div>
    <div id="mpsv" hidden></div>
    <aside id="mppanel">
      <div id="mpphead"><div id="mphandle"><i></i></div><button class="mpbtn" id="mphide" type="button">Hide panel</button></div>
      <div id="mpscroll">
        <div class="mpsec mpdist" id="mpdist" hidden></div>
        <div class="mpsec mpdist" id="mpcircle" hidden></div>
        <div class="mpsec"><div class="mpcount" id="mpcount"></div></div>
        <div class="mpsec" id="mplayers"></div>
        <div class="mptabs" id="mptabs"></div>
        <div id="mptabAreas">
          <div class="mpsec"><h3><span class="grow">Areas</span><select id="mpasort" aria-label="Sort the areas"></select></h3><p class="note" id="mpanote"></p></div>
          <ul class="mplist mpalist" id="mpalist"></ul>
        </div>
        <div id="mptabProjects" hidden>
          <div class="mpsec" id="mpfilters"></div>
          <div class="mpsec"><h3><span class="grow">Projects</span><select id="mpsort" aria-label="Sort the projects"></select></h3></div>
          <ul class="mplist" id="mplist"></ul>
          <button class="mpmore" id="mpmore" type="button" hidden></button>
          <div class="mpsec"><h3 id="mpnmh" class="click"></h3><div id="mpnmbody" hidden><p class="note">TEDUH has no location for these, or its pin falls outside the project's state. To set one: in Google Maps, press and hold the spot and copy the two numbers it shows; tap <b>Set the pin</b>, paste them as the file's first line and tap Commit. Your pin always wins over TEDUH's; the site updates in a few minutes.</p><ul class="mplist mpnomap" id="mpnomap"></ul></div></div>
        </div>
      </div>
    </aside>
  </div>
</div>

<div class="card" id="sec-dl">
  <h2>Download Data</h2>
  <p class="note">To download the lists generated from the trackers daily. The weekly PDFs and Excel Sheets include the four areas and the 13 developers, which will be refreshed every Friday.</p>
  <button class="ghost" id="dlmore" aria-expanded="false" aria-controls="dl">See more</button>
  <div class="dl" id="dl" hidden></div>
</div>

<div class="card" id="suggest" hidden>
  <h2>Suggest a project</h2>
  <p class="note">Type a project name or its TEDUH code, pick the right match, and send it in. If the tracker already has a row for it without a code, choose that row and the code is filled in there instead of adding a new row. It joins the tracker once it&#8217;s approved &#8212; nothing shows up here until then.</p>
  <div class="sgrow">
    <input class="sgin" id="sg-q" type="search" placeholder="Project name or TEDUH code (e.g. 30555-1)" autocomplete="off" style="flex:3 1 240px">
    <button class="ghost" id="sg-find">Search TEDUH</button>
  </div>
  <div id="sg-results"></div>
  <div id="sg-form" hidden>
    <div class="sgrow">
      <input class="sgin" id="sg-tracker" list="sg-tlist" placeholder="Which tracker? (type to search)" autocomplete="off">
      <datalist id="sg-tlist"></datalist>
      <input class="sgin" id="sg-remarks" placeholder="Remarks (optional)" style="flex:2 1 200px">
    </div>
    <div class="sgrow" id="sg-fillrow" hidden>
      <select class="sgin" id="sg-fill" aria-label="New row, or fill an existing row without a code" style="flex:3 1 240px"></select>
    </div>
    <div class="sgrow">
      <button class="ghost" id="sg-send">Send for approval</button>
    </div>
  </div>
  <p class="note" id="sg-msg" style="margin:8px 0 0" hidden></p>
</div>

<div class="foot" id="foot"></div>
</div>

<div class="tip" id="tip" role="status" aria-live="polite"></div>
<div class="fchip" id="fchip" hidden></div>
<div class="cmpbar" id="cmpbar" hidden></div>

<script id="data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('data').textContent);
const $ = s => document.querySelector(s);
const nf = n => (n === null || n === undefined) ? '–' : n.toLocaleString('en-US');
const pf = n => (n === null || n === undefined) ? '–' : (n * 100).toFixed(1) + '%';
const sgn = n => (n === null || n === undefined) ? '' : (n > 0 ? '+' + n : String(n));
/* A NEW figure's cell, her call 19 Dec 2026: a rise in green, a fall in red,
   and more than BIG_NEW units in a bright green pill so a strong day or week
   stands out. Nought stays plain. Sold-out and "As at" rows fade them (CSS). */
const BIG_NEW = 5;
function newTd(cls, n) {
  const td = el('td', cls);
  if (n === null || n === undefined) return td;
  if (n > BIG_NEW) { td.classList.add('up2'); td.appendChild(el('span', 'nb', sgn(n))); return td; }
  if (n > 0) td.classList.add('up'); else if (n < 0) td.classList.add('dn');
  td.textContent = sgn(n);
  return td;
}
const el = (t, c, txt) => { const e = document.createElement(t); if (c) e.className = c; if (txt !== undefined) e.textContent = txt; return e; };
/* Only a full YYYY-MM-DD is a day. A pre-launch stage date the source gives as a
   quarter, a month or a bare year ('1Q2027', 'April-May 2027', '2027') is shown as
   written: Date would turn it into 'Invalid Date', or a bare year into 01 Jan. */
const fdate = (s, short) => { if (!s) return ''; if (!/^\d{4}-\d\d-\d\d$/.test(s)) return String(s); const d = new Date(s + 'T00:00:00');
  return d.toLocaleDateString('en-GB', short ? { day: '2-digit', month: 'short' } : { day: '2-digit', month: 'short', year: 'numeric' }); };
const SVGNS = 'http://www.w3.org/2000/svg';
const sv = (t, a) => { const e = document.createElementNS(SVGNS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
const trunc = (s, n) => s.length > n ? s.slice(0, n - 1) + '…' : s;
const wide = () => Math.min(1240, ($('#movers').clientWidth || 860));

/* ---------- tooltip ---------- */
const tip = $('#tip');
function showTip(ev, rows, title) {
  tip.textContent = '';
  if (title) tip.appendChild(el('div', 'tn', title));
  rows.forEach(r => {
    const line = el('div', 'tr');
    if (r.color) { const k = el('span', 'key'); k.style.background = r.color; line.appendChild(k); }
    line.appendChild(el('span', 'tv', r.value));
    if (r.label) { const l = el('span', 'tn'); l.textContent = r.label; l.style.marginTop = '0'; line.appendChild(l); }
    tip.appendChild(line);
  });
  tip.style.opacity = '1';
  const w = 240;
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + w > innerWidth) x = Math.max(8, ev.clientX - w - 14);
  const h = tip.offsetHeight + 10;
  if (y + h > innerHeight) y = Math.max(8, ev.clientY - h);
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
const hideTip = () => { tip.style.opacity = '0'; };
addEventListener('scroll', hideTip, true);
/* A tap has to work as well as a mouse. On a touch screen the finger lifting
   sends pointerleave at once, so hiding on every pointerleave meant the tracker
   charts never showed a figure on an iPad (found 24 Dec 2026). A tapped figure
   stays until the next tap elsewhere or a scroll. */
function onHit(hit, show) {
  hit.addEventListener('pointermove', show); hit.addEventListener('pointerdown', show);
  hit.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') hideTip(); });
}
document.addEventListener('pointerdown', e => { if (!(e.target.closest && e.target.closest('.hit'))) hideTip(); }, true);

const ALL = DATA.projects;
/* Order and grouping are decided in Python now, so the switcher does not have
   to infer them from whatever order projects.csv happens to be in. */
const TRACKERS = DATA.trackers && DATA.trackers.length ? DATA.trackers : (() => {
  const t = [];
  ALL.forEach(p => { if (!t.some(x => x.key === p.tracker)) t.push({ key: p.tracker, label: p.trackerLabel, kind: p.trackerKind || 'area' }); });
  return t;
})();
/* '' is the home page. The tracker lives in the address (#johor), so the
   phone's back button returns to Home and a bookmark reopens the same tracker. */
const KEYS = new Set(TRACKERS.map(t => t.key).concat('prelaunch', 'analysis', 'market', 'map'));
const fromHash = () => {
  let h = location.hash.slice(1).split('?')[0];
  try { h = decodeURIComponent(h); } catch (e) {}
  return KEYS.has(h) ? h : '';
};
let tracker = fromHash();
/* The tracker, Pre-launch or Analysis page last left, with its address (so its
   filters, sort or analysis come back too). Home is skipped: it is a menu. */
let lastView = null, shownHash = location.hash;
const viewLabel = k => k === 'prelaunch' ? 'Pre-launch' : k === 'analysis' ? 'Analysis' : k === 'market' ? 'Market' : k === 'map' ? 'Map' : (TRACKERS.find(t => t.key === k) || {}).label || k;
function route(key) {
  if (key === tracker) return;
  if (tracker) lastView = { key: tracker, hash: location.hash };
  history.pushState(null, '', key ? '#' + key : location.pathname + location.search);
  tracker = key;
  clearView(); closeFilter();
  if (key === 'analysis') AN.reset();
}
function goBack() {
  const v = lastView; if (!v) return;
  lastView = tracker ? { key: tracker, hash: location.hash } : null;
  history.pushState(null, '', v.hash);
  tracker = v.key; readView(); closeFilter(); pickedKey = null; FOCUS = null; tableMore = false; render(); scrollTo(0, 0);
}
/* Opens Analysis already set up (a project, or one tracker). */
function openAnalysis(q) {
  route('analysis'); pickedKey = null; FOCUS = null; AN.go(q); render(); scrollTo(0, 0);
}
/* A project's name opens it in Analysis (Compare projects), where others can be added.
   In Select to compare mode (26 Nov 2026, her call) a tap ticks it instead:
   up to CMP_MAX, kept while she moves between trackers, and Compare opens
   them all, fresh. Turning the mode off or Clear drops the ticks. */
/* ---------- prices (website only, agreed 8 Dec 2026; see prices.py) ----------
   List price for every figure and band, the same bands for every project,
   SPA vs list as the one signed-price figure, built % and handover read
   about weekly. Table: the latest handover across a project's codes; the
   panel lists each phase. */
const km = n => n === null || n === undefined ? '–' :
  n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'm' : Math.round(n / 1e3) + 'k';
const rmf = n => n === null || n === undefined ? '–' : 'RM ' + Math.round(n).toLocaleString('en-US');
const gapf = g => g === null || g === undefined ? '–' : g < 0.0005 ? '0%' : '−' + (g * 100).toFixed(1) + '%';
const priceStale = p => p.price && DATA.todayDate && p.price.date < DATA.todayDate ? p.price.date : null;
/* A price TEDUH typed wrong (prices.py odd_list / odd_spa): flagged with a short
   note and left out of the figures (her call, 24 Dec 2026). */
function oddNote(r) {
  if (!r || !r.odd) return '';
  const all = (r.odd_eg || []).map(x => x[1]).sort((a, b) => a - b), n = all.length;
  const at = !n ? 'an impossible price' : n === 1 ? rmf(all[0]) : rmf(all[0]) + ' to ' + rmf(all[n - 1]);
  const kinds = new Set((r.odd_eg || []).map(x => x[0])), k = kinds.size === 1 && kinds.has('SPA') ? 'SPA price' : 'list price';
  return nf(r.odd) + (r.odd === 1 ? ' unit has' : ' units have') + ' a ' + k + ' of ' + at + ' on TEDUH, which looks like a typing mistake. Left out of the prices here; still counted in units and sold.';
}
/* The phase whose handover is latest (an approved new date counts), for the table. */
const lastPhase = p => (p.phases || []).filter(h => h.handoverNew || h.handover)
  .sort((a, b) => (a.handoverNew || a.handover) < (b.handoverNew || b.handover) ? -1 : 1).pop() || null;
/* For Built: that phase, or, before any SPA is signed (no handover date yet), the first one read. */
const builtPhase = p => lastPhase(p) || (p.phases || [])[0] || null;
/* "Apr 2030": in the table the year is what matters for a handover. */
function pricePanel(p) {
  const host = $('#prices'); if (!host) return;
  host.textContent = '';
  $('#prname').textContent = p ? '· ' + p.name : '';
  if (!p) {
    /* The weekly chart is on the whole tracker: prices need one project. */
    const L = pickList().filter(x => x.price || (x.phases || []).length);
    if (!L.length) { host.appendChild(el('p', 'note', 'No TEDUH prices for these projects yet.')); return; }
    const sel = el('select', 'ssel'); sel.id = 'prSel'; sel.setAttribute('aria-label', 'Choose a project to see its prices');
    sel.appendChild(new Option('Choose a project…', ''));
    L.forEach(x => sel.appendChild(new Option(pickName(x), pkey(x))));
    sel.onchange = () => {
      const c = $('#prcard'), was = c.getBoundingClientRect().top;
      pickedKey = sel.value; picker(); weekly();
      scrollBy(0, c.getBoundingClientRect().top - was);     // the card stays put while the one above grows
    };
    host.appendChild(sel);
    return;
  }
  const r = p.price;
  if (!r) {
    host.appendChild(el('p', 'note', p.code ? 'No TEDUH prices for this project yet. They are read with each morning\'s refresh.'
                                             : 'No TEDUH code yet, so no prices.'));
    return;
  }
  if (priceStale(p)) host.appendChild(el('p', 'note stale', 'Prices as at ' + fdate(r.date) + ': TEDUH did not return this project since.'));
  if (r.odd) {
    const o = el('p', 'note prodd'); o.appendChild(el('b', '', 'Wrong price on TEDUH')); o.appendChild(document.createTextNode(' ' + oddNote(r)));
    host.appendChild(o);
  }
  const box = el('div', 'kpis'); host.appendChild(box);
  const add = (l, v, d) => {
    const c = el('div', 'kpi'); c.appendChild(el('div', 'l', l)); c.appendChild(el('div', 'v', v));
    if (d) { const dd = el('div', 'd'); if (typeof d === 'string') dd.textContent = d; else dd.appendChild(d); c.appendChild(dd); }
    box.appendChild(c);
  };
  add('List price', r.list_lo === null ? '–' : km(r.list_lo) + (r.list_hi !== r.list_lo ? ' – ' + km(r.list_hi) : ''),
      'all ' + nf(r.priced) + ' units' + (r.priced < r.units ? ' with a price' : ''));
  add('SPA price', r.spa_lo === null ? '–' : km(r.spa_lo) + (r.spa_hi !== r.spa_lo ? ' – ' + km(r.spa_hi) : ''),
      r.spa_n ? nf(r.spa_n) + ' sold units' : 'no SPA prices yet');
  add('SPA vs list', gapf(r.gap),
      r.gap === null ? 'needs sold units' : 'typical; range ' + gapf(r.gap_lo).replace('−', '') + ' to ' + gapf(r.gap_hi).replace('−', ''));
  add('Unsold from', r.unsold_from === null ? (r.sold >= r.units ? 'Sold out' : '–') : rmf(r.unsold_from),
      nf(r.units - r.sold) + ' units left on TEDUH');
  const ph = lastPhase(p), bp = builtPhase(p);
  add('Built', bp && bp.built !== null ? bp.built.toFixed(1) + '%' : '–', bp ? 'TEDUH status: ' + (bp.status || '–') : 'not read yet');
  if (ph) {
    const d = el('span');
    if (ph.handoverNew) { d.appendChild(el('span', 'ext', 'extended ' + ph.extension.replace(/\s*bulan/i, ' months')));
                          d.appendChild(document.createTextNode(' from ' + fdate(ph.handover))); }
    else d.textContent = ph.firstSpa ? 'first SPA ' + fdate(ph.firstSpa) : '';
    add('Handover (SPA)', fdate(ph.handoverNew || ph.handover), d);
  } else add('Handover (SPA)', '–', (p.phases || []).length ? 'no SPA signed yet' : 'not read yet');

  host.appendChild(el('h3', '', 'Sold and unsold by price band'));
  const lg = el('div', 'lg');
  [['var(--blue)', 'Sold'], ['var(--track)', 'Unsold']].forEach(([c, t]) => {
    const s_ = el('span'); const i = el('i', 'sw'); i.style.background = c; s_.appendChild(i); s_.appendChild(document.createTextNode(t)); lg.appendChild(s_);
  });
  host.appendChild(lg);
  const max = Math.max(1, ...r.bands.map(b => b.n));
  const bars = el('div', 'pbars');
  r.bands.forEach(b => {
    bars.appendChild(el('div', 'lab', b.label));
    const bar = el('div', 'pbar'); bar.style.width = (b.n / max * 100).toFixed(1) + '%';
    const sd = el('div', 'sd'); sd.style.flex = b.sold; const us = el('div', 'us'); us.style.flex = b.n - b.sold;
    bar.appendChild(sd); bar.appendChild(us); bars.appendChild(bar);
    bars.appendChild(el('div', 'cnt', nf(b.sold) + ' / ' + nf(b.n - b.sold)));
  });
  host.appendChild(bars);
  const tb = el('table'), hr = el('tr');
  ['Band (list price)', 'Units', 'Sold', 'Unsold', '% sold', 'Typical list', 'Typical SPA', 'SPA vs list']
    .forEach((c, i) => hr.appendChild(el('th', i ? '' : 'l', c)));
  tb.appendChild(el('thead')).appendChild(hr);
  const bd = el('tbody');
  r.bands.forEach(b => {
    const tr = el('tr');
    [[b.label, 'l'], [nf(b.n)], [nf(b.sold)], [nf(b.n - b.sold)], [pf(b.sold / b.n)], [rmf(b.list)],
     [b.spa === null ? '–' : rmf(b.spa)], [gapf(b.gap)]].forEach(([v, c]) => tr.appendChild(el('td', c || '', v)));
    bd.appendChild(tr);
  });
  const tt = el('tr'); tt.style.fontWeight = '750';
  [['Total', 'l'], [nf(r.priced)], [nf(r.bands.reduce((a, b) => a + b.sold, 0))],
   [nf(r.priced - r.bands.reduce((a, b) => a + b.sold, 0))], [''], [''], [''], ['']]
    .forEach(([v, c]) => tt.appendChild(el('td', c || '', v)));
  bd.appendChild(tt); tb.appendChild(bd);
  const w1 = el('div', 'scroll'); w1.appendChild(tb); host.appendChild(w1);

  /* Bumi / non-Bumi (her call, 15 Dec 2026): TEDUH's own "kuotaBumi" flag on
     each unit, from the same daily unit list, so it refreshes every morning.
     Non-Bumi is every other unit TEDUH lists; the Total row ties to TEDUH's
     units and sold. */
  if (r.bumi) {
    host.appendChild(el('h3', '', 'Bumi and non-Bumi'));
    const tq = el('table'), hq = el('tr');
    ['Lots', 'Units', 'Sold', 'Unsold', '% sold'].forEach((c, i) => hq.appendChild(el('th', i ? '' : 'l', c)));
    tq.appendChild(el('thead')).appendChild(hq);
    const bq = el('tbody');
    const bs = r.bumi_sold || 0;
    [['Bumi', r.bumi, bs], ['Non-Bumi', r.units - r.bumi, r.sold - bs], ['Total', r.units, r.sold]].forEach(([t, n, s_], i) => {
      const tr = el('tr'); if (i === 2) tr.style.fontWeight = '750';
      [[t, 'l'], [nf(n)], [nf(s_)], [nf(n - s_)], [n ? pf(s_ / n) : '–']].forEach(([v, c]) => tr.appendChild(el('td', c || '', v)));
      bq.appendChild(tr);
    });
    tq.appendChild(bq);
    const wq = el('div', 'scroll'); wq.appendChild(tq); host.appendChild(wq);
  }

  if ((p.phases || []).length > 1) {
    host.appendChild(el('h3', '', 'Phases'));
    const t2 = el('table'), h2 = el('tr');
    ['Code', 'Status', 'Built', 'First SPA', 'Handover (SPA)', 'Read'].forEach((c, i) => h2.appendChild(el('th', i < 2 ? 'l' : '', c)));
    t2.appendChild(el('thead')).appendChild(h2);
    const b2 = el('tbody');
    p.phases.forEach(h => {
      const tr = el('tr');
      tr.appendChild(el('td', 'l', h.code)); tr.appendChild(el('td', 'l', h.status || '–'));
      tr.appendChild(el('td', '', h.built === null ? '–' : h.built.toFixed(1) + '%'));
      tr.appendChild(el('td', '', h.firstSpa ? fdate(h.firstSpa) : '–'));
      const ho = el('td', h.handoverNew ? 'ext' : '', h.handoverNew ? fdate(h.handoverNew) : (h.handover ? fdate(h.handover) : '–'));
      if (h.handoverNew) ho.title = 'Extended ' + h.extension + ' from ' + fdate(h.handover);
      tr.appendChild(ho); tr.appendChild(el('td', '', fdate(h.read, true)));
      b2.appendChild(tr);
    });
    t2.appendChild(b2);
    const w2 = el('div', 'scroll'); w2.appendChild(t2); host.appendChild(w2);
  }
  const notes = ['Bands use the list price, because unsold units have no SPA price. "Typical" is the median.'];
  notes.push(r.bumi ? 'Bumi lots are the units TEDUH marks as Bumi quota.' : 'No Bumi-quota lots on TEDUH.');
  if (p.units && r.units !== p.units)
    notes.push('TEDUH lists ' + nf(r.units) + ' units; your total is ' + nf(p.units) + '. Price counts are TEDUH\'s.');
  notes.push('Prices read ' + fdate(r.date) + (bp ? '; built and handover read ' + fdate(bp.read) : '') + '.');
  host.appendChild(el('p', 'prfoot', notes.join(' ')));
}

const CMP_MAX = 6;
let SELECT = false;
const TICKS = new Map();            // Analysis project key -> name, in the order ticked
function nameBtn(p) {
  const q = AN.forProject(p);
  if (!q) return document.createTextNode(p.name);
  const k = q.picks[0], b = el('button', 'anlink pname');
  b.dataset.k = k;
  if (SELECT) {
    b.classList.add('pick'); b.setAttribute('aria-pressed', String(TICKS.has(k)));
    b.appendChild(el('span', 'tickbox')); b.appendChild(document.createTextNode(p.name));
    b.title = 'Tick ' + p.name + ' to compare it';
    b.onclick = e => { e.stopPropagation(); tick(k, p.name); };
  } else {
    b.textContent = p.name;
    b.title = 'Analyse ' + p.name + ': its sales over time, and add others to compare';
    b.onclick = e => { e.stopPropagation(); openAnalysis(q); };
  }
  return b;
}
/* The RM tag after a name (her call, 10 Dec 2026): the name opens Analysis,
   the tag picks the project and goes to its Prices card. Shown once TEDUH's
   prices or built % / handover have been read for it. */
function priceTag(p) {
  if (SELECT || !(p.price || (p.phases || []).length)) return null;
  const bad = p.price && p.price.odd;
  const b = el('button', 'prtag' + (bad ? ' odd' : ''), bad ? 'RM !' : 'RM');
  b.type = 'button';
  b.title = 'Prices, built % and handover for ' + p.name + (bad ? '. ' + oddNote(p.price) : '');
  b.setAttribute('aria-label', b.title);
  b.onclick = e => {
    e.stopPropagation();
    pickedKey = pkey(p); picker(); weekly();
    /* Instant (smooth can do nothing on some engines), then clear of the
       sticky bar at the top so the card's title shows. */
    const c = $('#prcard'), bar = document.querySelector('.secnav');
    if (c) window.scrollTo(0, c.getBoundingClientRect().top + scrollY - (bar ? bar.getBoundingClientRect().height : 0) - 8);
  };
  return b;
}
function tick(k, name) {
  if (TICKS.has(k)) TICKS.delete(k);
  else if (TICKS.size >= CMP_MAX) { cmpbar('Compare takes ' + CMP_MAX + ' at most. Untick one first.'); return; }
  else TICKS.set(k, name);
  document.querySelectorAll('.pname.pick').forEach(x => { if (x.dataset.k === k) x.setAttribute('aria-pressed', String(TICKS.has(k))); });
  cmpbar();
}
function setSelect(on) { SELECT = on; TICKS.clear(); render(); }
/* The bar at the bottom while ticking: how many, Compare, Clear, Cancel. */
function cmpbar(msg) {
  const host = $('#cmpbar'); if (!host) return;
  host.textContent = '';
  const onTracker = tracker && tracker !== 'prelaunch' && tracker !== 'analysis' && tracker !== 'market' && tracker !== 'map';
  host.hidden = !(SELECT && onTracker);
  if (host.hidden) return;
  const n = TICKS.size;
  const small = innerWidth < 640;        // a phone has room for the count only
  const cn = el('span', 'cn', msg ? (small ? CMP_MAX + ' at most' : msg)
    : n ? n + ' of ' + CMP_MAX + (small ? '' : ' ticked: ' + [...TICKS.values()].join(', ')) : small ? 'Tap names' : 'Tap project names to tick them, up to ' + CMP_MAX);
  cn.title = [...TICKS.values()].join(', '); host.appendChild(cn);
  const go = el('button', 'go', n > 1 ? 'Compare ' + n + ' \u25b8' : 'Compare \u25b8');
  go.disabled = !n;
  go.onclick = () => {
    const q = AN.blank(); q.a = 'projects'; q.picks = [...TICKS.keys()];
    q.per = AN.S.per; q.ly = AN.S.ly;              // the Period and Chart she last used
    SELECT = false; TICKS.clear(); host.hidden = true; openAnalysis(q);
  };
  const clr = el('button', 'x', 'Clear'); clr.disabled = !n; clr.onclick = () => { TICKS.clear(); render(); };
  const off = el('button', 'x', 'Cancel'); off.onclick = () => setSelect(false);
  host.appendChild(go); host.appendChild(clr); host.appendChild(off);
}

/* ---------- sort + filter ----------
   Per tracker and per visit: leaving the tracker clears both, so a page always
   opens in Excel order with nothing hidden. The address carries them, so a
   filtered view can be bookmarked or sent. Excel order is never altered. */
const STATUSES = { selling: 'Selling', stalled: 'No sales in 4 weeks', soldout: 'Sold out', nocode: 'No TEDUH code' };
const KINDS = ['Landed', 'High-rise', 'Mixed', 'none'];
const lastNone = (a, b) => (a === 'none') - (b === 'none');
const FACETS = [
  { id: 'year', label: 'Launch year', of: p => p.apdl ? p.apdl.slice(0, 4) : 'none',
    show: v => v === 'none' ? 'No APDL date' : v, order: (a, b) => lastNone(a, b) || (a < b ? 1 : a > b ? -1 : 0) },
  { id: 'status', label: 'Status', of: p => p.status, show: v => STATUSES[v] || v,
    order: (a, b) => Object.keys(STATUSES).indexOf(a) - Object.keys(STATUSES).indexOf(b) },
  { id: 'type', label: 'Type', of: p => p.kind || 'none', show: v => v === 'none' ? 'Not stated' : v,
    order: (a, b) => KINDS.indexOf(a) - KINDS.indexOf(b) },
  { id: 'state', label: 'State', of: p => p.state || 'none', show: v => v === 'none' ? 'Not stated' : v,
    order: (a, b) => lastNone(a, b) || a.localeCompare(b) },
];
let flt, sort;
function clearView() { flt = { q: '' }; FACETS.forEach(f => { flt[f.id] = new Set(); }); sort = { key: '', dir: 0 }; }
clearView();
const nFilters = () => (flt.q.trim() ? 1 : 0) + FACETS.reduce((a, f) => a + flt[f.id].size, 0);
const filtered = () => nFilters() > 0;
function readView() {
  clearView();
  if (tracker === 'analysis') { AN.reset(); AN.readHash(); return; }
  if (tracker === 'market') { MK.readHash(); return; }
  if (tracker === 'map') { MAP.readHash(); return; }
  const i = location.hash.indexOf('?');
  if (i < 0 || !tracker) return;
  const u = new URLSearchParams(location.hash.slice(i + 1));
  flt.q = u.get('q') || '';
  FACETS.forEach(f => (u.get(f.id) || '').split(',').filter(Boolean).forEach(v => flt[f.id].add(v)));
  const m = /^(.+)-(up|down)$/.exec(u.get('sort') || '');
  if (m && sortVal(m[1])) sort = { key: m[1], dir: m[2] === 'up' ? 1 : -1 };
}
function writeView() {
  const u = new URLSearchParams();
  if (flt.q.trim()) u.set('q', flt.q.trim());
  FACETS.forEach(f => { if (flt[f.id].size) u.set(f.id, [...flt[f.id]].join(',')); });
  if (sort.key) u.set('sort', sort.key + (sort.dir > 0 ? '-up' : '-down'));
  const q = u.toString();
  history.replaceState(null, '', '#' + tracker + (q ? '?' + q : ''));
  shownHash = location.hash;
}
const fold = t => (t || '').toLowerCase();
const matchQ = p => {
  const h = fold(p.name + ' ' + (p.teduhName || '') + ' ' + (p.codes || []).join(' '));
  return fold(flt.q).split(/\s+/).filter(Boolean).every(w => h.includes(w));
};
/* Ticks inside one group are either/or; the groups narrow each other. `skip`
   leaves one group out, so its own chips can show what each would give. */
const passes = (p, skip) => matchQ(p) && FACETS.every(f => f.id === skip || !flt[f.id].size || flt[f.id].has(f.of(p)));
const matches = () => vis().filter(p => passes(p));

const liveDay = () => !!DATA.todayDate && DATA.todayDate !== DATA.weekLatest;
const SORTS = [['apdl', 'APDL date', -1], ['pct', 'Sold %', -1], ['sold', 'Units sold', -1], ['unsold', 'Units unsold', -1],
               ['new', 'New sales this week', -1], ['units', 'Total units', -1], ['name', 'Project name', 1]];
const TEXT_SORTS = { name: 'Project name', code: 'Code', dev: 'Developer' };
/* key -> value reader, or null for a key this page does not know. A week
   column is "w:<date>:new|sold|pct". */
function sortVal(key) {
  const cur = p => (liveDay() ? p.todaySold : p.wSold);
  const nil = v => v === null || v === undefined;
  const simple = {
    apdl: p => p.apdl || null, units: p => p.units || null, name: p => fold(p.name), dev: p => fold(p.developer) || null,
    code: p => p.code ? p.code.split('-').map(x => x.padStart(6, '0')).join('-') : null,
    sold: cur, pct: p => (nil(cur(p)) || !p.units) ? null : cur(p) / p.units,
    unsold: p => (nil(cur(p)) || !p.units) ? null : p.units - cur(p),
    new: p => (liveDay() ? p.todayNew : p.wNew),
  };
  if (Object.prototype.hasOwnProperty.call(simple, key)) return simple[key];
  const m = /^w:(\d{4}-\d\d-\d\d):(new|sold|pct)$/.exec(key);
  if (!m) return null;
  return p => {
    const i = p.weekly.findIndex(x => x.d === m[1]);
    if (i < 0) return null;
    const v = p.weekly[i].v;
    if (m[2] === 'sold') return v;
    if (m[2] === 'pct') return p.units ? v / p.units : null;
    return i ? v - p.weekly[i - 1].v : null;
  };
}
/* The tracker as it is on screen: filtered, then sorted. Pinned rows stay on
   top, group headings stay in her order with the sort running inside each,
   blanks go last either way round, and ties keep Excel order. */
function view() {
  const base = vis(), list = base.filter(p => passes(p));
  const val = sort.key && sortVal(sort.key);
  if (!val) return list;
  const gi = new Map(); base.forEach(p => { if (!gi.has(p.group)) gi.set(p.group, gi.size); });
  const pos = new Map(base.map((p, i) => [p, i]));
  return list.sort((a, b) => {
    const fixed = ((b.pin === true) - (a.pin === true)) || (gi.get(a.group) - gi.get(b.group));
    if (fixed) return fixed;
    const x = val(a), y = val(b), nx = x === null || x === undefined, ny = y === null || y === undefined;
    if (nx || ny) return (nx - ny) || (pos.get(a) - pos.get(b));
    return (x < y ? -1 : x > y ? 1 : 0) * sort.dir || (pos.get(a) - pos.get(b));
  });
}
/* Small trackers fit on one screen: no Filter button there, unless a shared
   link has already filtered one. */
const FILTER_FROM = 10;
const applySF = () => { writeView(); render(); };
/* Heading taps: highest first (A to Z for names), the other way, then back to Excel order. */
function tapSort(key) {
  const first = TEXT_SORTS[key] ? 1 : -1;
  sort = sort.key !== key ? { key, dir: first } : sort.dir === first ? { key, dir: -first } : { key: '', dir: 0 };
  applySF();
}
function sortHead(th, key) {
  const label = th.textContent, on = sort.key === key;
  th.textContent = '';
  const b = el('button', 'thb', label + (on ? (sort.dir > 0 ? ' ▲' : ' ▼') : ''));
  if (on) { b.dataset.on = ''; th.setAttribute('aria-sort', sort.dir > 0 ? 'ascending' : 'descending'); }
  b.dataset.sort = key;
  b.title = 'Sort by this column';
  b.onclick = () => {
    const sc = $('#table'), x = sc.scrollLeft;
    tapSort(key);
    sc.scrollLeft = x;                       // the rebuild would jump back to the left edge
    const nb = sc.querySelector('.thb[data-sort="' + key + '"]'); if (nb) nb.focus({ preventScroll: true });
  };
  th.appendChild(b);
  return th;
}
let fOpen = false, fGroup = '';       /* panel open; which group's chips are showing */
function closeFilter() { fOpen = false; fGroup = ''; }
function sortFilterBar() {
  const sel = $('#sortSel'); sel.textContent = '';
  const add = (v, t) => { const o = el('option', '', t); o.value = v; sel.appendChild(o); };
  add('', 'Sort: Excel order');
  const word = (k, d) => TEXT_SORTS[k] ? (d > 0 ? 'A to Z' : 'Z to A') : k === 'apdl' ? (d > 0 ? 'oldest first' : 'newest first')
    : (d > 0 ? 'low to high' : 'high to low');
  SORTS.forEach(([k, t, d]) => [d, -d].forEach(dd => add(k + '|' + dd, t + ', ' + word(k, dd))));
  const cur = sort.key ? sort.key + '|' + sort.dir : '';
  if (cur && ![...sel.options].some(o => o.value === cur)) {
    const m = /^w:(.+):(.+)$/.exec(sort.key);
    add(cur, (m ? fdate(m[1], true) + ' ' + { new: 'NEW', sold: 'SOLD', pct: '%' }[m[2]] : TEXT_SORTS[sort.key])
      + ', ' + word(sort.key, sort.dir));
  }
  sel.value = cur; sel.classList.toggle('on', !!cur);
  sel.onchange = () => { const [k, d] = sel.value.split('|'); sort = k ? { key: k, dir: +d } : { key: '', dir: 0 }; applySF(); };

  const n = nFilters(), fb = $('#fbtn');
  fb.textContent = 'Filter' + (n ? ' (' + n + ')' : '');
  fb.setAttribute('aria-expanded', String(fOpen));
  fb.setAttribute('aria-pressed', String(n > 0));
  fb.onclick = () => { if (fOpen) closeFilter(); else fOpen = true; sortFilterBar(); };
  fb.hidden = !n && vis().length < FILTER_FROM;
  if (fb.hidden) closeFilter();

  const pan = $('#fpanel'); pan.hidden = !fOpen;
  /* The box is kept while she types in it; only the chips below are redrawn. */
  const typing = document.activeElement && document.activeElement.id === 'fq';
  if (fOpen && !typing) {
    pan.textContent = '';
    const top = el('div', 'ftop');
    const q = el('input', 'sgin'); q.id = 'fq'; q.placeholder = 'Name, TEDUH name or code'; q.type = 'search'; q.value = flt.q; q.autocomplete = 'off';
    q.setAttribute('aria-label', 'Filter by project name, TEDUH name or code');
    let t; const at = tracker;
    q.oninput = () => { clearTimeout(t); t = setTimeout(() => { if (at !== tracker) return; flt.q = q.value; applySF(); }, 220); };
    top.appendChild(q);
    const done = el('button', 'ghost', 'Hide');
    done.title = 'Close the filter. Anything ticked stays on.';
    done.onclick = () => { closeFilter(); sortFilterBar(); fb.focus({ preventScroll: true }); };
    top.appendChild(done); pan.appendChild(top);
    const box = el('div'); box.id = 'ffac'; pan.appendChild(box);
  }
  const fac = $('#ffac');
  if (fOpen && fac) {
    fac.textContent = '';
    /* One short row of groups; tapping one shows its chips, one group at a time. */
    const row = el('div', 'frow'); fac.appendChild(row);
    FACETS.forEach(f => {
      /* A value from a shared link that this tracker no longer has still shows, so it can be unticked. */
      const vals = [...new Set(vis().map(f.of).concat([...flt[f.id]]))].sort(f.order);
      if (vals.length < 2 && !flt[f.id].size) return;      // nothing to choose between
      const on = [...flt[f.id]].sort(f.order).map(f.show), open = fGroup === f.id;
      const d = el('button', 'fdrop' + (on.length ? ' on' : ''),
        f.label + ': ' + (on.length > 2 ? on.length + ' ticked' : on.join(', ') || 'any') + (open ? ' ▴' : ' ▾'));
      d.dataset.g = f.id;
      d.setAttribute('aria-expanded', String(open));
      d.onclick = () => {
        fGroup = open ? '' : f.id; sortFilterBar();
        const nd = document.querySelector('#ffac .fdrop[data-g="' + f.id + '"]'); if (nd) nd.focus({ preventScroll: true });
      };
      row.appendChild(d);
      if (!open) return;
      const chips = el('div', 'chips');
      vals.forEach(v => {
        const c = vis().filter(p => passes(p, f.id) && f.of(p) === v).length, tick = flt[f.id].has(v);
        const b = el('button', 'chip', f.show(v));
        b.appendChild(el('i', '', String(c)));
        b.setAttribute('aria-pressed', String(tick));
        b.dataset.f = f.id + ':' + v;
        b.disabled = !c && !tick;
        if (v === 'stalled') b.title = 'No unit sold in the four weeks to the last Friday reading, nor since. Projects tracked for less than four weeks count as Selling.';
        b.onclick = () => {
          if (tick) flt[f.id].delete(v); else flt[f.id].add(v);
          applySF();
          const nb = [...document.querySelectorAll('#ffac .chip')].find(x => x.dataset.f === f.id + ':' + v);
          if (nb) nb.focus({ preventScroll: true });
        };
        chips.appendChild(b);
      });
      fac.appendChild(chips);
    });
  }

  const sum = $('#fsum'); sum.textContent = ''; sum.hidden = !n && !sort.key;
  if (n) {
    const bits = [];
    if (flt.q.trim()) bits.push('“' + flt.q.trim() + '”');
    FACETS.forEach(f => { if (flt[f.id].size) bits.push([...flt[f.id]].sort(f.order).map(f.show).join(' or ')); });
    sum.appendChild(el('span', '', 'Showing ' + matches().length + ' of ' + vis().length + ' projects: ' + bits.join(' · ')));
    const b = el('button', 'ghost', 'Clear filters'); b.onclick = clearFilters; sum.appendChild(b);
  }
  if (sort.key) {
    const b = el('button', 'ghost', 'Back to Excel order');
    b.onclick = () => { sort = { key: '', dir: 0 }; applySF(); };
    sum.appendChild(b);
  }
}
function clearFilters() { const keep = sort; clearView(); sort = keep; const q = $('#fq'); if (q) q.value = ''; applySF(); }
/* Pinned projects lead their tracker and stay visible while the table scrolls. */
const vis = () => ALL.filter(p => p.tracker === tracker)
                     .sort((a, b) => (b.pin === true) - (a.pin === true));

/* Sold-out projects stay in the table (greyed, tagged) but leave every chart
   until the secnav toggle brings them back. A searched project is always let
   through so search never lands on nothing. */
const pkey = p => p.code || ('NOCODE-' + p.name);
/* Date of the last reading when TEDUH gave none today, else null. */
const staleOf = p => {
  const s = p.series || [];
  // No code = never scraped (The Eclipse): its old figure is hers, not a miss.
  return (p.code && s.length && DATA.todayDate && s[s.length - 1].d < DATA.todayDate) ? s[s.length - 1].d : null;
};
const staleTag = p => {
  const d = staleOf(p);
  if (!d) return null;
  const t = el('span', 'stag', 'As at ' + fdate(d, true));
  t.title = 'TEDUH did not return this project today. Figures are its last complete reading, ' + fdate(d) + '.';
  return t;
};
const soldOut = p => !!p.units && p.todaySold !== null && p.todaySold !== undefined && p.todaySold >= p.units;
let showSold = false;
/* Top-projects view: only the N projects closest to selling out (ranked in
   Python by share of units sold as at today) reach the charts and unit-type
   tables, listed ascending so the one nearest sold out comes last. The
   weekly table keeps Excel order and folds the rest. A searched or picked
   project always passes. */
let topOnly = false;           /* opens showing everything; the section-bar toggle enters Top view */
let tableMore = false;         /* Top view: whether the collapsed table rows are open */
let FOCUS = null;              /* pkey of a picked search result, shown in every section */
let pickedKey = null;          /* weekly-chart selection, by key so filters can't shift it */
let JUMP = null;               /* the search box's jump to a project, set below; the Map page uses it */
let QSCOPE = null;             /* the search box's placeholder for the page shown, set below */
/* A filter pauses the Top view: the top 3 of the tracker may not be in the
   filtered list at all, and "#1" always means #1 of the whole tracker. */
const topOn = () => topOnly && !filtered();
const inTop = (p, k) => !topOn() || p.top || pkey(p) === FOCUS || (k && pkey(p) === k);
const topOrder = list => topOn() ? list.slice().sort((a, b) => ((a.pctNow || 0) - (b.pctNow || 0)) || ((a.soldNow || 0) - (b.soldNow || 0))) : list;
/* A new SPV or a name match is a guess -- never added, waits on her. */
const needsCheck = f => f.kind === 'name-match' || f.kind === 'new-spv';
/* Companies with a developer licence and no project yet: waiting for her
   answer (check), or approved and kept on record (accepted). Never rows. */
const companiesOf = k => (DATA.companies || {})[k] || { check: [], accepted: [] };
const nChecks = k => ((DATA.watch || {})[k] || []).filter(needsCheck).length + companiesOf(k).check.length;

/* "Resolve…" reveals two links to GitHub's new-file page, pre-filled with
   data/teduh_watch_resolved/<code> = accept | dismiss. Nothing changes until
   she taps Commit there, which needs write access to the repo -- that is the
   guard against a stray tap. scripts/apply_resolutions.py applies it. */
function resolveLinks(f) {
  return answerLinks([[f.kind === 'name-match'
    ? 'Yes — put ' + f.code + ' on “' + (f.label || 'that row') + '”'
    : 'Yes — add it to this tracker', f.code, 'accept'], ['Not theirs — dismiss', f.code, 'dismiss']]);
}
/* links: [[text, file name, what the file says]] */
function answerLinks(links, open) {
  const box = el('span', 'wnres');
  const more = el('button', 'wnlink', open || 'Resolve…');
  const opts = el('span', 'wnopts'); opts.hidden = true;
  links.forEach(([text, file, value]) => {
    const a = el('a', 'wnlink', text);
    a.href = 'https://github.com/' + DATA.repo + '/new/main/data/teduh_watch_resolved?filename='
      + encodeURIComponent(file) + '&value=' + encodeURIComponent(value);
    a.target = '_blank'; a.rel = 'noopener';
    opts.appendChild(a);
  });
  opts.appendChild(el('span', 'wnhint', 'Opens GitHub — tap Commit there to confirm.'));
  more.onclick = () => { opts.hidden = !opts.hidden; more.textContent = opts.hidden ? open || 'Resolve…' : 'Cancel'; };
  box.appendChild(more); box.appendChild(opts);
  return box;
}

/* One purple box for the companies that look like this developer's and have a
   licence but no project yet (her ask, 29 Dec 2026). Approving one puts it on
   record; it never becomes a row. */
const CO_SHOW = 3;
let coAll = null;              /* the tracker whose box shows every company */
function companyBox(k, label) {
  const list = companiesOf(k).check, one = list.length === 1;
  const row = el('div', 'wnrow check' + (coAll === k ? ' coall' : ''));
  row.appendChild(el('b', '', 'Check: '));
  row.appendChild(document.createTextNode((one ? '1 company looks' : list.length + ' companies look') + ' like '
    + label + '’s. ' + (one ? 'It has' : 'They have') + ' a developer licence but no project on TEDUH yet. '
    + 'Approving ' + (one ? 'it' : 'them') + ' only keeps a record: nothing is added to the table. If you dismiss '
    + (one ? 'it' : 'one') + ', you’ll still be asked about its first project if the details match.'));
  list.forEach((c, i) => {
    const r = el('div', 'corow' + (i >= CO_SHOW ? ' plextra' : ''));
    r.appendChild(el('b', 'plnm', c.name));
    r.appendChild(document.createTextNode(' (' + c.code + ')' + (c.lic ? ' — licensed ' + fdate(c.lic) : '')));
    r.appendChild(el('div', 'wnwhy', c.why));
    r.appendChild(answerLinks([['Yes — ' + label + '’s, keep on record', c.code, 'accept'],
                               ['Not theirs — dismiss', c.code, 'dismiss']]));
    row.appendChild(r);
  });
  if (!one) {
    const foot = el('div', 'cofoot'), extra = list.length - CO_SHOW;
    if (extra > 0) {
      const say = () => coAll === k ? 'Show fewer' : 'Show ' + extra + ' more to check';
      const tog = el('button', 'plnewtog', say());
      tog.onclick = () => { coAll = coAll === k ? null : k; row.classList.toggle('coall', coAll === k); tog.textContent = say(); };
      foot.appendChild(tog);
    }
    foot.appendChild(answerLinks([['Yes — all ' + list.length + ' are ' + label + '’s, keep on record',
      'companies-' + k + '-' + list[0].code, list.map(c => c.code + ' accept').join('\n')]], 'Approve all ' + list.length + '…'));
    row.appendChild(foot);
  }
  return row;
}
/* The approved ones, folded to one blue line. */
function companyRecord(k, label) {
  const list = companiesOf(k).accepted, row = el('div', 'wnrow seen');
  row.appendChild(el('b', '', 'On record: '));
  row.appendChild(document.createTextNode(list.length + ' ' + label + (list.length === 1 ? ' company' : ' companies')
    + ' with a licence and no project yet. '));
  const ul = el('ul', 'cook'), b = el('button', 'wnlink', 'Show'); ul.hidden = true;
  list.forEach(c => ul.appendChild(el('li', '', c.name + ' (' + c.code + ')'
    + (c.lic ? ', licensed ' + fdate(c.lic) : '') + (c.ans ? ', approved ' + fdate(c.ans) : ''))));
  b.onclick = () => { ul.hidden = !ul.hidden; b.textContent = ul.hidden ? 'Show' : 'Hide'; };
  row.appendChild(b); row.appendChild(ul);
  return row;
}

/* Rank badges: "#1" as a chip in HTML, "#1 " as a prefix inside SVG labels. */
const byKey = k => ALL.find(p => pkey(p) === k);
const rkText = p => (p && p.rank ? '#' + p.rank + ' ' : '');
const rkTag = p => (p && p.rank ? el('span', 'toptag', '#' + p.rank) : null);
/* Once a status is ticked it decides whether sold-out projects reach the
   charts; the section-bar switch only speaks when no status is ticked. */
const soOk = () => flt.status.size > 0 || showSold;
const act = () => topOrder(view().filter(p => (soOk() || !soldOut(p) || pkey(p) === FOCUS) && inTop(p)));
const pickList = () => topOrder(view().filter(p => (soOk() || !soldOut(p) || pkey(p) === pickedKey) && inTop(p, pickedKey)));

$('#homejump').onclick = () => $('#homepickh').scrollIntoView({ block: 'start' });
let homeOpen = '';
/* iPad Safari only shows :active colours once a touch listener exists. */
document.addEventListener('touchstart', () => {}, { passive: true });
try { homeOpen = localStorage.getItem('teduh.homeOpen') || ''; } catch (e) {}
function trackerBar() {
  const host = $('#ftrack'); host.textContent = '';
  const kinds = [['area', 'Areas'], ['developer', 'Developers']]
    .filter(([kind]) => TRACKERS.some(t => (t.kind || 'area') === kind));
  const pick = el('div', 'homepick');
  kinds.forEach(([kind, label]) => {
    const n = TRACKERS.filter(t => (t.kind || 'area') === kind).length;
    const b = el('button', 'ghost'), hp = el('span', 'hp', label);
    /* The tracker buttons carry the purple "needs your check" pills, and they
       are folded away here, so the group button shows the total. */
    let nCheck = TRACKERS.filter(t => (t.kind || 'area') === kind)
      .reduce((a, t) => a + nChecks(t.key), 0);
    if (kind === 'area') nCheck += PL.newInArea.filter(f => f.status !== 'accepted').length;
    if (nCheck) { const s = el('span', 'plus check', '+' + nCheck); s.title = 'Needs your check'; hp.appendChild(s); }
    b.appendChild(hp);
    b.appendChild(el('span', 'hs', kind === 'area'
      ? n + ' area trackers + Pre-launch + Analysis' + (DATA.napic ? ' + Market' : '') + (DATA.map ? ' + Map' : '') : n + ' developer trackers'));
    b.setAttribute('aria-expanded', String(homeOpen === kind));
    b.onclick = () => {
      homeOpen = homeOpen === kind ? '' : kind;
      try { localStorage.setItem('teduh.homeOpen', homeOpen); } catch (e) {}
      trackerBar();
    };
    pick.appendChild(b);
  });
  host.appendChild(pick);
  kinds.forEach(([kind, label]) => {
    if (homeOpen !== kind) return;
    const mine = TRACKERS.filter(t => (t.kind || 'area') === kind);
    const row = el('div', 'navrow ' + (kind === 'area' ? 'areas' : 'devs'));
    row.appendChild(el('div', 'navlab', label));
    row.appendChild(el('div', 'navcap', kind === 'area'
      ? 'Projects grouped by location, plus Pre-launch and Analysis.'
      : 'Projects grouped by developer.'));
    const btns = el('div', 'navbtns');
    mine.forEach(t => {
      const b = el('button', 'ghost'), tn = el('span', 'tn', t.label);
      b.appendChild(tn);
      const fs = (DATA.watch || {})[t.key] || [];
      const nCheck = nChecks(t.key), nAuto = fs.filter(f => !needsCheck(f)).length;
      if (nAuto) { const s = el('span', 'plus', '+' + nAuto); s.title = 'Added automatically'; tn.appendChild(s); }
      if (nCheck) { const s = el('span', 'plus check', '+' + nCheck); s.title = 'Needs your check — not added'; tn.appendChild(s); }
      const nSeen = plSeen(t.key).length;
      if (nSeen) { const s = el('span', 'plus ad', String(nSeen)); s.title = 'Rows with no TEDUH code that are advertising or have pages — see Pre-launch'; tn.appendChild(s); }
      const n = ALL.filter(p => p.tracker === t.key).length;
      b.title = n + (n === 1 ? ' project' : ' projects');
      b.setAttribute('aria-pressed', String(t.key === tracker));
      b.onclick = () => { route(t.key); pickedKey = null; FOCUS = null; tableMore = false; render(); scrollTo(0, 0); };
      btns.appendChild(b);
    });
    if (kind === 'area') {
      /* Pre-launch sits with the area sheets because it is read with them each morning. */
      const b = el('button', 'ghost'), tn = el('span', 'tn', 'Pre-launch');
      b.appendChild(tn);
      const nAct = PL.rows.filter(r => r.finds.length || r.pages.length).length;
      if (nAct) { const s = el('span', 'plus ad', String(nAct)); s.title = 'Rows with something seen'; tn.appendChild(s); }
      const nNew = PL.newInArea.filter(f => f.status !== 'accepted').length;
      if (nNew) { const s = el('span', 'plus check', '+' + nNew); s.title = 'New in your areas — needs your check'; tn.appendChild(s); }
      b.title = PL.rows.length + ' not launched yet';
      b.setAttribute('aria-pressed', String(tracker === 'prelaunch'));
      b.onclick = () => { route('prelaunch'); pickedKey = null; FOCUS = null; render(); scrollTo(0, 0); };
      btns.appendChild(b);
      const a = el('button', 'ghost'); a.appendChild(el('span', 'tn', 'Analysis'));
      a.title = 'Ask a question across every tracker';
      a.onclick = () => { route('analysis'); pickedKey = null; FOCUS = null; render(); scrollTo(0, 0); };
      btns.appendChild(a);
      if (DATA.napic) {
        /* Market (NAPIC), 8 Dec 2026: areas, and her projects once she confirms them. */
        const m = el('button', 'ghost'), mt = el('span', 'tn', 'Market');
        m.appendChild(mt);
        if (DATA.napic.toConfirm) { const c = el('span', 'plus check', String(DATA.napic.toConfirm)); c.title = 'NAPIC matches waiting for your check'; mt.appendChild(c); }
        m.title = 'Recorded sale prices from NAPIC, by area';
        m.setAttribute('aria-pressed', String(tracker === 'market'));
        m.onclick = () => { route('market'); pickedKey = null; FOCUS = null; render(); scrollTo(0, 0); };
        btns.appendChild(m);
      }
      if (DATA.map) {
        /* Map (10 Dec 2026): her projects as pins over the Market page's areas. */
        const m = el('button', 'ghost'); m.appendChild(el('span', 'tn', 'Map'));
        m.title = 'Every project on a map, with area prices, household income and the rail lines';
        m.setAttribute('aria-pressed', String(tracker === 'map'));
        m.onclick = () => { route('map'); pickedKey = null; FOCUS = null; render(); scrollTo(0, 0); };
        btns.appendChild(m);
      }
    }
    row.appendChild(btns); host.appendChild(row);
  });
}

/* ---------- weekly tracker table (mirrors the Excel sheet) ---------- */
function table() {
  const host = $('#table'); host.textContent = '';
  const weeks = DATA.weeks.slice().reverse();      // newest first
  /* Today only earns a column when it is not already the newest Friday. */
  const live = DATA.todayDate && DATA.todayDate !== DATA.weekLatest;
  const nSeed = view().filter(p => p.seeded).length;
  const nStale = view().filter(p => staleOf(p)).length;
  $('#tblnote').textContent = (live
    ? 'The orange column is today, updated every morning. Everything after it is the weekly record that feeds your Excel sheets, newest week first.'
    : 'Newest week first, matching your Excel sheets. Scroll sideways for earlier weeks.')
    + (nSeed ? ' ' + nSeed + (nSeed === 1 ? ' project is' : ' projects are')
             + ' new to the tracker, so the newest week is seeded from today’s reading (dotted underline) and has no NEW figure yet.' : '')
    + (live && nStale ? ' ' + nStale + (nStale === 1 ? ' project' : ' projects')
             + ' tagged “As at” got no reply from TEDUH today; their figures are the last complete reading, shown greyed.' : '');

  const finds = (DATA.watch || {})[tracker] || [];
  const wn = $('#watchnote'); wn.textContent = '';
  finds.forEach(f => {
    const tail = f.kind === 'name-match'
      ? '. Possible TEDUH match for “' + (f.label || 'a project tracked without a code') + '” — check it, then Resolve.'
      : f.kind === 'new-spv'
      ? '. Looks like a new project of this developer, under a new company — check it, then Resolve.'
      : f.tracked
      ? '. Added to its developer tracker automatically — figures appear from the next morning\u2019s run.'
      : (f.permit
        ? '. This developer has no developer tracker of its own, so nothing was added — the area sheets stay hand-picked.'
        : '. Registered but not licensed yet — it joins its developer tracker automatically the day its permit is issued.');
    /* Purple: her judgment needed, nothing was added. Blue edge: automatic / informational. */
    const needsHer = needsCheck(f);
    const row = el('div', 'wnrow' + (needsHer ? ' check' : ' auto'));
    row.appendChild(el('b', '', needsHer ? 'Check: ' : 'Auto: '));
    row.appendChild(document.createTextNode('New on TEDUH: ' + f.name + ' (' + f.code + ')'
      + (f.units ? ' — ' + nf(f.units) + ' units' : '')
      + (f.permit ? ', permit from ' + fdate(f.permit) : ', no sales permit yet')
      + (f.pemaju ? ' — ' + f.pemaju.replace(/\.$/, '') : '') + tail
      + (needsHer && f.seen && f.seen < DATA.todayDate ? ' Waiting since ' + fdate(f.seen) + '.' : '')));
    if (needsHer && f.why) row.appendChild(el('div', 'wnwhy', f.why));
    if (needsHer) row.appendChild(resolveLinks(f));
    wn.appendChild(row);
  });
  const co = companiesOf(tracker), trk = (TRACKERS.find(t => t.key === tracker) || {}).label || '';
  if (co.check.length) wn.appendChild(companyBox(tracker, trk));
  if (co.accepted.length) wn.appendChild(companyRecord(tracker, trk));
  const seen = plSeen(tracker);
  seen.forEach(r => {
    const row = el('div', 'wnrow seen');
    row.appendChild(el('b', '', 'Seen: '));
    row.appendChild(document.createTextNode(r.name + ' (no TEDUH code yet) — ' + plSummary(r) + ' '));
    const a = el('button', 'wnlink', 'Pre-launch ›');   // blue: .wnrow.seen .wnlink
    // Straight to this project's row, outlined, not just the top of the list.
    a.onclick = () => { route('prelaunch'); plFilter = 'all'; plFocus = r.name; render(); };
    row.appendChild(a);
    wn.appendChild(row);
  });
  wn.hidden = !finds.length && !seen.length && !co.check.length && !co.accepted.length;
  /* Phones fold the intro and the Seen lines behind this button (CSS). */
  $('#aboutbtn .aboutn').textContent = (seen.length ? ' · ' + seen.length + ' seen' : '')
    + (co.accepted.length ? ' · ' + co.accepted.length + ' on record' : '');

  const tb = el('table');
  const r1 = el('tr'), r2 = el('tr');
  const fixed = [['#', 'stick'], ['PROJECT', 'stick2'], ['APDL DATE', 'stick3'],
                 ['TOTAL UNITS', 'stick4'], ['CODE', 'opt'], ['DEVELOPER', 'opt dev']];
  fixed.forEach(([label, cls], i) => {
    /* i < 6, not i < 5: DEVELOPER's cells are left-aligned, so its header was
       the one column heading sitting over the wrong edge of its own column. */
    const th = el('th', (cls ? cls + ' ' : '') + (i < 6 ? 'l' : ''), label);
    const sk = [null, 'name', 'apdl', 'units', 'code', 'dev'][i];
    if (sk) sortHead(th, sk);
    th.rowSpan = 2; r1.appendChild(th);
  });
  if (live) {
    const th = el('th', 'live livehd', 'TODAY · ' + fdate(DATA.todayDate, true));
    th.colSpan = 3; r1.appendChild(th);
  }
  weeks.forEach((w, i) => {
    const th = el('th', 'wk' + (i === 0 ? ' new' : ''), fdate(w, true));
    th.colSpan = 3; r1.appendChild(th);
  });
  /* Remarks is pinned to the right edge, so it stays readable however far you scroll. */
  const thRem = el('th', 'l rem', 'REMARKS'); thRem.rowSpan = 2; r1.appendChild(thRem);
  const showRemarks = vis().some(p => p.remarks);
  if (!showRemarks) thRem.style.display = 'none';
  if (live) {
    r2.appendChild(sortHead(el('th', 'r2 live livehd', 'NEW'), 'new'));
    r2.appendChild(sortHead(el('th', 'r2 live', 'SOLD'), 'sold'));
    r2.appendChild(sortHead(el('th', 'r2 live', '%'), 'pct'));
  }
  weeks.forEach((w, i) => {
    const n = i === 0 ? ' new' : '';
    /* On a Friday the newest week IS today, so its headings share the menu's keys. */
    const k = x => (!live && i === 0) ? x : 'w:' + w + ':' + x;
    r2.appendChild(sortHead(el('th', 'r2 wk' + n, 'NEW'), k('new')));
    r2.appendChild(sortHead(el('th', 'r2' + n, 'SOLD'), k('sold')));
    r2.appendChild(sortHead(el('th', 'r2' + n, '%'), k('pct')));
  });
  const th = el('thead'); th.appendChild(r1); th.appendChild(r2); tb.appendChild(th);

  const bd = el('tbody');
  let section = null, nMore = 0;
  const rows = view();
  if (!rows.length) {
    const er = el('tr'), ec = el('td', 'l fempty', 'No project on this tracker matches these filters.');
    ec.colSpan = 12 + weeks.length * 3; er.appendChild(ec); bd.appendChild(er);
  }
  rows.forEach(p => {
    if (p.group && p.group !== section) {
      section = p.group;
      const gr = el('tr');
      const gc = el('td', 'l grpcell');
      gc.appendChild(el('span', '', section));
      gc.colSpan = 12 + weeks.length * 3;
      gr.appendChild(gc); bd.appendChild(gr);
    }
    const tr = el('tr', p.pin ? 'pinned' : '');
    /* Top view keeps Excel order and the group headers, but folds every
       non-top row (and its phone note) under one "Show N more" row. */
    const folded = topOn() && !p.top && pkey(p) !== FOCUS;
    if (folded) { tr.classList.add('more'); if (!tableMore) tr.classList.add('hide'); nMore++; }
    tr.dataset.proj = p.code || ('NOCODE-' + p.name);
    if (soldOut(p)) tr.classList.add('soldout');
    if (FOCUS && pkey(p) === FOCUS) tr.classList.add('focused');
    tr.appendChild(el('td', 'l stick', String(p.no ?? '')));
    const nm = el('td', 'l stick2 nm'); nm.appendChild(nameBtn(p));
    const rmTag = priceTag(p); if (rmTag) nm.appendChild(rmTag);
    if (p.top) { tr.classList.add('top'); nm.appendChild(el('span', 'toptag', '#' + p.rank)); }
    if (soldOut(p)) nm.appendChild(el('span', 'sotag', 'Sold out'));
    if (staleTag(p)) nm.appendChild(staleTag(p));
    tr.appendChild(nm);
    tr.appendChild(el('td', 'stick3', p.apdl ? fdate(p.apdl) : '–'));
    tr.appendChild(el('td', 'stick4', nf(p.units)));
    tr.appendChild(el('td', 'l opt', p.codeDisp || p.code || '–'));
    tr.appendChild(el('td', 'l opt dev', p.developer));

    const map = {}; p.weekly.forEach(s => map[s.d] = s.v);
    const delta = {}; let prev = null;
    DATA.weeks.forEach(d => {                       // chronological, for correct deltas
      const v = map[d]; if (v === undefined) return;
      if (prev !== null) delta[d] = v - prev;
      prev = v;
    });
    if (live) {
      const st = staleOf(p) ? ' stale' : '';
      tr.appendChild(newTd('live livehd' + st, p.todayNew));
      tr.appendChild(el('td', 'live' + st, p.todaySold === null ? '' : nf(p.todaySold)));
      tr.appendChild(el('td', 'live' + st, (p.todaySold === null || !p.units) ? '' : pf(p.todaySold / p.units)));
    }
    weeks.forEach((d, i) => {
      const n = i === 0 ? ' new' : '';
      const v = map[d] === undefined ? null : map[d];
      tr.appendChild(newTd('wk' + n, delta[d]));
      const sold = el('td', n, v === null ? '' : nf(v));
      /* A seeded figure is today's reading standing in for a weekly record
         this tracker has not produced yet. Marked so it is never mistaken for
         a real Friday number. */
      if (p.seeded && v !== null) {
        sold.classList.add('seed');
        sold.title = 'Seeded from today’s reading — this tracker has no weekly record yet.';
      }
      tr.appendChild(sold);
      tr.appendChild(el('td', n, (v === null || !p.units) ? '' : pf(v / p.units)));
    });
    const rem = el('td', 'l rem', p.remarks || '');
    if (!showRemarks) rem.style.display = 'none';
    tr.appendChild(rem);
    bd.appendChild(tr);

    /* Phone-only twin of the Remarks cell: a full-width line that stays put
       while the week columns scroll sideways. Hidden on desktop by CSS. */
    const noteText = (p.remarks || '').trim();
    if (noteText && noteText !== '-') {
      const nr = el('tr', 'noterow' + (p.pin ? ' pinnedNote' : '') + (folded ? ' more' + (tableMore ? '' : ' hide') : ''));
      const nc = el('td', 'l');
      nc.colSpan = 12 + weeks.length * 3;
      const box = el('div', 'notebox');
      box.appendChild(el('b', '', 'Note '));
      box.appendChild(document.createTextNode(noteText));
      nc.appendChild(box);
      nr.appendChild(nc);
      bd.appendChild(nr);
    }
  });
  if (nMore) {
    const mr = el('tr', 'morerow');
    const mc = el('td', 'l');
    mc.colSpan = 12 + weeks.length * 3;
    const mb = el('button', 'ghost', (tableMore ? 'Hide ' : 'Show ') + nMore + ' more project' + (nMore > 1 ? 's' : ''));
    mb.onclick = () => {
      tableMore = !tableMore;
      tb.querySelectorAll('tr.more').forEach(r => r.classList.toggle('hide', !tableMore));
      mb.textContent = (tableMore ? 'Hide ' : 'Show ') + nMore + ' more project' + (nMore > 1 ? 's' : '');
    };
    mc.appendChild(mb); mr.appendChild(mc); bd.appendChild(mr);
  }
  tb.appendChild(bd); host.appendChild(tb);
  host.classList.toggle('compact', compact);
  host.classList.toggle('figs', figs);
  cards(weeks, live);
  requestAnimationFrame(() => fixHead(true));
}

/* The header is two rows of variable height (and the table can be zoomed on
   phones), so measure it rather than guess. Row 2 sticks under row 1 and the
   pinned row under both. Floored, so the rows overlap by a hair instead of
   leaving a slit that scrolling rows show through.
   The table scrolls in its own box, so its headings stick to the top of that
   box, not of the screen: once the page itself scrolled, the sticky menu bar
   (#secnav) covered them -- 42 of their 75px on an iPad, all of them on a
   phone (21 Dec 2026). `off` is how far the box has gone under the bar; the
   headings and the pinned rows move down by that much. Each cell's own `top`
   is written, and only when `off` changes (the page's scroll calls this): one
   shared CSS value would restyle the whole table on every scroll.
   fixHead(true) re-measures; render, zoom and resize pass it. */
let headOff = -1, headTb = null;
function fixHead(force) {
  const host = $('#table'), tb = host.querySelector('table'); if (!tb) return;
  const head = tb.tHead, r1 = head && head.rows[0];
  if (!r1 || !r1.getBoundingClientRect().height) return;   // hidden (Cards view)
  const z = parseFloat(getComputedStyle(tb).zoom) || 1;
  const nav = $('#secnav'), box = host.getBoundingClientRect();
  const navB = nav && !nav.hidden ? nav.getBoundingClientRect().bottom : 0;
  const headH = head.getBoundingClientRect().height;
  const off = Math.round(Math.min(Math.max(0, navB - box.top), Math.max(0, box.height - headH - 40)) / z);
  if (force !== true && off === headOff && tb === headTb) return;
  headOff = off; headTb = tb;
  const r1h = Math.floor(r1.getBoundingClientRect().height / z);
  tb.style.setProperty('--r1h', r1h + 'px');
  // iPad widths put each remark on a line of its own, as wide as the box.
  tb.style.setProperty('--boxw', Math.floor(host.clientWidth / z) + 'px');
  for (const th of r1.cells) th.style.top = off + 'px';
  for (let i = 1; i < head.rows.length; i++) for (const th of head.rows[i].cells) th.style.top = (off + r1h) + 'px';
  const top = off + Math.floor(headH / z);
  tb.querySelectorAll('tr.pinned td').forEach(td => { td.style.top = top + 'px'; });
  tb.querySelectorAll('tr.pinned').forEach(tr => {
    const nr = tr.nextElementSibling;
    if (!nr || !nr.classList.contains('pinnedNote')) return;
    const h = Math.floor(tr.getBoundingClientRect().height / z);
    nr.querySelectorAll('td').forEach(td => { td.style.top = (top + h) + 'px'; });
  });
}

/* Phone Cards view: the same rows, order, group headers and Top-view folding
   as the table, one card per project. Today and the newest week show; the
   rest of the weekly record is one tap away, newest first. */
function cards(weeks, live) {
  const host = $('#pcards'); host.textContent = '';
  let section = null, nMore = 0;
  const rows = view();
  if (!rows.length) host.appendChild(el('div', 'fempty', 'No project on this tracker matches these filters.'));
  rows.forEach(p => {
    if (p.group && p.group !== section) { section = p.group; host.appendChild(el('div', 'pgrp', section)); }
    const folded = topOn() && !p.top && pkey(p) !== FOCUS;
    const c = el('div', 'pcard' + (p.pin ? ' pinned' : '') + (soldOut(p) ? ' soldout' : '')
                        + (FOCUS && pkey(p) === FOCUS ? ' focused' : ''));
    if (folded) { c.classList.add('more'); if (!tableMore) c.classList.add('hide'); nMore++; }
    c.dataset.proj = p.code || ('NOCODE-' + p.name);
    const hd = el('div', 'pch'), nm = el('div', 'pcn'); nm.appendChild(nameBtn(p));
    const rmTag = priceTag(p); if (rmTag) nm.appendChild(rmTag);
    if (p.top) nm.appendChild(el('span', 'toptag', '#' + p.rank));
    if (soldOut(p)) nm.appendChild(el('span', 'sotag', 'Sold out'));
    if (staleTag(p)) nm.appendChild(staleTag(p));
    hd.appendChild(nm); hd.appendChild(el('div', 'pcu', nf(p.units) + ' units'));
    c.appendChild(hd);
    const meta = [p.apdl ? 'APDL ' + fdate(p.apdl) : '', p.codeDisp || p.code || '', p.developer || '']
      .filter(Boolean).join(' · ');
    if (meta) c.appendChild(el('div', 'pcm', meta));

    const map = {}; p.weekly.forEach(s => map[s.d] = s.v);
    const delta = {}; let prev = null;
    DATA.weeks.forEach(d => {
      const v = map[d]; if (v === undefined) return;
      if (prev !== null) delta[d] = v - prev;
      prev = v;
    });
    const t = el('table', 'pct'), hr = el('tr'), b = el('tbody');
    ['', 'NEW', 'SOLD', '%'].forEach((h, i) => hr.appendChild(el('th', i ? '' : 'l', h)));
    const th = el('thead'); th.appendChild(hr); t.appendChild(th);
    const row = (label, cls, nw, sold, seed) => {
      const r = el('tr', cls);
      r.appendChild(el('td', 'l', label));
      r.appendChild(newTd('', nw));
      const sc = el('td', '', sold === null ? '' : nf(sold));
      if (seed) { sc.classList.add('seed'); sc.title = 'Seeded from today’s reading — this tracker has no weekly record yet.'; }
      r.appendChild(sc);
      r.appendChild(el('td', '', (sold === null || !p.units) ? '' : pf(sold / p.units)));
      b.appendChild(r); return r;
    };
    if (live) row((staleOf(p) ? 'As at ' + fdate(staleOf(p), true) : 'Today ' + fdate(DATA.todayDate, true)),
                  'live' + (staleOf(p) ? ' stale' : ''),
                  p.todayNew,
                  p.todaySold === null || p.todaySold === undefined ? null : p.todaySold);
    weeks.forEach((d, i) => {
      const v = map[d] === undefined ? null : map[d];
      if (v === null && i > 0) return;          // no record that week: nothing to show
      row(fdate(d, true), i === 0 ? 'new' : 'older hide', delta[d],
          v, p.seeded && v !== null);
    });
    t.appendChild(b); c.appendChild(t);
    const older = b.querySelectorAll('tr.older'), n = older.length;
    if (n) {
      const lab = open => (open ? 'Hide ' : 'Show ') + n + ' earlier week' + (n > 1 ? 's' : '');
      const btn = el('button', 'pcmore', lab(false));
      btn.onclick = () => {
        const open = btn.classList.toggle('open');
        older.forEach(r => r.classList.toggle('hide', !open));
        btn.textContent = lab(open);
      };
      c.appendChild(btn);
    }
    const noteText = (p.remarks || '').trim();
    if (noteText && noteText !== '-') {
      const nb = el('div', 'pcnote'); nb.appendChild(el('b', '', 'NOTE '));
      nb.appendChild(document.createTextNode(noteText)); c.appendChild(nb);
    }
    host.appendChild(c);
  });
  if (nMore) {
    const mb = el('button', 'ghost pcall', (tableMore ? 'Hide ' : 'Show ') + nMore + ' more project' + (nMore > 1 ? 's' : ''));
    mb.onclick = () => { tableMore = !tableMore; table(); };
    host.appendChild(mb);
  }
}

/* Phone view (Cards or Table) and table zoom, remembered on this device. */
/* Table is the first view (her call, 5 Nov 2026); Cards is one tap away.
   New storage key so a phone that tried Cards in the first draft starts on
   Table too. */
let pview = 'table', tzoom = 1;
try { pview = localStorage.getItem('teduh.pview2') || 'table'; tzoom = +(localStorage.getItem('teduh.tzoom') || 1) || 1; } catch (e) {}
function applyView() {
  $('#sec-table').classList.toggle('cardmode', pview === 'cards');
  $('#vseg').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === pview)));
  $('#zseg').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.z === tzoom)));
  $('#table').style.setProperty('--z', tzoom);
  try { localStorage.setItem('teduh.pview2', pview); localStorage.setItem('teduh.tzoom', tzoom); } catch (e) {}
  requestAnimationFrame(() => fixHead(true));
}
$('#vseg').onclick = e => { const v = e.target.dataset && e.target.dataset.v; if (v) { pview = v; applyView(); } };
$('#zseg').onclick = e => { const z = e.target.dataset && e.target.dataset.z; if (z) { tzoom = +z; applyView(); } };
applyView();
addEventListener('resize', () => requestAnimationFrame(() => fixHead(true)));
let headRaf = 0;
addEventListener('scroll', () => { if (!headRaf) headRaf = requestAnimationFrame(() => { headRaf = 0; fixHead(); }); }, { passive: true });

/* Every screen starts compact: Code and Developer hidden until she asks for
   them (her call, 22 Dec 2026; before that only screens up to 1100px did).
   Full table view goes further and leaves only the project name and the
   figures. Leaving it puts back whichever columns were showing before. Both
   hold while moving between trackers and start afresh on the next visit. */
let compact = true, figs = false;
function applyCols() {
  $('#cols').textContent = compact ? 'Show all columns' : 'Compact columns';
  $('#cols').hidden = figs;
  $('#figs').textContent = figs ? 'Exit full table view' : 'Full table view';
  $('#figs').setAttribute('aria-pressed', String(figs));
  $('#table').classList.toggle('compact', compact);
  $('#table').classList.toggle('figs', figs);
  requestAnimationFrame(() => fixHead(true));
}
$('#cols').onclick = () => { compact = !compact; applyCols(); };
$('#figs').onclick = () => { figs = !figs; applyCols(); };
applyCols();
$('#aboutbtn').onclick = () => {
  const open = $('#sec-table').classList.toggle('aboutopen');
  $('#aboutbtn').setAttribute('aria-expanded', String(open));
  requestAnimationFrame(() => fixHead(true));
};

/* ---------- project picker (chips on desktop, dropdown on phones) ---------- */
function insight() {
  const card = $('#inscard'), host = $('#insight');
  host.textContent = '';
  /* The unit-type section is deliberately outside the Top view: every table
     and every column always shows. Only the best-selling type is marked. */
  const blocks = (DATA.insight || []).filter(b => vis().some(p => (p.unitKeys || []).includes(b.key)));
  card.classList.toggle('hide', blocks.length === 0);
  if (!blocks.length) return;

  blocks.forEach(b => {
    const h = el('h3', '', b.label);
    const hp = vis().find(p => (p.unitKeys || []).includes(b.key));
    const htg = rkTag(hp); if (htg) h.appendChild(htg);
    host.appendChild(h);
    /* The best-selling unit type: highest share sold at the latest reading
       (today's row when there is one, else the newest week), ties on units.
       Highlighted column plus a #1 tag on its header. */
    const lastRow = (b.today && b.today.sold) || b.sold[b.sold.length - 1] || [];
    const pctOf = i => (b.types[i].total ? (lastRow[i] || 0) / b.types[i].total : 0);
    /* Only main types compete: a 2-unit variant at 100% is not the story.
       A type needs a tenth of the block's units to qualify; if none do,
       every type competes. */
    const blockU = b.types.reduce((a, t) => a + (t.total || 0), 0);
    const allIdx = b.types.map((_, i) => i);
    const main = allIdx.filter(i => (b.types[i].total || 0) >= blockU * 0.1);
    const pool = main.length ? main : allIdx;
    const big = pool.reduce((m, i) =>
      (pctOf(i) > pctOf(m) || (pctOf(i) === pctOf(m) && (lastRow[i] || 0) > (lastRow[m] || 0))) ? i : m, pool[0]);
    const keep = allIdx;                 /* never trimmed */
    const bc = i => (i === big && b.types.length > 1 ? 'best' : '');
    if (b.types.length > 1) {
      const bt = b.types[big];
      host.appendChild(el('p', 'note', 'Best-selling unit type: Type ' + bt.key + ', ' + pf(pctOf(big)) + ' sold (' +
        nf(lastRow[big] || 0) + ' of ' + nf(bt.total) + ' units)' +
        (pool.length < b.types.length ? ', among the ' + pool.length + ' main types.' : '.')));
    }
    if (b.seeded) {
      /* New rules, no Friday yet: this is today's classification standing in
         until the first weekly record lands. */
      host.appendChild(el('p', 'note', 'Classified today (' + fdate(b.weeks[b.weeks.length - 1]) +
        '). The weekly record starts on the first Friday after the rules were added.'));
    }
    const total = b.types.reduce((a, t) => a + (t.total || 0), 0);
    const tb = el('table');
    const hr = el('tr');
    hr.appendChild(el('th', 'lbl', 'UNIT TYPE'));
    keep.forEach(i => {
      const t = b.types[i];
      const th = el('th', bc(i), t.key);
      if (bc(i)) th.appendChild(el('span', 'toptag', '#1'));
      const sz = el('span', 'sz', t.size); th.appendChild(sz);
      hr.appendChild(th);
    });
    hr.appendChild(el('th', '', 'TOTAL'));
    tb.appendChild(el('thead')).appendChild(hr);

    const bd = el('tbody');
    const totRow = el('tr', 'tot');
    totRow.appendChild(el('td', 'lbl', 'TOTAL UNITS'));
    keep.forEach(i => totRow.appendChild(el('td', bc(i), nf(b.types[i].total))));
    totRow.appendChild(el('td', '', nf(total)));
    bd.appendChild(totRow);

    if (b.today) {
      /* Live rows for today, above the weekly record — same idea as the main
         table's TODAY column. New-sales deltas are against the newest week. */
      const trow = b.today.sold;
      const tsum = trow.reduce((a, v) => a + (v || 0), 0);
      const lastWk = b.sold[b.sold.length - 1] || [];
      const lsum = lastWk.reduce((a, v) => a + (v || 0), 0);
      const mkT = (label, vals, tot, cls) => {
        const tr = el('tr', 'today ' + (cls || ''));
        tr.appendChild(el('td', 'lbl', label));
        keep.forEach(i => tr.appendChild(el('td', bc(i), vals[i])));
        tr.appendChild(el('td', '', tot));
        bd.appendChild(tr);
      };
      mkT('Today · ' + fdate(b.today.date),
          trow.map((v, j) => sgn((v || 0) - (lastWk[j] || 0))), sgn(tsum - lsum), 'sep');
      mkT('Total sold', trow.map(v => nf(v)), nf(tsum));
      mkT('Total %', trow.map((v, j) => b.types[j].total ? pf((v || 0) / b.types[j].total) : '–'),
          total ? pf(tsum / total) : '–');
    }

    const order = b.weeks.slice().reverse();       // newest first
    const SHOWN = 4;                               // older weeks stay collapsed
    order.forEach((w, i) => {
      const idx = b.weeks.indexOf(w);
      const prevIdx = idx - 1;
      const row = b.sold[idx] || [];
      const prev = prevIdx >= 0 ? (b.sold[prevIdx] || []) : null;
      const sum = row.reduce((a, v) => a + (v || 0), 0);
      const psum = prev ? prev.reduce((a, v) => a + (v || 0), 0) : null;

      const latest = i === 0;
      const older = i >= SHOWN;
      const mk = (label, vals, tot, cls) => {
        const tr = el('tr', [cls || '', latest ? 'newweek' : '', older ? 'older hide' : ''].join(' ').trim());
        tr.appendChild(el('td', 'lbl', label));
        keep.forEach(i => tr.appendChild(el('td', bc(i), vals[i])));
        tr.appendChild(el('td', '', tot));
        bd.appendChild(tr);
      };
      mk(fdate(w), row.map((v, j) => prev ? sgn((v || 0) - (prev[j] || 0)) : '–'),
         prev ? sgn(sum - psum) : '–', 'sep');
      mk('Total sold', row.map(v => nf(v)), nf(sum));
      mk('Total %', row.map((v, j) => b.types[j].total ? pf((v || 0) / b.types[j].total) : '–'),
         total ? pf(sum / total) : '–');
    });
    tb.appendChild(bd);
    const wrap = el('div', 'scroll'); wrap.appendChild(tb); host.appendChild(wrap);

    const hidden = order.length - SHOWN;
    if (hidden > 0) {
      const btn = el('button', 'ghost', `Show ${hidden} earlier week${hidden > 1 ? 's' : ''}`);
      btn.style.marginTop = '10px';
      let open = false;
      btn.onclick = () => {
        open = !open;
        tb.querySelectorAll('tr.older').forEach(tr => tr.classList.toggle('hide', !open));
        btn.textContent = open ? 'Hide earlier weeks'
                               : `Show ${hidden} earlier week${hidden > 1 ? 's' : ''}`;
      };
      host.appendChild(btn);
    }
  });
}

/* The project the weekly chart and the Prices card show, or null for the whole
   tracker, which is what they open on (her call, 24 Dec 2026: the first project
   in the list is often a small one with no sales, so the chart opened empty).
   A tracker or a filter with one project in it shows that project. */
function picked() {
  const V = view();
  return pickList().find(p => pkey(p) === pickedKey) || (V.length === 1 ? V[0] : null);
}
const trackerName = () => (TRACKERS.find(t => t.key === tracker) || {}).label || '';
const allName = () => filtered() ? 'All ' + view().length + ' filtered projects' : 'All ' + vis().length + ' ' + trackerName() + ' projects';
/* A name several rows share is followed by its TEDUH code. */
const sharesName = p => vis().some(x => x !== p && x.name.trim().toLowerCase() === p.name.trim().toLowerCase());
const codeText = p => p.codeDisp || p.code || '';
const pickName = p => p.name + (codeText(p) && (vis().length > 20 || sharesName(p)) ? '  ·  ' + codeText(p) : '');
function picker() {
  const list = pickList(), cur = picked();
  if (pickedKey && !list.some(p => pkey(p) === pickedKey)) pickedKey = null;
  /* A wall of 90 chips is unreadable and full of identical truncated names,
     so big trackers get the dropdown (with codes to tell twins apart). */
  const many = list.length > 20, all = view().length > 1;
  const host = $('#picker'); host.textContent = '';
  host.classList.toggle('hide', many);
  const chip = (text, title, on, key, p) => {
    const b = el('button', 'chip', text);
    const btg = p && rkTag(p); if (btg) b.appendChild(btg);
    b.title = title;
    b.setAttribute('aria-pressed', String(on));
    b.onclick = () => { pickedKey = key; picker(); weekly(); };
    host.appendChild(b);
  };
  if (!many && all) chip(allName(), 'The whole tracker added together', !cur, null);
  if (!many) list.forEach(p => chip(trunc(p.name, 26) + (sharesName(p) && codeText(p) ? ' ' + codeText(p) : ''), p.name + ' — ' + p.developer, p === cur, pkey(p), p));
  const sel = $('#pickSel'); sel.textContent = '';
  sel.classList.toggle('force', many);
  if (all) sel.appendChild(new Option(allName(), '', !cur, !cur));
  list.forEach(p => sel.appendChild(new Option(rkText(p) + pickName(p), pkey(p), p === cur, p === cur)));
  sel.onchange = () => { pickedKey = sel.value || null; picker(); weekly(); };
}

/* ---------- weekly bars + average-pace line ---------- */
/* Net units sold week by week, for one project or a whole tracker. A project's
   week is this Friday's figure less its last one before it, which is the NEW
   figure in the table and in her Excel files, so the bars of a whole tracker
   are that column added up (selftest.py checks). A project's first Friday has
   nothing to subtract from and adds nothing. avg is the last four weeks, and
   blank until there are four. */
function weekSums(list, n) {
  const W = new Map();
  list.forEach(p => p.weekly.forEach((x, i, a) => {
    if (!W.has(x.d)) W.set(x.d, { d: x.d, v: 0, n: 0, total: 0 });
    const w = W.get(x.d); w.total += x.v;
    if (i) { w.v += x.v - a[i - 1].v; w.n++; }
  }));
  const pts = [...W.values()].sort((a, b) => a.d < b.d ? -1 : 1);
  pts.forEach((w, i) => { w.from = i ? pts[i - 1].d : ''; });
  const out = pts.filter(w => w.n);
  out.forEach((w, i) => { w.avg = i < 3 ? null : (w.v + out[i - 1].v + out[i - 2].v + out[i - 3].v) / 4; });
  return out.slice(-n);
}
/* Readings TEDUH got wrong (GLITCH in analysis.js). The tracker keeps them,
   because her Excel files have them, but says the bars are not sales. */
const glitchOf = p => (p.codes || []).map(c => AN.GLITCH[c]).find(Boolean) || null;
const inGlitch = (p, from, to) => { const g = glitchOf(p); return !!g && to >= g[0] && from <= g[1]; };
const glitchText = list => list.map(p => { const g = glitchOf(p); return p.name + ', ' + fdate(g[0], true) + ' to ' + fdate(g[1]); }).join('; ');

function pkpis(p, pts) {
  const box = $('#pkpis'); box.textContent = '';
  if (!p) return;                        // the whole tracker has its own boxes further down
  const last = pts.length ? pts[pts.length - 1] : null;
  const add = (l, v, d, hero) => {
    const c = el('div', 'kpi' + (hero ? ' hero' : ''));
    c.appendChild(el('div', 'l', l)); c.appendChild(el('div', 'v', v));
    if (d) c.appendChild(el('div', 'd', d)); box.appendChild(c);
  };
  /* The hero captions the chart's newest bar — today's partial week when
     live, the latest recorded week otherwise. */
  const live = DATA.todayDate && DATA.todayDate !== DATA.weekLatest;
  const ts = live ? p.todaySold : p.wSold;
  add(last && last.live ? 'Sold since ' + fdate(DATA.weekLatest) : 'Sold this week',
      last ? sgn(last.v) : '–',
      last ? (last.live ? 'as at today, ' + fdate(last.d) : 'week of ' + fdate(last.d)) : '', true);
  add('Total sold', nf(ts), 'of ' + nf(p.units) + ' units');
  add('Sell-through', pf(live ? p.pct : p.wPct),
      'this project alone, at ' + fdate(live ? DATA.todayDate : DATA.weekLatest));
  add('Still unsold', ts === null ? '–' : nf(p.units - ts), 'units remaining');
}

/* The weekly chart's scale: how far it reaches above and below the line, and
   pixels per unit over a height of h. Every value drawn -- bars and the 4-week
   average -- must fit, whatever its sign: TEDUH sometimes turns sold units back
   to unsold (Armani Hallson KLCC, Dec 2026: -400 in one week), and the pace
   line once ran off the bottom of the card. It never reaches less than 4 units
   up, so one sale is not drawn as a full-height bar. selftest.py runs this. */
function weekScale(vals, h) {
  const up = Math.max(4, ...vals), dn = Math.max(0, ...vals.map(v => -v));
  return { up, dn, k: h / (up + dn) };
}
const minusf = v => (v < 0 ? '−' : '') + nf(Math.abs(v));

function weekly() {
  const p = picked(), list = p ? [p] : view(), liveWk = liveDay();
  const cap = $('#pickedName');
  cap.textContent = '';
  cap.hidden = $('#pkpis').hidden = !p;      // on the whole tracker the picker already names it
  if (p) {
    const pn = el('span', 'pn', p.name);
    const ctg = rkTag(p); if (ctg) pn.appendChild(ctg);
    cap.appendChild(pn);
    cap.appendChild(el('span', 'pd', p.developer + (codeText(p) ? '  ·  ' + codeText(p) : '')));
  }
  $('#wknote').textContent = 'Net units sold each week, as in your Excel files.' + (liveWk ? ' The pale bar is since the last Friday record, and keeps growing until the next one.' : '')
    + (p ? '' : ' Sold-out projects are counted. Pick a project to see it alone.');
  const host = $('#weekly'); host.textContent = '';
  const pts = weekSums(list, 12);
  /* Today joins as a pale bar: net units since the last weekly record. */
  const L = list.filter(x => x.todayNew !== null && x.todayNew !== undefined);
  if (liveWk && L.length) pts.push({ d: DATA.todayDate, from: DATA.weekLatest, v: L.reduce((a, x) => a + x.todayNew, 0), total: list.reduce((a, x) => a + (x.todaySold || 0), 0), n: L.length, avg: null, live: true });
  const lg = $('#wklg'); lg.textContent = '';
  [['sw', 'var(--blue)', 'Net units sold that week']].concat(pts.some(d => d.live) ? [['sw', 'var(--track)', 'Since ' + fdate(DATA.weekLatest, true) + ', so far']] : [], pts.some(d => d.avg !== null) ? [['swl', 'var(--ink-2)', '4-week average']] : [])
    .forEach(([c, col, t]) => { const x = el('span'), i = el('i', c); i.style.background = col; x.appendChild(i); x.appendChild(document.createTextNode(t)); lg.appendChild(x); });
  pkpis(p, pts);
  pricePanel(p);
  const foot = $('#wkfoot'), tblBtn = document.querySelector('[data-tbl="weekly"]');
  tblBtn.hidden = !pts.length;
  if (!pts.length) {
    host.appendChild(el('p', 'note', 'Not enough weekly history yet: it needs two Fridays.'));
    $('#weekly-t').textContent = ''; foot.hidden = true; return;
  }
  const bad = list.filter(x => glitchOf(x) && pts.some(w => inGlitch(x, w.from, w.d)));
  const said = [];
  if (pts.length < (liveWk ? 13 : 12)) said.push('Weekly records here start on ' + fdate(pts[0].from) + '.');
  if (bad.length) said.push('Wrong TEDUH readings, not real sales: ' + glitchText(bad) + '. The bars are as in your Excel files.');
  foot.textContent = said.join(' '); foot.hidden = !said.length;

  const W = wide(), phone = W < 560, n = pts.length;
  const { up, dn, k } = weekScale(pts.flatMap(d => d.avg === null ? [d.v] : [d.v, d.avg]), 200);
  const base = 26 + up * k, H = base + dn * k + (dn ? 62 : 46);
  const step = W / Math.max(n, 6), bw = Math.min(46, step * 0.62), X = i => step * (i + 0.5);
  const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Net units sold by week, ' + (p ? p.name : allName()) });
  const text = (x, y, t, c, anchor) => { const e = sv('text', { x, y, 'text-anchor': anchor || 'middle', class: c }); e.textContent = t; svg.appendChild(e); };
  svg.appendChild(sv('line', { x1: 0, x2: W, y1: base, y2: base, class: 'ax' }));
  pts.forEach((d, i) => {
    if (!d.v) return;
    const h = Math.max(2, Math.abs(d.v) * k);
    svg.appendChild(sv('rect', { x: X(i) - bw / 2, y: d.v > 0 ? base - h : base, width: bw, height: h, rx: 4, fill: d.live ? 'var(--track)' : 'var(--blue)', class: 'mark' }));
  });
  /* The pace line covers finished weeks only, with a light edge so it reads over the bars. */
  const line = pts.map((d, i) => d.avg === null ? '' : X(i).toFixed(1) + ' ' + (base - d.avg * k).toFixed(1)).filter(Boolean);
  if (line.length > 1) [['var(--surface)', 5], ['var(--ink-2)', 2.2]].forEach(([c, w]) =>
    svg.appendChild(sv('path', { d: 'M' + line.join('L'), fill: 'none', stroke: c, 'stroke-width': w, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' })));
  else if (line.length) { const [x, y] = line[0].split(' '); svg.appendChild(sv('circle', { cx: x, cy: y, r: 4.5, fill: 'var(--ink-2)', stroke: 'var(--surface)', 'stroke-width': 2 })); }
  pts.forEach((d, i) => {
    /* Past the bar's end, and past the line where it runs close by. */
    const a = d.avg, near = a !== null && Math.abs(a - d.v) * k < 18;
    const y = d.v >= 0 ? base - Math.max(d.v, near ? a : 0) * k - 8 : base + Math.max(-d.v, near ? -a : 0) * k + 16;
    text(X(i), y, minusf(d.v), 'vlab edge');
    if (!phone || (n - 1 - i) % 2 === 0) text(Math.min(W - 19, Math.max(19, X(i))), H - 22, d.live ? (step < 84 ? 'So far' : 'Since ' + fdate(DATA.weekLatest, true)) : fdate(d.d, true), 'tk');
    const off = !d.live && AN.DOWN.find(q => q.to > d.from && q.from <= d.d);
    if (off) text(Math.min(W - 58, Math.max(58, X(i))), H - 5, off.text, 'tk');
  });
  pts.forEach((d, i) => {
    const hit = sv('rect', { x: step * i, y: 0, width: step, height: H, class: 'hit' });
    const rows = [{ value: minusf(d.v) + (Math.abs(d.v) === 1 ? ' unit' : ' units'), label: d.live ? 'net, so far' : 'net, that week', color: d.live ? 'var(--track)' : 'var(--blue)' }];
    if (d.avg !== null) rows.push({ value: num1(d.avg), label: '4-week average', color: 'var(--ink-2)' });
    rows.push(p ? { value: nf(d.total) + ' of ' + nf(p.units), label: 'sold to date' } : { value: nf(d.n), label: d.n === 1 ? 'project read' : 'projects read' });
    onHit(hit, e => showTip(e, rows, (p ? p.name : allName()) + ' — ' + (d.live ? 'since ' + fdate(DATA.weekLatest) : 'week to ' + fdate(d.d))));
    svg.appendChild(hit);
  });
  host.appendChild(svg);

  const h = $('#weekly-t'); h.textContent = '';
  const tb = el('table');
  const hr = el('tr');
  ['Week to', 'Net sold', '4-week average'].concat(p ? ['Total sold', '% sold'] : ['Projects read']).forEach((c, i) => hr.appendChild(el('th', i === 0 ? 'l' : '', c)));
  tb.appendChild(el('thead')).appendChild(hr);
  const bd = el('tbody');
  pts.slice().reverse().forEach(d => {
    const tr = el('tr', d.live ? 'today' : '');
    [[d.live ? 'Today · ' + fdate(d.d) : fdate(d.d), 'l'], [sgn(d.v), ''], [d.avg === null ? '–' : num1(d.avg), '']]
      .concat(p ? [[nf(d.total), ''], [p.units ? pf(d.total / p.units) : '–', '']] : [[nf(d.n), '']])
      .forEach(([v, c]) => tr.appendChild(el('td', c, v)));
    bd.appendChild(tr);
  });
  tb.appendChild(bd);
  const wrap = el('div', 'scroll'); wrap.appendChild(tb); h.appendChild(wrap);
}
const num1 = v => (v < 0 ? '−' : '') + Math.abs(v).toFixed(1);

/* ---------- project list ----------
   One row per project in place of three charts of the same projects -- Sold and
   unsold, Sell-through and Trends (her call, 24 Dec 2026, from
   drafts/visual-draft.html). The weekly bars use one scale for every row, so a
   big week looks big. It follows the filter, the sold-out switch and Top view
   like the charts do, but has its own order. */
let listBy = 'new', listAll = false;
const LIST_BY = [['new', 'Since Friday'], ['pct', 'Sold %'], ['unsold', 'Unsold'], ['excel', 'Excel order']];
const LIST_FIRST = 12;
function weekBars(p, weeks, S) {
  const at = new Map(p.weekly.map((x, i, a) => [x.d, i ? { v: x.v - a[i - 1].v, from: a[i - 1].d } : null]));
  const w = 9, H = 30, base = 1 + S.up * S.k;
  const svg = sv('svg', { viewBox: `0 0 ${weeks.length * w} ${H}`, width: weeks.length * w, height: H, class: 'wkb', role: 'img' });
  svg.appendChild(sv('line', { x1: 0, x2: weeks.length * w, y1: base, y2: base, class: 'ax' }));
  const moved = [];
  weeks.forEach((d, i) => {
    const x = at.get(d); if (!x || !x.v) return;
    moved.push({ value: sgn(x.v), label: 'week to ' + fdate(d, true) + (inGlitch(p, x.from, d) ? ', wrong TEDUH reading' : ''), color: x.v > 0 ? 'var(--blue)' : 'var(--orange)' });
    const room = x.v > 0 ? base - 1 : H - base - 1, h = Math.max(2, Math.min(room, Math.abs(x.v) * S.k));
    svg.appendChild(sv('rect', { x: i * w + 1, y: x.v > 0 ? base - h : base + .5, width: w - 2, height: h, rx: 1.5, fill: x.v > 0 ? 'var(--blue)' : 'var(--orange)' }));
  });
  svg.setAttribute('aria-label', moved.length ? moved.map(m => m.value + ' ' + m.label).join(', ') : 'No change in 12 weeks');
  const hit = sv('rect', { x: 0, y: 0, width: weeks.length * w, height: H, class: 'hit' });
  onHit(hit, e => showTip(e, moved.length ? moved.reverse() : [{ value: 'No change', label: 'in these weeks' }], p.name + (sharesName(p) ? ' ' + codeText(p) : '')));
  svg.appendChild(hit);
  return svg;
}
function projList() {
  const live = liveDay(), val = k => sortVal(k), nw = val('new'), sold = val('sold'), pct = val('pct'), left = val('unsold');
  const none = v => v === null || v === undefined, order = new Map(vis().map((p, i) => [p, i]));
  const base = act(), rows = base.filter(p => !none(pct(p)));
  const down = f => (a, b) => (none(f(a)) - none(f(b))) || (f(b) || 0) - (f(a) || 0);
  const lastWk = p => p.wNew || 0;
  const by = { new: (a, b) => (nw(b) || 0) - (nw(a) || 0) || lastWk(b) - lastWk(a) || pct(b) - pct(a), pct: down(pct), unsold: down(left), excel: () => 0 }[listBy];
  rows.sort((a, b) => by(a, b) || order.get(a) - order.get(b));
  const since = live ? 'Since ' + fdate(DATA.weekLatest, true) : 'This week';
  const bar = $('#plsort'); bar.textContent = '';
  bar.appendChild(el('span', 'plby', 'Sort by'));
  const seg = el('div', 'seg'); bar.appendChild(seg);
  LIST_BY.forEach(([k, label]) => {
    const b = el('button', '', k === 'new' ? since : label);
    b.setAttribute('aria-pressed', String(k === listBy));
    b.onclick = () => { listBy = k; projList(); };
    seg.appendChild(b);
  });
  const weeks = DATA.weeks.slice(-12);
  /* One scale for the whole list, left alone by wrong TEDUH readings: those are cut at the edge. */
  const V = rows.flatMap(p => p.weekly.map((x, i, a) => i && weeks.includes(x.d) && !inGlitch(p, a[i - 1].d, x.d) ? x.v - a[i - 1].v : 0));
  const most = Math.max(0, ...V), S = { ...weekScale(V, 28) };
  const tb = $('#plist'); tb.textContent = '';
  const hr = el('tr');
  [['l pn1', 'Project'], ['l pb1', 'Sold %'], ['pp1', ''], ['ps1', 'Sold'], ['pu1', 'Unsold'], ['pw1', 'Last ' + weeks.length + ' weeks'], ['pt1', since]].forEach(([c, t]) => hr.appendChild(el('th', c, t)));
  tb.appendChild(el('thead')).appendChild(hr);
  const bd = el('tbody');
  const short = rows.length > LIST_FIRST + 3 && !listAll;
  const shown = short ? rows.filter((p, i) => i < LIST_FIRST || pkey(p) === FOCUS) : rows;
  shown.forEach(p => {
    const tr = el('tr', (FOCUS && pkey(p) === FOCUS ? 'focused' : '') + (soldOut(p) ? ' soldout' : '') + (staleOf(p) ? ' stale' : ''));
    const nm = el('td', 'l nm pn1'); nm.appendChild(nameBtn(p));
    if (sharesName(p) && codeText(p)) nm.append(' ', el('span', 'plcode', codeText(p)));
    const rt = rkTag(p); if (rt) nm.appendChild(rt);
    if (soldOut(p)) nm.appendChild(el('span', 'sotag', 'Sold out'));
    if (staleTag(p)) nm.appendChild(staleTag(p));
    tr.appendChild(nm);
    const b = el('td', 'l pb1'), track = el('div', 'plbar'), fill = el('i');
    fill.style.width = (Math.max(0, Math.min(1, pct(p))) * 100).toFixed(1) + '%'; track.appendChild(fill); b.appendChild(track);
    tr.appendChild(b);
    tr.appendChild(el('td', 'pp1', pf(pct(p))));
    tr.appendChild(el('td', 'ps1', nf(sold(p)) + ' of ' + nf(p.units)));
    tr.appendChild(el('td', 'pu1', nf(Math.max(0, left(p)))));
    const w = el('td', 'pw1'); w.appendChild(weekBars(p, weeks, S)); tr.appendChild(w);
    const t = newTd('pt1', nw(p)); if (none(nw(p))) { t.textContent = '–'; t.title = 'First read after the last weekly record, so there is nothing to compare yet.'; }
    tr.appendChild(t);
    bd.appendChild(tr);
  });
  tb.appendChild(bd);
  const more = $('#plmore'); more.hidden = rows.length <= LIST_FIRST + 3;
  more.textContent = listAll ? 'Show the first ' + LIST_FIRST : 'Show all ' + rows.length;
  more.onclick = () => { listAll = !listAll; projList(); if (!listAll) $('#sec-list').scrollIntoView({ block: 'start' }); };
  const nHid = soOk() ? 0 : view().filter(p => soldOut(p) && pkey(p) !== FOCUS).length, nNo = base.length - rows.length;
  const top = topOn() ? view().length - base.length - nHid : 0, bad = rows.filter(p => glitchOf(p) && p.weekly.some((x, i, a) => i && weeks.includes(x.d) && inGlitch(p, a[i - 1].d, x.d)));
  $('#plistnote').textContent = 'As at ' + fdate(live ? DATA.todayDate : DATA.weekLatest) + '.'
    + (most ? ' The tallest weekly bar is ' + nf(most) + (most === 1 ? ' unit' : ' units') + '; orange means units put back to unsold.' : '')
    + (nHid ? ' ' + nHid + ' sold out ' + (nHid === 1 ? 'is' : 'are') + ' hidden; the bar at the top has the switch.' : '')
    + (nNo ? ' ' + nNo + ' with no TEDUH figures yet ' + (nNo === 1 ? 'is' : 'are') + ' not listed.' : '')
    + (top > 0 ? ' Top view: ' + top + ' more hidden.' : '')
    + (bad.length ? ' Wrong TEDUH readings, not real sales: ' + glitchText(bad) + '.' : '');
}

/* ---------- overall KPIs ---------- */
function kpis() {
  const box = $('#kpis'); box.textContent = '';
  const P = view(), W = vis(), part = filtered();
  $('#kpihead').textContent = part ? 'Filtered projects (' + P.length + ' of ' + W.length + ')' : 'Whole portfolio';
  /* Today's live figures whenever the daily run is newer than the weekly
     record; on a Friday the two are the same numbers and the weekly wording
     comes back, so nothing here can disagree with the Excel files that day. */
  const live = DATA.todayDate && DATA.todayDate !== DATA.weekLatest;
  const soldOf = p => (live ? p.todaySold : p.wSold);
  const newOf = p => (live ? p.todayNew : p.wNew);
  const sold = P.reduce((a, p) => a + (soldOf(p) || 0), 0);
  const units = P.reduce((a, p) => a + (p.units || 0), 0);
  const nw = P.reduce((a, p) => a + (newOf(p) || 0), 0);
  const moved = P.filter(p => (newOf(p) || 0) > 0).length;
  const wSold = W.reduce((a, p) => a + (soldOf(p) || 0), 0), wUnits = W.reduce((a, p) => a + (p.units || 0), 0);
  const wNew = W.reduce((a, p) => a + (newOf(p) || 0), 0), wMoved = W.filter(p => (newOf(p) || 0) > 0).length;
  const wTop = W.slice().sort((a, b) => (newOf(b) || 0) - (newOf(a) || 0))[0];
  const top = P.slice().sort((a, b) => (newOf(b) || 0) - (newOf(a) || 0))[0];
  $('#kpinote').textContent = live
    ? 'Live figures as at today, ' + fdate(DATA.todayDate) + '. New sales count from the last weekly record (' + fdate(DATA.weekLatest) + ').'
    : 'All figures below are the weekly record as at ' + fdate(DATA.weekLatest) + '.';
  const add = (l, v, d, hero, whole) => {
    const c = el('div', 'kpi' + (hero ? ' hero' : ''));
    c.appendChild(el('div', 'l', l)); c.appendChild(el('div', 'v', v));
    if (d) c.appendChild(el('div', 'd', d));
    if (part && whole) c.appendChild(el('div', 'd all', 'Whole tracker: ' + whole));
    box.appendChild(c);
  };
  add(live ? 'Sold since ' + fdate(DATA.weekLatest) : 'Sold this week', nf(nw),
      moved + ' of ' + P.length + ' projects moved', true, nf(wNew) + ', ' + wMoved + ' of ' + W.length + ' moved');
  add('Total units sold', nf(sold), 'of ' + nf(units) + ' units tracked', false, nf(wSold) + ' of ' + nf(wUnits));
  add('All ' + P.length + ' projects combined', units ? pf(sold / units) : '–',
      nf(sold) + ' of ' + nf(units) + ' units sold', false, wUnits ? pf(wSold / wUnits) : '–');
  add('Fastest mover', top && newOf(top) ? trunc(top.name, 18) : '–', top && newOf(top) ? '+' + newOf(top) + ' units' : 'no movement', false,
      wTop && newOf(wTop) ? trunc(wTop.name, 18) + ' +' + newOf(wTop) : 'no movement');
}

/* ---------- horizontal bar helper ----------
   Sold units run right in blue, units put back to unsold run left in orange
   (item 7 of drafts/visual-draft.html, her call, 24 Dec 2026). On a phone the
   name sits above its bar, so it is read whole. */
function hbars(host, rows, opts) {
  host.textContent = '';
  if (!rows.length) { host.appendChild(el('p', 'note', opts.empty || 'Nothing to show.')); return; }
  const W = wide(), narrow = W < 560, LW = narrow ? 0 : Math.min(300, W * .4), BH = 16, RH = narrow ? 44 : 30, TOP = narrow ? 21 : 7;
  const up = Math.max(0, ...rows.map(r => r.n)), dn = Math.max(0, ...rows.map(r => -r.n)), H = rows.length * RH + 6;
  const gapL = dn ? 38 : 0, k = Math.max(80, W - LW - gapL - 48) / Math.max(1, up + dn), Z = LW + gapL + dn * k;
  if (dn) {
    const lg = el('div', 'lg');
    [['var(--blue)', opts.up], ['var(--orange)', opts.down]].forEach(([col, t]) => { const s = el('span'), i = el('i', 'sw'); i.style.background = col; s.appendChild(i); s.appendChild(document.createTextNode(t)); lg.appendChild(s); });
    host.appendChild(lg);
  }
  const svg = sv('svg', { width: '100%', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opts.title });
  if (!narrow) svg.appendChild(sv('line', { x1: Z, x2: Z, y1: 0, y2: H, class: 'ax' }));
  rows.forEach((r, i) => {
    const y = i * RH + TOP, foc = FOCUS && r.key === FOCUS, w = Math.max(2, Math.abs(r.n) * k), left = r.n < 0;
    const rk = rkText(r.key ? byKey(r.key) : null), code = r.code ? '  ' + r.code : '', room = (narrow ? Math.floor(W / 7) : Math.floor(LW / 7)) - rk.length - code.length;
    const lab = sv('text', narrow ? { x: 0, y: y - 6, class: 'clab' + (foc ? ' flab' : '') } : { x: LW - 10, y: y + BH / 2 + 4, 'text-anchor': 'end', class: 'clab' + (foc ? ' flab' : '') });
    lab.textContent = rk + trunc(r.label, Math.max(8, room)) + code; svg.appendChild(lab);
    svg.appendChild(sv('rect', { x: left ? Z - w - 1 : Z + 1, y, width: w, height: BH, rx: 3, fill: left ? 'var(--orange)' : 'var(--blue)', class: 'mark' + (foc ? ' fbar' : '') }));
    const v = sv('text', { x: left ? Z - w - 8 : Z + w + 8, y: y + BH / 2 + 4, 'text-anchor': left ? 'end' : 'start', class: 'vlab' });
    v.textContent = r.value; svg.appendChild(v);
    const hit = sv('rect', { x: 0, y: i * RH, width: W, height: RH, class: 'hit' });
    onHit(hit, e => showTip(e, r.tip, r.label + (r.code ? ' · ' + r.code : '')));
    svg.appendChild(hit);
  });
  host.appendChild(svg);
}

function movers() {
  const isLive = DATA.todayDate && DATA.todayDate !== DATA.weekLatest;
  $('#mvnote').textContent = isLive
    ? 'Today (' + fdate(DATA.todayDate) + ') against the last weekly record (' + fdate(DATA.weekLatest) +
      '). The bars and the table use the same window.'
    : 'Today is the latest weekly record, so there is nothing newer to compare against.';
  const rows = isLive ? act().filter(p => p.todayNew).sort((a, b) => b.todayNew - a.todayNew) : [];
  const net = p => (p.todayNew > 0 ? '+' : '') + minusf(p.todayNew), since = 'since ' + fdate(DATA.weekLatest, true);
  hbars($('#movers'), rows.map(p => ({
    key: pkey(p), label: p.name, code: sharesName(p) ? codeText(p) : '', n: p.todayNew, value: net(p),
    tip: [{ value: net(p) + (Math.abs(p.todayNew) === 1 ? ' unit' : ' units'), label: 'since ' + fdate(DATA.weekLatest), color: p.todayNew < 0 ? 'var(--orange)' : 'var(--blue)' },
          { value: nf(p.todaySold) + ' / ' + nf(p.units), label: 'sold today (' + pf(p.todaySold / p.units) + ')' }],
  })), { title: 'Movement ' + since + ', by project', up: 'Sold ' + since, down: 'Put back to unsold', empty: isLive ? 'Nothing has moved since the last weekly record.' : 'No live data to show today.' });

  const h = $('#movers-t'); h.textContent = '';
  const tb = el('table'); const hr = el('tr');
  ['Project', 'Code', 'New', 'Total sold', 'Units', '%'].forEach((c, i) => hr.appendChild(el('th', i < 2 ? 'l' : '', c)));
  tb.appendChild(el('thead')).appendChild(hr);
  const bd = el('tbody');
  /* Same window as the bars above: today against the last weekly record,
     not day-on-day — the two disagreeing was read as a data error. */
  const nw = p => (isLive ? p.todayNew : null);
  act().slice().sort((a, b) => (nw(b) || 0) - (nw(a) || 0)).forEach(p => {
    const tr = el('tr');
    [[p.name, 'l nm'], [p.codeDisp || p.code || '–', 'l'],
     [nw(p) === null || nw(p) === undefined ? '–' : sgn(nw(p)), ''],
     [nf(p.sold), ''], [nf(p.units), ''], [pf(p.pct), '']].forEach(([v, c]) => tr.appendChild(el('td', c, v)));
    const mtg = rkTag(p); if (mtg) tr.querySelector('td.nm').appendChild(mtg);
    bd.appendChild(tr);
  });
  tb.appendChild(bd);
  const wrap = el('div', 'scroll'); wrap.appendChild(tb); h.appendChild(wrap);
}

/* ---------- suggest a project ---------- */
const SUGGEST_URL = '__SUGGEST_URL__';
if (SUGGEST_URL) {
  $('#suggest').hidden = false;
  const msg = $('#sg-msg');
  let picked = null;

  const say = (text, cls) => { msg.hidden = !text; msg.textContent = text || ''; msg.className = 'note' + (cls ? ' ' + cls : ''); };

  // Every tracker in the data, area sheets first, then the developer watches.
  const sgTrackers = [];
  DATA.projects.forEach(p => {
    if (!sgTrackers.some(t => t.key === p.tracker)) {
      sgTrackers.push({ key: p.tracker, label: p.trackerLabel, kind: p.trackerKind || 'area' });
    }
  });
  sgTrackers.sort((a, b) => (a.kind === b.kind ? a.label.localeCompare(b.label) : (a.kind === 'area' ? -1 : 1)));
  const tlist = $('#sg-tlist');
  sgTrackers.forEach(t => {
    const o = document.createElement('option');
    o.value = t.label;
    o.label = t.kind === 'area' ? 'area tracker' : 'developer tracker';
    tlist.appendChild(o);
  });
  const trackerKey = () => {
    const v = $('#sg-tracker').value.trim().toLowerCase();
    const hit = sgTrackers.find(t => t.label.toLowerCase() === v || t.key.toLowerCase() === v);
    return hit ? hit.key : null;
  };

  // A tracker's rows with no code yet (not-yet-launched placeholders). When it
  // has any, she must say whether the find IS one of them -- filling that row
  // instead of appending a duplicate -- or a genuinely new project.
  const fillSel = $('#sg-fill');
  const refreshFill = () => {
    const tk = trackerKey();
    const open = tk ? DATA.projects.filter(p => p.tracker === tk && !p.code) : [];
    fillSel.textContent = '';
    $('#sg-fillrow').hidden = !open.length;
    if (!open.length) return;
    const opt = (v, t) => { const o = document.createElement('option'); o.value = v; o.textContent = t; fillSel.appendChild(o); };
    opt('', 'Is it one of this tracker’s rows without a code? Choose…');
    open.forEach(p => opt(p.name, 'Yes, fill in row ' + p.no + ': ' + p.name));
    opt('__new__', 'No, add it as a new row');
  };
  $('#sg-tracker').addEventListener('input', refreshFill);
  $('#sg-tracker').addEventListener('change', refreshFill);

  async function sgSearch() {
    const q = $('#sg-q').value.trim();
    picked = null; $('#sg-form').hidden = true;
    const host = $('#sg-results'); host.textContent = '';
    if (q.length < 3) { say('Type at least 3 characters of the project name, or the full TEDUH code.', 'err'); return; }
    say('Searching TEDUH…');
    try {
      const r = await fetch(SUGGEST_URL + '/api/search?q=' + encodeURIComponent(q));
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || r.status);
      if (!d.results.length) { say('No TEDUH project matches that. TEDUH search matches the official project name (which can differ from the marketing name) — try a shorter part of the name, or the TEDUH code.', 'err'); return; }
      say(d.total > d.results.length ? `Showing the first ${d.results.length} of ${nf(d.total)} matches — add more of the name to narrow it down.` : 'Pick the right project:');
      d.results.forEach(res => {
        const lab = el('label', 'sgopt');
        const rb = document.createElement('input');
        rb.type = 'radio'; rb.name = 'sg-pick';
        rb.onchange = () => {
          picked = res;
          document.querySelectorAll('.sgopt').forEach(x => x.classList.remove('on'));
          lab.classList.add('on');
          $('#sg-form').hidden = false;
          say('');
        };
        lab.appendChild(rb);
        lab.appendChild(el('span', '', res.name));
        lab.appendChild(el('span', 'm', res.code
          + (res.developer ? ' · ' + res.developer : '')
          + (res.location ? ' · ' + res.location : '')
          + (res.licensed ? ' · licensed ' + fdate(res.licensed) : '')));
        host.appendChild(lab);
      });
    } catch (e) { say('Search failed (' + e.message + '). Try again in a minute.', 'err'); }
  }
  $('#sg-find').onclick = sgSearch;
  $('#sg-q').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); sgSearch(); } });

  $('#sg-send').onclick = async () => {
    if (!picked) { say('Pick a project from the search results first.', 'err'); return; }
    const tk = trackerKey();
    if (!tk) { say('Pick a tracker from the list — start typing and choose one of the suggestions.', 'err'); return; }
    const fill = $('#sg-fillrow').hidden ? '__new__' : fillSel.value;
    if (!fill) { say('Say whether this is one of the tracker’s rows without a code, or a new row.', 'err'); return; }
    const btn = $('#sg-send');
    btn.disabled = true; say('Sending…');
    try {
      const r = await fetch(SUGGEST_URL + '/api/suggest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: picked.code,
          tracker: tk,
          remarks: $('#sg-remarks').value.trim(),
          fill: fill === '__new__' ? '' : fill,
        }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
      say('✓ ' + d.message, 'ok');
      $('#sg-form').hidden = true; $('#sg-results').textContent = ''; $('#sg-q').value = ''; $('#sg-tracker').value = ''; refreshFill(); picked = null;
    } catch (e) { say(e.message, 'err'); }
    btn.disabled = false;
  };
}

/* Table text weight (redesign): Helvetica Neue Medium where the device has it
   (Apple; Roboto Medium on Android), else a slight thickening of the strokes,
   since Windows Arial has no medium weight. */
(() => {
  const root = document.documentElement, fall = () => root.classList.add('t-stroke');
  if (!window.FontFace || !document.fonts) { fall(); return; }
  new FontFace('TableSans', 'local("HelveticaNeue-Medium"), local("Helvetica Neue Medium"), local("Roboto-Medium"), local("Roboto Medium")')
    .load().then(f => { document.fonts.add(f); root.classList.add('t-medium'); }, fall);
})();
if (matchMedia('(max-width:640px)').matches) $('#q').placeholder = 'Search project, code or developer';
$('#theme').onclick = e => {
  const dark = document.documentElement.dataset.theme === 'dark';
  document.documentElement.dataset.theme = dark ? 'light' : 'dark';
  e.target.textContent = dark ? 'Dark' : 'Light';
};
document.querySelectorAll('[data-tbl]').forEach(b => {
  b.onclick = () => {
    const t = $('#' + b.dataset.tbl + '-t');
    const open = t.style.display !== 'none';
    t.style.display = open ? 'none' : 'block';
    b.textContent = open ? 'Show as table' : 'Hide table';
  };
});

/* Download links come from the build, not from hand-written markup, so the
   list can never drift from what the workflow actually produced. */
(function downloadList() {
  const host = $('#dl'); if (!host) return;
  const items = DATA.downloads || [];
  host.textContent = '';
  /* Folded behind "See more" (her call, 17 Nov 2026); tap again to fold away. */
  const more = $('#dlmore');
  if (more) more.onclick = () => {
    const open = host.hidden;
    host.hidden = !open;
    more.textContent = open ? 'See less' : 'See more';
    more.setAttribute('aria-expanded', String(open));
  };
  if (!items.length) { host.appendChild(el('div', 'note', 'No files built yet.')); return; }
  items.forEach(d => {
    const a = el('a', 'ghost');
    a.href = d.href; a.setAttribute('download', '');
    a.appendChild(el('span', '', d.label));
    if (d.size) { const s = el('span', 'dlsz', d.size); a.appendChild(s); }
    host.appendChild(a);
  });
})();

$('#asat').textContent = fdate(DATA.latestDate);
(() => {
  const f = $('#foot'); f.textContent = 'Generated ';
  f.appendChild(el('b', '', DATA.generated));
  f.appendChild(document.createTextNode(' · Source: TEDUH portal, Jabatan Perumahan Negara (teduh.kpkt.gov.my)'));
})();
/* Live clock, always in Malaysia time whatever the device's own zone. */
(() => {
  const c = $('#clock'); if (!c) return;
  let fmt;
  try {
    fmt = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kuala_Lumpur', weekday: 'short',
      day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', second: '2-digit', hour12: true });
  } catch (e) { return; }
  const tick = () => { c.textContent = 'Now ' + fmt.format(new Date()).replace(/\b(am|pm)\b/, m => m.toUpperCase()) + ' MYT'; };
  tick(); setInterval(tick, 1000);
})();
/* Sticky shortcuts to each section, with the sold-out toggle on the right.
   The pages run 8,000px tall on the big developer trackers; nobody scrolls that. */
/* ---------- Pre-launch: tracker rows with no TEDUH code ---------- */
const PL = DATA.prelaunch || { stages: [], rows: [], newInArea: [] };
let plFilter = 'all';
let plNewAll = false;  // all the purple Check banners, or only the first few
let plFocus = '';     // a row a "Seen:" link asked for, outlined and scrolled to once
const plSeen = key => PL.rows.filter(r => r.trackers.includes(key) && r.latest);
/* What is new (her ask, 2 Dec 2026): a card whose first find or page came in
   the last two days, and on an older card each figure, fact, page and source
   added in that time. Calendar days on her own clock, so something first seen
   on 1 Dec is marked on 1 and 2 Dec and not after. */
const PL_NEW_DAYS = 2;
const plToday = (() => { const d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); })();
const plIsNew = s => !!s && Date.parse(plToday) - Date.parse(s.slice(0, 10)) < PL_NEW_DAYS * 864e5;
const plCardNew = r => plIsNew(r.first);
function plNewBits(r) {
  if (plCardNew(r)) return null;      // the whole card is new: no need to pick out parts
  const since = r.since || {}, fs = r.factSince || {}, firstSeen = {};
  r.finds.forEach(f => { if (f.url && (!firstSeen[f.url] || f.seen < firstSeen[f.url])) firstSeen[f.url] = f.seen; });
  const b = {
    fields: new Set(Object.keys(since).filter(k => plIsNew(since[k]))),
    facts: new Set(Object.keys(fs).filter(x => plIsNew(fs[x]))),
    pages: new Set(r.pages.filter(p => plIsNew(p.seen)).map(p => p.url)),
    srcs: new Set(Object.keys(firstSeen).filter(u => plIsNew(firstSeen[u])))
  };
  b.any = b.fields.size + b.facts.size + b.pages.size + b.srcs.size > 0;
  return b;
}
const plUpdated = r => { const b = plNewBits(r); return !!(b && b.any); };
function stagePill(stage) {
  const i = PL.stages.indexOf(stage);
  return el('span', 'stg' + (i >= 0 ? ' s' + i : ''), stage);
}
/* One line for a find: stage, event date, who, permit. Only what was recorded --
   a blank field is left out rather than shown as a guess. */
function plSummary(r) {
  const f = r.latest; if (!f) return '';
  const bits = [];
  if (f.stage) bits.push(f.stage + (f.event ? ', ' + fdate(f.event) : ''));
  else if (f.event) bits.push(fdate(f.event));
  if (f.by) bits.push(f.by.toLowerCase() + ' page');
  if (f.permit) bits.push('permit ' + f.permit);
  if (f.source) bits.push('seen in ' + f.source + (f.seen ? ' on ' + fdate(f.seen, true) : ''));
  return bits.join(' · ') + '.';
}
/* Her answer to a pre-launch find, the same way as the developer watch's
   "Resolve…": a link to GitHub's new-file page with
   data/prelaunch_resolved/<find id> = accept | dismiss filled in. Committing
   it is the answer; scripts/apply_prelaunch_resolutions.py applies it at the
   next refresh, and only then does anything change. */
function plResolve(f, choices) {
  const box = el('span', 'wnres');
  const more = el('button', 'wnlink', 'Resolve…');
  const opts = el('span', 'wnopts'); opts.hidden = true;
  choices.forEach(([text, answer]) => {
    const a = el('a', 'wnlink', text);
    a.href = 'https://github.com/' + DATA.repo + '/new/main/data/prelaunch_resolved?filename='
      + encodeURIComponent(f.id) + '&value=' + answer;
    a.target = '_blank'; a.rel = 'noopener';
    a.onclick = e => e.stopPropagation();
    opts.appendChild(a);
  });
  opts.appendChild(el('span', 'wnhint', 'Opens GitHub — tap Commit there to confirm. ' +
    (choices.some(c => c[1] === 'accept') ? 'To use another name, change the text to “accept Proper Name”.' : '')));
  more.onclick = e => { e.stopPropagation(); opts.hidden = !opts.hidden; more.textContent = opts.hidden ? 'Resolve…' : 'Cancel'; };
  box.appendChild(more); box.appendChild(opts);
  return box;
}
/* A new-in-area note reads "Name (Developer) -- details; more; more".
   Split it into the bold name, the developer and the facts behind "See more".
   A note without " -- " keeps its first phrase (up to a comma) as the name. */
function plHead(note) {
  const facts = (note || '').split(';').map(x => x.trim()).filter(Boolean);
  let first = facts.shift() || '', rest = '';
  const cut = first.indexOf(' -- ');
  if (cut >= 0) { rest = first.slice(cut + 4).trim(); first = first.slice(0, cut).trim(); }
  let name = first, dev = '';
  /* The last bracket is the developer when the name ends in one of its own,
     as Accept reads it: "Senawang (Lagenda site) (Lagenda)" (29 Dec 2026). */
  const m = first.match(/^(.*\))\s*\(([^()]*)\)()$/) || first.match(/^(.*?)\s*\(([^()]*)\)\s*(.*)$/);
  if (m && m[1]) { name = m[1]; dev = m[2]; if (m[3]) rest = [m[3].replace(/^[,\s]+/, ''), rest].filter(Boolean).join(', '); }
  if (cut < 0 && name.length > 60 && name.includes(',')) {
    const c = name.indexOf(',');
    rest = [name.slice(c + 1).trim(), rest].filter(Boolean).join(', ');
    name = name.slice(0, c).trim();
  }
  if (rest) facts.unshift(rest);
  return { name, dev, facts };
}
const plArea = f => f.tracker ? ((TRACKERS.find(t => t.key === f.tracker) || {}).label || f.tracker) : 'your areas';
function plLink(url, text) {
  const a = el('a', '', text);
  if (/^https?:\/\//.test(url)) { a.href = url; a.target = '_blank'; a.rel = 'noopener'; }
  return a;
}
function prelaunchView() {
  const ru = $('#plruns'); ru.textContent = '';
  if ((PL.runs || []).length) {
    ru.appendChild(el('b', '', 'Updated on its own schedule, not with the TEDUH figures'));
    PL.runs.forEach(x => {
      const d = x.last ? fdate(x.last.slice(0, 10)) + (x.last.length > 10 ? ', ' + x.last.slice(11, 16) : '') : 'not run yet';
      const line = el('span', 'plrun');
      line.appendChild(document.createTextNode(x.label + ': '));
      line.appendChild(el('b', '', d));
      ru.appendChild(line);
    });
  }
  const nw = $('#plnew'); nw.textContent = '';
  const open = PL.newInArea.filter(f => f.status !== 'accepted');
  /* Only the first PLNEW_SHOW checks show; the rest sit behind one toggle
     (her call, 5 Nov 2026: fifteen purple banners pushed the cards off
     screen). A banner opened from a link stays visible either way. */
  const PLNEW_SHOW = 3;
  open.forEach((f, i) => {
    const area = plArea(f);
    const focused = plFocus === 'find:' + f.id;
    const row = el('div', 'wnrow check' + (focused ? ' plfocus' : '') + (i >= PLNEW_SHOW && !focused ? ' plextra' : ''));
    row.appendChild(el('b', '', 'Check: '));
    /* One short line -- the project and developer in bold -- and the rest
       behind "See more" (her call, 3 Nov 2026: the whole note was too long). */
    /* f.named is Accept's own name rule (build_dashboard.py, from
       apply_prelaunch_resolutions.name_from_note). When it finds no name the
       banner says so, and Accept asks for one, rather than showing a
       sentence as the project. */
    const h = f.named === false
      ? { name: '', dev: '', facts: (f.note || '').split(';').map(x => x.trim()).filter(Boolean) }
      : plHead(f.note);
    row.appendChild(document.createTextNode('new in ' + area + ' — '));
    if (h.name) row.appendChild(el('b', 'plnm', h.name));
    else row.appendChild(el('span', 'plnoname', 'no project name in the source yet'));
    if (h.dev) { row.appendChild(document.createTextNode(' (')); row.appendChild(el('b', 'plnm', h.dev)); row.appendChild(document.createTextNode(')')); }
    const more = el('div', 'plnewmore'); more.hidden = true;
    if (h.facts.length) {
      const ul = el('ul', 'plfacts');
      h.facts.forEach(x => ul.appendChild(el('li', '', x)));
      more.appendChild(ul);
    }
    const when = [f.stage, f.event ? fdate(f.event) : ''].filter(Boolean).join(', ');
    if (when || f.url) {
      const ln = el('div', 'plnewsrc');
      if (when) ln.appendChild(document.createTextNode(when + (f.url ? ' · ' : '')));
      if (f.url) ln.appendChild(plLink(f.url, f.source || 'source'));
      more.appendChild(ln);
    }
    const res = plResolve(f, [['Add to the ' + area + ' tracker' + (h.name ? '' : ' (type its name after “accept”)'), 'accept'],
                              ['Not new / not relevant — dismiss', 'dismiss']]);
    if (more.childNodes.length) {
      const btn = el('button', 'wnlink', 'See more');
      btn.onclick = e => { e.stopPropagation(); more.hidden = !more.hidden; btn.textContent = more.hidden ? 'See more' : 'See less'; };
      res.insertBefore(btn, res.firstChild);
    }
    row.appendChild(res);
    row.appendChild(more);
    nw.appendChild(row);
  });
  const nExtra = nw.querySelectorAll('.plextra').length;
  nw.classList.toggle('plall', plNewAll);
  if (nExtra) {
    const tog = el('button', 'plnewtog', plNewAll ? 'Show fewer' : 'Show ' + nExtra + ' more to check');
    tog.onclick = () => { plNewAll = !plNewAll; nw.classList.toggle('plall', plNewAll);
      tog.textContent = plNewAll ? 'Show fewer' : 'Show ' + nExtra + ' more to check'; };
    nw.appendChild(tog);
  }
  nw.hidden = !open.length;

  const lad = $('#plladder'); lad.textContent = '';
  PL.stages.forEach((st, i) => { if (i) lad.appendChild(document.createTextNode('›')); lad.appendChild(stagePill(st)); });

  const act = r => r.finds.length || r.pages.length;
  const counts = { all: PL.rows.length, act: PL.rows.filter(act).length };
  counts.quiet = counts.all - counts.act;
  const ch = $('#plchips'); ch.textContent = '';
  [['all', 'All ' + counts.all], ['act', 'Something seen ' + counts.act], ['quiet', 'Nothing yet ' + counts.quiet]]
    .forEach(([k, label]) => {
      const b = el('button', 'chip', label);
      b.setAttribute('aria-pressed', String(plFilter === k));
      b.onclick = () => { plFilter = k; prelaunchView(); };
      ch.appendChild(b);
    });

  /* One card per project, grouped under its furthest stage, closest to launch
     first -- read like slides rather than scanned like a spreadsheet. Rows
     nothing has turned up for are just names at the bottom. */
  const shown = PL.rows.filter(r => plFilter === 'all' || (plFilter === 'act') === !!act(r));
  const host = $('#pltabwrap'); host.textContent = '';
  const groups = [...PL.stages].reverse().map(st => [st, shown.filter(r => act(r) && r.latest && r.latest.stage === st)]);
  groups.push(['Seen, stage not stated', shown.filter(r => act(r) && !(r.latest && PL.stages.includes(r.latest.stage)))]);
  groups.forEach(([st, rows]) => {
    if (!rows.length) return;
    const h = el('div', 'plsech');
    if (PL.stages.includes(st)) h.appendChild(stagePill(st)); else h.appendChild(el('span', '', st));
    const nNew = rows.filter(r => plCardNew(r) || plUpdated(r)).length;
    h.appendChild(el('span', 'plcount', rows.length + (rows.length === 1 ? ' project' : ' projects')
      + (nNew ? ' · ' + nNew + ' new or updated' : '')));
    host.appendChild(h);
    const grid = el('div', 'plgrid');
    rows.forEach(r => grid.appendChild(plCard(r, false)));
    host.appendChild(grid);
  });
  const quiet = shown.filter(r => !act(r));
  if (quiet.length) {
    const h = el('div', 'plsech');
    h.appendChild(el('span', '', 'Nothing seen yet'));
    h.appendChild(el('span', 'plcount', quiet.length + ' projects'));
    host.appendChild(h);
    const box = el('div', 'plquiet');
    quiet.forEach(r => {
      const q = el('span', 'plq' + (r.name === plFocus ? ' plfocus' : ''), r.name);
      q.appendChild(el('small', '', r.trackerLabels.join(' · ') + (r.units ? ' · ' + nf(r.units) + ' units' : '')));
      box.appendChild(q);
    });
    host.appendChild(box);
  }
  // A "Seen:" link or a search pick asked for this card or Check line.
  const focus = $('#sec-prelaunch').querySelector('.plfocus');
  if (focus) {
    plFocus = '';
    requestAnimationFrame(() => focus.scrollIntoView({ block: 'center' }));
    if (focus._pl) plOpen(focus._pl);
  }
}
/* A project card. In the grid it is a short summary -- name, tracker, date,
   price, the first facts -- and a tap opens the full card in a pop-up: every
   number, every fact, her note, the pages and each source with its ticks.
   Only what was recorded is shown; a blank field is left out. */
function plCard(r, full) {
  const f = r.latest || {};
  const isNew = plCardNew(r), nb = plNewBits(r), upd = !!(nb && nb.any);
  const nv = (kind, k) => nb && nb[kind].has(k) ? ' plnewv' : '';
  const c = el('article', 'plcard' + (full ? ' plfull' : ' pltap') + (!full && r.name === plFocus ? ' plfocus' : '')
    + (isNew ? ' plisnew' : upd ? ' plisupd' : ''));
  /* The building picture: linked from the developer's site or the news story,
     loaded only when the card scrolls into view. A picture the source has
     since removed simply leaves the card without one. */
  if (r.image) {
    const im = el('img', 'plimg');
    im.loading = 'lazy'; im.decoding = 'async'; im.alt = ''; im.referrerPolicy = 'no-referrer';
    im.onerror = () => { im.remove(); const cr = c.querySelector('.plpic'); if (cr) cr.remove(); };
    if (/(^|[^a-z])logo([^a-z]|$)/i.test(decodeURIComponent(r.image.src))) im.classList.add('pllogo');   // her Sapphire Springs pick
    im.src = r.image.src;
    c.appendChild(im);
  }
  const hd = el('div', 'plhead');
  const h3 = el('h3', '', r.name);
  if (isNew || upd) {
    const tag = el('span', 'plnewtag', isNew ? 'New' : 'New info');
    tag.title = isNew ? 'First seen ' + fdate(r.first) : 'Something was added in the last ' + PL_NEW_DAYS + ' days — marked in orange';
    h3.appendChild(tag);
  }
  hd.appendChild(h3);
  hd.appendChild(el('span', 'pltrk', r.trackerLabels.join(' · ')));
  c.appendChild(hd);
  if (r.units) c.appendChild(el('div', 'plunits', nf(r.units) + ' units · your total'));
  // The grid card leaves the stage to its group heading, unless it just moved.
  if (f.stage && (full || nv('fields', 'stage'))) { const p = stagePill(f.stage); p.className += nv('fields', 'stage'); c.appendChild(p); }
  if (f.event) c.appendChild(el('div', 'plwhen' + nv('fields', 'event'), fdate(f.event)));
  const stats = [['Price from', f.price, 'price'], ['Ads', f.ads, 'ads'], ['Ad since', f.adSince ? fdate(f.adSince) : '', 'adSince'],
                 ['Permit', f.permit, 'permit'], ['By', f.by, 'by']].filter(([, v]) => v);
  /* The grid card has room for three figures and two facts: what is new goes first. */
  const newFirst = (list, test) => list.filter(test).concat(list.filter(x => !test(x)));
  const shownStats = full ? stats : newFirst(stats.filter(([, v]) => !/^not (shown|stated)/i.test(v)),
                                              ([, , k]) => nv('fields', k)).slice(0, 3);
  if (shownStats.length) {
    const g = el('div', 'plstats');
    shownStats.forEach(([k, v, key]) => { const s = el('div', 'plstat' + nv('fields', key)); s.appendChild(el('span', '', k)); s.appendChild(el('b', '', v)); g.appendChild(s); });
    c.appendChild(g);
  }
  const facts = (f.note || '').split(';').map(x => x.trim()).filter(Boolean);
  const shownFacts = full ? facts : newFirst(facts, x => nv('facts', x)).slice(0, 2);
  if (shownFacts.length) {
    const ul = el('ul', 'plfacts');
    shownFacts.forEach(x => ul.appendChild(el('li', nv('facts', x).trim(), x)));
    c.appendChild(ul);
  }
  const srcN = new Set(r.finds.map(x => x.url).filter(Boolean)).size;
  if (!full) {
    const more = [];
    if (facts.length > 2) more.push((facts.length - 2) + ' more fact' + (facts.length > 3 ? 's' : ''));
    if (srcN) more.push(srcN + ' source' + (srcN > 1 ? 's' : ''));
    if (r.pages.length) more.push(r.pages.length + ' page' + (r.pages.length > 1 ? 's' : ''));
    c.appendChild(el('div', 'plmore', (more.length ? more.join(' · ') + ' · ' : '') + 'Tap for details ›'));
    c._pl = r;
    c.tabIndex = 0;
    c.setAttribute('role', 'button');
    c.onclick = () => plOpen(r);
    c.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); plOpen(r); } };
    return c;
  }
  if (r.image) {
    const cr = el('div', 'plpic');
    cr.appendChild(document.createTextNode('Picture: '));
    cr.appendChild(plLink(r.image.page, r.image.source || 'source'));
    cr.appendChild(document.createTextNode(' · '));
    const rm = el('a', '', 'Wrong picture? Remove ›');
    rm.href = 'https://github.com/' + DATA.repo + '/new/main/data/prelaunch_images_removed?filename='
      + encodeURIComponent(r.image.id) + '&value=remove';
    rm.target = '_blank'; rm.rel = 'noopener';
    cr.appendChild(rm);
    c.appendChild(cr);
  }
  if (r.note) {
    const yn = el('div', 'plnote');
    yn.appendChild(el('b', '', 'Your note: '));
    yn.appendChild(document.createTextNode(r.note));
    c.appendChild(yn);
  }
  if (r.pages.length) {
    const pg = el('div', 'plpages');
    r.pages.forEach(p => { const a = plLink(p.url, (p.kind ? p.kind + ': ' : '') + (p.label || p.url));
      a.className = nv('pages', p.url).trim(); pg.appendChild(a); });
    c.appendChild(pg);
  }
  /* Where each find came from -- the exact ad, post or article -- with the
     watch's level and ticks as evidence for her to judge. Folded, so the card
     stays short; a tap opens it. */
  const srcs = [];
  r.finds.forEach(x => { if (x.url && !srcs.some(s => s.url === x.url)) srcs.push(x); });
  if (srcs.length) {
    const d = el('details', 'plsrc');
    d.open = true;
    d.appendChild(el('summary', '', 'Sources (' + srcs.length + ')'));
    srcs.forEach(x => {
      const when = ((x.note || '').match(/dated (\d{4}-\d\d-\d\d)/) || [])[1] || x.seen;
      const sa = plLink(x.url, (x.source || 'link') + (when ? ' (' + fdate(when, true) + ')' : ''));
      sa.className = nv('srcs', x.url).trim();
      d.appendChild(sa);
      const tk = ((x.note || '').match(/Ticks: ([^;]*)/) || [])[1];
      if (tk || x.confidence) {
        d.appendChild(el('span', 'plev', (x.confidence || '') + (tk ? ' · ' + tk.replace(/(\S+(?: resale)?) (yes|no|\?)/g,
          (m, k, v) => (v === 'yes' ? '✓' : v === 'no' ? '✗' : '?') + k).replace(/not resale/, 'not-resale') : '')));
      }
      // A source that turns out to be another project (the Shang Villa /
      // Villaria lesson) can be dismissed on its own; the card keeps the rest.
      const no = el('a', 'pldis', 'Wrong project? Dismiss this source ›');
      no.href = 'https://github.com/' + DATA.repo + '/new/main/data/prelaunch_resolved?filename='
        + encodeURIComponent(x.id) + '&value=dismiss';
      no.target = '_blank'; no.rel = 'noopener';
      d.appendChild(no);
    });
    c.appendChild(d);
  }
  return c;
}
/* The pop-up: the full card over a dimmed page. Closes with ×, Esc, or a tap
   outside the card. */
function plOpen(r) {
  let dlg = $('#pldlg');
  if (!dlg) {
    dlg = el('dialog'); dlg.id = 'pldlg';
    dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
    document.body.appendChild(dlg);
  }
  dlg.textContent = '';
  const x = el('button', 'plx', '×');
  x.setAttribute('aria-label', 'Close');
  x.onclick = () => dlg.close();
  dlg.appendChild(x);
  dlg.appendChild(plCard(r, true));
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}

function secnav() {
  const host = $('#secnav'); if (!host) return;
  host.textContent = ''; shownHash = location.hash; host.classList.toggle('mk', tracker === 'market');
  /* Two rows (redesign): Home, the tracker menu and actions on top; the
     section tabs and the view toggles underneath, scrolling sideways on phones. */
  const r1 = el('div', 'sn1'), r2 = el('div', 'sn2');
  host.appendChild(r1); host.appendChild(r2);
  const home = el('button', 'ghost home hm');
  home.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 11 12 3.8l8.5 7.2M6 9.5V20h12V9.5"/></svg><span class="lbl">Home</span>';
  home.title = 'Back to the list of trackers';
  home.onclick = () => { route(''); pickedKey = null; FOCUS = null; render(); scrollTo(0, 0); };
  r1.appendChild(home);
  if (lastView && lastView.key !== tracker) {
    const b = el('button', 'ghost home back', '\u2190');
    b.appendChild(el('span', 'bt', ' Back to ' + viewLabel(lastView.key)));      /* the arrow alone on a phone's Market bar */
    b.title = 'Back to ' + viewLabel(lastView.key) + ', as you left it';
    b.onclick = goBack;
    r1.appendChild(b);
  }
  const sel = el('select', 'tsel'); sel.setAttribute('aria-label', 'Switch tracker');
  [['area', 'Areas'], ['developer', 'Developers']].forEach(([kind, label]) => {
    const g = document.createElement('optgroup'); g.label = label;
    TRACKERS.filter(t => (t.kind || 'area') === kind).forEach(t => { const o = el('option', '', t.label); o.value = t.key; g.appendChild(o); });
    if (kind === 'area') { const o = el('option', '', 'Pre-launch'); o.value = 'prelaunch'; g.appendChild(o);
      const a = el('option', '', 'Analysis'); a.value = 'analysis'; g.appendChild(a);
      if (DATA.napic) { const m = el('option', '', 'Market'); m.value = 'market'; g.appendChild(m); }
      if (DATA.map) { const m = el('option', '', 'Map'); m.value = 'map'; g.appendChild(m); } }
    if (g.children.length) sel.appendChild(g);
  });
  sel.value = tracker;
  sel.onchange = () => { route(sel.value); pickedKey = null; FOCUS = null; tableMore = false; render(); scrollTo(0, 0); };
  r1.appendChild(sel);
  host.hidden = false;
  navh();
  if (tracker === 'analysis' && AN.dirty()) {
    const r = el('button', 'ghost home back', '\u21ba Back to default');
    r.title = 'Clear the question and the boxes, and go back to the first view';
    r.onclick = () => { AN.reset(); history.replaceState(null, '', '#analysis'); render(); scrollTo(0, 0); };
    r1.insertBefore(r, sel);            /* before the menu, so a phone sees it without scrolling the bar */
  }
  if (tracker === 'prelaunch' || tracker === 'analysis' || tracker === 'market' || tracker === 'map') return;
  const an = el('button', 'ghost home');
  an.innerHTML = '<span class="long">Analyse this tracker</span><span class="short">Analyse</span>';
  an.title = 'Open Analysis for the ' + viewLabel(tracker) + ' tracker: top projects, pace, launches';
  an.onclick = () => openAnalysis(AN.forTracker(tracker));
  r1.appendChild(an);
  const sel2 = el('button', 'ghost home');
  sel2.innerHTML = SELECT ? '\u2713 Selecting' : '<span class="long">Select to compare</span><span class="short">Compare</span>';
  sel2.setAttribute('aria-pressed', String(SELECT));
  sel2.title = SELECT ? 'Stop selecting and drop the ticks' : 'Tick several projects, on any tracker, and compare them in Analysis';
  sel2.onclick = () => setSelect(!SELECT);
  r1.appendChild(sel2);
  [['#sec-table', 'Table'], ['#sec-weekly', 'Weekly sales'], ['#prcard', 'Prices'], ['#sec-list', 'Project list'],
   ['#sec-movers', 'Movement'],
   ['#sec-dl', 'Download Data']].forEach(([id, label]) => {
    const a = el('a', '', label);
    a.href = id;
    a.onclick = e => { e.preventDefault(); const t = $(id); if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' }); };
    r2.appendChild(a);
  });
  r2.appendChild(el('span', 'gapx'));
  const nTop = vis().filter(p => p.top).length, nAll = vis().length;
  if (nTop < nAll && !filtered()) {
    const t = el('button', 'ghost sotoggle toptoggle',
      topOnly ? 'Top ' + nTop + ' of ' + nAll + ' \u00b7 show all' : 'All ' + nAll + ' \u00b7 top ' + nTop + ' only');
    t.setAttribute('aria-pressed', String(topOnly));
    t.title = topOnly ? 'Charts show the ' + nTop + ' projects closest to selling out (share of units sold as at today). Click to show every project.'
                      : 'Click to show only the ' + nTop + ' projects closest to selling out (share of units sold as at today).';
    t.onclick = () => { topOnly = !topOnly; render(); };
    r2.appendChild(t);
  }
  if (filtered()) {
    const b = el('button', 'ghost fnav', 'Filtered: ' + matches().length + ' of ' + vis().length + ' ×');
    b.title = 'Clear the filters';
    b.onclick = clearFilters;
    r1.appendChild(b);
  }
  const nSo = flt.status.size ? 0 : view().filter(soldOut).length;
  if (nSo) {
    const b = el('button', 'ghost sotoggle', (showSold ? 'Hide' : 'Show') + ' sold-out (' + nSo + ')');
    b.onclick = () => { showSold = !showSold; render(); };
    r2.appendChild(b);
  }
  host.hidden = false;
  navh(); spyTabs();
}

/* The bar's height, for scroll-margin-top, so a tab lands its section just
   under the sticky bar rather than behind it. */
function navh() {
  requestAnimationFrame(() => { const h = $('#secnav'); if (h && !h.hidden) document.documentElement.style.setProperty('--navh', h.offsetHeight + 'px'); });
}
/* The tab of the section being read is underlined in gold, and kept in view
   on a phone's sideways-scrolling tab row. */
let spyCur = null;
function spyTabs() {
  const bar = $('#secnav'); if (!bar || bar.hidden) return;
  const links = [...bar.querySelectorAll('.sn2 a')]; if (!links.length) return;
  const y = bar.getBoundingClientRect().bottom + 24;
  let cur = null;
  links.forEach(a => { const t = document.querySelector(a.getAttribute('href'));
    if (t && t.offsetParent && t.getBoundingClientRect().top <= y) cur = a; });
  /* Market's last section can be too short to reach the top of a tall screen. */
  if (tracker === 'market' && scrollY > 0 && scrollY + innerHeight >= document.documentElement.scrollHeight - 2) cur = links[links.length - 1];
  cur = cur || links[0];
  links.forEach(a => { if (a === cur) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
  if (cur !== spyCur) {
    spyCur = cur;
    const row = cur.parentElement, l = cur.offsetLeft, r = l + cur.offsetWidth;
    if (l < row.scrollLeft + 8 || r > row.scrollLeft + row.clientWidth - 8) row.scrollTo({ left: Math.max(0, l - 24) });
  }
}
let spyRaf = 0;
addEventListener('scroll', () => { if (!spyRaf) spyRaf = requestAnimationFrame(() => { spyRaf = 0; spyTabs(); }); }, { passive: true });
addEventListener('resize', navh);

/* Floating chip naming the focused project, with a clear button. */
function fchip() {
  const host = $('#fchip'); if (!host) return;
  host.textContent = ''; cmpbar();
  const p = FOCUS && !SELECT ? ALL.find(x => pkey(x) === FOCUS) : null;
  host.hidden = !p;
  if (!p) return;
  host.appendChild(el('span', 'dot'));
  host.appendChild(el('span', 'fn', p.name));
  const x = el('button', '', '×');
  x.title = 'Clear the highlighted project';
  x.onclick = () => { FOCUS = null; render(); };
  host.appendChild(x);
}

function render() {
  const home = !tracker, pre = tracker === 'prelaunch', ana = tracker === 'analysis', mkt = tracker === 'market', mp = tracker === 'map';
  if (QSCOPE) QSCOPE();
  MAP.chrome(mp);
  $('#home').hidden = !home;
  $('#mainview').hidden = home || pre || ana || mkt || mp;
  $('#sec-analysis').hidden = !ana;
  $('#sec-market').hidden = !mkt;
  $('#sec-map').hidden = !mp;
  $('#sec-prelaunch').hidden = !pre;
  if (home) { $('#secnav').hidden = true; AN.home(); trackerBar(); fchip(); return; }
  if (pre) { secnav(); prelaunchView(); fchip(); return; }
  if (ana) { secnav(); AN.open(); fchip(); return; }
  if (mkt) { secnav(); MK.open(); fchip(); return; }
  if (mp) { secnav(); MAP.open(); fchip(); return; }
  secnav(); sortFilterBar(); table(); insight(); picker(); weekly(); kpis(); projList(); movers(); fchip();
}

/* ---------- search: marketing names, registered TEDUH names, codes ----------
   The two name worlds rarely agree (Trinity Sensoria is BAYU CERIA on TEDUH,
   Dawn KLCC is MENARA SENJA), so both are in the haystack along with every
   code and the developer. Picking a result switches to its tracker and puts
   it in the project picker. */
(() => {
  const q = $('#q'), box = $('#qr');
  if (!q || !box) return;
  const hay = p => (p.name + ' ' + (p.teduhName || '') + ' ' + (p.codes || []).join(' ') + ' '
                    + (p.developer || '') + ' ' + (p.trackerLabel || '')).toLowerCase();
  /* Pre-launches: a tracker row with no TEDUH code has nothing on its
     tracker yet, so it opens its card on the Pre-launch page instead; a
     "new in your area" find is on no tracker at all, so it is searched by
     its note and opens its Check line there. */
  const plRow = p => !p.code && PL.rows.find(r => r.name.toUpperCase() === p.name.toUpperCase());
  const PLNEW = PL.newInArea.filter(f => f.status !== 'accepted').map(f => ({
    name: f.note.split(' -- ')[0].slice(0, 80) || 'New project',
    find: f, hay: (f.note + ' ' + plArea(f) + ' pre-launch').toLowerCase()
  }));
  const toPrelaunch = focus => {
    route('prelaunch'); plFilter = 'all'; plFocus = focus; pickedKey = null; FOCUS = null;
    q.value = ''; box.hidden = true; render();
  };
  const jump = p => {
    const r = plRow(p);
    if (r) { toPrelaunch(r.name); return; }
    route(p.tracker);
    if (!passes(p)) { const keep = sort; clearView(); sort = keep; const fq = $('#fq'); if (fq) fq.value = ''; writeView(); }
    /* Focus follows the pick through every section: the table row glows, the
       weekly chart switches to it, and its bars and trend panel are outlined
       until the floating chip clears it. */
    FOCUS = pkey(p);
    pickedKey = pkey(p);
    q.value = ''; box.hidden = true; render();
    /* Land on the row itself, not just the tracker: centre it and let it glow
       for a couple of seconds so there is no hunting. Instant scroll, not
       smooth -- smooth scrollIntoView silently does nothing on some engines,
       and the glow is what draws the eye anyway. */
    const key = (p.code || ('NOCODE-' + p.name)).replace(/"/g, '\\"');
    const row = document.querySelector('#table tr[data-proj="' + key + '"]');
    if (row) {
      row.scrollIntoView({ block: 'center' });
      /* Belt and braces: centre it in the window explicitly too, because the
         sections around the table can settle a few pixels after render(). */
      const fix = () => {
        if (!innerHeight) return;        // zero in hidden panes; trust scrollIntoView
        const rr = row.getBoundingClientRect();
        window.scrollBy(0, rr.top + rr.height / 2 - innerHeight / 2);
      };
      fix(); setTimeout(fix, 120);
      row.classList.add('found');
      setTimeout(() => row.classList.remove('found'), 2400);
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };
  JUMP = jump;                         /* the Map page's "Open in <tracker>" lands the same way */
  /* On Map and Market the same box searches that page (her call, 14 Dec
     2026): MAP.search() and MK.search() give rows of name, detail and what a
     tap does. Everywhere else it searches the trackers, as before. */
  const PH = q.placeholder;
  QSCOPE = () => {
    q.placeholder = tracker === 'map' ? 'Search the map: a project, area, rail station or developer…'
      : tracker === 'market' ? 'Search Market: an area, one of your projects or a NAPIC development…' : PH;
    if (q.dataset.scope !== (tracker || '')) { q.dataset.scope = tracker || ''; q.value = ''; box.hidden = true; }
  };
  const pageSearch = s => {
    const pg = tracker === 'map' ? MAP : tracker === 'market' ? MK : null;
    if (!pg) return false;
    const hits = pg.search(s);
    if (hits === null) box.appendChild(el('div', 'qnone', 'The page is still loading. Try again in a moment.'));
    else hits.forEach(h => {
      const b = el('button', 'qrow');
      b.appendChild(el('span', 'qn', h.n));
      b.appendChild(el('span', 'qd', h.d));
      b.onclick = () => { q.value = ''; box.hidden = true; q.blur(); h.go(); };
      box.appendChild(b);
    });
    if (hits && !hits.length) box.appendChild(el('div', 'qnone', pg === MAP
      ? 'Nothing on the map matches. Projects, areas, rail stations, trackers and developers are searched.'
      : 'Nothing matches. Areas, your projects and NAPIC developments are searched.'));
    box.hidden = false;
    return true;
  };
  const show = () => {
    const s = q.value.trim().toLowerCase();
    box.textContent = '';
    if (s.length < 2) { box.hidden = true; return; }
    if (pageSearch(q.value.trim())) return;
    // Horizon 27 is on two trackers but has one pre-launch card: list it once.
    const plShown = new Set();
    const hits = ALL.filter(p => hay(p).includes(s)).filter(p => {
      const r = plRow(p);
      if (!r) return true;
      if (plShown.has(r.name)) return false;
      plShown.add(r.name); return true;
    }).slice(0, 8);
    hits.forEach(p => {
      const b = el('button', 'qrow');
      b.appendChild(el('span', 'qn', p.name));
      const r = plRow(p);
      b.appendChild(el('span', 'qd', r ? ['Pre-launch', r.trackerLabels.join(' · ')].join('  ·  ') :
        [(p.teduhName && p.teduhName.toLowerCase() !== p.name.toLowerCase()) ? p.teduhName : '',
         p.codeDisp || p.code, p.trackerLabel].filter(Boolean).join('  ·  ')));
      b.onclick = () => jump(p);
      box.appendChild(b);
    });
    const newHits = PLNEW.filter(n => n.hay.includes(s)).slice(0, Math.max(0, 8 - hits.length));
    newHits.forEach(n => {
      const b = el('button', 'qrow');
      b.appendChild(el('span', 'qn', n.name));
      b.appendChild(el('span', 'qd', 'Pre-launch  ·  new in ' + plArea(n.find) + ', not on a tracker yet'));
      b.onclick = () => toPrelaunch('find:' + n.find.id);
      box.appendChild(b);
    });
    if (!hits.length && !newHits.length) box.appendChild(el('div', 'qnone', 'Nothing matches — registered TEDUH names and pre-launches are searched too.'));
    box.hidden = false;
  };
  q.addEventListener('input', show);
  q.addEventListener('keydown', e => {
    if (e.key === 'Enter') { const f = box.querySelector('.qrow'); if (f) f.click(); }
    if (e.key === 'Escape') { q.value = ''; box.hidden = true; }
  });
  document.addEventListener('click', e => {
    if (!box.hidden && !box.contains(e.target) && e.target !== q) box.hidden = true;
  });
})();

__ANALYSIS_JS__
__MARKET_JS__
__MAP_JS__

addEventListener('popstate', () => {
  /* The phone's back button: the page it leaves becomes the one to go back to. */
  const was = tracker, wasHash = shownHash;
  tracker = fromHash();
  if (was && was !== tracker) lastView = { key: was, hash: wasHash }; readView(); closeFilter(); pickedKey = null; FOCUS = null; tableMore = false; render(); scrollTo(0, 0);
});
readView();
render();
let rt; addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => {
  if (tracker === 'analysis') { AN.resize(); return; }
  if (tracker === 'market') { MK.resize(); return; }
  if (tracker === 'map') { MAP.resize(); return; }
  if (!tracker) { AN.home(); return; }
  if (tracker === 'prelaunch') return;
  weekly(); movers(); }, 160); });
</script>
</body>
</html>
"""


def market_places(mapped):
    """Her projects and the Market area each is in, for the Market page's
    search (her call, 14 Dec 2026): [name, TEDUH name, area key, tracker].
    The area is the Map page's, from the project's pin; a project with no pin
    falls back to its whole state ("State|*"), which the page says."""
    out = []
    for p in mapped or []:
        area = p.get("area") or ((p.get("state") or "") + "|*" if p.get("state") else "")
        if area:
            out.append([p["name"], p.get("teduh") or "", area, (p.get("trackerLabels") or [""])[0]])
    return out


def napic_page(mapped=None):
    """docs/market.json for the Market page (agreed 8 Dec 2026; see napic.py),
    and the few figures the main page needs. Loaded by the page only when
    Market opens, so the tracker pages stay as light as they were. A missing
    or broken NAPIC file costs the Market page only, never the build.
    `mapped` is the Map page's projects, for the page's search."""
    try:
        with open(NP.MARKET, encoding="utf-8") as f:
            market = json.load(f)
    except (OSError, ValueError):
        return None
    try:
        projects = read("projects.csv")
        index = {r["kod_projek"]: r for r in read("data/projects_index.csv")}
        utypes = {}
        for r in read("data/teduh_by_type.csv"):
            utypes.setdefault(r["code"], set()).add(r["unit_type"])
        labels = {p["tracker"]: tracker_label(p["tracker"], p.get("tracker_label", "")) for p in projects}
        mine = NP.page_data(projects, index, utypes, labels=labels)
    except Exception as e:                      # noqa: BLE001 -- the page still shows the areas
        print(f"WARN napic: candidates not built: {type(e).__name__}: {e}")
        mine = {"toConfirm": [], "confirmed": []}
    src = NP.load_source()
    market.update(mine)
    market["places"] = market_places(mapped)
    market["source"] = {"read": src.get("read", ""), "url": src.get("url", "")}
    income = DS.load()                          # DOSM household income; None leaves the section out
    if income:
        income["read"] = DS.load_source().get("read", "")
        market["income"] = income
    body = json.dumps(market, ensure_ascii=False, separators=(",", ":"))
    os.makedirs(DOCS, exist_ok=True)
    with open(os.path.join(DOCS, "market.json"), "w", encoding="utf-8") as f:
        f.write(body)
    return {"v": hashlib.sha1(body.encode("utf-8")).hexdigest()[:10], "newest": market.get("newest", ""),
            "read": src.get("read", ""), "sales": market.get("sales", 0),
            "toConfirm": len(mine["toConfirm"]), "confirmed": len(mine["confirmed"]),
            "tv": market_tables()}


def market_tables():
    """docs/market-tables.json for the Market page's Supply tab and the new
    cards on Prices and Buyers (her calls, 21 Dec 2026): NAPIC's quarterly
    tables from 2020 (scripts/napic_tables.py) and Bank Negara's loan
    approvals (scripts/bnm.py). Fetched with market.json when Market opens.
    Either file missing leaves its cards out; neither ever costs the build.
    Returns the version stamp the page fetches it by, or "" when there is
    nothing to show."""
    out = {}
    try:
        with open(os.path.join(ROOT, "data", "napic_quarterly.json"), encoding="utf-8") as f:
            q = json.load(f)
        quarters = sorted(set(q["unsold"]) | set(q["stock"]) | set(q["sales"]) | set(q["launch"]))
        out["napic"] = {
            "quarters": quarters, "areas": q["areas"],
            "unsold": q["unsold"], "launch": q["launch"], "stock": q["stock"], "sales": q["sales"],
            "hpi": q.get("hpi"), "preliminary": q.get("preliminary", []),
            "checks": q["checks"]["count"],
            # the files NAPIC's own sums ruled out: shown as gaps, with the reason
            "left_out": [{"file": x["file"], "state": x["state"], "why": x["why"][0]} for x in q["checks"]["left_out"]],
        }
    except (OSError, ValueError, KeyError) as e:
        print(f"WARN market tables: NAPIC quarterly tables not shown: {type(e).__name__}: {e}")
    try:
        with open(os.path.join(ROOT, "data", "bnm_loans.json"), encoding="utf-8") as f:
            loans = json.load(f)
        src = {}
        try:
            with open(os.path.join(ROOT, "data", "bnm_source.json"), encoding="utf-8") as f:
                src = json.load(f)
        except (OSError, ValueError):
            pass
        out["bnm"] = {"months": loans["months"], "homes": loans["homes"], "nonres": loans["nonres"],
                      "read": src.get("read", "")}
    except (OSError, ValueError, KeyError):
        pass                                    # not read yet: the Buyers tab shows income only
    # OPR and SBR (her call, 21 Dec 2026): every MPC decision, and the coming
    # meeting dates kept by hand from Bank Negara's November statement
    try:
        with open(os.path.join(ROOT, "data", "bnm_opr.json"), encoding="utf-8") as f:
            opr = json.load(f)
        last = opr["decisions"][-1][0]
        nxt = []
        try:
            with open(os.path.join(ROOT, "data", "bnm_mpc_dates.csv"), encoding="utf-8") as f:
                nxt = [[r["date"].strip(), (r.get("source") or "").strip()] for r in csv.DictReader(f)
                       if (r.get("date") or "").strip() > last]
        except (OSError, KeyError):
            pass
        out["opr"] = {"decisions": opr["decisions"], "sbr_from": opr["sbr_from"], "next": sorted(nxt)}
    except (OSError, ValueError, KeyError, IndexError):
        pass                                    # not read yet: no OPR card
    if not out:
        return ""
    body = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(DOCS, "market-tables.json"), "w", encoding="utf-8") as f:
        f.write(body)
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]


def map_page(payload):
    """docs/map.json for the Map page (10 Dec 2026; see map_data.py and
    scripts/map.js), and the version stamps the page fetches it by. Like the
    Market page it loads only when Map opens. Missing outlines or a broken
    input cost the Map page only, never the build. Returns the stamps and the
    projects (with their areas), which the Market page's search uses."""
    try:
        with open(NP.MARKET, encoding="utf-8") as f:
            market = json.load(f)
    except (OSError, ValueError):
        market = None
    try:
        data = MD.page(payload, market=market, income=DS.load())
    except Exception as e:                      # noqa: BLE001 -- the rest of the site still builds
        print(f"WARN map: Map page not built: {type(e).__name__}: {e}")
        return None, []
    if not data:
        return None, []
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(DOCS, "map.json"), "w", encoding="utf-8") as f:
        f.write(body)
    with open(MD.AREAS, "rb") as f:
        av = hashlib.sha1(f.read()).hexdigest()[:10]
    return ({"v": hashlib.sha1(body.encode("utf-8")).hexdigest()[:10], "av": av,
             "pins": sum(1 for p in data["projects"] if p["ll"]), "projects": len(data["projects"])},
            data["projects"])


def main():
    os.makedirs(DOCS, exist_ok=True)
    payload = build_payload()
    payload["map"], mapped = map_page(payload)
    payload["napic"] = napic_page(mapped)
    html_out = TEMPLATE.replace("__DATA__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(ROOT, "scripts", "analysis.js"), encoding="utf-8") as f:
        html_out = html_out.replace("__ANALYSIS_JS__", f.read())
    with open(os.path.join(ROOT, "scripts", "market.js"), encoding="utf-8") as f:
        html_out = html_out.replace("__MARKET_JS__", f.read())
    with open(os.path.join(ROOT, "scripts", "map.js"), encoding="utf-8") as f:
        html_out = html_out.replace("__MAP_JS__", f.read())
    html_out = html_out.replace("__SUGGEST_URL__", SUGGEST_URL.rstrip("/"))
    html_out = html_out.replace("__LOGO_V__", logo_version())
    out = os.path.join(DOCS, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_out)
    print(f"Wrote {out}  ({len(html_out):,} bytes, {len(payload['projects'])} projects, {len(payload['dates'])} snapshots)")


if __name__ == "__main__":
    main()
