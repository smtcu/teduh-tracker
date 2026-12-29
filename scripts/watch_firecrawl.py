#!/usr/bin/env python3
"""Pre-launch via Firecrawl -- the developer sites GitHub cannot read, every 2 days.

Her calls, 21 Dec 2026, after the Firecrawl test (scripts/firecrawl_test.py):
read the developer sites that refuse GitHub or need a browser through
Firecrawl Cloud (firecrawl.dev) once every two days, inside its free tier,
and on those sites report a project page that is new on the developer's own
list ("new-project notices") as well as what the daily watch reports.

Which sites: the prelaunch_sources.csv developer rows whose probe note
contains "firecrawl"; the daily watch and the brochure check skip them. On
21 Dec 2026: Mah Sing, UEM Sunrise, Titijaya, Exsim, Armani (two pages),
Lagenda and Maxim Global.

Each run reads every such front page and up to three project-list pages
under it (watch_prelaunch.listing_pages, the daily watch's own rule). From
their links:

1. A link that names a no-code row is a find on that row: the daily watch's
   own matching, ticks and Strong / Possible (watch_prelaunch), source
   "<developer> website (via Firecrawl)". The same as the daily watch would
   have made, had GitHub been let in.
2. A project page new on a developer's own list -- an address under
   /project, /property, /development ... (PROJECT_PATH) that was not on the
   page before and is not one of her projects by name (tracked_as: its words
   or address must be her name, so "M Aurora 2" is reported) -- is a purple "Check: new in
   <tracker>" notice on the Pre-launch page: a finds line with no project,
   which her Accept turns into a no-code row on that tracker (the note opens
   with the name, for apply_prelaunch_resolutions.name_from_note). Only for
   a developer tracker: an area tracker's notices are not shown, and
   Titijaya has no tracker of its own.
   The first read of every page is silent: it remembers the links already
   there, so the projects on the site today are never reported. More than
   REDESIGN new project pages on one site in one run is taken as the site
   changing its addresses: remembered, named in the log, no notices.

Every two days: skipped unless EVERY_DAYS have passed since "last_run" in
data/prelaunch_firecrawl.json (--force runs anyway). One credit a page,
about 15 a run (16 at most on the 21 Dec 2026 tests); the month's count is
kept there too and asking stops at MONTH_CAP, under the free 1,000. Firecrawl is asked without a key unless the
FIRECRAWL_API_KEY secret exists, which she sets herself; the key is never
printed. A refusal, a timeout or a spent budget is logged and skipped: this
never fails the run and never writes projects.csv. It writes only
data/prelaunch_finds.csv (appends), its memory, and its line in
data/prelaunch_runs.csv.

    python scripts/watch_firecrawl.py [--force] [--report FILE]

--report reads the sites and lists what it would remember, find and report,
writing nothing (.github/workflows/firecrawl-watch-test.yml).
"""
import argparse, csv, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_prelaunch as W   # noqa: E402 - the daily watch's fetching rules, matching and ticks

API = "https://api.firecrawl.dev/v2/"
MEMORY = os.path.join(W.ROOT, "data", "prelaunch_firecrawl.json")
EVERY_DAYS = 2          # her call, 21 Dec 2026
MONTH_CAP = 800         # credits a month; Firecrawl's keyless tier gives 1,000
BUDGET = 420            # seconds; the workflow step's hard limit is 8 minutes
PAUSE = 2.0             # seconds between Firecrawl requests
REDESIGN = 6            # more new project pages than this on one site = new addresses, not new projects
MARK = "firecrawl"      # the probe-note word that sends a row here
RUN_LABEL = "Developer sites via Firecrawl (every 2 days)"

