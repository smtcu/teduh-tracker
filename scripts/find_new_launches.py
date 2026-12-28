#!/usr/bin/env python3
"""New launches by developer: what the watch would flag. REPORT ONLY.

  python3 scripts/find_new_launches.py --part news  --report out.md
  python3 scripts/find_new_launches.py --part sites --report out.md
  ... --before OLD.csv      # an older projects.csv: how many projects added since would it have found?

Built 28 Dec 2026, her ask after a hand search found 44 projects the pre-launch
watch had missed: the watch searches news by the name of a project already on
her list, never by developer, and passes over a developer page that names no
project of hers. This lists what two new checks would flag. It writes the
report and nothing else; no watch step runs it, and nothing is live until she
has judged the noise.

news   One Google News search a developer tracker (NEWS_NAMES). A story is
       flagged when its HEADLINE names the developer, reads like a launch or a
       land deal, and names no project on her trackers. Google News gives the
       headline only, so a project named only inside a story is not seen.
sites  Every developer site the daily watch reads: pages that could be a
       project's (own_page) and are not on her trackers, with the day the
       daily watch first saw each link. The sites read through Firecrawl
       already make notices (watch_firecrawl.py); their pages come from that
       step's memory, at no credit.
"""
import argparse, collections, json, os, re, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_firecrawl as F
import watch_prelaunch as W

SINCE = "2026-11-24"    # the last sites were put right that day (see prelaunch_seen.json)
DAYS = 60               # how far back the news test looks: about when the watch began (30 Oct 2026)

# tracker -> (names to search for, names a headline uses, ambiguous). The last
# is for a name that is also a fashion house, a film studio or a town:
# "Malaysia" is added to its search.
NEWS_NAMES = {
    "armani": (["Armani Group", "Armani Hallson"], ["Armani"], True),
    "avaland": (["Avaland"], ["Avaland"], False),
    "binastra": (["Binastra Land", "Binastra"], ["Binastra"], False),
    "brdb": (["BRDB"], ["BRDB"], False),
    "chinhin": (["Chin Hin"], ["Chin Hin"], False),
    "cpiland": (["CPI Land"], ["CPI Land"], False),
    "ecoworld": (["EcoWorld", "Eco World"], ["EcoWorld", "Eco World"], False),
    "exsim": (["Exsim"], ["Exsim"], False),
    "gamuda": (["Gamuda Land"], ["Gamuda Land", "Gamuda"], False),
    "hck": (["HCK Capital"], ["HCK"], False),
    "ksl": (["KSL Holdings", "KSL Properties"], ["KSL"], False),
    "lagenda": (["Lagenda Properties"], ["Lagenda"], False),
    "lbs": (["LBS Bina"], ["LBS"], False),
    "magma": (["Magma Group"], ["Magma"], True),
    "mahsing": (["Mah Sing"], ["Mah Sing"], False),
    "majesticgen": (["Majestic Gen"], ["Majestic Gen", "MajesticGen"], False),
    "malton": (["Malton"], ["Malton"], True),
    "maxim": (["Maxim Global"], ["Maxim"], False),
    "mbworld": (["MB World"], ["MB World"], False),
    "myra": (["Myra"], ["Myra"], True),
    "paramount": (["Paramount Property", "Paramount Corp"], ["Paramount"], True),
    "platinumvictory": (["Platinum Victory"], ["Platinum Victory"], False),
    "radium": (["Radium Development"], ["Radium"], False),
    "scientex": (["Scientex"], ["Scientex"], False),
    "setiaawan": (["Setia Awan"], ["Setia Awan"], False),
    "simedarby": (["Sime Darby Property"], ["Sime Darby Property", "Sime Darby", "SimeProp", "Sime Prop"], False),
    "sks": (["SKS Group"], ["SKS"], False),
    "skyworld": (["SkyWorld Development", "SkyWorld"], ["SkyWorld"], False),
    "spsetia": (["S P Setia", "SP Setia"], ["S P Setia", "SP Setia", "S.P. Setia"], False),
    "trinitygroup": (["Trinity Group"], ["Trinity"], True),
    "tslaw": (["TSLAW", "TS Law"], ["TSLAW", "TS Law"], False),
    "uem": (["UEM Sunrise"], ["UEM Sunrise", "UEMS", "UEM"], False),
}
CONTEXT = '(GDV OR township OR launch OR launches OR acres OR "serviced apartments" OR "serviced residences")'

