#!/usr/bin/env python3
"""Look up ATO business fuel tax credit rates for the date of acquisition."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = ("https://www.ato.gov.au/businesses-and-organisations/income-deductions-and-concessions/"
        "incentives-and-concessions/fuel-schemes/fuel-tax-credits-business/rates-business/")
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
HEADERS = ["Eligible fuel type", "Used in heavy vehicles for travelling on public roads (see note 1)",
           "All other business uses (including to power auxiliary equipment of a heavy vehicle) (see note 2)"]
FUELS = {
    "liquid": "Liquid fuels – for example, diesel or petrol",
    "blend": "Blended fuels: B5, B20, E10",
    "e85": "Blended fuel: E85",
    "lpg": "Liquefied petroleum gas (LPG) (duty paid)",
    "gas": "Liquefied natural gas (LNG) or compressed natural gas (CNG) (duty paid)",
    "b100": "B100",
}
RATE = r"(?:0|[1-9][0-9]?)(?:\.[0-9]{1,3})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", fragment)).split())


def table_rows(table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != 7 or len(rows) != table.count("<tr"):
        raise ValueError("Incomplete ATO table")
    result = []
    for i, row in enumerate(rows):
        tag = "th" if i == 0 else "td"
        cells = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)
        if len(cells) != 3 or row.count("<t") != 3:
            raise ValueError("Unexpected columns")
        result.append([clean(c) for c in cells])
    return result


def period(caption, number):
    prefix = f"Table {number}: Rates for fuel acquired from "
    if not caption.startswith(prefix):
        raise ValueError("Unexpected table caption")
    start, _, end = caption[len(prefix):].partition(" to ")
    if len(start.split()) == 2 and end:
        start += " " + end.split()[-1]
    first = datetime.strptime(start, "%d %B %Y").date()
    last = datetime.strptime(end, "%d %B %Y").date() if end else None
    return first, last


def read_rates(table, notes):
    headers, *rows = table_rows(table)
    if headers != HEADERS:
        raise ValueError("Changed fuel credit columns")
    results = []
    for (code, fuel), (name, heavy, other) in zip(FUELS.items(), rows, strict=True):
        unit = "cents per kilogram" if code == "gas" else "cents per litre"
        if name != f"{fuel} Unit: {unit}":
            raise ValueError("Changed fuel type or unit")
        rate = re.fullmatch(rf"({RATE}) ?\(see note ([3-9])\)", heavy)
        if not rate or rate[2] not in notes or not re.fullmatch(RATE, other):
            raise ValueError("Missing or unexpected rate or note")
        results.append(dict(code=code, fuel=fuel, unit="AUD " + unit, heavy_public_roads=rate[1],
                            road_note=rate[2], other_business=other))
    return results


def parse_page(page, year, acquired, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (clean(title) != f"From 1 July {year} to 30 June {year+1}" or updated > today
            or not page.rstrip().endswith("</html>") or 'rel="next"' in page):
        raise ValueError("Unexpected page title, date or pagination")
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if len(tables) != page.count("<table") or len(tables) < 2:
        raise ValueError("Missing or truncated rate tables")
    footer = page.rsplit("</table>", 1)[1].split("</section>")[0]
    content = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", footer)).split())
    parts = re.split(r"Note ([1-9])\s*:\s*", content)
    notes = dict(zip(parts[1::2], parts[2::2], strict=True))
    if (parts[0] or len(parts) != 2 * len(notes) + 1 or not {"1", "2"} <= notes.keys()
            or any(not v.strip().endswith(".") for v in notes.values())):
        raise ValueError("Incomplete rate notes")
    final = date(year + 1, 6, 30)
    expected = final
    selected = None
    for i, table in enumerate(tables, 1):
        caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
        first, last = period(clean(caption), i)
        if (first > expected or (last != expected and not (i == 1 and last is None and today <= final))):
            raise ValueError("Overlapping, expired or missing rate periods")
        rows = read_rates(table, notes)
        if first <= acquired <= expected:
            selected = rows, dict(latest_data=updated.isoformat(), caption=clean(caption),
                                  acquisition_date=acquired.isoformat(), effective_from=first.isoformat(),
                                  effective_to=last.isoformat() if last else None, columns=HEADERS[1:])
        expected = first - timedelta(days=1)
    if expected != date(year, 6, 30) or selected is None:
        raise ValueError("Incomplete financial year coverage")
    return selected[0], selected[1], notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("acquired", help="Australian acquisition date YYYY-MM-DD")
    parser.add_argument("--fuel", choices=FUELS, type=str.lower)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        try:
            acquired = date.fromisoformat(args.acquired)
        except ValueError as exc:
            raise InputError("Supply the acquisition date as YYYY-MM-DD") from exc
        year = acquired.year - int(acquired.month < 7)
        if year not in (2025, 2026) or acquired > today or acquired.isoformat() != args.acquired:
            raise InputError("Use YYYY-MM-DD in 2025-26 or 2026-27 through today in Sydney")
        url += f"from-1-july-{year}-to-30-june-{year+1}"
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, meta, notes = parse_page(page, year, acquired, today)
        selected = [r for r in rows if args.fuel is None or r["code"] == args.fuel]
        if meta["effective_to"] is None:
            meta["warning"] = "No end date printed. Later rate changes unknown. Check the page update date."
        refs = {"1", "2"} | {r["road_note"] for r in selected}
        meta.update(notes={k: notes[k].strip() for k in sorted(refs)}, total=len(rows),
                    returned=len(selected), complete=True)
        return result_envelope(selected, dict(provenance(url, OWNER, licence=TERMS), **meta))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO fuel rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO | acquired {acquisition_date} | {caption} | {returned}/{total} fuels".format(**info))
        if "warning" in info:
            print(info["warning"])
        print(" | ".join(info["columns"]))
        for row in data["results"]:
            print("{fuel} | {unit} | {heavy_public_roads} (note {road_note}) | {other_business}".format(**row))
        for key, text in info["notes"].items():
            print("Note", key, text)
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
