#!/usr/bin/env python3
"""Rail lines and stations for the Map page (her call, 10 Dec 2026: the lines
that run today, from the official timetables).

data.gov.my publishes the GTFS timetables of Rapid KL's rail (LRT, MRT,
Monorail, BRT) and of KTM. This reads both and writes data/rail.json:

- `lines`: one per route, in the operator's own colour. Rapid KL's GTFS has
  the track itself (shapes.txt), so those lines follow the rails. KTM's has no
  track, only the stations in order, so KTM lines are drawn station to
  station (`drawn: "stations"`) and the page draws them dashed and thinner.
- `stations`: every stop with the lines that call there. Interchanges are one
  stop per line (Masjid Jamek is an Ampang / Sri Petaling stop and a Kelana
  Jaya stop); the build puts together the lines within 300 m when it names a
  project's nearest station.

Lines still being built are not in a timetable and are not drawn (her call:
running lines only). The Shah Alam Line is in Rapid KL's GTFS already.

  python scripts/rail.py due               # exit 0 when a read is due (30 days)
  python scripts/rail.py update            # read data.gov.my, write data/rail*.json
  python scripts/rail.py update --from F   # build from saved replies (testing)

The output is sorted and rounded, so the same timetables give the same bytes
and an unchanged month commits only data/rail_source.json.
"""
import csv
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIL = os.path.join(ROOT, "data", "rail.json")
SOURCE = os.path.join(ROOT, "data", "rail_source.json")
UA = "Mozilla/5.0 (compatible; teduh-tracker)"
FEEDS = {"rapid-rail-kl": "https://api.data.gov.my/gtfs-static/prasarana?category=rapid-rail-kl",
         "ktmb": "https://api.data.gov.my/gtfs-static/ktmb"}
# Rapid KL calls its lines by mode + name ("LRT Ampang Line"); the monorail's
# own name already says what it is.
MODE = {"LRT": "LRT ", "MRT": "MRT ", "BRT": "BRT ", "MR": ""}
# A Rapid KL stop names its line in route_id, mostly the route's own id.
STOP_ROUTE = {"MRT": "KGL"}
# KTM's intercity routes carry three-letter short names; these are their names
# on KTM's own route maps.
KTM_NAME = {"ETS": "KTM ETS", "SH": "KTM Intercity Shuttle", "ERT": "KTM Ekspres Rakyat Timuran",
            "ST": "KTM Shuttle Tebrau"}
KEEP = {"KL", "KLCC", "PWTC", "UPM", "UKM", "USJ", "SS", "IOI", "BK5", "JB", "CIQ", "UOB", "CBP", "SA",
        "MRT", "LRT", "BRT", "KTM", "TRX"}
SPECIAL = {"UITM": "UiTM", "USJ7": "USJ 7", "REDONE": "redONE"}
# KTM shortens and misspells some names; the stations' own signs read these.
# Kept to what is certain: BTS, Mid Valley and Kentonmen are shared with
# Rapid KL stations of those names, and KD19 (the Port Klang Line's end) is
# Pelabuhan Klang.
SHORT = {"Kg": "Kampung", "Kg.": "Kampung", "Sg": "Sungai", "Bdr": "Bandar", "Jln": "Jalan"}
RENAME = {"Batu Kentomenn": "Batu Kentonmen", "Kentomen": "Kentonmen",
          "Bandar Tasek Selatan": "Bandar Tasik Selatan", "Perhentian Midvalley": "Mid Valley",
          "Pel Klang Sel": "Pelabuhan Klang"}


def nice(name):
    """'DATO' MENTERI - SA SENTRAL' -> "Dato' Menteri - SA Sentral"."""
    name = re.sub(r"\s+", " ", (name or "").strip())
    if name != name.upper():
        return name                              # already mixed case (SunU-Monash)

    def fix(m):
        w = m.group(0)
        return SPECIAL.get(w, w if w in KEEP else w.capitalize())
    return re.sub(r"[A-Z0-9']+", fix, name)


def station(name):
    """A station's name as its sign reads: nice(), then KTM's short forms."""
    name = " ".join(SHORT.get(w, w) for w in nice(name).split(" "))
    return RENAME.get(name, name)