# A headline about something other than a launch. Read before LAUNCH: "wins
# RM300 mil contract for condominium" is Binastra the contractor.
OTHER = re.compile(
    r"(?i)\b(?:net profit|profits?|earnings|revenue|shares?|stocks?|target price|tp|analysts?|dividends?|"
    r"bonus issue|private placement|sukuk|warrants?|rating|bursa|contracts?|sub-?contract|awards?|awarded|accolades?|"
    r"wins|bags|appoint(?:s|ed)?|resigns?|ceo|chairman|director|festive|raya|christmas|cny|marathon|run|charity|"
    r"stakes?|takeover|buyout|shareholders?|vote|adjudication|payment risk|concert|tickets?|sculptures?|museum|"
    r"airways|flights?|hospital|hotel acquisition|softer quarter|scale back|unbilled|record sales|sales (?:reach|hit|record)|"
    r"extends? deadline|delivers|lend|bank|homeowners|tops off|"
    r"donat\w+|scholarships?|csr|solar|data cent(?:re|er)s?|tax|court|suit|lawsuit|financing|loan|"
    r"sales target|\d[\d.,]*\s?(?:bil|mil|bn|b|m|million|billion) (?:in )?sales|(?:property|record|new|higher|annual) sales|"
    r"topp(?:ed|ing)[- ]out|hand(?:s|ed)? over|handover|vacant possession)\b")
LAUNCH = re.compile(
    r"(?i)\b(?:launch\w*|unveil\w*|preview\w*|introduc\w*|debuts?|develop|develops|developing|development|"
    r"redevelop\w*|townships?|gdv|projects?|pipeline|acres?|acre|hectares?|land|landbank|site|phase|parcel|"
    r"residences?|residensi|condos?|condominiums?|apartments?|homes|houses|terraces?|villas?|bungalows?|"
    r"industrial park|business park|shoplots?|shop offices?|hub|jv|joint venture|tie-up|partners?)\b"
    r"|\brm\s?\d[\d.,]*\s?(?:bil|mil|m|b|bn|million|billion)\b")
OVERSEAS = re.compile(r"(?i)\b(?:vietnam|hanoi|ho chi minh|australia\w*|melbourne|sydney|perth|brisbane|london|uk|"
                      r"battersea|singapore|japan|tokyo|bangkok|indonesia|jakarta|india|bengaluru|hong kong)\b")
AT_HOME = re.compile(r"(?i)\b(?:malaysia|klang valley|kuala lumpur|kl|selangor|johor|iskandar|penang|perak|kedah|"
                     r"melaka|negeri sembilan|pahang|putrajaya|cyberjaya)\b")
STOP = {"the", "a", "an", "to", "of", "in", "on", "at", "for", "and", "with", "its", "by", "as", "from", "new"}


# A page on a developer's own site that could be a project. watch_firecrawl.py's
# project_link() wants a project word in the address; 15 of the sites here
# have none (/ecobusinesspark7, /collection/binastra-embassy/, /SapphireGarden/,
# /planters-enclave/the-ambers/), so any page counts that is not the company's
# own business, an article or a list. Fitted 28 Dec 2026 to the sites' real
# addresses (the test run's lists).
COMPANY = re.compile(
    r"(?i)^(?:ir|cny|plc|esg|csr|agm|egm|pdpa|abc|abac)(?:-|\d|$)|(?:^|-)(?:about|aboutus|awards?|accolades?|achievements?|"
    r"announcements?|annual|apdl|articles?|bizopp|audit|author|benefits|blogs?|board|boardroom|book|brochures?|bursa|"
    r"calculator|calendar|campaign|careers?|celebration|certifications?|chairman|charter|christmas|circulars?|clippings?|column|commit\w+|"
    r"communities|community|company|conduct|construction|contact|copyright|corporate|corporation|culture|dialogue|"
    r"directors?|disclaimer|donation|download|educator|e-spa|events?|faqs?|feedback|financials?|food|forgenerations|foundation|founder|"
    r"frequently|gallery|general|healthcare|homeclick|"
    r"giving|governance|greenliving|egreenliving|happenings?|homefest|imunify360|imunify|information|investors?|invest\w*|"
    r"investment|job|join|journey|landacquisition|leaders?|leadership|leasing|licen[cs]es?|loyalty|manage|management|meet|media|meeting|mission|missionvision|"
    r"milestones?|missionhomepossible|naf|news|newsroom|newsletters?|notices?|notification|notis|office|offices|packag\w+|plastics|portcat|promises|"
    r"partners?|permits?|platforms?|policy|policies|portal|positions|press|"
    r"privacy|profiles?|programme|progress|promotions?|purchase|quality|quarter\w*|reference|register|registration|"
    r"recognitions?|reports?|reserved|resources|results?|review|rewards?|scholarships?|sign2secure|sitemap\d*|skyassets|skyproperties|services|share|site-?map|statements?|stock|stories|structure|"
    r"staging|sustainab\w+|synergy|talent|team|terms|testimonials?|thank|values|video|videos|virtual|visit|vision|whistle\w*)(?:-|$)|"
    r"[${%]|itemdataobject|bak$|^(?:who-we-are|malls|raya|land|land-(?:acquisition|proposal)|life-at-.*|"
    r"our-(?:story|promises|business(?:es)?|people|team|founder|leaders|communities|company))$|^raya-|\.html$|\.xml$|\.com$")
