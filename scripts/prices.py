#!/usr/bin/env python3
"""TEDUH unit prices -> one summary row per project, for the website.

Agreed with her 8 Dec 2026 (draft: drafts/tracker-prices-draft.html):

  - Website only. Nothing here reaches the Excel trackers or the PDFs.
  - Every price figure and every band uses the LIST price ("hargaJualan"),
    which every unit has, sold or not.
  - "SPA vs list" is the one place the signed price shows: "hargaSPJB" exists
    for sold units only ("-" for unsold) and is usually below list -- Mutiara
    Kempas 1-7 lists at RM 459,500, signed at RM 351,475.
  - The same bands for every project (BANDS), so projects can be compared.
  - Bumi-quota lots ("kuotaBumi" = "Ya") are counted for one line in the panel.

The unit list the scrape already downloads carries all of this, so the prices
cost no extra request. scrape_teduh.py calls unit_prices() on each code's
reply and summarise() on a project's units (all its codes together), and
writes the rows with save(); build_dashboard.py reads them with load().

  - Prices TEDUH plainly typed wrong (RM 910,827,145,041 at Phase A2, RM 1,240
    at Setia Eco Glades) are left out of every price figure and flagged with a
    short note (her call, 24 Dec 2026). See odd_list() and odd_spa(). The unit
    itself still counts in units and sold.

Counts here are TEDUH's own: a completed project whose unsold units have
dropped off TEDUH's listing has fewer units here than her total units.
"""
import csv
import json
import os
import re
import statistics

# Lower edge of each band in RM; the last band has no top.
BANDS = [0, 300_000, 500_000, 700_000, 1_000_000, 1_500_000,
         2_000_000, 3_000_000, 5_000_000]

# A price outside these is a typing mistake, not a home: the cheapest real ones
# on TEDUH are RM 42,000 low-cost homes, the dearest RM 37.8m (Eden, 24 Dec 2026).
ODD_BELOW, ODD_ABOVE = 25_000, 100_000_000
# A signed price under a fifth of its own list price has digits missing: across
# every project the real ones stop at about half, the wrong ones start at 18%.
ODD_SPA_SHARE = 0.2

FIELDS = ["codes", "date", "units", "sold", "priced", "list_lo", "list_hi",
          "unsold_from", "spa_n", "spa_lo", "spa_hi", "gap", "gap_lo", "gap_hi",
          "bumi", "bumi_sold", "bands", "odd", "odd_eg"]


def money(v):
    """'RM 7,570,335.00' -> 7570335; '-', '' or None -> None."""
    s = re.sub(r"[^0-9.]", "", str(v or ""))
    try:
        n = int(round(float(s))) if s else None
    except ValueError:
        return None
    return n if n else None


def unit_prices(payload):
    """[(list price, SPA price, sold, bumi lot)] for one code's unit list."""
    out = []
    for g in (payload or {}).get("unitGroups") or []:
        for u in g.get("units") or []:
            out.append((money(u.get("hargaJualan")), money(u.get("hargaSPJB")),
                        u.get("status") == "sold",
                        str(u.get("kuotaBumi") or "").strip().lower() == "ya"))
    return out


def odd_list(price):
    return bool(price) and not ODD_BELOW <= price <= ODD_ABOVE


def odd_spa(lst, spa):
    if not spa:
        return False
    if not ODD_BELOW <= spa <= ODD_ABOVE:
        return True
    return bool(lst) and not odd_list(lst) and spa < lst * ODD_SPA_SHARE


def band_of(price):
    i = 0
    while i + 1 < len(BANDS) and price >= BANDS[i + 1]:
        i += 1
    return i


def label(i):
    def k(n):
        return f"{n / 1e6:g}m" if n >= 1_000_000 else f"{n // 1000}k"
    if i == 0:
        return "Below " + k(BANDS[1])
    if i == len(BANDS) - 1:
        return k(BANDS[i]) + " and above"
    return k(BANDS[i]) + " – " + k(BANDS[i + 1])


def _med(xs):
    return statistics.median(xs) if xs else None


