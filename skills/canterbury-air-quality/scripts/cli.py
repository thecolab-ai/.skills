#!/usr/bin/env python3
"""Read yesterday's Canterbury particle concentrations and calendar-year event counts."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ecan.govt.nz/data/air-quality-data"
TABLE = BASE + "/airPollutionList"
OWNER = "Environment Canterbury"
TERMS = "Personal, informational and non-commercial use only unless authorised in writing."
COLUMNS = ["Location", "PM10 (μg/m3)", "PM2.5 (μg/m3)",
           "PM10 (exceeding 50μg/m3)", "PM2.5 (exceeding 25μg/m3)"]
FIELDS = ["pm10_ug_m3", "pm2_5_ug_m3", "pm10_days_over_50", "pm2_5_days_over_25"]
NOTE = ("Daily averages in μg/m³. Events this calendar year count days above 50 μg/m³ "
        "for PM10 and 25 μg/m³ for PM2.5. Do not sum site and airshed counts.")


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


def text(cell):
    return " ".join("".join(cell.itertext()).split())


def metric(value, count):
    if value.casefold() in {"", "-", "—", "n/a", "no data"}:
        return None
    if count and re.fullmatch(r"\d{1,3}", value) and int(value) <= 366:
        return int(value)
    if not count and re.fullmatch(r"\d{1,6}(?:\.\d+)?", value):
        return float(value)
    raise ValueError(f"Unexpected {'event count' if count else 'concentration'} {value!r}")


def parse(page, today):
    root = ET.fromstring(page.replace("&nbsp;", " "))
    table, = root.findall(".//table")
    periods, headers = table.findall("thead/tr")
    if ([text(cell) for cell in headers] != COLUMNS or len(periods) != 3
            or [cell.get("colspan") for cell in periods[1:]] != ["2", "2"]
            or text(periods[2]) != "Events this calendar year"):
        raise ValueError("Unexpected pollutants, periods, units or event thresholds")
    yesterday = datetime.strptime(text(periods[1]), "Yesterday (%d %B %Y)").date()
    if yesterday >= today:
        raise ValueError(f"Unexpected observation date {yesterday}, NZ date is {today}")
    body, = table.findall("tbody")
    # A row span can shift later measurements. Only the location may contain links.
    links = root.findall(".//a")
    if (len(body) == 0 or (body.text or "").strip() or len(table.findall(".//tr")) != len(body) + 2
            or root.find(".//link") is not None
            or any(cell.get("rowspan", "1") != "1" for tr in body for cell in tr)
            or len(links) != sum(len(tr[0].findall("a")) for tr in body if len(tr))
            or any("next" in a.get("rel", "").lower().split() for a in links)):
        raise ValueError("Incomplete air quality table")
    rows, seen, invalid, skipped = [], set(), [], []
    for number, tr in enumerate(body, 1):
        if tr.tag != "tr":
            raise ValueError("Unexpected content in air quality table")
        location = text(tr[0]) if len(tr) and tr[0].tag == "th" else ""
        if ([cell.tag for cell in tr] != ["th"] + ["td"] * 4
                or any(cell.get("colspan", "1") != "1" for cell in tr)
                or not plain(location) or "�" in location):
            skipped.append(location or f"row {number}")
            continue
        if location.casefold() in seen:
            raise ValueError("Repeated location")
        links = tr[0].findall("a")
        if links:
            link = links[0]
            match = re.fullmatch(r"/data/air-quality-data/sitedetails/(\d+)", link.get("href", ""))
            if len(links) != 1 or not match or location != text(link):
                skipped.append(location)
                continue
            kind, url = "site", BASE + "/sitedetails/" + match[1]
        elif location == "Christchurch":
            kind, url = "airshed", BASE
        else:
            skipped.append(location)
            continue
        seen.add(location.casefold())
        values = {}
        for i, (key, cell) in enumerate(zip(FIELDS, tr[1:])):
            try:
                values[key] = metric(text(cell), i >= 2)
            except ValueError:
                invalid.append(dict(location=location, field=key))
                values[key] = None
        rows.append(dict(location=location, kind=kind, url=url, **values,
                         unknown=[key for key, v in values.items() if v is None]))
    return yesterday.isoformat(), rows, invalid, skipped


def location_key(value):
    return plain(value.replace(".", " "))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.hostname != requested.hostname
            or received.port not in (None, 443) or received.query
            or unquote(received.path).rstrip("/") != requested.path.rstrip("/")):
        raise ValueError("Redirect changed the requested council page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="Case-insensitive part of a location name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = location_key(args.location) if args.location is not None else ""
        if args.location is not None and not term:
            raise Invalid("Empty location")
        page = fetch_text(TABLE, headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE},
                          timeout=10, max_bytes=200000, allowed_hosts={"www.ecan.govt.nz"})
        today = datetime.now(NZ).date()
        day, rows, invalid, skipped = parse(page, today)
        selected = [r for r in rows if term in location_key(r["location"])]
        if skipped and not selected:
            raise ValueError(f"Cannot verify requested locations. Skipped {len(skipped)}: {', '.join(skipped)}")
        if rows and not selected:
            raise Invalid("No matching location in the Canterbury air quality summary")
        if selected and all(len(row["unknown"]) == len(FIELDS) for row in selected):
            raise ValueError("All requested measurements unavailable")
        meta = provenance(TABLE, OWNER, licence=TERMS, latest_data=day)
        meta.update(source_page=BASE, time_zone="Pacific/Auckland", total=len(rows) + len(skipped),
                    returned=len(selected), paging_complete=not skipped, note=NOTE,
                    invalid_readings=invalid, partial=bool(invalid) or any(row["unknown"] for row in selected))
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["note"] += f" Skipped {len(skipped)} locations: {', '.join(skipped)}."
        if day < (today - timedelta(days=1)).isoformat():
            meta["note"] += " Observations predate yesterday. The event count year is uncertain."
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", getattr(exc, "retry_after", None)
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Could not verify air quality summary: {exc}", None
    return error_envelope(code, message, provenance(TABLE, OWNER, licence=TERMS), retry_after=retry)


def display(data):
    meta = data["meta"]
    print(OWNER, BASE, "retrieved", meta["retrieved_at"])
    print(TERMS)
    print(meta["latest_data"], "(Pacific/Auckland)", meta["note"])
    print(meta["returned"], "of", meta["total"], "locations. Single table.")
    if meta["partial"]:
        print("Partial results. Missing or invalid values are unknown.")
        for issue in meta["invalid_readings"]:
            print("  Invalid reading", issue["location"], issue["field"])
    print("Location | PM10 | PM2.5 | PM10 days | PM2.5 days")
    for row in data["results"]:
        label = f'{row["location"]} ({row["kind"]})'
        print(label, *(row[k] if row[k] is not None else "unknown" for k in FIELDS), sep=" | ")


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        display(result)
    sys.exit(result.get("error", {}).get("code", 0))
