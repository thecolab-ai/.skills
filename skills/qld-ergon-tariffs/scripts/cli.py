#!/usr/bin/env python3
"""Read current residential tariff tables from Ergon Energy Retail in regional Queensland."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Ergon Energy Retail"
URL = "https://www.ergon.com.au/retail/residential/tariffs-and-prices/residential-tariffs"
AEST = timezone(timedelta(hours=10))
PRIMARY = ("11", "12D", "12E", "12F", "14C")
ECONOMY = ("31", "33")
PRICE = r"\$(\d+\.\d+)"
SCOPE = ("Published household rates for regional Queensland. Availability, eligibility, "
         "total costs and charges outside these tables unknown.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def require(condition):
    if not condition:
        raise ValueError("Incomplete or changed Ergon residential tariff tables")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def rows(table, headers):
    head, *body = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require([clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)] == headers)
    for row in body:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        require(len(cells) == len(headers))
        yield cells


def primary(cells):
    name, kind, terms, usage, fee = map(clean, cells)
    code = {"Solar Soaker (12E)": "12E", "Solar Sharer (12F)": "12F"}.get(name, name)
    expected_type = {"11": "Flat rate", "14C": "Time of use demand"}.get(code, "Time of use")
    require(code in PRIMARY and kind == expected_type and re.fullmatch(PRICE + "/day", fee))
    result = dict(tariff=code, name=name, tariff_type=kind, service_fee=fee)
    if code != "11":
        require("Smart meter required" in terms)
        result["meter"] = "Smart meter required"
    if code == "14C":
        demand = re.search(r"Peak demand charge - " + PRICE + r"/kW per day", terms)
        require(demand and "highest 30-minute usage during 4–9pm over the month" in terms)
        result.update(demand_aud_per_kw_per_day=demand[1],
                      demand_basis="Highest 30-minute usage during 4–9pm over the month")
    else:
        require("$" not in terms)
    bands = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", cells[3], re.S)]
    require(" ".join(bands) == usage)
    expected = ["All day"] if code == "11" else ["Day", "Peak", "Night"]
    if code == "12F":
        expected = ["Solar Sharer period"] * 2 + expected
        require(len(bands) == 5 and bands[0].endswith("up to 24kWh") and bands[1].endswith("After 24kWh"))
    require(len(bands) == len(expected))
    for label, band in zip(expected, bands):
        suffix = "" if code == "11" else r" \((?:[1-9]|1[0-2])(?:[ap]m)?–(?:[1-9]|1[0-2])[ap]m\)"
        if label == "Solar Sharer period":
            suffix += r" (?:up to|After) 24kWh"
        if code == "12D" and label == "Peak" and "/kWh" not in band:
            result["warning"] = "Peak amount has no unit printed. Verify its basis with Ergon."
        else:
            suffix = "/kWh" + suffix
        require(re.fullmatch(label + " " + PRICE + suffix, band))
    result["usage_rates"] = bands
    return result


def economy(cells):
    code, access, _, rate = map(clean, cells)
    require(code in ECONOMY and re.fullmatch(PRICE + "/kWh", rate)
            and re.fullmatch(r"At least \d+ hours/day \(switch off times vary\)", access))
    return dict(tariff=code, tariff_type="Economy", power_access=access, usage_rates=[rate],
                note="Controlled supply for specific appliances. Switch-off times vary. Service fee unknown.")


def parse(page, today):
    require("</html>" in page and 'rel="next"' not in page and "\ufffd" not in page)
    tables = re.findall(r"<h3>Current rates from (\d+ [A-Za-z]+ \d{4})</h3>\s*"
                        r"(<table\b[^>]*>.*?</table>)", page, re.S)
    require(len(tables) == page.count("Current rates from") == 2 and tables[0][0] == tables[1][0])
    stamp = tables[0][0]
    require(clean(page).count("Rates from " + stamp + ". All prices include GST.") == 2)
    start = datetime.strptime(stamp, "%d %B %Y").date()
    if start > today or today >= start.replace(year=start.year + 1):
        raise ValueError(f"Unknown current pricing, published start {start} is future or stale")
    prices = [primary(row) for row in rows(tables[0][1],
              ["Tariff", "Tariff type", "Great for...", "Usage rates", "Service fee"])]
    prices.extend(economy(row) for row in rows(tables[1][1],
                  ["Tariff", "Power access", "Suited to", "Usage rates"]))
    require(sorted(r["tariff"] for r in prices) == sorted(PRIMARY + ECONOMY))
    return start.isoformat(), prices


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--tariff", choices=PRIMARY + ECONOMY, type=str.upper)
    parser.add_argument("--json", action="store_true", help="compact JSON")

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        page = nzfetch.fetch_text(URL, timeout=12, max_bytes=1_000_000, allowed_hosts=["www.ergon.com.au"])
        start, prices = parse(page, datetime.now(AEST).date())
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, TypeError) as exc:
        return fail(6, str(exc))

    selected = [r for r in prices if not args.tariff or args.tariff == r["tariff"]]
    meta = provenance(URL, OWNER, latest_data=start)
    meta.update(total=len(prices), returned=len(selected), paging_complete=True, scope=SCOPE,
                timezone="AEST (UTC+10)", currency="AUD", gst="included", rates_from=start)
    print(json.dumps(result_envelope(selected, meta), indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
