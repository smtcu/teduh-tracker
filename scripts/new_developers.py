#!/usr/bin/env python3
"""New developer licences on TEDUH: is the company one of hers?

  python3 scripts/new_developers.py [--all] [--dry-run]

Her ask, 29 Dec 2026: "if the developer has no project code yet, but is likely
to be one of the developers, I want it as a banner for me to check. It doesn't
get a row in the table but it should be recorded" -- "for my approval".

TEDUH's page senarai-projek-berlesen lists DEVELOPERS, from the day the housing
licence is issued, months before the first project is registered: on the 44
newest tracked companies the licence came a median of 137 days before the first
sales permit. The rest of the launch watch reads the list of PROJECTS, so a
company with none was invisible to it.

Whose company it is: scripts/match_developers.py compares every detail TEDUH
prints about it with every tracked developer before it is offered.

data/teduh_new_developers.csv is the record, one line per company, status:

  check      waiting for her: a purple box on that developer's page
  accepted   hers: off the box, listed under "On record" on the page
  dismissed  not theirs, she says: the company is never offered again. Its
             first project is still compared afresh and, if the details match,
             put to her saying she dismissed the company (her call, 30 Dec
             2026: a wrong tap must not hide a project for good). Dismissing
             that project too is the end of it -- quiet()
  project    it has a project now; the watch raised that as an ordinary
             purple Check notice (new-spv), or she added it herself

Nothing here ever writes projects.csv. Her answers are files in
data/teduh_watch_resolved/ (scripts/apply_resolutions.py). A company only on
an area sheet is not offered: those sheets are hand-picked.

Each morning reads the newest codes, plus one older hundred in turn (every code
about once a fortnight): about ten questions. watch_developers.py runs it last,
inside its own time budget. --all reads every code from START.
"""
import csv
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from match_developers import Matcher
from teduh_ahead import ahead

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "data", "teduh_new_developers.csv")
COMPANIES = os.path.join(ROOT, "data", "teduh_companies.csv")
# What the project list prints about a developer and data/developers.csv lacks:
# the parent company, the old name, a second phone, the website.
CFIELDS = ["kod_pemaju", "nama_pemaju", "nama_lama", "ssm", "induk", "induk_no", "emel",
           "telefon", "telefon2", "web", "alamat_perniagaan", "alamat_daftar"]
FILL = 10                  # tracked companies not in COMPANIES yet, asked a morning
FIELDS = ["first_seen", "status", "answered", "kod_pemaju", "nama", "tracker",
          "why", "lesen", "lesen_mula", "emel", "telefon", "alamat", "projek"]
STATUSES = ("check", "accepted", "dismissed", "project")
START = 30000              # licences from about March 2022 on
LIST = "https://teduh.kpkt.gov.my/api/developer-swasta?page=%d&per_page=30&q=%s&type=kod"


def iso(d):
    """TEDUH's '09 Dec 2026' -> '2026-12-09'; '' for anything else."""
    try:
        return datetime.strptime((d or "").strip(), "%d %b %Y").date().isoformat()
    except ValueError:
        return ""


def from_list(r):
    """One row of TEDUH's developer list, in data/developers.csv's names."""
    mail = (r.get("emel") or "").strip()
    return {"kod_pemaju": str(r.get("kodPemaju") or "").strip(),
            "nama_pemaju": (r.get("namaPemaju") or "").strip(),
            "emel": mail if "@" in mail else "",
            "telefon": (r.get("telefon") or "").strip(),
            "alamat_perniagaan": (r.get("alamatPerniagaan") or "").strip(),
            "alamat_daftar": (r.get("alamatDaftar") or "").strip(),
            "web": (r.get("lamanWeb") or "").strip(),
            "lesen": (r.get("noLesen") or "").strip(),
            "lesen_mula": iso(r.get("lesenMula")),
            "projects": int(r.get("jumlahProjek") or 0)}


def from_sweep(pemaju):
    """The same from the developer inside a row of the PROJECT list, which has
    more: parent company, old name, second phone."""
    p = pemaju if isinstance(pemaju, dict) else {}
    get = lambda k: " ".join(str(p.get(k) or "").split())
    addr = lambda kind: ", ".join(a.strip(" ,") for a in
                                  [get("alamat_%s%d" % (kind, i)) for i in (1, 2, 3)] + [get("poskod_" + kind)]
                                  if a.strip(" ,"))
    return {"kod_pemaju": get("kod_pemaju"), "nama_pemaju": get("nama"), "nama_lama": get("nama_lama"),
            "ssm": get("no_ssm"), "induk": get("nama_pemaju_induk"), "induk_no": get("nossm_pemaju_induk"),
            "emel": get("emel"), "telefon": get("telefon"), "telefon2": get("telefon2"),
            "web": get("alamat_web"), "alamat_perniagaan": addr("perniagaan"),
            "alamat_daftar": addr("daftar")}


def read_record(path=RECORD):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_record(rows, path=RECORD):
    rows = sorted(rows, key=lambda r: -int(r["kod_pemaju"]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in FIELDS} for r in rows)


