#!/usr/bin/env python3
"""Fast pre-flight check for the TEDUH pipeline. No network, no writes.

Why this exists: on 25 Aug 2026 unit_types.py was replaced by a hand-pasted copy
that no longer had regroup(). Nothing complained until the scraper reached its
first project and died with AttributeError, so the failure surfaced a whole run
later than the edit that caused it. Importing a module is not enough to catch
that -- the missing name is only touched deep inside main() -- so this asserts
the cross-module contract directly and checks a handful of behaviours the repo
has regressed on before.

Run it locally the same way CI does:

    python scripts/selftest.py
"""
import csv, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

FAILS = []


def ck(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def section(t):
    print("\n" + t)


# --------------------------------------------------------------------------
section("modules import cleanly")
# --------------------------------------------------------------------------
mods = {}
for name in ["unit_types", "scrape_teduh", "build_dashboard", "build_trackers",
             "build_daily_xlsx", "build_pdf", "build_unit_workbook", "weekly_summary",
             "fill_apdl", "watch_developers", "survey_area", "apply_resolutions",
             "teduh_ahead", "watch_prelaunch", "prelaunch_images", "watch_brochures",
             "watch_firecrawl", "firecrawl_test", "find_new_launches", "watch_articles",
             "fill_places", "prices", "fetch_details", "napic", "dosm",
             "rail", "map_data", "map_areas", "napic_tables", "bnm",
             "match_developers", "new_developers"]:
    try:
        mods[name] = __import__(name)
        ck(True, name)
    except Exception as e:                      # noqa: BLE001 - report, do not raise
        ck(False, f"{name}: {type(e).__name__}: {e}")

UT = mods.get("unit_types")
if UT is None:
    print("\nunit_types failed to import; nothing further can be checked.")
    sys.exit(1)

# --------------------------------------------------------------------------
section("cross-module API: names one script calls on another")
# --------------------------------------------------------------------------
# scrape_teduh.py calls all of these. A hand-pasted unit_types.py that drops any
# of them fails here in seconds instead of part-way through a live scrape.
have = {}
for fn in ["block_of", "regroup", "note_for", "classify", "tally", "block_groups", "config",
           "per_code", "is_floor_set", "suppressed", "strip_block_prefix", "glued_block"]:
    have[fn] = callable(getattr(UT, fn, None))
    ck(have[fn], f"unit_types.{fn}() exists")

if have["note_for"]:
    import inspect
    params = inspect.signature(UT.note_for).parameters
    ck("label" in params, "note_for() takes label= (Parkland needs '' to read 'Phase 1')")
    ck("unit_word" in params, "note_for() takes unit_word= (her report says '187 units')")

# --------------------------------------------------------------------------
section("block_of(): three segments required, integers not required")
# --------------------------------------------------------------------------
# Both halves of this have caused real bugs. Requiring integers silently dropped
# 11 sold units from Binastra's note; not requiring three segments would give
# single-tower projects a bogus note built from floor numbers.
if not have["block_of"]:
    ck(False, "block_of() missing - skipping its checks")
else:
    for u in ["9-1", "10-3A", "12-01", "7-12"]:
        ck(UT.block_of(u) is None, f"{u!r} is FLOOR-UNIT -> None")
    for u, want in [("A-08-03", "A"), ("A-08-03A", "A"), ("1A-07-01", "1A"),
                    ("D1-12-01", "D1"), ("A- 01-02", "A"),
                    # The Seed: house number in front, block inside the bracket
                    ("957 (35-01-01)", "35"), ("1009 (36-02-03)", "36"),
                    # Sime Darby: bracket is part of the block name
                    ("HT6T1A(I)/1-05-02", "HT6T1A(I)/1")]:
        ck(UT.block_of(u) == want, f"{u!r} -> {want!r}")

# Desa Timur's "B39-13" lost its first hyphen; it is still block B. Floor-unit
# numbers must never be read this way.
if not have["glued_block"]:
    ck(False, "glued_block() missing - skipping its checks")
else:
    ck(UT.glued_block("B39-13") == "B", "'B39-13' -> 'B' (Desa Timur typo)")
    ck(UT.glued_block("B23A-05") == "B", "'B23A-05' -> 'B'")
    for u in ["9-1", "10-3A", "G-01", "A-08-03", "B-39-12"]:
        ck(UT.glued_block(u) is None, f"{u!r} is not a glued block -> None")

# --------------------------------------------------------------------------
section("is_floor_set(): floors dressed up as blocks get no note")
# --------------------------------------------------------------------------
# EcoWorld numbers single towers FLOOR-UNIT-TYPE (GF-01-Ab), which block_of()
# reads as one "block" per storey. The guard blanks those; every genuine
# tower set on the trackers must pass through untouched.
if not have["is_floor_set"]:
    ck(False, "is_floor_set() missing - skipping its checks")
else:
    ck(UT.is_floor_set({"GF": 10, "01": 3, "02": 3}), "GF among prefixes -> floors")
    ck(UT.is_floor_set({"UG": 9} | {f"{i:02d}": 21 for i in range(1, 25)}),
       "UG plus a storey run -> floors")
    ck(UT.is_floor_set({f"{i:02d}": 8 for i in range(1, 33)}),
       "32 numeric prefixes -> floors")
    ck(not UT.is_floor_set({"M": 387, "U": 616}), "Astrum towers M/U are blocks, not mezzanine")
    ck(not UT.is_floor_set({"1A": 327, "1B": 340, "2A": 215, "2B": 176}),
       "Parkland 1A/1B/2A/2B are blocks")
    ck(not UT.is_floor_set({"B1": 231, "B2": 285, "D1": 168, "D2": 288}),
       "Causewayz B1/B2/D1/D2 are blocks")
    ck(not UT.is_floor_set({"1": 63, "2": 124, "3": 22, "5": 32, "A": 112}),
       "Templer's townhouse blocks 1/2/3/5 + tower A are blocks")
    ck(not UT.is_floor_set({}), "empty set is not floors")

if not have["strip_block_prefix"]:
    ck(False, "strip_block_prefix() missing - skipping its checks")
else:
    g = UT.strip_block_prefix({"HT5T4(I)/A": 16, "HT5T4(I)/B": 30, "HT5T4(I)/C": 32})
    ck(set(g) == {"A", "B", "C"} and g["A"] == 16, f"The Glades phase prefix dropped -> {sorted(g)}")
    g = UT.strip_block_prefix({"RA/N": 63, "RA/S": 41})
    ck(set(g) == {"N", "S"}, f"Pavilion RA/ prefix dropped -> {sorted(g)}")
    g = UT.strip_block_prefix({"PT 26/A": 5, "PT 26/B": 6})
    ck(set(g) == {"A", "B"}, "space inside the prefix still strips at the last '/'")
    ck(UT.strip_block_prefix({"A1": 3, "A2": 4}) == {"A1": 3, "A2": 4},
       "A1/A2 share 'A' but no separator - untouched")
    ck(UT.strip_block_prefix({"M": 387, "U": 616}) == {"M": 387, "U": 616},
       "Astrum towers untouched")
    ck(UT.strip_block_prefix({"1A": 1, "1B": 2, "2A": 3, "2B": 4})
       == {"1A": 1, "1B": 2, "2A": 3, "2B": 4}, "Parkland blocks untouched")
    ck(UT.strip_block_prefix({"HT5T4(I)/A": 1}) == {"HT5T4(I)/A": 1},
       "a lone block keeps its full name")
    g = UT.strip_block_prefix({"X/A": 1, "X/B": 2, UT.OTHER: 3})
    ck(g.get(UT.OTHER) == 3 and set(g) == {"A", "B", UT.OTHER},
       "Other passes through a strip unrenamed")

if not have["suppressed"]:
    ck(False, "suppressed() missing - skipping its checks")
else:
    ck(UT.suppressed("14331-7"), "Setia Eco Templer 1B note is hand-suppressed")
    ck(not UT.suppressed("30635-1"), "Parkland is not suppressed")
    ck(not UT.suppressed(""), "blank code is not suppressed")

# --------------------------------------------------------------------------
section("a pushed project reads only itself (24 Dec 2026)")
# --------------------------------------------------------------------------
SC, NS = mods.get("scrape_teduh"), __import__("needs_scrape")
if SC:
    import csv as _csv
    import io as _io
    import contextlib
    import tempfile
    rk = lambda r: (r["tracker"], r["code"])                       # noqa: E731
    row = lambda t, c, n: {"tracker": t, "code": c, "total_sold": n}  # noqa: E731
    got = SC.merge_today([row("a", "1-1", 5), row("a", "9-9", 1), row("b", "2-1", 7)],
                         [row("a", "3-1", 4), row("b", "2-1", 8)], rk,
                         {("a", "3-1"), ("b", "2-1")},
                         {("a", "1-1"): 0, ("a", "3-1"): 1, ("b", "2-1"): 2})
    ck([(r["code"], r["total_sold"]) for r in got] == [("1-1", 5), ("3-1", 4), ("2-1", 8)],
       "new readings go in, this morning's stay, an untracked code goes, order is projects.csv's")
    with tempfile.TemporaryDirectory() as tmp:
        def put(name, cols, rows):
            p = os.path.join(tmp, name)
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = _csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
            return p
        P = [{"tracker": "a", "code": c, "total_units": "9", "unit_types": ""}
             for c in ("1-1", "2-1,2-2", "3-1", "4-1")]
        cols = list(P[0])
        lst = os.path.join(tmp, "only.txt")
        def mode(old, new):
            sys_argv, buf = sys.argv, _io.StringIO()
            sys.argv = ["needs_scrape.py", put("old.csv", cols, old), put("new.csv", cols, new),
                        "--list", lst]
            try:
                with contextlib.redirect_stdout(buf):
                    NS.main()
            finally:
                sys.argv = sys_argv
            return buf.getvalue().splitlines()[0]
        ck(mode(P, P) == "build", "a text-only push still only rebuilds")
        ck(mode([P[0], P[2], P[3]], P) == "some" and open(lst).read() == "a,2-1\n",
           "a new project reads itself, named by its first code")
        daily = [dict(tracker="a", code=c, week=SC.TODAY) for c in ("1-1", "3-1")]
        dp = put("daily.csv", ["tracker", "code", "week"], daily)
        ck(SC.pick_only(P, dp, lst) == {("a", "2-1"), ("a", "4-1")},
           "a project never read yet is read too (its own run may have been cancelled)")
        dp = put("daily.csv", ["tracker", "code", "week"],
                 [dict(r, week="2026-01-01") for r in daily])
        ck(SC.pick_only(P, dp, lst) is None, "no morning reading today: everything is read")

# --------------------------------------------------------------------------
section("teduh_ahead: one shared pace, a 404 is an answer, a dead TEDUH stops it")
# --------------------------------------------------------------------------
TA = mods.get("teduh_ahead")
if TA:
    import contextlib
    import io as _io
    import time as _time
    import urllib.error as _ue
    ck(TA.PAUSE >= 1.1, "the pace is not faster than the refresh's proven 1.1s")
    sent = []
    def fake(req, timeout=None):
        sent.append(_time.monotonic())
        if "gone" in req.full_url:
            raise _ue.HTTPError(req.full_url, 404, "no", {}, None)
        if "dead" in req.full_url:
            raise OSError("down")
        return _io.BytesIO(b'{"a": 1}')
    nap = TA.time.sleep
    with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(_io.StringIO()):
        some = TA.ahead([("x", "http://t/ok"), ("y", "http://t/gone"), ("z", "http://t/ok")],
                        None, fake, 0.05)
        gaps = [b - a for a, b in zip(sorted(sent), sorted(sent)[1:])]
        late = TA.ahead([("x", "http://t/ok")], _time.monotonic() - 1, fake, 0)
        try:
            TA.time.sleep = lambda s: None
            dead = TA.ahead([(i, "http://t/dead") for i in range(60)], None, fake, 0)
        finally:
            TA.time.sleep = nap
    ck(some == {"x": ({"a": 1}, True), "y": (None, True), "z": ({"a": 1}, True)},
       "answers come back by key; a 404 is (None, True)")
    ck(min(gaps) > 0.03, "workers share the pace; no burst")
    ck(late == {}, "nothing is asked after the deadline")
    ck(len(dead) < 15, "a TEDUH that is down is not asked sixty times")

# --------------------------------------------------------------------------
section("new-SPV sweep: family patterns resolve to the right tracker")
# --------------------------------------------------------------------------
# A family name in a company's name is one of the details compared. Longest
# pattern wins, so SETIA AWAN never lands on S P Setia.
try:
    import new_developers as ND
    import watch_developers as WD
    fams = WD.family_patterns()
    P_ = WD.read(os.path.join(ROOT, "projects.csv"))
    MT = ND.build_matcher(P_, [])
    ck(len(fams) >= 20, f"developer_families.csv loads ({len(fams)} patterns)")
    for pemaju, want in [("EXSIM MX4 SDN. BHD.", "exsim"),
                         ("SETIA AWAN HOLDINGS SDN. BHD.", "setiaawan"),
                         ("S P SETIA BERHAD", "spsetia"),
                         ("SCIENTEX QUATARI SDN. BHD.", "scientex"),
                         ("KHOO SOON LEE REALTY SDN. BHD.", "ksl"),
                         ("JXL KARANGAN DEVELOPMENT SDN. BHD.", "")]:
        got = MT.by_name(pemaju)[0]
        ck(got == want, f"{pemaju[:34]!r} -> {got or 'no match'!r}")
    ck(not MT.by_name("ECOLOGY SDN. BHD.")[0],
       "ECO matches whole words only, not ECOLOGY")
    # TS Law's SPVs never carry its name; their @tslawland.com email does.
    devs = WD.known_emails()
    doms = WD.domain_trackers(WD.read(os.path.join(ROOT, "projects.csv")), devs)
    ck(doms.get("tslawland.com") == "tslaw", "@tslawland.com -> tslaw")
    ck("sunway.com.my" not in doms, "a joint venture's partner domain (@sunway.com.my) is not borrowed")
    # Brightwood (31234-1), missed Nov-Dec 2026: Armani's domain is learned
    # from a tracked SPV's fresh email, the new SPV's comes with the listing.
    ck(doms.get("armanigroup.com.my") == "armani", "@armanigroup.com.my -> armani")
    ck(ND.from_sweep({"kod_pemaju": "31234", "emel": "x@armanigroup.com.my"})["emel"]
       == "x@armanigroup.com.my" and ND.from_sweep(None)["emel"] == "",
       "a new SPV's email is read from the listing row")
    ck(WD.SWEEP_PAGES >= 15, "the sweep reaches J Rayon's page (31147-1, page 7), with room")
    # Time budget (3 Dec 2026): a walk cut short resumes where it stopped
    # and wraps round, so no developer is skipped two days running.
    ck(WD.walk_order(["30141", "835", "31332"], None) == ["835", "30141", "31332"],
       "walk order with no resume point is by developer code")
    ck(WD.walk_order(["30141", "835", "31332"], "30141") == ["30141", "31332", "835"],
       "a cut-short walk resumes at its developer code and wraps round")
    ck(WD.walk_order(["30141", "835", "31332"], "31000") == ["31332", "835", "30141"],
       "a resume code that has gone starts at the next one above it")
    # A new phase shows on its developer tracker, not an area sheet that only
    # holds one of its projects (KSL 3390-89 / -90 off Johor, 15 Dec 2026).
    ck(WD.badge_trackers({"johor", "ksl"}) == "ksl", "a KSL phase shows on KSL, not Johor")
    ck(WD.badge_trackers({"johor"}) == "johor", "an area-only developer still shows on its area sheet")
    ck(WD.BUDGET_MIN < 35, f"watch budget {WD.BUDGET_MIN:.0f} min is under the step's 35-minute cap")
    ck("gmail.com" not in doms and WD.email_domain("x@gmail.com") == "",
       "webmail domains never match a developer")
    ck(doms.get("mahsing.com.my") == "mahsing", "@mahsing.com.my -> mahsing")
    ck(WD.name_tokens("Hanya Wahyu @ Taman Wahyu") == ["hanya", "wahyu"],
       f"every distinctive word is searched -> {WD.name_tokens('Hanya Wahyu @ Taman Wahyu')}")
    ck("hanya" in WD.words_of("RESIDENSI HAN-YA WAHYU"), "HAN-YA reads as hanya")
except Exception as e:                                     # noqa: BLE001
    ck(False, f"family-pattern checks failed to run ({e})")

# --------------------------------------------------------------------------
section("launch watch: every detail is compared before anything is a match")
# --------------------------------------------------------------------------
# Her rule, 29 Dec 2026 (match_developers.py). One detail used to decide. The
# cases are notices she answered; the companies' details are as TEDUH had them.
try:
    import apply_resolutions as AR
    import match_developers as MD
    def whose(**d):
        return MT.match(dict({"kod_pemaju": "99999", "nama_pemaju": "X SDN. BHD."}, **d))
    ck(whose(emel="a@armanigroup.com.my")[0] == "armani", "a developer's own email domain is enough")
    ck(whose(nama_pemaju="LAGENDA PROPERTIES X SDN. BHD.")[0] == "", "a family name alone is not enough")
    # SkyWorld's SPVs share one Gmail address; SKYSANCTUARY (20093) was missed until 27 Dec 2026.
    ck(whose(emel=" SkyworldSandM@gmail.com")[0] == "skyworld" and whose(emel="skyworld@gmail.com")[0] == "",
       "SkyWorld's shared Gmail address is enough, by the exact address only")
    t, n, d = whose(nama_pemaju="LAGENDA PROPERTIES X SDN. BHD.", induk="ACME HOLDINGS BERHAD",
                    induk_no="198901012432 (189740-X)", emel="z@gmail.com")
    ck(t == "" and [x["says"] for x in d if x["what"] == "parent"] == ["no"],
       "LAGENDA ETIKA's case: the name fits, the parent (ACME) does not -> no match")
    ck([x["what"] for x in d] == list(MD.WORDS), "all seven details are looked at, every time")
    told = MT.told(d, "lagenda")
    ck("Matches: company name" in told and "ACME" in told and "Not on TEDUH: phone" in told,
       f"and the notice says what matched, what did not and what is missing -> {told[:60]}...")
    ck(whose(induk="EXSIM DEVELOPMENT SDN BHD", induk_no="875164-W")[0] == "exsim", "a parent company is enough")
    ck(whose(emel="car_jb@sunway.com.my")[0] == "",
       "a joint-venture partner's email is not Majestic Gen's")
    ck(MD.words("NO.3A10, BLOCK A, PM2/1") == MD.words("No. 3a10, Block A, Pm 2/1"),
       "one office typed two ways is one office")
    ck(MD.digits("60342709968") == MD.digits("03-4270 9968"), "one phone typed two ways is one phone")
    ck(MD.company_ids("X", "201401014460 (1090546-D)") & MD.company_ids("Y", "1090546-D"),
       "one company number typed two ways is one number")
    # Rows with no code. Names are weighed by how rare their words are.
    NW = MD.NameWords([r["projek_nama"] for r in WD.read(WD.INDEX)], WD.words_of)
    def fits(project, tracker, nama, units=None, yours="", places=(), area=False, developer="", **co):
        row = {"project": project, "tracker": tracker, "total_units": yours, "developer": developer}
        co = dict({"kod_pemaju": "99999", "nama_pemaju": "X SDN. BHD."}, **co)
        return MD.row_match(row, {"nama": nama, "units": units, "company": co}, MT, NW,
                            WD.name_tokens(project), list(places), area)
    AG = dict(emel="a@armanigroup.com.my")
    ck(fits("Brightwood Residence Sungai Besi", "armani", "RESIDENSI BRIGHTWOOD SUNGAI BESI", 204, "204", **AG)[0]
       == "row", "Brightwood (31234-1) is offered on her row")
    for project, tracker, nama in [
            ("Brightwood Residence Sungai Besi", "armani", "TAMAN SUNGAI KARANGAN"),
            ("Skyline Bukit Bintang", "tslaw", "AMIBA BUKIT BINTANG"),
            ("Rosewood @ Taman Bestari Alma", "ksl", "RESIDENSI BESTARI"),
            ("Damansara Heights", "brdb", "SERENE KWASA DAMANSARA"),
            ("MA Land", "trinitygroup", "30 UNIT RUMAH BERKEMBAR, MA LAND"),
            ("Lakeside Cove Residences", "hck", "TAMAN CRYSTAL COVE")]:
        ck(fits(project, tracker, nama, 100)[0] == "", f"{nama[:28]} is not offered as {project[:24]} (she dismissed it)")
    ck(fits("Damansara Heights", "brdb", "D'NURI RESIDENCES @ KWASA DAMANSARA", 492,
            nama_pemaju="EXSIM MX4 SDN. BHD.", emel="s@exsim.my")[0] == "",
       "EXSIM MX4's D'Nuri is not BRDB's Damansara Heights")
    ck(fits("M Mira", "mahsing", "RESIDENSI M MIRA", 1000, nama_pemaju="MAXIM HEIGHTS SDN. BHD.",
            emel="MMira@mahsing.com.my")[0] == "row", "M Mira is Mah Sing's though its company says Maxim")
    ck(fits("Trinity Activerse", "trinitygroup", "TRINITY ONE PJ", 1847, "1847",
            nama_pemaju="TRINITY ASSETS SDN. BHD.", emel="m@trinitygroup.com.my")[0] == "row",
       "Trinity Activerse is found by its company and its 1,847 units")
    ck(fits("Brightwood Residence Sungai Besi", "armani", "SUNGAI UDANG PERMAI", 88, "204", **AG)[0] == "company",
       "another project of the same developer is a new project of theirs, not her row")
    v = fits("M Legasi 2", "mahsing", "M LEGASI 1", 300, emel="a@mahsing.com.my")
    ck(v[0] == "company" and "Number: TEDUH 1, yours 2" in v[1], "M Legasi 1 does not fill the M Legasi 2 row")
    v = fits("THE SHANG RESIDENCE", "status13", "RESIDENSI SHANG", 449, "898", area=True,
             developer="LINC VENTURE LAND SDN. BHD.", nama_pemaju="LINC VENTURE LAND SDN. BHD.")
    ck(v[0] == "row" and "the developer on your row" in v[1], "an area row is compared with the developer typed on it")
except Exception as e:                                     # noqa: BLE001
    ck(False, f"matching checks failed to run ({e!r})")

# --------------------------------------------------------------------------
section("developers with a licence and no project yet: asked, recorded, never a row")
# --------------------------------------------------------------------------
try:
    def listed(kod, projects=0, mula="09 Dec 2026", **k):
        return ND.from_list(dict({"kodPemaju": kod, "namaPemaju": "NEW CO SDN. BHD.", "jumlahProjek": projects,
                                  "lesenMula": mula, "emel": "a@armanigroup.com.my"}, **k))
    rec = [{"kod_pemaju": "39001", "status": "dismissed", "nama": "", "tracker": "armani"}]
    ls = {k: listed(k, **o) for k, o in {"39001": {}, "39002": {}, "39003": {"projects": 2}, "39004": {"mula": "-"},
                                         "39005": {"emel": "nobody@gmail.com"}, "39006": {}}.items()}
    new = ND.update(rec, ls, MT, {"39006"}, "2026-12-29")
    ck([r["kod_pemaju"] for r in new] == ["39002"],
       "only a licensed company with no project, not answered or tracked, that matches is put to her")
    ck(new[0]["status"] == "check" and new[0]["lesen_mula"] == "2026-12-09" and "armanigroup" in new[0]["why"],
       "it waits as 'check', with its licence date and what matched")
    ck(ND.hundreds(31545, __import__("datetime").date(2026, 12, 29), True)[0] == 300, "the first run reads from 30000")
    hs = [ND.hundreds(31545, __import__("datetime").date.fromordinal(739000 + i)) for i in range(16)]
    ck(all(315 in h and len(h) <= 4 for h in hs) and {h for x in hs for h in x} >= set(range(300, 316)),
       "each day reads the newest codes and one older hundred; all of them in 16 days")
    rows_ = [{"kod_pemaju": k, "status": st, "nama": "N", "tracker": "armani", "answered": ""}
             for k, st in [("1", "check"), ("2", "check"), ("3", "project"), ("4", "accepted")]]
    ck(AR.apply_companies({"1": "accept", "2": "dismiss", "3": "dismiss", "4": "accept"}, rows_, "2026-12-30")
       and [r["status"] for r in rows_] == ["accepted", "dismissed", "project", "accepted"],
       "her answers go on the record; one that has a project by now keeps that")
    ck(not AR.apply_companies({"1": "accept", "2": "dismiss"}, rows_, "2026-12-31"),
       "the same answers again change nothing")
    # Dismissing a company does not hide its first project (her call, 30 Dec
    # 2026). The whole watch, dry, against a stand-in TEDUH: five companies
    # with a project each, all on Armani's email but the last.
    import contextlib
    import io
    from unittest import mock
    co = {"39101": "dismissed", "39102": "dismissed", "39103": "accepted", "39104": "check", "39105": "dismissed",
          "38901": "dismissed", "38902": "dismissed"}
    onrec = [{"kod_pemaju": k, "status": st, "answered": "" if st == "check" else "2026-12-30", "nama": f"QX {k}",
              "tracker": "armani", "why": "old", "lesen_mula": "2026-12-01"} for k, st in co.items()]
    mail = {k: "a@armanigroup.com.my" for k in co}
    mail["39105"] = mail["38902"] = "nobody@gmail.com"
    def pem(k):
        return {"kod_pemaju": k, "nama_pemaju": f"QX {k} SDN. BHD.", "emel": mail[k]}
    def stand_in(jobs, *_a, **_k):
        out = {}
        for key, url in jobs:
            q = re.search(r"projek-swasta\?q=(3890\d)-1$", url)
            dev_ = re.search(r"developer-swasta.*q=(3890\d)", url)
            out[key] = ({"projects": {"data": [{"id": q[1] + "-1", "pemaju": pem(q[1])}]}} if q else
                        {"data": [{"kodPemaju": dev_[1], "namaPemaju": "QX", "jumlahProjek": 1,
                                   "lesenMula": "01 Dec 2026"}], "meta": {"last_page": 1}} if dev_ else None), True
        return out
    before_ = WD.read(WD.WATCH)
    gone_ = {"kod_projek": "39102-9", "kod_pemaju": "39102", "kind": "dismissed", "first_seen": "2026-12-30"}
    real_read, found_ = WD.read, []
    def reads(path):
        return [dict(gone_)] + before_ if path == WD.WATCH else real_read(path)
    def one(code, _net):
        k, _, n = code.rpartition("-")
        return ({"nama": "PANGSAPURI QXZ", "pemaju": {"nama": f"QX {k} SDN. BHD."}}, True) if k in co and n == "1" else (None, True)
    keep_why = WD.with_record
    def seen_why(rec_, why_):
        found_.append((rec_.get("kod_pemaju"), keep_why(rec_, why_)))
        return found_[-1][1]
    log_ = io.StringIO()
    real_run = ND.run
    with mock.patch.multiple(WD, ahead=stand_in, read=reads, fetch=one, with_record=seen_why, read_progress=lambda: {},
                             newest_registrations=lambda **_k: [
                                 {"id": k + "-1", "nama": "PANGSAPURI QXZ", "kod_pemaju": k, "pemaju": pem(k)}
                                 for k in co if k > "39"]), \
            mock.patch.object(WD.judge_again, "__defaults__", (None, stand_in)), \
            mock.patch.object(ND, "read_record", lambda: [dict(r) for r in onrec]), \
            mock.patch.object(ND, "run", lambda *a, **k: real_run(*a, **dict(k, ask=stand_in))), \
            mock.patch.object(sys, "argv", ["watch_developers.py", "--dry-run"]), contextlib.redirect_stdout(log_):
        WD.main()
    got_ = set(re.findall(r"^FOUND (\S+)", log_.getvalue(), re.M))
    why_ = dict(found_)
    ck("39101-1" in got_ and why_.get("39101", "").startswith("You dismissed this company on 30 Dec 2026. Matches: email"),
       f"a dismissed company's first project still comes back, saying so -> {why_.get('39101', '')[:58]}")
    ck("39102-1" not in got_, "once a project of it is dismissed too, it stays quiet")
    ck("39105-1" not in got_, "and it comes back only if its details match")
    ck({"39103-1", "39104-1"} <= got_ and why_["39103"].startswith("You approved this company"),
       "an approved company's project, and an unanswered one's, come as before")
    ck("38901-1" in got_ and why_.get("38901", "").startswith("You dismissed") and "38902-1" not in got_,
       "the same for a company too old for the project list's first pages")
    ck(all("new-spv armani" in ln for ln in log_.getvalue().splitlines() if ln.startswith("FOUND ")),
       "each a purple notice for her to answer, never an added row")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        for name, text in [("companies-armani-31532", "31532 accept\n31531 accept\n"), ("31531", "dismiss"),
                           ("31234-1", "accept")]:
            with open(os.path.join(td, name), "w", encoding="utf-8") as f:
                f.write(text)
        ck(AR.read_companies(td) == {"31532": "accept", "31531": "dismiss"},
           "Approve all is one file; a file for one company has the last word")
        ck(AR.read_answers(td) == {"31234-1": "accept"}, "project answers are read as before")
    R_ = ND.read_record()
    codes_ = {c.split("-")[0].strip() for p in P_ for c in (p.get("code") or "").split(",")}
    trk_ = {p["tracker"] for p in P_} - WD.AREA_TRACKERS
    bad_ = [r["kod_pemaju"] for r in R_ if r["status"] not in ND.STATUSES or r["tracker"] not in trk_
            or not r["kod_pemaju"].isdigit()]
    ck(not bad_ and len({r["kod_pemaju"] for r in R_}) == len(R_), f"the record file is sound ({len(R_)} companies) {bad_ or ''}")
    src_ = open(os.path.join(ROOT, "scripts", "new_developers.py"), encoding="utf-8").read()
    ck("write_projects" not in src_ and "auto_add" not in src_, "new_developers.py never writes projects.csv")
    wf_ = open(os.path.join(ROOT, ".github", "workflows", "watch-launches.yml"), encoding="utf-8").read()
    ck(wf_.count("data/teduh_new_developers.csv") == 3 and wf_.count("data/teduh_companies.csv") == 2,
       "the launch watch rebuilds the site for it and commits it")
except Exception as e:                                     # noqa: BLE001
    ck(False, f"new-developer checks failed to run ({e!r})")

# --------------------------------------------------------------------------
section("Check-notice answers: accept fills the right row, dismiss adds nothing")
# --------------------------------------------------------------------------
# An accepted name match must fill the code-less row it was matched to, never
# append a second one -- the duplicate Hanya Wahyu nearly got on 12 Oct 2026.
try:
    import apply_resolutions as AR
    cols = ["tracker", "tracker_label", "no", "project", "code", "developer",
            "apdl", "total_units", "remarks"]
    rows = [dict(zip(cols, ["tslaw", "TS Law", "6", "Hanya Wahyu @ Taman Wahyu",
                            "", "", "", "1816", "Not launched yet."]))]
    base = {"kod_pemaju": "", "pemaju": "X SDN. BHD.", "units": "900",
            "permit_mula": "", "trackers": "tslaw"}
    watch = [dict(base, kod_projek="31436-1", kind="name-match", nama="RESIDENSI HAN-YA WAHYU",
                  label="Hanya Wahyu @ Taman Wahyu"),
             dict(base, kod_projek="31999-1", kind="new-spv", nama="NEW ONE", label="@tslawland.com"),
             dict(base, kod_projek="31998-1", kind="new-spv", nama="NOT THEIRS", label="@tslawland.com")]
    AR.apply({"31436-1": "accept", "31999-1": "accept", "31998-1": "dismiss"}, watch, rows, cols)
    ck(len(rows) == 2, f"one row appended, for the new SPV only ({len(rows) - 1})")
    ck(rows[0]["code"] == "31436-1" and rows[0]["total_units"] == "1816",
       "name match filled row 6's code and kept her 1,816 units")
    ck(rows[1]["code"] == "31999-1" and rows[1]["no"] == "7", "new SPV became row 7")
    ck([w["kind"] for w in watch] == ["accepted", "accepted", "dismissed"],
       f"watch kinds -> {[w['kind'] for w in watch]}")
    AR.apply({"31436-1": "accept", "31999-1": "accept"}, watch, rows, cols)
    ck(len(rows) == 2, "applying the same answers again changes nothing")
    # A developer code she named for a code-less row (The Shang Residence =
    # 31361, Majestic PD Township* = 31510) is a guess for her to confirm:
    # its phases become name-match notices on that row, never auto-added
    # (her call, 03 Nov 2026). Accept fills her row; nothing else does.
    rows = [dict(zip(cols, ["status13", "", "13", "THE SHANG RESIDENCE", "",
                            "SHANG HEIGHT REALTY SDN. BHD.", "", "449", ""]))]
    extra = [{"value": "31361", "label": "The Shang Residence", "trackers": "status13"},
             {"value": "8763-2", "label": "Ukay Spring (Malton)", "trackers": "ukay"}]
    claims = WD.claimed_rows(extra, rows)
    ck(claims == {"31361": ("status13", "THE SHANG RESIDENCE")},
       f"31361 claims the code-less Shang row, by her row's own name -> {claims}")
    ck("add_rows" in dir(WD) and "claims" not in WD.add_rows.__code__.co_varnames,
       "add_rows() has no claim path left -- nothing named by her is auto-filled")
    find = dict(base, kod_projek="31361-1", kod_pemaju="31361", nama="RESIDENSI SHANG",
                units="450", permit_mula="2026-11-01", trackers="status13")
    ck(WD.add_rows(rows, cols, [find]) == [] and rows[0]["code"] == "",
       "a licensed 31361-1 is not written into projects.csv by the watch")
    watch = [dict(find, kind="name-match", label=claims["31361"][1])]
    AR.apply({"31361-1": "accept"}, watch, rows, cols)
    ck(len(rows) == 1 and rows[0]["code"] == "31361-1" and rows[0]["total_units"] == "449",
       "her accept fills the Shang row and keeps her 449 units")
    ck(WD.claimed_rows(extra, rows) == {}, "the claim lapses once the row has a code")
except Exception as e:                                     # noqa: BLE001
    ck(False, f"resolution checks failed to run ({e})")

# --------------------------------------------------------------------------
section("regroup(): roll-ups never change the arithmetic")
# --------------------------------------------------------------------------
# Guarded rather than assumed: when regroup() went missing the point was to get a
# readable list of what broke, not a traceback that hides every later check.
if not (have["regroup"] and have["note_for"]):
    ck(False, "regroup()/note_for() missing - skipping their checks")
else:
    park = {"1A": 327, "1B": 340, "2A": 215, "2B": 176}
    g, lab = UT.regroup(park, "30635-1")
    ck(sum(g.values()) == sum(park.values()), f"Parkland sum preserved ({sum(g.values())})")
    ck(set(g) == {"Phase 1", "Phase 2"}, f"Parkland grouped into phases -> {sorted(g)}")
    ck(lab == "", "Parkland label is '' so it reads 'Phase 1', not 'Block Phase 1'")

    cw = {"A": 449, "B1": 231, "B2": 285, "D1": 168, "D2": 288}
    g2, _ = UT.regroup(cw, "31100-1")
    ck(sum(g2.values()) == sum(cw.values()), f"Causewayz sum preserved ({sum(g2.values())})")
    ck(set(g2) == {"A", "B", "D"}, f"Causewayz grouped -> {sorted(g2)}")

    g3, lab3 = UT.regroup({"A": 5, "B": 6}, "835-14")
    ck(g3 == {"A": 5, "B": 6} and lab3 == "Block ", "ungrouped project passes through untouched")

    g4, _ = UT.regroup({"1A": 10, "9Z": 5}, "30635-1")
    ck(g4.get("9Z") == 5, "a block missing from the map keeps its own name")

    ck(UT.note_for({"A": 2}) == "Latest sales - Block A: 2 units",
       f"note wording -> {UT.note_for({'A': 2})!r}")
    ck(UT.note_for({}) == "" and UT.note_for({UT.OTHER: 3}) == "",
       "no blocks -> empty note (correct for a single tower)")

# --------------------------------------------------------------------------
section("config files parse and agree with each other")
# --------------------------------------------------------------------------
try:
    with open(os.path.join(ROOT, "projects.csv"), encoding="utf-8") as f:
        projects = list(csv.DictReader(f))
    ck(bool(projects), f"projects.csv parses ({len(projects)} rows)")
except Exception as e:                          # noqa: BLE001
    ck(False, f"projects.csv: {e}")
    projects = []

expected_cols = {"tracker", "project", "code", "total_units", "remarks", "note_prefix",
                 "unit_types", "apdl"}
if projects:
    missing = expected_cols - set(projects[0])
    ck(not missing, f"projects.csv has the columns the scripts read{'' if not missing else f' (missing {missing})'}")
    bad = [p["project"] for p in projects
           if str(p.get("total_units", "")).strip() and not str(p["total_units"]).strip().isdigit()]
    ck(not bad, f"total_units is numeric everywhere{'' if not bad else f' (bad: {bad})'}")

# The stale-remark rule: a remark the data has outgrown stops printing, and the
# two copies of the rule (website, Excel) must answer identically. Whole-remark
# match only -- a longer remark merely containing the phrase is left alone.
BD, BT = mods.get("build_dashboard"), mods.get("build_trackers")
if BD and BT and hasattr(BD, "stale_remark") and hasattr(BT, "stale_remark"):
    cases = [
        ({"remarks": "Not yet launched", "code": "1-1"}, 5, ""),
        ({"remarks": "Not yet launched", "code": "1-1"}, 0, "Not yet launched"),
        ({"remarks": "Not yet launched", "code": ""}, 5, "Not yet launched"),
        ({"remarks": "No TEDUH code", "code": "1-1"}, None, ""),
        ({"remarks": "No TEDUH code", "code": ""}, None, "No TEDUH code"),
        ({"remarks": "Big unit (not yet launched wing)", "code": "1-1"}, 5,
         "Big unit (not yet launched wing)"),
        # The same rule on note_prefix: a placeholder whose code was filled in.
        ({"note_prefix": "Not launched yet.", "code": "1-1"}, 5, ""),
        ({"note_prefix": "Not launched yet.", "code": "1-1"}, 0, "Not launched yet."),
        ({"note_prefix": "Block C is not opened yet.", "code": "1-1"}, 5,
         "Block C is not opened yet."),
    ]
    for proj, sold, want in cases:
        a, b = BD.remark_for(proj, "", sold), BT.remark_for(proj, "", sold)
        ck(a == want and b == want,
           f"stale remark: {proj.get('remarks') or proj.get('note_prefix')!r} sold={sold} code={'yes' if proj['code'] else 'no'} -> {want!r}")
else:
    ck(False, "stale_remark exists in both build_dashboard and build_trackers")

for fname in ["unit_types.json", "block_groups.json"]:
    path = os.path.join(ROOT, fname)
    if not os.path.exists(path):
        ck(False, f"{fname} is missing")
        continue
    try:
        json.load(open(path, encoding="utf-8"))
        ck(True, f"{fname} is valid JSON")
    except Exception as e:                      # noqa: BLE001
        ck(False, f"{fname}: {e}")

# every code named in block_groups.json should be a code we actually track,
# otherwise a roll-up silently does nothing
if projects and have["block_groups"]:
    tracked = set()
    for p in projects:
        for c in (p.get("code") or "").split(","):
            if c.strip():
                tracked.add(c.strip())
    for code in UT.block_groups():
        if code.startswith("_"):                # documentation keys
            continue
        ck(code in tracked, f"block_groups.json key {code!r} matches a tracked project code")
        # A per_code entry replaces block parsing with one figure per phase
        # (Ferringhi). Its inner keys must be that same project's codes, or a
        # phase would silently drop out of the note.
        spec = UT.block_groups().get(code)
        pc = spec.get("per_code") if isinstance(spec, dict) else None
        if pc:
            own = next(([c.strip() for c in (p.get("code") or "").split(",")]
                        for p in projects
                        if (p.get("code") or "").split(",")[0].strip() == code), [])
            stray = [k for k in pc if k not in own]
            ck(not stray, f"per_code keys for {code} are that project's own codes"
                          f"{'' if not stray else f' (stray: {stray})'}")

# unit_types keys named in projects.csv must exist in unit_types.json
if projects and have["config"]:
    known = set(UT.config())
    for p in projects:
        for k in (p.get("unit_types") or "").split(","):
            k = k.strip()
            if k:
                ck(k in known, f"unit_types {k!r} ({p['project']}) is defined in unit_types.json")

# --------------------------------------------------------------------------
section("pre-launch files point at real rows")
# --------------------------------------------------------------------------
# A find or page whose tracker + project matches no projects.csv row is
# silently dropped from the Pre-launch view -- a typo would hide it -- so
# every one must resolve. Rows that have since got a code still count: their
# finds stay as the record.
BD = mods.get("build_dashboard")
if projects and BD:
    rows = {((p.get("tracker") or "").strip(),
             (p.get("project") or "").replace("\n", " ").strip().upper()) for p in projects}
    tracking = re.compile(r"[?&](utm_\w+|gclid|gbraid|wbraid|gad_source|fbclid)=")
    for f in ("data/prelaunch_finds.csv", "data/prelaunch_pages.csv", "data/prelaunch_places.csv",
              "data/prelaunch_teduh.csv", "data/prelaunch_off.csv"):
        path = os.path.join(ROOT, f)
        if not os.path.exists(path):
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for i, r in enumerate(csv.DictReader(fh), 2):
                proj = (r.get("project") or "").strip()
                if proj:          # blank = new in an area, not on a tracker yet
                    ck(((r.get("tracker") or "").strip(), proj.upper()) in rows,
                       f"{f} line {i}: {r.get('tracker')} / {proj} is a projects.csv row")
                url = (r.get("url") or "").strip()
                if url:
                    ck(url.startswith(("http://", "https://")), f"{f} line {i}: url is a web address")
                    ck(not tracking.search(url), f"{f} line {i}: url carries no tracking code")
                stage = (r.get("stage") or "").strip()
                if stage:
                    ck(stage in BD.STAGES, f"{f} line {i}: stage {stage!r} is one of {BD.STAGES}")
                if f.endswith("finds.csv"):
                    ck((r.get("confidence") or "").strip() in ("", "strong", "possible", "weak"),
                       f"{f} line {i}: confidence is strong, possible or weak")
                    ck((r.get("status") or "").strip() in ("new", "accepted", "dismissed"),
                       f"{f} line {i}: status is new, accepted or dismissed")

# data/prelaunch_teduh.csv values are a full code (14159-1) or a bare
# developer code (14159); anything else would be silently skipped.
tp = os.path.join(ROOT, "data", "prelaunch_teduh.csv")
if os.path.exists(tp):
    with open(tp, newline="", encoding="utf-8") as fh:
        for i, r in enumerate(csv.DictReader(fh), 2):
            v = (r.get("value") or "").strip()
            ck(re.fullmatch(r"\d+(-\d+)?", v) is not None,
               f"data/prelaunch_teduh.csv line {i}: {v!r} is a code or a developer code")

# The TEDUH status watch against a fake TEDUH: first reading is a find, a
# quiet day is not, a changed permit or a new phase is. No network.
WPm = mods.get("watch_prelaunch")
if WPm:
    from datetime import date as _d
    _world = {}
    def _pl(name, frm, to, n, sold):
        return ({"projek": {"nama": name, "permitMula": frm, "permitTamat": to},
                 "pemaju": {"nama": "SPV SDN. BHD."}, "unitSummary": {"unit": n}},
                {"unitGroups": [{"units": [{"status": "sold"}] * sold + [{"status": "avail"}] * (n - sold)}]})
    class _F(WPm.Fetcher):
        def teduh(self, url, label):
            code = url.rsplit("/", 1)[1]
            if code not in _world:
                return None, True
            return _world[code][1 if "unit-projek" in url else 0], True
    _pause, WPm.TEDUH_PAUSE = WPm.TEDUH_PAUSE, 0
    _read, WPm.read = WPm.read, lambda path: ([{"tracker": "t", "project": "P", "value": "900-1", "label": "A"},
                                                {"tracker": "t", "project": "P", "value": "900", "label": ""}]
                                               if path == WPm.TEDUH_WATCH else _read(path))
    try:
        _seen, _k = {}, {("t", "P")}
        _world["900-1"] = _pl("OLD", "2024-01-06", "2025-01-05", 10, 4)
        r1 = WPm.teduh_watch(_F(99), _seen, _d(2026, 11, 4), _k)
        r2 = WPm.teduh_watch(_F(99), _seen, _d(2026, 11, 5), _k)
        _world["900-1"] = _pl("NEW NAME", "2027-01-10", "2028-01-09", 10, 5)
        _world["900-2"] = _pl("PHASE 2", "", "", 6, 0)
        r3 = WPm.teduh_watch(_F(99), _seen, _d(2026, 11, 6), _k)
        ck(len(r1) == 1 and "4 of 10 sold" in r1[0]["note"] and "(expired)" in r1[0]["permit"],
           "TEDUH watch: first reading reports name, sold and an expired permit")
        ck(r2 == [], "TEDUH watch: an unchanged day makes no find")
        ck(len(r3) == 2 and "OLD -> NEW NAME" in r3[0]["note"] and "(current)" in r3[0]["permit"]
           and "900-2" in r3[1]["note"], "TEDUH watch: a rename, a new permit and a new phase are each reported")
        ck(_seen["teduh_next"] == {"900": 2}, "TEDUH watch: the phase probe remembers 900-2")
    finally:
        WPm.TEDUH_PAUSE, WPm.read = _pause, _read

# Developer sites one level down (3 Nov 2026): the listing pages it follows,
# and a picture-only project tile matched by its address alone.
if WPm:
    _front = [("https://www.brdb.com.my/property", "Property"),
              ("https://www.brdb.com.my/portfolio/eden", "Eden"),
              ("https://chinhinproperty.com/properties", "x"),
              ("https://chinhinproperty.com/properties?category=Nature", "Nature"),
              ("https://www.brdb.com.my/property/", "again"),
              ("https://other.example/projects", "agent")]
    ck(WPm.listing_pages(_front, "www.brdb.com.my") == ["https://www.brdb.com.my/property"],
       "pre-launch: listing pages are same-site, unfiltered, listed once")
    # www or not is the same site (myra.com.my -> www.myra.com.my, 20 Nov 2026)
    ck(WPm.site_of("https://www.Myra.com.my:443/myra-homes/") == WPm.site_of("https://myra.com.my/") == "myra.com.my",
       "pre-launch: www. and a port don't make another site")
    ck(WPm.listing_pages([("https://www.myra.com.my/projects/", "x")], {"myra.com.my"})
       == ["https://www.myra.com.my/projects/"],
       "pre-launch: a www link counts as the same site as the address without www")
    _slug = WPm.slug_words("https://www.brdb.com.my/portfolio/damansara-heights-coming-soon")
    ck(_slug == "damansara-heights-coming-soon".replace("-", " "),
       "pre-launch: a link's address reads as words")
    ck(WPm.has(_slug, "damansara heights"),
       "pre-launch: a text-less tile still matches its no-code row by its address")

# Rows named by their place, and industrial or commercial ones (28 Dec 2026).
if WPm:
    from datetime import date as _d2, timedelta as _td
    _two = [{"tracker": "maxim", "tracker_label": "Maxim", "project": "Taman Desa (Maxim site)"},
            {"tracker": "tslaw", "tracker_label": "TS Law", "project": "Taman Desa (TS Law site)"},
            {"tracker": "sks", "tracker_label": "SKS", "project": "Mall @ Tampoi (SKS and MB World site)"},
            {"tracker": "mbworld", "tracker_label": "MB World", "project": "Mall @ Tampoi (SKS and MB World site)"}]
    ck([p["tracker"] for _, p in WPm.name_rows(_two)] == ["maxim", "tslaw", "sks"],
       "pre-launch: two developers' sites in one place stay two rows, one project on two trackers is one")
    ck(all(WPm.broad(p) for p in _two) and not WPm.site_named("KL Exchange (KLX)")
       and not WPm.site_named("BBR North @ Kuala Selangor (industrial)"),
       "pre-launch: a row named by its place counts only next to its developer")
    _nocode = WPm.no_code_rows(WPm.read(WPm.PROJECTS))
    ck(not any(WPm.not_homes(p["project"]) for p in _nocode) and WPm.not_homes("Gerbang Nusajaya (UEM and AME industrial site)")
       and WPm.trade("Elmina Business Park 2") and not WPm.trade("Perdana Peak Suites") and not WPm.trade("Corus Hotel Residences"),
       "pre-launch: homes only -- no industrial or commercial row or notice, suites are homes")
    _turns = [sum(WPm.news_today(p, _d2(2026, 12, 28) + _td(i)) for i in range(7)) for p in _nocode]
    ck(set(_turns) <= {1, 7}, "pre-launch: every no-code row's news is searched daily or once in seven days")
    WDn = mods.get("watch_developers")
    ck(WDn.name_tokens("Taman Desa (Maxim site)") == [] and WDn.name_tokens("KLOOP @ Klebang (commercial)") == []
       and WDn.name_tokens("M Tiara II") == ["tiara"],
       "name watch: a place, an industrial or a commercial row is not searched on TEDUH")

# New launches by developer (28 Dec 2026): report only.
NL = mods.get("find_new_launches")
if NL and WPm:
    _all = WPm.read(WPm.PROJECTS)
    _devs = {p["tracker"] for p in _all if p["tracker"] not in WPm.AREA_WORDS}
    ck(_devs == set(NL.NEWS_NAMES), "new launches: every developer tracker has its news names "
       + ", ".join(sorted(_devs ^ set(NL.NEWS_NAMES))))
    _old = [p for p in _all if p["code"].strip()]
    def _j(t, h):
        return NL.judge(h, NL.NEWS_NAMES[t][1], NL.names_for(_old, t))
    ck(_j("lbs", "LBS Bina previews KLOOP Lifestyle Hub in Melaka")[0]
       and _j("mahsing", "Mah Sing deepens Ampang bet with RM1.92bil M Araya")[0]
       and _j("mahsing", "Mah Sing launches M Aurora 2")[0], "new launches: a launch she does not track is flagged")
    ck(_j("mahsing", "Mah Sing launches M Aurora") == (False, "names M AURORA")
       and not _j("binastra", "Binastra bags RM300 mil contract for condominium")[0]
       and not _j("lagenda", "Lagenda Properties on track for RM1.9bil sales")[0],
       "new launches: her own project, a contract and sales results are not")
    _own = lambda h, p: NL.own_page("https://" + h + p, {h})
    ck(_own("binastra.com", "/collection/binastra-embassy/") and _own("ecoworld.my", "/ecobusinesspark7/")
       and _own("sksgroup.com.my", "/project/senai-29/?portfolioCats=60")
       and _own("tslawland.com", "/en/our-projects/skyline-kl") is True,
       "new launches: a project's page counts without a project word in its address")
    ck(not any(_own("hck.my", p) for p in ("/careers/", "/8-ways-to-protect-your-home-during-rainy-season/",
               "/investor-relations/share-price-tools", "/our-projects/completed-projects/", "/2026/11/12/a-story/")),
       "new launches: company pages, lists and articles do not")
    _d = __import__("datetime").date
    ck(len(NL.merge([{"title": "LBS Launches RM400 Million KLOOP Commercial Development In Melaka", "date": _d(2026, 12, 7), "via": "a"},
                     {"title": "LBS Bina previews KLOOP Lifestyle Hub in Melaka", "date": _d(2026, 12, 7), "via": "b"}],
                    ["LBS"])) == 1, "new launches: two outlets on one story are one line")
    _src = open(os.path.join(ROOT, "scripts", "find_new_launches.py"), encoding="utf-8").read()
    ck(_src.count('"w"') == 1 and "open(args.report" in _src, "new launches: the script writes its report and nothing else")

# The pre-launch watch must never write projects.csv: adding a project is
# always her Accept. A cheap guard against a future edit that forgets.
wp = os.path.join(ROOT, "scripts", "watch_prelaunch.py")
if os.path.exists(wp):
    src = open(wp, encoding="utf-8").read()
    ck(not re.search(r"open\(\s*PROJECTS[^)]*['\"][wa]", src) and "write_projects" not in src,
       "watch_prelaunch.py never writes projects.csv")

# The brochure / APDL check (21 Nov 2026): permit numbers in page and PDF
# text, PDF links with spaces or in iframes, and a fake developer site whose
# APDL PDF names a no-code row -- one find, Strong, permit in its column.
# No network: the fetcher and the PDF reader are stand-ins.
WB = mods.get("watch_brochures")
if WB:
    _t = ("No. Permit Iklan & Jualan: 20164-3/06-2028/0447(N)-(S) Tempoh Sah: 06/06/2025 - 05/06/2028. "
          "Lesen 5534-32 / 08 - 2027 / 0754 (A)-(S); tel 03-1234/5678, fax 2024/1234")
    _p = WB.permits_in(_t)
    ck([x["code"] for x in _p] == ["20164-3", "5534-32"], "brochures: permit numbers give their TEDUH codes")
    ck(_p[0]["valid"] == "06/06/2025 - 05/06/2028" and _p[1]["valid"] == "",
       "brochures: a permit keeps its own validity, never its neighbour's")
    _h = ('<a href="Halaman 1-AP-19.08.2025.pdf">APDL</a><iframe src="/files/e-brochure.pdf"></iframe>'
          '<a href="/terms.pdf">Terms</a>')
    _l = WB.pdf_links_of(_h, "https://www.dev.my/projek/")
    ck(("https://www.dev.my/projek/Halaman 1-AP-19.08.2025.pdf", "APDL") in _l
       and any(u == "https://www.dev.my/files/e-brochure.pdf" for u, _ in _l),
       "brochures: PDF links are found in links and iframes")
    ck(WB.quote_url("https://www.dev.my/a b.pdf") == "https://www.dev.my/a%20b.pdf"
       and WB.quote_url("https://www.dev.my/a%20b.pdf") == "https://www.dev.my/a%20b.pdf",
       "brochures: spaces are encoded once, never twice")
    ck(WB.code_list("30962-1,30962-2\n19355-6") == {"30962-1", "30962-2", "19355-6"},
       "brochures: a multi-code cell gives every code")

    _site = {"https://www.dev.my/": '<a href="/our-projects/the-hilltop/">The Hilltop</a>'
                                    '<a href="/careers/">Jobs</a>',
             "https://www.dev.my/our-projects/the-hilltop/": '<title>The Hilltop</title>'
                                                            '<a href="APDL_Hilltop.pdf">APDL</a>'}
    _tables = {WPm.PROJECTS: [{"tracker": "dev", "project": "The Hilltop @ Somewhere", "code": "",
                               "developer": "DEV SDN BHD", "tracker_label": "Dev"},
                              {"tracker": "dev", "project": "Old One", "code": "900-1",
                               "developer": "DEV SDN BHD", "tracker_label": "Dev"}],
               WPm.SOURCES: [{"kind": "developer", "url": "https://www.dev.my/", "developer": "Dev",
                              "tracker": "dev", "probe": "ok"}],
               WPm.PAGES: [], WPm.FINDS: [], WPm.TEDUH_WATCH: []}
    class _BF(WB.Fetch):
        def get(self, url, label):
            self.asked += 1
            self.final[url] = url
            return _site.get(url)
        def get_pdf(self, url, label):
            self.asked += 1
            return b"%PDF fake", ""
    _wread, _fetch, _ptext = WPm.read, WB.Fetch, WB.pdf_text
    WPm.read = lambda path: _tables.get(path, [])
    WB.Fetch = _BF
    WB.pdf_text = lambda raw: ("Projek: Hilltop. Permit 31999-1/03-2028/0101(N)-(S) sah 01/03/2026 - 28/02/2028. "
                               "Phase 1 permit 900-1/01-2027/0001(N)-(S)", "")
    import tempfile
    _out = os.path.join(tempfile.mkdtemp(), "bro.md")
    try:
        WB.main(["--report", _out])
        _rep = open(_out, encoding="utf-8").read()
        ck("Would-be finds (1)" in _rep and "**The Hilltop @ Somewhere** (dev) -- APDL 31999-1/03-2028/0101(N)-(S), "
           "valid 01/03/2026 - 28/02/2028 -- strong" in _rep,
           "brochures: an APDL PDF on the developer's page for a no-code row is one Strong find")
        ck("900-1/01-2027/0001(N)-(S) (on a tracker)" in _rep, "brochures: a code already on a tracker is no find")
        ck("/careers/" not in _rep, "brochures: the company's own pages are not read as projects")
    finally:
        WPm.read, WB.Fetch, WB.pdf_text = _wread, _fetch, _ptext

wb = os.path.join(ROOT, "scripts", "watch_brochures.py")
if os.path.exists(wb):
    src = open(wb, encoding="utf-8").read()
    ck("PROJECTS" in src and not re.search(r"open\(\s*W\.PROJECTS[^)]*['\"][wa]", src),
       "watch_brochures.py never writes projects.csv")

# Skip words are a plain substring test, so a note that uses one in passing
# keeps its row from being read. On 21 Dec 2026 four rows marked "ok -- read
# from GitHub in the Firecrawl test" would have left the daily watch the day
# "firecrawl" became a skip word; the stand-in run caught it before it went in.
if WPm:
    with open(os.path.join(ROOT, "prelaunch_sources.csv"), newline="", encoding="utf-8") as fh:
        _src = list(csv.DictReader(fh))
    _bad = [_r["url"] for _r in _src if (_r.get("probe") or "").strip().lower().startswith("ok")
            and any(w in _r["probe"].lower() for w in WPm.SKIP_WORDS)]
    ck(not _bad, "prelaunch_sources.csv: no 'ok' note uses a skip word" + (f" -- {', '.join(_bad)}" if _bad else ""))
    _bad = [_r["url"] for _r in _src if "firecrawl" in (_r.get("probe") or "").lower() and _r["kind"] != "developer"]
    ck(not _bad, "prelaunch_sources.csv: only developer rows go to Firecrawl" + (f" -- {', '.join(_bad)}" if _bad else ""))

# Pre-launch via Firecrawl (21 Dec 2026), against a stand-in Firecrawl and
# temporary files: the first read of a site is silent, a project page that
# appears later is a "new in <tracker>" notice whose name Accept can read,
# eight at once is a site changing its addresses (no notices), a link naming
# a no-code row is a find on it, and the step waits two days between runs.
WF = mods.get("watch_firecrawl")
if WF and WPm:
    import tempfile
    import apply_prelaunch_resolutions as APR
    _tmp = tempfile.mkdtemp()
    _pages = {}
    _asked = []
    def _page(self, url):
        _asked.append(url)
        self.credits += 1
        return ("<html>" + " ".join(f'<a href="{h}">{t}</a>' for h, t in _pages.get(url, [])) + "</html>", url, "") \
            if url in _pages else (None, url, "408: timed out")
    _fake = {WPm.SOURCES: [{"kind": "developer", "url": "https://dev.example/", "developer": "Dev", "tracker": "devt",
                            "probe": "firecrawl; blocked"},
                           {"kind": "developer", "url": "https://ok.example/", "developer": "Ok", "tracker": "okt",
                            "probe": "ok"}],
             WPm.PROJECTS: [{"tracker": "devt", "project": "Dev Towers", "code": "900-1", "developer": "Dev",
                             "total_units": "100"},
                            {"tracker": "devt", "project": "Sapphire Hills", "code": "", "developer": "Dev",
                             "total_units": "300"}]}
    _saved = (WPm.read, WF.Firecrawl.page, WF.MEMORY, WPm.FINDS, WPm.RUNS, WPm.SEEN, WF.PAUSE)
    WPm.read = lambda path: _fake.get(path, [])
    WF.Firecrawl.page, WF.PAUSE = _page, 0
    WF.MEMORY, WPm.FINDS, WPm.RUNS, WPm.SEEN = (os.path.join(_tmp, n) for n in ("m.json", "f.csv", "r.csv", "s.json"))
    def _finds():
        if not os.path.exists(WPm.FINDS):
            return []
        with open(WPm.FINDS, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh, fieldnames=WPm.FIELDS))
    try:
        _pages["https://dev.example/"] = [("/projects/", "Projects"), ("/projects/dev-towers", "Dev Towers"),
                                          ("/about-us", "About")]
        _pages["https://dev.example/projects/"] = [("/projects/dev-towers", ""), ("/projects/old-park", "Old Park")]
        WF.main(["--force"])
        ck(_finds() == [], "Firecrawl: the first read of a site is silent")
        _m = json.load(open(WF.MEMORY))
        ck(set(_m["pages"]) == {"dev.example", "dev.example/projects"} and _m["credits"],
           "Firecrawl: only 'firecrawl' rows are asked, front page and project list, credits counted")
        _pages["https://dev.example/projects/"] += [("/projects/marina-bay?lang=zh", "x"), ("/projects/marina-bay", "Learn more"),
                                                    ("/projects/sapphire-hills", "Sapphire Hills"), ("/news/award", "Award")]
        WF.main(["--force"])
        _f = _finds()
        _new = [f for f in _f if not f["project"]]
        _row = [f for f in _f if f["project"]]
        ck(len(_new) == 1 and _new[0]["tracker"] == "devt" and _new[0]["url"].endswith("/projects/marina-bay")
           and APR.name_from_note(_new[0]["note"])[:2] == ("Marina Bay", "Dev"),
           "Firecrawl: a new project page is one notice, named 'Marina Bay (Dev)' for Accept")
        ck(len(_row) == 1 and _row[0]["project"] == "Sapphire Hills" and _row[0]["by"] == "Developer",
           "Firecrawl: a link naming a no-code row is a find on that row")
        _pages["https://dev.example/projects/"] += [(f"/projects/p{i}-new", "") for i in range(WF.REDESIGN + 2)]
        WF.main(["--force"])
        ck(len(_finds()) == len(_f), "Firecrawl: a site changing all its addresses at once makes no notices")
        _n = len(_finds())
        _pages["https://dev.example/projects/"] += [("/projects/late-one", "Late One")]
        WF.main([])
        ck(len(_finds()) == _n, "Firecrawl: a second run the same day asks nothing")
        # Maxim's layout (21 Dec 2026): front page -> /project-portfolio/ ->
        # /ongoing-projects/ and /completed-projects/; project pages at the top
        # level with no project word. The completed list is never asked.
        _fake[WPm.SOURCES] = [{"kind": "developer", "url": "https://flat.example/", "developer": "Flat",
                               "tracker": "flatt", "probe": "firecrawl"}]
        _fake[WPm.PROJECTS] = _fake[WPm.PROJECTS] + [{"tracker": "flatt", "project": "Residensi Max II", "code": "1-1",
                                                      "developer": "Flat", "total_units": "10"}]
        _pages["https://flat.example/"] = [("/project-portfolio/", "PROJECTS"), ("/contact-us/", "CONTACT")]
        _pages["https://flat.example/project-portfolio/"] = [("/contact-us/", "CONTACT"), ("/ongoing-projects/", "Ongoing"),
                                                             ("/completed-projects/", "Completed")]
        _pages["https://flat.example/ongoing-projects/"] = [("/contact-us/", "CONTACT"), ("/residensi-max-ii/", "Residensi Max II")]
        WF.main(["--force"])
        _n = len(_finds())
        _pages["https://flat.example/ongoing-projects/"].append(("/the-address-jb/", "The Address, Johor Bahru"))
        del _asked[:]
        WF.main(["--force"])
        _new = _finds()[_n:]
        ck(len(_new) == 1 and _new[0]["tracker"] == "flatt" and _new[0]["url"].endswith("/the-address-jb/")
           and APR.name_from_note(_new[0]["note"])[:2] == ("The Address", "Flat")
           and not any("completed" in u for u in _asked),
           "Firecrawl: Maxim's flat project pages under Ongoing Projects; the completed list is never asked")
    finally:
        WPm.read, WF.Firecrawl.page, WF.MEMORY, WPm.FINDS, WPm.RUNS, WPm.SEEN, WF.PAUSE = _saved
    ck(WF.project_link("https://dev.example/property/region/kl/project/tenun", {"dev.example"})
       and not WF.project_link("https://dev.example/bm/projects/x", {"dev.example"})
       and not WF.project_link("https://dev.example/projects/", {"dev.example"})
       and not WF.project_link("https://dev.example/projects/brochure.pdf", {"dev.example"})
       and not WF.project_link("https://other.example/projects/x", {"dev.example"})
       and WF.project_link("https://dev.example/project-portfolio/residensi-max", {"dev.example"})
       and not WF.project_link("https://dev.example/property/search-all", {"dev.example"})
       and not WF.project_link("https://dev.example/property/tresor-loyalty-programme", {"dev.example"})
       and not WF.project_link("https://dev.example/property/buyer-guide/greater-kuala-lumpur", {"dev.example"})
       and not WF.project_link("https://dev.example/our-development/perak/", {"dev.example"})
       and not WF.project_link("https://dev.example/property/region/iskandar-puteri", {"dev.example"}),
       "Firecrawl: project pages are same-site, one level under a project word, not a file, a language copy, "
       "a search, guide or loyalty page, a state or a region (UEM and Lagenda, 21 Dec 2026)")
    ck(WF.listings([("https://dev.example/project-portfolio/", "Portfolio"), ("https://dev.example/projects/", "x")],
                   {"dev.example"}) == ["https://dev.example/projects/", "https://dev.example/project-portfolio/"],
       "Firecrawl: Maxim's /project-portfolio/ is followed as a project list")
    _nm = WF.tracked_names([{"project": "M Aurora", "tracker": "mahsing"}, {"project": "Residensi Hana", "tracker": "x"},
                            {"project": "KL Exchange (KLX)", "tracker": "tslaw"},
                            {"project": "The Queenswoodz", "tracker": "exsim"}, {"project": "Hanaz Suites", "tracker": "exsim"},
                            {"project": "MENARA SURIA KENCANA (PHOENIZ SUITES @ KL CITY CENTRE)", "tracker": "exsim"},
                            {"project": "Jasmine", "tracker": "scientex"}, {"project": "M Mira", "tracker": "mahsing"},
                            {"project": "Allamanda @ Meridin East", "tracker": "mahsing"}])
    _ta = lambda path, tk, a="": WF.tracked_as(a, "https://d.example/projects/" + path, _nm, tk)
    ck(_ta("hana-residences", "x") == "Residensi Hana" and _ta("x1", "tslaw", "KLX") == "KL Exchange (KLX)"
       and _ta("old-klang-road-condo-m-aurora", "mahsing") == "M Aurora"
       and _ta("the-queenswoodz-bukit-jalil", "exsim") == "The Queenswoodz"
       and _ta("hanaz-suites-kl-city-centre", "exsim") == "Hanaz Suites"
       and _ta("phoeniz-suites-city-centre", "exsim").startswith("MENARA SURIA")
       and _ta("mmira", "mahsing") == "M Mira"
       and _ta("allamanda-meridin-east-pasir-gudang", "mahsing") == "Allamanda @ Meridin East",
       "Firecrawl: her project under an SEO address is hers (M Aurora, Queenswoodz, Hanaz, Phoeniz, mmira)")
    ck(_ta("m-aurora-2", "mahsing", "M Aurora 2") == "" and _ta("allamanda-3-meridin-east", "mahsing") == ""
       and _ta("pasir-gudang-house-jasmine", "mahsing") == "" and _ta("hanaz-heights", "mahsing") == "",
       "Firecrawl: a number or phase word makes it new; a one-word name claims pages only on its own developer's site")
    ck(not WF.project_link("https://exsim.com.my/portcat/ongoing-project/page/2/", {"exsim.com.my"})
       and WF.listings([("https://exsim.com.my/portcat/completed-project/", "x"),
                        ("https://exsim.com.my/portcat/ongoing-project/", "y")], {"exsim.com.my"})
       == ["https://exsim.com.my/portcat/ongoing-project/"],
       "Firecrawl: Exsim's page/2 is no project, and its completed-projects list is not read")
    _src = open(os.path.join(ROOT, "scripts", "watch_firecrawl.py"), encoding="utf-8").read()
    ck(not re.search(r"open\(\s*W\.PROJECTS[^)]*['\"][wa]", _src) and "FIRECRAWL_API_KEY" in _src
       and not re.search(r"print\([^)]*\.key\b", _src),
       "watch_firecrawl.py never writes projects.csv and never prints the key")