# A project page: an address with a project word ("projects", "our-development",
# "project-portfolio"...) and at least one part after it. The same words, ending
# the address, make a project-list page worth reading (LISTING_MORE adds the
# hyphenated ones the daily watch's LISTING_PATH does not follow: Maxim's
# /project-portfolio/, Lagenda's /our-development/ -- found 21 Dec 2026).
PROJECT_WORD = r"(?:projects?|propert(?:y|ies)|developments?|portfolio|residential|new-launch(?:es)?|upcoming|townships?)"
PROJECT_PATH = re.compile(r"(?i)/(?:[a-z]+-)*" + PROJECT_WORD + r"(?:-[a-z]+)*/[^/?#]+")
LISTING_MORE = re.compile(r"(?i)/(?:[a-z]+-)*" + PROJECT_WORD + r"(?:-[a-z]+)*/?$")
# Not a project: a part of the address that is the company's own pages, or
# words like these anywhere in it (UEM's /property/search-all,
# /property/customer-care, /property/tresor-loyalty-programme and
# /property/buyer-guide/... on 21 Dec 2026).
NOT_PROJECT = re.compile(r"(?i)^(?:about(?:-us)?|contact(?:-us)?|careers?|news|media|press|blogs?|highlights|"
                         r"investors?|investor-relations|privacy|terms|sustainability|csr|faqs?|login|signup|"
                         r"user|tags?|awards?|events?|gallery|videos?|downloads?|calculator|promotions?)$|^wp-|"
                         r"search|categor|customer|loyalty|programme|guide|policy|corporate")
# A state or a filter as the last part is a list of projects, not one:
# Lagenda's /our-development/perak/, UEM's /property/region/iskandar-puteri.
STATES = {"johor", "kedah", "kelantan", "melaka", "malacca", "negeri-sembilan", "pahang", "perak", "perlis",
          "penang", "pulau-pinang", "sabah", "sarawak", "selangor", "terengganu", "kuala-lumpur", "kl",
          "putrajaya", "labuan", "wilayah-persekutuan"}
FILTERS = {"region", "regions", "state", "states", "location", "locations", "category", "type", "types", "area"}
FILE_END = re.compile(r"(?i)\.(?:pdf|jpe?g|png|gif|webp|svg|mp4|zip|docx?|xlsx?)$")
LANG = {"bm", "ms", "my", "cn", "zh", "zh-hans", "zh-hant", "zh-cn", "zh-tw", "tc", "sc"}
GENERIC = re.compile(r"(?i)^(?:learn|read|view|find out|see|discover|explore|know)(?:\s+(?:more|details?|now|project))?$"
                     r"|^(?:more|details?|register|enquire|enquiry|book|click here|here|visit|go|next|prev)\b")


# ---------------------------------------------------------------- Firecrawl

def message(j):
    if not isinstance(j, dict):
        return str(j)[:300]
    parts = [str(j.get(k)) for k in ("error", "message", "code") if j.get(k)]
    return " / ".join(parts)[:300] or json.dumps(j)[:300]


