#!/usr/bin/env python3
"""Read the latest quarterly ABARES Australian Crop Report tables."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
SOURCE_URL = "https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report"
PUBLISHER = "Department of Agriculture, Fisheries and Forestry"
LICENCE = "CC BY 4.0 unless otherwise stated. Third-party material excluded."
MONTHS = {"March": 3, "June": 6, "September": 9, "December": 12}
HEADER = ["crop", "area '000 ha", "yield t/ha", "production kt", "area change %", "prod. change %"]
REGIONS = {"au": "Australia", "qld": "Queensland", "nsw": "New South Wales",
           "vic": "Victoria", "sa": "South Australia", "wa": "Western Australia"}
WINTER = {"Wheat", "Barley"}
SUMMER = {"Cotton lint", "Cottonseed", "Grain sorghum"}
REQUIRED = {
    ("Australia", "winter"): WINTER | {"Canola", "Lentils", "Chickpeas"},
    ("Australia", "summer"): {"Cotton lint", "Cottonseed", "Sorghum", "Rice"},
    ("Queensland", "winter"): WINTER | {"Chickpeas"},
    ("Queensland", "summer"): SUMMER,
    ("New South Wales", "winter"): WINTER | {"Canola", "Chickpeas"},
    ("New South Wales", "summer"): SUMMER | {"Rice"},
    ("Victoria", "winter"): WINTER | {"Canola", "Lentils"},
    ("South Australia", "winter"): WINTER | {"Canola", "Lentils"},
    ("Western Australia", "winter"): WINTER | {"Canola", "Lupins"},
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).replace("\u200d", "").split())


def latest(page, today):
    links = re.findall(r'<h2>Latest release</h2>\s*<p><a [^>]*href="([^"]+)"[^>]*>'
                       r'Australian Crop Report: (\w+) (\d{4})</a>', page)
    if len(links) != 1 or links[0][1] not in MONTHS:
        raise ValueError("Missing or unexpected latest quarterly report link")
    path, month, year = links[0]
    url = f"{SOURCE_URL}/{month.lower()}-{year}"
    if url != "https://www.agriculture.gov.au" + path:
        raise ValueError("Unexpected report path")
    issue = date(int(year), MONTHS[month], 1)
    if not 0 <= (today - issue).days <= 105:
        raise ValueError(f"Stale or future report month: {month} {year}")
    return url, f"{month} {year}"


def number(text, signed=False):
    text = text.replace("–", "-").replace("−", "-")
    sign = r"[+-]?" if signed else ""
    if len(text) > 20 or not re.fullmatch(sign + r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", text):
        raise ValueError(f"Unexpected crop value: {text!r}")
    return float(text.replace(",", ""))


def read_table(title, body, note):
    title = clean(title)
    national = re.fullmatch(r"Australian major (winter|summer) crop production, (\d{4}[–−-]\d{2})", title)
    state = re.fullmatch(r"(Winter|Summer) crop (?:forecasts|estimates), (.+), (\d{4}[–−-]\d{2})", title)
    if national:
        season, year = national.groups()
        region = "Australia"
    elif state:
        season, region, year = state.groups()
        season = season.lower()
    else:
        raise ValueError(f"Unrecognised table heading: {title}")
    key = region, season
    note = clean(note)
    if (key not in REQUIRED or not note.startswith("Note:") or "Yields are based on" not in note
            or not re.search(r"Percent changes are relative to \d{4}[–−-]\d{2}\. Source: ABARES$", note)):
        raise ValueError(f"Unexpected region, season or comparison note for {title}")
    try:
        table = ET.fromstring(body.replace("<br>", " ").replace("&nbsp;", " "))
    except ET.ParseError as exc:
        raise ValueError("Malformed crop table") from exc
    headings = [clean(c.text or "").lower().replace("‘", "'") for c in table.findall("thead/tr/th")]
    if headings != HEADER:
        raise ValueError(f"Changed crop columns or units for {title}")
    rows = []
    for tr in table.findall("tbody/tr"):
        if len(tr) != 6 or any(c.tag != "td" or len(c) for c in tr):
            raise ValueError(f"Malformed row for {title}")
        crop, area, yield_t, production, area_change, prod_change = [clean(c.text or "") for c in tr]
        rows.append(dict(region=region, season=season, crop_year=year, table=title, note=note,
                         crop=crop, area_thousand_ha=number(area), yield_t_per_ha=number(yield_t),
                         production_kt=number(production), area_change_pct=number(area_change, True),
                         production_change_pct=number(prod_change, True)))
    if {r["crop"] for r in rows} != REQUIRED[key] or len(rows) != len(REQUIRED[key]):
        raise ValueError(f"Missing, duplicate or changed crops for {title}")
    return key, rows


def parse(page, edition, today):
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    stamps = re.findall(r'Page last updated:[^<]*</span><span[^>]*><time datetime="([^"]+)"', page)
    if len(headings) != 1 or clean(headings[0]) != f"Australian Crop Report {edition}" or len(stamps) != 1:
        raise ValueError("Unexpected report title or missing update time")
    stamp = datetime.fromisoformat(stamps[0])
    month, year = edition.split()
    if not stamp.utcoffset() or not date(int(year), MONTHS[month], 1) <= stamp.date() <= today:
        raise ValueError("Invalid or future report update")
    if re.search(r'rel=["\x27]next|[?&]page=\d', page, re.I):
        raise ValueError("Unexpected paging in crop report")
    tables = {}
    for match in re.finditer(r'(<table\b.*?</table>)\s*<p class="(?:smalltext|footnote)">(.*?)</p>', page, re.S):
        body, note = match.groups()
        caption = re.search(r"<caption>(.*?)</caption>", body, re.S)
        title = caption or re.search(r"<strong>([^<>]+)</strong></p>\s*$", page[:match.start()])
        if not title:
            raise ValueError("Missing crop table heading")
        key, rows = read_table(title[1], body, note)
        if key in tables:
            raise ValueError(f"Duplicate crop table: {key}")
        tables[key] = rows
    # Earlier editions used captioned state tables without national tables.
    expected = set(REQUIRED)
    if page.count("<caption>") == len(tables) and not any(k[0] == "Australia" for k in tables):
        expected = {key for key in expected if key[0] != "Australia"}
    if set(tables) != expected or len(tables) != len(re.findall(r"<table\b", page)):
        raise ValueError("Missing or changed crop tables")
    return stamps[0], [row for rows in tables.values() for row in rows]


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.agriculture.gov.au"}, timeout=10, max_bytes=500_000)


def lookup(region=None, season=None, crop=None):
    if crop is not None and not crop.strip():
        raise InputError("Supply a non-empty crop label")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    url, edition = latest(fetch(SOURCE_URL), today)
    updated, rows = parse(fetch(url), edition, today)
    query = (crop or "").strip().casefold()
    results = [r for r in rows if (not region or r["region"] == REGIONS[region])
               and (not season or r["season"] == season) and query in r["crop"].casefold()]
    if not results:
        raise InputError("No matching published table row. Omit filters to list available crops.")
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=edition)
    meta.update(page_updated=updated, total_rows=len(rows), returned=len(results), paging_complete=True,
                coverage="Selected HTML crop tables only. Preserve forecast and estimate labels.")
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    print(f"{PUBLISHER} | Australian Crop Report {meta['latest_data']} | page updated {meta['page_updated']}")
    print(f"{meta['source_url']} | retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']}/{meta['total_rows']} rows. {meta['coverage']}")
    last = None
    for row in data["results"]:
        if last != row["table"]:
            last = row["table"]
            print(f"\n{last}\n{row['note']}")
        print(f"{row['crop']} | {row['area_thousand_ha']:g} thousand ha ({row['area_change_pct']:+g}%)"
              f" | {row['yield_t_per_ha']:g} t/ha | {row['production_kt']:g} kt ({row['production_change_pct']:+g}%)")
    print(LICENCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", choices=REGIONS, type=str.lower)
    parser.add_argument("--season", choices=["winter", "summer"])
    parser.add_argument("--crop", help="case-insensitive substring in the crop label")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.region, args.season, args.crop)
    except (nzfetch.FetchError, ValueError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"ABARES: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