def hundreds(top, day, everything=False):
    """Which hundreds of codes to read: the newest and, in turn, one older."""
    first = START // 100
    last = (top + 30) // 100
    if everything:
        return list(range(first, last + 1))
    old = first + day.toordinal() % max(1, top // 100 - first + 1)
    return sorted({(top - 30) // 100, top // 100, last, old})


def read_list(starts, deadline=None, ask=ahead):
    """{code: from_list row} for every developer whose code begins with one of
    `starts` ('315' = 31500-31599; '31535' = that one). A page TEDUH does not
    answer is left out and said so; it is read again another day."""
    first = ask([((s, 1), LIST % (1, s)) for s in map(str, starts)], deadline)
    more = []
    for (s, _), (body, _ok) in first.items():
        last = int((((body or {}).get("meta") or {}).get("last_page")) or 1)
        more += [((s, n), LIST % (n, s)) for n in range(2, min(last, 10) + 1)]
    rest = ask(more, deadline) if more else {}
    got = {**first, **rest}
    missed = [k for k in [(str(s), 1) for s in starts] + [k for k, _ in more]
              if not (got.get(k) or (None,))[0]]
    if missed:
        print("developer list: no answer for", ", ".join("%s p%d" % m for m in missed))
    rows = [from_list(r) for body, _ok in got.values() for r in (body or {}).get("data") or []]
    return {r["kod_pemaju"]: r for r in rows
            if r["kod_pemaju"].isdigit() and int(r["kod_pemaju"]) >= START}


def quiet(record, watch):
    """Codes of companies she dismissed, and then a project of theirs too."""
    no = {r["kod_pemaju"] for r in watch if r.get("kind") == "dismissed"}
    return {r["kod_pemaju"] for r in record if r["status"] == "dismissed"} & no


def update(record, listed, matcher, skip, today):
    """Put new companies on the record, in memory. Returns the ones added.

    listed: read_list()'s rows. skip: company codes already tracked, or
    answered as a project notice. A company with a project is not for here:
    the watch raises its project instead.
    """
    known = {r["kod_pemaju"] for r in record}
    added = []
    for k in sorted(listed, key=int):
        d = listed[k]
        if k in known or k in skip or d["projects"] or not d["lesen_mula"]:
            continue
        t, _pts, details = matcher.match(d)
        if not t:
            continue
        why = matcher.told(details, t)
        added.append({"first_seen": today, "status": "check", "answered": "", "kod_pemaju": k,
                      "nama": d["nama_pemaju"], "tracker": t, "why": why, "lesen": d["lesen"],
                      "lesen_mula": d["lesen_mula"], "emel": d["emel"], "telefon": d["telefon"],
                      "alamat": d["alamat_perniagaan"], "projek": ""})
    record += added
    return added


def top_up(path, listed):
    """Fill companies TEDUH has added since the one-off crawl into
    data/developers.csv, so their phone and office can vouch for the next one.
    Returns how many. The file keeps its own line endings and order."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        cols, rows = reader.fieldnames, list(reader)
    at = {r["kod_pemaju"]: r for r in rows}
    n = 0
    for k, d in listed.items():
        r = at.get(k)
        if r is None or r.get("found") == "yes":
            continue
        r.update({c: d[c] for c in ("nama_pemaju", "emel", "telefon", "alamat_perniagaan",
                                    "alamat_daftar")}, found="yes",
                 status_pemaju="Aktif", bilangan_projek=str(d["projects"]))
        n += 1
    if n:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, lineterminator="\r\n")
            w.writeheader()
            w.writerows(rows)
    return n


def read_companies(path=COMPANIES):
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["kod_pemaju"]: r for r in csv.DictReader(f)}


def keep_companies(projects, sweep, deadline=None, ask=ahead, path=COMPANIES):
    """Save what today's project list prints about each developer, and ask for a
    few tracked ones it has not reached. Returns {code: row}."""
    import watch_developers as WD
    rows = read_companies(path)
    before = {k: dict(r) for k, r in rows.items()}
    last = {}
    for p in projects:
        for c in (p.get("code") or "").split(","):
            sp = WD.split_code(c)
            if sp:
                last[sp[0]] = max(last.get(sp[0], (0, "")), (sp[1], c.strip()))
    for it in reversed(list(sweep)):               # newest row of a company wins
        d = from_sweep(it.get("pemaju"))
        if d["kod_pemaju"].isdigit():
            rows[d["kod_pemaju"]] = d
    gone = [k for k in sorted(last, key=int, reverse=True) if k not in rows][:FILL]
    got = ask([(k, WD.search_url(last[k][1])) for k in gone], deadline) if gone else {}
    for k, (body, _ok) in got.items():
        for it in WD.search_rows(body):
            d = from_sweep(it.get("pemaju"))
            if d["kod_pemaju"] == k:
                rows[k] = d
                break
        else:
            if _ok:                                # TEDUH no longer lists it: do not ask daily
                rows[k] = {"kod_pemaju": k}
    if rows != before:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CFIELDS, lineterminator="\n", restval="", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows[k] for k in sorted(rows, key=int))
    return rows


def developers(sweep=()):
    """{code: row}: the crawl, the companies file, today's project list and the
    fresher emails. A blank never replaces something."""
    import watch_developers as WD
    out = {r["kod_pemaju"]: r for r in WD.read(WD.DEVELOPERS) if r.get("found") == "yes"}
    more = list(read_companies().values()) + [from_sweep(it.get("pemaju")) for it in sweep]
    for d in more:
        if d.get("nama_pemaju"):
            out[d["kod_pemaju"]] = {**out.get(d["kod_pemaju"], {}), **{k: v for k, v in d.items() if v}}
    for k, mail in WD.known_emails().items():
        if k in out and mail:
            out[k] = dict(out[k], emel=mail)
    return out


def build_matcher(projects, record, sweep=(), listed=None):
    import watch_developers as WD
    devs = developers(sweep)
    for k, d in (listed or {}).items():
        devs[k] = {**devs.get(k, {}), **{c: v for c, v in d.items() if v}}
    gone = {r["kod_pemaju"] for r in record if r["status"] == "dismissed"}
    # A company she approved vouches for the next one, like a tracked one.
    said = [{"tracker": r["tracker"], "code": r["kod_pemaju"] + "-0",
             "tracker_label": next((p.get("tracker_label") for p in projects
                                    if p.get("tracker") == r["tracker"]), "")}
            for r in record if r["status"] == "accepted"]
    domains = WD.domain_trackers(projects, {k: d.get("emel") for k, d in devs.items()})
    domains.update(WD.family_domains())
    return Matcher(projects + said, devs, WD.family_patterns(), domains, gone)


def run(projects, watch, skip=(), sweep=(), deadline=None, dry=False, everything=False, ask=ahead):
    """One morning's reading. Returns (record, listed, codes now with a project).

    watch: data/teduh_watch.csv's rows -- a company answered there as a project
    is not asked about again. The caller raises the projects.
    """
    import watch_developers as WD
    now = datetime.now(timezone(timedelta(hours=8))).date()
    first = not os.path.exists(RECORD)
    record = read_record()
    crawl = WD.read(WD.DEVELOPERS)
    top = max([int(r["kod_pemaju"]) for r in crawl if r.get("found") == "yes"]
              + [int(it.get("kod_pemaju") or 0) for it in sweep] + [START])
    starts = hundreds(top, now, everything or first)
    listed = read_list(starts, deadline, ask)
    # On until a hundred with nobody in it, however far behind `top` was.
    while any(k.startswith(str(starts[-1])) for k in listed) and len(starts) < 40:
        starts.append(starts[-1] + 1)
        listed.update(read_list(starts[-1:], deadline, ask))
    tracked = {sp[0] for p in projects for c in (p.get("code") or "").split(",")
               for sp in [WD.split_code(c)] if sp}
    done = tracked | set(skip) | {r.get("kod_pemaju") for r in watch}
    # Companies on record below the project list's reach are asked for by code.
    low = min([int(it.get("kod_pemaju") or 0) for it in sweep] or [0])
    # One she dismissed is followed until a project of it has been put to her.
    raised = {r.get("kod_pemaju") for r in watch}
    waiting = [r for r in record if r["status"] in ("check", "accepted")
               or r["status"] == "dismissed" and (r["kod_pemaju"] in tracked or r["kod_pemaju"] not in raised)]
    far = [r["kod_pemaju"] for r in waiting
           if r["kod_pemaju"] not in listed and (not low or int(r["kod_pemaju"]) <= low)]
    if far:
        listed.update(read_list(far, deadline, ask))
    for r in waiting:
        if r["kod_pemaju"] in tracked:
            r.update(status="project")
    arrived = [r["kod_pemaju"] for r in waiting if r["status"] != "project"
               and (listed.get(r["kod_pemaju"]) or {}).get("projects")]
    added = update(record, listed, build_matcher(projects, record, sweep, listed), done,
                   now.isoformat())
    for r in added:
        print("COMPANY %s %-42s %-15s %s" % (r["kod_pemaju"], r["nama"][:42], r["tracker"], r["why"]))
    print("developer licences: read %d companies (codes %s), %d new on record, %d waiting for her"
          % (len(listed), ", ".join(str(s) + "xx" for s in starts), len(added),
             sum(r["status"] == "check" for r in record)))
    if not dry:
        write_record(record)
        n = top_up(WD.DEVELOPERS, listed)
        if n:
            print("developers.csv topped up with", n, "companies")
    return record, listed, arrived


if __name__ == "__main__":
    import watch_developers as WD
    extra = {(x.get("value") or "").split("-")[0].strip() for x in WD.read(WD.EXTRA)}
    run(WD.read(os.path.join(ROOT, "projects.csv")), WD.read(WD.WATCH), extra,
        dry="--dry-run" in sys.argv, everything="--all" in sys.argv)
