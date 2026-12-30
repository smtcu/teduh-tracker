#!/usr/bin/env python3
"""Notice when a tracked developer registers a new project on TEDUH.

  python3 scripts/watch_developers.py [--dry-run]

Every developer code (the part of a TEDUH code before the dash) found in
projects.csv is watched. Each run probes one code past the developer's highest
known phase -- new registrations always take the next -N under the same
developer code, which is exactly how MAIA arrived as 30141-2 and Binastra
Cochrane as 31332-1. A hit is recorded in data/teduh_watch.csv and shows up on
the website as a +1 badge on that developer's tracker button for a couple of
days (BADGE_DAYS in build_dashboard.py).

A find that already holds a sales permit is APPENDED to projects.csv
automatically -- to the developer tracker only, under its registered TEDUH
name, SPV and unit count -- so the notice on the site reports something that
happened, not homework. The four area trackers are never touched: which
projects belong to Seputeh, Klang Valley, Johor or Ukay stays Samantha's
curation, and the badge tells her a candidate exists. A find with no permit
waits, is re-checked every run, and joins the day its permit is issued.

data/teduh_watch_extra.csv lists things to watch that projects.csv cannot
imply: a dormant code (`8763-2`, Ukay Spring) to watch for a permit, or a bare
developer code to watch for new phases. Columns: value,label,trackers --
trackers is a semicolon list of tracker keys whose button should carry the
badge.

Known phases come from projects.csv, data/projects_index.csv (the full-register
snapshot) and the watch file itself, so nothing is probed twice. The network
manners -- pacing, Retry-After, backoff -- are imported from fill_apdl.py so
the two stay identical. Errors never fail the run: a missed probe is caught on
the next morning's run.

The phase walk's first question per developer and the name searches are asked
together, up front, at the refresh's shared pace (teduh_ahead.py, 24 Dec 2026);
only what those answers lead to is still asked one at a time.

The watch keeps to a time budget (BUDGET_MIN, 25 minutes) below the
workflow's 55-minute cap. On 3 Dec 2026 TEDUH kept timing out, each bad code
cost ~5 minutes of retries, the step was killed at 55 minutes and everything
found so far was lost -- the watch file is only written at the end. Now the
watch stops asking TEDUH once the budget is spent, writes what it has, and
remembers which developer code the phase walk reached
(data/teduh_watch_progress.json); the next run starts its walk there and
wraps round, so a slow day never leaves the same developers unchecked twice.
"""
import csv, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fill_apdl import PAUSE, fetch, permit_start
import new_developers as ND
from match_developers import NameWords, row_match
from teduh_ahead import ahead, project_url
from watch_prelaunch import not_homes, place_of, read_places, site_named

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WATCH = os.path.join(ROOT, "data", "teduh_watch.csv")
EXTRA = os.path.join(ROOT, "data", "teduh_watch_extra.csv")
INDEX = os.path.join(ROOT, "data", "projects_index.csv")
FAMILIES = os.path.join(ROOT, "data", "developer_families.csv")
DEVELOPERS = os.path.join(ROOT, "data", "developers.csv")
EMAILS = os.path.join(ROOT, "data", "teduh_emails.csv")   # by fetch_details.py
PROGRESS = os.path.join(ROOT, "data", "teduh_watch_progress.json")
# Minutes of TEDUH probing before the watch stops and writes what it has. The
# workflow step's hard cap is 55; one stubborn code can take ~6.5 minutes of
# retries (6 attempts, 45 s timeout each, backoff up to 60 s), so 45 leaves
# room for the fetch in progress to finish and the files to be written.
BUDGET_MIN = float(os.environ.get("WATCH_BUDGET_MIN", "25"))
# TEDUH's register listing is sorted by developer code descending -- by code,
# not by date, so an SPV that got its code early and registers its first project
# late sits further down. J Rayon (31147-1, registered 20 Nov 2026) was on
# page 7 and never seen while this was 5. 15 pages = 300 projects, ~17 seconds.
SWEEP_PAGES = 15
FIELDS = ["first_seen", "kind", "kod_projek", "kod_pemaju", "nama", "pemaju",
          "units", "permit_mula", "trackers", "label", "why"]
# why: for a guess, every detail compared (match_developers.py), in words.
# Webmail domains say nothing about who an SPV belongs to -- nine developer
# trackers have at least one SPV on gmail.com.
WEBMAIL = {"gmail.com", "yahoo.com", "yahoo.com.my", "hotmail.com", "outlook.com",
           "live.com", "msn.com", "icloud.com", "me.com", "ymail.com",
           "rocketmail.com", "streamyx.com", "tm.net.my"}
