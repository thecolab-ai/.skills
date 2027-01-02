#!/usr/bin/env python3
"""Look up New Zealand Unit (NZU) carbon prices from Theecanmole's public datasets."""
from datetime import datetime

from source import Invalid, Parser, fetch, iso_date, note_skipped, nztime, positive, rows, run

HOSTS = ("raw.githubusercontent.com",)
RAW = "https://raw.githubusercontent.com/theecanmole/"
SPOT = RAW + "nzu/master/spotprices.csv"
MONTHLY = RAW + "nzu/master/nzu-month-price.csv"
TRADES = RAW + "emstradepoint-new-zealand-emission-unit-prices/main/Tradesuniqueall.csv"
PUBLISHER = "Theecanmole (NZU price datasets)"
LICENCE = "ODC Public Domain Dedication and Licence 1.0 (PDDL)"
UNIT = "NZD per NZU"
STALE_DAYS = 45
SPOT_NOTE = "Secondary-market prices collected by a volunteer, not an official series and not a live quote."
MONTH_NOTE = "Means as published. The newest month may cover only part of the month."
TRADE_NOTE = "Trade times are as published. The file does not state a time zone."


def today():
    return nztime.now().date()


def past(day):
    if day > today():
        raise ValueError("dated in the future")
    return day


def dollars(text):
    value = float(text)
    if not 0 < value < 1000:
        raise ValueError(f"price {text!r} is out of range")
    return value


def read_spot(row):
    day = past(datetime.strptime(row["date"], "%Y-%m-%d").date())
    return {"date": day.isoformat(), "price": dollars(row["price"]), "unit": UNIT, "series": "spot"}


def read_month(row):
    # Each month is labelled with its 15th day, which can still be ahead of today.
    day = datetime.strptime(row["date"], "%Y-%m-%d").date()
    past(day.replace(day=1))
    return {"month": day.isoformat()[:7], "price": dollars(row["price"]), "unit": UNIT, "series": "monthly mean"}


def read_trade(row):
    when = datetime.strptime(row["Date...Time"], "%Y-%m-%d %H:%M:%S")
    past(when.date())
    quantity = int(row["Quantity"])
    if quantity <= 0 or not row["Trade.ID"].strip() or not row["Product"].strip():
        raise ValueError("incomplete trade")
    return {"traded_at": when.isoformat(sep=" "), "price": dollars(row["Unit.Price"]), "unit": UNIT,
            "quantity_nzu": quantity, "value_nzd": float(row["Value"]), "product": row["Product"],
            "delivery_date": row["Delivery.Date"], "off_market": bool(row["Off.Market.Trade"].strip()),
            "brokered": row["Broker"] == "Y", "trade_id": row["Trade.ID"], "series": "emsTradepoint trade"}


def load(url, columns, read, key):
    good, skipped = rows(fetch(url, HOSTS), columns, read)
    good.sort(key=lambda r: r[key])
    meta = {"source_url": url, "latest_data": good[-1][key], "notes": []}
    note_skipped(meta, skipped)
    return good, meta


def spot():
    good, meta = load(SPOT, ("date", "price"), read_spot, "date")
    meta["days_since_latest"] = (today() - datetime.fromisoformat(meta["latest_data"]).date()).days
    meta["notes"].append(SPOT_NOTE)
    if meta["days_since_latest"] > STALE_DAYS:
        meta["notes"].append(f"STALE: nothing recorded for {meta['days_since_latest']} days. "
                             "The market price may have moved.")
    return good, meta