class Firecrawl:
    """Firecrawl Cloud's v2 API. Without a key unless FIRECRAWL_API_KEY is
    set. `cap` is the credits this run may spend (None = no limit)."""

    def __init__(self, budget, cap=None):
        self.key = (os.environ.get("FIRECRAWL_API_KEY") or "").strip()
        self.start, self.budget, self.cap = time.time(), budget, cap
        self.calls, self.credits = 0, 0
        self.stopped = ""       # why nothing more is asked, once Firecrawl refuses outright

    def post(self, path, body, wait):
        """(HTTP status or None, JSON answer, seconds). Waits out a 429 twice."""
        if self.stopped:
            return None, {"error": "not asked -- " + self.stopped}, 0
        if time.time() - self.start > self.budget:
            return None, {"error": "not asked -- the run's time budget was spent"}, 0
        if self.cap is not None and self.credits >= self.cap:
            self.stopped = "the month's credit limit was reached"
            return None, {"error": "not asked -- " + self.stopped}, 0
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        data = json.dumps(body).encode("utf-8")
        for attempt in range(3):
            time.sleep(PAUSE)
            self.calls += 1
            t0 = time.time()
            req = urllib.request.Request(API + path, data=data, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=wait) as r:
                    return r.status, json.loads(r.read().decode("utf-8", "replace")), time.time() - t0
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", "replace")
                try:
                    j = json.loads(raw)
                except ValueError:
                    j = {"error": raw[:300]}
                if e.code == 429 and attempt < 2:
                    try:
                        pause = min(int(float(e.headers.get("Retry-After") or 30)), 90)
                    except ValueError:
                        pause = 30
                    print(f"  Firecrawl 429 (rate limit) -- waiting {pause}s", flush=True)
                    time.sleep(pause)
                    continue
                self.refused(e.code, j)
                return e.code, j, time.time() - t0
            except (urllib.error.URLError, OSError, ValueError) as e:
                return None, {"error": f"{type(e).__name__} {getattr(e, 'reason', '')}".strip()}, time.time() - t0
        return 429, {"error": "still rate-limited after two waits"}, 0

    def refused(self, status, j):
        """A refusal of us, not of one page, stops the run: no key accepted,
        no credits, an address not allowed. A refusal of one website does not."""
        msg = message(j)
        if status in (401, 402) or (status == 403 and re.search(r"(?i)key|ip\b|address|credit|plan|country", msg)
                                    and not re.search(r"(?i)website|domain|url", msg)):
            self.stopped = f"Firecrawl answered {status}: {msg}"

    def page(self, url):
        """(html, final address, error). A fresh read (maxAge 0) from Malaysia,
        rendered like a browser; the page's own HTML, so the daily watch's
        link rules apply to it unchanged."""
        body = {"url": url, "formats": ["rawHtml"], "proxy": "auto", "location": {"country": "MY"},
                "maxAge": 0, "timeout": 60000}
        st, j, _ = self.post("scrape", body, wait=120)
        if st == 400:               # an option refused: ask once with the plain defaults
            st, j, _ = self.post("scrape", {"url": url, "formats": ["rawHtml"]}, wait=120)
        data = (j.get("data") or {}) if isinstance(j, dict) else {}
        meta = data.get("metadata") or {}
        used = meta.get("creditsUsed")
        if st == 200:
            self.credits += used if isinstance(used, (int, float)) else 1
        html = data.get("rawHtml") or data.get("html") or ""
        site_status = meta.get("statusCode")
        if st != 200 or not html:
            return None, url, f"{st or 'no answer'}: {message(j)}"
        if str(site_status).isdigit() and int(site_status) >= 400:
            return None, url, f"the site answered {site_status}"
        return html, meta.get("url") or meta.get("sourceURL") or url, ""


# ---------------------------------------------------------------- links

def key_of(url):
    """A link's name in memory: site (no www), path without its end slash, and
    the query less tracking codes, as the daily watch keeps it. Dropping the
    query let a ?lang=zh copy listed first use up the real page's first
    sighting, so the new page was never reported (the self-test's case)."""
    u = urllib.parse.urlsplit(W.clean_url(url))
    return (W.site_of(url) + u.path.rstrip("/") + ("?" + u.query if u.query else "")).lower()


def project_link(link, sites, flat=False):
    """A project's own page. With flat=True the project word is not needed:
    for a link found on a project list but not on the front page, on a site
    whose addresses carry no project word (Maxim's /residensi-max-ii/ and
    /the-address-jb/ sit on /ongoing-projects/ only, 21 Dec 2026)."""
    u = urllib.parse.urlsplit(link)
    if W.site_of(link) not in sites or u.query:
        return False
    segs = [x.lower() for x in u.path.split("/") if x]
    if not segs or segs[0] in LANG:
        return False                # /bm/, /cn/ copies of the same page
    path = "/" + "/".join(segs)
    if any(NOT_PROJECT.search(x) for x in segs) or FILE_END.search(path):
        return False
    if segs[-1] in STATES or (len(segs) >= 2 and segs[-2] in FILTERS):
        return False
    if "page" in segs or segs[-1].isdigit():
        return False                # Exsim's /ongoing-project/page/2/
    if flat:
        return not (LISTING_MORE.search(path) or W.LISTING_PATH.search(path) or PAST.search(path))
    return bool(PROJECT_PATH.search(path))


