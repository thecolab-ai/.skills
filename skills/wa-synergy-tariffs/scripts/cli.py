#!/usr/bin/env python3
"""Read one Synergy home plan's advertised WA electricity rates."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.synergy.net.au"
BASE = f"https://{HOST}/Your-home/Energy-plans/"
PLANS = {
    "a1": ("Home-Plan-A1", "Home Plan A1", ["Electricity charge"]),
    "midday": ("Midday-Saver", "Midday Saver", [
        "Everyday Super Off Peak electricity charge", "Peak electricity charge",
        "Everyday Off-peak electricity charge"]),
    "ev": ("Electric-Vehicle-Add-On", "Electric Vehicle Add On", [
        "Standard home electricity charge", "Super Off Peak electricity charge",
        "Overnight electricity charge", "Everyday EV off peak electricity charge"]),
    "k1": ("Home-Business-Plan-K1-Resi", "Home Business Plan (K1)", [
        "Electricity charge - first 20 units per day", "Electricity charge - next 20 - 1,650 units per day",
        "Electricity charge - more than 1,650 units per day"]),
}
NOTICE = ("Advertised rates only. Other fees or meter requirements may apply. "
          "Eligibility, discounts and any additional-home rates unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def schedule(tables, plan):
    if plan not in ("midday", "ev"):
        return {}
    expected = {"Super Off Peak", "Peak", "Off Peak"}
    if plan == "ev":
        expected.add("Overnight")
    time = r"(?:1[0-2]|[1-9])(?:am|pm)"
    span = f"{time} to {time}"
    periods = []
    for table in tables:
        periods.extend(re.findall(r"(Super Off Peak|Off Peak|Peak|Overnight) \(("
                                  + span + r"(?: / " + span + r")?)\)", text(table)))
    if (len(periods) != len(expected) or set(dict(periods)) != expected
            or (" / " in dict(periods)["Off Peak"]) != (plan == "ev")):
        raise ValueError("Missing or changed daily time bands")
    return dict(periods)


def parse(page, plan, today):
    _, title, labels = PLANS[plan]
    titles = re.findall(r"<title>(.*?)</title>", page, re.S)
    if (len(titles) != 1 or title not in text(titles[0]) or "</html>" not in page
            or re.search(r"""rel=['"]next['"]""", page)):
        raise ValueError("Unexpected or incomplete plan page")
    content = text(re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S))
    years = re.findall(r"(?:small print Effective|are effective at) 1 July (\d{4})\.", content)
    if len(years) != 1 or "one kilowatt-hour (kWh)" not in content:
        raise ValueError("Plan date or unit definition missing or changed")
    start = date(int(years[0]), 7, 1)
    if not start <= today < date(start.year + 1, 7, 1):
        raise ValueError(f"Plan effective {start} is future dated or may be out of date")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    prices = [t for t in tables if text(t).startswith("Item Price inc. GST ")]
    if len(prices) != 1:
        raise ValueError("Expected one GST-inclusive plan rate table")
    table = prices[0]
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (not rows or text(rows[0]) != "Item Price inc. GST" or len(rows) != len(labels) + 2
            or table.count("<tr") != len(rows) or table.count("<td") != 2 * (len(rows) - 1)):
        raise ValueError("Incomplete or changed rate table")
    charges = []
    for row, expected in zip(rows[1:], ["Supply charge", *labels]):
        label, value = map(text, re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S))
        unit = "day" if expected == "Supply charge" else "unit"
        match = re.fullmatch(r"([0-9]+\.[0-9]{4}) cents per " + unit, value)
        if label != expected or not match:
            raise ValueError("Changed charge, price or unit")
        charges.append(dict(charge=label, cents=match[1], per="day" if unit == "day" else "kWh"))
    return start.isoformat(), charges, schedule(tables, plan)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("plan", choices=PLANS, type=str.lower)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        path, name, _ = PLANS[args.plan]
        url += path
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=800000)
        effective, rows, periods = parse(page, args.plan, datetime.now(timezone(timedelta(hours=8))).date())
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error: " if code in (4, 5) else "") + str(exc)
        if code == 4:
            message += " Synergy can refuse cloud connections. Try from home after any rate limit expires."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, "Synergy"),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    warning = NOTICE
    if args.plan == "ev":
        warning += (" The table says Standard home electricity charge. It does not explicitly identify "
                    "that row as Peak. Keep prices and schedule separate.")
    meta = provenance(url, "Synergy", licence="Personal use only. Copyright Synergy.", latest_data=effective)
    meta.update(plan=name, effective_from=effective, daily_periods=periods, timezone="AWST (UTC+08:00)",
                currency="AUD", gst="included", total=len(rows), paging_complete=True, warning=warning)
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"Synergy {name} | effective {effective} | AUD incl GST | AWST | {len(rows)} charges")
        for r in rows:
            print(f"{r['charge']} | {r['cents']} cents per {r['per']}")
        for label, hours in periods.items():
            print(f"{label} | {hours} daily")
        print(warning)
        print(url, "retrieved", meta["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
