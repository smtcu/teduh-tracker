#!/usr/bin/env python3
"""Firecrawl test run -- asks, reports, writes nothing else.

Her question, 21 Dec 2026: can Firecrawl Cloud (firecrawl.dev) reach what the
pre-launch watch cannot? One run of this answers it on the run's Summary page,
beside what the watch gets on its own. It is a test, not a watch step:
nothing here is committed and nothing in data/ is touched.

1. Developer pages. The prelaunch_sources.csv developer rows the daily run
   skips (its own test: "blocked", "browser only", "laptop" or "untested" in
   the probe note) plus Mah Sing and Titijaya, which GitHub has been refused
   (403) since 9 and 21 Dec 2026 although they are marked ok. Each page is
   asked twice: the way the watch asks (watch_prelaunch.Fetcher, from
   GitHub) and through Firecrawl. A page counts as really read only when it
   names at least one of her projects for that developer -- a "Just a
   moment..." check page that answers 200 names none.
2. Web search for four no-code rows (Selayang Mulia, Majestic PD Township,
   The Eclipse, Ukay Spring) with the words the watch's news search uses,
   Malaysia only, no date limit. Each result is marked known (its address is
   already in prelaunch_finds.csv or prelaunch_pages.csv) or new, with the
   watch's own ticks and Strong / Possible / Weak (watch_prelaunch.ticks_for).

Firecrawl is asked without a key -- its keyless free tier, 1,000 credits a
month, rate-limited per address, which may refuse a data centre's address --
unless a FIRECRAWL_API_KEY secret exists, which she would set herself in
GitHub; the key is never printed. One credit a page, two per ten search
results: about 20 credits a run. If Firecrawl refuses outright (no key
accepted, no credits left), nothing more is asked and the report says why.

    python scripts/firecrawl_test.py --report report.md [--raw raw.json]
"""
import argparse, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_prelaunch as W   # noqa: E402 - the watch's own fetching, names and ticks

API = "https://api.firecrawl.dev/v2/"
SKIP_WORDS = ("blocked", "browser only", "laptop", "untested")   # the daily run's skip test
EXTRA = ("Mah Sing", "Titijaya")        # marked ok, but refused from GitHub since Dec 2026
AREA_TRACKERS = ("seputeh", "status13", "johor", "ukay")
SEARCH_ROWS = [("cpiland", "Selayang Mulia"), ("majesticgen", "Majestic PD Township*"),
               ("johor", "The Eclipse"), ("ukay", "Ukay Spring")]
CHECK_PAGE = re.compile(r"just a moment|attention required|access denied|verify you are human|"
                        r"checking your browser|enable javascript and cookies|captcha|"
                        r"request blocked|cloudflare ray id|403 forbidden", re.I)
NAV_WORDS = re.compile(r"(?i)/(?:about|contact|career|news|media|investor|privacy|terms|"
                       r"sustainability|faq|login|search|tag|category|wp-)")
PAUSE = 2.0             # seconds between Firecrawl requests
BUDGET = 1080           # seconds; the workflow's hard limit is 25 minutes
MYT = timezone(timedelta(hours=8))


class Firecrawl:
    def __init__(self, budget):
        self.key = (os.environ.get("FIRECRAWL_API_KEY") or "").strip()
        self.start, self.budget = time.time(), budget
        self.calls, self.credits = 0, 0
        self.stopped = ""       # why nothing more is asked, once Firecrawl refuses outright

    def post(self, path, body, wait):
        """(HTTP status or None, JSON answer, seconds). Waits out a 429 twice."""
        if self.stopped:
            return None, {"error": "not asked -- " + self.stopped}, 0
        if time.time() - self.start > self.budget:
            return None, {"error": "not asked -- the run's time budget was spent"}, 0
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


def message(j):
    if not isinstance(j, dict):
        return str(j)[:300]
    parts = [str(j.get(k)) for k in ("error", "message", "code") if j.get(k)]
    return " / ".join(parts)[:300] or json.dumps(j)[:300]


KEEP_QUERY = {"id", "p", "fbid", "story_fbid", "v"}    # query keys that name a page, not a view of it


def norm(url):
    """An address for known-or-new: no scheme, www, end slash, or view options
    (askhenry.site/project/ukay-spring?lang=ms is the saved page)."""
    u = urllib.parse.urlsplit(W.clean_url(url))
    q = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(u.query) if k in KEEP_QUERY])
    return (W.site_of(url) + u.path.rstrip("/") + ("?" + q if q else "")).lower()


def plain_words(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (s or "").lower())).strip()


