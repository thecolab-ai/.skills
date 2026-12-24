#!/usr/bin/env python3
"""Read passenger parking rates and conditions for two NZ airports."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


SOURCES = {
    "kapiti": ("https://www.kapiticoastairport.co.nz/Flight-Information.php", "Kapiti Coast Airport"),
    "whanganui": ("https://www.whanganuiairport.co.nz/passenger-info/airport-parking", "Whanganui Airport"),
}
CASH = r"\$(\d+(?:\.\d{2})?)"


def require(text, *phrases):
    if any(text.count(phrase) != 1 for phrase in phrases):
        raise ValueError("Missing or changed parking conditions")


def kapiti(page):
    section, = re.findall(r'<a name="carparking"></a>(.*?)<a name="rail">', page, re.S)
    s = clean(section)
    require(s, "Pay & Display", "purchased from a parking machine upon arrival", "displayed on the car dashboard",
            "Credit or Debit Cards (Visa and MasterCard only)", "Coins", "do not have the ability to give change or a refund",
            "secured and open during airline scheduled operating hours only", "typically",
            "subject to change with airline schedule variation and holiday periods",
            "cancelled or diverted evening flight", "keep the Long Term car park open longer as appropriate",
            "After hours access to the Long Term car park is only by prior arrangement with airport management")
    if s.count("$") != 4:
        raise ValueError("Unexpected parking charge")
    (first, extra, cap), = re.findall(
        rf"Short Term car park fees are {CASH} for the first hour, {CASH} per hour thereafter "
        rf"to a maximum of {CASH} per 24 hours\.", s)
    flat, = re.findall(rf"Long Term car park is locked each night – a flat fee of {CASH} per 24 hours applies\.", s)
    times = re.findall(r"<li>(.*?)</li>", section, re.S)
    hours = {}
    for pair in times:
        if ":" in clean(pair):
            day, interval = clean(pair).split(": ", 1)
            if day in hours or not re.fullmatch(r"(?:(?:[1-9]|1[012]):[0-5]\d[ap]m) - (?:(?:[1-9]|1[012]):[0-5]\d[ap]m)", interval):
                raise ValueError("Unexpected gate hours")
            hours[day] = interval
    if list(hours) != ["Monday - Friday", "Saturday", "Sunday"]:
        raise ValueError("Incomplete gate schedule")
    rows = [dict(park="Short term", first_hour_nzd=first, subsequent_hour_nzd=extra, maximum_per_24h_nzd=cap),
            dict(park="Long term", flat_per_24h_nzd=flat, typical_hours=hours)]
    return rows, ("Pay and display on arrival. Visa or Mastercard credit/debit or coins. No change or refunds."), (
        "Long term locked nightly. Hours depend on airline operations and holidays. Evening cancellations "
        "or diversions may extend access. Arrange after-hours access with airport management in advance.")


def whanganui(page):
    section, = re.findall(r"<p>Whanganui Airport has two car parks(.*?)<footer", page, re.S)
    s = clean(section)
    require(s, "cannot be booked in advance", "secured and alarmed after the last flight",
            "reopened prior to the first flight", "credit cards only (Visa or Mastercard)",
            "Pay-by-plate", "Cash/EFTPOS payment can be made at the cafe when open")
    if s.count("$") != 2:
        raise ValueError("Unexpected parking charge")
    (short, long, paying, drop), = re.findall(
        r"Short Term Car Park (.*?) Long Term Car Park (.*?) Paying for Parking (.*?) Drop Off Area (.*)", s)
    limit, = re.findall(r"Parking is free in this area, but is limited to (\d+) minutes\.", short)
    fee, = re.findall(rf"The charge is {CASH} per 24 hour period or part thereof\.", long)
    annual, = re.findall(rf"regularly use the secure car park .*?single annual fee of {CASH}\.", paying)
    minutes, = re.findall(r"Parking in this area is restricted to (\d+) minutes\.", drop)
    rows = [dict(park="Short term", free_limit_minutes=int(limit)),
            dict(park="Long term", per_24h_or_part_nzd=fee, regular_user_annual_nzd=annual),
            dict(park="Drop off", limit_minutes=int(minutes), fee_nzd=None)]
    return rows, ("Pay by plate with Visa or Mastercard credit. Cash or EFTPOS at the cafe when open."), (
        "No advance bookings. Long term secured after last flight and reopened before first flight.")


def parse(page, airport):
    if "</html>" not in page or re.search(r'load more|\ufffd', page, re.I):
        raise ValueError("Missing or paged airport information")
    empty_page.no_next_page(page)
    rows, payment, access = (kapiti if airport == "kapiti" else whanganui)(page)
    url, owner = SOURCES[airport]
    meta = provenance(url, owner, licence="© " + owner + ". No open licence identified.")
    meta.update(total=len(rows), returned=len(rows), paging_complete=True, latest_data=None,
                payment=payment, access=access, currency="NZD", timezone="Pacific/Auckland",
                warning="Undated. Current fees, vacancies and gate status unknown. Confirm with airport.")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("airport", choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    url, owner = SOURCES["whanganui"]
    try:
        args = parser.parse_args(argv)
        url, owner = SOURCES[args.airport]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.whanganuiairport.co.nz", "www.kapiticoastairport.co.nz"},
                                  timeout=12, max_bytes=500000, same_page=True)
        data = parse(page, args.airport)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify airport parking: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print(meta["payment"], meta["access"])
        print("NZD | Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        for row in data["results"]:
            print(row["park"])
            for key, value in row.items():
                if key != "park":
                    print(" ", key.replace("_", " "), value if value is not None else "unknown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
