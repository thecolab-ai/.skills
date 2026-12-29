#!/usr/bin/env python3
"""Read the latest hourly concentrations in the South Australian EPA monitoring feed."""
import unicodedata
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

API = "https://www.epa.sa.gov.au/air_quality/rss"
PAGE = "https://www.epa.sa.gov.au/environmental_info/air_quality/new-air-quality-monitoring"
PUBLISHER = "Environment Protection Authority South Australia"
CREDIT = "Recent Air Quality, filtered and reformatted. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
NOTE = ("Indicative, unvalidated measurements. Blank, N/A or unreadable means unknown. Time assumed Australia/Adelaide "
        "(feed has no offset). No health or safety assessment.")
SITES = {
    "CBD": "Adelaide", "Birkenhead": "Le Fevre", "North Haven": "Le Fevre",
    "Cowandilla": "Western Adelaide", "Northfield": "Northeastern Adelaide",
    "Elizabeth": "Northern Adelaide", "Christies": "Southern Adelaide",
    "Oliver St": "Port Pirie", "Schulz Reserve": "Whyalla", "Walls St": "Whyalla",
}
# The catalogue documents only the 8-hour CO average. Do not return the extra CO column.
COLUMNS = {
    "PM10 1 Hour": "pm10_1h_ug_m3", "PM10 24 Hours": "pm10_24h_ug_m3",
    "PM2.5 1 Hour": "pm2_5_1h_ug_m3", "PM2.5 24 Hours": "pm2_5_24h_ug_m3",
    "NO2 1 Hour": "no2_1h_ppm", "O3 1 Hour": "o3_1h_ppm", "O3 4 Hours": "o3_4h_ppm",
    "SO2 1 Hour": "so2_1h_ppm", "CO 8 Hours": "co_8h_ppm",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(text, now):
    root = ET.fromstring(text)
    items = root.findall("./channel/item")
    if root.tag != "rss" or root.findtext("./channel/title") != "EPA - Air Quality Monitoring" or not items:
        raise ValueError("Missing EPA concentration reports")
    latest = items[0]
    title = latest.findtext("title", "")
    stamp = datetime.strptime(title, "Concentrations for %d/%m/%Y %I:%M %p")
    zone = ZoneInfo("Australia/Adelaide")
    local = stamp.replace(tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("Hour ambiguous or missing at daylight saving change")
    age = now.astimezone(timezone.utc) - local.astimezone(timezone.utc)
    if stamp.minute or age < timedelta(0):
        raise ValueError(f"Future or off-hour EPA report at {local.isoformat()}")
    link = PAGE + "?" + urlencode({"view": "table", "date": stamp.isoformat(" ")})
    if latest.findtext("link") != link:
        raise ValueError("EPA table link disagrees with report time")
    for item in items[1:]:
        when = datetime.strptime(item.findtext("title", ""), "Concentrations for %d/%m/%Y %I:%M %p")
        if when >= stamp:
            raise ValueError("Newest report missing or duplicated at head of EPA feed")
    table = ET.fromstring(latest.findtext("description", ""))
    heading, = table.findall("./thead/tr")
    if any(c.tag != "th" or len(c) or c.attrib for c in heading):
        raise ValueError("Unexpected EPA table heading")
    headers = [c.text for c in heading]
    expected = {"Region", "Site", *COLUMNS, "CO 1 Hour"}
    if (table.tag != "table" or table.findtext("caption") != title
            or len(headers) != len(expected) or set(headers) != expected):
        raise ValueError("EPA table heading or columns changed")
    rows = []
    for tr in table.findall("./tbody/tr"):
        if (len(tr) != len(headers) or tr.attrib
                or any(c.tag != "td" or {"rowspan", "colspan"} & c.attrib.keys() for c in tr)):
            raise ValueError("Unexpected EPA table row")
        fields = dict(zip(headers, tr, strict=True))
        if any(len(fields[k]) or fields[k].attrib for k in ("Region", "Site")):
            raise ValueError("Unverified EPA station identity")
        region, site = ((fields[k].text or "").strip() for k in ("Region", "Site"))
        if SITES.get(site) != region:
            raise ValueError("EPA region or station changed")
        row = dict(region=region, site=site)
        for label, key in COLUMNS.items():
            cell = fields[label]
            raw = (cell.text or "").strip()
            if len(cell) or cell.attrib or (raw and not re.fullmatch(r"-?\d{1,5}(?:\.\d{1,8})?", raw)):
                row.setdefault("unavailable", []).append(label)
                raw = ""
            row[key] = float(raw) if raw else None
        rows.append(row)
    if len(rows) != len(SITES) or {r["site"] for r in rows} != set(SITES):
        raise ValueError("Incomplete or duplicated EPA station list")
    if not any(r[k] is not None for r in rows for k in COLUMNS.values()):
        raise ValueError("All EPA measurements missing")
    return local, link, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="part of a site or region, e.g. Whyalla")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.place) if args.place is not None else ""
        if args.place is not None and not term:
            raise InputError("Supply a non-empty place")
        text = nzfetch.fetch_text(API, allowed_hosts={"www.epa.sa.gov.au"}, timeout=20, max_bytes=500000, same_page=True)
        now = datetime.now(timezone.utc)
        local, link, rows = parse(text, now)
        found = [r for r in rows if term in plain(r["site"]) or term in plain(r["region"])]
        if not found:
            raise InputError("Unknown place. Omit --place to see the station list.")
        meta = provenance(API, PUBLISHER, licence=CREDIT, latest_data=local.isoformat(), retrieved_at=now.isoformat())
        unavailable = [f"{r['site']}: {label}" for r in found for label in r.get("unavailable", [])]
        meta.update(partial=bool(unavailable), unavailable=unavailable, source_page=link,
                    total_stations=len(rows), returned=len(found), paging_complete=True,
                    time_zone_assumed="Australia/Adelaide", note=NOTE)
        if now - local.astimezone(timezone.utc) > timedelta(hours=3):
            meta["note"] += " Report over three hours old. Current readings unknown."
        data = result_envelope(found, meta)
    except (InputError, nzfetch.FetchError, ValueError, ET.ParseError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"EPA network error: {exc}"
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Adelaide time zone data required"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = f"Could not read EPA data: {exc}"
        data = error_envelope(code, message, provenance(API, PUBLISHER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{PUBLISHER} · {API} · {CREDIT}")
        print(f"{local.isoformat()} · retrieved {meta['retrieved_at']} · {link}")
        print(f"{len(found)} of {len(rows)} stations · {meta['note']}")
        if unavailable:
            print("Partial. Unavailable readings:", ", ".join(unavailable))
        for r in found:
            print(f"{r['region']} ({r['site']})")
            for label, key in COLUMNS.items():
                unit = "ppm" if key.endswith("ppm") else "µg/m³"
                reading = f"{r[key]} {unit}" if r[key] is not None else "unknown"
                print(f"  {label}: {reading}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
