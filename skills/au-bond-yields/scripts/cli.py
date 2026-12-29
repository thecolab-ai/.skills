#!/usr/bin/env python3
"""Read interpolated Australian government bond yields for research."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.rba.gov.au/statistics/tables/"
PUBLISHER = "Reserve Bank of Australia"
TERMS = "RBA Copyright and Disclaimer Notice §§3–5 https://www.rba.gov.au/copyright/"
TABLES = {"daily": "F2", "monthly": "F2.1"}
TENORS = (2, 3, 5, 10, 10)
NOTICE = ("RBA assessments for academic research. May lag or differ from market prices and may be revised. "
          "No benchmark status. Do not rely on these yields for regulatory or commercial purposes.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def rba_date(value):
    return datetime.strptime(value, "%d-%b-%Y").date()


def parse_table(text, kind, requested, today):
    daily = kind == "daily"
    table = TABLES[kind]
    rows = [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True) if r]
    if len(rows) < 11 or rows[0] != [table + " CAPITAL MARKET YIELDS – GOVERNMENT BONDS"]:
        raise ValueError(f"Incomplete or wrong table for {table}")
    headers = {r[0]: r[1:] for r in rows[1:9]}
    ids = ["FCMYGBAG" + part + ("D" if daily else "") for part in ("2", "3", "5", "10", "I")]
    titles = [f"Australian Government {n} year bond" for n in TENORS[:-1]] + ["Australian Government Indexed Bond"]
    descriptions = [f"Yields on Australian government bonds, interpolated, {n} years maturity" for n in TENORS]
    descriptions[-1] = descriptions[-1].replace("bonds", "indexed bonds")
    checks = {"Series ID": ids, "Title": titles, "Description": descriptions, "Source": ["RBA"] * 5,
              "Frequency": [kind.title()] * 5, "Type": ["Original"] * 5, "Units": ["Per cent per annum"] * 5}
    for key, values in checks.items():
        if headers.get(key) != values:
            raise ValueError(f"Unexpected {key} for {table}")
    publication, = set(map(rba_date, headers["Publication date"]))
    if len(headers["Publication date"]) != 5 or publication > today:
        raise ValueError(f"Missing or future publication date {publication}")
    observations = {}
    previous = None
    for stamp, *values in rows[9:]:
        day = rba_date(stamp)
        if (previous and previous >= day or day > publication or len(values) not in (0, 4, 5)
                or (not daily and (day + timedelta(days=1)).day != 1)
                or any(v and not re.fullmatch(r"-?\d{1,2}\.\d{3}", v) for v in values)):
            raise ValueError("Invalid yield or observation date")
        # Date-only rows and empty trailing columns occur in the official file.
        key = day.isoformat() if daily else day.strftime("%Y-%m")
        observations[key] = [v or None for v in values] + [None] * (5 - len(values))
        previous = day
    if (publication - previous).days > (7 if daily else 20):
        raise ValueError("Final observation too early for publication")
    latest = next(reversed(observations))
    selected = requested or latest
    if selected not in observations:
        raise InputError(f"No {table} row for {selected}. Last row {latest}.")
    yields = observations[selected]
    if not any(yields) and not requested:
        raise ValueError(f"No yields in the final {table} row {selected}")
    if not any(yields):
        raise InputError(f"No yields published in {table} row {selected}.")
    results = [dict(series_id=ids[i], maturity_years=n, indexed=i == 4, yield_percent_pa=yields[i])
               for i, n in enumerate(TENORS)]
    return results, dict(table=table, period=selected, latest_data=latest,
                         publication_date=publication.isoformat(), attribution=f"Source: RBA {publication.year}",
                         basis="Interpolated closing yields" if daily else "Monthly average of interpolated closing yields",
                         available=sum(v is not None for v in yields), returned=5, total=5,
                         partial=any(v is None for v in yields), warning=NOTICE + (" Warning: this RBA release may be out of date." if (today - publication).days > (18 if daily else 45) else ""),
                         period_count=len(observations), latest_row_age_days=(today - previous).days)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("frequency", choices=TABLES)
    parser.add_argument("period", nargs="?", help="YYYY-MM-DD for daily or YYYY-MM for monthly")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += "csv/" + TABLES[args.frequency].lower() + "-data.csv"
        if args.period is not None:
            day = args.period if args.frequency == "daily" else args.period + "-01"
            try:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError
            except ValueError:
                raise InputError("Expected YYYY-MM-DD for daily or YYYY-MM for monthly")
        text = nzfetch.fetch_text(url, timeout=12, max_bytes=1_000_000, allowed_hosts={"www.rba.gov.au"}, same_page=True)
        rows, notes = parse_table(text, args.frequency, args.period, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, PUBLISHER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, OverflowError, csv.Error) as exc:
        code, message = 6, f"Invalid RBA table: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=TERMS))


def main(argv):
    payload = lookup(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print("{table} | {period} | {basis} | {available} of {total} available".format(**meta))
        for row in payload["results"]:
            rate = row["yield_percent_pa"]
            print(row["series_id"], row["maturity_years"], "years", "indexed" if row["indexed"] else "nominal",
                  rate + "% p.a." if rate else "unknown")
        print("Last file row {latest_data} ({latest_row_age_days} days old) | published {publication_date}".format(**meta))
        print(meta["warning"])
        print("{attribution} | {source_url} | retrieved {retrieved_at}".format(**meta))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