def window(args, good, meta, key):
    """Records between --from and --to, newest kept when there are more than --limit."""
    first, last = (d.isoformat() if d else None for d in (args.start, args.end))
    if first and last and first > last:
        raise Invalid("--from is after --to")
    width = 7 if key == "month" else 10
    picked = [r for r in good if (not first or r[key][:width] >= first[:width])
              and (not last or r[key][:width] <= last[:width])]
    meta.update(coverage_from=good[0][key], total=len(picked), returned=min(len(picked), args.limit),
                truncated=len(picked) > args.limit)
    if meta["truncated"]:
        meta["notes"].append(f"Showing the newest {args.limit} of {len(picked)} records. Raise --limit for the rest.")
    if (last and last[:width] > good[-1][key][:width]) or (first and first[:width] > good[-1][key][:width]):
        meta["notes"].append(f"The source stops at {good[-1][key]}. Later dates are not covered yet.")
    if (first and first[:width] < good[0][key][:width]) or (last and last[:width] < good[0][key][:width]):
        meta["notes"].append(f"The source starts at {good[0][key]}. Earlier dates are not covered.")
    return picked[-args.limit:]


def answer(args):
    if args.command == "latest":
        good, meta = spot()
        return good[-1:], meta
    if args.command == "on":
        if args.date > today():
            raise Invalid(f"{args.date} is in the future. This skill has recorded prices only")
        good, meta = spot()
        day = args.date.isoformat()
        found = [dict(r, match="exact date") for r in good if r["date"] == day]
        meta["exact_match"] = bool(found)
        if not found:
            before = [r for r in good if r["date"] < day][-1:]
            after = [r for r in good if r["date"] > day][:1]
            found = [dict(r, match="last recorded before") for r in before]
            found += [dict(r, match="first recorded after") for r in after]
            meta["notes"].append(f"The source has no readable price for {day}. The nearest recorded dates are shown instead.")
            if not before:
                meta["notes"].append(f"The source starts at {good[0]['date']}.")
            if not after:
                meta["notes"].append(f"The source stops at {good[-1]['date']}.")
        return found, meta
    if args.command == "history":
        good, meta = spot()
        return window(args, good, meta, "date"), meta
    if args.command == "monthly":
        good, meta = load(MONTHLY, ("date", "price"), read_month, "month")
        meta["notes"].append(MONTH_NOTE)
        return window(args, good, meta, "month"), meta
    good, meta = load(TRADES, ("Trade.ID", "Date...Time", "Product", "Delivery.Date", "Quantity", "Unit.Price",
                               "Value", "Off.Market.Trade", "Broker"), read_trade, "traded_at")
    if args.product:
        known = sorted({r["product"] for r in good})
        if args.product not in known:
            raise Invalid(f"unknown product {args.product!r}. The file has: " + ", ".join(known))
        good = [r for r in good if r["product"] == args.product]
    meta["notes"].append(TRADE_NOTE)
    return window(args, good, meta, "traded_at"), meta


def show(args, results, meta):
    for r in results:
        when = r.get("date") or r.get("month") or r["traded_at"]
        extra = f"  ({r['match']})" if "match" in r else ""
        if "product" in r:
            extra = (f"  {r['quantity_nzu']:,} NZU  {r['product']}  delivery {r['delivery_date']}"
                     + ("  off-market" if r["off_market"] else ""))
        print(f"{when}  NZ${r['price']:.2f} per NZU  {r['series']}{extra}")
    if not results:
        print("No records in that period.")
    if "days_since_latest" in meta:
        print(f"Newest recorded price is {meta['days_since_latest']} days old.")


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {"latest": "newest recorded spot price", "on": "price on one date, or the nearest recorded dates",
                "history": "recorded spot prices over a period", "monthly": "published monthly mean prices",
                "trades": "individual emsTradepoint trades from February 2021"}
    for name, text in commands.items():
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        if name == "on":
            command.add_argument("date", type=iso_date, help="YYYY-MM-DD, New Zealand date")
        if name in ("history", "monthly", "trades"):
            command.add_argument("--from", dest="start", type=iso_date, help="first date, YYYY-MM-DD")
            command.add_argument("--to", dest="end", type=iso_date, help="last date, YYYY-MM-DD")
            command.add_argument("--limit", type=positive, default=60, help="newest records to return (default 60)")
        if name == "trades":
            command.add_argument("--product", help="exact product code, such as CP-NZU")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, SPOT, PUBLISHER, LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
