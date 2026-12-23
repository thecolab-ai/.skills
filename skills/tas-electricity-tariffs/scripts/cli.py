#!/usr/bin/env python3
"""Read common Tasmanian standing offer electricity prices and the regulated feed-in tariff."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Office of the Tasmanian Economic Regulator"
URL = "https://www.economicregulator.tas.gov.au/for-customers/current-regulated-prices"
CODES = ("31", "32", "41", "61", "93", "22", "23", "94", "FIT")
HEADERS = ["Tariff", "Description", "Daily supply charge (cents per day)", "Usage (cents per kWh)",
           "First 500kWh usage per quarter (cents per kWh)", "Usage in excess of 500kWh per quarter (cents per kWh)"]
NOTE_IDS = {"31": "2", "41": "3", "61": "3", "93": "4", "22": "5", "94": "6"}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def require(condition):
    if not condition:
        raise ValueError("Unexpected Tasmanian electricity rates, units or notes")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).replace("\u200b", "").split())


def cells(table):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    return [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in rows]


def rate(value):
    require(re.fullmatch(r"\d+\.\d+", value) and re.search("[1-9]", value))
    return value


def tariff(row, expected, notes):
    if expected in ("31", "22"):
        require(row.pop(0) == ("Residential" if expected == "31" else "Non-residential"))
    if expected == "93" and len(row) == 5:
        row.append("")
    code, description, supply, usage, lower, upper = row
    require(code == expected and description)
    result = dict(tariff=code, description=description, gst="included",
                  customer="residential" if code in CODES[:5] else "non-residential",
                  daily_supply_cents=rate(supply))
    if code in NOTE_IDS:
        key = NOTE_IDS[code]
        require(description.endswith("Note " + key))
        result["note"] = notes[key]
    if code == "22":
        require(not usage)
        result["cents_per_kwh"] = dict(first_500_kwh_per_quarter=rate(lower),
                                       above_500_kwh_per_quarter=rate(upper))
    else:
        require(not lower and not upper)
        if code in ("93", "94"):
            labels = ["Peak", "Off Peak"] if code == "93" else ["Peak", "Shoulder", "Off Peak"]
            match = re.fullmatch(" ".join(label + r": (\d+\.\d+)" for label in labels), usage)
            require(match)
            result["cents_per_kwh"] = {k: rate(v) for k, v in zip(labels, match.groups())}
            if code == "93":
                daylight = notes["4"].split("ADST:")[1]
                if "4pm-10pm" in daylight and "11am-5pm" in daylight:
                    result["warning"] = ("The printed daylight-saving peak and off-peak periods overlap "
                                         "4pm–5pm on weekdays. Applicable rate for that hour unknown.")
        else:
            result["cents_per_kwh"] = {"usage": rate(usage)}
    return result


def parse(page, today):
    require("</html>" in page and 'rel="next"' not in page and "\ufffd" not in page)
    parts = re.split(r"(<table\b[^>]*>.*?</table>)", page, flags=re.S)
    require(len(parts) == 7)
    year = today.year if today.month >= 7 else today.year - 1
    period = f"{year}-{str(year+1)[-2:]}"
    if not clean(parts[0]).endswith(f"{period} Standing Offer electricity prices (GST inclusive) Note 1"):
        raise ValueError(f"Expected {period} standing offer prices including GST")
    text = clean(parts[2])
    require(text.endswith(f"{period} Feed-in Tariff (FiT) Rates"))
    blocks = re.split(r"Notes? (?:2 and 3|[456]) ", text)
    require(len(blocks) == 5 and "most common tariffs only" in blocks[0])
    notes = dict(zip("3456", blocks[1:]))
    notes["2"] = notes["3"]
    notes["6"] = notes["6"].split(period)[0].strip()
    require("31, 41 and 61" in notes["3"] and "Tariff 22" in notes["5"])
    for key in ("3", "5"):
        require("no longer" in notes[key] and "new connections" in notes[key] and "may remain" in notes[key])
    for key, code in (("4", "93"), ("6", "94")):
        require(notes[key].startswith(f"Tariff {code} time periods: AEST:") and "ADST:" in notes[key]
                and notes[key].count("Mon-Fri") == (3 if key == "4" else 2) and notes[key].count("Sat-Sun") == 2)
    header, *rows = cells(parts[1])
    require(header == HEADERS and len(rows) == 8)
    results = [tariff(row, code, notes) for row, code in zip(rows, CODES)]
    label, unit, value = cells(parts[3])
    require(label == ["Regulated FiT Rate"] and len(value) == 1
            and unit == ["Cents per kWh (excluding GST) for energy exported to the grid"])
    results.append(dict(tariff="FIT", description=label[0], gst="excluded",
                        cents_per_kwh={"export": rate(value[0])}))
    return period, results


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--tariff", choices=CODES, type=str.upper)
    parser.add_argument("--json", action="store_true", help="compact JSON")

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        today = datetime.now(ZoneInfo("Australia/Hobart")).date()
        page = nzfetch.fetch_text(URL, timeout=14, allowed_hosts=["www.economicregulator.tas.gov.au"],
                                  max_bytes=1_000_000)
        period, rows = parse(page, today)
    except ZoneInfoNotFoundError:
        return fail(3, "Australia/Hobart timezone data required")
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, TypeError, IndexError) as exc:
        return fail(6, str(exc))

    selected = [r for r in rows if not args.tariff or args.tariff == r["tariff"]]
    meta = provenance(URL, OWNER, licence="Non-commercial use only unless separately permitted",
                      latest_data=period)
    meta.update(total=len(rows), returned=len(selected), paging_complete=True, currency="AUD",
                timezone="Australia/Hobart (AEST and daylight saving, printed ADST)",
                scope="Common tariffs only. No individual eligibility, bill or full price schedule.")
    print(json.dumps(result_envelope(selected, meta), indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