ARTICLE = re.compile(r"(?i)(?:^|-)(?:your|that|how|why|what|when|tips|ways|ideas|things|with|marks?|tops?|launches|launching|"
                     r"posts|signs|becomes|acquires?|extends?|records?|wins|collaboration|finding|importance|the-rise)(?:-|$)")
KIND_ONLY = re.compile(r"(?i)^(?:(?:our|all|new|for|high|rise|landed|mixed|current|future|ongoing|completed?|upcoming|latest|"
                       r"overseas|portfolio|collections?|international|northern|klang|valley|malaysia|commercial|industrial|residential|retail|hospitality|hotel|lifestyle|business|park|"
                       r"projects?|propert(?:y|ies)|developments?|launch(?:es)?|phases?|townships?|residences?|sale|rent|collection|"
                       r"location|gallery|home|index|main|v?\d+)(?:-|$))+$")


def own_page(link, sites):
    """A page of the developer's site that could be a project's."""
    u = urllib.parse.urlsplit(link)
    if W.site_of(link) not in sites or (u.query and not u.query.startswith("portfolioCats=")):   # SKS's own links
        return False
    segs = [x.lower() for x in u.path.split("/") if x]
    if not segs or segs[0] in F.LANG or F.FILE_END.search(u.path) or re.search(r"/(?:19|20)\d\d/|/wp-|/files/", u.path):
        return False
    if any(COMPANY.search(x) or F.NOT_PROJECT.search(x) or F.PAST.search(x) for x in segs):
        return False
    last = segs[-1]
    if last in F.STATES or (len(segs) >= 2 and segs[-2] in F.FILTERS) or segs[0] in ("location", "property_category"):
        return False
    return not (KIND_ONLY.search(last) or ARTICLE.search(last) or last.count("-") >= 7)


# ---------------------------------------------------------------- judging a headline

def plain(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("\u2019", "'").replace("'", "")).strip()


def headline(item):
    """Google News writes "Headline - Outlet"."""
    t, via = item["title"].strip(), (item.get("via") or "").strip()
    return t[:-len(via)].rstrip(" -|") if via and t.lower().endswith(via.lower()) else t


def names_for(rows, tracker):
    """[(plain name, her project name)], longest first, for the headline test.
    A row named by its place ("Kulai (new township)") counts by the place:
    the headline has already named the developer. Another tracker's one-word
    names are left out -- Scientex's Jasmine is nobody else's news."""
    out = {}
    for p in rows:
        own = p["tracker"] == tracker
        for v in [p["project"], W.simple(p["project"])] + re.findall(r"\(([^()]*)\)", p["project"]) * (
                not W.site_named(p["project"]) and not W.not_homes(p["project"])):
            for k in {plain(v), F.name_key(v)}:
                if len(k) >= 4 and (own or " " in k) and (own or not W.site_named(p["project"])):
                    out.setdefault(k, p["project"])
    return sorted(out.items(), key=lambda x: -len(x[0]))


def tracked_in(title, names):
    """Her project the headline names, or "". "M Aurora 2" is not M Aurora: a
    number or a phase word straight after the name is a new project."""
    text = " " + plain(title) + " "
    for k, n in names:
        i = text.find(" " + k + " ")
        if i < 0:
            continue
        nxt = text[i + len(k) + 2:].split(" ", 1)[0]
        if nxt and re.fullmatch(r"\d|[2-9]\d?|ii|iii|iv|phase|fasa", nxt):
            continue
        return n
    return ""