PAST = re.compile(r"(?i)complet|past|previous|sold-out")    # Exsim's /portcat/completed-project/: no launches there


def listings(links, sites):
    """The daily watch's project-list pages, then hyphenated ones it does not
    follow (/project-portfolio/, /our-development/), at most LISTING_MAX. A
    list of completed projects is not read: a credit a run for no launch."""
    out = [u for u in W.listing_pages(links, sites) if not PAST.search(urllib.parse.urlsplit(u).path)]
    for link, _ in links:
        u = urllib.parse.urlsplit(link)
        if W.site_of(link) not in sites or u.query or not LISTING_MORE.search(u.path):
            continue
        if any(NOT_PROJECT.search(x) for x in u.path.lower().split("/") if x) or PAST.search(u.path):
            continue
        clean = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, "", ""))
        if clean.rstrip("/") not in {x.rstrip("/") for x in out}:
            out.append(clean)
    return out[:W.LISTING_MAX]


def name_of(anchor, link):
    """The project's name as the notice opens with it: the link's words when
    they are a name, else the address's last part ('lagenda-teluk-intan'
    -> 'Lagenda Teluk Intan')."""
    a = re.sub(r"\(.*?\)|[;:|()]+", " ", anchor or "")      # brackets would read as the developer
    a = re.sub(r"\s+", " ", a).strip(" -,")
    if 3 <= len(a) <= 60 and not GENERIC.search(a) and "http" not in a.lower():
        return a
    s = re.sub(r"\b\d{4,}\b", " ", W.slug_words(link))
    s = re.sub(r"\s+", " ", s).strip()
    return s.title()[:60] if s else ""


# Words left out when a link's name is compared with hers: "Residensi Hana"
# and /hana-residences are the same project.
NAME_FILLER = {"the", "residence", "residences", "residensi", "suites", "suite", "by", "at", "project",
               "projects", "phase"}


def name_key(s):
    return " ".join(w for w in re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).split() if w not in NAME_FILLER)


def tracked_names(rows):
    """name_key -> (her project name, the trackers it is on), for every
    projects.csv row: the whole name, the name before "@", and a bracketed
    alias with and without its place (MENARA SURIA KENCANA (PHOENIZ SUITES @
    KL CITY CENTRE) is also Phoeniz Suites)."""
    out = {}
    def add(k, n, tracker):
        if len(k) >= 3:
            out.setdefault(k, (n, set()))[1].add(tracker)
    for p in rows:
        n, tracker = p["project"], p.get("tracker", "")
        if W.site_named(n):
            continue        # "Taman Desa (Maxim site)" is a place, not a name a page can carry
        for v in [n.replace("@", " "), W.simple(n)] + [x for a in re.findall(r"\((.*?)\)", n)
                                                      for x in (a.replace("@", " "), W.simple(a))]:
            k = name_key(v)
            add(k, n, tracker)
            if " " in k and len(k) >= 6:
                add(k.replace(" ", ""), n, tracker)    # Mah Sing's /projects/mmira/ is M Mira
    return out


# What may sit beside her name in an address and still be the same project:
# anything but a number or a phase word ("M Aurora 2", "Allamanda 3 Meridin East").
NEW_PART = re.compile(r"\d|\b(?:ii|iii|iv|vi|vii|phase|fasa|tower|block|parcel|precint|precinct)\b")


