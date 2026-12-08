#!/usr/bin/env python3
"""DOSM household income for the Market page (agreed with her 8 Dec 2026).

OpenDOSM's Household Income Survey (HIES) by state and district, for the four
states the Market page covers: Kuala Lumpur, Selangor, Putrajaya and Johor.
The Market page shows it next to NAPIC's prices for the same district, as
"typical home price / a year's household income" with the median-multiple
bands (Demographia; also used by Khazanah Research Institute for Malaysia):
3.0 or under affordable, 3.1-4.0 moderately, 4.1-5.0 seriously, over 5.0
severely unaffordable.

- Survey years: 2019, 2022, 2024 by district (2020 by state only, not used). The next
  survey is expected every 2-3 years, so `due` asks DOSM once a month and the
  files change only when DOSM's figures do (the output is sorted, so the same
  figures give the same bytes).
- DOSM has no 2024 district row for Kuala Lumpur or Putrajaya: each is one
  district, so the state's 2024 row stands in, marked `state_level`.
- Names follow NAPIC's (the Market page's): DOSM's "Ulu Langat" is NAPIC's
  "Hulu Langat", "W.P. Kuala Lumpur" is "Kuala Lumpur".

  python scripts/dosm.py due               # exit 0 when a read is due (30 days)
  python scripts/dosm.py update            # read DOSM, write data/dosm_*.json
  python scripts/dosm.py update --from F   # build from a saved reply (testing)
"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
INCOME = os.path.join(DATA, "dosm_income.json")
SOURCE = os.path.join(DATA, "dosm_source.json")
API = "https://api.data.gov.my/data-catalogue"
UA = "Mozilla/5.0 (compatible; teduh-tracker)"
SETS = ["hh_income_state", "hh_income_district", "hh_poverty_district", "hies_state", "hies_district"]
STATES = {"W.P. Kuala Lumpur": "Kuala Lumpur", "Selangor": "Selangor",
          "W.P. Putrajaya": "Putrajaya", "Johor": "Johor"}
DISTRICTS = {"Ulu Langat": "Hulu Langat", "Ulu Selangor": "Hulu Selangor",
             "W.P. Kuala Lumpur": "Kuala Lumpur", "W.P. Putrajaya": "Putrajaya"}
FIRST_YEAR = 2019          # the first year with district figures
BANDS = [[3.0, "Affordable"], [4.0, "Moderately unaffordable"], [5.0, "Seriously unaffordable"],
         [None, "Severely unaffordable"]]


def fetch():
    """Every row of each dataset in the four states, as DOSM gives them."""
    out = {}
    for ds in SETS:
        req = urllib.request.Request(f"{API}?id={ds}&limit=20000", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            rows = json.load(r)
        out[ds] = [x for x in rows if x.get("state") in STATES]
        if not out[ds]:
            raise RuntimeError(f"{ds}: no rows for the four states")
        time.sleep(1)
    return out


def num(v):
    return None if v is None or v == "" else (round(v) if isinstance(v, float) and v > 100 else v)


def build(raw):
    """{years, bands, states: {state: {year: {...}}}, districts: {"state|district": {...}}}."""
    def yr(r):
        return r["date"][:4]

    states, districts = {}, {}

    def put(box, key, year, **kv):
        cell = box.setdefault(key, {}).setdefault(year, {})
        for k, v in kv.items():
            if v is not None:
                cell[k] = num(v)

    for r in raw.get("hh_income_state", []):
        if int(yr(r)) >= FIRST_YEAR:
            put(states, STATES[r["state"]], yr(r), median=r.get("income_median"), mean=r.get("income_mean"))
    for r in raw.get("hies_state", []):
        put(states, STATES[r["state"]], yr(r), spend=r.get("expenditure_mean"), poverty=r.get("poverty"),
            gini=r.get("gini"), median=r.get("income_median"), mean=r.get("income_mean"))

    def dkey(r):
        return STATES[r["state"]] + "|" + DISTRICTS.get(r["district"], r["district"])
    for r in raw.get("hh_income_district", []):
        put(districts, dkey(r), yr(r), median=r.get("income_median"), mean=r.get("income_mean"))
    for r in raw.get("hh_poverty_district", []):
        put(districts, dkey(r), yr(r), poverty=r.get("poverty_absolute"))
    for r in raw.get("hies_district", []):
        put(districts, dkey(r), yr(r), spend=r.get("expenditure_mean"), gini=r.get("gini"))

    # KL and Putrajaya are one district each: the state's row fills a missing
    # survey year (never 2020, which DOSM published by state only).
    survey = {y for v in districts.values() for y, c in v.items() if "median" in c}
    for key, years in districts.items():
        st, d = key.split("|")
        if d != st:
            continue
        for y, s in states.get(st, {}).items():
            if y in survey and "median" in s and "median" not in years.get(y, {}):
                cell = years.setdefault(y, {})
                for k, v in s.items():
                    cell.setdefault(k, v)
                cell["state_level"] = True

    all_years = sorted({y for v in districts.values() for y in v if "median" in v[y]})
    return {"years": all_years, "bands": BANDS,
            "states": {k: dict(sorted(v.items())) for k, v in sorted(states.items())},
            "districts": {k: dict(sorted(v.items())) for k, v in sorted(districts.items())}}


def load_source():
    try:
        with open(SOURCE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def load():
    try:
        with open(INCOME, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def due(max_days=30):
    read = load_source().get("read")
    if not read or not os.path.exists(INCOME):
        return True
    return time.time() - time.mktime(time.strptime(read, "%Y-%m-%d")) >= max_days * 86400


def save(income):
    with open(INCOME, "w", encoding="utf-8") as f:
        json.dump(income, f, ensure_ascii=False, indent=1, sort_keys=False)
        f.write("\n")
    with open(SOURCE, "w", encoding="utf-8") as f:
        json.dump({"url": API, "datasets": SETS, "read": time.strftime("%Y-%m-%d", time.gmtime()),
                   "years": income["years"], "districts": len(income["districts"])}, f, indent=1)
        f.write("\n")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "due":
        d = due()
        print("DOSM income: a monthly read is due." if d else "DOSM income: read within the last 30 days.")
        return 0 if d else 1
    if cmd == "update":
        if "--from" in argv:
            with open(argv[argv.index("--from") + 1], encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = fetch()
        income = build(raw)
        before = load()
        save(income)
        print(f"DOSM income: {len(income['districts'])} districts, survey years {', '.join(income['years'])}"
              + ("; unchanged." if before == income else "; figures changed."))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
