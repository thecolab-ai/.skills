#!/usr/bin/env python3
"""Read a season of Water Partners permanent trade history."""
import argparse
from datetime import date, datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "traderoom.waterpartners.org.au"
URL = f"https://{HOST}/permanenttrade/previoushistory?Adjustment="
OWNER = "Water Partners"
LICENCE = "© Water Partners. All rights reserved."
HEADER = ["Date", "From", "To", "Volume (ML)", "Water Share $/ML", "Allocation Vol (ML)", "Allocation $/ML"]
NUMBER = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?"


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def amount(cell, prefix=""):
    if not re.fullmatch(re.escape(prefix) + NUMBER, cell):
        raise ValueError("Unrecognised price or volume")
    return Decimal(cell[len(prefix):].replace(",", ""))


def cells(row):
    return [" ".join(html.unescape(" ".join(cell.itertext())).split()) for cell in row]


def parse(page, previous, today):
    year = today.year + (today.month >= 7) - previous
    start, end = date(year - 1, 7, 1), date(year, 6, 30)
    heading = f"History of Permanent Trades - Season {year % 100}, 1/7/{start.year % 100} - 30/6/{year % 100}"
    if re.findall(r"<h1\b[^>]*>\s*([^<]+?)\s*</h1>", page) != [heading]:
        raise ValueError("Stale or unexpected season heading")
    tables = re.findall(r'<table id="historicalTrades".*?</table>', page, re.S)
    if len(tables) != 1 or "</html>" not in page or re.search(r"serverSide\s*:\s*true", page):
        raise ValueError("Missing or incomplete trade history")
    empty_page.no_next_page(page)
    # Only the isolated table is XHTML-like. Protect literal ampersands in district labels.
    table = ET.fromstring(tables[0].replace("&", "&amp;").replace("<br>", "<br/>"))
    if ([e.tag for e in table] != ["thead", "tbody", "tfoot"] or len(table[0]) != 1
            or cells(table[0][0]) != HEADER or len(table[2]) != 1):
        raise ValueError("Unexpected history columns")
    foot = cells(table[2][0])
    if len(foot) != 7:
        raise ValueError("Missing season totals")
    total = amount(foot[3], "Total (ML) ")
    allocation = amount(foot[5], "Total Allocation (ML) ")
    rows, skipped = [], []
    sum_volume = sum_allocation = Decimal(0)
    for i, row in enumerate(table[1], 1):
        values = cells(row)
        try:
            stamp, origin, destination, volume, price, included, rate = values
            day = datetime.strptime(stamp, "%d/%m/%Y").date()
            if not start <= day <= min(end, today):
                raise ValueError("Trade date outside season or in future")
            if row.tag != "tr" or not origin or not destination:
                raise ValueError("Missing trade or zone")
            ml, other = amount(volume), amount(included)
            unit_price, unit_rate = amount(price, "$"), amount(rate, "$")
        except ValueError as exc:
            skipped.append(dict(row=i, date=values[0] if values else None, reason=str(exc)))
            continue
        rows.append(dict(date=day.isoformat(), origin=origin, destination=destination,
                         volume_ml=str(ml), water_share_aud_per_ml=str(unit_price),
                         allocation_ml=str(other), allocation_aud_per_ml=str(unit_rate)))
        sum_volume += ml
        sum_allocation += other
    if not rows and (len(table[1]) or total or allocation):
        raise ValueError("No verifiable trades in season")
    if not rows:
        empty_page.check(page, region=tables[0])
        empty_page.no_failure(page)
    difference = total != sum_volume or allocation != sum_allocation
    # Published volumes are rounded to one decimal, so a small footer difference is not a missing row.
    rounding = Decimal("0.05") * len(rows)
    unread = bool(skipped) or max(abs(total - sum_volume), abs(allocation - sum_allocation)) > rounding
    info = dict(season_start=start.isoformat(), season_end=end.isoformat(),
                season_total_ml=str(total), season_allocation_ml=str(allocation),
                total=len(table[1]), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or difference), paging_complete=True,
                totals_match_rows=not difference)
    return rows, unread, info


def in_zone(row, zone):
    return any(re.search(r"\bZone\s+" + re.escape(zone) + r"(?=\s|$)", row[k], re.I)
               for k in ("origin", "destination"))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--season", choices=["current", "previous"], default="current")
    parser.add_argument("--zone", type=str.upper, help="Zone code at either end of the trade, e.g. 1A")
    parser.add_argument("--json", action="store_true")
    url = URL + "0"
    try:
        args = parser.parse_args(argv)
        if args.zone is not None and not re.fullmatch("[0-9]+[A-Z]?", args.zone):
            raise InputError("Expected zone code such as 1A")
        previous = int(args.season == "previous")
        url = URL + str(previous)
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000, same_page=True)
        rows, unread, info = parse(page, previous, datetime.now(ZoneInfo("Australia/Melbourne")).date())
        selected = [r for r in rows if not args.zone or in_zone(r, args.zone)]
        if rows and not selected:
            if unread:
                raise ValueError("no readable trade matches the zone, but the history is only partly readable")
            raise InputError("No matching zone in verified trades")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=max((r["date"] for r in rows), default=None))
        meta.update(**info, matched=len(selected), zone=args.zone,
                    notice="Permanent history only. Product and reliability unspecified. Season totals cover all zones.")
        if not rows:
            meta["notice"] += " No trades listed this season. Unpublished trades are unknown."
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify trade history: {exc}", provenance(url, OWNER))


def main():
    data = run(sys.argv[1:])
    meta = data["meta"]
    if "--json" in sys.argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(meta["season_start"], "to", meta["season_end"], "—", meta["notice"])
        print(meta["matched"], "of", meta["total"], "rows. All table pages read.")
        print("Season total", meta["season_total_ml"], "ML, allocation", meta["season_allocation_ml"], "ML")
        if meta["partial"]:
            print("Partial. Skipped rows:", meta["skipped"], "Totals match read rows:", meta["totals_match_rows"])
        for r in data["results"]:
            print(r["date"], r["origin"], "→", r["destination"], r["volume_ml"], "ML at AUD",
                  r["water_share_aud_per_ml"], "/ML, allocation", r["allocation_ml"], "ML at AUD",
                  r["allocation_aud_per_ml"], "/ML")
        print(meta["source_url"], "retrieved", meta["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
