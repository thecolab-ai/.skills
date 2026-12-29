#!/usr/bin/env python3
"""Read Hawke's Bay Regional Council daily air quality monitoring tables."""
import html
import unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://data.napier.govt.nz/regional/hbrc/enviro_data/airquality/table.php"
OWNER = "Hawke's Bay Regional Council"
TERMS = "© Hawke's Bay Regional Council. Personal, informational and non-commercial use with attribution."
SITES = {"Awatoto AQ": "Awatoto", "Marewa Park": "Napier", "St Johns": "Hastings"}
POLLUTANTS = {"Daily PM10": "PM10", "Daily PM2.5": "PM2.5"}


class Invalid(ValueError):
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


def text(cell):
    return " ".join("".join(cell.itertext()).split())


def observation(reading, stamp, today):
    result = dict(ug_m3=None, sample_date=None, age_days=None, freshness="unknown")
    try:
        date = datetime.strptime(stamp, "%d-%m-%Y").date()
    except ValueError:
        return result
    age = (today - date).days
    result.update(sample_date=date.isoformat(), age_days=age)
    if age < 0:
        result["freshness"] = "future"
        return result
    match = re.fullmatch(r"(\d{1,5}(?:\.\d+)?)\s*[µμ]g/m³", reading)
    if match:
        result.update(ug_m3=float(match[1]), freshness="stale" if age > 1 else "recent")
    return result


def parse(page, today):
    # The council serves a piece of a page that never has an </html>. Check its own ending instead.
    if empty_page.next_page(page):
        raise ValueError("Unread next page")
    if not re.search(r"</tr>\s*</table>\s*(?:<br\s*/?>\s*)*</div>\s*$", page):
        raise ValueError("The monitoring tables are cut off")
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    if len(tables) != 3 or len(re.findall(r"<table\b", page)) != len(tables):
        raise ValueError("Incomplete or unexpected monitoring tables")
    seen, stations = set(), {}
    for raw in tables:
        # The third table is meteorological, not particulate measurements.
        if "<th" in raw and ">Measurements</th>" in raw and ">Last Updated</th>" in raw:
            continue
        xml = raw.replace("&micro;", "µ").replace("&sup3;", "³").replace("&nbsp;", " ")
        table = ET.fromstring(xml)
        if len(table) < 2 or any(row.tag != "tr" for row in table):
            raise ValueError("Missing daily monitoring rows")
        header = [text(c) for c in table[0]]
        if (len(header) != 3 or header[0] != "Site Name" or header[2] != "Last Sample"
                or header[1] not in POLLUTANTS or header[1] in seen):
            raise ValueError("Unexpected or duplicate air quality header")
        seen.add(header[1])
        pollutant = POLLUTANTS[header[1]]
        for row in table[1:]:
            if [cell.tag for cell in row] != ["td"] * 3:
                raise ValueError("Changed daily monitoring columns")
            site, reading, stamp = map(text, row)
            if not site or pollutant in stations.get(site, {}):
                raise ValueError("Missing or repeated station name")
            stations.setdefault(site, {})[pollutant] = observation(reading, stamp, today)
    if seen != set(POLLUTANTS):
        raise ValueError("Missing daily pollutant table")
    rows = []
    for site in stations:
        row = dict(site=site, area=SITES.get(site))
        for key in POLLUTANTS.values():
            row[key] = stations.get(site, {}).get(key) or observation("", "", today)
        rows.append(row)
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="Part of a station or area name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.site) if args.site is not None else ""
        if args.site is not None and not term:
            raise Invalid("Enter a station or area")
        page = nzfetch.fetch_text(URL, allowed_hosts={"data.napier.govt.nz"}, timeout=10, max_bytes=200000, same_page=True)
        rows = parse(page, datetime.now(NZ).date())
        missing = sorted(set(SITES) - {row["site"] for row in rows})
        selected = [r for r in rows if term in plain(r["site"]) or term in plain(r["area"])]
        if not selected:
            if any(term in plain(site) or term in plain(SITES[site]) for site in missing):
                raise ValueError("Requested monitoring station absent from both tables")
            raise Invalid("No matching monitoring station")
        observations = [r[p] for r in selected for p in POLLUTANTS.values()]
        dates = [obs["sample_date"] for obs in observations if obs["ug_m3"] is not None]
        if not dates:
            raise ValueError("No verifiable daily reading for requested station(s)")
        meta = provenance(URL, OWNER, licence=TERMS, latest_data=max(dates))
        meta.update(total=len(rows), returned=len(selected), paging_complete=True,
                    missing_sites=missing, partial=bool(missing) or len(dates) < len(observations),
                    time_zone="Pacific/Auckland",
                    stale_count=sum(o["freshness"] == "stale" for o in observations))
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", getattr(exc, "retry_after", None)
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Cannot verify daily monitoring data: {exc}", None
    return error_envelope(code, message, provenance(URL, OWNER, licence=TERMS), retry_after=retry)


def display(data):
    meta = data["meta"]
    print(TERMS, URL, "retrieved", meta["retrieved_at"])
    print(meta["returned"], "of", meta["total"], "stations. Daily averages in µg/m³ (Pacific/Auckland).")
    if meta["partial"]:
        print("Partial results. Missing or invalid observations are unknown.")
    if meta["missing_sites"]:
        print("Absent from both tables", ", ".join(meta["missing_sites"]))
    for row in data["results"]:
        print(row["site"], row["area"] or "")
        for key in POLLUTANTS.values():
            obs = row[key]
            number = obs["ug_m3"]
            print("  ", key, number if number is not None else "unknown",
                  obs["sample_date"] or "undated", obs["freshness"])


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        display(result)
    sys.exit(result.get("error", {}).get("code", 0))
