#!/usr/bin/env python3
"""New launches named inside news articles, one developer a day, via Firecrawl.

Her call, 29 Dec 2026 ("Build article check"), after the hand search of
28 Dec found 47 projects the pre-launch watch had missed. The daily watch
searches news by the name of a row already on her list, and Google News gives
it headlines only; most new projects are named further down, in a story about
the developer's results or land bank. On the nine developers tested, headlines
named 5 of the 32 missed projects, and opening the articles through Firecrawl 21.

Each morning (a step of watch-launches.yml, after the developer sites):

1. The developer tracker checked longest ago is searched: news and web
   results together, a year back the first time, then since its last check.
   A developer nothing is written about costs 4 credits, so up to DEVS are
   tried until one has an article to open.
2. Up to OPEN articles that name the developer are opened (1 credit each),
   news outlets first; never social media, portals, PDFs, or an article
   already used.
3. Firecrawl lists the projects in the LISTED fullest (5 credits each).
   A list is a machine's reading, so nothing in it is taken on trust: the
   name must stand in the article's own words, and a GDV, size or date is kept
   only when it stands within NEAR letters of the name.
4. judge() leaves out what is already hers -- a row on any tracker by its
   name, its TEDUH name or a phase of it, or an earlier notice, dismissed ones
   included -- and what is industrial or commercial (Pre-launch is
   homes only), overseas, by a developer with no tracker, finished,
   or only a state. A project of another tracked developer goes to that
   developer's tracker.
5. What is left becomes a purple "Check: new in <tracker>" notice on the
   Pre-launch page: a data/prelaunch_finds.csv line with no project. Her
   Accept adds a no-code row (apply_prelaunch_resolutions.py), Dismiss drops
   it for good. A project with no name yet is written her way, "Senawang
   (Lagenda site)", and only when the article gives a figure or a date for it.

Nothing here ever writes projects.csv.

Credits: about 18 a day. The month's count and the cap (800, under
Firecrawl's free 1,000) are shared with watch_firecrawl.py, and SITE_DAILY
credits a day are kept back for that step, so articles never cost it a run.
Without a key unless the FIRECRAWL_API_KEY secret exists, which she sets
herself; the key is never printed. A refusal or a timeout is logged and the
developer is tried again next time; this never fails the run. It writes only
data/prelaunch_finds.csv (appends), an "articles" part in the memory file
data/prelaunch_firecrawl.json, and its line in data/prelaunch_runs.csv.

    python scripts/watch_articles.py [--force] [--only maxim,lbs]
    python scripts/watch_articles.py --report FILE --only maxim,lbs [--before OLD.csv]

--report writes nothing but FILE (.github/workflows/articles-watch-test.yml).
With --before it also says what each project would have been on an older
projects.csv, from the same credits.
"""
import argparse, csv, os, re, sys, unicodedata
from collections import Counter
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply_prelaunch_resolutions as APR   # noqa: E402 - how a notice's name is read back
import find_new_launches as N               # noqa: E402 - what to call each developer in a search
import watch_firecrawl as F                 # noqa: E402 - Firecrawl, its credit count and memory
import watch_prelaunch as W                 # noqa: E402

DEVS = 3                # developers tried in a run, until one has an article to open
OPEN = 4                # articles opened for a developer
LISTED = 2              # of those, the fullest, whose projects Firecrawl lists
SITE_DAILY = 8          # credits a day kept back for watch_firecrawl.py (about 15 every 2 days)
ENOUGH = 20             # credits that must be left to start a developer
BUDGET = 420            # seconds; the workflow step's hard limit is 8 minutes
STALE = 400             # days: the search dated a 2021 story 2026, the page itself did not
NEAR = 300              # letters either side of a name in which its figures must stand
OLD_YEARS = 3           # a TEDUH permit older than this = an existing township, not a launch
MARK, RUN_LABEL = "articles", "News articles by developer (one a day, via Firecrawl)"
INDEX = os.path.join(W.ROOT, "data", "projects_index.csv")
DAILY = os.path.join(W.ROOT, "data", "teduh_daily.csv")

WORDS = " new launches upcoming projects GDV land"
SKIP = re.compile(r"(?i)facebook\.|instagram\.|tiktok\.|youtube\.|linkedin\.|threads\.|//(?:www\.)?x\.com/|\.pdf(?:$|\?)|"
                  r"propertyguru\.|iproperty\.|mudah\.|gradmalaysia\.|jobstreet\.|wikipedia\.|"
                  r"/(?:category|tag|author|page)/|/news/?$")          # a list of stories, not one
OUTLETS = {"theedgemalaysia.com": "The Edge Malaysia", "edgeprop.my": "EdgeProp", "thestar.com.my": "The Star",
           "starproperty.my": "StarProperty", "nst.com.my": "New Straits Times", "malaymail.com": "Malay Mail",
           "bernama.com": "Bernama", "themalaysianreserve.com": "The Malaysian Reserve",
           "freemalaysiatoday.com": "Free Malaysia Today", "thesun.my": "The Sun",
           "businesstoday.com.my": "Business Today", "focusmalaysia.my": "Focus Malaysia",
           "bharian.com.my": "Berita Harian", "klsescreener.com": "KLSE Screener"}

FIELDS = ("name", "developer", "place", "type", "status", "launch", "gdv", "size", "units")
SCHEMA = {"type": "object", "properties": {"projects": {"type": "array", "items": {
    "type": "object", "properties": {k: {"type": "string"} for k in FIELDS}}}}}
PROMPT = ("List every property project, township, industrial park or development site in Malaysia that this article says "
          "a developer plans, will launch, has just launched or has bought land for. Use the article's own words and leave "
          "a field empty when the article does not say. name is the project's own marketing name; when the article gives "
          "none, describe it in its words, such as 'upcoming township in Kulai'. place is the town and state. type is "
          "residential, commercial, industrial or mixed. status is planned, launched, under construction or completed. "
          "launch is when it was or will be launched. size is the land area. units is the number of homes or units.")