# New launches inside news articles (29 Dec 2026), against a stand-in Firecrawl
# and temporary files. What it must never do: report a project already on a
# tracker (under its TEDUH name, a phase, a description of a site row or an
# earlier notice), trust a name or a figure that is not in the article, or
# spend the credits the developer sites need.
WA = mods.get("watch_articles")
if WA and WF and WPm:
    import tempfile
    import apply_prelaunch_resolutions as APR
    from datetime import date as _date
    _tmp = tempfile.mkdtemp()
    _asked, _answers = [], {}
    def _post(self, path, body, wait):
        _asked.append((path, body))
        a = _answers.get(body.get("query") or (body["url"], "json" if isinstance(body["formats"][0], dict) else "md"))
        if a is None:
            return 402, {"error": "no credits"}, 0
        return 200, a, 0
    _story = ("Mah Sing Group Bhd plans to launch four projects in 2027. M Zara in Setapak has a gross development value of "
              "RM500 million and 812 units. M Legasi 2 is next. The group will also launch a township in Mentakab, Pahang, "
              "with 40 acres. M Vela is a joint venture with SkyWorld. " + "Filler words to separate the two. " * 20 +
              "Its Saigon Heights is in Ho Chi Minh City. SkyWorld Development Bhd will launch SkyNova in Batu Caves in 2027. "
              "Sky Trade Park in Klang is for 2027. The Residensi Han-ya site and M Aurora Tower B are on track. The board declared 99 billion.")
    _g = lambda **k: k
    _answers.update({
        "Mah Sing" + WA.WORDS: {"creditsUsed": 4, "data": {"news": [
            {"url": "https://theedgemalaysia.com/node/1", "title": "Mah Sing to launch four projects", "snippet": "GDV"},
            {"url": "https://other.example/copy", "title": "Mah Sing to launch four projects", "snippet": "copied"},
            {"url": "https://facebook.com/x", "title": "Mah Sing launches", "snippet": ""}],
            "web": [{"url": "https://other.example/b", "title": "Property news", "description": "nobody named"}]}},
        ("https://theedgemalaysia.com/node/1", "md"): {"data": {"markdown": _story, "metadata": {
            "creditsUsed": 1, "statusCode": 200, "publishedTime": "2026-12-20T01:00:00Z"}}},
        ("https://theedgemalaysia.com/node/1", "json"): {"data": {"metadata": {"creditsUsed": 5}, "json": {"projects": [
            _g(name="M Zara", developer="Mah Sing Group Bhd", place="Setapak, Kuala Lumpur", type="residential",
               launch="2027", gdv="RM500 million", units="812"),
            _g(name="M Legasi 2", developer="Mah Sing Group Bhd", place="Semenyih"),
            _g(name="Upcoming township in Mentakab", developer="Mah Sing Group Bhd", place="Mentakab, Pahang", size="40 acres",
               gdv="99 billion"),
            _g(name="Saigon Heights", developer="Mah Sing", place="Ho Chi Minh City, Vietnam"),
            _g(name="SkyNova", developer="SkyWorld Development Bhd", place="Batu Caves, Selangor", type="residential", launch="2027"),
            _g(name="Sky Trade Park", developer="SkyWorld Development Bhd", place="Klang", type="industrial", launch="2027"),
            _g(name="Residensi Han-Ya", developer="Mah Sing Group Bhd", place="Taman Desa"),
            _g(name="M Aurora Tower B", developer="Mah Sing Group Bhd", place="Old Klang Road"),
            _g(name="M Invented", developer="Mah Sing Group Bhd", place="Rawang", gdv="RM1 billion"),
            _g(name="", developer="Mah Sing Group Bhd", place="Pahang"),
            _g(name="Big Tower", developer="Somebody Else Bhd", place="Klang")]}}},
        "SkyWorld Development" + WA.WORDS: {"creditsUsed": 4, "data": {"web": [
            {"url": "https://theedgemalaysia.com/node/1", "title": "Mah Sing, SkyWorld to launch", "description": "SkyWorld"}]}},
    })
    _row = lambda t, n, c="", l="": {"tracker": t, "tracker_label": l, "project": n, "code": c, "developer": "", "total_units": ""}
    _fake = {WPm.PROJECTS: [_row("mahsing", "M Aurora", "900-1", "Mah Sing"), _row("mahsing", "Hanya", "901-1", "Mah Sing"),
                            _row("mahsing", "M Legasi 2", "", "Mah Sing"), _row("skyworld", "SkyArena", "902-1", "Skyworld"),
                            _row("johor", "Somewhere", "903-1")],
             WA.INDEX: [{"kod_projek": "901-1", "kod_pemaju": "901", "nama_pemaju": "X SDN BHD", "projek_nama": "RESIDENSI HAN-YA",
                         "daerah": "Kuantan", "unit": "1", "permit_mula": "2026-01-01"}]}
    _saved = (WPm.read, WF.Firecrawl.post, WF.MEMORY, WPm.FINDS, WPm.RUNS)
    _realread = WPm.read
    WF.MEMORY, WPm.FINDS, WPm.RUNS = (os.path.join(_tmp, n) for n in ("m.json", "f.csv", "r.csv"))
    WPm.read = lambda path: _realread(path) if path.startswith(_tmp) else _fake.get(path, [])
    WF.Firecrawl.post = _post
    with open(WPm.FINDS, "w", newline="", encoding="utf-8") as fh:
        csv.DictWriter(fh, fieldnames=WPm.FIELDS).writeheader()
    try:
        WA.main([])
        _f = WPm.read(WPm.FINDS)
        _by = {APR.name_from_note(f["note"])[0]: f for f in _f}
        ck(set(_by) == {"M Zara", "Mentakab (Mah Sing site)", "SkyNova"},
           f"articles: three new projects are reported, nothing of hers, industrial, overseas or invented (got {sorted(_by)})")
        ck(APR.name_from_note(_by["M Zara"]["note"]) == ("M Zara", "Mah Sing", "812")
           and "Setapak, Kuala Lumpur; residential; launch: 2027; GDV RM500 million; 812 units" in _by["M Zara"]["note"]
           and _by["M Zara"]["note"].endswith('The Edge Malaysia, 2026-12-20') and not _by["M Zara"]["project"],
           "articles: a notice opens with 'Name (Developer)' for Accept, then place, type, launch, GDV, units and the article")
        ck("99 billion" not in _by["Mentakab (Mah Sing site)"]["note"] and "40 acres" in _by["Mentakab (Mah Sing site)"]["note"]
           and WPm.site_named("Mentakab (Mah Sing site)"),
           "articles: a site with no name is written her way, without a figure that stands far from it in the article")
        ck(_by["SkyNova"]["tracker"] == "skyworld", "articles: another tracked developer's project goes to that developer's tracker")
        ck(sum(1 for p, _ in _asked if p == "scrape") == 2, "articles: the copy, social media and a story without the "
           "developer are not opened; one article read once and listed once")
        _m = json.load(open(WF.MEMORY))
        ck(_m["credits"] == {_date.today().strftime("%Y-%m"): 10} and list(_m["articles"]["swept"]) == ["mahsing"],
           "articles: credits are counted with the developer sites', the developer remembered")
        ck([r["run"] for r in WPm.read(WPm.RUNS)] == ["articles"], "articles: its own line on the Pre-launch page's clock")
        _n = len(_asked)
        WA.main([])
        ck(len(_asked) == _n, "articles: a second run the same day asks nothing")
        WA.main(["--force"])
        ck([b.get("query", "")[:8] for p, b in _asked[_n:]][:1] == ["SkyWorld"] and len(WPm.read(WPm.FINDS)) == len(_f)
           and not any(p == "scrape" for p, _ in _asked[_n:]),
           "articles: the next developer is the one checked longest ago; an article already used is not paid for again")
        del _answers["Mah Sing" + WA.WORDS]
        _m = json.load(open(WF.MEMORY))
        _m["articles"]["swept"] = {"skyworld": "2026-12-01", "mahsing": "2026-01-01"}
        json.dump(_m, open(WF.MEMORY, "w"))
        WA.main(["--force"])
        ck(json.load(open(WF.MEMORY))["articles"]["swept"]["mahsing"] == "2026-01-01",
           "articles: a refused developer is tried again, not marked as checked")
        _m["credits"] = {_date.today().strftime("%Y-%m"): WF.MONTH_CAP - WA.ENOUGH + 1}
        json.dump(_m, open(WF.MEMORY, "w"))
        _n = len(_asked)
        WA.main(["--force"])
        ck(len(_asked) == _n, "articles: near the month's limit the rest is kept for the developer sites")
    finally:
        WPm.read, WF.Firecrawl.post, WF.MEMORY, WPm.FINDS, WPm.RUNS = _saved
    # Names from the lists Firecrawl gave on 28 Dec 2026, against her rows of
    # that day (copied here, so renaming a row never fails the pre-flight).
    _h = WA.Hers([_row("maxim", "Residensi Maxim Alam", "31046-1", "Maxim"), _row("mahsing", "M Grand Minori", "1-1", "Mah Sing"),
                  _row("mahsing", "Allamanda 5 & 6 @ Meridin East", "2-1", "Mah Sing"), _row("mahsing", "M AURORA", "3-1", "Mah Sing"),
                  _row("lbs", "Pangsapuri Kita Sejati", "4-1", "LBS"), _row("paramount", "Sejati Residences 3-Storey Park Homes", "5-1", "Paramount"),
                  _row("avaland", "Meria @ Cybersouth (commercial)", "", "Avaland"), _row("lagenda", "La Lumiere (Nova/Lyra phases)", "6-1", "Lagenda"),
                  _row("ecoworld", "EBP 8 (Eco Business Park, industrial)", "", "Ecoworld")], [],
                 [{"kod_projek": "31046-1", "kod_pemaju": "31046", "nama_pemaju": "", "projek_nama": "RESIDENSI MAXIM D'PARC",
                   "daerah": "", "unit": "0", "permit_mula": ""}], [])
    for _t, _n, _want in [("maxim", "Maxim D\u2019Parc", True), ("mahsing", "M Grand Minori Phase 2", True),
                          ("mahsing", "Meridin East", True), ("mahsing", "M Aurora 2", False), ("lbs", "KITA Sejati", True),
                          ("ecoworld", "Eco Business Park VIII", True), ("ecoworld", "Eco Business Park 7", False), ("avaland", "Meria Commercial Hub", True),
                          ("paramount", "Sejati by the Lake", False), ("lagenda", "La Lumi\u00e9re", True)]:
        ck(bool(_h.project(_t, _n)) == _want, f"articles: {_n} is {'hers' if _want else 'new'} (got {_h.project(_t, _n)!r})")
    # What the test runs of 29 Dec 2026 got wrong at first, as fixed samples.
    _idx = [{"kod_projek": f"10316-{i}", "kod_pemaju": "10316", "nama_pemaju": "HORIZON HILLS", "projek_nama": f"Horizon Hills (fasa {i})",
             "daerah": "Johor Bahru", "unit": "9", "permit_mula": d} for i, d in enumerate(("2009-03-05", "2012-06-29", "2026-01-10"), 1)]
    _idx.append({"kod_projek": "10168-4", "kod_pemaju": "10168", "nama_pemaju": "NOVA", "projek_nama": "Residensi M Astra",
                 "daerah": "Kuala Lumpur", "unit": "1426", "permit_mula": "2025-11-01"})
    _idx.append({"kod_projek": "11295-28", "kod_pemaju": "11295", "nama_pemaju": "SCIENTEX (SKUDAI)", "projek_nama": "Scientex Jawi",
                 "daerah": "Seberang Perai Selatan", "unit": "267", "permit_mula": "2025-10-07"})
    _h = WA.Hers([_row("gamuda", "Haus on 15", "13950-3", "Gamuda Land"), _row("uem", "Aspira Hills @ Gerbang Nusajaya", "7-1", "UEM"),
                  _row("exsim", "Lot 149 @ KLCC (Exsim site)", "", "Exsim"), _row("mahsing", "M Aurora", "3-1", "Mah Sing"),
                  _row("scientex", "Iris", "11295-28", "Scientex"), _row("malton", "Mutiara Lake Puchong", "8-1", "Malton"),
                  _row("ecoworld", "IBTEC South @ Kulai (industrial)", "", "Ecoworld")], [], _idx, [])
    _story = WA.norm_text("Exsim will turn a 1.6-acre site near KLCC into a mixed-use project comprising a hotel. Horizon Hills by Gamuda Land. "
                          "UEM Sunrise has launches at the former Dutch Lady site, and Gerbang Nusajaya Industrial Park of 402 acres. "
                          "Mah Sing's M Astra. An industrial park in Kulai by EcoWorld. twentyfive7 and Embun Hill of Gamuda Land. "
                          "Camdenz Suites by Exsim. Scientex plans a property development in Jawi, RM3.4 billion. "
                          "Malton bought a new site in Puchong of 5 acres.")
    for _t, _g, _want in [
            ("gamuda", {"name": "Horizon Hills", "status": "planned"}, "a township on TEDUH since 2009"),
            ("gamuda", {"name": "twentyfive7", "type": "mixed"}, "only named, nothing new said"),
            ("gamuda", {"name": "Embun Hill", "status": "planned"}, "new"),
            ("gamuda", {"name": "Ambiance", "place": "Hai Phong"}, "overseas"),
            ("mahsing", {"name": "M Astra", "status": "completed"}, "new"),
            ("uem", {"name": "Gerbang Nusajaya Industrial Park", "type": "industrial", "size": "402 acres"}, "industrial or commercial"),
            ("scientex", {"name": "property development in Jawi", "gdv": "RM3.4 billion"}, "yours: Iris"),
            ("malton", {"name": "new site in Puchong", "size": "5 acres"}, "new"),
            ("exsim", {"name": "Camdenz Suites", "type": "commercial", "status": "available"}, "new"),
            ("uem", {"name": "upcoming launches at the former Dutch Lady site", "place": "Klang Valley"}, "new"),
            ("ecoworld", {"name": "industrial park", "place": "Kulai, Johor", "type": "industrial"}, "industrial or commercial"),
            ("exsim", {"name": "mixed-use project comprising a hotel", "place": "Kuala Lumpur", "size": "1.6 acres"},
             "yours: Lot 149 @ KLCC (Exsim site)")]:
        _, _why, _note = WA.judge({"developer": _h.said(_t)[0], **_g}, _t, _story, _h, _date(2026, 12, 29))
        ck(_why == _want, f"articles: '{_g['name'][:45]}' -- {_want} (got {_why!r})")
        if "Dutch" in _g["name"]:
            ck(_note.startswith("Dutch Lady (") and WPm.site_named(WA.APR.name_from_note(_note)[0]),
               f"articles: a site with no name yet is named by its place (got {_note[:60]!r})")
    # A row she deleted stays as a dismissed notice: not offered again, never
    # called her row, and a shop or factory project hides no homes built there.
    _gone = lambda t, note: {"tracker": t, "project": "", "status": "dismissed", "note": note}
    _h = WA.Hers([_row("chinhin", "Alvera", "", "Chin Hin"), _row("exsim", "Hanaz", "1-1", "Exsim"),
                  _row("lbs", "Sejati", "2-1", "LBS"), _row("uem", "Aspira", "3-1", "UEM")],
                 [_gone("chinhin", "The NeX Phase 2 (Chin Hin) -- The Edge"), _gone("exsim", "Lot 149 @ KLCC (Exsim site) (Exsim) -- EdgeProp"),
                  _gone("lbs", "KLOOP @ Klebang (commercial) (LBS) -- NST"),
                  _gone("uem", "Gerbang Nusajaya (UEM and AME industrial site) (UEM) -- The Edge")], [], [])
    _story = WA.norm_text("Chin Hin has The NeX Phase 2. Exsim plans a 1.6-acre site at KLCC, and Exsim's Zenka in KLCC. "
                          "LBS has KLOOP and KLOOP Residences in Klebang. UEM Sunrise has 40 acres at Gerbang Nusajaya.")
    for _t, _g, _want in [("chinhin", {"name": "The NeX Phase 2", "type": "mixed"}, "yours: an earlier notice, The NeX Phase 2"),
                          ("exsim", {"name": "mixed-use project", "place": "KLCC", "type": "mixed"}, "yours: Lot 149 @ KLCC (Exsim site)"),
                          ("exsim", {"name": "Zenka", "place": "KLCC", "type": "residential", "status": "planned"}, "new"),
                          ("lbs", {"name": "KLOOP", "type": "mixed"}, "yours: an earlier notice, KLOOP @ Klebang (commercial)"),
                          ("lbs", {"name": "KLOOP Residences", "type": "residential", "status": "planned"}, "new"),
                          ("uem", {"name": "", "place": "Gerbang Nusajaya", "type": "residential", "size": "40 acres"}, "new")]:
        _, _why, _note = WA.judge({"developer": _h.said(_t)[0], **_g}, _t, _story, _h, _date(2026, 12, 29))
        ck(_why == _want, f"articles, deleted row: '{_g['name'] or _g['place']}' -- {_want} (got {_why!r})")
        ck("your row" not in _note and "you already have" not in _note, f"articles: a deleted row is not called hers ({_note[:80]!r})")
    _src = open(os.path.join(ROOT, "scripts", "watch_articles.py"), encoding="utf-8").read()
    ck(not re.search(r"open\(\s*W\.PROJECTS[^)]*['\"][wa]", _src) and not re.search(r"print\([^)]*\.key\b", _src),
       "watch_articles.py never writes projects.csv and never prints the key")