def judge(title, said, names):
    """(flag it?, why not)."""
    text = title.lower()
    if not any(W.has(text, s.lower()) for s in said):
        return False, "the headline does not name the developer"
    n = tracked_in(title, names)
    if n:
        return False, "names " + n
    if OVERSEAS.search(title) and not AT_HOME.search(title):
        return False, "overseas"
    if OTHER.search(title):
        return False, "about " + OTHER.search(title).group(0).lower()
    if not LAUNCH.search(title):
        return False, "does not read like a launch"
    return True, ""


def merge(stories, said=()):
    """One entry a story, newest first: another outlet's headline, or a
    follow-up within a fortnight, that shares two telling words (KLOOP and
    Melaka) with it is counted on it."""
    out, common = [], STOP | {w for s in said for w in plain(s).split()}
    for s in sorted(stories, key=lambda s: s["date"] or date.min, reverse=True):
        w = {x for x in plain(s["title"]).split()
             if x not in common and not LAUNCH.fullmatch(x) and not re.fullmatch(r"\d|mil|bil|million|first|malaysia", x)}
        for o in out:
            near = not (s["date"] and o["date"]) or abs((s["date"] - o["date"]).days) <= 14
            if near and len(w & o["words"]) >= 2:
                o["outlets"].add(s["via"])
                o["words"] |= w
                break
        else:
            out.append(dict(s, words=w, outlets={s["via"]}))
    return out


# ---------------------------------------------------------------- report

def cell(s, n=200):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "/").replace("<", "&lt;").strip()[:n]


def added_since(rows, before):
    old = {(p["tracker"], p["project"].strip().upper()) for p in before}
    return [p for p in rows if (p["tracker"], p["project"].strip().upper()) not in old]


def score(added, texts):
    """Which of the projects added since would have been in what was flagged.
    `texts` is [(tracker, flagged text)]."""
    hit = {}
    for p in added:
        ks = [k for k, _ in names_for([p], p["tracker"])]
        for t, x in texts:
            if t == p["tracker"] and any(f" {k} " in f" {plain(x)} " for k in ks):
                hit.setdefault((p["tracker"], p["project"]), x)
    return hit


def score_lines(added, hit, what):
    if not added:
        return []
    L = [f"## Would it have found today's projects?", "",
         f"Tested against the list from before they were added. {what} names **{len(hit)} of {len(added)}**.", ""]
    L += [f"- {cell(p)} ({t}): {cell(x, 140)}" for (t, p), x in hit.items()] + [""]
    return L