# ---------------------------------------------------------------- names

ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}
SHORT = [("seksyen", "section"), ("eco business park", "ebp"), ("bandar bukit raja", "bbr"), ("bukit bintang city centre", "bbcc")]
# Left out when names are compared: "Pangsapuri Kita Sejati" is KITA Sejati.
FILLER = F.NAME_FILLER | {"pangsapuri", "perkhidmatan", "kondominium", "condominium", "condominiums", "condo",
                          "serviced", "service", "apartment", "apartments", "residency", "taman", "malaysia"}
# A phase or a tower of a project is that project: TEDUH gives a new phase its
# own code, and the developer watch reports that the day it appears.
PART = re.compile(r"(?i)\b(?:phase|fasa|tower|block|blok|parcel|zone)\s+(?:\d+\w?|[ivx]+|[a-z])\b")
# Words of a description, not of a name: "Upcoming landed residential
# development", "Taman U-Thant Site". A name that opens or ends with one of
# these has no marketing name yet.
DESCRIBES = {"upcoming", "new", "proposed", "planned", "future", "project", "projects", "development", "developments",
             "township", "townships", "site", "sites", "land", "lands", "parcel", "parcels", "plot", "redevelopment",
             "launch", "launches", "unnamed"}
KIND = DESCRIBES | FILLER | set(
    "a an and of in on for to its with next first second third residential commercial industrial mixed use landed strata "
    "high rise highrise low luxury premium affordable mass market freehold leasehold integrated boutique launch launches "
    "service homes home house houses housing terrace terraced terraces semi detached bungalow bungalows villa villas tower "
    "towers block blocks units unit shop shops shoplot shoplots retail office offices hotel business logistics hub soho "
    "sohos acre acres storey double single building scheme jv joint venture component jalan jln transit oriented tod "
    "park parks parklot qtp quick turnaround".split())
STATEWIDE = set("johor kedah kelantan melaka malacca negeri negri sembilan pahang perak perlis penang pulau pinang sabah "
                "sarawak selangor terengganu kuala lumpur kl wp wilayah persekutuan putrajaya labuan klang valley greater "
                "malaysia peninsular peninsula northern southern central eastern western region part iskandar "
                "north south east west coast".split()) - {"putrajaya"}
# Left out of a site's place, as the article describes it: "Upcoming landed
# homes in Taman Melawati" is Taman Melawati, "Corus Hotel site" is Corus Hotel.
GLUE = KIND - {"taman", "jalan", "jln", "hotel", "tower", "towers", "park", "parks", "hub", "office", "offices"}
# "Mixed project with GDV of RM1.3 billion", "project comprising a hotel ...".
ABROAD = re.compile(r"(?i)\b(?:hai ?phong|binh duong|vung tau|da nang|cambodia|phnom penh|thailand|phuket|"
                    r"philippines|manila|new zealand|auckland|adelaide|canberra|dubai|macquarie|shanghai|beijing|taiwan)\b")
TALE = re.compile(r"(?i)\s(?:with|comprising|consisting|featuring|worth|valued|including)\s.*$")
RUNNING = re.compile(r"(?i)under construction|ongoing|on-going|mature|existing|established")
SERVICED = re.compile(r"(?i)\bserviced? (?:apartment|residence|suite)|\bso[hvf]o\b")
FINISHED = re.compile(r"(?i)complet|topped|topping|handed|vacant|delivered|sold[- ]out")


def straight(s):
    return (s or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')


def fold(s):
    """Accents off, letter for letter: La Lumi\u00e9re is her La Lumiere."""
    return "".join(c if c < "\x80" else unicodedata.normalize("NFKD", c)[:1] or c for c in s)


def words(s):
    """Every word, lower case, a Roman numeral as its figure (M Tiara II = M Tiara 2)."""
    t = " ".join(re.sub(r"[^a-z0-9]+", " ", fold(straight(s)).lower()).split())
    for a, b in SHORT:
        t = re.sub(rf"\b{a}\b", b, t)
    return [ROMAN.get(w, w) for w in t.split()]


def key(name, drop=()):
    """The words that tell this project apart: its phase or tower, the kind of
    home and the developer's own name left out ("SkyWorld Pearlmont" and
    PEARLMONT RESIDENCES are both ['pearlmont'])."""
    bare = PART.sub(" ", straight(name))
    k = [w for w in words(bare) if w not in FILLER]
    k = k or [w for w in words(name) if w not in FILLER]
    for d in drop:
        n = len(d)
        k = next((k[:i] + k[i + n:] for i in range(len(k) - n + 1) if k[i:i + n] == d and len(k) > n), k)
    return k


def core(name):
    """The name before its place: 'Lyna @ Eco Ardence', 'Seiras at Batu Kawan'."""
    n = re.sub(r"\(.*?\)", " ", straight(name))
    return re.split(r"\s*@\s*|\s+at\s+|,\s|\s+in\s+", n, maxsplit=1)[0].strip() or n.strip()


def inside(a, b):
    """Whether the words of a stand in b, together and in order."""
    return bool(a) and any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1))


EARLIER = "an earlier notice, "