def headlines(finds):
    """News finds are kept as Google News links, so an article the watch has
    can only be matched by its headline: the note's text before '; dated'."""
    return [plain_words(f.get("note", "").split("; dated")[0]) for f in finds if f.get("kind") == "news"]


def known_news(title, heads):
    t = plain_words(re.sub(r"\s+[-|]\s+[^-|]+$", "", title or ""))[:45].strip()
    return len(t) >= 20 and any(t in h for h in heads)


def her_rows(src, projects):
    """Her projects that this developer page ought to name."""
    tr = (src.get("tracker") or "").strip()
    if tr and tr not in AREA_TRACKERS:
        return [p for p in projects if p["tracker"] == tr]
    word = src["developer"].split()[0].lower()
    return [p for p in projects
            if word in " ".join([p.get("developer", ""), p.get("tracker_label", ""), p["project"]]).lower()]


def named(text, rows):
    t, out = text.lower(), []
    for p in rows:
        n = W.simple(p["project"])
        if len(n) >= 4 and W.has(t, n) and n not in out:
            out.append(n)
    return out


def verdict(ok, text, names):
    words = len(text.split())
    if not ok:
        return "not read"
    if CHECK_PAGE.search(text[:4000]) and words < 400:
        return "check page, not the site"
    if names:
        return f"**read** -- names {len(names)} of her projects"
    if words < 150:
        return f"almost empty ({words} words)"
    return f"came back ({words} words) but names none of her projects"


def own_links(links, sites, asked):
    """Same-site links that could be project pages (no front page, no nav,
    not the page asked)."""
    out = []
    for link in links:
        u = urllib.parse.urlsplit(link)
        if W.site_of(link) not in sites or u.path.strip("/") == "" or NAV_WORDS.search(u.path) \
                or norm(link) == norm(asked):
            continue
        clean = urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, "", ""))
        if clean not in out:
            out.append(clean)
    return out


def cell(s, n=90):
    s = re.sub(r"\s+", " ", str(s or "")).strip().replace("|", "\\|")
    return s if len(s) <= n else s[: n - 1] + "…"


def pages_part(fc, projects, nocode_names, raw):
    fetch = W.Fetcher(600)
    pages = []
    for s in W.read(W.SOURCES):
        probe = (s.get("probe") or "").lower()
        if s["kind"] == "developer" and (any(w in probe for w in SKIP_WORDS) or s["developer"] in EXTRA):
            pages.append(s)
    out = []
    for s in pages:
        url, dev = s["url"], s["developer"]
        rows = her_rows(s, projects)
        print(f"page {dev}: {url}", flush=True)

        # As the watch asks: a plain request from GitHub.
        before = len(fetch.errors)
        html = fetch.get(url, "x")
        if html is None:
            plain = fetch.errors[-1].split(": ", 1)[-1] if len(fetch.errors) > before else "not asked"
            plain_names = []
        else:
            text = W.text_of(html) + " " + W.summary_of(html)
            plain_names = named(text, rows)
            plain = verdict(True, text, plain_names)
        print(f"  GitHub: {plain}", flush=True)

        # Through Firecrawl: a fresh read (maxAge 0), from Malaysia, its proxy left on "auto".
        body = {"url": url, "formats": ["markdown", "links"], "onlyMainContent": False,
                "proxy": "auto", "location": {"country": "MY"}, "maxAge": 0, "timeout": 60000}
        st, j, secs = fc.post("scrape", body, wait=120)
        if st == 400:                       # an option refused: ask once with the plain defaults
            print(f"  Firecrawl 400 ({message(j)}) -- asking again without options", flush=True)
            st, j, secs = fc.post("scrape", {"url": url, "formats": ["markdown", "links"]}, wait=120)
        data = (j.get("data") or {}) if isinstance(j, dict) else {}
        meta = data.get("metadata") or {}
        md, links = data.get("markdown") or "", data.get("links") or []
        ok = st == 200 and bool(j.get("success", True)) and bool(md or links)
        if isinstance(meta.get("creditsUsed"), (int, float)):
            fc.credits += meta["creditsUsed"]
        names = named(md, rows)
        sites = {W.site_of(url), W.site_of(meta.get("url") or url), W.site_of(meta.get("sourceURL") or url)}
        fire = verdict(ok, md, names)
        site_status = meta.get("statusCode")
        if not ok:
            fire = f"not read -- {st or 'no answer'}: {message(j)}"
        elif str(site_status).isdigit() and int(site_status) >= 400:
            fire += f" (the site answered {site_status})"
        how = ", ".join(x for x in [
            f"site {site_status}" if site_status else "",
            f"{meta.get('proxyUsed')} proxy" if meta.get("proxyUsed") else "",
            f"{meta['creditsUsed']} credit" + ("s" if meta["creditsUsed"] != 1 else "")
            if isinstance(meta.get("creditsUsed"), (int, float)) else "",
            f"cache {meta.get('cacheState')}" if meta.get("cacheState") else "",
            f"{secs:.0f}s" if secs else ""] if x)
        if ok:
            how += f", {len(own_links(links, sites, url))} same-site links"
        print(f"  Firecrawl: {fire} [{how}]", flush=True)
        out.append({"dev": dev, "url": url, "probe": s.get("probe", ""), "plain": plain,
                    "plain_names": plain_names, "fire": fire, "how": how, "ok": ok, "names": names,
                    "nocode": [n for n in names if n.lower() in nocode_names],
                    "title": meta.get("title") or "", "links": own_links(links, sites, url),
                    "warning": data.get("warning") or j.get("warning") if isinstance(j, dict) else ""})
        raw.append({"part": "page", "developer": dev, "url": url, "status": st, "seconds": round(secs, 1),
                    "metadata": meta, "error": "" if ok else message(j),
                    "links": links, "markdown": md[:20000]})
    return out