def tracked_as(anchor, link, names, tracker=""):
    """Her project this link is the page of, or "". The link's words or its
    address must BE one of her names, or start or end with it where the rest
    is a place or a kind of home -- Mah Sing's /old-klang-road-condo-m-aurora,
    Exsim's /the-queenswoodz-bukit-jalil and /hanaz-suites-kl-city-centre
    (21 Dec 2026). A rest with a number or a phase word is a new project:
    "M Aurora 2" is exactly what to report. A one-word name counts this way
    only on its own developer's site and from five letters: Exsim's Hanaz,
    never Scientex's Jasmine on Mah Sing's /pasir-gudang-house-jasmine."""
    for t in (anchor, W.slug_words(link)):
        k = name_key(t)
        if not k:
            continue
        for whole in (k, k.replace(" ", "")):
            if whole in names:
                return names[whole][0]
        words = k.split()
        for nk, (n, trackers) in names.items():
            if " " not in nk and (nk not in words or len(nk) < 5 or tracker not in trackers):
                continue
            if k.startswith(nk + " "):
                rest = k[len(nk) + 1:]
            elif k.endswith(" " + nk):
                rest = k[:-len(nk) - 1]
            else:
                continue
            if not NEW_PART.search(rest):
                return n
    return ""


# ---------------------------------------------------------------- memory

def load_memory():
    if os.path.exists(MEMORY):
        with open(MEMORY, encoding="utf-8") as fh:
            mem = json.load(fh)
    else:
        mem = {}
    for k in ("credits", "pages", "links"):
        mem.setdefault(k, {})
    mem.setdefault("last_run", "")
    return mem


