#!/usr/bin/env python3
"""Read one dated Western Australian FuelWatch suburb price feed."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.fuelwatch.wa.gov.au"
HOME = "https://www.fuelwatch.wa.gov.au/"
RSS = HOME + "fuelwatch/fuelWatchRSS"
LICENCE = "Acknowledge FuelWatch and link to " + HOME
AWST = timezone(timedelta(hours=8))
PRODUCTS = {"ulp": 1, "premium": 2, "diesel": 4, "lpg": 5, "98": 6, "e85": 10, "brand-diesel": 11}
DAYS = {"yesterday": -1, "today": 0, "tomorrow": 1}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parse_prices(xml, suburb, exact, expected):
    if "<!DOCTYPE" in xml or "\ufffd" in xml:
        raise ValueError("Unexpected RSS encoding or document type")
    root = ET.fromstring(xml)
    channel = root.find("channel")
    if root.tag != "rss" or channel is None or channel.findtext("link") != HOME:
        raise ValueError("Expected a FuelWatch RSS channel")
    heading = channel.findtext("description", "")
    if heading.casefold() != f"{expected:%d/%m/%Y} - {suburb}".casefold():
        raise ValueError(f"Feed does not match {suburb} on {expected}, prices unknown")
    rows = []
    for item in channel.findall("item"):
        def field(name):
            value = item.findtext(name)
            if value is None or (not value.strip() and name != "restrictions"):
                raise ValueError(f"Missing FuelWatch field {name}")
            return value.strip()

        price = field("price")
        if not re.fullmatch(r"[0-9]+(\.[0-9])?", price) or not 0 < float(price) < 1000:
            raise ValueError("Invalid cents per litre")
        if field("date") != expected.isoformat():
            raise ValueError(f"Unexpected station date, expected {expected}")
        if exact and field("location").casefold() != suburb.casefold():
            raise ValueError("Station outside requested suburb")
        rows.append(dict(station=field("trading-name"), suburb=field("location"),
                         address=field("address"), date=field("date"),
                         cents_per_litre=float(price), restrictions=field("restrictions")))
    if not rows:
        raise LookupError("No posted prices returned. Check the WA suburb, fuel and day. Coverage unknown.")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = RSS

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, "FuelWatch"), retry_after=retry)))
        else:
            print(f"FuelWatch error {code} - {message}", file=sys.stderr)
        return code

    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("suburb", help="WA suburb or town")
    parser.add_argument("--fuel", choices=PRODUCTS, default="ulp")
    parser.add_argument("--day", choices=DAYS, default="today", help="WA calendar date (AWST)")
    parser.add_argument("--exact", action="store_true", help="exclude surrounding suburbs")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        suburb = " ".join(args.suburb.split())
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,79}", suburb):
            raise ValueError("Enter one WA suburb or town name")
    except ValueError as exc:
        return fail(2, str(exc))

    url += "?" + urlencode(dict(Product=PRODUCTS[args.fuel], Suburb=suburb, Day=args.day,
                                Surrounding="no" if args.exact else "yes"))
    now = datetime.now(AWST)
    if args.day == "tomorrow" and now.time() < time(14, 30):
        return fail(5, "Tomorrow's prices are only published after 14:30 AWST")
    try:
        xml = nzfetch.fetch_text(url, timeout=10, allowed_hosts=[HOST], max_bytes=500_000)
        expected = datetime.now(AWST).date() + timedelta(days=DAYS[args.day])
        rows = parse_prices(xml, suburb, args.exact, expected)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except LookupError as exc:
        return fail(2, str(exc))
    except (ValueError, ET.ParseError) as exc:
        return fail(6, str(exc))

    meta = provenance(url, "FuelWatch", licence=LICENCE, latest_data=rows[0]["date"])
    meta.update(fuel=args.fuel, price_start_awst=f"{expected}T06:00:00+08:00",
                feed_count=len(rows), paging="single limited RSS feed", partial=True)
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"FuelWatch {HOME}  |  {args.fuel} from {expected} 06:00 AWST")
        print(f"{len(rows)} posted prices (limited RSS feed)  |  retrieved {meta['retrieved_at']}")
        for row in rows:
            print(f"{row['cents_per_litre']:.1f} c/L  {row['station']}  "
                  f"{row['address']}, {row['suburb']}  {row['restrictions']}".rstrip())
        print(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
