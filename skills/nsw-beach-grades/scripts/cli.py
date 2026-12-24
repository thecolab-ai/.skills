#!/usr/bin/env python3
"""Read one NSW Beachwatch swimming site’s annual grade history."""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

URL = "https://api.beachwatch.nsw.gov.au/public/sites/geojson"
TREND = "https://api.beachwatch.nsw.gov.au/trend/annualgrade?id="
NOTICE = "Historical grades only. Missing years are unknown. No indication of current conditions."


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
    return nzfetch.fetch_text(url, allowed_hosts={"api.beachwatch.nsw.gov.au"},
                              timeout=18, max_bytes=size).lstrip("\ufeff")


def select_site(query):
    data = json.loads(fetch(URL, 1500000))
    if (set(data) != {"type", "features"} or data["type"] != "FeatureCollection"
            or not isinstance(data["features"], list) or not data["features"]):
        raise ValueError("Unexpected or empty site collection")
    sites = {}
    seen = set()
    for feature in data["features"]:
        props = feature["properties"]
        name, uid = props["siteName"], props["id"]
        if (not isinstance(name, str) or not name.strip() or name.casefold() in sites or uid in seen
                or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uid)):
            raise ValueError("Invalid or duplicate site")
        sites[name.casefold()] = (name, uid)
        seen.add(uid)
    key = plain(query)
    matches = [v for v in sites.values() if key == plain(v[0])]
    if not matches:
        matches = [v for v in sites.values() if key in plain(v[0])]
    if not matches:
        raise InputError("Unknown site in Beachwatch feed")
    if len(matches) > 1:
        raise InputError(f"{len(matches)} matches, specify one site. Examples include " +
                         ", ".join(sorted(n for n, _ in matches)[:6]))
    return (*matches[0], len(sites))


def history(text, current):
    if not text.endswith("\n"):
        raise ValueError("Missing or incomplete grade export")
    records = csv.reader(text.splitlines(), strict=True)
    if next(records, []) != ["Year", "Annual Grade"]:
        raise ValueError("Unexpected annual grade columns")
    grades = {}
    for year, grade in records:
        if not re.fullmatch(r"20\d\d", year) or year in grades or int(year) > current:
            raise ValueError("Invalid or repeated year")
        unavailable = grade in ("Not available", "Follow up")
        if not unavailable and grade not in ("Very Good", "Good", "Fair", "Poor", "Very Poor"):
            raise ValueError(f"Unknown grade label in {year}")
        grades[year] = dict(year=year, source_label=grade, annual_grade=None if unavailable else grade)
    if not grades:
        raise ValueError("No annual grades available")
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
        name, uid, count = select_site(args.site.strip())
        trend = TREND + uid
        meta.update(site=name, sites_checked=count, grades_url=trend)
        text = fetch(trend, 32000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        current = now.astimezone(ZoneInfo("Australia/Sydney")).year
        rows = history(text, current)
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
        print(f"{meta['site']} • all {meta['returned']} published rows • {NOTICE}")
        if meta["latest_graded_year"] is None:
            print("No grades available for this site")
        elif meta["stale"]:
            print("Stale history • no grade for the previous or current year")
        if meta["missing_years"]:
            print("Gaps", *meta["missing_years"])
        for row in result["results"]:
            print(row["year"], row["annual_grade"] or f"No grade ({row['source_label']})")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