def summarise(units, codes, date):
    """One row for a project from all its codes' units (see FIELDS).

    odd counts the units with a price TEDUH typed wrong; odd_eg holds those
    prices, [["list" | "SPA", RM], ...], furthest out first, four at most.
    """
    odd, eg = 0, set()
    clean = []
    for lst, spa, is_sold, bumi in units:
        ol, os_ = odd_list(lst), odd_spa(lst, spa)
        odd += ol or os_
        if ol:
            eg.add(("list", lst))
        elif os_:
            eg.add(("SPA", spa))
        clean.append((None if ol else lst, None if os_ else spa, is_sold, bumi))
    units = clean
    eg = sorted(eg, key=lambda x: (-x[1] if x[1] > ODD_ABOVE else x[1]))
    eg = sorted(eg, key=lambda x: x[1] <= ODD_ABOVE)[:4]
    priced = [u for u in units if u[0]]
    sold = [u for u in units if u[2]]
    unsold = [u for u in priced if not u[2]]
    spa = [u for u in sold if u[0] and u[1]]
    gaps = [1 - u[1] / u[0] for u in spa]
    bands = []
    for i in range(len(BANDS)):
        inb = [u for u in priced if band_of(u[0]) == i]
        if not inb:
            continue
        b_spa = [u for u in inb if u[2] and u[1]]
        bands.append([i, len(inb), sum(1 for u in inb if u[2]),
                      int(_med([u[0] for u in inb])),
                      int(_med([u[1] for u in b_spa])) if b_spa else None,
                      round(_med([1 - u[1] / u[0] for u in b_spa]), 4) if b_spa else None])
    r4 = lambda x: "" if x is None else round(x, 4)
    return {
        "codes": ",".join(codes), "date": date,
        "units": len(units), "sold": len(sold), "priced": len(priced),
        "list_lo": min((u[0] for u in priced), default=""),
        "list_hi": max((u[0] for u in priced), default=""),
        "unsold_from": min((u[0] for u in unsold), default=""),
        "spa_n": len(spa),
        "spa_lo": min((u[1] for u in spa), default=""),
        "spa_hi": max((u[1] for u in spa), default=""),
        "gap": r4(_med(gaps)), "gap_lo": r4(min(gaps, default=None)),
        "gap_hi": r4(max(gaps, default=None)),
        "bumi": sum(1 for u in units if u[3]),
        "bumi_sold": sum(1 for u in units if u[3] and u[2]),
        "bands": json.dumps(bands, separators=(",", ":")),
        "odd": odd, "odd_eg": json.dumps([list(x) for x in eg], separators=(",", ":")) if eg else "",
    }


def load(path):
    """{codes: row} with numbers as numbers and bands decoded."""
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            row = {}
            for k in FIELDS:
                v = r.get(k, "")
                if k in ("codes", "date"):
                    row[k] = v
                elif k in ("bands", "odd_eg"):
                    row[k] = json.loads(v) if v else []
                elif v == "":
                    row[k] = None
                else:
                    row[k] = float(v) if "." in v else int(v)
            out[row["codes"]] = row
    return out


WEEK_FIELDS = ["week", "codes", "bands"]


def save_week(path, date, fresh):
    """Friday's units and sold units by price band, one row per project.

    Kept every Friday (her call, 24 Dec 2026) so the Analysis page's Price tab
    can show what sold in the last four weeks; teduh_prices.csv holds only the
    newest reading. bands is [[band, units, sold], ...]. A second run on the
    same Friday replaces that Friday's rows; other weeks are never touched.
    """
    rows = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            rows = {(r["week"], r["codes"]): r["bands"] for r in csv.DictReader(f)}
    for r in fresh:
        bands = [[b[0], b[1], b[2]] for b in json.loads(r["bands"] or "[]")]
        rows[(date, r["codes"])] = json.dumps(bands, separators=(",", ":"))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(WEEK_FIELDS)
        for (week, codes) in sorted(rows):
            w.writerow([week, codes, rows[(week, codes)]])
    return len(fresh)


def week_change(path, days=28):
    """What sold by band between the newest saved Friday and the one `days`
    before it: (weeks saved, from, to, {codes: {band: units sold}}).

    from is "" until a Friday that far back is saved. A project with no row on
    the earlier Friday is left out: build_dashboard decides if it is new.
    """
    from datetime import date, timedelta
    by = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                by.setdefault(r["week"], {})[r["codes"]] = {b[0]: b[2] for b in json.loads(r["bands"] or "[]")}
    weeks = sorted(by)
    if not weeks:
        return [], "", "", {}
    to = weeks[-1]
    frm = (date.fromisoformat(to) - timedelta(days=days)).isoformat()
    if frm not in by:
        return weeks, "", to, {}
    out = {}
    for codes, now in by[to].items():
        then = by[frm].get(codes)
        if then is not None:
            out[codes] = {i: now.get(i, 0) - then.get(i, 0) for i in sorted(set(now) | set(then))}
    return weeks, frm, to, out


def save(path, fresh, keep_codes):
    """Write today's rows over the old file.

    A project not read today (its code failed) keeps its last row and date, so
    the site can label it "As at" like the sales figures. Rows for projects no
    longer in projects.csv (keep_codes) are dropped.
    """
    rows = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            rows = {r["codes"]: r for r in csv.DictReader(f)}
    rows.update({r["codes"]: r for r in fresh})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for k in sorted(rows):
            if k in keep_codes:
                w.writerow({f_: rows[k].get(f_, "") for f_ in FIELDS})
    return len(fresh)