def tables(raw):
    """{file name: rows} from one GTFS zip."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    out = {}
    for info in z.infolist():
        n = info.filename
        if n.startswith("__MACOSX") or not n.endswith(".txt"):
            continue
        text = z.read(info).decode("utf-8-sig", "replace")
        out[os.path.basename(n)] = list(csv.DictReader(io.StringIO(text, newline="")))
    return out


def fetch():
    out = {}
    for name, url in FEEDS.items():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
        print(f"  {name}: {len(raw):,} bytes")
        out[name] = tables(raw)
        time.sleep(1)
    return out


def num(v):
    try:
        return round(float(v), 5)
    except (TypeError, ValueError):
        return None


def build(feeds):
    lines, stations = [], []
    # ---- Rapid KL: the track is in shapes.txt, one shape per direction.
    r = feeds["rapid-rail-kl"]
    pts = {}
    for s in r.get("shapes.txt", []):
        pts.setdefault(s["shape_id"], []).append((int(s["shape_pt_sequence"]), num(s["shape_pt_lat"]), num(s["shape_pt_lon"])))
    used = {}
    for t in r.get("trips.txt", []):
        if t.get("shape_id") in pts:
            used.setdefault(t["route_id"], set()).add(t["shape_id"])
    for ro in r.get("routes.txt", []):
        rid = ro["route_id"]
        shapes = sorted(used.get(rid, ()))
        if not shapes:
            continue
        line = sorted(pts[shapes[0]])           # both directions run on the same track
        path = [[la, lo] for _, la, lo in line if la is not None and lo is not None]
        mode = MODE.get(ro.get("category", ""), "")
        lines.append({"id": "rapid-" + rid, "name": mode + ro["route_long_name"].strip(),
                      "kind": ro.get("category") or "", "colour": "#" + ro["route_color"].strip().upper(),
                      "drawn": "track", "paths": [path]})
    # Which lines call at each stop: from stop_times where it says, else the
    # stop's own route_id -- which for the Kajang Line reads "MRT", not "KGL".
    known = {ro["route_id"] for ro in r.get("routes.txt", [])}
    calls = {}
    for st in r.get("stop_times.txt", []):
        if st.get("route_id") in known:
            calls.setdefault(st["stop_id"], set()).add(st["route_id"])
    for s in r.get("stops.txt", []):
        la, lo = num(s["stop_lat"]), num(s["stop_lon"])
        if la is None or lo is None or s.get("status", "valid") != "valid":
            continue
        ids = calls.get(s["stop_id"]) or {STOP_ROUTE.get(s.get("route_id"), s.get("route_id"))} & known
        if not ids:
            print(f"  WARN rail: stop {s['stop_id']} {s['stop_name']} is on no known line ({s.get('route_id')})")
            continue
        stations.append({"name": station(s["stop_name"]), "ll": [la, lo], "lines": sorted("rapid-" + i for i in ids)})
    # ---- KTM: no shapes. The stations of each route's longest trip, in order.
    k = feeds["ktmb"]
    stop = {s["stop_id"]: s for s in k.get("stops.txt", [])}
    calls = {}
    for st in k.get("stop_times.txt", []):
        calls.setdefault(st["trip_id"], []).append((int(st["stop_sequence"]), st["stop_id"]))
    longest = {}
    for t in k.get("trips.txt", []):
        c = calls.get(t["trip_id"], [])
        if len(c) > len(longest.get(t["route_id"], [])):
            longest[t["route_id"]] = c
    at = {}
    for ro in k.get("routes.txt", []):
        rid = ro["route_id"]
        seq = [stop[sid] for _, sid in sorted(longest.get(rid, [])) if sid in stop]
        path = [[num(s["stop_lat"]), num(s["stop_lon"])] for s in seq]
        path = [p for p in path if None not in p]
        if len(path) < 2:
            continue
        sn = ro.get("route_short_name", "").strip()
        name = KTM_NAME.get(sn) or ("KTM " + sn if len(sn) > 3 else "KTM " + ro["route_long_name"].strip())
        lines.append({"id": "ktm-" + rid, "name": name, "kind": "KTM Komuter" if ro.get("route_type") == "0" else "KTM Intercity",
                      "colour": "#" + ro["route_color"].strip().upper(), "drawn": "stations", "paths": [path]})
        for s in seq:
            at.setdefault(s["stop_id"], set()).add("ktm-" + rid)
    for sid, ids in at.items():
        s = stop[sid]
        la, lo = num(s["stop_lat"]), num(s["stop_lon"])
        if la is not None and lo is not None:
            stations.append({"name": station(s["stop_name"]), "ll": [la, lo], "lines": sorted(ids)})
    lines.sort(key=lambda x: x["id"])
    stations.sort(key=lambda x: (x["name"], x["ll"], x["lines"]))
    return {"lines": lines, "stations": stations}


def km(a, b):
    """Straight-line distance in km between two [lat, lng]."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def nearest(ll, rail, within=5.0, together=0.3):
    """The nearest station to ll within `within` km, with every line that
    calls within `together` km of it (an interchange is one stop per line)."""
    if not rail or not ll:
        return None
    best = min(rail["stations"], key=lambda s: km(ll, s["ll"]), default=None)
    if not best:
        return None
    d = km(ll, best["ll"])
    if d > within:
        return None
    names = {x["id"]: x["name"] for x in rail["lines"]}
    ids = sorted({i for s in rail["stations"] if km(best["ll"], s["ll"]) <= together for i in s["lines"]})
    return {"name": best["name"], "km": round(d, 1), "lines": [names.get(i, i) for i in ids]}


def load():
    try:
        with open(RAIL, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_source():
    try:
        with open(SOURCE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def due(max_days=30):
    read = load_source().get("read", "")
    if not read:
        return True
    return (time.time() - time.mktime(time.strptime(read, "%Y-%m-%d"))) / 86400 >= max_days


def save(rail):
    with open(RAIL, "w", encoding="utf-8") as f:
        json.dump(rail, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    with open(SOURCE, "w", encoding="utf-8") as f:
        json.dump({"feeds": FEEDS, "read": time.strftime("%Y-%m-%d", time.gmtime())}, f, indent=1)
        f.write("\n")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "due":
        d = due()
        print("Rail: a monthly read is due." if d else "Rail: read within the last 30 days.")
        return 0 if d else 1
    if cmd == "update":
        if "--from" in argv:
            with open(argv[argv.index("--from") + 1], encoding="utf-8") as f:
                feeds = json.load(f)
        else:
            feeds = fetch()
        before = load()
        rail = build(feeds)
        if len(rail["lines"]) < 5 or len(rail["stations"]) < 100:
            print(f"Rail: only {len(rail['lines'])} lines and {len(rail['stations'])} stations; keeping the old file.")
            return 1
        save(rail)
        print(f"Rail: {len(rail['lines'])} lines, {len(rail['stations'])} stations; "
              + ("unchanged." if before == rail else "changed."))
        for x in rail["lines"]:
            print(f"  {x['name']} ({x['kind']}, {x['colour']}, {x['drawn']}): {sum(len(p) for p in x['paths'])} points")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
