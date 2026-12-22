#!/usr/bin/env python3
"""Bank Negara property-loan approvals for the Market page's Buyers tab
(agreed with her 21 Dec 2026: show both homes only and all property).

Bank Negara's open data (data.bnm.gov.my), dataset loans_purpose_monthly:
for each month, the loans the whole banking system was asked for (`applied`)
and agreed to (`approved`), by purpose, in RM. Two purposes are kept:
residential_property (homes) and non_residential_property (shops, offices,
factories, land). The page shows, for Malaysia as a whole (Bank Negara
publishes no state split):

- homes only:   residential approved / residential applied
- all property: (residential + non-residential approved) /
                (residential + non-residential applied)

Exact figures only: the rates are worked out from Bank Negara's own amounts,
nothing is smoothed or estimated. The series starts July 2021 (the first
month in the dataset). A month with either amount missing is left out, never
filled.

Terms: "Data and information are subject to Terms of Use for BNM Datasets"
-- the page carries that line under the figures.

Bank Negara publishes about a month after the month ends, so `due` asks once
every 7 days; the output is sorted and rounded to whole ringgit, so an
unchanged file gives the same bytes and commits only data/bnm_source.json.

  python scripts/bnm.py due               # exit 0 when a read is due (7 days)
  python scripts/bnm.py update            # read Bank Negara, write data/bnm_*.json
  python scripts/bnm.py update --from F   # build from a saved CSV (testing)

OPR and SBR (added 21 Dec 2026, her call: a card on the Buyers tab).
Bank Negara's API (api.bnm.gov.my/public/opr/year/YYYY) lists every Monetary
Policy Committee decision: its date, the change and the new OPR, from 26 May
2004. The SBR is the OPR at every bank from 1 August 2022 (Bank Negara's
Reference Rate Framework; Quarterly Bulletin 2Q 2022 box article), so the
same list gives both; before that each bank had its own Base Rate, which
the API no longer holds. Banks apply a change a few days after the decision
(after the 9 Jul 2025 cut: Maybank 11 Jul, CIMB 14 Jul, HSBC 17 Jul).

The decisions are data/bnm_opr.json, [date, change, OPR after], oldest
first. The first read takes every year from 2004; after that each morning
asks for last year and this year only (two requests) and writes the file
only when a decision was added or changed, so a quiet day commits nothing.
Every decision must equal the one before plus its change; a list that does
not, or that loses a decision already saved, is not saved.

The API carries no future dates: data/bnm_mpc_dates.csv holds the coming
meeting dates by hand, from the schedule in Bank Negara's November Monetary
Policy Statement (once a year).

  python scripts/bnm.py opr               # read the OPR decisions (daily)
  python scripts/bnm.py opr --all         # read every year from 2004 again
"""
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
LOANS = os.path.join(DATA, "bnm_loans.json")
SOURCE = os.path.join(DATA, "bnm_source.json")
URL = "https://data.bnm.gov.my/dataset/loans_purpose_monthly.csv"
UA = "Mozilla/5.0 (compatible; teduh-tracker)"
INSTITUTION = "banking_system"
PURPOSES = {"residential_property": "homes", "non_residential_property": "nonres"}
TERMS = "Data and information are subject to Terms of Use for BNM Datasets"
MIN_MONTHS = 24            # fewer than this and the file is not what it should be: keep the old one
OPR = os.path.join(DATA, "bnm_opr.json")
MPC_DATES = os.path.join(DATA, "bnm_mpc_dates.csv")
OPR_URL = "https://api.bnm.gov.my/public/opr/year/{year}"
OPR_FIRST_YEAR = 2004      # the API's first decision is 26 May 2004
SBR_FROM = "2022-08-01"    # the SBR is the OPR at every bank from this day
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "text/csv,*/*"})
    with urllib.request.urlopen(req, timeout=90) as r:
        body = r.read()
    print(f"  {URL}: {len(body):,} bytes")
    return body.decode("utf-8-sig")