# Her pre-launch answers: each file in data/prelaunch_resolved/ is named by
# a find id and says accept or dismiss. A file whose find has gone (a note
# edited after she answered) would silently do nothing, so it is flagged.
rdir = os.path.join(ROOT, "data", "prelaunch_resolved")
if os.path.isdir(rdir) and projects:
    import apply_prelaunch_resolutions as APR
    with open(os.path.join(ROOT, "data", "prelaunch_finds.csv"), newline="", encoding="utf-8") as fh:
        ids = {APR.find_id(r) for r in csv.DictReader(fh)}
    answers = APR.read_answers(rdir)
    for name in sorted(os.listdir(rdir)):
        if name.startswith("."):
            continue
        fid = os.path.splitext(name)[0].lower()
        ck(fid in answers, f"data/prelaunch_resolved/{name}: says accept or dismiss")
        ck(fid in ids, f"data/prelaunch_resolved/{name}: matches a line in prelaunch_finds.csv")

# Accepting a "new in your area" check makes a projects.csv row from the
# find's note. On 23 Nov 2026 a note whose name ended at a colon put the
# whole sentence in as the name, with 8 Conlay's 1,062 units (named in the
# note for comparison) instead of the project's 1,072.
import apply_prelaunch_resolutions as APR
for note, want in [
    ("LUNAR Seputeh (MRCB Land) -- 483 units, 683-1,646 sf; Unveiled 2 Oct", ("LUNAR Seputeh", "MRCB Land", "483")),
    ("The ATAS, Taman Desa (Maxim Global) -- 624 units; Check", ("The ATAS", "Maxim Global", "624")),
    ("Armani Hallson Bukit Bintang: Armani Group's own post 21 Nov on 'today's official launch'; "
     "may or may not be 8 Conlay (8 Conlay is on Jalan Conlay with 1,062 units; this one is near "
     "Jalan Alor with 1,072 units)", ("Armani Hallson Bukit Bintang", "", "")),
    ("The Reya @ KL East (Sime Darby): 'Your Greatest Move' event Sat 14 Nov", ("The Reya @ KL East", "Sime Darby", "")),
    ("'W Project Cochrane' (Chinese agent ad, Adrian Property): freehold", ("W Project Cochrane", "", "")),
    ("TR Prestige (MKH Property page) -- 'in the heart of Kuala Lumpur'", ("TR Prestige", "", "")),
    ("Unnamed Melawati freehold semi-D condo -- 200 units, 4-5 bed", ("", "", "200")),
    ("Posted 7 Nov: 'KSL Mutiara Bestari 4', gated double-storey", ("", "", "")),
    ("EdgeProp 21 Nov: Armani Group launched Armani Hallson Bukit Bintang", ("", "", "")),
    ("'The only affordable freehold, 5 minutes to Mid Valley' (agent HomeCity, Seputeh search)", ("", "", "")),
]:
    got = APR.name_from_note(note)
    ck(got == want, f"pre-launch accept: {note[:45]!r}... -> {want} (got {got})")

