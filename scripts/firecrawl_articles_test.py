#!/usr/bin/env python3
"""Can Firecrawl find launches named inside news articles? REPORT ONLY.

  python3 scripts/firecrawl_articles_test.py --report out.md

Her question, 28 Dec 2026: Firecrawl already reads some developer sites for
the Pre-launch page, so why not the articles too? The headline check
(find_new_launches.py) named 5 of the 32 projects these nine developers had
that the watch missed; Crawl4AI, which opened the articles, named 20. This puts
the same nine developers, with the same search words, through Firecrawl:

1. one web search a developer, the last year (two for Lagenda and Radium, as
   Crawl4AI had);
2. open up to PAGES results that name the developer, and look for the missed
   projects in the text. Every match is printed with the words around it,
   because a place name on its own proves nothing;
3. ask Firecrawl itself to list the projects in the two fullest articles, to
   see whether a script could make the list with nobody reading.

The first run (28 Dec 2026) matched 17 of 32, 14 of them real, and was refused
(429, the free tier's speed limit) after 56 requests. --again gives the five
developers it found nothing for a second go: news results as well as web ones,
PDFs opened (first 15 pages), a shorter search too, and no lists.

It writes the report and nothing else. It spends at most CAP credits.
"""
import argparse, os, re, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import find_new_launches as N
import watch_firecrawl as F
import watch_prelaunch as W

PAGES, LISTED, CAP, BUDGET = 8, 2, 330, 1500
WORDS = " new launches upcoming projects GDV land"
SKIP = re.compile(r"(?i)facebook\.|instagram\.|tiktok\.|youtube\.|linkedin\.|threads\.|\.pdf(?:$|\?)|"
                  r"propertyguru\.|iproperty\.|mudah\.")

# tracker -> (searches, {her missed project: the words that would name it})
TEST = {
    "maxim": (["Maxim Global Berhad" + WORDS],
              {"Taman Desa": r"taman desa", "Bandar Dato' Onn": r"\bonn\b", "Mentakab": r"mentakab",
               "Subang Jaya": r"subang jaya", "Alam Damai": r"alam damai"}),
    "mahsing": (["Mah Sing" + WORDS],
                {"M Araya": r"m araya", "M Legasi 2": r"m legasi 2|legasi 2", "M Tiara II": r"m tiara (?:ii|2)",
                 "MS Industrial Park Phase 2": r"ms industrial park", "Corus Hotel": r"corus",
                 "M Cora": r"m cora\b", "M Hana": r"m hana\b"}),
    "ecoworld": (["EcoWorld Malaysia" + WORDS],
                 {"WKND": r"wknd|larkin", "Lyna": r"\blyna\b", "EBP 8": r"ebp ?(?:8|viii)|business park (?:8|viii)",
                  "IBTEC South": r"ibtec|ebp ?(?:9|ix)\b|business park (?:9|ix)\b"}),
    "paramount": (["Paramount Property" + WORDS],
                  {"Batu Kawan": r"batu kawan", "U-Thant villas": r"u-?thant", "Putrajaya": r"putrajaya"}),
    "avaland": (["Avaland" + WORDS],
                {"Aetas Taman U-Thant": r"u-?thant", "Artisan": r"\bartisan\b", "Meria": r"\bmeria\b",
                 "Jalan Putra": r"jalan putra\b"}),
    "lagenda": (["Lagenda Properties" + WORDS, '"Lagenda Properties" to launch township GDV 2027'],
                {"Senawang": r"senawang", "Sungai Petani": r"sungai petani"}),
    "simedarby": (["Sime Darby Property" + WORDS],
                  {"Kulai township": r"kulai", "BBR North": r"bbr north|kuala selangor"}),
    "skyworld": (["SkyWorld Development" + WORDS],
                 {"Mont Kiara": r"mont.?\s?kiara", "Batu Caves": r"batu caves", "SkyAwani 7": r"skyawani (?:7|vii)"}),
    "radium": (["Radium Development" + WORDS, '"Radium Development" to launch project GDV 2027'],
               {"Cheras Velodrome": r"velodrome", "OUG": r"\boug\b|overseas union"}),
}
AGAIN = {"ecoworld": "EcoWorld", "paramount": "Paramount Property", "simedarby": "Sime Darby Property",
         "skyworld": "SkyWorld", "radium": "Radium Development"}
