#!/usr/bin/env python3
"""Read Environment Canterbury's provisional regional rainfall tables."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ecan.govt.nz/data/rainfall-data"
OWNER = "Environment Canterbury"
TERMS = "Personal, informational and non-commercial use only unless authorised in writing."
NZST = timezone(timedelta(hours=12))
HEADERS = ["Site name", "Last sample", "Last hour mm", "Today mm", "Yesterday mm",
           "-2 Day mm", "-3 Day mm", "-4 Day mm", "-5 Day mm", "-6 Day mm",
           "7 day total (incl. today)"]
FIELDS = ["last_hour", "today", "yesterday", "day_minus_2", "day_minus_3",
          "day_minus_4", "day_minus_5", "day_minus_6", "seven_day_total"]
WARNING = ("Rainfall in mm, seven-day total includes today. Fixed NZST (UTC+12). "
           "Sample year and age inferred. Days are table labels, not rolling periods. "
           "Missing figures are unknown. ESNZ/NIWA labels excluded.")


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


def fold(value):
    name = plain(value.replace("/", " "))
    return re.sub(r"\bmt\b\.?", "mount", name)


def sample_time(stamp, now):
    # The table omits the year, including across 31 Dec / 1 Jan.
    candidates = []
    for year in (now.year - 1, now.year, now.year + 1):
        try:
            value = datetime.strptime(f"{year} {stamp}", "%Y %d-%b %H:%M")
        except ValueError:
            continue
        candidates.append(value.replace(tzinfo=NZST))
    if not candidates:
        raise ValueError(f"Invalid NZST timestamp {stamp!r}")
    return min(candidates, key=lambda dt: abs(dt - now))


def rainfall(cells):
    readings = {}
    for key, cell in zip(FIELDS, cells):
        value = text(cell)
        readings[key] = float(value) if re.fullmatch(r"\d{1,6}(?:\.\d+)?", value) else None
    if all(v is None for v in readings.values()):
        raise ValueError("No readable rain measurements")
    return readings


def text(node):
    return " ".join("".join(node.itertext()).split())


def parse(page, region, now):
    root = ET.fromstring(page.replace("<br>", " "))
    tables = root.findall("table")
    if len(tables) != 1 or tables[0].get("id") != "rainfall-by-region":
        raise ValueError("Missing or unexpected rainfall table")
    table = tables[0]
    rows = table.findall("tbody/tr")
    if (len(root) != 1 or any(el.tag in ("link", "button", "input", "select", "nav") for el in root.iter())
            or len(root.findall(".//a")) != sum(len(row[0].findall("a")) for row in rows if len(row))):
        raise ValueError("Unexpected pagination or links outside gauge names")
    if [text(h) for h in table.findall("thead/tr/th")] != HEADERS:
        raise ValueError("Changed gauge headers or units")
    body, = table.findall("tbody")
    if len(body) != len(rows) or (body.text or "").strip() or len(rows) + 1 != len(table.findall(".//tr")):
        raise ValueError("Incomplete rainfall table")
    records = []
    expected = region[0].upper()
    region_verified = False
    for number, row in enumerate(rows, 1):
        site = text(row[0]) if len(row) else ""
        link = row[0].find("a") if len(row) else None
        match = re.fullmatch(r"/data/rainfall-data/sitedetails/(\d+)", link.get("href", "") if link is not None else "")
        if len(row) and row[0].tag == "th" and re.search(r"ESNZ|NIWA|Earth Sciences New Zealand", site, re.I):
            continue
        region_matches = (row.get("data-location") == expected
                          and (link is None or link.get("data-region-origin", expected) == expected))
        region_verified |= region_matches
        record = dict(region=region, site_id=match[1] if match else None, site=site or f"Unnamed row {number}")
        try:
            if [c.tag for c in row] != ["th"] + ["td"] * 10:
                raise ValueError("Changed gauge columns")
            if not site or not match or not text(link) or len(row.findall("th/a")) != 1:
                raise ValueError("Missing or ambiguous gauge name or identifier")
            if not region_matches:
                raise ValueError("Wrong or missing gauge region")
            if "\ufffd" in site:
                raise ValueError("Unreadable gauge label, cannot verify provider")
            stamp = text(row[1])
            sampled = sample_time(stamp, now)
            readings = rainfall(row[2:])
            age = int((now - sampled).total_seconds() // 60)
            freshness = "future" if age < 0 else "stale" if age >= 180 else "under 3 hours"
            record.update(site_url=BASE + "/sitedetails/" + match[1],
                          last_sample_nzst=stamp, inferred_sample=sampled.isoformat(timespec="minutes"),
                          age_minutes=age, freshness=freshness, rainfall_mm=readings,
                          unknown=[k for k, v in readings.items() if v is None])
        except ValueError as exc:
            record["reason"] = str(exc)
        records.append(record)
    # Check usable readings after combining regions so valid matches survive bad samples.
    if not region_verified:
        raise ValueError(f"No supported gauge rows identifying the {region} region")
    return records, len(rows) - len(records)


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
    parser.add_argument("--region", choices=("north", "south"), help="Default both regions")
    parser.add_argument("--site", help="Part of the site name or exact numeric site ID")
    parser.add_argument("--json", action="store_true")
    urls = []
    try:
        args = parser.parse_args(argv)
        literal = plain(args.site)
        term = fold(args.site or "")
        if args.site is not None and not literal:
            raise Invalid("Empty gauge name")
        pages = {}
        for region in [args.region] if args.region else ["north", "south"]:
            url = BASE + "/RainfallList/" + region.upper()
            urls.append(url)
            pages[region] = fetch_text(
                url, timeout=10, allowed_hosts={"www.ecan.govt.nz"}, max_bytes=500000,
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE})
        now = datetime.now(NZST)
        records, excluded = [], 0
        for region, page in pages.items():
            rows, skipped = parse(page, region, now)
            records.extend(rows)
            excluded += skipped
        ids = Counter(r["site_id"] for r in records if r["site_id"])
        for i, record in enumerate(records):
            if ids[record["site_id"]] > 1:
                records[i] = dict(region=record["region"], site=record["site"], site_id=record["site_id"],
                                  reason="Duplicate gauge ID")
        omitted = [r for r in records if "reason" in r]
        if literal.isdecimal():
            matches = [r for r in records if args.site.strip() == r["site_id"]]
        else:
            matches = [r for r in records if literal in plain(r["site"])
                       or (term and term in fold(r["site"]))]
        if not matches and omitted:
            raise ValueError("No verified match. Check unreadable gauges")
        if records and not matches:
            raise Invalid("No matching supported gauge in selected region(s)")
        selected = [r for r in matches if "reason" not in r]
        if records and not selected:
            raise ValueError("No usable reading for matching gauges including " + matches[0]["site"])
        newest = max(selected, default=None, key=lambda r: r["inferred_sample"])
        meta = provenance(BASE, OWNER, licence=TERMS, latest_data=newest["last_sample_nzst"] + " NZST" if newest else None)
        meta.update(source_tables=urls, total=len(records), returned=len(selected), excluded=excluded,
                    paging_complete=True, warning=WARNING, partial=bool(omitted) or any(r["unknown"] for r in selected),
                    omitted=omitted, omitted_count=len(omitted),
                    stale_or_future=sum(r["freshness"] != "under 3 hours" for r in selected))
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", getattr(exc, "retry_after", None)
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Could not verify rainfall data: {exc}", None
    return error_envelope(code, message, provenance(BASE, OWNER, licence=TERMS), retry_after=retry)


def display(payload):
    meta = payload["meta"]
    print(OWNER, BASE, "retrieved", meta["retrieved_at"])
    print(TERMS, meta["warning"])
    print(meta["returned"], "of", meta["total"], "non-excluded gauges.",
          meta["excluded"], "excluded.")
    if meta["partial"]:
        print("Partial results. Missing measurements are unknown.", meta["omitted_count"], "gauges omitted.")
        for row in meta["omitted"]:
            print("  Omitted", row["site_id"] or "unknown ID", row["site"], row["reason"])
    for row in payload["results"]:
        print(row["region"], row["site_id"], row["site"], row["last_sample_nzst"], "NZST",
              row["freshness"], f'({row["age_minutes"]} min)')
        for label, amount in zip(HEADERS[2:], row["rainfall_mm"].values()):
            print("  ", label, amount if amount is not None else "unknown")
        print("  ", row["site_url"])


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        display(result)
    sys.exit(result.get("error", {}).get("code", 0))
