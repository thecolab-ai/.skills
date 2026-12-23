#!/usr/bin/env python3
"""Read daily Reserve Bank of Australia observations from F1 or F11.1."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.rba.gov.au/statistics/tables/"
PUBLISHER = "Reserve Bank of Australia"
TERMS = "RBA Copyright and Disclaimer Notice §§3–5 https://www.rba.gov.au/copyright/"
# Include only active series credited solely to the RBA.
CURRENCIES = {
    "CAD": "FXRCD", "CHF": "FXRSF", "CNY": "FXRCR", "EUR": "FXREUR",
    "GBP": "FXRUKPS", "HKD": "FXRHKD", "IDR": "FXRIR", "INR": "FXRIRE",
    "JPY": "FXRJY", "KRW": "FXRSKW", "MYR": "FXRMR", "NZD": "FXRNZD",
    "PGK": "FXRPNGK", "PHP": "FXRPHP", "SGD": "FXRSD", "THB": "FXRTB",
    "TWD": "FXRNTD", "VND": "FXRVD",
}
CASH = {"FIRMMCRTD": "Cash Rate Target", "FIRMMCRID": "Interbank Overnight Cash Rate"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def rba_date(value):
    return datetime.strptime(value, "%d-%b-%Y").date()


def parse_table(text, currency, requested, today):
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    table = "F11.1" if currency else "F1"
    if next(rows, [""])[0].split()[0] != table:
        raise ValueError(f"Expected RBA table {table}")
    headers = {}
    for row in rows:
        if not row:
            continue
        if row[0] in headers:
            raise ValueError("Duplicate CSV header")
        headers[row[0]] = row
        if row[0] == "Series ID":
            break
    ids = headers["Series ID"]
    series = {CURRENCIES[currency]: f"A$1={currency}"} if currency else CASH
    indices = []
    published = set()
    for code, title in series.items():
        if ids.count(code) != 1:
            raise ValueError(f"Missing or duplicate series {code}")
        i = ids.index(code)
        expected = {"Title": title, "Frequency": "Daily", "Source": "RBA",
                    "Type": "Indicative" if currency else "Original", "Units": currency or "Per cent"}
        for name, value in expected.items():
            if headers[name][i] != value:
                raise ValueError(f"Unexpected {name} for {code}")
        indices.append(i)
        published.add(rba_date(headers["Publication date"][i]))
    if len(published) != 1:
        raise ValueError("Different publication dates for the two cash rates")
    publication = published.pop()
    if not 0 <= (today - publication).days <= 7:
        raise ValueError(f"Stale or future RBA publication dated {publication}")

    observations = {}
    previous = None
    for row in rows:
        if not row:
            continue
        day = rba_date(row[0])
        if previous and day <= previous:
            raise ValueError("Overlapping or unordered RBA dates")
        previous = day
        # F1 omits unused trailing fields. Its last row can hold only an index.
        if len(row) > len(ids) or (currency and len(row) != len(ids)):
            raise ValueError(f"Unexpected column count on {day}")
        values = [row[i] for i in indices]
        if not any(values):
            if currency:
                continue  # Some currencies have gaps or a later start.
            if day == publication and row[ids.index("FIRMMCTRI")]:
                continue
        if any(not re.fullmatch(r"-?\d+(?:\.\d+)?", v) for v in values):
            raise ValueError(f"Missing or invalid rate on {day}")
        if currency and float(values[0]) <= 0:
            raise ValueError(f"Invalid exchange rate on {day}")
        observations[day] = values
    if not observations or previous != publication:
        raise ValueError("Missing observations or file ends before/after publication date")
    latest = max(observations)
    if (currency and latest != publication) or (today - latest).days > 7:
        raise ValueError(f"Missing or stale latest observation, last seen {latest}")
    day = requested or latest
    if day not in observations:
        raise InputError(f"No published observation for {day} in this file "
                         f"({min(observations)} to {latest}, gaps possible)")
    values = observations[day]
    record = {"date": day.isoformat()}
    if currency:
        record.update(currency=currency, indicative_rate=values[0], units=f"{currency} per AUD")
    else:
        record.update(cash_rate_target=values[0], interbank_overnight_cash_rate=values[1],
                      units="per cent per annum")
    info = dict(publication_date=publication.isoformat(), latest_data=latest.isoformat(),
                timezone="Australia/Sydney", series_ids=list(series), total=1, complete=True,
                attribution=f"Source: RBA {publication.year}")
    if latest != publication:
        info["note"] = f"F1 has no cash rate observations for {publication}."
    if currency:
        info["note"] = "The RBA cautions against regulatory or commercial reliance on these rates."
    return record, info


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cash = commands.add_parser("cash", help="target and interbank overnight cash rate")
    fx = commands.add_parser("fx", help="indicative units per Australian dollar")
    fx.add_argument("currency", type=str.upper, choices=sorted(CURRENCIES))
    for cmd in (cash, fx):
        cmd.add_argument("--date", metavar="YYYY-MM-DD", help="exact Sydney date (default latest)")
        cmd.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    url = BASE
    try:
        args = parser.parse_args(argv)
        currency = getattr(args, "currency", None)
        url += "csv/f11.1-data.csv" if currency else "csv/f1-data.csv"
        requested = None
        if args.date is not None:
            try:
                requested = date.fromisoformat(args.date)
                if requested.isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise InputError("Expected a valid YYYY-MM-DD date")
        text = nzfetch.fetch_text(url, timeout=10, max_bytes=2_000_000,
                                  allowed_hosts={"www.rba.gov.au"})
        record, info = parse_table(text, currency, requested, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope([record], {**provenance(url, PUBLISHER, licence=TERMS), **info})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, IndexError, csv.Error) as exc:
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
        meta, row = payload["meta"], payload["results"][0]
        if "currency" in row:
            rates = f"indicative {row['indicative_rate']}"
        else:
            rates = (f"target {row['cash_rate_target']}, interbank overnight "
                     f"{row['interbank_overnight_cash_rate']}")
        print(f"{row['date']} (Sydney)  {rates} {row['units']}")
        if "note" in meta:
            print(meta["note"])
        print(f"{meta['attribution']}  {meta['source_url']}\nPublished {meta['publication_date']}, "
              f"retrieved {meta['retrieved_at']}  |  1 of 1")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