# --------------------------------------------------------------------------
section("sort and filter: states, types, stalled")
# --------------------------------------------------------------------------
FP = mods.get("fill_places")
if FP:
    for raw, want in [("Wp Kuala Lumpur", "Kuala Lumpur"), ("Pulau Pinang", "Penang"), ("Selangor", "Selangor"),
                      ("Petaling ", ""), ("-", ""), ("", ""), (None, "")]:
        ck(FP.clean_state(raw) == want, f"clean_state({raw!r}) -> {want!r} (got {FP.clean_state(raw)!r})")
    with open(os.path.join(ROOT, "data", "project_places.csv"), newline="", encoding="utf-8") as fh:
        rows_ = list(csv.DictReader(fh))
    ck(all(r["state"] in FP.STATES for r in rows_), "project_places.csv holds only real states")
    ck(len({r["code"] for r in rows_}) == len(rows_), "project_places.csv has one line per code")
if BD:
    for names, want in [(["Rumah Teres"], "Landed"), (["Rumah Bandar"], "Landed"), (["Pangsapuri Servis", "Soho"], "High-rise"),
                        (["Rumah Teres", "Rumah Pangsa/Kondo"], "Mixed"), (["Something New"], ""), ([], "")]:
        ck(BD.type_bucket(names) == want, f"type_bucket({names}) -> {want!r}")
    five = [("2026-10-23", 10), ("2026-10-30", 10), ("2026-11-06", 10), ("2026-11-13", 10), ("2026-11-20", 10)]
    ck(BD.stalled(five, 0) is True, "stalled: nothing sold across four weeks")
    ck(BD.stalled(five, 2) is False, "stalled: a sale since the last Friday is not stalled")
    ck(BD.stalled(five[:-1] + [("2026-11-20", 11)], 0) is False, "stalled: one sale in the window is not stalled")
    ck(BD.stalled(five[1:], 0) is None, "stalled: under four weeks of readings is too new to say")