def search_part(fc, projects, known, finds, pages, raw):
    today = date.today()
    heads = headlines(finds)
    places = W.read_places()
    out = []
    for tracker, project in SEARCH_ROWS:
        row = next((p for p in projects if p["tracker"] == tracker and p["project"] == project), None)
        if row is None:
            out.append({"row": f"{project} ({tracker})", "error": "no such row in projects.csv now"})
            continue
        key = W.simple(project).lower()
        q = f'"{W.simple(project)}"'
        dev = W.developer_words(row)
        if W.too_broad(key) and dev:
            q += f' "{dev[0]}"'
        print(f"search {q}", flush=True)
        body = {"query": q, "limit": 10, "country": "MY", "sources": ["web"]}
        st, j, secs = fc.post("search", body, wait=90)
        if st == 400:
            print(f"  Firecrawl 400 ({message(j)}) -- asking again without options", flush=True)
            st, j, secs = fc.post("search", {"query": q, "limit": 10}, wait=90)
        data = (j.get("data") if isinstance(j, dict) else None) or {}
        web = data.get("web") if isinstance(data, dict) else data
        web = web or []
        credits = (j.get("creditsUsed") if isinstance(j, dict) else None) or \
                  (data.get("creditsUsed") if isinstance(data, dict) else None)
        if isinstance(credits, (int, float)):
            fc.credits += credits
        results = []
        for r in web:
            url = r.get("url") or ""
            text = ((r.get("title") or "") + " " + (r.get("description") or "")).lower()
            t = W.ticks_for(row, text, {"date": None}, today, False, places)
            seen = "known" if norm(url) in known else "known (news)" if known_news(r.get("title"), heads) else ""
            results.append({"url": url, "site": W.site_of(url), "title": r.get("title") or "",
                            "known": seen, "level": W.level(t),
                            "ticks": W.tick_line(t).replace("Ticks: ", "")})
        has_now = sum(1 for f in finds if f["tracker"] == tracker and f["project"] == project)
        saved = sum(1 for p in pages if p["tracker"] == tracker and p["project"] == project)
        ok = st == 200 and isinstance(j, dict) and j.get("success", True)
        print(f"  {len(results)} results" if ok else f"  not answered -- {st}: {message(j)}", flush=True)
        out.append({"row": f"{project} ({row.get('tracker_label') or tracker.title()})", "query": q, "ok": ok,
                    "error": "" if ok else f"{st or 'no answer'}: {message(j)}", "results": results,
                    "credits": credits, "has_now": has_now, "saved": saved})
        raw.append({"part": "search", "row": project, "query": q, "status": st,
                    "seconds": round(secs, 1), "answer": j})
    return out