SCHEMA = {"type": "object", "properties": {"projects": {"type": "array", "items": {"type": "object", "properties": {
    k: {"type": "string"} for k in ("name", "developer", "place", "type", "launch", "gdv")}}}}}
PROMPT = ("List every property project, township, industrial park or development site in Malaysia that this article says "
          "a developer plans, will launch, has just launched or has bought land for. Use the article's own words; leave a "
          "field empty when the article does not say. type is residential, commercial, industrial or mixed.")


def used(fc, j):
    """Credits the answer says it cost, added to the run's count."""
    d = (j.get("data") if isinstance(j, dict) else None) or {}
    n = j.get("creditsUsed") if isinstance(j, dict) else None
    if n is None and isinstance(d, dict):
        n = d.get("creditsUsed") or (d.get("metadata") or {}).get("creditsUsed")
    fc.credits += n if isinstance(n, (int, float)) else 0
    return n


def search(fc, q, sources=("web",)):
    """([{url, title, description}], credits, error, was the year limit kept?)"""
    body = {"query": q, "limit": 10, "country": "MY", "sources": list(sources), "tbs": "qdr:y"}
    st, j, _ = fc.post("search", body, wait=90)
    year = True
    if st == 400:
        year = False
        st, j, _ = fc.post("search", {"query": q, "limit": 10}, wait=90)
    n = used(fc, j)
    d = (j.get("data") if isinstance(j, dict) else None) or {}
    web = [r for k in sources for r in d.get(k) or []] if isinstance(d, dict) else d or []
    return web, n, "" if st == 200 else f"{st or 'no answer'}: {F.message(j)}", year


def read(fc, url, formats):
    """(data, credits, error)"""
    body = {"url": url, "formats": formats, "location": {"country": "MY"}, "timeout": 60000}
    if re.search(r"(?i)\.pdf(?:$|\?)", url):
        body["parsers"] = [{"type": "pdf", "maxPages": 15}]
    st, j, _ = fc.post("scrape", body, wait=120)
    n = used(fc, j)
    d = (j.get("data") if isinstance(j, dict) else None) or {}
    code = str((d.get("metadata") or {}).get("statusCode") or "")
    if st != 200:
        return d, n, f"{st or 'no answer'}: {F.message(j)}"
    return d, n, f"the site answered {code}" if code.isdigit() and int(code) >= 400 else ""


