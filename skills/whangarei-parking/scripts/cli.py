#!/usr/bin/env python3
"""Read Whangārei central city parking charges and time limits."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://www.wdc.govt.nz/Services/Roads-and-Transportation/Carparks"
LICENCE = "© Whangarei District Council. Personal, informational and non-commercial use only."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def folded(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def notices(page):
    # The footer includes messages for unrelated pages. Keep only messages targeted here.
    block, = re.findall(r'<div id="COVID_TEMP-messages"[^>]*>(.*)</html>', page, re.S)
    notes = []
    for item in block.split('<div class="item">')[1:]:
        conditions, = re.findall(r'<div class="conditions">(.*?)</div>', item, re.S)
        if 'href="/Services/Roads-and-Transportation/Carparks"' in conditions:
            title, = re.findall(r'<div class="title">(.*?)</div>', item, re.S)
            detail, = re.findall(r'<div class="description">(.*?)</div>', item, re.S)
            if not text(title) or not text(detail):
                raise ValueError("Missing announcement")
            notes.append(f"{text(title)}. {text(detail)}")
    if len(notes) != block.count('href="/Services/Roads-and-Transportation/Carparks"'):
        raise ValueError("Changed announcement format")
    return notes


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next""", page)
            or page.count("<h2>Parking fees and zones</h2>") != 1):
        raise ValueError("Page incomplete")
    section, = re.findall(r"<h2>Parking fees and zones</h2>(.*?)<h2>", page, re.S)
    path, = re.findall(r'href="(/files/[^"]+\.pdf)"', section)
    intro, *parts = re.split(r"<h3>Zone (\d+)</h3>", section)
    rules = text(intro).split("View parking zone map")[0].strip()
    if "public holidays" not in rules.lower() or parts[::2] != ["1", "2", "3"]:
        raise ValueError("Changed zones")
    zones = []
    for zone, part in zip(parts[::2], parts[1::2]):
        headings = re.findall(r"<strong>(.*?)</strong>", part, re.S)
        if headings != ["Fee:", "Time limit:", "Fees payable:"]:
            raise ValueError("Missing fee fields")
        paragraphs = [text(p) for p in re.findall(r"<p>(.*?)</p>", part, re.S)]
        if len(paragraphs) < 3 or text(part) != " ".join(paragraphs):
            raise ValueError("Unexpected content in zone")
        row, = re.findall(r"^Fee: \$(\d+\.\d{2}) per (day|hour) Time limit: (\d+ hours?|Unlimited) "
                          r"Fees payable: (.+?)$", " ".join(paragraphs[:3]))
        fee, unit, limit, hours = row
        duration = r"(?:1[0-2]|[1-9]):[0-5]\d[ap]m"
        if not re.fullmatch(rf"Monday to Friday {duration} to {duration}(?: and Saturday {duration} to {duration})?", hours):
            raise ValueError("Missing or changed hours")
        if len(paragraphs) > 3:
            rules += " " + " ".join(paragraphs[3:])
        zones.append(dict(zone=int(zone), fee_nzd=fee, per=unit, time_limit=limit, payable=hours))
    (intro, items), = re.findall(
        r"<h2>Reserved and / or monthly concession cards and payments</h2>(.*?)"
        r"<h3>Monthly charges</h3>(.*?)<h3>Applying for a reserved carpark space</h3>", page, re.S)
    note, listing = items.split("<ul>")
    if not text(intro) or "monthly" not in text(note).lower():
        raise ValueError("Missing concession conditions")
    entries = re.findall(r"<li>(.*?)</li>", listing, re.S)
    if len(entries) != 4 or text(listing) != " ".join(map(text, entries)):
        raise ValueError("Changed concession list")
    monthly = []
    for item in entries:
        (name, fee), = re.findall(r"^([^:]+) carpark: \$(\d+\.\d{2}) per month$", text(item))
        if name not in text(intro):
            raise ValueError("Unrecognised concession")
        monthly.append(dict(carpark=name, fee_nzd=fee, per="month"))
    if len({folded(r["carpark"]) for r in monthly}) != len(monthly):
        raise ValueError("Duplicate carpark")
    return zones, monthly, dict(zone_rules=rules, map_url="https://www.wdc.govt.nz" + path,
                                concession_note=text(intro), page_notices=notices(page))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    zones = sub.add_parser("zones", allow_abbrev=False)
    zones.add_argument("--zone", choices=("1", "2", "3"))
    monthly = sub.add_parser("monthly", allow_abbrev=False)
    monthly.add_argument("carpark", nargs="?", help="part of a concession carpark name")
    for command in (zones, monthly):
        command.add_argument("--json", action="store_true")

    def meta():
        return provenance(ROOT, "Whangarei District Council", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        name = getattr(args, "carpark", None)
        query = folded(name.strip()) if name is not None else ""
        if name is not None and not query:
            raise InputError("Supply a carpark name")
        page = nzfetch.fetch_text(ROOT, allowed_hosts={"www.wdc.govt.nz"}, timeout=15, max_bytes=1_000_000)
        rates, cards, info = parse(page)
        if args.command == "zones":
            rows = rates
            selected = [r for r in rates if not args.zone or str(r["zone"]) == args.zone]
        else:
            rows = cards
            selected = [r for r in cards if query in folded(r["carpark"])]
        if not selected:
            raise InputError("No matching carpark in the monthly list")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows), latest_data=None,
                                              warning="Rates undated. Current applicability unknown. Check signs, "
                                                      "exemptions and the dates and locations of any notices.",
                                              timezone="Pacific/Auckland", paging_complete=True, **info))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify the council parking information. Check the source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} rows | Pacific/Auckland | {licence}".format(**info))
        print(info["warning"])
        for notice in info["page_notices"]:
            print(notice)
        if "zone" in result["results"][0]:
            print(info["zone_rules"], info["map_url"])
            pattern = "Zone {zone} | NZD {fee_nzd} per {per} | {time_limit} | {payable}"
        else:
            print(info["concession_note"])
            pattern = "{carpark} | NZD {fee_nzd} per {per}"
        for row in result["results"]:
            print(pattern.format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