def report(fc, page_out, search_out, started):
    L = [f"# Firecrawl test run -- {started:%d %b %Y, %H:%M} MYT", ""]
    L.append("- Firecrawl asked **with the FIRECRAWL_API_KEY secret**" if fc.key
             else "- Firecrawl asked **without a key** (keyless free tier)")
    L.append(f"- {fc.calls} requests to Firecrawl; {fc.credits:g} credits used, as Firecrawl reported them")
    L.append("- Nothing was written to the repository.")
    if fc.stopped:
        L += ["", f"> **Firecrawl refused, so nothing more was asked.** {fc.stopped}"]

    L += ["", "## 1. Developer pages the daily run skips or is refused", "",
          "Asked twice: as the watch does (a plain request from GitHub), and through Firecrawl. "
          "**Read** = the page names at least one of her projects for that developer.", "",
          "| Developer | Page | From GitHub, as the watch does | Through Firecrawl | No-code rows named |",
          "|---|---|---|---|---|"]
    for p in page_out:
        L.append(f"| {cell(p['dev'], 30)} | {cell(p['url'], 60)} | {cell(p['plain'], 70)} | "
                 f"{cell(p['fire'], 110)}<br><sub>{cell(p['how'], 80)}</sub> | {cell(', '.join(p['nocode']) or '-', 80)} |")
    read = [p for p in page_out if p["ok"]]
    for p in read:
        L += ["", f"<details><summary><b>{cell(p['dev'], 40)}</b> -- what Firecrawl brought back</summary>", ""]
        L.append(f"Page title: {cell(p['title'], 120) or '(none)'}  ")
        L.append(f"Her projects named ({len(p['names'])}): {cell(', '.join(p['names']), 600) or 'none'}  ")
        if p.get("warning"):
            L.append(f"Firecrawl's warning: {cell(p['warning'], 300)}  ")
        L.append(f"Links on the same site that could be project pages ({len(p['links'])}):")
        L += [f"- {cell(u, 140)}" for u in p["links"][:15]]
        if len(p["links"]) > 15:
            L.append(f"- ... and {len(p['links']) - 15} more")
        L += ["", "</details>"]

    L += ["", "## 2. Web search for four no-code rows", "",
          "The words the watch's news search uses, Malaysia only, no date limit, 10 results. "
          "**Known** = the address is already in prelaunch_finds.csv or prelaunch_pages.csv; "
          "**known (news)** = the watch has a news find with that headline (it keeps news as Google News links). "
          "The verdict and ticks are the watch's own rules, from the title and summary only.", ""]
    for s in search_out:
        L.append(f"### {cell(s['row'], 80)}")
        if s.get("error") and not s.get("results"):
            L += [f"Not answered -- {cell(s['error'], 300)}", ""]
            continue
        res = s["results"]
        new = [r for r in res if not r["known"]]
        lv = {k: sum(1 for r in new if r["level"] == k) for k in ("strong", "possible", "weak")}
        L.append(f"Search: `{s['query']}` -- {len(res)} results from {len({r['site'] for r in res})} sites: "
                 f"{len(res) - len(new)} already known, "
                 f"{len(new)} new (of the new: {lv['strong']} Strong, {lv['possible']} Possible, {lv['weak']} Weak). "
                 f"The watch has {s['has_now']} finds and {s['saved']} saved pages for this row.")
        L += ["", "| # | Site | Title | Known? | Watch's verdict | Ticks |", "|---|---|---|---|---|---|"]
        for i, r in enumerate(res, 1):
            L.append(f"| {i} | {cell(r['site'], 35)} | [{cell(r['title'], 70)}]({r['url']}) | "
                     f"{r['known'] or '**new**'} | {r['level'].title()} | {cell(r['ticks'], 120)} |")
        L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", metavar="FILE", required=True, help="where to write the report (Markdown)")
    ap.add_argument("--raw", metavar="FILE", help="also write Firecrawl's answers as JSON")
    ap.add_argument("--budget", type=int, default=BUDGET)
    args = ap.parse_args(argv)
    started = datetime.now(MYT)

    projects = W.read(W.PROJECTS)
    nocode_names = {W.simple(p["project"]).lower() for p in projects if not (p.get("code") or "").strip()}
    finds, saved = W.read(W.FINDS), W.read(W.PAGES)
    known = {norm(r["url"]) for r in finds + saved if r.get("url")}

    fc = Firecrawl(args.budget)
    print("Firecrawl asked " + ("with the FIRECRAWL_API_KEY secret" if fc.key else "without a key (keyless)"), flush=True)
    raw = []
    page_out = pages_part(fc, projects, nocode_names, raw)
    search_out = search_part(fc, projects, known, finds, saved, raw)

    with open(args.report, "w", encoding="utf-8") as f:
        f.write(report(fc, page_out, search_out, started))
    if args.raw:
        with open(args.raw, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=1)
    print(f"done: {fc.calls} Firecrawl requests, {fc.credits:g} credits" +
          (f"; stopped -- {fc.stopped}" if fc.stopped else ""), flush=True)


if __name__ == "__main__":
    main()