def num(v):
    v = (v or "").strip().replace(",", "")
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def build(text):
    """CSV text -> {"months": [...], "homes": {"applied","approved"}, "nonres": {...}}.
    Amounts in whole RM; a month is kept only when all four amounts are there."""
    rows = list(csv.DictReader(io.StringIO(text)))
    need = {"date", "institution", "purpose", "applied", "approved"}
    if not rows or not need <= set(rows[0]):
        raise RuntimeError(f"Bank Negara's file has no {sorted(need - set(rows[0] if rows else []))} column")
    cell = {}
    for r in rows:
        if r["institution"].strip() != INSTITUTION or r["purpose"].strip() not in PURPOSES:
            continue
        month = r["date"].strip()[:7]                     # 2026-10-01 -> 2026-10
        if len(month) != 7 or month[4] != "-":
            continue
        cell[(month, PURPOSES[r["purpose"].strip()])] = (num(r["applied"]), num(r["approved"]))
    months, left_out = [], []
    for m in sorted({m for m, _ in cell}):
        vals = [cell.get((m, p)) for p in ("homes", "nonres")]
        if any(v is None or None in v or v[0] <= 0 for v in vals):
            left_out.append(m)
            continue
        months.append(m)
    out = {"months": months, "left_out": left_out}
    for p in ("homes", "nonres"):
        out[p] = {"applied": [round(cell[(m, p)][0]) for m in months],
                  "approved": [round(cell[(m, p)][1]) for m in months]}
    return out


def rates(loans, i):
    """(homes %, all property %) for month index i, one decimal, from the amounts."""
    h, n = loans["homes"], loans["nonres"]
    homes = 100 * h["approved"][i] / h["applied"][i]
    allp = 100 * (h["approved"][i] + n["approved"][i]) / (h["applied"][i] + n["applied"][i])
    return round(homes, 1), round(allp, 1)