MAX_NEW_PER_DEV = 3        # cap the walk upward, in case a developer lands several at once
# Words too generic to search TEDUH by. The name watch below picks the most
# distinctive word of a code-less project's name instead.
GENERIC = {"taman", "residensi", "residence", "residences", "the", "at", "apartment",
           "pangsapuri", "kondominium", "condominium", "bandar", "kota", "baru",
           "hill", "hills", "park", "city", "one", "new", "phase", "fasa",
           # road and description words in placeholder names (Chin Hin's
           # "Mixed use development in Jln Sultan Ismail", 27 Nov 2026)
           "mixed", "development", "sultan", "ismail",
           # place and building words in HCK's placeholder names (29 Nov 2026):
           # "Cheras Gardens", "U9 Heights", "Perdana Peak Suites" would each
           # pull a page of unrelated Cheras/Heights/Perdana projects
           "heights", "suites", "gardens", "garden", "cheras", "perdana", "sentral",
           # "Myra Tenuman Halaman 3" and "Taman Lagenda Senawang" (28 Dec 2026):
           # "halaman" (yard) pulls 20 unrelated projects, and a developer's own
           # name would tie any new SPV of theirs to that one row (Halaman 3's
           # code comes from the phase walk: teduh_watch_extra.csv)
           "halaman", "myra", "lagenda", "binastra"}


def words_of(name):
    """Lowercased words, with inner hyphens and apostrophes closed up.

    TEDUH registered Hanya Wahyu as RESIDENSI HAN-YA WAHYU; closing the
    hyphen lets "hanya" and "han-ya" compare equal.
    """
    out = []
    for w in (name or "").lower().split():
        w = re.sub(r"[-'\u2019]", "", w).strip("()@,.\"")
        if w:
            out.append(w)
    return out


def name_tokens(project):
    """Every distinctive word of a marketing name, longest first.

    One word used to be enough, but "Hanya Wahyu @ Taman Wahyu" searched only
    for "hanya", which TEDUH's q= does not match against HAN-YA. Searching
    "wahyu" as well would have found it.

    None for a row named by its place ("Taman Desa (Maxim site)") -- every
    Taman Desa project would match -- nor for an industrial or commercial one,
    which TEDUH never lists.
    """
    if site_named(project) or not_homes(project):
        return []
    words = {w for w in words_of(project)
             if len(w) >= 4 and w not in GENERIC and not w.isdigit()}
    return sorted(words, key=lambda w: (-len(w), w))


def email_domain(email):
    """'marketing@tslawland.com' -> 'tslawland.com'; '' for webmail or junk."""
    e = (email or "").strip().lower()
    if "@" not in e:
        return ""
    d = e.rsplit("@", 1)[1].strip().strip(".>")
    return "" if "." not in d or d in WEBMAIL else d


def domain_trackers(projects, emails):
    """Email domain -> the one developer tracker whose SPVs use it.

    Built from the codes already tracked, so it learns a domain the day a
    project of that developer is added. A domain shared by two trackers is
    dropped -- it cannot say whose a new SPV is. So is a domain the tracker
    only borrowed through a joint venture: Majestic Gen tracks one Sunway JV
    SPV out of 25 on @sunway.com.my, and every new Sunway SPV is not
    Majestic's. The tracked SPVs must be at least a quarter of all the SPVs
    on that domain that data/developers.csv knows.
    """
    seen, spvs = {}, {}
    for p in projects:
        t = (p.get("tracker") or "").strip()
        if not t or t in AREA_TRACKERS:
            continue
        for c in (p.get("code") or "").split(","):
            sp = split_code(c)
            d = email_domain(emails.get(sp[0])) if sp else ""
            if d:
                seen.setdefault(d, set()).add(t)
                spvs.setdefault(d, set()).add(sp[0])
    total = {}
    for e in emails.values():
        d = email_domain(e)
        total[d] = total.get(d, 0) + 1
    return {d: next(iter(ts)) for d, ts in seen.items()
            if len(ts) == 1 and 4 * len(spvs[d]) >= total.get(d, 0)}