def part_news(rows, labels, old, added, fetch):
    today, flagged, dropped, blocks, asked, past = date.today(), [], collections.Counter(), [], 0, []
    for t in sorted(labels, key=lambda t: labels[t].lower()):
        if t not in NEWS_NAMES:
            continue
        ask, said, vague = NEWS_NAMES[t]
        q = "(" + " OR ".join(f'"{a}"' for a in ask) + ") " + CONTEXT + (" Malaysia" if vague else "")
        url = W.gnews(q, recent=False)
        xml = fetch.get(url.replace("&hl=", urllib.parse.quote_plus(f" when:{DAYS}d") + "&hl="), "Google News " + labels[t])
        if any(p["tracker"] == t for p in added):
            # Scored over a year, on the list from before: most of the projects
            # were in the news long before the window the list below covers.
            year = fetch.get(url.replace("&hl=", urllib.parse.quote_plus(" when:1y") + "&hl="), "a year of " + labels[t])
            was = names_for(old, t)
            past += [(t, headline(i)) for i in W.rss_items(year or "") if judge(headline(i), said, was)[0]]
        if xml is None:
            blocks.append((t, None, [], 0))
            continue
        asked += 1
        items = W.rss_items(xml)
        names, keep, drop = names_for(rows, t), [], []
        for it in items:
            title = headline(it)
            ok, why = judge(title, said, names)
            s = {"title": title, "url": it["url"], "date": it["date"], "via": it["via"], "why": why}
            (keep if ok else drop).append(s)
            if not ok:
                dropped["names a project you track" if why.startswith("names ") else
                        "about something else" if why.startswith("about ") else why] += 1
        keep = merge(keep, said)
        flagged += [(t, s) for s in keep]
        blocks.append((t, keep, drop, len(items)))
    week = sum(1 for _, s in flagged if s["date"] and s["date"] >= today - timedelta(days=7))
    month = sum(1 for _, s in flagged if s["date"] and s["date"] >= today - timedelta(days=30))
    L = [f"# New launches in the news, by developer -- report only ({today.isoformat()})", "",
         f"Nothing was written. {asked} of {len([t for t in labels if t in NEWS_NAMES])} developers searched, "
         f"last {DAYS} days, {sum(b[3] for b in blocks)} stories read.", "",
         f"**{len(flagged)} would be flagged: {week} in the last 7 days, {month} in the last 30.**", "",
         "Left out: " + "; ".join(f"{n} {w}" for w, n in dropped.most_common()) + ".", ""]
    L += score_lines(added, score(added, past), "Over a year of news, a flagged headline")
    L += ["## Would be flagged", ""]
    for t, keep, _, n in blocks:
        if keep is None:
            L += [f"### {labels[t]}: search failed", ""]
        elif keep:
            L += [f"### {labels[t]} ({len(keep)})", ""]
            for s in keep:
                more = f" (+{len(s['outlets']) - 1} more)" if len(s["outlets"]) > 1 else ""
                L.append(f"- {s['date'] or 'no date'} -- [{cell(s['title']).replace('[', '(').replace(']', ')')}]({s['url']}) "
                         f"-- {cell(s['via'], 40)}{more}")
            L.append("")
    quiet = [labels[t] for t, keep, _, _ in blocks if keep == []]
    L += ["Nothing to flag: " + (", ".join(quiet) or "none") + ".", ""]
    L += ["## Left out, to check the rule", ""]
    for t, _, drop, _ in blocks:
        named = [s for s in drop if not s["why"].startswith("the headline does not")]
        if named:
            L += [f"<details><summary>{labels[t]} ({len(named)})</summary>", ""]
            L += [f"- {s['date']} -- {cell(s['title'])} -- *{cell(s['why'], 60)}*" for s in named[:40]] + ["", "</details>", ""]
    return L, f"{len(flagged)} stories would be flagged, {week} in the last 7 days"