def load():
    try:
        with open(LOANS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_source():
    try:
        with open(SOURCE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def due(max_days=7):
    read = load_source().get("read")
    if not read or not os.path.exists(LOANS):
        return True
    return time.time() - time.mktime(time.strptime(read, "%Y-%m-%d")) >= max_days * 86400


def save(loans):
    with open(LOANS, "w", encoding="utf-8") as f:
        json.dump(loans, f, separators=(",", ":"))
        f.write("\n")
    with open(SOURCE, "w", encoding="utf-8") as f:
        json.dump({"url": URL, "institution": INSTITUTION, "terms": TERMS,
                   "read": time.strftime("%Y-%m-%d", time.gmtime()),
                   "first": loans["months"][0], "newest": loans["months"][-1],
                   "months": len(loans["months"])}, f, indent=1)
        f.write("\n")


def opr_year(year):
    """The API's decisions for one year, as [date, change, OPR after]; [] for a year with none."""
    req = urllib.request.Request(OPR_URL.format(year=year),
                                 headers={"User-Agent": UA, "Accept": "application/vnd.BNM.API.v1+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r).get("data")
    except urllib.error.HTTPError as e:
        if e.code == 404:                      # "No records found."
            return []
        raise
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise RuntimeError(f"Bank Negara's OPR answer for {year} has no list of decisions")
    out = []
    for d in data:
        date, ch, lv = d.get("date"), d.get("change_in_opr"), d.get("new_opr_level")
        if not (isinstance(date, str) and DATE.match(date) and date[:4] == str(year)
                and isinstance(ch, (int, float)) and isinstance(lv, (int, float))):
            raise RuntimeError(f"Bank Negara's OPR answer for {year} has a decision without a date, change or level: {d}")
        out.append([date, round(float(ch), 2), round(float(lv), 2)])
    return out


def opr_check(decisions):
    """Problems with a list of decisions: out of order, a date twice, or an
    OPR that is not the one before plus the change."""
    bad = []
    for a, b in zip(decisions, decisions[1:]):
        if b[0] <= a[0]:
            bad.append(f"{b[0]} is not after {a[0]}")
        elif round(a[2] + b[1], 2) != round(b[2], 2):
            bad.append(f"{b[0]}: {a[2]} {b[1]:+} does not make {b[2]}")
    return bad


def opr_merge(saved, years, read):
    """saved decisions with the years read replaced by what was read.
    -> (decisions, problems)."""
    keep = [d for d in saved if int(d[0][:4]) not in years]
    new = sorted(keep + read)
    problems = opr_check(new)
    lost = sorted({d[0] for d in saved} - {d[0] for d in new})
    if lost:
        problems.append("decisions already saved are missing from Bank Negara's answer: " + ", ".join(lost))
    return new, problems


def opr_load():
    try:
        with open(OPR, encoding="utf-8") as f:
            return json.load(f)["decisions"]
    except (OSError, ValueError, KeyError):
        return []


def opr_save(decisions):
    with open(OPR, "w", encoding="utf-8") as f:
        f.write('{"source":"' + OPR_URL.format(year="YYYY") + '","sbr_from":"' + SBR_FROM + '","decisions":[\n')
        f.write(",\n".join(json.dumps(d, separators=(",", ":")) for d in decisions))
        f.write("\n]}\n")


def mpc_dates():
    """The coming meeting dates kept by hand: [(date, source)], with what is wrong in the file."""
    rows, bad = [], []
    try:
        with open(MPC_DATES, encoding="utf-8") as f:
            for i, r in enumerate(csv.DictReader(f), 2):
                d = (r.get("date") or "").strip()
                try:
                    time.strptime(d, "%Y-%m-%d")
                except ValueError:
                    bad.append(f"line {i}: {d!r} is not a date like 2027-01-21")
                    continue
                rows.append((d, (r.get("source") or "").strip()))
    except OSError:
        return [], []
    ds = [d for d, _ in rows]
    if ds != sorted(set(ds)):
        bad.append("the dates are not in order, or one is there twice")
    return rows, bad


def opr_update(full=False):
    saved = opr_load()
    this = int(time.strftime("%Y", time.gmtime(time.time() + 8 * 3600)))   # Malaysia's year
    years = range(OPR_FIRST_YEAR, this + 1) if full or not saved else range(this - 1, this + 1)
    read = []
    for y in years:
        read += opr_year(y)
        if len(years) > 2:
            time.sleep(0.5)
    if not read:
        print("Bank Negara OPR: no decisions in the answer -- not saved.")
        return 1
    new, problems = opr_merge(saved, set(years), read)
    if problems:
        print("Bank Negara OPR: not saved --\n  " + "\n  ".join(problems))
        return 1
    last = new[-1]
    if new == saved:
        print(f"Bank Negara OPR: unchanged ({len(new)} decisions, newest {last[0]}: {last[2]:.2f}%).")
        return 0
    opr_save(new)
    added = [d for d in new if d not in saved]
    print(f"Bank Negara OPR: {len(new)} decisions, {new[0][0]} to {last[0]}; {len(added)} new or changed.")
    for d in added[-6:]:
        print(f"  {d[0]}: {'held' if not d[1] else f'{d[1]:+.2f}'} -> {d[2]:.2f}%")
    future = [d for d, _ in mpc_dates()[0] if d > last[0]]
    print("  next meeting: " + (future[0] if future else "none in data/bnm_mpc_dates.csv -- add Bank Negara's next schedule"))
    return 0


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "due":
        d = due()
        print("Bank Negara loans: a read is due." if d else "Bank Negara loans: read within the last 7 days.")
        return 0 if d else 1
    if cmd == "opr":
        return opr_update(full="--all" in argv)
    if cmd == "update":
        if "--from" in argv:
            with open(argv[argv.index("--from") + 1], encoding="utf-8-sig") as f:
                text = f.read()
        else:
            text = fetch()
        loans = build(text)
        if len(loans["months"]) < MIN_MONTHS:
            print(f"Bank Negara loans: only {len(loans['months'])} months in the file -- not saved.")
            return 1
        before = load()
        save(loans)
        last = len(loans["months"]) - 1
        homes, allp = rates(loans, last)
        print(f"Bank Negara loans: {loans['months'][0]} to {loans['months'][-1]} ({last + 1} months)"
              + ("; unchanged." if before == loans else "; figures changed."))
        print(f"  {loans['months'][-1]}: homes {homes}% approved, all property {allp}%")
        if loans["left_out"]:
            print("  left out (an amount missing): " + ", ".join(loans["left_out"]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