def known_emails():
    """Developer code -> email. data/developers.csv is a one-off crawl of every
    SPV; data/teduh_emails.csv is re-read about weekly for the tracked ones and
    wins. The crawl has 31000 as "not found", so @armanigroup.com.my stayed
    unknown after Armani Hallson Bukit Bintang was tracked, and Brightwood
    (31234-1) went by unmatched until 24 Dec 2026."""
    out = {r.get("kod_pemaju"): r.get("emel") or "" for r in read(DEVELOPERS)
           if r.get("found") == "yes"}
    out.update({r["kod_pemaju"]: r["email"] for r in read(EMAILS) if r.get("email")})
    return out


def search_url(token):
    return ("https://teduh.kpkt.gov.my/api/projek-swasta?q="
            + urllib.parse.quote(token))


def search_rows(body):
    return ((body or {}).get("projects") or {}).get("data") or []


def name_search(token):
    """TEDUH's q= search: registered project names containing the token."""
    url = search_url(token)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; teduh-tracker/1.0)",
        "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8"))
    return search_rows(d)


# The four area sheets are curated by hand and the watch never writes to them.
AREA_TRACKERS = {"seputeh", "status13", "johor", "ukay"}


def badge_trackers(trackers):
    """Which tracker buttons a new phase of a developer shows on.

    Its own developer tracker only, when it has one: an area sheet is
    hand-picked, and a phase shown there reads as joining that sheet. KSL's
    TAMAN BESTARI ALMA (3390-89 / -90) showed on Johor only because Jewel
    Residences (3390-83) is on the Johor sheet -- her call, 15 Dec 2026, to
    hide those. A developer that lives only in area sheets (Plenitude on
    Johor, Titijaya on Ukay) still shows there, or nowhere would show it.
    """
    ts = {t for t in trackers if t}
    own = ts - AREA_TRACKERS
    return ";".join(sorted(own or ts))


def newest_registrations(pages=SWEEP_PAGES, deadline=None):
    """The first `pages` of TEDUH's register listing, newest SPVs first.

    Each row carries id (the project code), kod_pemaju, nama and the SPV's name
    and email, so matching costs one request per page -- detail is only fetched
    for hits. A page TEDUH does not answer is left out; the rest still count.
    """
    got = ahead([(n, "https://teduh.kpkt.gov.my/api/projek-swasta?page=%d" % n)
                 for n in range(1, pages + 1)], deadline)
    missed = [n for n in range(1, pages + 1) if not search_rows((got.get(n) or (None,))[0])]
    if missed:
        print("register listing: no answer for page", ", ".join(map(str, missed)))
    return [r for n in sorted(got) for r in search_rows(got[n][0])]


def family_patterns():
    """data/developer_families.csv rows as (tracker, PATTERN) pairs.

    The file is hers to edit: one line per family name an SPV might carry
    (EXSIM, SCIENTEX, KHOO SOON LEE). Patterns under 3 characters are ignored.
    """
    out = []
    for r in read(FAMILIES):
        t = (r.get("tracker") or "").strip()
        pat = (r.get("pattern") or "").strip().upper()
        if t and len(pat) >= 3 and not pat.startswith("@"):
            out.append((t, pat))
    return out


def family_domains():
    """{email domain: tracker} from the file's '@domain' lines.

    For a sister company whose own domain no tracked SPV uses: MGB is LBS
    Bina's listed subsidiary, and its SPVs register @mgbgroup.com.my.
    """
    return {(r.get("pattern") or "").strip().lower()[1:]: (r.get("tracker") or "").strip()
            for r in read(FAMILIES) if (r.get("pattern") or "").strip().startswith("@")}


# Finds that are a guess for her to confirm: never added by the watch itself,
# only when she accepts them (scripts/apply_resolutions.py).
GUESS_KINDS = ("name-match", "new-spv")
# What a guess becomes once she has answered it.
RESOLVED_KINDS = ("accepted", "dismissed")


