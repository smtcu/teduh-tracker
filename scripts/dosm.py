#!/usr/bin/env python3
"""DOSM household income for the Market page (agreed with her 8 Dec 2026).

OpenDOSM's Household Income Survey (HIES) by state and district, for the four
states the Market page covers: Kuala Lumpur, Selangor, Putrajaya and Johor.
The Market page shows each area's household income (median and mean),
spending and poverty, and which B40 / M40 / T20 group its median household
is in. Her call, 10 Dec 2026: income and group, no "typical price / a
year's income" ratio (it was on the page from 8 Dec with the median-multiple
bands, and was taken off).

- Exact figures only (her call, 10 Dec 2026). For each district: the whole
  per cent of households in its state and in Malaysia that its median
  household out-earns (`above_state`, `above_malaysia`); for each state: the
  per cent of its households on each side of Malaysia's B40 / T20 lines
  (`groups[state][year]["national"]`). Both are read off DOSM's percentile
  ranges, so they are exact to within one percentile. A district's own
  B40 / M40 / T20 split is not published and is not estimated: a fitted
  income curve, tried on the states, missed the real split by up to 8 points.
- B40 / M40 / T20 come from DOSM's income percentiles (hies_state_percentile,
  hies_malaysia_percentile), which exist by state and for Malaysia only --
  never by district. B40 = up to the 40th percentile's maximum, M40 = the
  41st's minimum to the 80th's maximum, T20 = from the 81st's minimum; each
  group's mean is the mean of its percentiles' means (each percentile is a
  hundredth of the households). Malaysia 2022: B40 up to RM 5,251, mean
  RM 3,401, as DOSM publishes.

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
SETS = ["hh_income_state", "hh_income_district", "hh_poverty_district", "hies_state", "hies_district",
        "hies_state_percentile", "hies_malaysia_percentile"]
NATIONAL = {"hies_malaysia_percentile"}          # no state column: Malaysia as a whole
LIMIT = 20000
# hies_state_percentile is 400 rows per state and survey: 19,200 for 2019-2024,
# 25,600 once a fourth survey is out. Asking one state at a time with DOSM's
# filter= (tried 10 Dec 2026) came back without two of the five places, so
# the whole set is asked for.
LIMITS = {"hies_state_percentile": 60000}
STATES = {"W.P. Kuala Lumpur": "Kuala Lumpur", "Selangor": "Selangor",
          "W.P. Putrajaya": "Putrajaya", "Johor": "Johor"}
DISTRICTS = {"Ulu Langat": "Hulu Langat", "Ulu Selangor": "Hulu Selangor",
             "W.P. Kuala Lumpur": "Kuala Lumpur", "W.P. Putrajaya": "Putrajaya"}
FIRST_YEAR = 2019          # the first year with district figures
GROUPS = {"b40": (1, 40), "m40": (41, 80), "t20": (81, 100)}


def get(ds):
    limit = LIMITS.get(ds, LIMIT)
    req = urllib.request.Request(f"{API}?id={ds}&limit={limit}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        rows = json.load(r)
    print(f"  {ds}: {len(rows)} rows")
    if len(rows) >= limit:            # DOSM cut the reply short: never build on part of it
        raise RuntimeError(f"{ds}: {len(rows)} rows, the most one request returns -- some may be missing")
    time.sleep(1)
    return rows


def fetch():
    """Every row of each dataset in the four states (and Malaysia), as DOSM gives them."""
    out = {}
    for ds in SETS:
        rows = get(ds)
        out[ds] = rows if ds in NATIONAL else [x for x in rows if x.get("state") in STATES]
        if not out[ds]:
            raise RuntimeError(f"{ds}: no rows for the four states")
    return out


def percentiles(raw):
    """{(place, year): {(variable, percentile): income}} for the states and Malaysia.
    DOSM leaves the 1st percentile's minimum and the 100th's maximum blank."""
    cells = {}
    for ds in ("hies_state_percentile", "hies_malaysia_percentile"):
        for r in raw.get(ds, []):
            place = "Malaysia" if ds in NATIONAL else STATES.get(r.get("state"))
            if not place or int(r["date"][:4]) < FIRST_YEAR or r.get("income") is None:
                continue
            cells.setdefault((place, r["date"][:4]), {})[(r["variable"], int(r["percentile"]))] = r["income"]
    return {k: v for k, v in cells.items() if all(("minimum", p) in v and ("maximum", p - 1) in v for p in range(2, 101))}


def share_below(t, income):
    """Per cent of households earning no more than `income`, read off DOSM's
    percentile ranges -- exact to within the one percentile it falls in,
    straight-line inside it."""
    for p in range(1, 101):
        lo, hi = t.get(("minimum", p), 0), t.get(("maximum", p), float("inf"))
        if income < lo:
            return p - 1
        if income <= hi:
            return p - 1 + ((income - lo) / (hi - lo) if hi not in (lo, float("inf")) else 0)
    return 100


def groups(raw, cuts=None):
    """B40 / M40 / T20 a month, by state and for Malaysia:
    {place: {year: {"b40": {"max", "mean"}, "m40": {"min", "max", "mean"}, "t20": {"min", "mean"},
                    "national": {"b40", "m40", "t20"}}}}.
    "national" (states only) is the per cent of the state's households on each
    side of Malaysia's lines; M40 is what is left, so the three add to 100.
    A year missing any percentile is left out rather than guessed."""
    cuts = percentiles(raw) if cuts is None else cuts
    out = {}
    for (place, y), t in sorted(cuts.items()):
        try:
            mean = {g: round(sum(t[("mean", p)] for p in range(a, b + 1)) / (b - a + 1)) for g, (a, b) in GROUPS.items()}
            out.setdefault(place, {})[y] = {
                "b40": {"max": round(t[("maximum", 40)]), "mean": mean["b40"]},
                "m40": {"min": round(t[("minimum", 41)]), "max": round(t[("maximum", 80)]), "mean": mean["m40"]},
                "t20": {"min": round(t[("minimum", 81)]), "mean": mean["t20"]}}
        except KeyError:
            continue
    for (place, y), t in cuts.items():
        nat = cuts.get(("Malaysia", y))
        if place == "Malaysia" or not nat or y not in out.get(place, {}):
            continue
        b = round(share_below(t, nat[("maximum", 40)]))
        top = round(100 - share_below(t, nat[("maximum", 80)]))
        out[place][y]["national"] = {"b40": b, "m40": 100 - b - top, "t20": top}
    return out


def placed(cell, cuts, state, y):
    """Where a median household sits: the whole per cent of households in its
    state and in Malaysia that earn less ("earns more than X%")."""
    for key, place in (("above_state", state), ("above_malaysia", "Malaysia")):
        t = cuts.get((place, y))
        if t and cell.get("median") is not None:
            cell[key] = int(share_below(t, cell["median"]))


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

    cuts = percentiles(raw)
    for key, years in districts.items():
        for y, cell in years.items():
            placed(cell, cuts, key.split("|")[0], y)
    for st, years in states.items():
        for y, cell in years.items():
            placed(cell, cuts, st, y)
    all_years = sorted({y for v in districts.values() for y in v if "median" in v[y]})
    return {"years": all_years, "groups": groups(raw, cuts),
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
        print("B40 / M40 / T20: " + "; ".join(f"{k} {', '.join(v)}" for k, v in income["groups"].items()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
