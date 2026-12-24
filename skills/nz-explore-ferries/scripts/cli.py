#!/usr/bin/env python3
"""Read Explore Group's recurring ferry schedules and displayed return fares."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

ROOT = "https://www.exploregroup.co.nz/"
ROUTES = {"rotoroa": ("auckland/rotoroa-island/", "Rotoroa Island"),
          "man-o-war": ("auckland/man-o-war/", "Man O' War"),
          "tiritiri": ("auckland/tiritiri-matangi-island/", "Tiritiri Matangi Island"),
          "coromandel": ("auckland/coromandel-peninsula/", "Coromandel"),
          "otehei": ("otehei-bay/otehei-bay-ferry/", "Otehei Bay")}
CLOCK = r"(?:1[0-2]|[1-9])[:.][0-5]\d[ap]m"
PRICE = r"\$\d+(?:\.\d{2})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fares(card, route):
    blocks = card.split('<div class="c-product-info__prices">')[1:]
    labels = ["", "adult", "child", "family pass"]
    if route == "rotoroa":
        labels.append("guided walks")
    prices = []
    for block, label in zip(blocks, labels, strict=True):
        (kind, note, amount), = re.findall(
            r'<div class="c-product-info__price_type">(.*?)</div>(.*?)</div>\s*'
            r'<div class="c-product-info__price">(.*?)</div>', block, re.S)
        kind, note, amount = map(text, (kind, note, amount))
        if kind.casefold() != label and not (label == "adult" and kind == "Adults"):
            raise ValueError
        if not kind:
            if note != "Return fares shown" or amount:
                raise ValueError
        elif label != "guided walks":
            if not re.fullmatch(PRICE, amount) or (label == "child" and "Under 5" not in note) or (
                    label == "family pass" and not note):
                raise ValueError
            prices.append(dict(category=kind, conditions=note or None, return_price=amount))
    return prices


def table(markup, headers, days):
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.S)
    if len(lines) != markup.count("<tr") or len(lines) != len(days) + 1:
        raise ValueError
    grid = []
    for line in lines:
        cells = [text(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", line, re.S)]
        if len(cells) != len(headers) or not all(cells):
            raise ValueError
        grid.append(cells)
    if grid[0] != headers:
        raise ValueError
    rows = []
    for cells, day in zip(grid[1:], days, strict=True):
        if headers[0] == "Days":
            if cells[0] != day or not all(re.fullmatch(CLOCK, c) for c in cells[1:3]):
                raise ValueError
            if cells[3:] != ["not available"] * 2 and not all(re.fullmatch(CLOCK, c) for c in cells[3:]):
                raise ValueError
        elif (not re.fullmatch(re.escape(day) + ": " + CLOCK, cells[0])
              or not re.fullmatch(r"\d+hrs [0-5]\dm", cells[1]) or not re.fullmatch(CLOCK, cells[2])):
            raise ValueError
        rows.append(dict(zip(headers, cells)))
    return rows


def via_gulf(times):
    pattern = (rf"Departs Auckland: ({CLOCK}) \| via Gulf Harbour: ({CLOCK}) \| "
               rf"Arrives Tiritiri Matangi Island: ({CLOCK}) Departs Tiritiri Matangi Island: ({CLOCK}) "
               rf"\| via Gulf Harbour: ({CLOCK}) \| Arrives Auckland: ({CLOCK})")
    days = ["Wednesday - Friday", "Saturday, Sunday & Public Holidays"]
    match = re.fullmatch(days[0] + " " + pattern + " " + days[1] + " " + pattern, times)
    if not match:
        raise ValueError
    headers = ("Auckland departure", "via Gulf Harbour outbound", "Tiritiri arrival",
               "Tiritiri departure", "via Gulf Harbour inbound", "Auckland arrival")
    return [dict(Days=day, **dict(zip(headers, match.groups()[i:i+6]))) for day, i in zip(days, (0, 6))]


def bay(times):
    parts = re.split(r"Departs (?:from )?(Paihia|Russell|Otehei Bay): ", times)
    limit = "**Limited departures and availability at this time"
    if (parts[0] != "From September " or parts[1::2] != ["Paihia", "Russell", "Otehei Bay"]
            or not parts[-1].endswith(limit)):
        raise ValueError
    parts[-1] = parts[-1].removesuffix(limit)
    result = []
    for port, listing in zip(parts[1::2], parts[2::2], strict=True):
        slots = listing.strip().split(" | ")
        if len(slots) != 5 or any(not re.fullmatch(CLOCK + r"\*?", slot) for slot in slots):
            raise ValueError
        result.append(dict(origin=port, departures=slots))
    return result, parts[0].strip(), limit


def parse(page, route):
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError
    empty_page.no_next_page(page)
    island = ROUTES[route][1]
    cards = re.findall(r'data-product-name="([^"]+)">(.*?)<div class="c-product-info__fineprint">', page, re.S)
    if (len(cards) != 2 or page.count("data-product-name=") != 2
            or any(html.unescape(name) != island + " Ferry" for name, card in cards)
            or text(cards[0][1]) != text(cards[1][1])):
        raise ValueError
    card = cards[0][1]
    prices = fares(card, route)
    content = text(page)
    (season, adult, child), = re.findall(
        rf"Operating Season (.*?) Price (?:Return )?({PRICE}) Adult (?:Return )?({PRICE}) Child", content)
    expected = {"coromandel": "Oct - April", "otehei": "Daily"}.get(route, "All Year")
    if (season != expected or [adult, child] != [p["return_price"] for p in prices[:2]]):
        raise ValueError
    headings = re.findall(r'<div class="c-product-info__sub_heading">(.*?)</div>', card, re.S)
    if [text(h) for h in headings] != ["Price", "Departing", "Times", "Duration"]:
        raise ValueError
    depart, times, duration = [text(v) for v in re.findall(
        r'<div class="c-product-info__times-content">(.*?)</div>', card, re.S)]
    if not all((depart, times, duration)):
        raise ValueError
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(tables) != page.count("<table") or len(tables) != page.count("</table>"):
        raise ValueError
    notes = ["No effective date or year stated. Recurring times may change. Current sailings and seats unknown.",
             "Return prices are for the main product. Other boarding points and one-way prices are unconfirmed."]
    if route == "coromandel":
        if len(tables) != 2 or times != "Daily See below for full timetable":
            raise ValueError
        rows = []
        for port, markup in zip(("Auckland", "Man O' War"), tables):
            headers = ["Days", port + " Departure", "Coromandel Arrival", "Coromandel Departure", port + " Arrival"]
            days = ["Sat-Thu & Public holidays", "Friday"]
            if port == "Auckland":
                days.append("Friday express")
            rows.extend(table(markup, headers, days))
        restriction, = re.findall(r"There is no same-day return service from Coromandel to Man O’ War on Fridays\.", content)
        notes.append(restriction)
    elif route in ("rotoroa", "man-o-war"):
        markup, = tables
        headers = ["Departure", "Time at " + island, "Arrival time back to Auckland"]
        days = ["Mon–Thur", "Fri", "Sat, Sun & Public Holidays", "Sat, Sun & Public Holidays"]
        rows = table(markup, headers, days)
        clocks = [r["Departure"].split(": ")[1].replace(".", ":") for r in rows]
        if (clocks[2] == clocks[3] or not times.startswith("Daily") or clocks[0] != clocks[1]
                or re.findall(CLOCK, times.replace(".", ":")) != [clocks[0], *clocks[2:]]):
            raise ValueError
        notes.append("The last column is arrival back in Auckland. Island departure times are unknown.")
    elif tables:
        raise ValueError
    elif route == "tiritiri":
        rows = via_gulf(times)
    else:
        rows, period, limit = bay(times)
        if "timetable is subject to demand" not in content:
            raise ValueError
        notes.extend([period, limit, "Demand dependent. Keep printed asterisks. Their precise scope is unknown."])
    meta = dict(product=island + " Ferry", operating_season=season, departing=depart, duration=duration,
                timezone="Pacific/Auckland (assumed)", currency="NZD", return_fares=prices,
                terms_url=ROOT + "general-terms-conditions/", total=len(rows), paging_complete=True,
                latest_data=None, warnings=notes)
    return rows, meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", choices=ROUTES, type=str.casefold)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        route = parser.parse_args(argv).route
        url += ROUTES[route][0]
        page = nzfetch.fetch_text(url, timeout=16, max_bytes=1_500_000, allowed_hosts={"www.exploregroup.co.nz"}, same_page=True)
        rows, details = parse(page, route)
        meta = provenance(url, "Explore Group", licence="© Explore Group. Reference use only.")
        return result_envelope(rows, dict(meta, **details))
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, "Explore Group"))
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Access refused or rate limited.", provenance(url, "Explore Group"),
                              retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, ValueError, IndexError, KeyError):
        return error_envelope(6, "Explore fares or timetable changed, incomplete or inconsistent.", provenance(url, "Explore Group"))
    except nzfetch.FetchError:
        return error_envelope(5, "Explore unavailable. Try later.", provenance(url, "Explore Group"))


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["product"], m["operating_season"], m["timezone"], m["duration"], m["departing"])
        print(m["total"], "timetable rows, all rows read")
        for r in data["results"]:
            print(" | ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in r.items()))
        print("NZD return fares", m["terms_url"])
        for f in m["return_fares"]:
            print(f["category"], f["conditions"] or "", f["return_price"])
        print(*m["warnings"], sep="\n")
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
