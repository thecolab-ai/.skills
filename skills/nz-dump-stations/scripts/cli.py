#!/usr/bin/env python3
"""Read campervan dump station lists from two New Zealand councils."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCES = {
    "coromandel": ("https://www.tcdc.govt.nz/Facilities-and-Recreation/Dump-Stations",
                   "Thames-Coromandel District Council", "Council copyright. Non-commercial personal viewing only."),
    "selwyn": ("https://www.selwyn.govt.nz/recreation-And-facilities/camping-and-caravaning/dump-stations",
               "Selwyn District Council", "Council copyright. Acknowledge source and copyright, use unaltered."),
}
COUNTS = {"Thames/Thames Coast": 5, "Coromandel Town": 3, "Colville": 2, "Kuaotunu": 1, "Whitianga": 4,
          "Mercury Bay South": 5, "Whenuakite": 1, "Tairua": 2, "Pāuanui": 2, "Opoutere": 1, "Whangamatā": 2}
WARNING = "Undated council listing. Current access, charges and water supply unconfirmed."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normal(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def coromandel(page):
    (intro, body, foot), = re.findall(
        r"<h4>Dump Stations[^<]*</h4>\s*<p>(.*?)</p>(.*?)<p>(\*Charges may apply.*?)</p>", page, re.S)
    if "Council locations are free" not in intro or "Charges may apply" not in intro:
        raise ValueError("Check council and campground charges")
    groups = re.findall(r"<h5>(.*?)</h5>\s*<ul>(.*?)</ul>", body, re.S)
    if (len(groups) != len(COUNTS) or len(groups) != body.count("<h5")
            or len(groups) != body.count("<ul") or "<p" in body):
        raise ValueError("Changed district groups or extra notices")
    rows = []
    for (heading, block), (expected, minimum) in zip(groups, COUNTS.items()):
        area = clean(heading)
        entries = [clean(item) for item in re.findall(r"<li>(.*?)</li>", block, re.S)]
        if (area != expected or len(entries) < minimum or len(entries) != block.count("<li")
                or not all(entries) or len(set(entries)) != len(entries)):
            raise ValueError("Changed locality or incomplete listings")
        rows.extend({"area": area, "listing": item} for item in entries)
    if len(rows) != body.count("<li"):
        raise ValueError("Unassigned locations")
    return rows, [clean(intro), clean(foot)]


def selwyn(page):
    (intro, body, notice), = re.findall(
        r"<p>(There are currently [^<]+Public Dump Stations in the Selwyn District\..*?)</p>"
        r"\s*<h3>Dump Station Locations</h3>(.*?)<p>(The dump station located at Rolleston BP.*?)</p>"
        r"\s*<table [^>]+>\s*</table>", page, re.S)
    if "seven free" not in intro or "closed" not in notice:
        raise ValueError("Check revised council count or separate closure")
    sections = re.findall(r"<h4>([^<]+)</h4>\s*<p>(.*?)</p>", body, re.S)
    if len(sections) != 9 or body.count("<h4") != 9 or body.count("<p") != 9:
        raise ValueError("Changed station count or extra notice")
    rows = []
    for area, panel in sections:
        match = re.fullmatch(r"<strong>Location:\s*</strong>([^<]+)<br />\s*([^<]+)<br />"
                             r"\s*<strong>Status:</strong>([^<]+)", panel)
        if not match or not all(clean(x) for x in (area, *match.groups())):
            raise ValueError("Missing address, directions or reported status")
        rows.append(dict(area=clean(area), listing=clean(panel)))
    if len({r["area"] for r in rows}) != len(rows):
        raise ValueError("Duplicate council location")
    return rows, [clean(intro).split(". ", 1)[0] + ".", "The list names nine sites. Which seven are free is unclear.",
                  clean(notice)]


def lookup(args, source):
    query = normal(args.query.strip()) if args.query is not None else ""
    if args.query is not None and not query:
        raise InputError("Supply a nonblank search term")
    url, owner, rights = source
    page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=12, max_bytes=500_000)
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page, re.I)
            or len(re.findall(r"<h1[^>]*>Dump Stations</h1>", page)) != 1):
        raise ValueError("Missing, changed or paged dump station list")
    rows, notes = (selwyn if args.district == "selwyn" else coromandel)(page)
    matches = [r for r in rows if query in normal(r["area"] + " " + r["listing"])]
    if not matches:
        raise InputError("No matching named listing. " + WARNING + " " + " ".join(notes))
    meta = provenance(url, owner, licence=rights)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True,
                notes=notes, warning=WARNING, currency="NZD", source_date=None)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("district", choices=SOURCES)
    parser.add_argument("--query", help="part of an area or listing")
    parser.add_argument("--json", action="store_true")
    url, owner, rights = SOURCES["coromandel"]
    try:
        args = parser.parse_args(argv)
        url, owner, rights = source = SOURCES[args.district]
        result = lookup(args, source)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Locations unknown: {exc}", provenance(url, owner, licence=rights),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(url, result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{owner} | {meta['returned']} of {meta['total']} named listings | NZD | {WARNING}")
        for note in meta["notes"]:
            print(note)
        for row in result["results"]:
            print(row["area"], "|", row["listing"])
        print(f"{url} | Retrieved {meta['retrieved_at']} | {rights}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
