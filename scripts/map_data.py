#!/usr/bin/env python3
"""docs/map.json for the Map page (built into the site 10 Dec 2026; the design
was agreed with her in the map draft, 8-10 Dec).

build_dashboard.py calls page(payload) with the site's own project data, so
the map shows the same figures as the trackers. Nothing here asks a server.

- One pin per TEDUH project (its first code), in every tracker it is on.
  Where it sits: her own pin from data/map_pins/<code> if there is one, else
  TEDUH's (data/teduh_pins.csv, read with the weekly detail read). A TEDUH
  pin outside Malaysia, or more than about 1 km outside the project's own
  state, is not drawn: the project goes in "Not on map" with the reason, and
  her pin fixes it.
- Each pin is placed in a Market area (KL / JB mukim, else district) by its
  outline in docs/map-areas.json, and gets its nearest station within 5 km
  (data/rail.json, straight-line distance).
- The area figures are the Market page's: NAPIC prices (napic_market.json)
  and DOSM income (dosm_income.json), so the two pages always agree.

Her pin file is one line, "lat, lng", copied from Google Maps (long-press
the spot); anything after a third comma or on later lines is a note.
"""
import csv
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rail as RAIL                                    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AREAS = os.path.join(ROOT, "docs", "map-areas.json")
STATES = os.path.join(ROOT, "data", "map_states.json")
PINS = os.path.join(ROOT, "data", "teduh_pins.csv")
HER_PINS = os.path.join(ROOT, "data", "map_pins")
STATE_SLACK_KM = 1.0
AREA_ORDER = {"seputeh": 0, "status13": 1, "johor": 2, "ukay": 3}


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------- geometry --
def rings(geom):
    """[(outer, [holes])] for a Polygon or MultiPolygon, as [lng, lat] lists."""
    if not geom:
        return []
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return [(p[0], p[1:]) for p in polys if p]


def in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def contains(geom, ll):
    x, y = ll[1], ll[0]
    return any(in_ring(x, y, o) and not any(in_ring(x, y, h) for h in hs) for o, hs in rings(geom))


def km_to_edge(geom, ll):
    """Rough km from ll to the nearest side of geom (used only for the 1 km
    slack at state borders, where the outlines are ~300 m coarse)."""
    kx = 111.32 * math.cos(math.radians(ll[0]))
    px, py = ll[1] * kx, ll[0] * 110.57
    best = float("inf")
    for o, hs in rings(geom):
        for ring in [o] + hs:
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                ax, ay, bx, by = x1 * kx, y1 * 110.57, x2 * kx, y2 * 110.57
                dx, dy = bx - ax, by - ay
                t = 0.0 if not (dx or dy) else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
                best = min(best, math.hypot(px - ax - t * dx, py - ay - t * dy))
    return best


# -------------------------------------------------------------- pins --
def in_malaysia(lat, lng):
    return 0.8 < lat < 7.5 and 99.5 < lng < 119.5


def parse_pin(text):
    """'3.1325, 101.724' (as Google Maps copies it), optionally a note after a
    third comma or on the next line -> ([lat, lng], note), or None. Swapped
    numbers are put the right way round; a point outside Malaysia is None."""
    first, _, rest = (text or "").strip().partition("\n")
    parts = [x.strip() for x in first.replace(";", ",").split(",")]
    try:
        lat, lng = float(parts[0]), float(parts[1])
    except (ValueError, IndexError):
        return None
    if in_malaysia(lng, lat) and not in_malaysia(lat, lng):
        lat, lng = lng, lat
    if not in_malaysia(lat, lng):
        return None
    note = ", ".join(parts[2:]).strip() + ((" " + rest.strip()) if rest.strip() else "")
    return [round(lat, 6), round(lng, 6)], note.strip()


def her_pins():
    """{code: ([lat, lng], note)} from data/map_pins/<code>. A file that does
    not read as a point in Malaysia is named in the log and TEDUH's pin stays."""
    out = {}
    for path in glob.glob(os.path.join(HER_PINS, "*")):
        code = os.path.basename(path).strip()
        if code.startswith(".") or not code:
            continue
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            continue
        got = parse_pin(text)
        if got is None:
            print(f"WARN map: data/map_pins/{code} is not 'lat, lng' in Malaysia: {text.strip()[:60]!r}")
            continue
        out[code] = got
    return out