# --------------------------------------------------------------------------
section("Analysis page")
# --------------------------------------------------------------------------
if BD:
    with open(os.path.join(ROOT, "scripts", "analysis.js"), encoding="utf-8") as fh:
        ajs = fh.read()
    ck(BD.TEMPLATE.count("__ANALYSIS_JS__") == 1, "the page has one place for analysis.js")
    ck("</script" not in ajs.lower(), "analysis.js cannot close the page's script tag early")
    for aid in ["sec-analysis", "anform", "anq", "anex", "anread", "antabs", "anctl", "anout", "homeask", "homeq"]:
        ck(f'id="{aid}"' in BD.TEMPLATE, f"the page has #{aid}, which analysis.js looks up")
    import shutil, subprocess
    if shutil.which("node"):
        rc = subprocess.run(["node", "--check", os.path.join(ROOT, "scripts", "analysis.js")], capture_output=True)
        ck(rc.returncode == 0, "analysis.js parses")
    for a in ["summary", "price", "launch"]:
        ck(f"ANSWERS.{a} = " in ajs and f"['{a}', " in ajs, f"the Analysis page has its {a} tab")
    ck("a: 'summary'," in ajs, "the Analysis page opens on Summary")
    ck("const nameKey = p => baseKey(p) + (inTwo(p)" in ajs, "one name in two states is two projects (Daisy, Jasmine)")
    ck("GLITCH[c]" in ajs and "x[0] < bad[0] || x[0] > bad[1]" in ajs, "readings TEDUH got wrong are skipped on the Analysis page")