class Hers:
    """What she already has: every row by every name it goes by, and the
    earlier notices from any source, dismissed ones too."""

    def __init__(self, rows, finds, index, daily):
        self.rows = rows
        self.reg = {}       # name -> TEDUH's registrations of it
        for i in index:
            self.reg.setdefault(tuple(key(core(i["projek_nama"]))), []).append(i)
        self.label = {p["tracker"]: (p.get("tracker_label") or "").strip() or p["tracker"] for p in rows}
        self.devs = [t for t in dict.fromkeys(p["tracker"] for p in rows) if t not in W.AREA_WORDS]
        self.places = W.read_places()
        self.towns = {tuple(words(i["daerah"])) for i in index if len((i.get("daerah") or "").strip()) > 2}
        reg = {}            # code -> the names TEDUH has for it
        for i in index:
            reg.setdefault(i["kod_projek"], set()).add(i["projek_nama"])
        for r in daily:
            for c in (r.get("code") or "").split(","):
                if r.get("teduh_name"):
                    reg.setdefault(c.strip(), set()).add(r["teduh_name"])
        self.named, self.sites, self.spv = [], [], {}
        for p in rows:
            t, n = p["tracker"], " ".join(p["project"].split())
            codes = [c.strip() for c in (p.get("code") or "").split(",") if c.strip()]
            self.spv.setdefault(t, set()).update(c.split("-")[0] for c in codes)
            if W.site_named(n):
                if not W.not_homes(n):
                    self.site(t, n, p)
                continue
            variants = [n] + [x for a in re.findall(r"\((.*?)\)", n) for x in re.split(r"\s*[/+]\s*|,\s", a)]
            for c in codes:
                variants += reg.get(c, ())
            self.add(t, n, variants)
            if t not in W.AREA_WORDS:       # where it is: "@ Kulai", prelaunch_places.csv
                self.sites += [(t, n, words(a), "coded" if codes else "no code") for a in W.place_of(p, self.places) if words(a)]
        for f in finds:
            if not (f.get("project") or "").strip() and f.get("tracker"):
                n = APR.name_from_note(f.get("note") or "")[0]
                if n and W.site_named(n):
                    if not W.not_homes(n):
                        self.site(f["tracker"], n, None)
                elif n:
                    self.add(f["tracker"], n, [n], EARLIER)

    def said(self, t):
        """How the news writes this developer, in the names watch_prelaunch uses."""
        return N.NEWS_NAMES[t][1] if t in N.NEWS_NAMES else [self.label.get(t, t)]

    def dev_words(self, t):
        return sorted({tuple(words(x)) for x in self.said(t) + [self.label.get(t, t)]}, key=len, reverse=True)

    def add(self, t, shown, variants, how=""):
        drop = [list(d) for d in self.dev_words(t)] if t not in W.AREA_WORDS else []
        for v in variants:
            for part in {v, *re.split(r"\s*\+\s*", v)}:
                k = key(core(part), drop)
                if k and not all(w in KIND or w.isdigit() for w in k):
                    self.named.append((t, how + shown, k, [w for w in words(part) if w not in FILLER]))

    def site(self, t, n, row):
        """'Taman Desa (Maxim site)': a place, matched as one."""
        at = {tuple(w for w in words(W.simple(n)) if w not in KIND)}
        at |= {tuple(words(a)) for a in W.place_of(row or {"tracker": t, "project": n}, self.places)}
        self.sites += [(t, n, list(a), "notice" if row is None else "site") for a in at if a and not all(w.isdigit() for w in a)]

    def project(self, t, name, place=""):
        """Her row this name is, or ''. The same name on any tracker (a single
        word only on the developer's own or an area sheet: Scientex and Mah
        Sing both have a Jasmine); a longer name that opens with hers, unless
        what follows is a number ("M Aurora 2" is new) or hers is one word and
        what follows is more than a kind or a place ("Meria Commercial Hub" is
        Meria, "Sejati by the Lake" is not Sejati Residences); or a shorter
        one that stands in hers (Meridin East)."""
        drop = [list(d) for d in self.dev_words(t)]
        k = key(core(name), drop)
        while len(k) > 1 and k[-1] in DESCRIBES:
            k = k[:-1]
        if not k:
            return ""
        # A name prelaunch_places.csv gives a row: The Reserva is Sherwood Residence.
        also = next((n for rt, n, a, _ in self.sites if rt == t and len(a) > 1 and [w for w in a if w not in FILLER] == k), "")
        if also and words(name) != words(place):
            return also
        there = set(words(place))
        for rt, shown, rk, whole in self.named:
            own = rt == t
            near = own or rt in W.AREA_WORDS
            if (k == rk or "".join(k) == "".join(rk)) and (len(k) > 1 or near):
                return shown
            if k[-1] == "1" and k[:-1] == rk and own:
                return shown
            if len(rk) < len(k) and k[:len(rk)] == rk and (len(rk) > 1 or (own and len(rk[0]) >= 4)):
                rest = k[len(rk):]
                if not any(w.isdigit() and w != "1" for w in rest) and (
                        len(rk) > 1 or all(w in KIND or w in whole or w in there or w in ("commercial", "hub") for w in rest)):
                    return shown
            if own and inside(k, whole) and (len(k) > 1 or len(k[0]) >= 4):
                return shown
        return ""

    def at(self, t, place, kinds):
        """This developer's rows for this place, of these kinds: "site" (a row
        with no name yet), "notice" (an earlier notice of one), "no code" or
        "coded"."""
        p = words(place)
        return list(dict.fromkeys(shown for rt, shown, w, kind in self.sites if rt == t and kind in kinds
                                  and (inside(w, p) or inside([x for x in p if x not in FILLER], w))))

    def stands_for(self, t, place):
        """Her row that already is this unnamed site, or ''. Its own name or
        TEDUH's says the developer and the place and nothing else (Taman
        Lagenda Senawang; Iris is TEDUH's "Scientex Jawi"); the place is a township
        her row is in ("land at Meridin East", Allamanda @ Meridin East), not
        a whole district; or a row with no code yet is in exactly this place.
        A row with a code in the same place is only named in the notice, for
        her to judge, and her industrial rows never stand for homes."""
        trim = lambda x: [w for w in words(x) if w not in FILLER]
        p, town = trim(place), tuple(words(place)) in self.towns
        dev = {x for d in self.dev_words(t) for x in d}
        for rt, shown, _, whole in self.named if p else ():
            if rt == t and inside(p, whole) and all(w in p or w in dev or w in KIND for w in whole):
                return shown
        for r in self.rows if p else ():
            n = " ".join(r["project"].split())
            if r["tracker"] != t or W.site_named(n) or W.not_homes(n):
                continue
            if not town and trim(re.sub(r"\(.*?\)", " ", n.partition("@")[2])) == p:
                return n
            if not town and not (r.get("code") or "").strip() and any(
                    rt == t and shown == n and [w for w in a if w not in FILLER] == p for rt, shown, a, _ in self.sites):
                return n
        return ""

    def around(self, t, place):
        """Her rows for the township a new name is in, TEDUH's names counted:
        Aurora II at Setia Bayuemas may be one of her Setia Bayuemas rows."""
        p = words(place)
        return self.at(t, place, ("no code",)) + [
            shown for rt, shown, k, _ in self.named if rt == t and len(k) > 1 and inside(k, p)] + [
            n for rt, n, w, kind in self.sites if rt == t and kind == "coded" and tuple(w) not in self.towns and inside(w, p)]

    def beside(self, t, near):
        """A row of hers with no code yet whose place the article names next to
        a description that says only "Kuala Lumpur"."""
        near = words(near)
        coded = {n for rt, n, _, kind in self.sites if rt == t and kind == "coded"}
        return next((n for rt, n, a, kind in self.sites if rt == t and n not in coded and tuple(a) not in self.towns
                     and not all(w in STATEWIDE or w in KIND for w in a) and inside(a, near)), "")

    def township(self, name, old):
        """The year TEDUH first gave this name a permit, when one company has
        three phases or more under it and that was long ago: Horizon Hills."""
        k = key(core(name))
        if len(k) < 2:
            return ""
        by = {}
        for n, found in self.reg.items():
            if inside(k, list(n)):
                for i in found:
                    by.setdefault(i["kod_pemaju"], []).append(i["permit_mula"] or "9999")
        return next((min(v)[:4] for v in by.values() if len(v) >= 3 and min(v) < old), "")

    def teduh(self, t, name):
        """TEDUH's registrations of exactly this name, the developer's own first."""
        dev = self.dev_words(t)
        bare = tuple(key(core(name)))
        k = tuple(key(core(name), [list(d) for d in dev]))
        if len(bare) < 2:
            return [], False
        # The name as given, without the developer's name, or with it in front. One
        # word and a number is too common to count for another company: Aurora 2.
        same = [i for n in dict.fromkeys([bare, k] + [d + k for d in dev]) if len(n) > 1 for i in self.reg.get(n, ())]
        mine = [i for i in same if i["kod_pemaju"] in self.spv.get(t, ())
                or any(inside(list(d), words(i["nama_pemaju"])) for d in dev)]
        return (mine, True) if mine else (same if sum(not w.isdigit() for w in bare) > 1 else [], False)


