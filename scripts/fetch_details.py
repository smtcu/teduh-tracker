#!/usr/bin/env python3
"""Built % and handover date per TEDUH code -> data/teduh_detail.csv.

  python3 scripts/fetch_details.py [--all | --new] [--dry-run]

--new reads only codes never read, for a run that adds projects during the day.

Website only (agreed 8 Dec 2026, with the prices -- see prices.py). These
two live on TEDUH's project page (/api/projek-swasta/{code}), which the
daily scrape does not read. Reading it for all ~930 codes every day would
add ~17 minutes a run, ~510 GitHub minutes a month, so each run reads a
seventh of them (SHARE): codes never read first, then the oldest. Every code
is refreshed about once a week, a new code on its first day. Her call:
weekly is fine.

Per code: TEDUH's construction progress (status.rows[].peratus, weighted by
units where a code has several components), its overall status, the first
SPA date, the handover (vacant possession) date under the SPA, and an
approved extension with the new date. On the site the tracker table shows a
project's latest handover across its codes, the panel lists each phase.

The same reply carries TEDUH's map pin for the project (`lat`, `lng`), so
each read also refreshes data/teduh_pins.csv for the Map page (10 Dec 2026),
at no extra request. A code read without a pin keeps a row with blank lat /
lng, so the page can say "TEDUH has no location" rather than "not read".

Network manners are fill_apdl.py's (fetch()): one request at a time, slowing
on 429. A code TEDUH cannot answer keeps its last reading; the step never
fails the run, and BUDGET_S stops it early on a bad day.
"""
import csv
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fill_apdl as FA

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "teduh_detail.csv")
FIELDS = ["code", "read", "built", "status", "first_spa", "handover",
          "extension", "handover_new"]
PINS = os.path.join(ROOT, "data", "teduh_pins.csv")
PIN_FIELDS = ["code", "lat", "lng", "read"]
SHARE = 7            # a seventh of the codes each run: each about once a week
BUDGET_S = 8 * 60    # stop asking after this many seconds; the rest wait
TODAY = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def parse(detail):
    """The FIELDS (bar code and read) from one project-page reply."""
    st = detail.get("status") if isinstance(detail.get("status"), dict) else {}
    pjb = detail.get("pjb") if isinstance(detail.get("pjb"), dict) else {}
    num = 0.0
    den = 0
    for r in st.get("rows") or []:
        try:
            pct = float(str(r.get("peratus", "")).replace(",", ""))
        except ValueError:
            continue
        n = r.get("unit") if isinstance(r.get("unit"), int) and r.get("unit") > 0 else 1
        num += pct * n
        den += n
    ext = str(pjb.get("tempohTambahanDiluluskan") or "").strip()
    return {
        "built": f"{num / den:.2f}" if den else "",
        "status": str(st.get("keseluruhan") or "").strip(),
        "first_spa": FA.iso(pjb.get("tarikhPjbPertama")),
        "handover": FA.iso(pjb.get("serahKosongIkutPjb")),
        "extension": "" if ext in ("", "-") else ext,
        "handover_new": FA.iso(pjb.get("serahKosongBaharuIkutPjbPertama")),
    }


def pin(detail):
    """TEDUH's map pin from one project-page reply: (lat, lng) as text, blank
    when TEDUH has none. The Map page checks it is in Malaysia and in the
    project's own state."""
    out = []
    for k in ("lat", "lng"):
        try:
            v = float(str(detail.get(k) or "").strip())
        except ValueError:
            v = 0.0
        out.append(f"{v:.6f}" if v else "")
    return tuple(out) if all(out) else ("", "")


def read_pins():
    if not os.path.exists(PINS):
        return {}
    with open(PINS, newline="", encoding="utf-8") as f:
        return {r["code"]: r for r in csv.DictReader(f)}


def main():
    args = sys.argv[1:]
    with open(os.path.join(ROOT, "projects.csv"), newline="", encoding="utf-8") as f:
        codes = []
        for p in csv.DictReader(f):
            for c in (p.get("code") or "").split(","):
                if c.strip() and c.strip() not in codes:
                    codes.append(c.strip())
    have = {}
    if os.path.exists(OUT):
        with open(OUT, newline="", encoding="utf-8") as f:
            have = {r["code"]: r for r in csv.DictReader(f)}

    # Never read first, then oldest; nothing already read today.
    due = sorted((c for c in codes if have.get(c, {}).get("read") != TODAY),
                 key=lambda c: (c in have, have.get(c, {}).get("read", ""), codes.index(c)))
    if "--new" in args:
        due = [c for c in due if c not in have]
    take = due if "--all" in args else due[:math.ceil(len(codes) / SHARE)]
    print(f"{len(codes)} codes; {sum(c not in have for c in codes)} never read; "
          f"reading {len(take)} today.", flush=True)

    pins = read_pins()
    state = {"pause": FA.PAUSE}
    started, done, missed = time.time(), 0, []
    for code in take:
        if time.time() - started > BUDGET_S:
            print(f"Budget spent after {done} codes; the rest wait for the next run.")
            break
        detail, reached = FA.fetch(code, state)
        if not isinstance(detail, dict):
            missed.append(code)
            if not reached:
                print("TEDUH not answering; stopping here.")
                break
            continue
        have[code] = {"code": code, "read": TODAY, **parse(detail)}
        lat, lng = pin(detail)
        pins[code] = {"code": code, "lat": lat, "lng": lng, "read": TODAY}
        done += 1

    print(f"Read {done}; no answer for {len(missed)}"
          + (f" ({', '.join(missed[:10])})" if missed else "") + ".")
    if "--dry-run" in args:
        for c in take[:done]:
            print(" ", have.get(c))
        return
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for c in sorted(have):
            if c in codes:                     # drop codes no longer tracked
                w.writerow({k: have[c].get(k, "") for k in FIELDS})
    with open(PINS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=PIN_FIELDS)
        w.writeheader()
        for c in sorted(pins):
            if c in codes:
                w.writerow({k: pins[c].get(k, "") for k in PIN_FIELDS})


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                     # never cost the run its figures
        print(f"fetch_details stopped: {type(e).__name__}: {e}", file=sys.stderr)