def around(text, pattern, most=2):
    out = []
    for m in re.finditer(pattern, text, re.I):
        out.append(N.cell(text[max(0, m.start() - 130):m.end() + 130], 330))
        if len(out) == most:
            break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", metavar="FILE", required=True)
    ap.add_argument("--again", action="store_true", help="the five developers the first run found nothing for")
    args = ap.parse_args(argv)
    test, skip, sources, listed = TEST, SKIP, ("web",), LISTED
    if args.again:
        test = {t: ([TEST[t][0][0], f"{n} to launch GDV acres"], TEST[t][1]) for t, n in AGAIN.items()}
        skip, sources, listed = re.compile(SKIP.pattern.replace(r"\.pdf(?:$|\?)|", "")), ("news", "web"), 0
    rows = W.read(W.PROJECTS)
    labels = {p["tracker"]: p["tracker_label"] for p in rows}
    fc = F.Firecrawl(BUDGET, CAP)
    L, table, seen_n, all_n = [], [], 0, 0
    for t, (queries, want) in test.items():
        said = [s.lower() for s in N.NEWS_NAMES[t][1]]
        names, before, pages, hits = N.names_for(rows, t), fc.credits, {}, {}
        L += [f"## {labels[t]}", ""]
        for q in queries:
            web, n, err, year = search(fc, q, sources)
            print(f"{t}: {q!r} -> {len(web)} results, {n} credits {err}", flush=True)
            L += [f"Search `{q}`: {len(web)} results, {n} credits" + ("" if year else ", year limit refused")
                  + (f" -- **{N.cell(err)}**" if err else ""), ""]
            for i, r in enumerate(web, 1):
                url, title = r.get("url") or "", r.get("title") or ""
                snip = f"{title} {r.get('description') or r.get('snippet') or ''}"
                why = "skipped (social, portal or PDF)" if skip.search(url) else \
                      "" if any(s in (snip + " " + url).lower() for s in said) else "does not name the developer"
                for p, rx in want.items():
                    if not why and re.search(rx, snip, re.I):
                        hits.setdefault(p, []).append(("search result", url, around(snip, rx, 1)))
                if not why and url not in pages and len(pages) < PAGES:
                    d, n, err = read(fc, url, ["markdown"])
                    text = re.sub(r"\]\([^)]*\)", "]", d.get("markdown") or "")
                    pages[url] = text
                    for p, rx in want.items():
                        c = around(text, rx)
                        if c:
                            hits.setdefault(p, []).append(("article", url, c))
                    why = err or f"read, {len(text)} characters, {n} credits"
                L.append(f"{i}. {N.cell(title, 110)} -- {url} -- *{N.cell(why or 'not opened', 120)}*")
            L.append("")
        for p in want:
            L.append(f"- **{p}**: " + ("no match" if p not in hits else ""))
            for kind, url, ctx in hits.get(p, [])[:4]:
                L += [f"  - {kind} {url}"] + [f"    - ...{c}..." for c in ctx]
        L.append("")
        # The two fullest articles: most launch figures, most mentions of the developer.
        rank = sorted(pages, key=lambda u: -(len(re.findall(r"(?i)\bgdv\b|gross development value|\bacres?\b", pages[u]))
                                             * min(5, sum(pages[u].lower().count(s) for s in said))))
        for url in [u for u in rank if pages[u]][:listed]:
            d, n, err = read(fc, url, [{"type": "json", "schema": SCHEMA, "prompt": PROMPT}])
            got = (d.get("json") or {}) if isinstance(d.get("json"), dict) else {}
            got = [g for g in got.get("projects") or [] if isinstance(g, dict)]
            L += [f"Firecrawl's own list from {url} ({n} credits)" + (f" -- **{N.cell(err)}**" if err else "") + ":", ""]
            for g in got:
                k = N.tracked_in(g.get("name") or "", names)
                L.append(f"- {N.cell(' / '.join(str(g.get(x) or '-') for x in ('name', 'developer', 'place', 'type', 'launch', 'gdv')), 260)}"
                         f" -- *{'hers: ' + k if k else 'not matched to a row'}*")
            L += ["" if got else "- nothing listed", ""]
        seen_n, all_n = seen_n + len(hits), all_n + len(want)
        table.append(f"| {labels[t]} | {len(want)} | {len(hits)} | {len(pages)} | {fc.credits - before} |")
        if fc.stopped:
            L += [f"**Stopped: {fc.stopped}**", ""]
            break
    top = [f"# Firecrawl on news articles -- report only ({date.today().isoformat()})", "",
           f"Nothing was written. {'With' if fc.key else 'Without'} a key; {fc.calls} requests, {fc.credits} credits.", "",
           f"**{seen_n} of {all_n} matched before checking the words around each match.**", "",
           "| Developer | Missed | Matched | Articles opened | Credits |", "|---|---|---|---|---|"] + table + [""]
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(top + L) + "\n")
    print(f"report: {seen_n} of {all_n} matched, {fc.credits} credits -> {args.report}")


if __name__ == "__main__":
    main()
