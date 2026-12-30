#!/usr/bin/env python3
"""Read Environment Canterbury's provisional regional gauge tables."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ecan.govt.nz/data/riverflow"
OWNER = "Environment Canterbury"
TERMS = "Personal, informational and non-commercial use only unless authorised in writing."
NZST = timezone(timedelta(hours=12))
HEADERS = ["Site name", "Last sample", "Stage m", "Flow m3/s", "Change mm/h",
           "7 Day peak stage m", "7 Day peak flow m3/s", "7 Day peak date",
           "Mean annual flood m3/s", "1 in 10 year flood m3/s", "Water temp °C"]
WARNING = ("Raw observations subject to change. NZST (UTC+12) all year. "
           "Sample year and age inferred. Missing values are unknown. ESNZ/NIWA labels excluded.")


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


def search_key(value):
    return plain(value)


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


def number(value):
    if not value:
        return None
    if not re.fullmatch(r"-?\d{1,8}(?:\.\d+)?", value):
        raise ValueError(f"Invalid gauge reading {value!r}")
    return float(value)


def text(node):
    return " ".join("".join(node.itertext()).split())


def parse(page, region, now):
    root = ET.fromstring(page.replace("<br>", " "))
    if any("next" in link.get("rel", "").lower().split() or re.search(r"[?&]page=", link.get("href", ""), re.I)
           for link in root.iter() if link.tag in ("a", "link")):
        raise ValueError("Unexpected paged river table")
    tables = root.findall("table")
    if len(tables) != 1 or tables[0].get("id") != "riverflow-by-region":
        raise ValueError("Missing or unexpected river table")
    table = tables[0]
    if [text(h) for h in table.findall("thead/tr/th")] != HEADERS:
        raise ValueError("Changed gauge headers or units")
    rows = table.findall("tbody/tr")
    body, = table.findall("tbody")
    if len(body) != len(rows) or (body.text or "").strip() or len(rows) + 1 != len(table.findall(".//tr")):
        raise ValueError("Incomplete river table")
    records = []
    for pos, row in enumerate(rows, 1):
        site = text(row[0]) if len(row) and (row[0].tag == "th" or row[0].find("a") is not None) else ""
        link = row[0].find("a") if len(row) else None
        match = re.fullmatch(r"/data/riverflow/sitedetails/(\d+)", link.get("href", "") if link is not None else "")
        if re.search(r"ESNZ|NIWA|Earth Sciences New Zealand", site, re.I):
            continue
        record = dict(region=region, site_id=match[1] if match else None, site=site or f"Unnamed row {pos}")
        try:
            if row.get("data-location") != region[0].upper():
                raise ValueError("Wrong or missing gauge region")
            if not site or not match or len(row.findall("th/a")) != 1:
                raise ValueError("Missing or ambiguous gauge name or identifier")
            if link.get("data-region-origin", region[0].upper()) != region[0].upper():
                raise ValueError("Gauge link disagrees with table region")
            if any(node.tag in {"del", "s", "strike"} for node in row.iter()):
                raise ValueError("Gauge row contains struck-out data")
            if [c.tag for c in row] != ["th"] + ["td"] * 10:
                raise ValueError("Changed gauge columns")
            stamp, stage, flow, change, peak_stage, peak_flow, peak_date, annual, ten_year, temp = map(text, row[1:])
            sampled = sample_time(stamp, now)
            if peak_date:
                sample_time(peak_date, now)
            if not stage and not flow:
                raise ValueError(f"No stage or flow for {site}")
            age = int((now - sampled).total_seconds() // 60)
            freshness = "future" if age < 0 else "stale" if age >= 180 else "under 3 hours"
            record.update(last_sample_nzst=stamp,
                                inferred_sample=sampled.isoformat(timespec="minutes"),
                                age_minutes=age, freshness=freshness, stage_m=number(stage),
                                flow_m3_s=number(flow), change_mm_h=number(change),
                                peak_7d_stage_m=number(peak_stage), peak_7d_flow_m3_s=number(peak_flow),
                                peak_7d_date_nzst=peak_date or None, water_temp_c=number(temp))
            for key, raw in (("mean_annual_flood_m3_s", annual), ("flood_1_in_10_year_m3_s", ten_year)):
                try:
                    record[key] = number(raw)
                except ValueError:
                    record[key] = None
                    record.setdefault("invalid_references", []).append(key)
        except ValueError as exc:
            record["reason"] = str(exc)
        records.append(record)
    if rows and not records:
        raise ValueError("No supported observations in regional table")
    return records, len(rows) - len(records)


def fetch_region(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, timeout=10, allowed_hosts={"www.ecan.govt.nz"}, max_bytes=500000,
        headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE})
    if not final or final.removesuffix("/").lower() != url.lower():
        raise ValueError("Unexpected regional river table redirect")
    return raw.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", choices=("north", "south"), help="Default both regions")
    parser.add_argument("--site", help="Part of the site name or exact numeric site ID")
    parser.add_argument("--json", action="store_true")
    urls = []
    try:
        args = parser.parse_args(argv)
        term = search_key(args.site) if args.site is not None else None
        if term == "":
            raise Invalid("Empty gauge name")
        pages = {}
        for region in [args.region] if args.region else ["north", "south"]:
            url = BASE + "/RiverflowList/" + region.upper()
            urls.append(url)
            pages[region] = fetch_region(url)
        now = datetime.now(NZST)
        records, excluded = [], 0
        empty_regions = []
        for region, page in pages.items():
            rows, skipped = parse(page, region, now)
            if not rows:
                empty_regions.append(region)
            records.extend(rows)
            excluded += skipped
        ids = [r["site_id"] for r in records if r["site_id"]]
        for r in records:
            if r["site_id"] and ids.count(r["site_id"]) > 1:
                r["reason"] = "Duplicate gauge ID"
        omitted = [r for r in records if "reason" in r]
        matches = [r for r in records if term is None or
                    (term == r["site_id"] if term.isdecimal() else term in search_key(r["site"]))]
        if not matches and empty_regions:
            raise ValueError("No verified match. Empty river table for " + ", ".join(empty_regions))
        if not matches and omitted:
            raise ValueError("No verified match. Check unreadable gauges")
        if not matches:
            raise Invalid("No matching supported gauge in selected region(s)")
        selected = [r for r in matches if "reason" not in r]
        if not selected:
            raise ValueError("No usable reading for matching gauges including " + matches[0]["site"])
        newest = max(selected, key=lambda r: r["inferred_sample"])
        meta = provenance(BASE, OWNER, licence=TERMS, latest_data=newest["last_sample_nzst"] + " NZST")
        meta.update(source_tables=urls, total=len(records), returned=len(selected), excluded=excluded,
                    paging_complete=not empty_regions, warning=WARNING, partial=bool(omitted or empty_regions),
                    omitted=omitted, omitted_count=len(omitted),
                    stale_or_future=sum(r["freshness"] != "under 3 hours" for r in selected))
        if empty_regions:
            meta["empty_regions"] = empty_regions
            meta["warning"] += " No gauges listed for " + ", ".join(empty_regions) + ". Conditions unknown."
        invalid = [r["site"] + " (" + ", ".join(r["invalid_references"]) + ")"
                   for r in selected if r.get("invalid_references")]
        if invalid:
            meta["partial"] = True
            meta["warning"] += " Unreadable flood references for " + ", ".join(invalid) + "."
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", getattr(exc, "retry_after", None)
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Could not verify river data: {exc}", None
    return error_envelope(code, message, provenance(BASE, OWNER, licence=TERMS), retry_after=retry)


def display(payload):
    meta = payload["meta"]
    print(OWNER, BASE, "retrieved", meta["retrieved_at"])
    print(TERMS, meta["warning"])
    print(meta["returned"], "of", meta["total"], "supported gauges.",
          meta["excluded"], "excluded.")
    if meta["omitted_count"]:
        print("Partial results.", meta["omitted_count"], "unusable observation(s) in requested tables.")
        for row in meta["omitted"]:
            print("  Omitted", row["site_id"], row["site"], row["reason"])
    for row in payload["results"]:
        print(row["region"], row["site_id"], row["site"], row["last_sample_nzst"], "NZST",
              row["freshness"], f'({row["age_minutes"]} min)')
        values = {key: value if value is not None else "unknown" for key, value in row.items()}
        print("  Stage {stage_m} m, flow {flow_m3_s} m³/s, change {change_mm_h} mm/h, "
              "water {water_temp_c} °C".format(**values))
        print("  7 day peak {peak_7d_stage_m} m, {peak_7d_flow_m3_s} m³/s, "
              "{peak_7d_date_nzst} NZST".format(**values))
        if row["mean_annual_flood_m3_s"] is not None or row["flood_1_in_10_year_m3_s"] is not None:
            print("  Flood references (m³/s)  Mean annual {mean_annual_flood_m3_s}, "
                  "1 in 10 year {flood_1_in_10_year_m3_s}".format(**values))


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        display(result)
    sys.exit(result.get("error", {}).get("code", 0))