def read_projects(pcsv):
    with open(pcsv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write_projects(pcsv, cols, rows):
    """Same write shape as fill_apdl.py, which rewrites this file daily."""
    import shutil
    shutil.copyfile(pcsv, pcsv + ".bak")
    # Written beside and swapped in: the pre-launch watch reads this file while
    # this script runs, and must never see half of it.
    with open(pcsv + ".new", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    os.replace(pcsv + ".new", pcsv)


def auto_add(rows_to_add, pcsv):
    """Append permit-holding finds to their developer tracker in projects.csv.

    Returns the codes actually added.
    """
    if not rows_to_add:
        return []
    cols, rows = read_projects(pcsv)
    added = add_rows(rows, cols, rows_to_add)
    if added:
        write_projects(pcsv, cols, rows)
        for code, t in added:
            print(f"ADDED {code} to the '{t}' tracker in projects.csv")
    return [c for c, _ in added]


def claimed_rows(extra, projects):
    """{developer code: (trackers, project)} for bare codes in the extra file
    whose label names a code-less projects.csv row.

    She names these developers herself (The Shang Residence = 31361, 28 Oct;
    Majestic PD Township* = SUCCESS GLO 31510, 03 Nov 2026), but "likely" is
    not "confirmed": a phase found under one becomes a name-match notice on
    that row -- purple, never auto-added -- so accepting it fills her row and
    dismissing it changes nothing. Her call, 03 Nov 2026. A claim lapses once
    the row has a code; later phases are then ordinary finds.
    """
    out = {}
    for x in extra:
        v, label = (x.get("value") or "").strip(), (x.get("label") or "").strip()
        if not (v.isdigit() and label):
            continue
        trackers = {t.strip() for t in (x.get("trackers") or "").split(";") if t.strip()}
        row = next((p for p in projects
                    if (p.get("tracker") or "").strip() in trackers
                    and (p.get("project") or "").strip().upper() == label.upper()
                    and not (p.get("code") or "").strip()), None)
        if row is not None:
            out[v] = (row["tracker"].strip(), row["project"].strip())
    return out


def add_rows(rows, cols, rows_to_add):
    """Append finds to their developer tracker, in memory. [(code, tracker)]."""
    have = {c.strip() for r in rows for c in (r.get("code") or "").split(",") if c.strip()}
    by_tracker = {}
    for r in rows:
        by_tracker.setdefault((r.get("tracker") or "").strip(), []).append(r)
    added = []
    for find in rows_to_add:
        if find["kod_projek"] in have:
            continue
        targets = sorted(t for t in (find.get("trackers") or "").split(";")
                         if t and t not in AREA_TRACKERS and t in by_tracker)
        if not targets:
            continue                    # developer only lives in area trackers
        t = targets[0]
        sib = by_tracker[t]
        nos = [int(r["no"]) for r in sib if str(r.get("no") or "").strip().isdigit()]
        row = {c: "" for c in cols}
        row.update(tracker=t, tracker_label=(sib[0].get("tracker_label") or "").strip(),
                   no=str(max(nos, default=0) + 1), project=find["nama"],
                   code=find["kod_projek"], developer=find["pemaju"],
                   apdl=find["permit_mula"], total_units=str(find["units"]))
        rows.append(row)
        sib.append(row)
        have.add(find["kod_projek"])
        added.append((find["kod_projek"], t))
    return added


def read(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def split_code(code):
    """'8763-2' -> ('8763', 2); None for anything shaped differently."""
    code = (code or "").strip()
    if "-" not in code:
        return None
    kod, _, phase = code.rpartition("-")
    if kod.isdigit() and phase.isdigit():
        return kod, int(phase)
    return None


def with_record(rec, why):
    """Say so when she has already answered for the company (new_developers.py)."""
    said = {"accepted": "approved", "dismissed": "dismissed"}.get(rec.get("status"))
    if not said or not rec.get("answered"):
        return why
    return "You %s this company on %s. %s" % (
        said, date.fromisoformat(rec["answered"]).strftime("%d %b %Y").lstrip("0"), why)


def judge_again(kod, matcher, deadline=None, ask=ahead):
    """(tracker, why) for a company she dismissed that has a project now, from
    what the project list prints about it -- the parent company is only there."""
    jobs = [(n, search_url(f"{kod}-{n}")) for n in range(1, MAX_NEW_PER_DEV + 1)]
    for _n, (body, _ok) in sorted(ask(jobs, deadline).items()):
        for it in search_rows(body):
            dev = ND.from_sweep(it.get("pemaju"))
            if dev["kod_pemaju"] == kod:
                t, _pts, details = matcher.match(dev)
                return t, matcher.told(details, t)
    return "", ""


def detail_row(code, detail):
    kod, _, _ = code.rpartition("-")
    p = detail.get("projek") or {}
    pm = detail.get("pemaju") or {}
    return {
        "kod_projek": code,
        "kod_pemaju": kod,
        "nama": (detail.get("nama") or "").strip(),
        "pemaju": (pm.get("nama") or "").strip(),
        "units": (detail.get("unitSummary") or {}).get("unit") or "",
        "permit_mula": permit_start(detail) or "",
    }


def read_progress():
    try:
        with open(PROGRESS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def walk_order(kods, resume_from):
    """Developer codes in walk order: from resume_from (or the next code
    above it, if it has gone) round to the one before it."""
    kods = sorted(kods, key=int)
    if not resume_from or not str(resume_from).isdigit():
        return kods
    i = next((n for n, k in enumerate(kods) if int(k) >= int(resume_from)), 0)
    return kods[i:] + kods[:i]


def main():
    dry = "--dry-run" in sys.argv
    deadline = time.monotonic() + BUDGET_MIN * 60
    stopped = []                    # which part ran out of time, for the log
    def out_of_time(part):
        if time.monotonic() < deadline:
            return False
        if part not in stopped:
            stopped.append(part)
        return True
    today = date.today().isoformat()
    projects = read(os.path.join(ROOT, "projects.csv"))
    state = read(WATCH)
    extra = read(EXTRA)

    # --- who is watched, and which tracker buttons carry their badge ---
    dev_trackers, dev_label = {}, {}
    tracked_codes = set()
    for p in projects:
        for c in (p.get("code") or "").split(","):
            sp = split_code(c)
            if not sp:
                continue
            tracked_codes.add(c.strip())
            kod = sp[0]
            dev_trackers.setdefault(kod, set()).add((p.get("tracker") or "").strip())
            dev_label.setdefault(kod, (p.get("developer") or "").strip())
    for x in extra:
        v = (x.get("value") or "").strip()
        trackers = {t.strip() for t in (x.get("trackers") or "").split(";") if t.strip()}
        kod = v.split("-")[0] if "-" in v else v
        if kod.isdigit():
            dev_trackers.setdefault(kod, set()).update(trackers)
            dev_label.setdefault(kod, (x.get("label") or "").strip())

    # --- highest phase already known per developer code ---
    known = {}
    def learn(code):
        sp = split_code(code)
        if sp and sp[0] in dev_trackers:
            known[sp[0]] = max(known.get(sp[0], 0), sp[1])
    for c in tracked_codes:
        learn(c)
    for r in read(INDEX):
        learn(r.get("kod_projek"))
    seen_codes = {r["kod_projek"] for r in state}
    for r in state:
        learn(r["kod_projek"])
    for x in extra:
        learn(x.get("value"))

    net = {"pause": PAUSE}
    claims = claimed_rows(extra, projects)
    finds, updated, unreachable = [], 0, 0

    # --- 1. walk one past each developer's highest known phase ---
    # Starts where the last run ran out of time, if it did, and wraps round.
    progress = read_progress()
    order = walk_order(dev_trackers, progress.get("resume_from"))
    resume_next = None
    first = {kod: f"{kod}-{known.get(kod, 0) + 1}" for kod in order}
    ready = ahead([(first[k], project_url(first[k])) for k in order], deadline)
    for n, kod in enumerate(order):
        # An answer already in hand is used even when the time is up.
        if first[kod] not in ready and out_of_time("phase walk"):
            resume_next = kod
            print(f"out of time: phase walk stopped after {n} of {len(order)} "
                  f"developer codes; the next run starts at {kod}")
            break
        phase = known.get(kod, 0)
        for _ in range(MAX_NEW_PER_DEV):
            code = f"{kod}-{phase + 1}"
            detail, reached = ready.pop(code) if code in ready else fetch(code, net)
            if not reached:
                unreachable += 1
                break                      # do not mistake an outage for "no more phases"
            if detail is None:
                break
            row = detail_row(code, detail)
            if kod in claims:
                # A developer she named for a code-less row: every phase is a
                # guess for her while the row has no code -- never auto-added.
                row.update(first_seen=today, kind="name-match",
                           trackers=claims[kod][0], label=claims[kod][1])
            else:
                row.update(first_seen=today,
                           kind="new-phase" if row["permit_mula"] else "registered",
                           trackers=badge_trackers(dev_trackers[kod]),
                           label=dev_label.get(kod, ""))
            finds.append(row)
            phase += 1

    # --- 1b. sweep the newest registrations for a tracked developer's new SPV ---
    # The phase walk only sees developer codes already in the tracker; a
    # brand-new SPV (EXSIM MX4 registering D'Nuri) has a fresh code and is
    # invisible to it. The register listing is newest-code-first, so a few
    # pages cover weeks of new SPVs. Every detail TEDUH gives of each one is
    # compared with every tracked developer before deciding
    # (match_developers.py; her rule, 29 Dec 2026); a match raises a new-spv
    # notice -- never auto-added, because a new SPV's tracker assignment is
    # her call. Whatever the sweep sees also tops up projects_index.csv.
    register = read(INDEX)
    register_codes = {r.get("kod_projek") for r in register}
    index_new = []
    try:
        sweep = [] if out_of_time("SPV sweep") else newest_registrations(deadline=deadline)
    except Exception as e:                             # noqa: BLE001
        print(f"sweep skipped ({e})")
        sweep = []
    if not dry:
        ND.keep_companies(projects, sweep, deadline)
    # Companies found by their licence before they had a project
    # (new_developers.py). She may have answered for one already: a project of
    # a company she dismissed is still judged on its details, with its parent
    # company now on TEDUH, until she has dismissed a project of it as well.
    on_record = {r["kod_pemaju"]: r for r in ND.read_record()}
    quiet = ND.quiet(on_record.values(), state)
    vouch = ND.build_matcher(projects, list(on_record.values()), sweep)
    for it in sweep:
        if out_of_time("SPV sweep"):
            break
        hid = (it.get("id") or "").strip()
        dev = ND.from_sweep(it.get("pemaju"))
        dev["kod_pemaju"] = dev["kod_pemaju"] or str(it.get("kod_pemaju") or "").strip()
        if not hid:
            continue
        if hid not in register_codes:
            index_new.append({"kod_projek": hid,
                              "kod_pemaju": dev["kod_pemaju"],
                              "nama_pemaju": dev["nama_pemaju"],
                              "projek_nama": (it.get("nama") or "").strip()})
        # Being in projects_index.csv must NOT suppress the match: the
        # bulk discovery crawl indexes everything it sees without matching
        # anything, and Skyawani Cassia (31282-1, a fresh SKYWORLD SPV) sat
        # masked behind it for months. The watch file is the "already
        # noticed" memory; the index only tells us what to top up below.
        if (hid in tracked_codes or hid in seen_codes
                or hid in {f["kod_projek"] for f in finds}):
            continue
        sp = split_code(hid)
        if sp and sp[0] in dev_trackers:
            continue                    # the phase walk owns known developer codes
        rec = on_record.get(dev["kod_pemaju"]) or {}
        if dev["kod_pemaju"] in quiet:
            continue                    # she said no to the company and to a project of it
        t, _pts, details = vouch.match(dev)
        if rec.get("status") != "dismissed":
            t = rec.get("tracker") or t
        if not t:
            continue
        detail, reached = fetch(hid, net)
        if not reached or detail is None:
            continue
        row = detail_row(hid, detail)
        row.update(first_seen=today, kind="new-spv", trackers=t, label=dev["nama_pemaju"],
                   why=with_record(rec, vouch.told(details, t)))
        finds.append(row)

    # --- 2. a name watch for every project tracked WITHOUT a code ---
    # Aetas Taman Desa, Chin Hin Ulu Kelang: no code, and possibly no known
    # SPV, so the phase walk above cannot see them. Search TEDUH's registered
    # names for each one's most distinctive word; a hit that is not already
    # tracked or known is compared detail by detail -- name, number, place,
    # units and company (match_developers.row_match) -- and only a match
    # becomes a name-match notice (never auto-added -- it is for her to
    # confirm). One shared word used to be enough: D'NURI @ KWASA DAMANSARA
    # (EXSIM MX4 SDN. BHD.) was offered to BRDB's "Damansara Heights", and 17
    # of the 18 notices she dismissed were like it.
    reg_names = NameWords([r.get("projek_nama") for r in register]
                          + [it.get("nama") for it in sweep], words_of)
    places = read_places()
    # Every distinctive word is searched, not just the longest, and the
    # newest registrations from the sweep are matched here too with hyphens
    # closed up -- TEDUH's own q= search will not find HAN-YA from "hanya".
    sweep_words = [(it, set(words_of(it.get("nama")))) for it in sweep]
    all_tokens = []
    for p in projects:
        if not (p.get("code") or "").strip():
            for token in name_tokens(p.get("project")) or []:
                if token not in all_tokens:
                    all_tokens.append(token)
    found = ahead([(t, search_url(t)) for t in all_tokens], deadline)
    for p in projects:
        if (p.get("code") or "").strip():
            continue
        tokens = name_tokens(p.get("project"))
        if not tokens:
            continue
        if any(t not in found for t in tokens) and out_of_time("name watch"):
            break
        hits = [it for it, ws in sweep_words if ws.intersection(tokens)]
        for token in tokens:
            if token in found:
                hits += search_rows(found[token][0])
                continue
            try:
                hits += name_search(token)
            except Exception:
                continue
            time.sleep(PAUSE)
        done = set()
        own = (p.get("tracker") or "").strip()
        for h in hits:
            hid = (h.get("id") or "").strip()
            if hid in done:
                continue
            done.add(hid)
            # TEDUH's q= matches inside words: "tiara" (M Tiara II) finds every
            # Mutiara, "araya" (M Araya) every Bandaraya. A match starts a word.
            if not any(w.startswith(t) for w in words_of(h.get("nama")) for t in tokens):
                continue
            prior = next((f for f in finds if f["kod_projek"] == hid), None)
            if prior is None and (not hid or hid in tracked_codes or hid in seen_codes
                                  or hid in register_codes):
                continue
            if prior is not None and (prior.get("kind") != "new-spv" or prior.get("trackers") != own):
                continue
            dev = ND.from_sweep(h.get("pemaju"))
            dev["kod_pemaju"] = dev["kod_pemaju"] or str(h.get("kod_pemaju") or "").strip()
            hit = {"nama": (h.get("nama") or "").strip(), "company": dev,
                   "units": prior["units"] if prior else None}
            compare = lambda: row_match(p, hit, vouch, reg_names, tokens, place_of(p, places),
                                        own in AREA_TRACKERS)
            verdict, why, more = compare()
            if prior is not None:
                # Already raised as this tracker's new SPV, and it fits this
                # code-less row: say so, so accepting it fills the row instead
                # of appending a duplicate. Hanya Wahyu's 31436-1 was both.
                if verdict == "row":
                    prior.update(kind="name-match", label=(p.get("project") or "").strip(),
                                 why=with_record(on_record.get(dev["kod_pemaju"]) or {}, why))
                continue
            if not verdict and not more:
                continue
            detail, reached = fetch(hid, net)
            if not reached or detail is None:
                continue
            row = detail_row(hid, detail)
            at = detail.get("projek") or {}
            hit.update(units=row["units"] or 0,
                       where="%s %s" % (at.get("daerah") or "", at.get("negeri") or ""))
            verdict, why, _ = compare()
            if not verdict or verdict == "company" and dev["kod_pemaju"] in quiet:
                continue
            row.update(first_seen=today, trackers=own,
                       why=with_record(on_record.get(dev["kod_pemaju"]) or {}, why),
                       kind="name-match" if verdict == "row" else "new-spv",
                       label=(p.get("project") or "").strip() if verdict == "row" else dev["nama_pemaju"])
            finds.append(row)

    # A phase under a developer code she named for a code-less row is offered
    # on that row whatever it is called: show what fits and what does not.
    for f in finds:
        if f["kind"] == "name-match" and not f.get("why"):
            p = next((p for p in projects if p.get("tracker") == f["trackers"].split(";")[0]
                      and (p.get("project") or "").strip() == f["label"]), None)
            if p:
                hit = {"nama": f["nama"], "units": f["units"] or 0,
                       "company": vouch.devs.get(f["kod_pemaju"], {"nama_pemaju": f["pemaju"]})}
                f["why"] = row_match(p, hit, vouch, reg_names, name_tokens(p["project"]),
                                     place_of(p, places), p["tracker"] in AREA_TRACKERS)[1]

    # --- 3. re-check anything known but still unlicensed ---
    pending = [x for x in extra if split_code(x.get("value"))
               and (x.get("value") or "").strip() not in seen_codes]
    for x in pending:
        if out_of_time("permit re-check"):
            break
        v = x["value"].strip()
        detail, reached = fetch(v, net)
        if not reached or detail is None:
            continue
        row = detail_row(v, detail)
        row.update(first_seen=today if row["permit_mula"] else "",
                   kind="permit-issued" if row["permit_mula"] else "permit-pending",
                   trackers=(x.get("trackers") or "").replace(",", ";"),
                   label=(x.get("label") or "").strip())
        finds.append(row)
    for r in state:
        if out_of_time("permit re-check"):
            break
        if (r.get("permit_mula") or r.get("kind") in RESOLVED_KINDS
                or r["kod_projek"] in {f["kod_projek"] for f in finds}):
            continue
        detail, reached = fetch(r["kod_projek"], net)
        if not reached or detail is None:
            continue
        fresh = detail_row(r["kod_projek"], detail)
        if fresh["permit_mula"] and r.get("kind") in GUESS_KINDS:
            # A guess stays a guess when its permit arrives: turning it into
            # permit-issued would auto-add it, and a name match added that way
            # duplicates the code-less row it was matched to.
            r.update(permit_mula=fresh["permit_mula"], units=fresh["units"] or r.get("units", ""))
            updated += 1
        elif fresh["permit_mula"]:
            r.update(permit_mula=fresh["permit_mula"], units=fresh["units"] or r.get("units", ""),
                     first_seen=today, kind="permit-issued")
            updated += 1

    # --- 4. developers with a licence and no project yet ---
    # Read last: it must never cost a project its place. Nothing it finds goes
    # near projects.csv; a company is only ever put to her (new_developers.py).
    try:
        if not out_of_time("developer licences"):
            answered = {(x.get("value") or "").split("-")[0].strip() for x in extra}
            record, _, arrived = ND.run(projects, state + finds, answered, sweep, deadline, dry)
            by_kod = {r["kod_pemaju"]: r for r in record}
            for kod in arrived:
                # Registered below the project list's reach: ask for its phases.
                rec = by_kod[kod]
                t, why = rec["tracker"], rec["why"]
                if rec["status"] == "dismissed":
                    t, why = judge_again(kod, vouch, deadline)
                    if not t:
                        continue
                for n in range(1, MAX_NEW_PER_DEV + 1):
                    code = f"{kod}-{n}"
                    if code in seen_codes or code in {f["kod_projek"] for f in finds}:
                        continue
                    detail, reached = fetch(code, net)
                    if reached and detail is not None:
                        finds.append(dict(detail_row(code, detail), first_seen=today, kind="new-spv",
                                          trackers=t, label=rec["nama"], why=with_record(rec, why)))
            for f in finds:
                r = by_kod.get(f["kod_pemaju"])
                if r and r["status"] in ("check", "accepted"):
                    r.update(status="project", projek=f["kod_projek"])
            if not dry:
                ND.write_record(record)
    except Exception as e:                             # noqa: BLE001
        print(f"developer licences skipped ({e})")

    # A find that already holds a permit joins its developer tracker now;
    # everything else waits in the watch file and is re-checked each run.
    # name-match and new-spv are guesses for her to confirm -- never added.
    licensed = [f for f in finds if f.get("permit_mula") and str(f.get("units") or "").strip()
                and f.get("kind") not in GUESS_KINDS]
    licensed += [r for r in state if r.get("kind") == "permit-issued"]
    added = [] if dry else auto_add(licensed, os.path.join(ROOT, "projects.csv"))
    for r in finds + state:
        if r["kod_projek"] in added:
            r["kind"] = "added"

    rows = state + [f for f in finds if f["kod_projek"] not in seen_codes]
    rows.sort(key=lambda r: (r.get("first_seen") or "", r["kod_projek"]), reverse=True)

    for f in finds:
        print("FOUND %-10s %-36s | %-30s | units=%-6s permit=%s | %s %s"
              % (f["kod_projek"], f["nama"][:36], f["pemaju"][:30],
                 f["units"], f["permit_mula"] or "-", f["kind"], f["trackers"]))
    print("watched %d developer codes | %d new, %d permit updates, %d unreachable"
          % (len(dev_trackers), len([f for f in finds if f["kod_projek"] not in seen_codes]),
             updated, unreachable))
    if stopped:
        print(f"out of time after {BUDGET_MIN:.0f} minutes; cut short: "
              + ", ".join(stopped) + ". Whatever was found is kept below.")

    if dry:
        print("--dry-run: nothing written")
        return
    os.makedirs(os.path.dirname(WATCH), exist_ok=True)
    with open(WATCH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    print("wrote", os.path.relpath(WATCH, ROOT), f"({len(rows)} rows)")

    # Written only when it changes, so a normal day commits nothing new: a
    # finished walk clears it, a cut-short walk names where to start next.
    new_progress = {"resume_from": resume_next, "stopped_on": today} if resume_next else {}
    if new_progress != progress:
        if new_progress:
            with open(PROGRESS, "w", encoding="utf-8") as f:
                json.dump(new_progress, f, indent=1)
                f.write("\n")
        elif os.path.exists(PROGRESS):
            os.remove(PROGRESS)

    if index_new and os.path.exists(INDEX):
        with open(INDEX, newline="", encoding="utf-8") as f:
            idx_fields = next(csv.reader(f))
        with open(INDEX, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=idx_fields, lineterminator="\n")
            for r in index_new:
                w.writerow({k: r.get(k, "") for k in idx_fields})
        print("index topped up with", len(index_new), "new registrations")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                            # noqa: BLE001
        # A watch that fails must never take the day's scrape down with it.
        print(f"watch_developers: giving up quietly ({e})")
