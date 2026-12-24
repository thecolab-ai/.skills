#!/usr/bin/env python3
"""Find one published weekly international arrivals count from Stats NZ."""
import argparse
import csv
from datetime import date, datetime, timedelta
import html
import io
import json
from pathlib import Path
import re
import sys
import time
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://www.stats.govt.nz"
PAGE = ROOT + "/indicators/international-travel-provisional/"
PREFIX = "/assets/Uploads/Provisional-international-travel-statistics/Provisional-international-travel-statistics-week-ended-"
OPTIONS = dict(allowed_hosts={"www.stats.govt.nz"}, timeout=25)
SERIES = {
    "visitors": ("VisitorArrivals", "Visitor", "Country_of_residence", "Length_of_stay"),
    "residents": ("ResidentArrivals", "NZ-resident traveller", "Main_country_visited", "Length_of_absence"),
}
NOTICE = ("Provisional arrivals, rounded to the nearest 10 and subject to revision. "
          "Totals may differ from sums. Unpublished combinations are unknown.")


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


def release(body, today):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete Stats NZ indicator page")
    raw, = re.findall(r'<div id="pageViewData" data-value="([^"]+)"', body)
    page = json.loads(html.unescape(raw))
    blocks = page["PageBlocks"]
    indicator, = [b for b in blocks if b["ClassName"] == "IndicatorBlock"]
    if page["Title"] != "International travel (provisional)" or indicator["Name"] != page["Title"]:
        raise ValueError("Wrong indicator page")
    updated, due = [datetime.strptime(indicator[k], "%d %B %Y").date()
                    for k in ("LastUpdatedDate", "NextUpdatedDate")]
    if updated > today or due < updated:
        raise ValueError("Future or inconsistent Stats NZ update")
    document, = [doc for block in blocks if block["ClassName"] == "DocumentBlock"
                 for doc in block["BlockDocuments"] if doc["DocumentLink"].startswith(PREFIX)]
    path = document["DocumentLink"]
    match = re.fullmatch(r"([0-9]{1,2}[A-Z][a-z]{2}[0-9]{4})\.zip", path[len(PREFIX):])
    if not match:
        raise ValueError("Unexpected weekly archive name")
    stamp = match[1]
    latest = datetime.strptime(stamp, "%d%b%Y").date()
    title = document["Title"].split(" – week ended ")
    if (len(title) != 2 or title[0] != "Provisional international travel statistics"
            or datetime.strptime(title[1], "%d %B %Y").date() != latest
            or latest.weekday() != 6 or latest > updated):
        raise ValueError("Inconsistent week ending date")
    return ROOT + path, stamp, latest, updated, due


def find_count(stream, series, latest, week, filters):
    _, passenger, country, duration = SERIES[series]
    columns = [country, "NZ_port", duration, "Travel_purpose"]
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ["Week_ended", "Sort_order", "Run_date", "Status", "Direction",
                              "Passenger_type", *columns, "Count"]:
        raise ValueError("Changed Stats NZ columns")
    expected = [latest.isoformat(), "P", "Arrival", passenger]
    prior = first = None
    result = []
    labels = [set() for _ in columns]
    seen = set()
    totals = ("Total",) * 4
    for i, row in enumerate(reader, 1):
        if (len(row) != 11 or row[1] != str(i) or row[2:6] != expected
                or not re.fullmatch(r"[0-9]*0", row[-1])):
            raise ValueError("Unexpected sort order, series, date or rounded count")
        if row[0] != prior:
            day = date.fromisoformat(row[0])
            if (day.isoformat() != row[0] or day.weekday() != 6
                    or (prior and (day != date.fromisoformat(prior) + timedelta(days=7) or totals not in seen))):
                raise ValueError("Missing or unordered weeks or totals")
            prior = row[0]
            first = first or prior
            seen.clear()
        key = tuple(row[6:10])
        if key in seen or not all(key):
            raise ValueError("Duplicate or incomplete weekly category")
        seen.add(key)
        if row[0] == week:
            for choices, value in zip(labels, key):
                choices.add(value)
            if tuple(plain(v) for v in key) == filters:
                result.append(dict(week_ended=week, passenger_type=passenger, direction="Arrival",
                              categories=dict(zip(columns, key)), arrivals=int(row[-1]), sort_order=i))
    if prior != latest.isoformat() or totals not in seen:
        raise ValueError("Missing last week or national total")
    if not first <= week <= prior:
        raise Invalid(f"Select a Sunday from {first} to {prior}")
    if not result:
        for column, choices, term in zip(columns, labels, filters):
            if term not in {plain(v) for v in choices}:
                raise Invalid(f"Unknown {column} for this week. Choose from " + ", ".join(sorted(choices)))
        raise Invalid("No published count for that combination. Count unknown.")
    return result, first, i


def read_archive(raw, stamp, series, latest, week, filters):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = {f"{v[0]} {stamp}.csv" for v in SERIES.values()}
        if len(archive.infolist()) != len(files) or set(archive.namelist()) != files:
            raise ValueError("Unexpected weekly archive contents")
        name = f"{SERIES[series][0]} {stamp}.csv"
        if archive.getinfo(name).file_size > 60_000_000:
            raise ValueError("Weekly file exceeds size limit")
        with archive.open(name) as member, io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
            return find_count(stream, series, latest, week, filters)


def run(argv):
    info = provenance(PAGE, "Stats NZ")
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=SERIES, metavar="SERIES", help="visitors or residents")
    parser.add_argument("--week", help="Sunday ending YYYY-MM-DD, default latest CSV week")
    for field in ("country", "port", "duration", "purpose"):
        parser.add_argument("--" + field, default="Total", help="published label, default Total")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = tuple(plain(v) for v in (args.country, args.port, args.duration, args.purpose))
        if not all(filters):
            raise Invalid("Use nonempty category labels")
        if args.week is not None:
            try:
                day = date.fromisoformat(args.week)
                if day.isoformat() != args.week or day.weekday() != 6:
                    raise ValueError
            except ValueError:
                raise Invalid("Use a Sunday week ending date YYYY-MM-DD") from None
        page = nzfetch.fetch_text(PAGE, max_bytes=500_000, **OPTIONS)
        today = nztime.now().date()
        url, stamp, latest, updated, due = release(page, today)
        week = args.week or latest.isoformat()
        info["source_url"] = url
        time.sleep(10)  # Stats NZ crawl delay between the page and the linked archive.
        raw, _, _ = nzfetch.fetch_bytes(url, max_bytes=10_000_000, **OPTIONS)
        result, first, count = read_archive(raw, stamp, args.series, latest, week, filters)
        info = provenance(url, "Stats NZ", licence="CC BY 4.0", latest_data=latest.isoformat())
        info.update(indicator=PAGE, updated=updated.isoformat(), next_update=due.isoformat(),
                    first_week=first, csv_rows=count, returned=len(result), total=len(result), paging_complete=True, notice=NOTICE)
        if today > due:
            info["notice"] += " Stale indicator. Stats NZ update overdue."
        return result_envelope(result, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error, zipfile.BadZipFile,
            RuntimeError, EOFError, OverflowError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify weekly travel statistics: {exc}", info)


def main(argv):
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print("Stats NZ |", meta["source_url"], "| retrieved", meta["retrieved_at"])
        print("Page updated", meta["updated"], "| latest week ended", meta["latest_data"])
        for row in out["results"]:
            print("Week ended", row["week_ended"], "|", row["passenger_type"], "arrivals", row["arrivals"])
            for key, value in row["categories"].items():
                print(key.replace("_", " "), value, sep=" | ")
        print(meta["notice"])
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