# ---------------------------------------------------------------- one project from a list

def norm_text(md):
    """The article's words: links and pictures taken out of the Markdown."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md or "")
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_#>`|\\]+", " ", straight(t))
    return re.sub(r"[ \t]+", " ", t)


def spots(text, phrase):
    """Where a phrase stands in the text, punctuation and spacing aside."""
    w = re.findall(r"[a-z0-9]+", fold(straight(phrase)).lower())
    if not w:
        return []
    return [(m.start(), m.end()) for m in
            re.finditer(r"(?<![a-z0-9])" + r"[^a-z0-9]{1,3}".join(map(re.escape, w)) + r"(?![a-z0-9])", fold(text).lower())]


def nearby(value, text, where):
    """A figure or a date, only when its numbers (or, with none, its words)
    stand close to the project's name in the article."""
    v = re.sub(r"\s+", " ", straight(value)).replace(";", ",").strip(" .,-")
    if not v or len(v) > 60:
        return ""
    plain = lambda x: re.sub(r"(?<=\d),(?=\d{3})", "", x)        # 2,922 = 2922
    around = plain(" ".join(text[max(0, a - NEAR):b + NEAR] for a, b in where).lower())
    need = re.findall(r"\d[\d.,]*\d|\d", plain(v)) or [v.lower()]
    return v if all(re.search(r"(?<![\d.])" + re.escape(x) + r"(?![\d]|[.,]\d)", around) for x in need) else ""


def sentence(text, where, units):
    """The article's own sentence about it, short. Left out when it carries a
    count of units that is not this project's: Accept would read it as hers."""
    a, b = where[0]
    start = max([i + len(x) for x in (". ", "\n", "? ", "! ") for i in [text.rfind(x, 0, a)] if i >= 0] or [0])
    ends = [e for e in (text.find(x, b) for x in (". ", "\n", "? ", "! ")) if e >= 0]
    s = re.sub(r"\s+", " ", text[start:min(ends) if ends else len(text)]).strip()
    if len(s) > 230:
        lo = max(0, s.lower().find(re.sub(r"\s+", " ", text[a:b]).lower()) - 90)
        cut = s[lo:lo + 220]
        cut = cut.split(" ", 1)[1] if lo and " " in cut else cut
        s = ("..." if lo else "") + (cut if s.endswith(cut) else cut.rsplit(" ", 1)[0] + "...")
    s = s.replace(";", ",").replace(" -- ", " - ").replace('"', "'")
    figures = {u.replace(",", "") for u in re.findall(r"\b(\d[\d,]{1,6})\s+units\b", s)}
    return "" if figures - {units} else s


def tidy(name):
    return re.sub(r"\s+", " ", re.sub(r"[;:|()\[\]\"]+", " ", straight(name))).strip(" -,.")


def alone(text, t, hers):
    """A story about this developer and no other she tracks."""
    low = text.lower()
    return sum(low.count(s.lower()) for s in hers.said(t)) >= 3 and \
        not any(names_dev(low, hers.said(o)) for o in hers.devs if o != t)