# --------------------------------------------------------------------------
section("Weekly sales chart axis")
# --------------------------------------------------------------------------
# A negative week (TEDUH turning sold units back to unsold) once drew the
# pace line far outside the chart: the axis started at 0. weekScale() must
# cover every value it is given, negative or not. And the whole tracker's bar
# (24 Dec 2026) is the sum of the table's NEW column for that week, so a
# project's first reading is never counted as a sale.
if BD:
    m = re.search(r"function weekScale\(vals, h\) \{.*?\n\}", BD.TEMPLATE, re.S)
    ck(m is not None, "the page has weekScale() for the weekly chart")
    ck("#weekly svg{overflow:hidden}" in BD.TEMPLATE, "the weekly chart cannot paint outside its box")
    import shutil, subprocess
    if m and shutil.which("node"):
        cases = [[-8, 5.3, -400, -98.3, -76, -118.8, -14, -124.5, 10],   # Armani Hallson KLCC, Dec 2026
                 [1, 4.5, 2, 4.0, 7, 3.5, 7, 4.25, 1], [0, 0, 0], [-3], [0.4, 1200]]
        js = m.group(0) + "\nconst C = " + json.dumps(cases) + ";\n" + \
             "console.log(JSON.stringify(C.map(v => { const s = weekScale(v, 200);" \
             " return s.k > 0 && s.up >= Math.max(...v) && s.dn >= -Math.min(...v)" \
             " && (s.up + s.dn) * s.k <= 200.001; })));"
        rc = subprocess.run(["node", "-e", js], capture_output=True, text=True)
        ok = rc.returncode == 0 and all(json.loads(rc.stdout or "[]") or [False])
        ck(ok, "weekScale() covers negative weeks and big swings (axis holds every value)")
        w = re.search(r"function weekSums\(list, n\) \{.*?\n\}", BD.TEMPLATE, re.S)
        js = (w.group(0) if w else "") + "\nconst P = s => ({ weekly: s.map(([d, v]) => ({ d, v })) });" \
            "const L = [P([['a', 10], ['b', 12], ['c', 9], ['d', 9], ['e', 15]]), P([['c', 500], ['d', 501], ['e', 503]]), P([['e', 80]])];" \
            "console.log(JSON.stringify(weekSums(L, 3).map(x => [x.d, x.v, x.n, x.total, x.avg])));"
        rc = subprocess.run(["node", "-e", js], capture_output=True, text=True)
        got = json.loads(rc.stdout) if rc.returncode == 0 and rc.stdout.strip() else None
        ck(got == [["c", -3, 1, 509, None], ["d", 1, 2, 510, None], ["e", 8, 2, 598, 2]],
           "a whole tracker's week is the sum of its NEW column; a first reading is not a sale")
    T = BD.TEMPLATE
    ck("function projList(" in T and 'id="sec-list"' in T
       and not any(x in T for x in ("function sellthru(", "function bytype(", "function trends(", "sec-sellthru", "sec-trends")),
       "one project list stands in for the three long charts")
    _an = open(os.path.join(ROOT, "scripts", "analysis.js"), encoding="utf-8").read()
    ck("AN.home()" in T and all(x in T for x in ('id="hometiles"', 'id="homewk"', 'id="homebest"'))
       and re.search(r"return \{[^}]*\bhome\b[^}]*\bGLITCH\b", _an) is not None,
       "Home opens with this week's figures, worked out by the Analysis page's own code")
    # Compare, New launches, Launches by year and Movement (24 Dec 2026).
    fy = re.search(r"  function foldYears\(rows, keep\) \{.*?\n  \}", _an, re.S)
    sp = re.search(r"  const spanOf = .*?;\n", _an)
    if fy and sp and shutil.which("node"):
        js = fy.group(0) + "\n" + sp.group(0) + "const Y = (n, u, s) => ({ name: String(n), units: u, sold: s, unsold: u - s });" \
            "const R = [Y(1992, 10, 9), Y(2015, 20, 20), Y(2016, 5, 1), Y(2017, 7, 7), Y(2024, 9, 3), Y(2026, 50, 5)];" \
            "const L = foldYears(R, 10), f = x => [x.name, x.units, x.sold];" \
            "console.log(JSON.stringify([L.length, f(L[0]), f(L[1]), f(L[2]), f(L[10]), L.reduce((a, r) => a + r.units, 0), foldYears(R.slice(4), 10).map(r => r.name)," \
            " spanOf(-5, -5, 15), spanOf(15, -5, 15), spanOf(.5, 0, 1)]));"
        rc = subprocess.run(["node", "-e", js], capture_output=True, text=True)
        got = json.loads(rc.stdout) if rc.returncode == 0 and rc.stdout.strip() else None
        ck(got == [11, ["Up to 2016", 35, 30], ["2017", 7, 7], ["2018", 0, 0], ["2026", 50, 5], 101, ["2024", "2025", "2026"],
                   {"left": 0, "width": 25}, {"left": 25, "width": 75}, {"left": 0, "width": 50}],
           "years: older ones fold into one column, an empty year keeps its place, no unit is lost; a minus bar runs left of nought")
    ck(fy is not None and sp is not None and "pc.short.length * 2 <= P.list.length ?" in _an and "No net sold figure for " in _an,
       "Compare gives no net sold figure where most projects were not read when the period began")
    ck(all(x in _an for x in ("rankTable(h, rows, by,", "speed(h, list)", "yearCols(h, rows)")) and _an.count("onHit(hit, e =>") == 2,
       "Compare, New launches and Launches by year draw their own charts, and a tap shows the figures")
    ck("text-anchor': left ? 'end' : 'start'" in T and "Sold and unsold card" not in T,
       "Movement draws units put back to the left, in orange")

# --------------------------------------------------------------------------
section("TEDUH prices (website only)")
# --------------------------------------------------------------------------
PRX = mods.get("prices")
if PRX:
    import json as _j
    units = [(250000, 240000, True, False), (480000, None, False, True), (480000, 430000, True, True),
             (650000, 600000, True, False), (6000000, None, False, False), (None, None, False, False)]
    r = PRX.summarise(units, ["1-1"], "2026-12-08")
    bands = _j.loads(r["bands"])
    ck(sum(b[1] for b in bands) == int(r["priced"]), "price bands add up to the priced units")
    ck(sum(b[2] for b in bands) == sum(1 for u in units if u[0] and u[2]), "band sold counts add up to the priced sold units")
    ck(int(r["units"]) == len(units) and int(r["sold"]) == 3, "unit and sold counts are every unit, priced or not")
    ck(PRX.label(0) == "Below 300k" and PRX.label(len(PRX.BANDS) - 1).endswith("and above"), "band labels read whole")
    ck(PRX.band_of(300000) == 1 and PRX.band_of(299999) == 0, "a price on a band edge goes to the higher band")
    # Prices TEDUH typed wrong (24 Dec 2026): out of every figure, flagged, units still counted.
    ou = [(536888, 536888, True, False), (910827145041, 910827145041, True, False), (1240, 1240, True, False),
          (555412, 6163, True, False), (828900, 117700, True, False), (42000, 42000, True, False), (825000, 441000, True, False)]
    o = PRX.summarise(ou, ["1-1"], "2026-12-24")
    ck((o["units"], o["sold"], o["priced"], o["odd"]) == (7, 7, 5, 4), "a wrong price is flagged; its unit still counts as a unit and as sold")
    ck((o["list_lo"], o["list_hi"], o["spa_lo"], o["spa_hi"]) == (42000, 828900, 42000, 536888), "wrong prices stay out of the price ranges; RM 42,000 homes and a 47% discount stay in")
    ck(_j.loads(o["odd_eg"])[0] == ["list", 910827145041] and r["odd"] == 0 and r["odd_eg"] == "", "the wrong prices are kept for the note, and only when there are any")
    if BD:
        ck("function oddNote(" in BD.TEMPLATE and "'RM !'" in BD.TEMPLATE and "oddNote(r)" in BD.TEMPLATE, "the page flags a wrong TEDUH price with a short note")
    import tempfile as _tf
    with _tf.TemporaryDirectory() as td:
        wf = os.path.join(td, "w.csv")
        r0 = dict(r, bands="[[1,3,1,0,0,0],[4,1,0,0,0,0]]")
        PRX.save_week(wf, "2026-12-11", [r0]); PRX.save_week(wf, "2026-12-18", [r0])
        ck(PRX.week_change(wf)[1] == "", "price bands: no four-week figure until a Friday four weeks back is saved")
        r1 = dict(r, bands="[[1,3,3,0,0,0],[4,1,0,0,0,0]]")
        PRX.save_week(wf, "2027-01-08", [r0]); PRX.save_week(wf, "2027-01-08", [r1])
        wk = PRX.week_change(wf)
        ck(wk == (["2026-12-11", "2026-12-18", "2027-01-08"], "2026-12-11", "2027-01-08", {"1-1": {1: 2, 4: 0}}),
           "price bands: sold in four weeks is Friday less Friday, and a second run replaces its own Friday")
    bw = os.path.join(ROOT, "data", "teduh_price_bands_weekly.csv")
    if os.path.exists(bw):
        from datetime import date as _d
        with open(bw, newline="", encoding="utf-8") as fh:
            wks = {x["week"] for x in csv.DictReader(fh)}
        ck(all(_d.fromisoformat(w).weekday() == 4 for w in wks), "teduh_price_bands_weekly.csv holds Fridays only")
    pf = os.path.join(ROOT, "data", "teduh_prices.csv")
    if os.path.exists(pf):
        # load() hands the bands back already decoded.
        prows = PRX.load(pf)
        bad = [k for k, row in prows.items()
               if sum(b[1] for b in (row.get("bands") or [])) != int(row.get("priced") or 0)]
        ck(not bad, f"teduh_prices.csv: each project's bands add up to its priced units ({len(prows)} projects)"
           + (f"; not: {bad[:5]}" if bad else ""))
