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
sites  Every developer site the daily watch reads: project pages that are not
       on her trackers, with the day the daily watch first saw each link. The
       rules are watch_firecrawl.py's, which already make notices for the
       sites read through Firecrawl; for those the pages come from that step's
       memory, at no credit.
"""
import argparse, collections, json, os, re, sys, urllib.parse
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_firecrawl as F
import watch_prelaunch as W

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
                      r"battersea|singapore|japan|tokyo|bangkok|indonesia|jakarta)\b")
AT_HOME = re.compile(r"(?i)\b(?:malaysia|klang valley|kuala lumpur|kl|selangor|johor|iskandar|penang|perak|kedah|"
                     r"melaka|negeri sembilan|pahang|putrajaya|cyberjaya)\b")
STOP = {"the", "a", "an", "to", "of", "in", "on", "at", "for", "and", "with", "its", "by", "as", "from", "new"}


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


def merge(stories):
    """One entry a story: outlets that carry the same one are counted on it."""
    out = []
    for s in sorted(stories, key=lambda s: s["date"] or date.min, reverse=True):
        w = set(plain(s["title"]).split()) - STOP
        for o in out:
            near = not (s["date"] and o["date"]) or abs((s["date"] - o["date"]).days) <= 10
            if near and len(w & o["words"]) >= 0.5 * min(len(w), len(o["words"])):
                o["outlets"].add(s["via"])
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


def part_news(rows, labels, added, fetch):
    today, flagged, dropped, blocks, asked = date.today(), [], collections.Counter(), [], 0
    for t in sorted(labels, key=lambda t: labels[t].lower()):
        if t not in NEWS_NAMES:
            continue
        ask, said, vague = NEWS_NAMES[t]
        q = "(" + " OR ".join(f'"{a}"' for a in ask) + ") " + CONTEXT + (" Malaysia" if vague else "")
        xml = fetch.get(W.gnews(q, recent=False).replace("&hl=", urllib.parse.quote_plus(f" when:{DAYS}d") + "&hl="),
                        "Google News " + labels[t])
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
        keep = merge(keep)
        flagged += [(t, s) for s in keep]
        blocks.append((t, keep, drop, len(items)))
    week = sum(1 for _, s in flagged if s["date"] and s["date"] >= today - timedelta(days=7))
    month = sum(1 for _, s in flagged if s["date"] and s["date"] >= today - timedelta(days=30))
    L = [f"# New launches in the news, by developer -- report only ({today.isoformat()})", "",
         f"Nothing was written. {asked} of {len([t for t in labels if t in NEWS_NAMES])} developers searched, "
         f"last {DAYS} days, {sum(b[3] for b in blocks)} stories read.", "",
         f"**{len(flagged)} would be flagged: {week} in the last 7 days, {month} in the last 30.**", "",
         "Left out: " + "; ".join(f"{n} {w}" for w, n in dropped.most_common()) + ".", ""]
    L += score_lines(added, score(added, [(t, s["title"]) for t, s in flagged]), "A flagged headline")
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


def part_sites(rows, labels, added, fetch):
    today, names = date.today(), F.tracked_names(rows)
    first = {}
    for path in (W.SEEN, F.MEMORY):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for u, d in json.load(fh).get("links", {}).items():
                    k = F.key_of(u if "//" in u else "https://" + u)
                    first[k] = min(d, first.get(k, d))
    blocks = []
    for s in W.read(W.SOURCES):
        t, probe = (s.get("tracker") or "").strip(), (s.get("probe") or "").lower()
        if s["kind"] not in ("developer", "sitemap") or t not in labels:
            continue            # no tracker of its own (Sunway, OSK, Titijaya, Shang Height): nowhere to show a notice
        via_fc = F.MARK in probe
        if not via_fc and any(w in probe for w in W.SKIP_WORDS):
            continue
        url, links, front_keys, flat = s["url"], {}, set(), False
        if via_fc:
            if any(b["site"] == W.site_of(url) for b in blocks):
                continue
            sites = {W.site_of(url)}
            for k in first:
                if k.split("/", 1)[0] in sites:
                    links["https://" + k] = ""
        else:
            page = fetch.get(url, f"{s['kind']} {s['developer']}")
            if page is None:
                blocks.append({"t": t, "dev": s["developer"], "site": W.site_of(url), "failed": True})
                continue
            base = fetch.final.get(url, url)
            sites = {W.site_of(url), W.site_of(base)}
            if s["kind"] == "sitemap":
                links = {u.strip(): "" for u in re.findall(r"(?is)<loc>\s*(.*?)\s*</loc>", page)}
            else:
                front = W.links_of(page, base)
                front_keys, on_list = {F.key_of(u) for u, _ in front}, []
                for lp in W.listing_pages(front, sites):
                    sub = fetch.get(lp, f"listing {s['developer']} {urllib.parse.urlsplit(lp).path}")
                    if sub is not None:
                        on_list += W.links_of(sub, fetch.final.get(lp, lp))
                for u, a in front + on_list:
                    links[u] = links.get(u) or a
                flat = bool(on_list) and not any(F.project_link(u, sites) for u in links)
        new, mine, seen = [], 0, set()
        for u, a in links.items():
            k = F.key_of(u)
            if k in seen or not (F.project_link(u, sites) or
                                 (flat and k not in front_keys and F.project_link(u, sites, flat=True))):
                continue
            seen.add(k)
            if F.tracked_as(a, u, names, t):
                mine += 1
            else:
                new.append({"url": u, "name": F.name_of(a, u), "first": first.get(k, "")})
        # A day on which the watch met more than REDESIGN pages of one site is
        # a first read or a new design, which would be silent.
        days = collections.Counter(x["first"] for x in new)
        for x in new:
            x["notice"] = bool(x["first"]) and x["first"] > "2026-11-24" and days[x["first"]] <= F.REDESIGN \
                and not via_fc
        # The site's other addresses, to fit the rule to a site whose project
        # pages it does not recognise (Binastra's /collection/...).
        others = sorted({urllib.parse.urlsplit(u).path for u in links
                         if W.site_of(u) in sites and F.key_of(u) not in seen})
        blocks.append({"t": t, "dev": s["developer"], "site": W.site_of(url), "fc": via_fc,
                       "new": new, "mine": mine, "others": others})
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
    L += score_lines(added, score(added, [(t, x["name"] + " " + W.slug_words(x["url"])) for t, x in new]),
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
        if not b["new"] and not b["mine"] or len(b["others"]) > 3 * (len(b["new"]) + b["mine"]):
            L += [f"<details><summary>{b['dev']}: {len(b['others'])} other addresses the rule does not take for "
                  "projects</summary>", ""] + [f"- {cell(u, 90)}" for u in b["others"][:60]] + ["", "</details>", ""]
    bad = [b["dev"] for b in blocks if b.get("failed")]
    if bad:
        L += ["Not read today: " + ", ".join(bad) + ".", ""]
    return L, f"{len(new)} project pages not on the trackers, {len(late)} of them new since 24 Nov"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["news", "sites"], required=True)
    ap.add_argument("--report", metavar="FILE", required=True)
    ap.add_argument("--before", metavar="CSV", help="an older projects.csv to test against")
    ap.add_argument("--budget", type=int, default=480)
    args = ap.parse_args(argv)
    now = W.read(W.PROJECTS)
    rows = W.read(args.before) if args.before else now
    added = added_since(now, rows) if args.before else []
    labels = {p["tracker"]: p["tracker_label"] for p in now if p["tracker"] not in W.AREA_WORDS}
    fetch = W.Fetcher(args.budget)
    L, line = (part_news if args.part == "news" else part_sites)(rows, labels, added, fetch)
    if fetch.errors or fetch.skipped:
        L += ["## Problems", ""] + [f"- {cell(e)}" for e in fetch.errors] + \
             [f"- skipped (time budget): {cell(s)}" for s in fetch.skipped] + [""]
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"report: {line}; {len(fetch.errors)} errors -> {args.report}")


if __name__ == "__main__":
    main()
