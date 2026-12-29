#!/usr/bin/env python3
"""Read Auckland and Northland CLM price tables."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.clmnz.co.nz"
BASE = "https://" + HOST
OWNER = "Community Leisure Management (CLM)"
LICENCE = "© CLM. No open licence identified."
CENTRES = {
    "whangarei": ("whangarei-aquatic-centre", "Whangarei Aquatic Centre"),
    "kauri-coast": ("kauri-coast-pool", "Kauri Coast Community Swimming Pool"),
    "parnell": ("parnell-baths", "Parnell Baths"),
    "point-erin": ("pt-erin-pool", "Point Erin Pool"),
    "cameron": ("cameron-pool-and-leisure-centre", "Cameron Pool and Leisure Centre"),
    "mount-albert": ("mount-albert-aquatic-centre", "Mount Albert Aquatic Centre"),
    "otahuhu": ("otahuhu-pool-recreation-centre", "Ōtāhuhu Pool & Leisure Centre"),
    "massey-park": ("massey-park-pool", "Massey Park Pool"),
    "franklin": ("franklin-pool-and-leisure", "Franklin Pool and Leisure"),
}
NOTICE = ("NZD. Effective date unknown. A dash is not a zero or free entry. "
          "Confirm current rates, conditions and availability with CLM.")
# Keep the entire published rate basis. A row can include two child counts in one cell.
DOLLARS = r"\$[0-9]+(?:\.[0-9]{2})?"
RATE = re.compile(rf"(?:{DOLLARS}(?: per (?:hour|session))?|Free(?: \(Main Pool Only\))?|[-–—]"
                  rf"|{DOLLARS} - 1 Child {DOLLARS} - 2 Children)", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def centre_code(value):
    name = plain(value).replace("&", "and")
    name = re.sub(r"^pt\.? ", "point ", name)
    name = re.sub(r"^mt\.? ", "mount ", name)
    for code, (slug, title) in CENTRES.items():
        if name in (plain(code), plain(slug), plain(title).replace("&", "and")):
            return code
    return name.replace(" ", "-")


def item_terms(value):
    term = plain(value)
    return {term, term.replace("community services card", "community service card"),
            term.replace("community service card", "community services card")}


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def unsafe(raw):
    return ("\ufffd" in html.unescape(raw)
            or re.search(r"<(?:s|strike|del)\b|line-through|(?:col|row)span\s*=|display\s*:\s*none"
                         r"""|visibility\s*:\s*(?:hidden|collapse)|\shidden\b|\saria-hidden\s*=\s*['"]?true""",
                         raw, re.I))


def cells(row):
    values = [clean(body) for _, body in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)]
    if (unsafe(row) or len(values) < 2 or len(values) != len(re.findall(r"<t[dh]\b", row))
            or clean(row) != " ".join(v for v in values if v)):
        raise ValueError("Malformed cells")
    return values


def headings(raw, centre, section):
    label, *columns = cells(raw)
    if label not in ("", "Service"):
        raise ValueError("Unexpected row label")
    if columns == ["", "CSC"] and centre == "kauri-coast" and section in ("Kauri Passes", "Monthly Passes"):
        return [None, "CSC"]
    if (len(set(columns)) != len(columns) or not all(columns)
            or not all(re.fullmatch(r"(?:Price|10-Pass Price|New Single Price|New 10-Pass Price|"
                                    r"\d+ (?:visits|Trip)|(?:Adult|Concessionary) Swim(?: Plus)?\*?)", c)
                       for c in columns)):
        raise ValueError("Unrecognised pricing column")
    return columns


