#!/usr/bin/env python3
"""Read one NSW Beachwatch swimming site’s annual grade history."""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

URL = "https://api.beachwatch.nsw.gov.au/public/sites/geojson"
TREND = "https://api.beachwatch.nsw.gov.au/trend/annualgrade?id="
NOTICE = "Historical grades only. Missing years are unknown. No indication of current conditions."


def request_key(url):
    """Allow a canonical slash and equivalent query encoding or ordering."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"),
            parts.path.removesuffix("/"), sorted(query))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url, size):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"api.beachwatch.nsw.gov.au"},
                                        timeout=18, max_bytes=size)
    if request_key(final) != request_key(url):
        raise ValueError("Unexpected redirect for site directory or annual grades")
    return raw.decode("utf-8-sig")


def select_site(query, skipped):
    data = json.loads(fetch(URL, 1500000))
    if (set(data) != {"type", "features"} or data["type"] != "FeatureCollection"
            or not isinstance(data["features"], list) or not data["features"]):
        raise ValueError("Unexpected or empty site collection")
    sites = {}
    seen = set()
    for index, feature in enumerate(data["features"], 1):
        props = feature.get("properties") if isinstance(feature, dict) else None
        name = props.get("siteName") if isinstance(props, dict) else None
        uid = props.get("id") if isinstance(props, dict) else None
        if isinstance(uid, str) and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uid):
            if uid in seen:
                raise ValueError("Duplicate site")
            seen.add(uid)
        else:
            uid = None
        if not isinstance(name, str) or not plain(name) or not name.isprintable():
            skipped.append(f"site row {index}")
            continue
        if name.casefold() in sites:
            raise ValueError("Duplicate site")
        if uid is None:
            # Keep its name in matching so a substring cannot silently
            # select another beach after a damaged ID disappears.
            skipped.append(name)
        sites[name.casefold()] = (name, uid, feature.get("geometry"))
    key = plain(query)
    matches = [v for v in sites.values() if key == plain(v[0])]
    if not matches:
        matches = [v for v in sites.values() if key in plain(v[0])]
    if skipped and (not matches or any(not v[1] for v in matches)):
        raise ValueError("Cannot verify requested site, skipped " + ", ".join(skipped))
    if not matches:
        raise InputError("Unknown site in Beachwatch feed")
    if len(matches) > 1:
        raise InputError(f"{len(matches)} matches, specify one site. Examples include " +
                         ", ".join(sorted(v[0] for v in matches)[:6]))
    return (*matches[0], sum(uid is not None for _, uid, _ in sites.values()))


def history(text, current, skipped):
    if not text.endswith("\n"):
        raise ValueError("Missing or incomplete grade export")
    lines = text.splitlines()
    if next(csv.reader(lines[:1], strict=True), []) != ["Year", "Annual Grade"]:
        raise ValueError("Unexpected annual grade columns")
    grades = {}
    seen = set()
    # Both columns are single-line labels. Isolate broken CSV quoting to
    # one physical line so it cannot absorb later years.
    for line, raw in enumerate(lines[1:], 2):
        try:
            fields = next(csv.reader([raw], strict=True))
        except csv.Error:
            # A broken grade can still have an unambiguous year.
            prefix = re.match(r'^(20[0-9]{2}|"20[0-9]{2}"),', raw)
            fields = [prefix[1].strip('"')] if prefix else []
        year = fields[0] if fields else ""
        if not re.fullmatch(r"20[0-9]{2}", year):
            skipped.append(f"grade row {line}")
            continue
        if year in seen:
            raise ValueError("Repeated year")
        seen.add(year)
        grade = fields[1] if len(fields) == 2 else None
        unavailable = grade in ("Not available", "Follow up")
        if int(year) > current or (not unavailable and grade not in ("Very Good", "Good", "Fair", "Poor", "Very Poor")):
            skipped.append("year " + year)
            continue
        grades[year] = dict(year=year, source_label=grade, annual_grade=None if unavailable else grade)
    if not grades:
        raise ValueError("Missing annual grade rows")
    return [grades[y] for y in sorted(grades, reverse=True)]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", required=True, help="exact site name or unique substring")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "NSW Beachwatch", licence="CC BY 4.0 subject to exemptions")
    try:
        args = parser.parse_args(argv)
        if not plain(args.site):
            raise InputError("Supply a site name")
        skipped = []
        name, uid, geometry, count = select_site(args.site.strip(), skipped)
        trend = TREND + uid
        meta.update(site=name, site_id=uid, sites_checked=count, grades_url=trend)
        if isinstance(geometry, dict) and geometry.get("type") == "Point":
            point = geometry.get("coordinates")
            if (isinstance(point, list) and len(point) == 2 and all(type(n) in (int, float) for n in point)
                    and -180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                meta.update(longitude=point[0], latitude=point[1])
        text = fetch(trend, 32000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        current = now.astimezone(ZoneInfo("Australia/Sydney")).year
        rows = history(text, current, skipped)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error) as exc:
        return error_envelope(6, f"Invalid Beachwatch data: {exc}", meta)
    latest = rows[0]["year"]
    years = {int(r["year"]) for r in rows}
    missing = sorted(set(range(min(years), max(years))) - years)
    graded = [row["year"] for row in rows if row["annual_grade"] is not None]
    meta.update(latest_data=latest, missing_years=missing, latest_graded_year=graded[0] if graded else None,
                partial=bool(missing) or len(graded) < len(rows), stale=not graded or int(graded[0]) < current - 1,
                paging_complete=True, returned=len(rows), notice=NOTICE)
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        meta["notice"] += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"NSW Beachwatch • {URL} • retrieved {meta['retrieved_at']}\n{meta['grades_url']}")
        print(f"{meta['site']} • {meta['returned']} rows • {meta['notice']}")
        if "latitude" in meta:
            print(f"Site latitude {meta['latitude']}, longitude {meta['longitude']}")
        if meta["latest_graded_year"] is None:
            print("No grades in the returned rows")
        elif meta["stale"]:
            print("Stale history • latest returned grade predates the previous year")
        if meta["missing_years"]:
            print("Gaps", *meta["missing_years"])
        for row in result["results"]:
            print(row["year"], row["annual_grade"] or f"No grade ({row['source_label']})")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
