#!/usr/bin/env python3
"""Read Queensland Long Paddock SOI values and monthly baseline comparisons."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.longpaddock.qld.gov.au/SeasonalClimateOutlook/SouthernOscillationIndex/"
URL = ROOT + "30DaySOIValues/Last30daysSOIindexValues.ribs"
MONTHLY = ROOT + "SOIDataFiles/MonthlySOI1887-1989Base.txt"
COMPARISON = ROOT + "SOIDataFiles/MonthlySOI1933-1992Base.txt"
BASES = {"1887-1989": (MONTHLY, 1991, 6), "1933-1992": (COMPARISON, 1999, 1)}
AEST = timezone(timedelta(hours=10))
CREDIT = "© The State of Queensland 2026, Long Paddock"
NOTICE = ("SOI is unitless, {base} base. Dates as published, no observation time supplied. "
          "No ENSO classification or forecast.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def baseline(text):
    return plain(text).replace(" ", "-")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def reading(text, low=-200, high=200):
    if not re.fullmatch(r"[+-]?[0-9]+\.[0-9]{2}", text) or not low <= float(text) <= high:
        raise ValueError("Invalid or missing measurement")
    return float(text)


def recent(text, today):
    lines = text.strip().splitlines()
    if (len(lines) != 35 or lines[0] != '<pre class="PreSmall">' or lines[-1] != "</pre>"
            or lines[1].split() != "Date Tahiti Darwin Daily** 30 day 90 day".split()
            or lines[2].split() != ["Av.SOI", "Av.SOI"] or set(lines[3]) != {"-"}):
        raise ValueError("Changed or incomplete rolling SOI table")
    rows, skipped = [], []
    # Anchor the fixed window at the final published date. Never assign
    # a measurement to a guessed date when its row label is unreadable.
    last_stamp, *_ = lines[-2].split()
    latest = datetime.strptime(last_stamp, "%d-%b-%Y").date()
    if latest > today:
        raise ValueError("Future rolling SOI table")
    for offset, line in enumerate(lines[4:-1]):
        expected = latest - timedelta(days=29 - offset)
        try:
            stamp, *values = line.split()
            day = datetime.strptime(stamp, "%d-%b-%Y").date()
        except ValueError:
            if offset == 0:
                raise ValueError("Invalid first date in rolling table")
            skipped.append(expected.isoformat())
            continue
        if day != expected:
            raise ValueError("Gap or duplicate date in rolling table")
        try:
            tahiti, darwin, daily, avg30, avg90 = values
            rows.append(dict(date=day.isoformat(), tahiti_hpa=reading(tahiti, 800, 1150),
                             darwin_hpa=reading(darwin, 800, 1150), daily_contributor=reading(daily),
                             soi_30_day=reading(avg30), soi_90_day=reading(avg90)))
        except ValueError:
            skipped.append(day.isoformat())
    return rows, skipped, latest.isoformat()


def monthly(text, today, first_year, first_month):
    lines = text.strip().splitlines()
    if len(lines) < 2 or lines[0].split() != ["Year", "Month", "SOI"]:
        raise ValueError("Missing or changed monthly table")
    rows, skipped = [], []
    for offset, line in enumerate(lines[1:]):
        index = 12 * first_year + first_month + offset
        year, month = divmod(index - 1, 12)
        stamp = f"{year}-{month + 1:02d}"
        fields = line.split()
        if (len(fields) < 2 or not re.fullmatch(r"[0-9]{4}", fields[0])
                or not re.fullmatch(r"[0-9]{1,2}", fields[1])):
            # Only interior damage is bounded by the surrounding dated rows.
            if offset == 0 or offset == len(lines) - 2:
                raise ValueError("Invalid monthly date")
            skipped.append(stamp)
            continue
        if int(fields[0]) != year or int(fields[1]) != month + 1:
            raise ValueError("Gap or duplicate in monthly series")
        values = fields[2:]
        try:
            value, = values
            rows.append(dict(date=stamp, monthly_soi=reading(value)))
        except ValueError:
            skipped.append(stamp)
    if index > today.year * 12 + today.month:
        raise ValueError("Future monthly SOI file")
    return rows, skipped, stamp


def read_text(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                      allowed_hosts={"data.longpaddock.qld.gov.au"}, timeout=15, max_bytes=50000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Redirect changed the requested page or filters")
    return raw.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="monthly series for one year instead of the latest 30 dates")
    parser.add_argument("--base", type=baseline, choices=BASES, default="1887-1989",
                        help="climatic base period (1933-1992 requires --year)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, CREDIT, licence="CC BY 4.0 unless otherwise noted")
    try:
        args = parser.parse_args(argv)
        url, first_year, first_month = BASES[args.base]
        meta["baseline"] = args.base
        if args.year is not None:
            meta["source_url"] = url
            if not first_year <= args.year <= datetime.now(AEST).year:
                raise InvalidInput(f"Choose a year from {first_year} through this year for this baseline")
        elif url != MONTHLY:
            raise InvalidInput("The comparison baseline requires --year")
        text = read_text(meta["source_url"])
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        today = now.astimezone(AEST).date()
        if args.year is None:
            source, skipped, latest = recent(text, today)
            rows = source
        else:
            source, skipped, latest = monthly(text, today, first_year, first_month)
            rows = [r for r in source if r["date"].startswith(f"{args.year}-")]
            published = {r["date"] for r in rows}.union(skipped)
            meta["months_not_listed"] = [m for m in range(1, 13) if f"{args.year}-{m:02d}" not in published]
        meta.update(skipped_count=len(skipped), skipped=skipped, latest_data=latest,
                    source_total=len(source) + len(skipped))
        warning = f" Skipped {len(skipped)} invalid readings ({', '.join(skipped)})." if skipped else ""
        if not source or (not rows and any(d.startswith(f"{args.year}-") for d in skipped)):
            raise ValueError("No usable readings for the requested period." + warning)
        if not rows:
            raise InvalidInput("No published months in that year")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid SOI source: {exc}", meta)
    latest_usable = source[-1]["date"]
    if args.year is None:
        old = (today - datetime.fromisoformat(latest_usable).date()).days > 3
    else:
        year, month = map(int, latest_usable.split("-"))
        old = (today.year - year) * 12 + today.month - month > 2
    if old:
        warning += f" Readings may be stale. Latest usable date in the file is {latest_usable}."
    notice = NOTICE.format(base=args.base.replace("-", "–"))
    if args.year is None:
        notice += " Preliminary. Daily values are contributions to the index."
    meta.update(returned=len(rows), paging_complete=True, notice=notice + warning)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{CREDIT} • {meta['licence']} • {meta['source_url']} • retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['source_total']} records through {meta['latest_data']}. {meta['notice']}")
        if meta.get("months_not_listed"):
            print("Months outside published series:", *meta["months_not_listed"])
        if result["results"]:
            print(*result["results"][0])
        for row in result["results"]:
            print(*row.values())
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