def rates(table, section, centre):
    raw = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if not raw or len(raw) != table.count("<tr") or len(raw) != table.count("</tr>"):
        raise ValueError("Incomplete price rows")
    columns = headings(raw[0], centre, section)
    good, skipped = [], []
    for i, row in enumerate(raw[1:], 1):
        try:
            label, *prices = cells(row)
            if (not label or len(prices) != len(columns) or not all(RATE.fullmatch(p) for p in prices)
                    or RATE.fullmatch(label)):
                raise ValueError("Unverified row")
            good.append(dict(section=section, item=label,
                             rates=[dict(column=c, listed=p) for c, p in zip(columns, prices, strict=True)]))
        except ValueError:
            name = re.search(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
            skipped.append(f"{section} row {i}" + (": " + clean(name[1]) if name else ""))
    if not raw[1:]:
        raise ValueError("Empty price table")
    return good, skipped, len(raw) - 1


def parse(page, centre):
    page = visible_html(page, prices=True, retain_hidden=r'<(?:table|tr|td|p)\b')
    if "</html>" not in page or re.search(NEXT_REL + r"""|class="[^"]*pagination""", page, re.I):
        raise ValueError("Incomplete or paginated price page")
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    if clean(title) != "Prices | " + CENTRES[centre][1]:
        raise ValueError("Wrong centre")
    main, = re.findall(r'<main id="main" class="main">(.*?)</main>', page, re.S)
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", main, re.S))
    if not tables or len(tables) != main.count("<table") or len(tables) != main.count("</table>"):
        raise ValueError("Unverified table boundaries")
    previous, total = 0, 0
    rows, skipped, notes, sections = [], [], [], set()
    for i, table in enumerate(tables, 1):
        before = main[previous:table.start()]
        previous = table.end()
        candidates = re.findall(r'<span class="styled-heading">.*?</span>|<h[13]>[^<]+</h[13]>', before, re.S)
        section = clean(candidates[-1]) if candidates else ""
        try:
            if unsafe(table[0].partition(">")[0]):
                raise ValueError("Hidden or unreadable table")
            if (not section or unsafe(candidates[-1]) or section in sections
                    or "membership" in section.casefold() or section.endswith("!")):
                raise ValueError("Unknown table heading")
            sections.add(section)
            good, issues, count = rates(table[1], section, centre)
            rows.extend(good)
            skipped.extend(issues)
            total += count
        except ValueError:
            skipped.append(f"Table {i}" + (": " + section if section else ""))
            total += max(0, table[1].count("<tr") - 1)
    if not rows:
        raise ValueError("No verifiable prices")
    # Keep concession and group notes apart from membership-only discounts.
    front = re.split(r'<span class="styled-heading">[^<]*Membership', main, maxsplit=1, flags=re.I)[0]
    for match in re.finditer(r"<(h5|p)\b[^>]*>.*?</\1>", front, re.S):
        part = match[0]
        note = clean(part)
        if match[1] == "p" and not re.match(r"For groups |Please be aware that some services? fees ", note):
            continue
        if unsafe(part) or not note:
            skipped.append("Unreadable condition")
            continue
        link = re.search(r'href="(/[^"]+)"', part)
        if link:
            note += " " + BASE + link[1]
        if note not in notes:
            notes.append(note)
    needs_note = centre in {"mount-albert", "franklin", "cameron"} or any("*" in str(r) for r in rows)
    if needs_note and not any("Concessionary" in n for n in notes):
        skipped.append("Missing concession note")
    if centre == "otahuhu" and not any(n.startswith("For groups ") for n in notes):
        skipped.append("Missing group note")
    warnings = [NOTICE]
    if centre == "cameron":
        warnings.append("Casual Visits and Visit Passes can show different 10-visit prices. "
                        "Report both tables separately. Which rate applies is unknown.")
    if centre == "kauri-coast":
        warnings.append("A null column means CLM supplied no heading. Do not infer the category.")
    return rows, dict(centre=CENTRES[centre][1], currency="NZD", timezone="Pacific/Auckland",
                      effective_date=None, notes=notes, warnings=warnings, tables=len(tables),
                      total=total, skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                      paging_complete=True)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("centre", choices=CENTRES, type=centre_code)
    parser.add_argument("--item", help="Part of a row label, section or pricing column")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/facility-management/"
    try:
        opts = parser.parse_args(args)
        url = f"{BASE}/{CENTRES[opts.centre][0]}/prices/"
        terms = item_terms(opts.item)
        if opts.item is not None and "" in terms:
            raise Invalid("Supply a non-empty item")
        page = fetch_text(url, allowed_hosts={HOST}, timeout=16, max_bytes=1_000_000)
        rows, info = parse(page, opts.centre)
        matches = [r for r in rows if any(term in plain(label) for label in
                   [r["section"], r["item"], *(p["column"] or "" for p in r["rates"])] for term in terms)]
        meta = dict(provenance(url, OWNER, licence=LICENCE), **info, returned=len(matches))
        if not matches:
            return error_envelope(6 if meta["partial"] else 2, "No verified match in this price list", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError:
        code, message = 6, "Cannot verify CLM centre or rate tables"
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        if meta.get("partial"):
            print(f"Partial. Skipped {meta['skipped_count']}:", ", ".join(meta["skipped"]))
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("{centre} | {returned} of {total} rows on one page | {timezone}".format(**meta))
            for warning in meta["warnings"]:
                print(warning)
            for row in data["results"]:
                print(row["section"], "|", row["item"])
                for rate in row["rates"]:
                    print(" ", rate["column"] or "Unlabelled", "|", rate["listed"])
            for note in meta["notes"]:
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