def teduh_pins():
    out = {}
    try:
        with open(PINS, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[r["code"]] = r
    except OSError:
        pass
    return out


def place(code, state, teduh, mine, states):
    """(ll, by, why): the pin to draw, whose it is, or why there is none."""
    if code in mine:
        return mine[code][0], "you", None
    r = teduh.get(code)
    if r is None:
        return None, None, "TEDUH's location not read yet (read weekly)"
    try:
        lat, lng = float(r.get("lat") or 0), float(r.get("lng") or 0)
    except ValueError:
        lat = lng = 0.0
    if not lat or not lng:
        return None, None, "TEDUH has no location"
    if in_malaysia(lng, lat) and not in_malaysia(lat, lng):     # lat and lng swapped
        lat, lng = lng, lat
    if not in_malaysia(lat, lng):
        return None, None, f"TEDUH's pin is outside Malaysia ({lat:.3f}, {lng:.3f})"
    ll = [round(lat, 5), round(lng, 5)]
    for st in [s.strip() for s in (state or "").split("/") if s.strip()][:1]:
        g = states.get(st)
        if g and not contains(g, ll) and km_to_edge(g, ll) > STATE_SLACK_KM:
            return None, None, f"TEDUH's pin is outside {st}"
    return ll, "teduh", None


# -------------------------------------------------------------- page --
def page(payload, market=None, income=None):
    """The Map page's data, or None when the area outlines are missing."""
    shapes = read_json(AREAS)
    if not shapes:
        print("WARN map: docs/map-areas.json missing -- run scripts/map_areas.py; no Map page.")
        return None
    states = read_json(STATES) or {}
    rail = RAIL.load()
    teduh, mine = teduh_pins(), her_pins()
    geo = {f["properties"]["key"]: f["geometry"] for f in shapes["geo"]["features"]}
    areas = shapes["areas"]
    label = {a["key"]: a["label"] for a in areas}
    if market:
        for st, names in market.get("areas", {}).items():
            for nm in names:
                if st + "|" + nm not in geo:
                    print(f"WARN map: no shape for {st}|{nm} -- run scripts/map_areas.py")

    groups = {}
    for p in payload["projects"]:
        if p.get("code"):
            groups.setdefault(p["codes"][0], []).append(p)
    tl = {t["key"]: t["label"] for t in payload["trackers"]}
    today = payload.get("todayDate", "")
    out = []
    for code, ps in groups.items():
        ps.sort(key=lambda x: (AREA_ORDER.get(x["tracker"], 9), x.get("no") or 0))
        p = ps[0]
        w = [x["v"] for x in p.get("weekly") or []]
        s = p.get("series") or []
        trackers = sorted({x["tracker"] for x in ps}, key=lambda k: (AREA_ORDER.get(k, 9), k))
        price = p.get("price") or {}
        o = {"id": code, "code": code, "codes": p["codes"], "codeDisp": p.get("codeDisp") or code,
             "name": p["name"], "teduh": p.get("teduhName") or "", "dev": p.get("developer") or "",
             "trackers": trackers, "trackerLabels": [tl.get(k, k) for k in trackers],
             "apdl": p.get("apdl") or "", "units": p.get("units") or 0, "sold": p.get("soldNow") or 0,
             "pct": round(p.get("pctNow") or 0, 4), "wNew": p.get("wNew"),
             "pace": round((w[-1] - w[-5]) / 4, 2) if len(w) >= 5 else None,
             "status": p.get("status") or "", "stale": s[-1]["d"] if s and s[-1]["d"] < today else None,
             "kind": p.get("kind") or "", "state": p.get("state") or "",
             "price": price.get("list_lo")}
        ll, by, why = place(code, o["state"], teduh, mine, states)
        o.update(ll=ll, by=by, why=why)
        if by == "you" and mine[code][1]:
            o["pinNote"] = mine[code][1]
        if ll:
            k = next((a["key"] for a in areas if contains(geo[a["key"]], ll)), None)
            o["area"], o["areaLabel"] = k, label.get(k)
            o["rail"] = RAIL.nearest(ll, rail)
        out.append(o)
    out.sort(key=lambda o: o["name"].upper())

    stats = {}
    if market:
        for a in areas:
            st = market.get("stats", {}).get(a["key"], {})
            # The figures the map shows; the Market page has the rest (types, trend).
            stats[a["key"]] = {b: {"per": {k: {f: c.get(f) for f in ("n", "p", "psf", "p25", "p75")} for k, c in v["per"].items()}}
                               for b, v in st.items() if b in ("all", "high", "landed")}
    inc = (income or {}).get("districts", {})
    data = {
        "projects": out,
        "trackers": [{"key": t["key"], "label": t["label"]} for t in payload["trackers"]],
        "areas": areas,
        "stats": stats,
        "periods": (market or {}).get("periods", []),
        "income": {k: {int(y): v for y, v in ys.items()} for k, ys in inc.items()},
        "incomeYears": sorted(int(y) for y in (income or {}).get("years", [])),
        "groups": {st: {int(y): g for y, g in ys.items()} for st, ys in (income or {}).get("groups", {}).items()},
        "rail": rail,
        "geoMeta": shapes.get("meta", {}),
        "pinsRead": max((r.get("read", "") for r in teduh.values()), default=""),
    }
    n = sum(1 for o in out if o["ll"])
    print(f"Map: {len(out)} projects, {n} on the map ({sum(1 for o in out if o['by'] == 'you')} by her pin), "
          f"{len(out) - n} not; {len(areas)} areas; rail: "
          + (f"{len(rail['lines'])} lines, {len(rail['stations'])} stations" if rail else "none"))
    return data
