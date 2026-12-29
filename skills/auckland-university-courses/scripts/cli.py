#!/usr/bin/env python3
"""Read the University of Auckland catalogue's Scheduled table for a course and year."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from nztime import NZ

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "study.auckland.ac.nz"
URL = "https://" + HOST + "/ords/r/uoa/catalogue/course"
OWNER = "University of Auckland"
LICENCE = "University of Auckland copyright. Private study or research only."
NOTE = ("Published Scheduled table. NZ calendar dates. Outlines may change. "
        "Check the catalogue for delivery conditions. Class times and available places unknown.")
COLUMNS = [("YEAR", "Year"), ("SEMESTER", "Term"), ("CAMPUS", "Campus"), ("START_DATE", "Start Date")]
HIDDEN = re.compile(r"""<(?:del|s|strike)\b|\shidden\b|aria-hidden=['"]?true|line-through|display\s*:\s*none|visibility\s*:\s*hidden""", re.I)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    s = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())
    if not s or "\ufffd" in s or HIDDEN.search(value):
        raise ValueError("Unreadable catalogue field")
    return s


def identity(page, code, today):
    banner, = re.findall(r"<h1>[^<]+</h1>\s*<h5>[^<]+</h5>", page)
    heading, attributes = banner.split("</h1>")
    name = clean(heading)
    if not name.startswith(code + " - "):
        raise ValueError("Wrong course")
    points, level = clean(attributes).split(" POINTS - ", 1)
    if not re.fullmatch(r"0|[1-9][0-9]*", points) or not level:
        raise ValueError("Unrecognised course points or stage")
    footer, = re.findall(r'<div\b[^>]*class="u-pullRight t-Footer-apex"[^>]*>[^<]*</div>', page)
    info = re.fullmatch(re.escape(name) + r" - V([0-9.]+) - Effective From: (.+) \(Published: (\d{4}-\d{2}-\d{2})\)",
                        clean(footer))
    if not info or datetime.strptime(info[3], "%Y-%m-%d").date() > today:
        raise ValueError("Unverified course version or publication date")
    return dict(code=code, title=name[len(code)+3:], points=int(points), level=level,
                outline_version=info[1], effective_from=info[2], latest_data=info[3])


def offering(row, year):
    if HIDDEN.search(row) or re.search(r"\b(?:rowspan|colspan)\b", row):
        raise ValueError
    cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
    if len(cells) != len(COLUMNS) or row.count("<td") != len(cells) or row.count("</td>") != len(cells):
        raise ValueError
    fields = []
    for (attrs, value), (key, label) in zip(cells, COLUMNS):
        if (re.findall(r'\bheaders="([^"]+)"', attrs) != [key]
                or re.findall(r'\bdata-label="([^"]+)"', attrs) != [label]):
            raise ValueError
        fields.append(clean(value))
    listed, term, campus, start = fields
    date = datetime.strptime(start, "%d %B %Y").date()
    if listed != str(year) or date.year != year:
        raise ValueError
    return dict(year=year, term=term, campus=campus, start_date=date.isoformat())


def requirements(page):
    """Keep the catalogue's labelled conditions together, separate from free-form advice."""
    heading = r'<h2\b[^>]*>Course Prerequisites, Corequisites and\s+Restrictions</h2>'
    parts = re.split(heading, page)
    if len(parts) == 1:
        return None
    _, rest = parts
    section = rest.partition("<h2")[0]
    (opening, body), = re.findall(r'(<dl class="t-AVPList [^"]*"[^>]*>)(.*?)</dl>\s*'
                                  r'<table class="t-Report-pagination" role="presentation">\s*</table>', section, re.S)
    entries = re.findall(r'<dt class="t-AVPList-label">(.*?)</dt>\s*'
                         r'<dd class="t-AVPList-value">(.*?)</dd>', body, re.S)
    if HIDDEN.search(opening) or not entries or len(entries) != body.count("<dt") or len(entries) != body.count("<dd"):
        raise ValueError("Unverified course requirements")
    # APEX supplies encoded links in a component. Only read its text payload.
    result = []
    for label, value in entries:
        component = re.fullmatch(r'\s*<a-unsafe-html aria-hidden="true">([^<]+)</a-unsafe-html>\s*', value)
        if component:
            value = html.unescape(component[1])
        if HIDDEN.search(value) or re.search(r"<(?:template|script|style|noscript)\b", value, re.I):
            raise ValueError("Hidden course requirement")
        # A link can end inside a course code, immediately before its A/B suffix.
        value = re.sub(r"</?a(?=[\s>])[^>]*>", "", value, flags=re.I)
        result.append(dict(label=clean(label), text=clean(value)))
    return result


def parse(page, code, year, today, meta):
    page = visible_html(page, retain_hidden=r'<tr\b')
    if "</html>" not in page or re.search(NEXT_REL, page, re.I):
        raise ValueError("Incomplete or paged catalogue")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    missing = f"{code} not found for 99 {year}. Try changing Year, Term or Code."
    if missing in page:
        main, = re.findall(r'<main id="main"[^>]*>(.*?)</main>', page, re.S)
        if (re.findall(r'<div class="t-Alert-body">([^<]+)</div>', main) != [missing]
                or re.search(r"<table|unavailable|unable to load|maintenance|<h1>[^<]+</h1>", main, re.I)
                or HIDDEN.search(main.split(missing)[0])):
            raise ValueError("Unverified catalogue response")
        meta.update(code=code, year=year, total=0, returned=0, partial=False, skipped=[], skipped_count=0,
                    paging_complete=True, timezone="Pacific/Auckland",
                    note="No catalogue record listed. Course availability unknown.")
        return result_envelope([], meta)
    meta.update(identity(page, code, today))
    table, = re.findall(r'(<table\b[^>]*aria-label="Scheduled"[^>]*>.*?</table>\s*</div>\s*'
                        r'<div class="t-Report-links">\s*</div>\s*'
                        r'<table class="t-Report-pagination t-Report-pagination--bottom"[^>]*>\s*</table>)', page, re.S)
    head, body = table.split("<tbody>")
    body, tail = body.split("</tbody>")
    columns = [(key, clean(label)) for key, label in re.findall(r'<th\b[^>]*id="([^"]+)"[^>]*>(.*?)</th>', head)]
    raw = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if (HIDDEN.search(head) or columns != COLUMNS or not raw or len(raw) != body.count("<tr")
            or len(raw) != body.count("</tr>") or "<td" in tail or body.count("<td") != sum(x.count("<td") for x in raw)):
        raise ValueError("Changed schedule structure")
    parsed, skipped = [], []
    for pos, entry in enumerate(raw, 1):
        try:
            parsed.append((pos, offering(entry, year)))
        except ValueError:
            skipped.append(f"{code} schedule row {pos} unreadable or wrong year")
    keys = Counter(tuple(r.values()) for _, r in parsed)
    rows = []
    for pos, row in parsed:
        if keys[tuple(row.values())] > 1:
            skipped.append(f"{code} schedule row {pos} repeated")
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable schedule rows for the requested year")
    try:
        meta["requirements"] = requirements(page)
    except ValueError:
        meta["requirements"] = None
        skipped.append(f"{code} course requirements unverified")
    meta.update(total=len(raw), returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped), paging_complete=True, timezone="Pacific/Auckland", note=NOTE)
    return result_envelope(rows, meta)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", help="subject and number, e.g. COMPSCI101")
    parser.add_argument("--year", required=True, help="four-digit catalogue year")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        match = re.fullmatch(r"([A-Z]{2,12}) *([A-Z]?[0-9]{2,3}[A-Z]?)", plain(args.code).upper())
        if not match or not re.fullmatch("20[0-9]{2}", args.year):
            raise Invalid("Supply a course code such as LAW121G and --year YYYY")
        code = " ".join(match.groups())
        link = URL + "?" + urlencode(dict(p0_catalogue_term="99", p0_catalogue_year=args.year, p6_code=code))
        meta["source_url"] = link
        page = fetch_text(link, allowed_hosts=[HOST], timeout=20, max_bytes=1000000)
        return parse(page, code, int(args.year), datetime.now(NZ).date(), provenance(link, OWNER, licence=LICENCE))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify this course schedule ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        if "title" not in m:
            print(m["code"], m["year"], m["note"], LICENCE)
            return 0
        print(m["code"], m["title"], m["points"], "points", m["level"])
        print("Outline", m["outline_version"], "published", m["latest_data"], "effective from", m["effective_from"])
        print(m["note"], LICENCE)
        for item in m["requirements"] or []:
            print(item["label"], item["text"], sep=" | ")
        print(m["returned"], "of", m["total"], "scheduled rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["term"], r["campus"], r["start_date"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
