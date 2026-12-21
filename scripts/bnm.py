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
"""
import csv
import io
import json
import os
import sys
import time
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


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "due":
        d = due()
        print("Bank Negara loans: a read is due." if d else "Bank Negara loans: read within the last 7 days.")
        return 0 if d else 1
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
