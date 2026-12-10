#!/usr/bin/env python3
"""Area shapes for the Map page and the Market page's area map (10 Dec 2026).

The Map page shades the same areas the Market page lists: Kuala Lumpur and
Johor Bahru by mukim, every other district of Selangor, Putrajaya and Johor
as a whole (NAPIC's own areas, in data/napic_market.json). The outlines come
from geoBoundaries (gbOpen, Malaysia), the district (ADM2) and mukim (ADM3)
levels, licence CC BY 3.0 -- credited on the map.

Run by hand, not by the daily build: district lines do not move. Run it again
when NAPIC adds an area (the build prints "WARN map: no shape for ..."), or to
pick up a new geoBoundaries release. Needs shapely (pip install shapely).

  python scripts/map_areas.py             # read geoBoundaries, write the files
  python scripts/map_areas.py --from F    # from a saved reply (probe part O)

Writes:
  docs/map-areas.json   areas (key, label, state, mukim, label point, DOSM
                        district) and their outlines, about 90 m simplified
  data/map_states.json  every state's outline, for the build's check that a
                        project's TEDUH pin is in its own state (not served)

Details (as in the map draft): KL's and JB's mukims keep NAPIC's names;
pieces geoBoundaries names otherwise (towns, slivers of outside mukims) join
the neighbour they share the longest border with. Selangor's districts have
KL and Putrajaya cut out of them (geoBoundaries' ADM2 overlaps both).
"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "map-areas.json")
STATES = os.path.join(ROOT, "data", "map_states.json")
MARKET = os.path.join(ROOT, "data", "napic_market.json")
GB_API = "https://www.geoboundaries.org/api/current/gbOpen/MYS/{}/"
UA = "Mozilla/5.0 (compatible; teduh-tracker)"
KL_JB_BOXES = [(101.55, 2.95, 101.80, 3.30), (103.40, 1.25, 104.10, 1.75)]
SIMPLIFY = 0.0008            # about 90 m
STATE_SIMPLIFY = 0.003       # about 300 m: the state check allows 1 km of slack
# geoBoundaries' names for NAPIC's districts, where they differ.
D2 = {"Kulai": "Kulaijaya", "Tangkak": "Ledang", "Hulu Langat": "Ulu Langat", "Hulu Selangor": "Ulu Selangor"}
KLM = {"MUKIM PETALING": "Petaling", "MUKIM BATU": "Batu", "MUKIM KUALA LUMPUR": "Kuala Lumpur",
       "BANDAR KUALA LUMPUR": "KL City Centre", "MUKIM SETAPAK": "Setapak", "MUKIM AMPANG": "Ampang",
       "MUKIM ULU KELANG": "Ulu Kelang", "MUKIM CHERAS": "Cheras"}
JBM = {"MUKIM " + m.upper(): "Johor Bahru · " + m
       for m in ("Pulai", "Plentong", "Tebrau", "Jelutong", "Tanjung Kupang", "Sungai Tiram")}
JBM["BANDAR JOHOR BAHRU"] = "Johor Bahru · Bandar Johor Bahru"
ST_NAME = {"Malacca": "Melaka"}     # geoBoundaries -> the name projects.csv's state column uses


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def in_boxes(geom):
    def pts(c):
        if isinstance(c[0], (int, float)):
            yield c
        else:
            for x in c:
                yield from pts(x)
    return any(w <= x <= e and s <= y <= n for x, y in pts(geom["coordinates"]) for (w, s, e, n) in KL_JB_BOXES)


def fetch():
    geo = {}
    for lvl in ("ADM1", "ADM2", "ADM3"):
        meta = get(GB_API.format(lvl))
        keep = {k: meta.get(k) for k in ("boundarySource", "boundaryLicense", "licenseSource",
                                          "boundaryYearRepresented", "sourceDataUpdateDate")}
        feats = get(meta.get("simplifiedGeometryGeoJSON") or meta["gjDownloadURL"]).get("features", [])
        if lvl == "ADM3":
            feats = [f for f in feats if in_boxes(f["geometry"])]
        print(f"  geoBoundaries {lvl}: {len(feats)} shapes")
        geo[lvl] = {"meta": keep, "features": feats}
        time.sleep(1)
    return geo


def rnd(c, n=4):
    return [round(c[0], n), round(c[1], n)] if isinstance(c[0], float) else [rnd(x, n) for x in c]


def build(geo, market_areas):
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
    adm1 = {f["properties"]["shapeName"]: shape(f["geometry"]).buffer(0) for f in geo["ADM1"]["features"]}
    adm2 = {f["properties"]["shapeName"]: shape(f["geometry"]).buffer(0) for f in geo["ADM2"]["features"]}
    adm3 = [(f["properties"]["shapeName"], shape(f["geometry"]).buffer(0)) for f in geo["ADM3"]["features"]]
    kl, pjy, jbd = adm1["Kuala Lumpur"], adm1["Putrajaya"], adm2["Johor Bahru"]

    def mukims(region, want):
        named, other = {}, []
        for nm, g in adm3:
            part = g.intersection(region)
            if part.area < 1e-7:
                continue
            key = want.get(nm)
            if key:
                named[key] = unary_union([named[key], part]) if key in named else part
            else:
                other.append((nm, part))
        for nm, part in sorted(other, key=lambda x: -x[1].area):
            best = max(named, key=lambda k: named[k].boundary.intersection(part.buffer(1e-4)).length)
            named[best] = unary_union([named[best], part])
        return named

    shp = {}
    for k, g in mukims(kl, KLM).items():
        shp["Kuala Lumpur|" + k] = g
    for k, g in mukims(jbd, JBM).items():
        shp["Johor|" + k] = g
    cut = unary_union([kl, pjy])
    for st, names in market_areas.items():
        for nm in names:
            key = st + "|" + nm
            if key in shp:
                continue
            if st == "Putrajaya":
                shp[key] = pjy
            elif D2.get(nm, nm) in adm2:
                g = adm2[D2.get(nm, nm)]
                shp[key] = g.difference(cut) if st == "Selangor" else g
    areas, feats, missing = [], [], []
    for st, names in market_areas.items():
        for nm in names:
            key = st + "|" + nm
            if key not in shp:
                missing.append(key)
                continue
            muk = st == "Kuala Lumpur" or nm.startswith("Johor Bahru · ")
            rp = shp[key].representative_point()
            areas.append({"key": key, "label": nm.split(" · ")[-1], "state": st, "mukim": muk,
                          "lab": [round(rp.y, 4), round(rp.x, 4)],
                          "dist": "Kuala Lumpur|Kuala Lumpur" if st == "Kuala Lumpur" else "Johor|Johor Bahru" if muk else key})
            gj = mapping(shp[key].simplify(SIMPLIFY, preserve_topology=True))
            feats.append({"type": "Feature", "properties": {"key": key},
                          "geometry": {"type": gj["type"], "coordinates": rnd(json.loads(json.dumps(gj["coordinates"])))}})
    meta = dict(geo["ADM2"]["meta"])
    meta["built"] = time.strftime("%Y-%m-%d", time.gmtime())
    states = {}
    for nm, g in adm1.items():
        gj = mapping(g.simplify(STATE_SIMPLIFY, preserve_topology=True))
        states[ST_NAME.get(nm, nm)] = {"type": gj["type"], "coordinates": rnd(json.loads(json.dumps(gj["coordinates"])), 3)}
    return ({"meta": meta, "areas": areas, "geo": {"type": "FeatureCollection", "features": feats}},
            dict(sorted(states.items())), missing)


def main(argv):
    if "--from" in argv:
        with open(argv[argv.index("--from") + 1], encoding="utf-8") as f:
            geo = json.load(f)
    else:
        geo = fetch()
    with open(MARKET, encoding="utf-8") as f:
        market_areas = json.load(f)["areas"]
    areas, states, missing = build(geo, market_areas)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(areas, f, ensure_ascii=False, separators=(",", ":"))
    with open(STATES, "w", encoding="utf-8") as f:
        json.dump(states, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{OUT}: {len(areas['areas'])} areas, {os.path.getsize(OUT):,} bytes; "
          f"{STATES}: {len(states)} states, {os.path.getsize(STATES):,} bytes")
    for k in missing:
        print("  WARN no shape for", k)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
