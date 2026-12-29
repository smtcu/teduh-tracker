#!/usr/bin/env python3
"""Whose company is it, and is it the project on her row? Every detail first.

Her rule, 29 Dec 2026: "update the rule of matching for launch watch for
developer and project codes, I want it to check every detail before deciding if
it's a match". Until then one detail decided: a family name in the company's
name, else its email domain; and for a row with no code, one shared word in the
project's name. Of the 36 such finds she had answered, 18 were wrong.

COMPANY (Matcher.check). Everything TEDUH prints about a developer is compared
with every developer tracker, and each detail says yes (theirs), other (another
tracker's), no (given, nobody's) or blank (TEDUH gives none):

  parent       the parent company on the project list, by name or number. TEDUH
               has it for about 4 in 10, and only once there is a project
  name         a family name from data/developer_families.csv, old name too
  email        the tracker's own domain, or the very same webmail address
  phone        either number
  office       the business address
  registered   the registered address
  website      the tracker's own domain

Points: parent 3, the developer's own email domain 3, same webmail address /
phone / office 2, name / registered / website 1; less 2 for a parent that is
nobody's here, and 1 for such an email domain that other companies use too. A
company is a tracker's with NEED (2) points or more, and more than any other
tracker has (level: the one whose name it carries). So a name alone is never
enough: LAGENDA ETIKA has Lagenda's name, but its parent is ACME Holdings and
its email, phone and office are its own.

An email, phone, office or parent counts only when at least a quarter of the
companies sharing it are that tracker's (a business park, a company secretary
or a joint-venture partner says nothing).

PROJECT (row_match). For a row with no code, the project's own details too:

  project name  how much of her name is in TEDUH's, rare words counting most:
                "Bestari" is in 200 names, "Brightwood" in one
  number        "M Legasi 2" is not M LEGASI 1
  place         where she says the row is, in TEDUH's name or district
  units         TEDUH's count against her total, within 2%

It is offered for the row when the company is that developer's and one of these
fits, or when the company is nobody's here but the name fits well (its rare
word, most of it). A project of that developer's that fits no row is a new
project of theirs (new-spv). On an area sheet, whose rows are anybody's, the
company is compared with the developer typed on her row.

scripts/selftest.py runs both on her past answers.
"""
import math
import re
from collections import Counter, defaultdict

POINTS = {"parent": 3, "domain": 3, "email": 2, "phone": 2, "office": 2,
          "name": 1, "registered": 1, "website": 1}
WORDS = {"parent": "parent company", "name": "company name", "email": "email", "phone": "phone",
         "office": "office", "registered": "registered address", "website": "website"}
NEED = 2
SAME_OFFICE = 0.8          # how alike two addresses must be (1 = word for word)
NAME_FITS = 0.6            # how much of her row's name must be in TEDUH's
RARE = 12                  # a word in at most this many registered names is rare
SMALL = {"jalan", "jln", "no", "lot", "unit", "level", "tingkat", "aras", "floor",
         "suite", "block", "blok", "off", "taman", "bandar", "kuala", "lumpur",
         "selangor", "darul", "ehsan", "wp", "johor", "bahru", "pulau", "pinang",
         "perak", "melaka", "kedah", "petaling", "malaysia", "the", "of", "and",
         "seksyen", "section", "office", "pusat", "perdagangan", "perniagaan"}


def digits(tel):
    """'60342709968' and '0342709968' -> '342709968'; '' when too short."""
    d = re.sub(r"\D", "", tel or "")
    return re.sub(r"^6?0+", "", d) if len(d) >= 8 else ""


def words(address):
    """An address as a set of telling words. TEDUH types the same office in
    several ways: 'Pm2/1' and 'Pm 2/1', 'Level 1-4' and 'Level 1 - 4'."""
    s = re.sub(r"[^a-z0-9/-]+", " ", (address or "").lower())
    s = re.sub(r"\s*-\s*", "-", s)
    s = " ".join(w for w in s.split() if w not in SMALL)
    s = re.sub(r"\b([a-z]{1,3}) (?=\d)", r"\1", s)
    return {w.strip("-/") for w in s.split()} - {""}


