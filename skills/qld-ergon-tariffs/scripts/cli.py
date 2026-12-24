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
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Ergon Energy Retail"
URL = "https://www.ergon.com.au/retail/residential/tariffs-and-prices/residential-tariffs"
AEST = timezone(timedelta(hours=10))
CODE = r"[0-9]{2,3}[A-Z]?"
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
    require(body and len(body) + 1 == table.count("<tr") == table.count("</tr>"))
    for row in body:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != len(headers):
            yield []
            continue
        yield cells


def primary(cells):
    name, kind, terms, usage, fee = map(clean, cells)
    match = re.fullmatch(r"(?:.* \((" + CODE + r")\)|(" + CODE + r"))", name)
    require(match and kind in ("Flat rate", "Time of use", "Time of use demand") and re.fullmatch(PRICE + "/day", fee))
    code = match[1] or match[2]
    require(code != "14C" or kind == "Time of use demand")
    result = dict(tariff=code, name=name, tariff_type=kind, service_fee=fee)
    if kind != "Flat rate":
        require("Smart meter required" in terms)
        result["meter"] = "Smart meter required"
    if kind == "Time of use demand":
        demand = re.search(PRICE + r"/kW per day\s+(.+)", terms)
        require(demand and terms.count("$") == 1)
        result.update(demand_aud_per_kw_per_day=demand[1], demand_basis=demand[2])
    else:
        require("$" not in terms)
    bands = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", cells[3], re.S)]
    require(" ".join(bands) == usage)
    expected = ["All day"] if kind == "Flat rate" else ["Day", "Peak", "Night"]
    if code == "12F":
        expected = ["Solar Sharer period"] * 2 + expected
        thresholds = [re.search(r"(\d+(?:\.\d+)?)\s*kWh$", b) for b in bands[:2]]
        require(len(thresholds) == 2 and all(thresholds) and thresholds[0][1] == thresholds[1][1])
    require(len(bands) == len(expected))
    for label, band in zip(expected, bands):
        suffix = "" if kind == "Flat rate" else r" \((?:[1-9]|1[0-2])(?:[ap]m)?–(?:[1-9]|1[0-2])[ap]m\)"
        if label == "Solar Sharer period":
            suffix += r" (?i:up to|after) \d+(?:\.\d+)?\s*kWh"
        if code == "12D" and label == "Peak" and "/kWh" not in band:
            result["warning"] = "Peak amount has no unit printed. Verify its basis with Ergon."
        else:
            suffix = "/kWh" + suffix
        require(re.fullmatch(label + " " + PRICE + suffix, band))
    result["usage_rates"] = bands
    return result


def economy(cells):
    code, access, _, rate = map(clean, cells)
    require(re.fullmatch(CODE, code) and re.fullmatch(PRICE + "/kWh", rate)
            and re.fullmatch(r"At least \d+ hours/day \(switch off times vary\)", access))
    return dict(tariff=code, tariff_type="Economy", power_access=access, usage_rates=[rate],
                note="Controlled supply for specific appliances. Switch-off times vary. Service fee unknown.")


def parse(page, today):
    require("</html>" in page and "\ufffd" not in page)
    empty_page.no_next_page(page)
    tables = re.findall(r"<h3>Current rates from (\d+ [A-Za-z]+ \d{4})</h3>\s*"
                        r"(<table\b[^>]*>.*?</table>)", page, re.S)
    require(len(tables) == page.count("Current rates from") == 2 and tables[0][0] == tables[1][0])
    stamp = tables[0][0]
    require(clean(page).count("Rates from " + stamp + ". All prices include GST.") == 2)
    start = datetime.strptime(stamp, "%d %B %Y").date()
    warnings = []
    if start > today:
        warnings.append(f"Published rates start {start} and are not yet effective.")
    elif (today.year, today.month, today.day) >= (start.year + 1, start.month, start.day):
        warnings.append(f"Rates from {start} may be outdated. Current prices unknown.")
    prices, skipped = [], []
    for table, parser, headings in (
        (tables[0][1], primary, ["Tariff", "Tariff type", "Great for...", "Usage rates", "Service fee"]),
        (tables[1][1], economy, ["Tariff", "Power access", "Suited to", "Usage rates"]),
    ):
        for index, cells in enumerate(rows(table, headings), 1):
            try:
                prices.append(parser(cells))
            except ValueError:
                skipped.append(clean(cells[0]) if cells else f"{parser.__name__} row {index}")
    require(prices and len({r["tariff"] for r in prices}) == len(prices))
    if skipped:
        warnings.append(f"Skipped {len(skipped)} unreadable tariffs: {', '.join(skipped)}.")
    return start.isoformat(), prices, skipped, " ".join(warnings)


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--tariff", type=str.upper)
    parser.add_argument("--json", action="store_true", help="compact JSON")

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
        if args.tariff is not None and not re.fullmatch(CODE, args.tariff):
            return fail(2, "Expected a tariff code such as 11 or 12F")
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        page = nzfetch.fetch_text(URL, timeout=12, max_bytes=1_000_000, allowed_hosts=["www.ergon.com.au"], same_page=True)
        start, prices, skipped, warning = parse(page, datetime.now(AEST).date())
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, TypeError) as exc:
        return fail(6, str(exc))

    selected = [r for r in prices if not args.tariff or args.tariff == r["tariff"]]
    if not selected:
        return fail(6 if skipped else 2, f"No readable tariff {args.tariff}. {warning}")
    meta = provenance(URL, OWNER, latest_data=start)
    if warning:
        meta["warning"] = warning
    meta.update(total=len(prices) + len(skipped), partial=bool(skipped), returned=len(selected), paging_complete=True, scope=SCOPE,
                timezone="AEST (UTC+10)", currency="AUD", gst="included", rates_from=start)
    print(json.dumps(result_envelope(selected, meta), indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