def judge(g, swept, text, hers, today, title=""):
    """(tracker, what is said of it, note): the note is '' when it is not a
    notice, and then the second says why."""
    g = {k: re.sub(r"\s+", " ", str(g.get(k) or "")).strip() for k in FIELDS}
    g = {k: "" if v.lower() in ("-", "n/a", "none", "null", "not stated", "not specified", "unknown") else v
         for k, v in g.items()}
    name, place = tidy(g["name"]), straight(g["place"])
    if not name and not place:
        return swept, "no name and no place", ""
    if (N.OVERSEAS.search(f"{name} {place}") or ABROAD.search(f"{name} {place}")) and not N.AT_HOME.search(place):
        return swept, "overseas", ""

    # Homes only (her call, 29 Dec 2026). Suites and serviced apartments stand on
    # commercial land, and lists call them commercial: those are homes.
    kind = g["type"].lower()
    kind = kind if kind in ("residential", "commercial", "industrial", "mixed") else ""
    if kind == "commercial" and (W.HOMES.search(name) or any(
            SERVICED.search(text[max(0, a - NEAR // 2):b + NEAR // 2]) for a, b in spots(text, name))):
        kind = "homes on commercial title"
    if kind in ("commercial", "industrial") or (not kind and W.trade(name)):
        return swept, "industrial or commercial", ""

    # Whose it is: the developer the list gives, else the one searched for when
    # the article names it close by (checked below, once the place is known).
    who = " ".join(words(g["developer"]))
    order = [swept] + [t for t in hers.devs if t != swept]
    if who:
        t = next((t for t in order if any(re.search(rf"\b{re.escape(' '.join(words(s)))}\b", who) for s in hers.said(t))), "")
        if not t and re.search(r"\bsdn\b", who) and alone(text, swept, hers):
            t = swept                   # the company set up for it: Versione WKND Sdn Bhd is EcoWorld's
        if not t:
            return swept, f"another developer ({g['developer'][:40]})", ""
    else:
        t = swept

    # No marketing name yet: a description, or only a town.
    w = words(name)
    dev = {x for d in hers.dev_words(t) for x in d}
    plain = lambda ws: all(x in KIND or x in dev or x.isdigit() or x in STATEWIDE for x in ws)
    told = bool(name) and name[0].islower() and w[0] in KIND | DESCRIBES        # "mixed-use project comprising ..."
    nameless = (told or w[:1] == [] or w[0] in DESCRIBES or w[-1] in DESCRIBES or tuple(w) in hers.towns
                or plain(w) or plain(words(core(name)))         # "Residential project in Subang Jaya"
                or words(core(name))[-1:][0] in DESCRIBES)      # "Aetas project in Taman U-Thant"
    first = re.split(r",|\bin\b", place)[0].strip()
    if nameless:
        short = TALE.sub("", name)
        at = re.search(r"(?i)\s(?:in|at|@)\s+(.+)$", short)
        left = [x for x in re.findall(r"[\w'\u2019-]+", at.group(1) if at else short)
                if (x[0].isupper() or x[0].isdigit()) and not all(y in GLUE or y in dev or y.isdigit() for y in words(x))]
        named = [y for x in left for y in words(x) if y not in KIND and y not in STATEWIDE]
        spot = " ".join(left) if named else first
        spot = tidy(spot)
        where = spots(text, spot)
        if not spot or all(y in STATEWIDE or y in KIND for y in words(spot)):
            # Only "Kuala Lumpur": a row of hers the article places beside it, or
            # else, for the city alone, worth a look when the land is given.
            where = spots(text, name)
            known = hers.beside(t, " ".join(text[max(0, a - NEAR):b + NEAR] for a, b in where)) if where else ""
            if known:
                return t, f"yours: {known}", ""
            if not re.search(r"(?i)\bkuala lumpur\b|\bkl\b", place) or not where or not nearby(g["size"], text, where):
                return t, "no name, and no place closer than the state", ""
            spot = "Kuala Lumpur"
        if not where:
            return t, "the place is not in the article's own words", ""
        known = next(iter(hers.at(t, spot, ("site", "notice"))), "") or hers.stands_for(t, spot)
        if known:
            return t, f"yours: {known}", ""
        head = f"{spot} ({hers.label[t]} site)"
        same = hers.at(t, spot, ("no code", "coded")) or hers.at(t, place, ("no code",))
        hint = f"you already have '{same[0]}' there: check it is not the same" if same else ""
    else:
        where = spots(text, name) or spots(text, core(name))
        if not where:
            return t, "the name is not in the article's own words", ""
        known = hers.project(t, name, place)
        # A shop or factory project she turned down ("... (commercial)") does not
        # hide homes that open there later under the same name.
        if known and not (known.startswith(EARLIER) and W.not_homes(known) and kind in ("residential", "homes on commercial title")):
            return t, f"yours: {known}", ""
        head = name[:APR.NAME_MAX - 16].strip()
        # A row waiting for its name, or a no-code one, in the same place. A name
        # that says no more than such a row does is that row (Corus Hotel).
        spots_of, others = hers.at(t, f"{name} {place}", ("site",)), hers.around(t, f"{name} {place}")
        own = {x for x in w if x not in KIND and x not in dev and not x.isdigit()}
        known = next((n for n in spots_of + hers.at(t, f"{name} {place}", ("notice",)) if own and own <= set(words(n))), "")
        if known:
            return t, f"yours: {known}", ""
        hint = (f"may be your row '{spots_of[0]}', now with a name -- if so, dismiss this and rename that row" if spots_of else
                f"you already have '{others[0]}' there: check it is not the same" if others else "")

    if not who:
        close = " ".join(text[max(0, a - NEAR):b + NEAR] for a, b in where).lower()
        if not names_dev(close, hers.said(t)) and not alone(text, t, hers):
            return t, "no developer given", ""
    kind = kind or "type not stated"
    figures = {k: nearby(g[k], text, where) for k in ("launch", "gdv", "size", "units")}
    if nameless and not any(figures.values()) and not set(w) & {"upcoming", "proposed", "planned", "future", "new"}:
        return t, "only a place, with no figure or date", ""

    units = "".join(re.findall(r"\d+", (re.findall(r"\d[\d,]*", figures["units"]) or [""])[0]))
    if not nameless and not any(figures.values()):
        # An existing township is named in every results story, a launch with more.
        if RUNNING.search(g["status"]) and not hers.teduh(t, name)[0]:
            return t, f"already being built, nothing new said ({g['status'][:30]})", ""
        if kind == "mixed" and not re.search(r"(?i)plan|launch|upcoming|propos", g["status"]):
            return t, "only named, nothing new said", ""
    facts = [place if not nameless or place != spot else "", kind]
    facts += [f"launch: {figures['launch']}" if figures["launch"] else "",
              "GDV " + re.sub(r"(?i)\b(?:potential|estimated)?\s*(?:gdv|gross development value)(?:\s+of)?\b", "",
                              figures["gdv"]).strip() if figures["gdv"] else "",
              figures["size"], f"{int(units):,} units" if units else ""]
    old = (today - timedelta(days=365 * OLD_YEARS)).isoformat()
    reg, mine = hers.teduh(t, name) if not nameless else ([], False)
    # "Completed" is the machine's reading, and it said so of M Astra, whose
    # permit was a year old: a recent permit of that name on TEDUH outweighs it.
    if FINISHED.search(g["status"]) and not any((i["permit_mula"] or "") >= old for i in reg):
        return t, f"finished ({g['status'][:30]})", ""
    if not nameless:
        since = "" if mine else hers.township(name, old)
        if since:
            return t, f"a township on TEDUH since {since}", ""
        if mine and any((i["permit_mula"] or "9999") < old for i in reg):
            return t, f"on TEDUH since {min(i['permit_mula'] for i in reg if i['permit_mula'])[:4]}", ""
        reg = [i for i in reg if mine or (i["permit_mula"] or "") >= old]
        for i in reg[:3]:
            homes = f", {int(i['unit']):,} " + ("units" if mine or len(reg) == 1 else "homes") if (i["unit"] or "0") != "0" else ""
            facts.append(f"on TEDUH as {i['kod_projek']} {i['projek_nama']} ({i['nama_pemaju']}{homes})")
    facts += [hint.replace(" -- ", ", ")]
    say = sentence(text, where, units)
    facts.append(f"The article: \"{say}\"" if say and words(say) != words(title) else "")
    note = f"{head} ({hers.label[t]}) -- " + "; ".join(x.replace(";", ",") for x in facts if x)
    return t, "new", note


# ---------------------------------------------------------------- Firecrawl

def used(fc, j, least):
    """Credits an answer says it cost, added to the run's count."""
    d = (j.get("data") if isinstance(j, dict) else None) or {}
    n = j.get("creditsUsed") if isinstance(j, dict) else None
    if n is None and isinstance(d, dict):
        n = d.get("creditsUsed") or (d.get("metadata") or {}).get("creditsUsed")
    n = n if isinstance(n, (int, float)) else least
    fc.credits += n
    return n


def search(fc, q, since):
    """([{url, title, snippet, date}], error). News results first."""
    tbs = "qdr:y" if since is None else f"cdr:1,cd_min:{since:%m/%d/%Y},cd_max:{date.today():%m/%d/%Y}"
    body = {"query": q, "limit": 10, "country": "MY", "sources": ["news", "web"], "tbs": tbs}
    st, j, _ = fc.post("search", body, wait=90)
    if st == 400 and since is not None:         # the dates refused: a year, less what was read
        st, j, _ = fc.post("search", dict(body, tbs="qdr:y"), wait=90)
    if st != 200:
        return None, f"{st or 'no answer'}: {F.message(j)}"
    used(fc, j, 4)
    d = j.get("data") or {}
    out, seen = [], set()
    for r in [r for k in ("news", "web") for r in (d.get(k) or [])] if isinstance(d, dict) else d:
        url = (r.get("url") or "").strip()
        if url and F.key_of(url) not in seen:
            seen.add(F.key_of(url))
            out.append({"url": url, "title": r.get("title") or "", "date": r.get("date") or "",
                        "snippet": r.get("description") or r.get("snippet") or ""})
    return out, ""


def scrape(fc, url, formats, least):
    """(data, error)"""
    st, j, _ = fc.post("scrape", {"url": url, "formats": formats, "location": {"country": "MY"}, "timeout": 60000}, wait=120)
    d = (j.get("data") if isinstance(j, dict) else None) or {}
    if st != 200:
        return {}, f"{st or 'no answer'}: {F.message(j)}"
    used(fc, j, least)
    code = str((d.get("metadata") or {}).get("statusCode") or "")
    return d, f"the site answered {code}" if code.isdigit() and int(code) >= 400 else ""


def outlet(url):
    host = W.site_of(url)
    return next((v for k, v in OUTLETS.items() if host == k or host.endswith("." + k)), host)


def names_dev(text, said):
    return any(re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", text) for s in said)


def pick(results, said, read):
    """[(result, why it is not opened or '')], the ones to open first: news
    outlets, then a headline about launches or land; the same story copied by
    a second site once."""
    out = []
    titles = {tuple(words(r["title"])[:6]) for r in results if F.key_of(r["url"]) in read}
    for i, r in enumerate(results):
        blob = straight(f"{r['title']} {r['snippet']} {r['url']}").lower()
        t = tuple(words(r["title"])[:6])
        why = ("social, portal or PDF" if SKIP.search(r["url"]) else
               "already used" if F.key_of(r["url"]) in read else
               "does not name the developer" if not names_dev(blob, said) else
               "same story as another" if t in titles else "")
        if not why:
            titles.add(t)
        score = 2 * (outlet(r["url"]) in OUTLETS.values()) + bool(N.LAUNCH.search(r["title"]))
        out.append((bool(why), -score, i, r, why))
    return [(r, why) for _, _, _, r, why in sorted(out, key=lambda x: x[:3])]


def dated(meta, r):
    for k in ("publishedTime", "article:published_time", "datePublished", "publishedDate", "dc.date"):
        v = meta.get(k)
        v = v[0] if isinstance(v, list) and v else v
        m = re.match(r"\d{4}-\d\d-\d\d", str(v or ""))
        if m:
            return m.group()
    m = re.search(r"/(20\d\d)/(\d\d)/(\d\d)/", r["url"])
    if m:
        return "-".join(m.groups())
    m = re.match(r"(\d+) days? ago", r["date"])          # the search's own date: "1 day ago", "2 Mar 2026"
    if m:
        return (date.today() - timedelta(days=int(m.group(1)))).isoformat()
    m = re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]{2})[a-z]* (20\d\d)", r["date"])
    mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{m.group(3)}-{mon.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}" if m and m.group(2) in mon else ""


def sweep(fc, t, hers, read, since, today):
    """One developer: the block for the report, its articles' projects, and
    whether it was seen through (a refusal part-way is not)."""
    ask, said, vague = N.NEWS_NAMES.get(t) or ([hers.label[t]], [hers.label[t]], True)
    q = ask[0] + (" Malaysia" if vague else "") + WORDS
    results, err = search(fc, q, since)
    block = {"t": t, "q": q, "error": err, "results": [], "projects": [], "opened": 0, "done": False}
    if results is None:
        return block
    pages, old, lost = [], [], False
    for r, why in pick(results, said, read):
        if not why and len(pages) < OPEN and not lost:
            d, err = scrape(fc, r["url"], ["markdown"], 1)
            text = norm_text(d.get("markdown"))
            lost = bool(fc.stopped) or err.startswith("429")
            told = dated(d.get("metadata") or {}, r)
            why = err or ("" if names_dev(text.lower(), said) else "the article does not name the developer")
            if not why and told and told < (today - timedelta(days=STALE)).isoformat():
                why = f"an old story ({told})"
                old.append(r["url"])
            if not why:
                # The fullest: most figures of a launch, by how much it is about this developer.
                full = (len(re.findall(r"(?i)\bgdv\b|gross development value|\bacres?\b|\blaunch", text))
                        * min(5, sum(text.lower().count(s.lower()) for s in said)))
                pages.append({"r": r, "text": text, "full": full, "date": told})
                why = f"opened, {len(text)} characters, {full} points"
        block["results"].append((r, why or "not opened"))
    block["opened"] = len(pages)
    for p in sorted(pages, key=lambda p: -p["full"])[:LISTED]:
        if not p["full"] or lost:
            break
        d, err = scrape(fc, p["r"]["url"], [{"type": "json", "schema": SCHEMA, "prompt": PROMPT}], 5)
        got = d.get("json") if isinstance(d.get("json"), dict) else {}
        got = [g for g in got.get("projects") or [] if isinstance(g, dict)]
        lost = bool(fc.stopped) or err.startswith("429")
        block["projects"].append({**p, "error": err, "got": got})
    block["done"] = not lost
    # Used: listed, or with nothing about a launch in it. The rest may be listed next time.
    block["used"] = old + [p["r"]["url"] for p in pages if not p["full"]] + \
                    [p["r"]["url"] for p in block["projects"] if not p["error"]]
    return block


def notices(block, hers, today):
    """Finds lines from a developer's lists. Each new one is remembered in
    `hers`, so a second article naming it adds nothing."""
    out = []
    for p in block["projects"]:
        p["said"] = []
        title = re.sub(r"\s+", " ", straight(p["r"]["title"])).replace(";", ",").replace('"', "'").strip(" .")[:110]
        paper = outlet(p["r"]["url"])
        for g in p["got"]:
            t, why, note = judge(g, block["t"], p["text"], hers, today, p["r"]["title"])
            p["said"].append((t, why, note))
            if not note:
                continue
            note += f"; \"{title}\", {paper}" + (f", {p['date']}" if p["date"] else "")
            name = APR.name_from_note(note)[0]
            if W.site_named(name):
                hers.site(t, name, None)
            else:
                hers.add(t, name, [name], "an earlier notice, ")
            out.append({"seen": today.isoformat(), "tracker": t, "project": "", "source": f"{paper} (via Firecrawl)",
                        "kind": "news", "url": W.clean_url(p["r"]["url"]), "stage": "", "event_date": "", "ad_since": "",
                        "permit": "", "by": "", "ads": "", "price_from": "", "confidence": "possible",
                        "status": "new", "note": note})
    return out


# ---------------------------------------------------------------- main

def read_index():
    return [i for i in W.read(INDEX) if (i.get("projek_nama") or "").strip()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="run even if it already ran today")
    ap.add_argument("--only", default="", help="tracker keys, comma separated, instead of the one checked longest ago")
    ap.add_argument("--report", metavar="FILE", help="search, read and list, write nothing but FILE")
    ap.add_argument("--before", metavar="CSV", help="with --report: judge on this older projects.csv too")
    ap.add_argument("--since", type=int, metavar="DAYS", help="with --report: search this many days, as a later check does")
    ap.add_argument("--budget", type=int, default=BUDGET)
    args = ap.parse_args(argv)
    report, today = bool(args.report), date.today()        # UTC, like every pre-launch script's "seen"
    month = today.strftime("%Y-%m")

    mem = F.load_memory()
    art = mem.setdefault("articles", {})
    swept, read = art.setdefault("swept", {}), art.setdefault("read", {})
    if not report and not args.force and art.get("last_run") == today.isoformat():
        print("Articles: already run today. Nothing asked.")
        return
    spent = mem["credits"].get(month, 0)
    month_end = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    left = F.MONTH_CAP - spent - SITE_DAILY * ((month_end - today).days - 1)
    if not report and left < ENOUGH:
        print(f"Articles: {spent:g} credits used this month and the rest is kept for the developer sites. Nothing asked.")
        return

    rows, finds, index, daily = W.read(W.PROJECTS), W.read(W.FINDS), read_index(), W.read(DAILY)
    hers = Hers(rows, finds, index, daily)
    size = Counter(p["tracker"] for p in rows)
    if args.only:
        order = [t for t in args.only.split(",") if t in hers.devs]
    else:       # longest ago first; never checked: the biggest trackers first
        order = sorted(hers.devs, key=lambda t: (swept.get(t, ""), -size[t], t))
    fc = F.Firecrawl(args.budget, cap=None if report else left)
    how = "with the FIRECRAWL_API_KEY secret" if fc.key else "without a key (keyless)"
    print(f"Articles: asked {how}" + ("" if report else
          f"; {spent:g} credits used this month, {left:g} left for articles"), flush=True)

    blocks, new_rows = [], []
    for t in order if args.only else order[:DEVS]:
        if not report and left - fc.credits < ENOUGH:
            break
        since = date.fromisoformat(swept[t]) - timedelta(days=7) if swept.get(t) and not report else \
            today - timedelta(days=args.since) if args.since else None
        before = fc.credits
        b = sweep(fc, t, hers, {} if report else read, since, today)
        b["credits"], b["since"] = fc.credits - before, since
        b["new"] = notices(b, hers, today)
        blocks.append(b)
        new_rows += b["new"]
        print(f"  {hers.label[t]}: {b['opened']} articles opened, {sum(len(p['got']) for p in b['projects'])} projects "
              f"listed, {len(b['new'])} new, {b['credits']:g} credits" + (f" -- {b['error']}" if b["error"] else ""), flush=True)
        for r in b["new"]:
            print(f"    new in {hers.label[r['tracker']]}: {r['note'][:150]}")
        for p in b["projects"]:         # and what it left out, so a wrong skip can be seen in the log
            for g, (_, why, note) in zip(p["got"], p["said"]):
                if not note:
                    print(f"    left out: {str(g.get('name') or g.get('place') or '-')[:60]} -- {why}")
        if b["done"] and not report:
            swept[t] = today.isoformat()
        read.update({F.key_of(u): today.isoformat() for u in b.get("used", [])})
        if fc.stopped or not b["done"] or (b["opened"] and not args.only):
            break

    if report:
        write_report(args, fc, blocks, hers, finds, index, daily, today)
        return
    keep = (today - timedelta(days=430)).isoformat()
    art["read"] = {k: d for k, d in read.items() if d >= keep}
    art["last_run"] = today.isoformat()
    mem["credits"][month] = spent + fc.credits
    F.save_memory(mem, today)
    names = ", ".join(hers.label[b["t"]] for b in blocks if b["done"]) or "none finished"
    F.mark_run(f"{names}: {sum(b['opened'] for b in blocks)} articles opened, {fc.credits:g} credits "
               f"({mem['credits'][month]:g} this month), {len(new_rows)} to check", MARK, RUN_LABEL)
    if new_rows:
        with open(W.FINDS, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=W.FIELDS)
            for r in new_rows:
                w.writerow(r)


def write_report(args, fc, blocks, hers, finds, index, daily, today):
    def cell(x, n=140):
        return re.sub(r"\s+", " ", str(x or "")).replace("|", "/")[:n]
    then = Hers(W.read(args.before), [], index, daily) if args.before else None
    L = [f"# New launches inside news articles -- report only ({today.isoformat()})", "",
         f"Nothing was written. {'With' if fc.key else 'Without'} a key; {fc.calls} requests, {fc.credits:g} credits.", "",
         f"**{sum(len(b['new']) for b in blocks)} would be put on the Pre-launch page to check.**", ""]
    for b in blocks:
        L += [f"## {hers.label[b['t']]}", "",
              f"Search `{b['q']}`" + (f", since {b['since']}" if b["since"] else ", a year back")
              + f": {len(b['results'])} results, {b['credits']:g} credits" + (f" -- **{cell(b['error'])}**" if b["error"] else ""), ""]
        L += [f"- *{cell(why, 60)}* -- {cell(r['title'], 100)} ({cell(r['date'], 20) or 'no date'}) {r['url']}" for r, why in b["results"]]
        L.append("")
        for p in b["projects"]:
            L += [f"**{cell(p['r']['title'])}**, {outlet(p['r']['url'])}, {p['date'] or 'no date'}"
                  + (f" -- {cell(p['error'])}" if p["error"] else ""), "",
                  "| Project | Developer | Place | Type / status | Launch / GDV / size / units | Today" +
                  (" | Before" if then else "") + " |", "|---" * (7 if then else 6) + "|"]
            for g, (t, why, note) in zip(p["got"], p["said"]):
                x = [cell(g.get("name"), 50) or "-", cell(g.get("developer"), 30), cell(g.get("place"), 40),
                     cell(f"{g.get('type') or '-'} / {g.get('status') or '-'}", 40),
                     cell(" / ".join(g.get(k) or "-" for k in ("launch", "gdv", "size", "units")), 90),
                     "**NEW**" if note else cell(why, 80)]
                if then:
                    _, was, n = judge(g, b["t"], p["text"], then, today)
                    x.append("**NEW**" if n else cell(was, 80))
                    if n and not note:
                        p.setdefault("then", []).append(n)
                L.append("| " + " | ".join(x) + " |")
            L.append("")
            L += [f"- would have been a notice before: {cell(n, 420)}" for n in p.get("then", [])] + [""]
        L += [f"- **Check: new in {hers.label[r['tracker']]}** -- {cell(r['note'], 900)}" for r in b["new"]] + [""]
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"report -> {args.report}")


if __name__ == "__main__":
    main()