FD = mods.get("fetch_details")
if FD:
    ck(callable(getattr(FD, "parse", None)) and callable(getattr(FD, "main", None)), "fetch_details has parse() and main()")
if BD:
    ck(callable(getattr(BD, "price_of", None)), "build_dashboard has price_of()")
    for aid in ["prcard", "prname", "prices"]:
        ck(f'id="{aid}"' in BD.TEMPLATE, f"the page has #{aid}, which the price panel uses")

# --------------------------------------------------------------------------
section("NAPIC market page")
# --------------------------------------------------------------------------
NPC = mods.get("napic")
if NPC:
    ck(NPC.key("TMN PULAI DUTA") == NPC.key("Taman Pulai Duta"), "napic: TMN and TAMAN read the same")
    ck(NPC.key("RESIDENSI MH PLATINUM 3") != NPC.key("RESIDENSI MH PLATINUM 2"), "napic: phase numbers keep phases apart")
    ck(NPC.key("Residensi Dian II") == NPC.key("RESIDENSI DIAN 2"), "napic: roman phase numbers read as digits")
    ck(NPC.key("TMN BESTARI INDAH") != NPC.key("TMN BESTARI PERDANA"), "napic: place words are not thrown away")
    sch = [{"state": "Selangor", "district": "Gombak", "area": "Gombak", "scheme": "NADAYU 63", "sales": "16",
            "first": "2023-02-01", "last": "2025-07-03", "high_share": "1.0", "median_price": "450000",
            "median_psf": "400", "latest_sales": "0", "latest_median_price": "", "latest_median_psf": ""},
           {"state": "Selangor", "district": "Gombak", "area": "Gombak", "scheme": "TAMAN NADAYU", "sales": "900",
            "first": "2021-01-04", "last": "2026-01-01", "high_share": "0.0", "median_price": "600000",
            "median_psf": "300", "latest_sales": "0", "latest_median_price": "", "latest_median_psf": ""}]
    proj = [{"tracker": "ukay", "project": "Nadayu 63", "code": "11078-3", "total_units": "296", "apdl": "2014-09-10"}]
    idx = {"11078-3": {"negeri": "Selangor", "daerah": "Gombak", "projek_nama": "NADAYU63 @ MELAWATI"}}
    cs = NPC.candidates(proj, idx, {"11078-3": {"Rumah Pangsa/Kondo"}}, sch)
    ck(len(cs) == 1 and cs[0]["candidates"][0]["napic"] == "NADAYU 63" and cs[0]["candidates"][0]["allpass"],
       "napic: a same-name match in the same district passes every check")
    ck(all(c["napic"] != "TAMAN NADAYU" or not c["allpass"] for c in (cs[0]["candidates"] if cs else [])),
       "napic: a township with more sales than units never passes every check")
    pd = NPC.page_data(proj, idx, {}, schemes=sch,
                       answers={cs[0]["candidates"][0]["id"]: {"answer": "accept", "tracker": "ukay", "project": "Nadayu 63",
                                                               "napic": "NADAYU 63", "district": "Gombak"}} if cs else {})
    ck(len(pd["confirmed"]) == 1 and not any(c["napic"] == "NADAYU 63" for o in pd["toConfirm"] for c in o["candidates"]),
       "napic: a confirmed match leaves the list to confirm")
    tracked = {(r["tracker"], r["project"]) for r in csv.DictReader(open(os.path.join(ROOT, "projects.csv"), encoding="utf-8"))}
    for aid, a in NPC.read_answers().items():
        ck(a["answer"] in ("accept", "dismiss") and a.get("napic") and a.get("district"),
           f"data/napic_resolved/{aid}: says accept or dismiss and names the NAPIC development")
        if a["answer"] == "accept" and (a.get("tracker"), a.get("project")) not in tracked:
            ck(False, f"data/napic_resolved/{aid}: confirms a match for {a.get('project')!r}, no longer on {a.get('tracker')!r}")
    if os.path.exists(NPC.MARKET):
        with open(NPC.MARKET, encoding="utf-8") as fh:
            mk = json.load(fh)
        ck(all(k in mk for k in ("quarters", "periods", "areas", "stats", "schemes", "newest")), "napic_market.json has what the page reads")
        ck(all(st + "|*" in mk["stats"] for st in mk["areas"]), "napic_market.json has an All-of figure for every state")
        ck("districts" in mk, "napic_market.json has whole-district prices (for the income section)")
NQT = mods.get("napic_tables")
if NQT:
    section("NAPIC quarterly tables (reader rules, offline)")
    ck([NQT.area_name(n) for n in ("Kulai Jaya", "Kulaijaya", "Hulu selangor", "Mukim Hulu Klang", "Seksyen 1 - 100",
                                    "Bandar Kuala Lumpur", "Ledang")]
       == ["Kulai", "Kulai", "Hulu Selangor", "Ulu Kelang", "KL City Centre", "KL City Centre", "Tangkak"],
       "napic_tables: NAPIC's old and new district spellings read as the Market page's")
    ck([NQT.state_name(t) for t in ("W.P. KUALA LUMPUR", "WP KUALA LUMPUR", "JOHOR Q3 2026", "MALAYSIA", "PUTRAJAYA")]
       == ["Kuala Lumpur", "Kuala Lumpur", "Johor", "Malaysia", None], "napic_tables: state headings, with and without a quarter")
    ck([NQT.band(t) for t in ("RM100,000 Or Less", "Below RM 100,000", "RM 300,001- RM 400,000",
                              "RM 900,001 - RM 1,000,000", "More Than RM1,000,000", "RM 1,000,001 & Above")]
       == ["Under 100k", "Under 100k", "300k–400k", "900k–1m", "Over 1m", "Over 1m"], "napic_tables: price ranges in every wording")
    ck([NQT.num(v) for v in ("357*", "ND", "-", "1,544", 12.0, None)] == [357, 0, 0, 1544, 12, 0],
       "napic_tables: footnote marks, ND and dashes read as numbers")
    ck(NQT.age_of("2025 Q4", "2026 Q3") == 3 and NQT.prev_q("2026 Q1") == "2025 Q4", "napic_tables: quarter arithmetic")
    if os.path.exists(os.path.join(NQT.DATA, "napic_quarterly.json")):
        with open(os.path.join(NQT.DATA, "napic_quarterly.json"), encoding="utf-8") as fh:
            nq = json.load(fh)
        ck(all(k in nq for k in ("unsold", "launch", "stock", "sales", "checks")), "napic_quarterly.json has every table")
        # The Market page finds an area's NAPIC table by its own name (Johor Bahru's
        # mukims take the district): a NAPIC rename would leave Supply blank there.
        try:
            with open(os.path.join(ROOT, "data", "napic_market.json"), encoding="utf-8") as fh:
                ma = json.load(fh)["areas"]
            miss = [st + "|" + a for st, al in ma.items() if st in nq["areas"] for a in al
                    if not a.startswith("Johor Bahru · ") and a not in nq["areas"][st]]
            ck(not miss and "Johor Bahru" in nq["areas"].get("Johor", []),
               "every Market area has a NAPIC quarterly table under the same name" + (f" (missing: {', '.join(miss)})" if miss else ""))
        except (OSError, ValueError, KeyError):
            pass
        ck(all(q in nq["hpi"]["quarters"] for q in nq["sales"]) if nq.get("hpi") else True,
           "napic_quarterly.json: the price index covers every quarter of sales")
BNM = mods.get("bnm")
if BNM:
    section("Bank Negara loan approvals (offline)")
    csv_text = ("date,institution,purpose,applied,approved\n"
                "2026-10-01,banking_system,residential_property,40000000000,14000000000\n"
                "2026-10-01,banking_system,non_residential_property,10000000000,6000000000\n"
                "2026-10-01,islamic_banks,residential_property,1,1\n"
                "2026-10-01,banking_system,personal_use,9,9\n"
                "2026-09-01,banking_system,residential_property,30000000000,\n"
                "2026-09-01,banking_system,non_residential_property,10000000000,5000000000\n")
    lb = BNM.build(csv_text)
    ck(lb["months"] == ["2026-10"] and lb["left_out"] == ["2026-09"],
       "bnm: a month with an amount missing is left out, never filled")
    ck(BNM.rates(lb, 0) == (35.0, 40.0), "bnm: homes = 14 of 40 (35.0%), all property = 20 of 50 (40.0%); other banks and purposes ignored")
    ck(BNM.build(csv_text) == lb, "bnm: the same file builds the same figures")
    # OPR and SBR (21 Dec 2026): every decision must be the one before plus its change.
    good = [["2025-05-08", 0.0, 3.0], ["2025-07-09", -0.25, 2.75], ["2025-09-04", 0.0, 2.75]]
    ck(BNM.opr_check(good) == [], "bnm opr: 3.00, cut 0.25 to 2.75, held -- adds up")
    ck(BNM.opr_check([good[0], ["2025-07-09", -0.25, 2.5]]) != [], "bnm opr: an OPR that is not the one before plus the change is caught")
    m, probs = BNM.opr_merge(good[:2], {2025}, good)
    ck(m == good and probs == [], "bnm opr: re-reading a year replaces it and adds the new decision")
    m, probs = BNM.opr_merge(good, {2025}, good[:2])
    ck(probs != [], "bnm opr: an answer that loses a saved decision is not saved")
    ck(BNM.opr_merge([["2024-11-06", 0.0, 3.0]] + good, {2025}, good)[1] == [],
       "bnm opr: years not re-read are kept as saved")
    saved = BNM.opr_load()
    if saved:
        ck(BNM.opr_check(saved) == [], f"data/bnm_opr.json: {len(saved)} decisions, in order, each the one before plus its change")
    rows, bad = BNM.mpc_dates()
    ck(not bad, "data/bnm_mpc_dates.csv: dates like 2027-01-21, in order, none twice" + (f" ({'; '.join(bad)})" if bad else ""))
DSM = mods.get("dosm")
if DSM:
    section("DOSM income on the Market page")
    raw = {"hh_income_state": [{"date": "2024-01-01", "state": "W.P. Kuala Lumpur", "income_mean": 13985, "income_median": 10802.0},
                               {"date": "2020-01-01", "state": "W.P. Kuala Lumpur", "income_mean": 11728, "income_median": 9093.0}],
           "hh_income_district": [{"date": "2022-01-01", "state": "W.P. Kuala Lumpur", "district": "W.P. Kuala Lumpur", "income_mean": 13325, "income_median": 10234},
                                  {"date": "2024-01-01", "state": "Selangor", "district": "Ulu Langat", "income_mean": 13822, "income_median": 11404}]}
    b = DSM.build(raw)
    ck("Selangor|Hulu Langat" in b["districts"], "dosm: DOSM's Ulu Langat is filed under NAPIC's Hulu Langat")
    kl = b["districts"].get("Kuala Lumpur|Kuala Lumpur", {})
    ck(kl.get("2024", {}).get("median") == 10802 and kl["2024"].get("state_level"), "dosm: KL's missing 2024 district row takes the state's, marked")
    ck("2020" not in kl, "dosm: 2020 (state only) never fills a district")
    ck(DSM.build(raw) == b, "dosm: the same figures build the same file")
    # B40 / M40 / T20 from percentiles: Malaysia 2022 as DOSM publishes it (B40 up to RM 5,251, mean RM 3,401).
    pr = {"hies_malaysia_percentile": [{"date": "2022-01-01", "variable": v, "percentile": p,
                                        "income": (5251.0 if p == 40 else 5300.0 if p == 41 else 11819.0 if p in (80, 81) else 1000.0 * p) if v != "mean" else (3401.0 if p <= 40 else 7971.0 if p <= 80 else 19054.0)}
                                       for v in ("minimum", "maximum", "mean", "median") for p in range(1, 101)]}
    gm = DSM.groups(pr).get("Malaysia", {}).get("2022", {})
    ck(gm.get("b40") == {"max": 5251, "mean": 3401} and gm.get("m40", {}).get("min") == 5300 and gm.get("t20") == {"min": 11819, "mean": 19054},
       "dosm: B40 / M40 / T20 bands and averages come out of the percentiles")
    ck(not DSM.groups({"hies_malaysia_percentile": [r for r in pr["hies_malaysia_percentile"] if (r["variable"], r["percentile"]) != ("mean", 100)]}),
       "dosm: a year missing a percentile gets no groups, never a guess")
    t = {("minimum", p): 100.0 * p for p in range(2, 101)}
    t.update({("maximum", p): 100.0 * p + 99 for p in range(1, 100)})
    ck(abs(DSM.share_below(t, 4050) - 39.5) < 0.01 and int(DSM.share_below(t, 4150)) == 40 and DSM.share_below(t, 99999) == 99,
       "dosm: share_below reads the percentile an income falls in (4,050 is half way through the 40th: 39.5% earn no more)")
    inc = DSM.load()
    if inc:
        ck(all(st in inc.get("groups", {}) for st in ("Kuala Lumpur", "Selangor", "Putrajaya", "Johor", "Malaysia")),
           "dosm_income.json has B40 / M40 / T20 for the four states and Malaysia")
        ck(all(sum(g.get("national", {"x": 100}).values()) == 100 for st, ys in inc.get("groups", {}).items() for g in ys.values()),
           "dosm_income.json: each state's B40 + M40 + T20 by the national lines adds to 100%")
        ck(all("above_state" in c and "above_malaysia" in c for ys in inc["districts"].values() for y, c in ys.items()
               if "median" in c and y in inc.get("groups", {}).get("Malaysia", {})),
           "dosm_income.json: every district median has its place in its state and in Malaysia")
        try:
            with open(os.path.join(ROOT, "data", "napic_market.json"), encoding="utf-8") as fh:
                nd = json.load(fh).get("districts", inc["districts"])
        except (OSError, ValueError):
            nd = inc["districts"]
        ck(set(inc["districts"]) == set(nd),
           "every DOSM district has NAPIC prices under the same name, and the other way round")
if BD:
    ck(BD.TEMPLATE.count("__MARKET_JS__") == 1, "the page has one place for market.js")
    for aid in ["sec-market", "mkbody", "mksub", "mkh2"]:
        ck(f'id="{aid}"' in BD.TEMPLATE, f"the page has #{aid}, which market.js looks up")
    with open(os.path.join(ROOT, "scripts", "market.js"), encoding="utf-8") as fh:
        mkjs = fh.read()
        ck("</script" not in mkjs.lower(), "market.js cannot close the page's script tag early")
    # Tabs, 21 Dec 2026: Prices | Supply | Buyers, in the address, with the
    # quarterly tables fetched beside market.json under their own stamp.
    ck("['prices', 'Prices'], ['supply', 'Supply'], ['buyers', 'Buyers']" in mkjs and "const HASHKEYS = ['tab'," in mkjs,
       "market.js has the three tabs, and the tab is in the address")
    with open(os.path.join(ROOT, "scripts", "build_dashboard.py"), encoding="utf-8") as fh:
        bd_src = fh.read()
    ck("market-tables.json" in mkjs and '"tv": market_tables()' in bd_src,
       "market.js fetches market-tables.json by the stamp build_dashboard.py writes")
    ck("bnm_opr.json" in bd_src and "bnm_mpc_dates.csv" in bd_src and "oprCard()" in mkjs and "'mkopr'" in mkjs,
       "the Buyers tab's OPR card gets the decisions and the coming meeting dates")
    # The site hides every .sel (a phone's tracker menu): a row marked "sel" vanished on 21 Dec 2026.
    ck(not re.search(r"""['"]sel['"]|class=\\?"sel\\?"|class="sel"|'sel """, mkjs),
       "market.js marks a picked row isel, never sel (which the site hides)")
    import shutil as _sh, subprocess as _sp
    if _sh.which("node"):
        ck(_sp.run(["node", "--check", os.path.join(ROOT, "scripts", "market.js")], capture_output=True).returncode == 0,
           "market.js parses")

