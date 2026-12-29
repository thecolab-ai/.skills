#!/usr/bin/env python3
"""Read the Milk Value Portal's weekly commodity milk value series."""
import argparse
import csv
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Dairy Products Federation"
PAGE = "https://milkvalue.com.au/australian-dairy-market/milk-values/"
ROOT = "https://milkvalue.com.au/wp-content/themes/adpf-mvm/graphs/"
CHART = ROOT + "js/NZ_Aus_CMV.js"
FEED = ROOT + "feeds/NZ_Aus_CMV.php"
SERIES = ["Oceania CMV", "Aust Wholesale CMV", "Avg of Oceania CMV", "Avg of Aust CMV"]
FIELDS = ["oceania", "australian_wholesale", "oceania_season_average", "australian_season_average"]
NOTE = ("Commodity indicators only. Farmgate prices unknown. Averages as displayed now, "
        "including for earlier weeks. For educational use and guidance only.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def today():
    return datetime.now(ZoneInfo("Australia/Melbourne")).date()


def fetch(url):
    return fetch_text(url, timeout=12, max_bytes=250_000, allowed_hosts={"milkvalue.com.au"})


def series():
    # The chart, rather than a CSV header, defines the units and order.
    script = fetch(CHART)
    if ("Weekly CMV using NZ & Aust Spot series (A$/kgms)" not in script
            or "/graphs/feeds/NZ_Aus_CMV.php" not in script
            or not re.search(r"firstRowAsNames:\s*false", script)
            or re.findall(r"\bname:\s*'([^']+)'", script) != SERIES):
        raise ValueError("Chart changed")
    # Keep one position per listed week. Never slide a window back past a bad row.
    weeks, rows, skipped = [], {}, []
    first = None
    for pos, line in enumerate(fetch(FEED).splitlines(), 1):
        stamp, _, amounts = line.partition(",")
        try:
            stamp, = next(csv.reader([stamp], strict=True))
            day = date.fromisoformat(stamp[:10])
            if stamp != day.isoformat() + " 00:00:00" or day.weekday() != 0:
                raise ValueError
        except (ValueError, csv.Error):
            # Only an interior bad date can be bounded by two verified Mondays.
            if first is None:
                raise ValueError("Missing first week")
            weeks.append(None)
            skipped.append(f"Row {pos}")
            continue
        first = first or day
        if day - first != timedelta(weeks=pos-1):
            raise ValueError("Missing or unexpected week")
        week = day.isoformat()
        weeks.append(week)
        try:
            values = next(csv.reader([amounts], strict=True))
            # float() accepts Python digit separators that are not feed numbers.
            if len(values) != len(FIELDS) or "_" in amounts:
                raise ValueError
            numbers = list(map(float, values))
            if not all(math.isfinite(x) and x > 0 for x in numbers):
                raise ValueError
        except (ValueError, csv.Error):
            skipped.append(week)
            continue
        rows[week] = dict(week=week, **dict(zip(FIELDS, numbers)))
    if not weeks or not weeks[-1] or date.fromisoformat(weeks[-1]) > today():
        raise ValueError("Empty feed or future week")
    return weeks, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--week", help="Monday YYYY-MM-DD ending the selection (default latest listed)")
    parser.add_argument("--weeks", type=int, default=1, help="1–52 observations including the selected week")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.weeks <= 52:
            raise Invalid("Supply 1 to 52 weeks")
        if args.week is not None:
            try:
                day = date.fromisoformat(args.week)
                if day.isoformat() != args.week or day.weekday() != 0:
                    raise ValueError
            except ValueError:
                raise Invalid("Supply an exact Monday YYYY-MM-DD") from None
        weeks, rows, skipped = series()
        latest = weeks[-1]
        end = args.week or latest
        index = (date.fromisoformat(end) - date.fromisoformat(weeks[0])).days // 7 + 1
        if index > len(weeks) or index < args.weeks:
            raise Invalid(f"Requested window unavailable. Published range {weeks[0]} to {latest}")
        selected = [rows[w] for w in weeks[index-args.weeks:index] if w in rows]
        note = NOTE
        stale = (today() - date.fromisoformat(latest)).days > 21
        if stale:
            note += " Stale feed. Latest listed Monday is over three weeks old. Current values unknown."
        if skipped:
            note += f" Skipped {len(skipped)} unreadable feed rows: " + ", ".join(skipped)
        meta = provenance(PAGE, OWNER, licence="Copyright Milk Value Portal", latest_data=latest)
        meta.update(feed_url=FEED, chart_url=CHART, units="AUD/kg milk solids", stale_feed=stale,
                    total_weeks=len(weeks), returned=len(selected), paging_complete=True, note=note,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not selected:
            return error_envelope(6, "No verified values in requested weeks. " + note, meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(PAGE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(PAGE, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, csv.Error):
        return error_envelope(6, "Missing, inconsistent or changed weekly CMV series", provenance(PAGE, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], PAGE, file=sys.stderr)
    else:
        print(OWNER, PAGE, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total_weeks"], "weeks, latest", m["latest_data"], m["units"])
        print(m["note"])
        print("Monday", *SERIES, sep=" | ")
        for row in data["results"]:
            print(row["week"], *(format(row[field], ".2f") for field in FIELDS), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