def part_sites(rows, labels, old, added, fetch):
    today, names = date.today(), F.tracked_names(rows)
    first = {}
    for path in (W.SEEN, F.MEMORY):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for u, d in json.load(fh).get("links", {}).items():
                    full = u if "//" in u else "https://" + u
                    k = F.key_of(full)
                    first[k] = min((d, full), first.get(k, (d, full)))
    todo = collections.OrderedDict()        # one site is read by one worker, one request at a time
    for s in W.read(W.SOURCES):
        t, probe = (s.get("tracker") or "").strip(), (s.get("probe") or "").lower()
        if s["kind"] not in ("developer", "sitemap") or t not in labels:
            continue            # no tracker of its own (Sunway, OSK, Titijaya, Shang Height): nowhere to show a notice
        if F.MARK in probe or not any(w in probe for w in W.SKIP_WORDS):
            todo.setdefault((t, W.site_of(s["url"])), []).append(s)

    def read_site(item):
        (t, site), rows_ = item
        b = {"t": t, "dev": rows_[0]["developer"], "site": site, "fc": F.MARK in rows_[0]["probe"].lower(),
             "links": {}, "failed": False}
        sites = {site}
        if b["fc"]:
            b["links"] = {u: "" for k, (_, u) in first.items() if k.split("/", 1)[0] == site}
        for s in [] if b["fc"] else rows_:
            url, one = s["url"], W.Fetcher(fetch.budget)
            page = one.get(url, f"{s['kind']} {s['developer']}")
            if page is None:
                b["failed"] = b["failed"] or s["kind"] == "developer"
            else:
                base = one.final.get(url, url)
                sites |= {W.site_of(base)}
                found = [(u.strip(), "") for u in re.findall(r"(?is)<loc>\s*(.*?)\s*</loc>", page)] \
                    if s["kind"] == "sitemap" else W.links_of(page, base)
                for lp in W.listing_pages(found, sites) if s["kind"] == "developer" else []:
                    sub = one.get(lp, f"listing {s['developer']} {urllib.parse.urlsplit(lp).path}")
                    found += W.links_of(sub, one.final.get(lp, lp)) if sub is not None else []
                for u, a in found:
                    b["links"][u] = b["links"].get(u) or a
            fetch.errors += one.errors
            fetch.skipped += one.skipped
        b["sites"], b["new"], b["mine"], seen = sites, [], 0, set()
        for u, a in b["links"].items():
            k = F.key_of(u)
            if k in seen or not own_page(u, sites):
                continue
            seen.add(k)
            if F.tracked_as(a, u, names, t):
                b["mine"] += 1
            else:
                b["new"].append({"url": u, "name": F.name_of(a, u), "first": first.get(k, ("",))[0]})
        # The first day the watch read this site, and any day it met more than
        # REDESIGN pages of it (a new design), would have been silent.
        days = collections.Counter(x["first"] for x in b["new"])
        start = min((d for k, (d, _) in first.items() if k.split("/", 1)[0] == site), default="")
        for x in b["new"]:
            x["notice"] = bool(start) and x["first"] > max(start, SINCE) and days[x["first"]] <= F.REDESIGN and not b["fc"]
        return b

    with ThreadPoolExecutor(6) as pool:
        blocks = list(pool.map(read_site, todo.items()))
    for b in blocks:
        b["failed"] = b["failed"] and not b["links"]
    ok = [b for b in blocks if not b.get("failed")]
    new = [(b["t"], x) for b in ok for x in b["new"]]
    late = [(t, x) for t, x in new if x["notice"]]
    L = [f"# Project pages on developers' own sites -- report only ({today.isoformat()})", "",
         f"Nothing was written. {len(ok)} sites, {len(new) + sum(b['mine'] for b in ok)} project pages: "
         f"{sum(b['mine'] for b in ok)} on your trackers, **{len(new)} not**.", "",
         f"**{len(late)} of those appeared since 24 Nov 2026 and would have been notices.** The rest were there when "
         "the watch first read the site: once live, those stay silent, so this is the time to look through them.", ""]
    L += [f"- {x['first']} -- {labels[t]}: [{cell(x['name'], 70)}]({x['url']})" for t, x in
          sorted(late, key=lambda z: z[1]["first"], reverse=True)] + [""]
    was = F.tracked_names(old)
    then = [(b["t"], F.name_of(a, u) + " " + W.slug_words(u)) for b in ok for u, a in b["links"].items()
            if own_page(u, b["sites"]) and not F.tracked_as(a, u, was, b["t"])]
    L += score_lines(added, score(added, then),
                     "A project page not on your trackers")
    L += ["## Not on your trackers, by developer", ""]
    for b in ok:
        if b["new"]:
            L += [f"<details><summary>{b['dev']}{' (from the Firecrawl memory)' if b['fc'] else ''}: "
                  f"{len(b['new'])} not on your trackers, {b['mine']} are</summary>", ""]
            L += [f"- [{cell(x['name'] or x['url'], 70)}]({x['url']}) -- first seen {x['first'] or 'today'}"
                  for x in sorted(b["new"], key=lambda x: x["first"], reverse=True)[:80]] + ["", "</details>", ""]
        elif b["mine"]:
            L += [f"{b['dev']}: {b['mine']} project pages, all on your trackers.", ""]
    none = [b["dev"] for b in ok if not b["new"] and not b["mine"]]
    if none:
        L += ["No project page to be found on (the site builds its list in the browser, or keeps it a level deeper): "
              + ", ".join(none) + ".", ""]
    bad = [b["dev"] for b in blocks if b.get("failed")]
    if bad:
        L += ["Not read today: " + ", ".join(bad) + ".", ""]
    return L, f"{len(new)} project pages not on the trackers, {len(late)} of them new since 24 Nov"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["news", "sites"], required=True)
    ap.add_argument("--report", metavar="FILE", required=True)
    ap.add_argument("--before", metavar="CSV", help="an older projects.csv: would the projects added since have been found?")
    ap.add_argument("--budget", type=int, default=480)
    args = ap.parse_args(argv)
    now = W.read(W.PROJECTS)
    old = W.read(args.before) if args.before else now
    added = added_since(now, old)
    labels = {p["tracker"]: p["tracker_label"] for p in now if p["tracker"] not in W.AREA_WORDS}
    fetch = W.Fetcher(args.budget)
    L, line = (part_news if args.part == "news" else part_sites)(now, labels, old, added, fetch)
    if fetch.errors or fetch.skipped:
        L += ["## Problems", ""] + [f"- {cell(e)}" for e in fetch.errors] + \
             [f"- skipped (time budget): {cell(s)}" for s in fetch.skipped] + [""]
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"report: {line}; {len(fetch.errors)} errors -> {args.report}")


if __name__ == "__main__":
    main()
