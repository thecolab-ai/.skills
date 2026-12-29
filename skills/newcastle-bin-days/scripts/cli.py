#!/usr/bin/env python3
"""Read the regular Newcastle NSW bin collection zone for one address or WGS84 point."""
import argparse
from datetime import datetime, timezone
import html
from html.parser import HTMLParser
import unicodedata
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "services-ap1.arcgis.com"
OWNER = "City of Newcastle"
ZONES = "https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/WasteCollectionDay_GDA2020/FeatureServer/0"
ADDRESSES = "https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/Newcastle_Addresses/FeatureServer/0"
COUNCIL = "https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/household-bin-collection"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
NOTE = ("Regular map only, Australia/Sydney local time. No next date, bin colour or service guarantee. "
        "Check the Council calendar and holiday changes. Multiple zones may indicate a boundary.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def point(x, y):
    if (type(x) not in (int, float) or type(y) not in (int, float)
            or not 151 < x < 152 or not -34 < y < -32 or not math.isfinite(x+y)):
        raise Invalid("Expected longitude then latitude near Newcastle NSW")
    return x, y


def checked_body(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the requested page or query")
    return body


def fetch_json(url, **options):
    body = checked_body(url, accept="application/json,*/*", expect_json=True, **options)
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


# ArcGIS omits fields and spatial metadata on these empty feature sets.
def verify_empty(data):
    if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                 "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            or data["uniqueIdField"]["isSystemMaintained"] is not True):
        raise ValueError("Unrecognised empty feature set")


def fetch_text(url, **options):
    return checked_body(url, expect_json=False, **options).decode("utf-8", "replace")


def read(url):
    data = fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("Council returned an error or truncated results")
    return data


def revision(layer, issues):
    info = read(layer + "?f=json")
    stamp = info["editingInfo"]["dataLastEditDate"]
    if type(stamp) is not int:
        raise ValueError("Missing data revision")
    d = datetime.fromtimestamp(stamp/1000, timezone.utc)
    age = (datetime.now(timezone.utc) - d).total_seconds()
    if age < 0:
        raise ValueError("Layer revision is in the future")
    if age > 366*86400:
        issues.append(("Address" if layer == ADDRESSES else "Collection") + " map is over 366 days old.")
    return d.isoformat()


def query(layer, **params):
    data = read(layer + "/query?" + urlencode(dict(f="json", **params)))
    rows = data.get("features")
    if not isinstance(rows, list):
        raise ValueError("Unknown feature response")
    if not rows:
        verify_empty(data)
    return data


STREET_TYPES = {"ST": "STREET", "RD": "ROAD", "AVE": "AVENUE", "DR": "DRIVE",
                "HWY": "HIGHWAY", "CT": "COURT", "PL": "PLACE", "CRES": "CRESCENT",
                "PDE": "PARADE", "TCE": "TERRACE", "CL": "CLOSE", "LN": "LANE"}


def map_text(value):
    """Fold accents and typography but keep literal map punctuation for SQL equality."""
    value = unicodedata.normalize("NFKD", html.unescape(value))
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = value.strip().strip("‘’“”\"'")
    value = re.sub("[‘’ʻʼ`′]", "'", value)
    value = re.sub("[‐-―−]", "-", value)
    return " ".join(value.upper().split())


def locate(address):
    words = map_text(address.replace(",", " ")).split()
    postcode = words.pop() if words and re.fullmatch("[0-9]{4}", words[-1]) else None
    if words and words[-1] == "NSW":
        words.pop()
    # The layer itself mixes abbreviated and long street types. Prefer its
    # literal spelling and only fall back after a verified empty response.
    location = locate_exact(" ".join(words), postcode)
    if location is not None:
        return location
    for i in range(2, len(words) - 1):
        short = words[i].rstrip(".")
        if short in STREET_TYPES:
            if words[i] != short:
                words[i] = short
                location = locate_exact(" ".join(words), postcode)
                if location is not None:
                    return location
            words[i] = STREET_TYPES[short]
            return locate_exact(" ".join(words), postcode)
    return None


def locate_exact(term, postcode):
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9 '.\-/]{4,149}", term):
        raise Invalid("Supply the house number, street and suburb in Newcastle NSW")
    value = term.replace("'", "''")
    where = f"UPPER(address) = '{value}' AND UPPER(council) = 'NEWCASTLE'"
    if postcode:
        where += f" AND postcode = {postcode}"
    data = query(ADDRESSES, where=where, outFields="address,council,postcode",
                 outSR=4326, returnGeometry="true", resultRecordCount=2)
    if not data["features"]:
        return None
    if len(data["features"]) != 1 or data["spatialReference"]["wkid"] != 4326:
        raise ValueError("Ambiguous address or coordinate system")
    row, = data["features"]
    attrs = row["attributes"]
    if (map_text(attrs["address"]) != term or attrs["council"] != "Newcastle"
            or (postcode and str(attrs["postcode"]) != postcode)):
        raise ValueError("Wrong council or address")
    try:
        return point(row["geometry"]["x"], row["geometry"]["y"])
    except Invalid as exc:
        raise ValueError("Unexpected address coordinates") from exc


def schedules(features):
    rows, skipped = [], []
    for pos, feature in enumerate(features, 1):
        try:
            a = feature["attributes"]
            day, week = a["Day"], a["WeekNo"]
            if (day not in DAYS or type(week) is not int or week not in (1, 2)
                    or a["Collection"] != f"{day} Week {week}"):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            skipped.append(f"zone {pos}: unknown or inconsistent day and week")
            continue
        link = a.get("URL")
        pattern = (r"https://newcastle\.nsw\.gov\.au/sites/default/files/\d{4}-(?:0[1-9]|1[0-2])/"
                   + f"area-{week}-standard_{day[:3].lower()}" + r"\.png")
        if not isinstance(link, str) or not re.fullmatch(pattern, link):
            skipped.append(f"zone {pos}: missing or mismatched calendar link")
            link = None
        rows.append(dict(weekday=day, week=week, collection=a["Collection"], calendar_url=link))
    if not rows and features:
        raise ValueError("No verifiable collection labels")
    return rows, skipped


class CalendarLinks(HTMLParser):
    """Collect simple labelled anchors, ignoring commented and scripted markup."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.href = None

    def handle_starttag(self, tag, attrs):
        self.href = None
        if tag == "a" and "hidden" not in dict(attrs):
            targets = [v for k, v in attrs if k == "href"]
            if len(targets) == 1:
                self.href = targets[0]
                self.label = ""

    def handle_data(self, data):
        if self.href:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, self.label))
        self.href = None


def printable_calendar(page, day, week):
    if "</html>" not in page:
        return None
    parser = CalendarLinks()
    try:
        parser.feed(page)
        parser.close()
    except (AssertionError, ValueError):
        return None
    # The PDF filenames can have a suffix. Check both the target and its visible label.
    path = rf"/sites/default/files/kentico/documents/waste-calendar_area-{week}_{day.lower()}(?:_[0-9]+)?\.pdf"
    label = rf"{day} - Area {week} Waste Calendar \(PDF,[^<]+"
    links = [url for url, text in parser.links if re.fullmatch(path, url) and re.fullmatch(label, text)]
    if len(links) == 1:
        return "https://newcastle.nsw.gov.au" + links[0]
    return None


def holiday_notice(page):
    if "</html>" not in page:
        raise ValueError
    section, = re.findall(r"<h2>Public holiday collections</h2>(.*?)<h2>", page, re.S)
    stripped = re.sub(r"</?(?:p|h3|strong|br)\s*/?>", " ", section)
    if "<" in stripped or "Christmas" not in stripped:
        raise ValueError
    return " ".join(html.unescape(stripped).split())


def lookup(argv):
    meta = provenance(ZONES, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--address", help="exact number, street and suburb in Newcastle NSW")
    group.add_argument("--point", nargs=2, type=float, metavar=("LON", "LAT"))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        location = point(*args.point) if args.point else locate(args.address)
        if location is None:
            meta = provenance(ADDRESSES, OWNER)
            meta.update(total=0, returned=0, paging_complete=True,
                        scope="No matching address listed. Collection service unknown.")
            return result_envelope([], meta)
        x, y = location
        warnings = []
        address_stamp = revision(ADDRESSES, warnings) if args.address else None
        updated = revision(ZONES, warnings)
        data = query(ZONES, where="1=1", geometry=f"{x},{y}", geometryType="esriGeometryPoint", inSR=4326,
                     spatialRel="esriSpatialRelIntersects", outFields="Day,WeekNo,Collection,URL",
                     returnGeometry="false")
        rows, issues = schedules(data["features"])
        issues.extend(warnings)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              "Cannot access Council map. Try later.", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError) as exc:
        reason = str(exc) if type(exc) is ValueError else "unexpected map format"
        return error_envelope(6, "Cannot verify collection day: " + reason, meta)
    page = ""
    try:
        page = fetch_text(COUNCIL, allowed_hosts={"newcastle.nsw.gov.au"}, timeout=15, max_bytes=900000)
        notice = holiday_notice(page)
    except (nzfetch.FetchError, ValueError):
        notice = None
        issues.append("Holiday changes unknown. Check the Council page directly.")
    for row in rows:
        row["printable_calendar_url"] = printable_calendar(page, row["weekday"], row["week"])
    meta = provenance(ZONES, OWNER, latest_data=updated, licence="Council disclaimer. No open licence identified.")
    meta.update(latest_data_kind="collection layer data edit", address_source=ADDRESSES if args.address else None,
                address_data=address_stamp, council_url=COUNCIL, holiday_notice=notice, scope=NOTE,
                total=len(data["features"]), returned=len(rows), paging_complete=True,
                skipped_count=len(data["features"])-len(rows), partial=bool(issues), issues=issues,
                multiple_zones=len(data["features"]) > 1)
    if not rows:
        meta["scope"] = "No collection zones listed at this point. Service unknown. " + NOTE
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], ZONES, file=sys.stderr)
    else:
        if m["source_url"] == ADDRESSES:
            print(OWNER, ADDRESSES, "retrieved", m["retrieved_at"], m["scope"])
            return 0
        print(OWNER, ZONES, "data edited", m["latest_data"], "retrieved", m["retrieved_at"])
        if m["address_data"]:
            print("Address layer", ADDRESSES, "data edited", m["address_data"])
        print(m["returned"], "of", m["total"], "zone matches.", m["scope"])
        for issue in m["issues"]:
            print("Partial:", issue)
        for row in result["results"]:
            print(row["collection"], row["calendar_url"] or "calendar unknown")
            if row["printable_calendar_url"]:
                print("Printable calendar", row["printable_calendar_url"])
        print(COUNCIL, m["holiday_notice"] or "Holiday schedule unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