def save_memory(mem, today):
    keep = {(today.replace(day=1) - timedelta(days=31 * i)).strftime("%Y-%m") for i in range(3)}
    mem["credits"] = {m: c for m, c in mem["credits"].items() if m in keep}
    with open(MEMORY, "w", encoding="utf-8") as fh:
        json.dump(mem, fh, indent=0, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


def mark_run(note, run=MARK, label=RUN_LABEL):
    """This step's line in data/prelaunch_runs.csv, in Malaysian time (the
    Pre-launch page lists every line under "Updated on its own schedule").
    watch_articles.py writes its own line through it."""
    rows = W.read(W.RUNS)
    cols = list(rows[0].keys()) if rows else ["run", "label", "last_run", "note"]
    now = (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
    mine = next((r for r in rows if r.get("run") == run), None)
    if mine is None:
        mine = {c: "" for c in cols}
        mine.update(run=run, label=label)
        rows.append(mine)
    mine.update(last_run=now, note=note)
    with open(W.RUNS, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run even if the last run was under two days ago")
    ap.add_argument("--report", metavar="FILE", help="read and list, write nothing")
    ap.add_argument("--budget", type=int, default=BUDGET)
    args = ap.parse_args(argv)
    report = bool(args.report)
    today = date.today()        # UTC, like every pre-launch script's "seen"
    month = today.strftime("%Y-%m")

    mem = load_memory()
    if not report and not args.force and mem["last_run"]:
        gap = (today - date.fromisoformat(mem["last_run"])).days
        if gap < EVERY_DAYS:
            print(f"Firecrawl: last run {mem['last_run']}, {gap} day(s) ago -- next run once "
                  f"{EVERY_DAYS} days have passed. Nothing asked.")
            return
    spent = mem["credits"].get(month, 0)
    if not report and spent >= MONTH_CAP:
        print(f"Firecrawl: {spent} credits used this month, the limit is {MONTH_CAP}. Nothing asked.")
        return

    projects = W.read(W.PROJECTS)
    nocode = W.no_code_rows(projects)
    by_name = W.name_rows(nocode)
    finds = W.read(W.FINDS)
    known_urls = {W.clean_url(f["url"]) for f in finds if f.get("url")} | \
                 {W.clean_url(p["url"]) for p in W.read(W.PAGES) if p.get("url")}
    known_keys = {key_of(u) for u in known_urls}
    dismissed = {(f["tracker"], f["project"], f["stage"], f["event_date"]) for f in finds
                 if (f.get("status") or "").strip() == "dismissed"}
    seen_json = {}
    if os.path.exists(W.SEEN):
        with open(W.SEEN, encoding="utf-8") as fh:
            seen_json = json.load(fh).get("links", {})
    watch_keys = {key_of(u) for u in seen_json}       # links the daily watch has already judged
    places = W.read_places()
    dev_trackers = {p["tracker"] for p in projects if p["tracker"] not in W.AREA_WORDS}
    names = tracked_names(projects)

    sources = [s for s in W.read(W.SOURCES) if s["kind"] == "developer" and MARK in (s.get("probe") or "").lower()]
    fc = Firecrawl(args.budget, cap=None if report else MONTH_CAP - spent)
    print(f"Firecrawl: {len(sources)} sites, asked " + ("with the FIRECRAWL_API_KEY secret" if fc.key else
          "without a key (keyless)") + ("" if report else f"; {spent} credits used this month"), flush=True)

    new_rows, problems, taken = [], [], set()
    log = []            # for --report: one block per site
    read_pages = asked_pages = 0
    done = set()        # pages read this run: Armani's front page links to its own our-developments row
    for s in sources:
        url, dev, tracker = s["url"], s["developer"], (s.get("tracker") or "").strip()
        if key_of(url) in done:
            continue
        done.add(key_of(url))
        asked_pages += 1
        html, base, err = fc.page(url)
        if html is None:
            problems.append(f"{dev} {url}: {err}")
            log.append({"dev": dev, "url": url, "error": err})
            continue
        read_pages += 1
        sites = {W.site_of(url), W.site_of(base)}
        front = W.links_of(html, base)
        pages = [(url, front, f"{dev} website (via Firecrawl)")]
        # A developer with no tracker of its own (Titijaya) gets no notices, so
        # only the daily watch's own lists are read for it: fewer credits.
        lists = listings(front, sites) if tracker in dev_trackers else W.listing_pages(front, sites)
        n_lists = 0
        while lists and n_lists < W.LISTING_MAX:
            lp = lists.pop(0)
            if key_of(lp) in done:
                continue
            done.add(key_of(lp))
            n_lists += 1
            asked_pages += 1
            sub, sub_base, err = fc.page(lp)
            if sub is None:
                problems.append(f"{dev} {lp}: {err}")
                continue
            read_pages += 1
            sub_links = W.links_of(sub, sub_base)
            pages.append((lp, sub_links, f"{dev} website {urllib.parse.urlsplit(lp).path} (via Firecrawl)"))
            # A list that only leads to more lists: Maxim's /project-portfolio/
            # holds no projects, just /ongoing-projects/ and /completed-projects/.
            if tracker in dev_trackers:
                lists += [x for x in listings(sub_links, sites) if key_of(x) not in done and x not in lists]

        site_new, site_links, new_keys, others = [], [], set(), {}
        # A site whose addresses carry no project word: its projects are the
        # links on its project lists that the front page does not carry.
        flat = len(pages) > 1 and not any(project_link(l, sites) for _, ls, _ in pages for l, _ in ls)
        front_keys = {key_of(l) for l, _ in front}
        for page_url, links, via in pages:
            first_read = key_of(page_url) not in mem["pages"]
            on_list = page_url != url
            if not report:
                mem["pages"].setdefault(key_of(page_url), today.isoformat())
            for link, anchor in links:
                if W.site_of(link) not in sites:
                    continue
                url_c, k = W.clean_url(link), key_of(link)
                text = ((anchor or W.slug_words(link)) + " " + W.slug_words(link)).lower()
                is_project = project_link(link, sites) or (flat and on_list and k not in front_keys
                                                           and project_link(link, sites, flat=True))
                fresh = k not in mem["links"]
                if not report:
                    mem["links"].setdefault(k, today.isoformat())
                mine = tracked_as(anchor, link, names, tracker) if is_project else ""
                if not is_project and report:
                    others.setdefault(k, (url_c, anchor))     # shown when a site has no project pages
                if is_project and k not in {x["key"] for x in site_links}:
                    site_links.append({"key": k, "url": url_c, "anchor": anchor, "mine": mine})
                if not fresh or k in watch_keys or url_c in known_urls or k in known_keys or url_c in taken:
                    continue
                # 1. A link that names a no-code row: a find on that row (the daily watch's rule).
                hit = None
                for nk, p in by_name:
                    if not W.has(text, nk):
                        continue
                    if W.broad(p) and tracker != p["tracker"] and \
                            not any(W.has(text, w.lower()) for w in W.developer_words(p)):
                        continue
                    hit = p
                    break
                if hit:
                    item = {"title": anchor or W.slug_words(link), "text": W.slug_words(link), "date": None}
                    t = W.ticks_for(hit, text, item, today, tracker == hit["tracker"], places)
                    stage, event = W.stage_of(text), W.event_of(text, today)
                    if (hit["tracker"], hit["project"], stage, event) in dismissed:
                        continue
                    taken.add(url_c)
                    note = "; ".join(x for x in [(item["title"] or "").replace(";", ",").strip()[:160],
                                                 W.tick_line(t)] if x)
                    new_rows.append({"seen": today.isoformat(), "tracker": hit["tracker"], "project": hit["project"],
                                     "source": via, "kind": "developer page", "url": url_c, "stage": stage,
                                     "event_date": event, "ad_since": "", "permit": "",
                                     "by": "Developer" if tracker else "", "ads": "",
                                     "price_from": W.price_of(text), "confidence": W.level(t),
                                     "status": "new", "note": note})
                    continue
                # 2. A project page new on a developer's own list, naming none of her projects.
                if (is_project and not first_read and tracker in dev_trackers
                        and not mine and k not in new_keys and not W.trade(text)):
                    new_keys.add(k)
                    site_new.append((link, anchor, via))
        if len(site_new) > REDESIGN:
            problems.append(f"{dev}: {len(site_new)} new project pages at once -- taken as the site changing "
                            f"its addresses; remembered, not reported")
            site_new = []
        for link, anchor, via in site_new:
            name = name_of(anchor, link)
            taken.add(W.clean_url(link))
            new_rows.append({"seen": today.isoformat(), "tracker": tracker, "project": "",
                             "source": via, "kind": "developer page", "url": W.clean_url(link),
                             "stage": W.stage_of((anchor or "").lower()), "event_date": "", "ad_since": "",
                             "permit": "", "by": "Developer", "ads": "", "price_from": "",
                             "confidence": "possible", "status": "new",
                             # "Name (Developer) -- ...": the banner and her Accept take both from
                             # here (apply_prelaunch_resolutions.name_from_note).
                             "note": "; ".join(x for x in [
                                 f"{name or 'Unnamed project page'} ({dev}) -- new on the developer's own "
                                 f"project list, read through Firecrawl",
                                 urllib.parse.urlsplit(link).path] if x)})
        log.append({"dev": dev, "url": url, "tracker": tracker, "pages": [p[0] for p in pages],
                    "links": site_links, "others": list(others.values()), "error": ""})

    found = sum(1 for r in new_rows if r["project"])
    notices = len(new_rows) - found
    print(f"Firecrawl: {read_pages} of {asked_pages} pages read, {fc.credits:g} credits; "
          f"{found} finds on no-code rows, {notices} new-project notices", flush=True)
    # Pages not asked once Firecrawl refused or the budget ran out: one line, not one each.
    skipped = [p for p in problems if ": no answer: not asked -- " in p]
    problems = [p for p in problems if p not in skipped]
    if skipped:
        problems.append(f"{len(skipped)} pages not asked -- {skipped[0].split('not asked -- ', 1)[1]}")
    for p in problems:
        print("  " + p)

    if report:
        write_report(args.report, fc, log, new_rows, problems, dev_trackers, mem)
        return

    mem["last_run"] = today.isoformat()
    mem["credits"][month] = spent + fc.credits
    save_memory(mem, today)
    mark_run(f"{read_pages} of {asked_pages} pages read, {fc.credits:g} credits "
             f"({mem['credits'][month]:g} this month), {found} finds, {notices} new-project notices")
    if new_rows:
        with open(W.FINDS, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=W.FIELDS)
            for r in new_rows:
                w.writerow(r)


def write_report(path, fc, log, new_rows, problems, dev_trackers, mem):
    def cell(x, n=80):
        x = re.sub(r"\s+", " ", str(x or "")).strip().replace("|", "\\|")
        return x if len(x) <= n else x[: n - 1] + "…"

    L = [f"# Pre-launch via Firecrawl -- report only ({date.today().isoformat()})", "",
         "Nothing was written. Asked " + ("with the FIRECRAWL_API_KEY secret" if fc.key else "**without a key**") +
         f"; {fc.calls} requests, {fc.credits:g} credits.", ""]
    first = not mem["pages"]
    if first:
        L += ["**This would be the first live read**, so it would be silent for new-project notices: it remembers "
              "every page listed below, and only a project page that appears *after* today becomes a notice. "
              "The pages marked **not on your trackers** are the kind a notice would be about.", ""]
    rows = [r for r in new_rows if r["project"]]
    L += [f"## Finds on no-code rows ({len(rows)})", ""]
    L += [f"- **{r['project']}** ({r['tracker']}) -- {r['confidence']} -- {cell(r['note'], 160)}  \n  {r['url']}"
          for r in rows] or ["None."]
    rows = [r for r in new_rows if not r["project"]]
    L += ["", f"## New-project notices ({len(rows)})", ""]
    L += [f"- new in **{r['tracker']}**: {cell(r['note'], 160)}  \n  {r['url']}" for r in rows] or \
         ["None" + (" -- the first read is silent." if first else ".")]
    L += ["", "## What each site showed", ""]
    for b in log:
        if b.get("error"):
            L += [f"### {b['dev']} -- {cell(b['url'].split('//', 1)[-1], 70)}", f"Not read: {cell(b['error'], 200)}", ""]
            continue
        notes = "" if b["tracker"] in dev_trackers else \
            " -- no developer tracker of its own, so no new-project notices (finds on no-code rows only)"
        L.append(f"### {b['dev']} -- {cell(b['url'].split('//', 1)[-1], 70)}{notes}")
        L.append(f"Pages read: {', '.join(cell(u, 70) for u in b['pages'])}  ")
        named = [x for x in b["links"] if x["mine"]]
        L.append(f"Project pages found: **{len(b['links'])}** -- {len(named)} on your trackers, "
                 f"{len(b['links']) - len(named)} not.")
        if b["links"]:
            L += ["", "| Project page | Link text | On your trackers as |", "|---|---|---|"]
            for x in b["links"][:40]:
                L.append(f"| {cell(urllib.parse.urlsplit(x['url']).path, 70)} | {cell(x['anchor'], 40)} | "
                         f"{cell(x['mine'], 60) or '**not on your trackers**'} |")
            if len(b["links"]) > 40:
                L.append(f"| ... and {len(b['links']) - 40} more | | |")
        elif b.get("others"):
            # No project pages: what its links look like, so the project-page rule can be fitted to it.
            L += ["", f"No address here looks like a project page. Its other links ({len(b['others'])}):", ""]
            L += [f"- {cell(urllib.parse.urlsplit(u).path, 80)} {('-- ' + cell(a, 40)) if a else ''}"
                  for u, a in b["others"][:60]]
        L.append("")
    if problems:
        L += ["## Problems", ""] + [f"- {cell(p, 220)}" for p in problems] + [""]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