# --------------------------------------------------------------------------
section("Map page")
# --------------------------------------------------------------------------
RL, MD = mods.get("rail"), mods.get("map_data")
if RL:
    ck(RL.nice("DATO' MENTERI - SA SENTRAL") == "Dato' Menteri - SA Sentral" and RL.nice("UITM SHAH ALAM") == "UiTM Shah Alam",
       "rail: Rapid KL's capitals become the names on the signs")
    ck(RL.station("Bdr Tasek Selatan") == "Bandar Tasik Selatan" and RL.station("Kg Raja Uda") == "Kampung Raja Uda",
       "rail: KTM's short forms are written out, so a shared station reads as one name")
    ck(RL.STOP_ROUTE.get("MRT") == "KGL", "rail: a stop filed under 'MRT' is on the Kajang Line (KGL)")
    toy = {"lines": [{"id": "a", "name": "Line A"}, {"id": "b", "name": "Line B"}],
           "stations": [{"name": "X", "ll": [3.0, 101.0], "lines": ["a"]},
                        {"name": "X", "ll": [3.001, 101.001], "lines": ["b"]},
                        {"name": "Far", "ll": [3.5, 101.5], "lines": ["a"]}]}
    n = RL.nearest([3.0, 101.01], toy)
    ck(n and n["name"] == "X" and n["lines"] == ["Line A", "Line B"] and n["km"] == 1.0,
       "rail: nearest() names every line at an interchange, in km")
    ck(RL.nearest([3.2, 101.2], toy) is None, "rail: nothing within 5 km is no station, never a far one")
    rj = RL.load()
    if rj:
        ids = {x["id"] for x in rj["lines"]}
        ck(len(rj["lines"]) >= 5 and len(rj["stations"]) >= 100, "rail.json has the lines and stations")
        ck(all(set(s_["lines"]) <= ids for s_ in rj["stations"]), "rail.json: every station's lines are drawn")
        ck(all(re.fullmatch(r"#[0-9A-F]{6}", x["colour"]) for x in rj["lines"]), "rail.json: every line has its colour")
if MD:
    sq = {"type": "Polygon", "coordinates": [[[101.0, 3.0], [101.1, 3.0], [101.1, 3.1], [101.0, 3.1], [101.0, 3.0]],
                                             [[101.04, 3.04], [101.06, 3.04], [101.06, 3.06], [101.04, 3.06], [101.04, 3.04]]]}
    ck(MD.contains(sq, [3.02, 101.02]) and not MD.contains(sq, [3.05, 101.05]) and not MD.contains(sq, [3.2, 101.05]),
       "map: a point is inside a shape, not inside its hole, not outside it")
    ck(abs(MD.km_to_edge(sq, [3.05, 101.11]) - 1.11) < 0.02, "map: km_to_edge measures to the nearest side, not corner")
    ck(MD.parse_pin("3.1325, 101.7240") == ([3.1325, 101.724], "") and MD.parse_pin("101.724, 3.1325")[0] == [3.1325, 101.724],
       "map: her pin reads as Google Maps copies it, and swapped numbers are put right")
    ck(MD.parse_pin("3.1325,101.724\nsite office")[1] == "site office" and MD.parse_pin("40.7, -74.0") is None
       and MD.parse_pin("near the LRT") is None, "map: a pin's note is kept; a point outside Malaysia is no pin")
    tp = {"1-1": {"lat": "3.08", "lng": "101.08"}, "2-1": {"lat": "", "lng": ""}, "3-1": {"lat": "101.08", "lng": "3.08"},
          "4-1": {"lat": "1.5", "lng": "103.7"}}
    st = {"Selangor": sq}
    ck(MD.place("1-1", "Selangor", tp, {"1-1": ([3.02, 101.02], "")}, st)[:2] == ([3.02, 101.02], "you"),
       "map: her pin wins over TEDUH's")
    ck(MD.place("1-1", "Selangor", tp, {}, st)[:2] == ([3.08, 101.08], "teduh"), "map: TEDUH's pin inside its state is drawn")
    ck(MD.place("3-1", "Selangor", tp, {}, st)[0] == [3.08, 101.08], "map: TEDUH's swapped lat and lng are put right")
    ck(MD.place("2-1", "Selangor", tp, {}, st)[2] == "TEDUH has no location"
       and "not read yet" in MD.place("9-1", "Selangor", tp, {}, st)[2], "map: no pin says why")
    ck(MD.place("4-1", "Selangor", tp, {}, st)[2] == "TEDUH's pin is outside Selangor", "map: a pin in the wrong state is not drawn")
    tp["5-1"] = {"lat": "3.05", "lng": "101.105"}
    ck(MD.place("5-1", "Selangor", tp, {}, st)[1] == "teduh", "map: a pin within 1 km of its state's border is drawn")
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "map_pins", "*"))):
        code = os.path.basename(path)
        if code.startswith("."):
            continue
        ck(MD.parse_pin(open(path, encoding="utf-8").read()) is not None, f"data/map_pins/{code}: reads as 'lat, lng' in Malaysia")
        ck(code in {c.strip() for r in csv.DictReader(open(os.path.join(ROOT, "projects.csv"), encoding="utf-8"))
                    for c in (r.get("code") or "").split(",")}, f"data/map_pins/{code}: is a tracked code")
    shp = MD.read_json(MD.AREAS)
    ck(bool(shp), "docs/map-areas.json is there (scripts/map_areas.py makes it)")
    if shp:
        keys = {f["properties"]["key"] for f in shp["geo"]["features"]}
        ck(keys == {a["key"] for a in shp["areas"]}, "map-areas.json: every area has a shape and every shape an area")
        try:
            with open(os.path.join(ROOT, "data", "napic_market.json"), encoding="utf-8") as fh:
                mka = json.load(fh).get("areas", {})
        except (OSError, ValueError):
            mka = {}
        miss = [st_ + "|" + a for st_, names in mka.items() for a in names if st_ + "|" + a not in keys]
        ck(not miss, "map-areas.json: every Market area has a shape" + (f" (missing {miss[:3]})" if miss else ""))
    ms = MD.read_json(MD.STATES) or {}
    used = {r.get("state", "").split("/")[0].strip() for r in csv.DictReader(open(os.path.join(ROOT, "data", "project_places.csv"), encoding="utf-8"))} - {""} \
        if os.path.exists(os.path.join(ROOT, "data", "project_places.csv")) else set()
    ck(not (used - set(ms)), "map_states.json has every state a project is in" + (f" (missing {sorted(used - set(ms))})" if used - set(ms) else ""))
if BD:
    ck(BD.TEMPLATE.count("__MAP_JS__") == 1, "the page has one place for map.js")
    for aid in ["sec-map", "mpmap", "mpwrap", "mppanel", "mplist", "mpalist", "mpcircle", "mpsv", "mptag", "mplayers"]:
        ck(f'id="{aid}"' in BD.TEMPLATE, f"the page has #{aid}, which map.js looks up")
    with open(os.path.join(ROOT, "scripts", "map.js"), encoding="utf-8") as fh:
        ck("</script" not in fh.read().lower(), "map.js cannot close the page's script tag early")
    for lib in ["leaflet-1.9.4.js", "leaflet-1.9.4.css", "leaflet-googlemutant-0.16.0.js", "maplibre-gl-5.24.1.js",
                "maplibre-gl-5.24.1.css", "leaflet-maplibre-gl-0.1.4.js"]:
        ck(os.path.exists(os.path.join(ROOT, "docs", "lib", lib)), f"docs/lib/{lib} is there for the Map page")
    with open(os.path.join(ROOT, "worker.js"), encoding="utf-8") as fh:
        wj = fh.read()
    ck('"/maps-key.js"' in wj and "GOOGLE_MAPS_KEY" in wj and wj.index('if (path === "/maps-key.js")') > wj.index("sessionIsValid(cookie, user, pass)"),
       "worker.js serves the Google Maps key to signed-in pages only")
    if _sh.which("node"):
        ck(_sp.run(["node", "--check", os.path.join(ROOT, "scripts", "map.js")], capture_output=True).returncode == 0,
           "map.js parses")
    with open(os.path.join(ROOT, "scripts", "map.js"), encoding="utf-8") as fh:
        mjs = fh.read()
    with open(os.path.join(ROOT, "scripts", "market.js"), encoding="utf-8") as fh:
        kjs = fh.read()
    ck("MAP.outlines()" in kjs and re.search(r"return \{[^}]*\boutlines\b[^}]*\};", mjs) is not None,
       "map.js hands the area outlines to the Market page's picker (MAP.outlines)")
    # 14 Dec 2026: the top search box searches Map and Market while they are open,
    # Klang Valley | Johor are shared, and a tap on the map finds the area under it.
    ret = re.search(r"return \{([^}]*)\};\s*\}\)\(\);\s*$", mjs)
    ck(ret is not None and all(re.search(r"\b" + k + r"\b", ret.group(1)) for k in ("search", "REGIONS", "regionOf")),
       "map.js hands search(), REGIONS and regionOf() to the page and the Market picker")
    ck(re.search(r"return \{[^\n]*\bsearch\b[^\n]*\};\s*\}\)\(\);\s*$", kjs) is not None and "MAP.REGIONS" in kjs and "MAP.regionOf" in kjs,
       "market.js offers search() and takes Klang Valley | Johor from the Map page")
    ck("pg.search(" in BD.TEMPLATE and "tracker === 'map' ? MAP : tracker === 'market' ? MK" in BD.TEMPLATE,
       "the top search box asks the Map / Market page while it is open")
    mc = re.search(r"map\.on\('click', e => \{(.*?)\n    \}\);", mjs, re.S)
    ck(mc is not None and "areaAt(" in mc.group(1),
       "a tap on the map finds the area under it (the pins' and rail's canvases sit above the outlines)")
    rg = re.search(r"const REGIONS = (\[.*?\]\]);", mjs, re.S)
    if rg and shp and _sh.which("node"):
        js = "const REGIONS = " + rg.group(1) + ";\nconst K = " + json.dumps(sorted(keys)) + ";\n" \
             "console.log(JSON.stringify(REGIONS.map(r => K.filter(r[3]).length)));"
        rc = _sp.run(["node", "-e", js], capture_output=True, text=True)
        n = json.loads(rc.stdout or "[]") if rc.returncode == 0 else []
        ck(len(n) == 2 and n[0] >= 5 and n[1] >= 3, f"Klang Valley and Johor each frame their areas on the map ({n})")
    mp = BD.market_places([{"name": "A", "teduh": "T", "area": "Selangor|Gombak", "state": "Selangor", "trackerLabels": ["Ukay"]},
                           {"name": "B", "teduh": "", "area": None, "state": "Johor", "trackerLabels": ["Johor"]},
                           {"name": "C", "teduh": "", "area": None, "state": "", "trackerLabels": ["X"]}])
    ck(mp == [["A", "T", "Selangor|Gombak", "Ukay"], ["B", "", "Johor|*", "Johor"]],
       "market_places(): a project's Market area from its pin, else its whole state, else left out")
    # 15 Dec 2026: the map fills the screen with its own bar, the panel hides
    # and shows, and a card stands in for it while hidden.
    ck(ret is not None and re.search(r"\bchrome\b", ret.group(1)) is not None and "MAP.chrome(mp)" in BD.TEMPLATE,
       "the page hands full screen to map.js on every render (MAP.chrome)")
    ids = ("mptop", "mptopq", "mphome", "mpexit", "mpcard", "mpphead", "mphide")
    ck(all(f'id="{i}"' in BD.TEMPLATE for i in ids) and all(f"'#{i}'" in mjs for i in ("mptopq", "mphome", "mpexit", "mpcard", "mphide")),
       "the full-screen bar, the card and Hide panel are in the page and wired in map.js")
    # map.js has its own render(): leaving the Map page must call the page's.
    ck(all("route(" not in ln or "window.render()" in ln for ln in mjs.splitlines()),
       "map.js leaves the Map page through the page's render (window.render), not its own")
    # 19 Dec 2026: NEW figures in the tracker table and phone cards are coloured
    # (rise green, fall red, more than BIG_NEW a bright pill) through newTd().
    T = BD.TEMPLATE
    ck("const BIG_NEW = 5;" in T and T.count("newTd(") >= 4 and "td.up{" in T and "td.dn{" in T and "td .nb{" in T
       and "sgn(p.todayNew)))" not in T and "sgn(delta[d])))" not in T,
       "NEW cells (table and phone cards) go through newTd(): green rise, red fall, pill above 5")

# --------------------------------------------------------------------------
section("phone, iPad and touch fixes (21 Dec 2026)")
# --------------------------------------------------------------------------
if BD:
    T = BD.TEMPLATE
    ck("addEventListener('scroll', () => { if (!headRaf)" in T and "fixHead();" in T
       and "navB - box.top" in T and "requestAnimationFrame(fixHead)" not in T,
       "the table headings follow the menu bar on scroll (fixHead), and render / resize re-measure (fixHead(true))")
    ck("@media (min-width:641px) and (max-width:1100px)" in T and "let compact = true, figs = false;" in T,
       "iPad widths: remarks under each row; compact columns are the start on every screen")
    ck('id="figs"' in T and "#table.figs .rem,#table.figs tr.noterow{display:none}" in T
       and "host.classList.toggle('figs', figs);" in T,
       "Full table view leaves the project name and the figures, on every tracker")
    ck('id="aboutbtn"' in T and "$('#aboutbtn')" in T and "#sec-table:not(.aboutopen) #tblnote" in T,
       "phones fold the table's intro and Seen lines behind About this table")
    ck("@media (pointer:coarse)" in T and "input,select,textarea{font-size:16px!important}" in T,
       "touch screens get bigger tap areas and 16px boxes (no Safari zoom)")
    ck("--blue-ink:#256BBF" in T and ".ext{color:var(--orange-ink)}" in T and "a.style.color = 'var(--blue)'" not in T,
       "small blue and orange text use the darker -ink shades")
    # The Check banner's name must be Accept's: a sentence shown as a name
    # ("Posted 17 Nov: 'Aderyn 1 & 2 ...") is what this replaced.
    ck("f.named === false" in T and 'fo["named"] = bool(PR.name_from_note(' in open(
        os.path.join(ROOT, "scripts", "build_dashboard.py"), encoding="utf-8").read(),
       "the pre-launch Check banner names a project only when Accept's name rule does")

# --------------------------------------------------------------------------
section("PDF totals, taps, Market boxes and the Map's key (24 Dec 2026)")
# --------------------------------------------------------------------------
BP = mods.get("build_pdf")
if BP:
    # 4 weeks shown, one before them, a glitch in the first: the heading adds the
    # NEW column up (-400 -76 -14 +508 = +18), never last less first (+418).
    _s = {"w0": 1095, "w1": 695, "w2": 619, "w3": 605, "w4": 1113}
    ck(BP.new_figures(_s, "w0", ["w1", "w2", "w3", "w4"]) == [-400, -76, -14, 508]
       and BP.new_figures({"w2": 5, "w4": 9}, "w0", ["w1", "w2", "w3", "w4"]) == [None, None, None, 4],
       "new_figures(): each column's NEW, nothing for a first reading or a gap")
    _b = open(os.path.join(ROOT, "scripts", "build_pdf.py"), encoding="utf-8").read()
    ck(_b.count("new_figures(s, prior, cols)") == 3 and "moved += sum(v or 0 for v in new_figures(s, prior, cols))" in _b,
       "a PDF heading's 'over these weeks' is the sum of the NEW figures printed under it")
if BD:
    T = BD.TEMPLATE
    _mk = open(os.path.join(ROOT, "scripts", "market.js"), encoding="utf-8").read()
    _mp = open(os.path.join(ROOT, "scripts", "map.js"), encoding="utf-8").read()
    ck("hit.addEventListener('pointerdown', show)" in T and T.count("onHit(hit, e =>") == 3
       and "addEventListener('pointerleave', hideTip)" not in T and "createElementNS(ns, 'title')" not in _mk,
       "tracker charts and Market's price per sq ft chart show their figures on a tap (onHit)")
    ck("#sec-market .mkkpis{display:grid;grid-template-columns:repeat(auto-fit" in T
       and not any("nowrap" in ln for ln in T.splitlines() if ".mkkpi .v" in ln or "#prcard .kpi .v" in ln),
       "a long figure in a Market or Prices box wraps instead of running under the next box")
    # 29 Dec 2026: Market has the section buttons a tracker page has. Each must
    # name something the page builds, or it would silently not be shown.
    _nav = re.findall(r"\['(mk\w+)', '[^']+'\]", _mk[_mk.index("const NAV = {"):_mk.index("function nav()")])
    _lost = sorted({i for i in _nav if not re.search(rf"\.id = '{i}'", _mk)})
    ck(len(_nav) == 22 and not _lost and _mk.count("nav();") >= 1 and "scrollIntoView" not in _mk,
       "every Market section button has a section to land on, clear of the bar" + (f" (missing {_lost})" if _lost else ""))
    ck("page\u2019s file" not in _mk.replace('was "This page\'s file"', "") and "'Sales with price details (NAPIC open data)'" in _mk,
       "Market calls NAPIC's open data 'Sales with price details', not 'This page's file' (her call)")
    ck(_mp.count("pinKey()") == 3 and "#sec-map .pk i{" in T,
       "the Map says what its pin colours mean with the panel hidden (tag and card)")
    ck(".sgrow[hidden]{display:none}" in T,
       "Suggest a project hides the fill-a-row menu when the tracker has no row without a code")

print()
if FAILS:
    print(f"{len(FAILS)} check(s) FAILED")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
