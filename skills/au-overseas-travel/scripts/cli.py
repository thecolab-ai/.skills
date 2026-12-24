#!/usr/bin/env python3
"""Read the ABS short-term overseas travel top tens."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.abs.gov.au/statistics/industry/tourism-and-transport/"
       "overseas-arrivals-and-departures-australia/latest-release")
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
AREAS = {"AU": ("2.2", "Australia"), "NSW": ("2.5", "NSW"), "VIC": ("2.6", "Vic"), "QLD": ("2.7", "Qld"),
         "SA": ("2.8", "SA"), "WA": ("2.9", "WA"), "TAS": ("2.10", "Tas"), "NT": ("2.11", "NT"),
         "ACT": ("2.12", "ACT")}
NOTICE = ("Trips under one year, not unique people. ABS rounds most data to the nearest ten. "
          "Top ten in the reference month only. Unlisted countries unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse_page(page, flow, state, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    next_release = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    month = datetime.strptime(period, "%B %Y").date()
    if (month.strftime("%Y-%m") >= released.strftime("%Y-%m") or released > today or next_release <= released
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Unexpected release dates or paging")
    if (released - month).days > 95 or (next_release - released).days > 60:
        raise ValueError("Unexpected monthly schedule")
    visitors = flow == "visitors"
    if visitors:
        number, area = AREAS[state]
        caption = f"{number} Short-term visitor arrivals, {area} - top 10 source countries(a)"
        basis, kind = "Country of Residence", "source"
    else:
        caption = "3.2 Short-term resident returns, Australia - top 10 destination countries(a)"
        basis, kind = "Country of Stay", "destination"
    fragment, = re.findall(r"<table\b[^>]*>\s*<caption>" + re.escape(caption) + r"</caption>.*?</table>", page, re.S)
    notes = page.split(fragment)[1].split("<table", 1)[0]
    footnotes, = re.findall(r'<ol type="a">(.*?)</ol>', notes, re.S)
    if "<!" in fragment or "<!" in footnotes:
        raise ValueError("Unexpected markup")
    labels = ["".join(li.itertext()).strip() for li in ET.fromstring("<ol>" + footnotes + "</ol>")]
    if labels != [f"Top 10 {kind} countries for {period}.", "Excludes SARs and Taiwan."]:
        raise ValueError("Changed ranking or country definition")
    root = ET.fromstring(fragment)
    if ([e.tag for e in root] != ["caption", "thead", "tbody"] or len(root[1]) != 1
            or len(root[2]) != 10 or any(c.tag != "th" for c in root[1][0])):
        raise ValueError("Incomplete top ten table")
    years = (2019, month.year - 2, month.year - 1, month.year)
    headings = [basis, *[f"{month:%b} {year}" for year in years]]
    if [cell.text for cell in root[1][0]] != headings:
        raise ValueError("Different country basis or comparison months")
    periods = [f"{year}-{month:%m}" for year in years]
    rows = []
    seen = set()
    for tr in root[2]:
        if (tr.tag != "tr" or [c.tag for c in tr] != ["th", "td", "td", "td", "td"]
                or any(len(c) or not c.text for c in tr)):
            raise ValueError("Invalid country or trip cells")
        country, *counts = [c.text.strip() for c in tr]
        footnote = None
        if country == "China(b)":
            country, footnote = "China", labels[1]
        elif country == "China" or not re.fullmatch(r"[A-Za-z][A-Za-z ,.'-]*", country):
            raise ValueError("Unexpected country name or footnote")
        if country.casefold() in seen or not all(re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*", v) for v in counts):
            raise ValueError("Repeated country or unknown trip count")
        seen.add(country.casefold())
        trips = {p: int(v.replace(",", "")) for p, v in zip(periods, counts, strict=True)}
        if rows and rows[-1]["trips"][periods[-1]] < trips[periods[-1]]:
            raise ValueError("Unsorted top ten")
        rows.append(dict(country=country, trips=trips, footnote=footnote))
    notes = dict(latest_data=periods[-1], released=released.isoformat(), next_release=next_release.isoformat(),
                 release_due=today >= next_release, table=caption, country_basis=basis,
                 state_of_stay=state if visitors else None, scope=NOTICE)
    return rows, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("flow", choices=["visitors", "returns"])
    parser.add_argument("--state", choices=AREAS, type=str.upper, help="visitor state of stay or AU")
    parser.add_argument("--country", help="exact country label, case insensitive")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.flow == "returns" and args.state:
            raise InputError("Resident return destinations are national only. Omit --state.")
        if args.country is not None and not args.country.strip():
            raise InputError("Supply the country name as printed")
        page = nzfetch.fetch_text(URL, timeout=10, max_bytes=2_000_000, allowed_hosts={"www.abs.gov.au"})
        rows, notes = parse_page(page, args.flow, args.state or "AU", datetime.now(ZoneInfo("Australia/Sydney")).date())
        selected = [r for r in rows if not args.country or args.country.strip().casefold() == r["country"].casefold()]
        if not selected:
            raise InputError("No matching country in this top ten. Trips unknown. Omit --country for labels.")
        return result_envelope(selected, dict(provenance(URL, OWNER, licence=TERMS), **notes,
                                              returned=len(selected), total=len(rows), complete_page=True))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ABS travel data: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("ABS | {table} | {latest_data} | released {released} | next {next_release}".format(**info))
        if info["release_due"]:
            print("Next release due. Current figures unknown.")
        print("{country_basis} | {returned} of {total} | {scope}".format(**info))
        for row in result["results"]:
            print(row["country"], " | ".join(f"{p} {n:,}" for p, n in row["trips"].items()), row["footnote"] or "")
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
