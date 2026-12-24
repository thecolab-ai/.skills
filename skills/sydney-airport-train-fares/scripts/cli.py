#!/usr/bin/env python3
"""Read Airport Link's Sydney city fare examples or terminal transfer fare."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "airportlink.com.au"
ROOT = "https://" + HOST + "/trip-information/"
URL = ROOT + "price/"
TRANSFER = ROOT + "terminal-transfer/"
LICENCE = "Copyright AirportLink Pty Ltd. All rights reserved."
SYDNEY = ZoneInfo("Australia/Sydney")
PRICE = r"\$([0-9]+\.[0-9]{2})"
SCOPE = "Sydney Domestic Airport or Sydney International Airport Station and any of the City Stations, or Kings Cross"
ROW = re.compile(r"(Adult|Child)( Off Peak| Peak)? Gate Pass - " + PRICE + " Rail Component - " + PRICE + " " + PRICE)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def content(page):
    if "</html>" not in page or re.search(r'pagination|load more|<strike|<s\b|<del\b', page, re.I):
        raise ValueError("Incomplete page or changed price format")
    empty_page.no_next_page(page)
    page = re.sub(r"<(style|script)\b.*?</\1>", " ", page, flags=re.I | re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", page)).split())


def transfer(text, meta):
    fares = re.findall(r"One way fare between the terminals? is " + PRICE + r"\.", text)
    if (len(fares) != 1 or text.count("$") != 1 or "Terminal Transfer - AirportLink" not in text
            or "between Domestic and International train stations" not in text):
        raise ValueError("Cannot verify terminal transfer price")
    meta.update(total=1, returned=1, source_month=None,
                warning="Undated transfer price. Current fare and applicable passenger types unknown.")
    return result_envelope([{"trip": "Domestic ↔ International", "one_way_aud": fares[0]}], meta)


def city(text, meta, args, now):
    if ("Price - AirportLink" not in text or "Opal Card" not in text or text.count(SCOPE) != 1 or text.count("$") != 22
            or "subject to change" not in text):
        raise ValueError("City fare coverage or price count changed")
    dates = re.findall(r"as at ([A-Za-z]+ [0-9]{4})\b", text)
    if len(dates) != 1:
        raise ValueError("City fare date missing or ambiguous")
    month = datetime.strptime(dates[0], "%B %Y")
    age = (now.year - month.year) * 12 + now.month - month.month
    if age < 0:
        raise ValueError("Future fare month")
    intro, cards = text.split(SCOPE)
    cards, machine = re.split(r"Single tickets from TOTM[’']s \(maximum charge\): ", cards)
    machine, notes = machine.split(" Notes ")
    child = re.search(r"Child age is between [0-9]+ and under [0-9]+\. Children under [0-9]+ travel free\.", notes)
    if not child:
        raise ValueError("Child conditions changed")
    gates = {}
    for group in ("Adult", "Child"):
        pattern = rf"The {group} Gate Pass is " + PRICE + r",? or " + PRICE
        (single, opal), = re.findall(pattern, intro)
        gates[group] = {"machine": single, "opal": opal}
    rows = []
    for kind, body in (("opal", cards.removeprefix(" is: ")), ("machine", machine)):
        expected = {"peak", "off-peak"} if kind == "opal" else {"maximum"}
        seen = set()
        matches = list(ROW.finditer(body))
        if " ".join(m[0] for m in matches) != body.strip():
            raise ValueError("Unrecognised charge in fare list")
        for m in matches:
            group, period, gate, rail, total = m.groups()
            period = period.strip().lower().replace(" ", "-") if period else "maximum"
            if ((group, period) in seen or period not in expected or gate != gates[group][kind]
                    or Decimal(gate) + Decimal(rail) != Decimal(total)):
                raise ValueError("Inconsistent fare components or ticket labels")
            seen.add((group, period))
            rows.append(dict(passenger=group.lower(), ticket=kind, period=period,
                             gate_pass_aud=gate, rail_aud=rail, total_aud=total))
        if len(seen) != 2 * len(expected):
            raise ValueError("Missing city fares")
    selected = [r for r in rows if (not args.passenger or r["passenger"] == args.passenger)
                and (not args.period or r["period"] == args.period)]
    warning = ("Indicative city fares as published. Machine singles are maximum charges. "
               "Current prices and payment eligibility unverified. Do not assume child fares apply to bank cards.")
    if age >= 6:
        warning += " Prices dated at least six calendar months ago."
    meta.update(source_month=month.strftime("%Y-%m"), latest_data=month.strftime("%Y-%m"),
                coverage=SCOPE, child_note=child[0], total=len(rows), returned=len(selected), warning=warning)
    return result_envelope(selected, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("trip", choices=["city", "transfer"])
    parser.add_argument("--passenger", choices=["adult", "child"])
    parser.add_argument("--period", choices=["peak", "off-peak", "maximum"], help="maximum for machine singles")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.trip == "transfer":
            url = TRANSFER
            if args.passenger or args.period:
                raise InputError("Terminal transfer has no passenger or period breakdown")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        meta = provenance(url, "AirportLink Pty Ltd", licence=LICENCE)
        meta.update(currency="AUD", time_zone=SYDNEY.key, paging_complete=True)
        text = content(page)
        if url == TRANSFER:
            return transfer(text, meta)
        return city(text, meta, args, datetime.now(SYDNEY))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, "AirportLink Pty Ltd"), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        code, message = 6, f"Cannot verify Airport Link prices: {exc}"
    return error_envelope(code, message, provenance(url, "AirportLink Pty Ltd"))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"Airport Link | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} | AUD | {m['source_month'] or 'undated'} | {m['warning']}")
        if "coverage" in m:
            print(m["coverage"], m["child_note"], sep=" | ")
        for r in data["results"]:
            if "trip" in r:
                print(r["trip"], "one way", r["one_way_aud"])
            else:
                print(r["passenger"], r["ticket"], r["period"], "gate", r["gate_pass_aud"],
                      "rail", r["rail_aud"], "total", r["total_aud"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