def site(url):
    """'https://www.oibgroup.com/' -> 'oibgroup.com'; '' for a dash or NIL."""
    m = re.match(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", (url or "").strip().lower())
    return m.group(1) if m else ""


def company_ids(name, number):
    """Keys for a parent company. TEDUH types its number three ways
    ('1090546-D', '201401014460 (1090546-D)', '201666D')."""
    ids = {re.sub(r"^0+", "", a) + b for a, b in re.findall(r"(\d{3,7})\s*[-\u00ad]?\s*([A-Z])\b", (number or "").upper())}
    ids |= set(re.findall(r"\b\d{12}\b", number or ""))
    plain = re.sub(r"\b(SDN|BHD|BERHAD|SENDIRIAN|M)\b", " ", (name or "").upper())
    plain = re.sub(r"[^A-Z0-9]+", "", plain)
    return ids | ({plain} if len(plain) >= 5 else set())


class Matcher:
    """Says whose company it is, detail by detail."""

    def __init__(self, projects, devs, families, domains, not_theirs=()):
        """devs: {code: row in data/teduh_companies.csv's names, any may be
        missing}; domains: {email domain: tracker}; not_theirs: company codes
        she has dismissed."""
        from watch_developers import AREA_TRACKERS, WEBMAIL, email_domain, split_code
        self.domain_of, self.domains, self.webmail = email_domain, domains, WEBMAIL
        self.fam = sorted(((t, " " + " ".join(re.findall(r"[A-Z0-9]+", p)) + " ")
                           for t, p in families), key=lambda x: -len(x[1]))
        self.label = {}
        tracked = defaultdict(set)
        for p in projects:
            t = (p.get("tracker") or "").strip()
            if not t or t in AREA_TRACKERS:
                continue
            self.label.setdefault(t, (p.get("tracker_label") or "").strip() or t)
            for c in (p.get("code") or "").split(","):
                sp = split_code(c)
                if sp:
                    tracked[sp[0]].add(t)
        self.devs, self.whose = {}, {}
        self.by = defaultdict(set)
        self.on_domain = Counter(email_domain(d.get("emel")) for d in devs.values())
        seen = Counter()
        for k, d in devs.items():
            d = dict(d, w=words(d.get("alamat_perniagaan")), r=words(d.get("alamat_daftar")))
            self.devs[k] = d
            seen.update(d["w"] | d["r"])
            for key in self.keys(d):
                self.by[key].add(k)
            t = (next(iter(tracked[k])) if len(tracked.get(k, ())) == 1 else
                 "" if k in not_theirs or k in tracked else
                 self.own_domain(email_domain(d.get("emel"))))
            if t in self.label:
                self.whose[k] = t
        n = max(1, len(self.devs))
        self.rare = lambda w: math.log(n / (1 + seen[w])) if seen[w] < n else 0.0

    def keys(self, d):
        """What a company can share word for word with another."""
        out = {("tel", x) for x in (digits(d.get("telefon")), digits(d.get("telefon2"))) if x}
        mail = (d.get("emel") or "").strip().lower()
        if "@" in mail:
            out.add(("mail", mail))
        dom = self.domain_of(mail)
        # A joint venture registers its partner's email and its partner's
        # parent: SUNWAY MAJESTIC's say Sunway, not Majestic Gen.
        if not dom or self.own_domain(dom):
            out |= {("parent", i) for i in company_ids(d.get("induk"), d.get("induk_no"))}
        return out

    def own_domain(self, dom):
        """The tracker whose domain it is: learned from its companies, or its
        family name itself (binastra.com.my, chinhingroup.com)."""
        t = self.domains.get(dom, "")
        if t:
            return t if t in self.label else ""
        stem = re.sub(r"(group|properties|property|land|development|holdings)$", "",
                      re.sub(r"[^a-z0-9]", "", dom.split(".")[0]))
        return next((t for t, p in self.fam if t in self.label and len(stem) >= 5
                     and stem == p.replace(" ", "").lower()), "")

    def by_name(self, *names):
        """(tracker, family name) -- the longest family name wins."""
        for name in names:
            hay = " " + " ".join(re.findall(r"[A-Z0-9]+", (name or "").upper())) + " "
            # ECOWORLD SDN BHD and CPILAND SDN BHD run their two words together.
            hit = next(((t, p.strip()) for t, p in self.fam if t in self.label and (
                p in hay or len(p) >= 9 and " %s " % p.replace(" ", "") in hay)), None)
            if hit:
                return hit
        return "", ""

    def alike(self, a, b):
        both = sum(self.rare(w) for w in a & b)
        return both / (sum(self.rare(w) for w in a | b) or 1) if both else 0.0

    def owner(self, codes, me):
        """(tracker, how many of its companies) among those sharing something."""
        codes = [c for c in codes if c != me]
        top = Counter(self.whose[c] for c in codes if c in self.whose).most_common(1)
        return top[0] if top and 4 * top[0][1] >= len(codes) else ("", 0)

    def place(self, w, me, field):
        if len(w) < 3:
            return "", 0
        if not any(k != me and self.alike(w, self.devs[k][field]) >= SAME_OFFICE for k in self.whose):
            return "", 0
        return self.owner([k for k, d in self.devs.items()
                           if self.alike(w, d[field]) >= SAME_OFFICE], me)

    def check(self, dev):
        """[{what, says, tracker, text}] -- every detail, in WORDS' order."""
        me, out = dev.get("kod_pemaju"), []

        def add(what, given, tracker="", text="", n=0, points=None, against=0):
            out.append({"what": what, "says": "yes" if tracker else "no" if given else "blank",
                        "tracker": tracker, "text": text, "n": n, "against": 0 if tracker else against,
                        "points": POINTS[points or what] if tracker else 0})

        parent = (dev.get("induk") or "").strip()
        if company_ids(parent, "") & company_ids(dev.get("nama_pemaju"), ""):
            parent = ""                 # TEDUH lists some companies as their own parent
        t, n = "", 0
        if parent:
            t = self.by_name(parent)[0]
            for i in sorted(company_ids(parent, dev.get("induk_no"))):
                if not t:
                    t, n = self.owner(self.by.get(("parent", i), ()), me)
        add("parent", parent, t, parent, against=2 if parent else 0)
        t, fam = self.by_name(dev.get("nama_pemaju"), dev.get("nama_lama"))
        add("name", dev.get("nama_pemaju"), t, "\u201c%s\u201d" % fam if t else "")
        mail = (dev.get("emel") or "").strip().lower()
        dom = self.domain_of(mail)
        t = self.own_domain(dom)
        if t:
            add("email", mail, t, "@" + dom, points="domain")
        else:
            # The very same address counts for webmail only: on a company
            # domain that is not the tracker's own it is a partner's (Sunway's).
            t, n = self.owner(self.by.get(("mail", mail), ()), me) if "@" in mail and not dom else ("", 0)
            add("email", "@" in mail, t, "@" + dom if dom else mail, n,
                against=int(bool(dom) and self.on_domain[dom] > 1))
        tels = [x for x in (digits(dev.get("telefon")), digits(dev.get("telefon2"))) if x]
        t, n = next((o for o in (self.owner(self.by.get(("tel", x), ()), me) for x in tels) if o[0]), ("", 0))
        add("phone", tels, t, "", n)
        for what, field, col in (("office", "w", "alamat_perniagaan"), ("registered", "r", "alamat_daftar")):
            w = words(dev.get(col))
            t, n = self.place(w, me, field)
            add(what, w, t, "", n)
        web = site(dev.get("web"))
        add("website", web, self.own_domain(web), web)
        return out

    def decide(self, details):
        """(tracker, its points) after weighing every detail; ('', best) if none."""
        pts = Counter()
        for d in details:
            if d["tracker"]:
                pts[d["tracker"]] += d["points"]
        # A parent, or a group's email, that is somebody else's speaks against
        # every tracker: MLK TEGUH shares MB World's phone and secretary, but
        # its parent is Shiya Development and its email @marcusgroup.com.my.
        against = sum(d["against"] for d in details)
        pts = {t: n - against for t, n in pts.items()}
        best = max(pts.values(), default=0)
        top = [t for t in pts if pts[t] == best]
        if len(top) > 1:                # level: the one whose name it carries
            top = [d["tracker"] for d in details if d["what"] == "name" and d["tracker"] in top]
        return (top[0], best) if top and best >= NEED else ("", best)

    def match(self, dev):
        """(tracker, points, details) for one company."""
        details = self.check(dev)
        t, n = self.decide(details)
        return t, n, details

    def told(self, details, tracker):
        """The details in words, for the notice and the record."""
        first = [True]

        def plain(d):
            bits = [d["text"]] if d["text"] else []
            if d["n"] and d["tracker"]:
                bits.append("same as %d%s" % (d["n"], " of its companies" if first[0] else ""))
                first[0] = False
            return WORDS[d["what"]] + (" (%s)" % ", ".join(bits) if bits else "")

        parts = [("Matches", [d for d in details if tracker and d["tracker"] == tracker], plain),
                 ("Another developer\u2019s", [d for d in details if d["tracker"] not in ("", tracker)],
                  lambda d: "%s (%s)" % (WORDS[d["what"]], self.label[d["tracker"]])),
                 ("Doesn\u2019t match", [d for d in details if d["says"] == "no"], plain),
                 ("Not on TEDUH", [d for d in details if d["says"] == "blank"],
                  lambda d: WORDS[d["what"]])]
        return " ".join("%s: %s." % (head, ", ".join(map(say, ds))) for head, ds, say in parts if ds)


class NameWords:
    """How rare a word is among TEDUH's registered project names."""

    def __init__(self, names, words_of):
        self.of, self.seen = words_of, Counter()
        for n in set(names):
            self.seen.update(set(words_of(n)))
        self.n = max(1, len(set(names)))

    def weight(self, w):
        return math.log((self.n + 1) / (1 + self.seen[w]))

    def fit(self, tokens, registered):
        """(share of her name's weight found in TEDUH's, the words, has a rare one).
        Letters only, so HAN-YA is hanya; a word may be the start of one."""
        theirs = self.of(registered)
        hit = [t for t in tokens if any(w.startswith(t) for w in theirs)]
        total = sum(self.weight(t) for t in tokens)
        return (sum(self.weight(t) for t in hit) / total if total else 0.0, hit,
                any(self.seen[t] <= RARE for t in hit))


ROMAN = {"ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}


def numbers(name):
    """The numbers in a project's name: 'M Tiara II' -> {2}."""
    ws = re.findall(r"[a-z]+|\d+", (name or "").lower())
    return {int(w) for w in ws if w.isdigit() and len(w) < 3} | {ROMAN[w] for w in ws if w in ROMAN}


def row_match(row, hit, matcher, names, tokens, places, area=False):
    """(verdict, text, open) -- is this registered project her row with no code?

    verdict  "row"      offer it for the row
             "company"  the developer's, but not this row: a new project of theirs
             ""         neither
    open     the unit count, not known yet, could still make it "row"

    row: projects.csv's. hit: {nama, units (None: not asked yet), where, company:
    a Matcher dev}. tokens: the telling words of her name. places: where she
    says the row is.
    """
    share, words_hit, rare = names.fit(tokens, hit["nama"])
    owner, _pts, details = matcher.match(hit["company"])
    mine = (row.get("tracker") or "").strip()
    typed = row.get("developer") or ""
    out = ["Project name: %s." % ("all of it" if share > 0.99 else
                                  "only " + ", ".join("\u201c%s\u201d" % w for w in words_hit) if words_hit
                                  else "nothing in common")]
    ours, has = numbers(row.get("project")), numbers(hit["nama"])
    clash = bool(ours and has and not ours & has)
    if clash:
        out.append("Number: TEDUH %s, yours %s." % tuple(
            "/".join(map(str, sorted(x))) for x in (has, ours)))
    text = (hit["nama"] + " " + (hit.get("where") or "")).lower()
    here = [p for p in places if p.lower() in text]
    if places:
        out.append("Place: %s." % (", ".join(here) if here else "not in TEDUH\u2019s name or district"))
    want = int(re.sub(r"\D", "", str(row.get("total_units") or "")) or 0)
    units = int(hit.get("units") or 0)
    same_units = bool(want and units and abs(want - units) <= 0.02 * want)
    if want and units:
        out.append("Units: TEDUH %s, yours %s." % (format(units, ","), format(want, ",")))
    if area:
        fam = matcher.by_name(typed)[0]
        ids = {i for part in [re.sub(r"(?i)\bS/B\b", "", typed), *re.split(r"[()/]", typed)]
               for i in company_ids(part, "")}
        theirs = bool(ids & (company_ids(hit["company"].get("nama_pemaju"), "")
                             | company_ids(hit["company"].get("induk"), "")) or fam and fam == owner)
        elsewhere = bool(fam and owner and fam != owner)
        out.append("Company: %s, %s." % (hit["company"].get("nama_pemaju") or "not given",
                                         "the developer on your row" if theirs else
                                         "your row says " + typed if typed else "your row names no developer"))
    else:
        theirs, elsewhere = owner == mine, bool(owner) and owner != mine
        out.append("Company \u2014 " + matcher.told(details, mine))
    fits = share >= NAME_FITS
    ok = bool(words_hit) and not clash and not elsewhere and (
        (fits or rare or same_units or bool(here)) if theirs else
        fits and (rare or same_units or area and bool(here)))
    open_ = bool(words_hit) and not (ok or clash or elsewhere) and hit.get("units") is None and (theirs or fits)
    return "row" if ok else "company" if theirs and not area else "", " ".join(out), open_
