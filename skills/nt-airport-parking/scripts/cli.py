#!/usr/bin/env python3
"""Read the public parking tables at Darwin and Alice Springs airports."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCES = {
    "DRW": ("Darwin International Airport", "https://www.darwinairport.com.au/parking-and-transport"),
    "ASP": ("Alice Springs Airport", "https://www.alicespringsairport.com.au/traveller/parking-transport/parking"),
}
NOTE = ("AUD assumed. No rate date published. Confirm current charges and boundaries with the airport. "
        "Do not infer rates for unlisted periods.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


class TableVisibility(HTMLParser):
    """Track withdrawn rates and the visible text of each parking option card."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.tables = []
        self.cards = []
        self.line = []
        self.card_depth = None
        self.scroll_depth = None

    def finish_line(self):
        value = " ".join("".join(self.line).split())
        if value:
            self.cards[-1].append(value)
        self.line.clear()

    def handle_starttag(self, tag, attrs):
        if self.card_depth and tag in {"p", "h2", "div", "br"}:
            self.finish_line()
        if tag in {"area", "base", "br", "col", "embed", "hr", "img", "input",
                   "link", "meta", "param", "source", "track", "wbr"}:
            return
        attrs = dict(attrs)
        style = attrs.get("style") or ""
        withdrawn = (tag in {"s", "del", "strike"} or "hidden" in attrs
                     or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*hidden", style, re.I)
                     or "line-through" in (attrs.get("class") or "").split())
        hidden = bool(withdrawn or (self.stack and self.stack[-1][1]))
        self.stack.append((tag, hidden))
        depth = len(self.stack)
        if "data-scroll-row-scroll" in attrs:
            self.scroll_depth = depth
        elif (tag == "div" and (self.scroll_depth == depth - 1
                               or "paragraph--type--parking-info" in (attrs.get("class") or "").split())):
            self.card_depth = depth
            self.cards.append([])
        if tag == "table":
            self.tables.append([])
        elif self.tables and tag == "tr":
            self.tables[-1].append(hidden)
        elif hidden and tag in {"td", "th"} and self.tables and self.tables[-1]:
            self.tables[-1][-1] = True

    def handle_data(self, data):
        if self.card_depth and not self.stack[-1][1]:
            # Keep qualifiers inside inline markup with the text they modify.
            # The Darwin booking links are outside the descriptive paragraphs.
            tags = [tag for tag, _ in self.stack[self.card_depth - 1:]]
            if "a" not in tags or "p" in tags:
                self.line.append(data)

    def handle_endtag(self, tag):
        if self.card_depth and tag in {"p", "h2", "div"}:
            self.finish_line()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                if self.card_depth and self.card_depth > i:
                    self.card_depth = None
                if self.scroll_depth and self.scroll_depth > i:
                    self.scroll_depth = None
                del self.stack[i:]
                break


def option_notes(cards, airport, name):
    """Match only the named option, never a neighbouring card or a booking link."""
    matches = []
    for card in cards:
        if airport == "ASP" and card and plain(card[0]) == plain(name):
            matches.append(card[2:])  # skip the introductory tagline
        elif (airport == "DRW" and len(card) >= 2 and plain(card[1]) == plain(name).removesuffix(" parking")
              and re.fullmatch(r"\d+ min walk (?:from terminal|or free shuttle)", card[0])):
            matches.append([card[0]] + [line for line in card[2:]
                                       if line.startswith(("Located ", "Entrance ", "Premium covered", "Uncovered "))])
    return matches[0] if len(matches) == 1 else []


def stop_and_go(cards):
    # This option appears only on a card, outside the drive-up tables.
    matches = [card for card in cards if any(plain(line) == "stop & go" for line in card)]
    if not matches:
        return None
    card = matches[0]
    if (len(matches) != 1 or len(card) != 5 or plain(card[2]) != "stop & go"
            or not re.fullmatch(r"Under \d+ mins FREE", card[1])
            or not re.fullmatch(r"\d+ min walk from terminal", card[0])
            or not card[3].startswith("Located ")
            or card[4] != f"No payment needed if you exit within {card[1].split()[1]} minutes."):
        raise ValueError("Stop & Go: cannot verify free period")
    duration, price = card[1].rsplit(" ", 1)
    return dict(car_park=card[2], rates=[dict(duration=duration, price=price)],
                access_notes=[card[0], *card[3:]],
                warnings=["Option card only. The exact free-time boundary is unclear."])


def read_prices(table, withdrawn):
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if (len(rows) < 2 or len(rows) != len(withdrawn) or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>")
            or re.search(r"rowspan|<tfoot", table, re.I)):
        raise ValueError("Incomplete or merged table")
    if all(withdrawn):
        raise ValueError("Struck or hidden price table")
    header = rows.pop(0)
    if "colspan" in header.lower():
        raise ValueError("Merged price heading")
    if withdrawn[0] or re.search(r"line-through|<(?:s|del|strike)\b", header, re.I):
        raise ValueError("Struck time or price heading")
    if [text(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", header, re.S)] != ["Time", "Cost"]:
        raise ValueError("Changed time or price heading")
    pairs, skipped, warnings = [], [], []
    for pos, row in enumerate(rows, 1):
        if withdrawn[pos] or re.search(r"line-through|<(?:s|del|strike)\b", row, re.I):
            first = re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)
            label = text(first[1]) if first else "unknown duration"
            skipped.append(f"row {pos} {label} has struck or hidden content")
            continue
        values = re.findall(r"<td\b[^>]*>([^<>]*)</td>", row, re.S)
        if len(values) != 2 or row.count("<td") != 2 or "colspan" in row.lower():
            skipped.append(f"row {pos} ({values[0] if values else 'unknown duration'}) has changed cells")
            continue
        band, price = map(text, values)
        # Alice Springs publishes a trailing empty row on each table.
        if not band and not price and pos == len(rows):
            continue
        key = re.sub(r"\s*[-‐-―−]\s*", "-", band.lower())
        key = re.sub(r"\b0+(?=[0-9])", "", key).replace(" days", " day")
        if not re.fullmatch(r"up to [0-9]+ mins|[0-9]+-[0-9]+ (?:hrs|mins)|[0-9]+\+? day|additional day", key):
            skipped.append(f"row {pos} ({band or 'blank'}) has an unreadable duration")
            continue
        pairs.append((pos, key, band, price))

    counts = Counter(k for _, k, _, _ in pairs)
    rates = []
    previous_end = previous_band = None
    last_day = 0
    for pos, key, band, price in pairs:
        if counts[key] != 1 or not re.fullmatch(r"\$?[0-9]+\.[0-9]{2}", price):
            skipped.append(f"row {pos} {band} has a repeated duration or unreadable price")
            continue
        if key.endswith(("mins", "hrs")):
            # Check adjacent ranges for missing coverage without filling it in.
            bounds = [int(x) for x in re.findall(r"[0-9]+", key)]
            scale = 60 if key.endswith("hrs") else 1
            start = bounds[0] * scale if len(bounds) == 2 else 0
            end = bounds[-1] * scale
            if end <= start:
                skipped.append(f"row {pos} {band} has an invalid range")
                continue
            if previous_end is not None and previous_end != start:
                warnings.append(f"Check the interval between {previous_band} and {band}. "
                                "The published bands do not meet.")
            previous_end, previous_band = end, band
        elif key != "additional day":
            day = int(key.split()[0].rstrip("+"))
            if day != last_day + 1:
                warnings.append(f"Nonconsecutive daily prices at {band}. Check missing periods.")
            last_day = day
            if "+" in band:
                warnings.append(f"How {band} relates to additional days is unspecified.")
        if not price.startswith("$"):
            warnings.append(f"{band} has no currency symbol in the table.")
        rates.append({"duration": band, "price": price})
    if not rates:
        raise ValueError("No verifiable rates")
    if not last_day or pairs[-1][1] != "additional day":
        skipped.append("Could not verify daily and additional day rows")
    return rates, skipped, warnings


def parse(page, airport, query, meta):
    page = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (f'rel="canonical" href="{SOURCES[airport][1]}"' not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item|pagination|load more""", page, re.I)):
        raise ValueError("Incomplete, paged or unexpected parking page")
    _, section = re.split(r"<h2\b[^>]*>Compare [Pp]rices\s*</h2>", page)
    section = section.split("<h2", 1)[0]
    if airport == "DRW" and "drive-up prices" not in text(section):
        raise ValueError("Cannot verify drive-up pricing")
    tag = "button" if airport == "DRW" else "h3"
    chunks = re.split(rf"(?=<{tag}\b)", section)[1:]
    visibility = TableVisibility()
    visibility.feed(page)
    visibility.close()
    if (not chunks or len(chunks) != page.count("<table") or len(chunks) != len(visibility.tables)
            or any(chunk.count("<table") != 1 for chunk in chunks)):
        raise ValueError("Unexpected number of headings or tables")
    parks, skipped = [], []
    for pos, chunk in enumerate(chunks, 1):
        heading, close, body = chunk.partition(f"</{tag}>")
        name = text(heading)
        if (not close or not name or "\ufffd" in name or "<table" in heading
                or re.search(r"line-through|<(?:s|del|strike)\b", heading, re.I)):
            skipped.append(f"Car park {pos}: unreadable or struck heading")
            continue
        parks.append((name, body, visibility.tables[pos - 1]))
    names = Counter(n.casefold() for n, _, _ in parks)
    results = []
    for name, body, withdrawn in parks:
        try:
            if names[name.casefold()] != 1:
                raise ValueError("Repeated car park")
            table, = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
            rates, errors, warnings = read_prices(table, withdrawn)
        except ValueError as exc:
            skipped.append(f"{name}: {exc}")
            continue
        skipped.extend(f"{name}: {err}" for err in errors)
        if query in plain(name):
            results.append(dict(car_park=name, rates=rates, warnings=warnings,
                                access_notes=option_notes(visibility.cards, airport, name)))
    extra = None
    option_query = query.replace(" and ", " & ")
    if airport == "DRW" and "stop & go" not in names:
        try:
            extra = stop_and_go(visibility.cards)
        except ValueError as exc:
            skipped.append(str(exc))
        if extra and option_query in plain(extra["car_park"]):
            results.append(extra)
    if not results:
        if (len(parks) != len(chunks) or any(query in plain(n) for n in names)
                or (airport == "DRW" and option_query in "stop & go")):
            raise ValueError("No readable matching tables. " + ", ".join(skipped))
        choices = [n for n, _, _ in parks] + ([extra["car_park"]] if extra else [])
        raise Invalid("No matching car park. Choose from " + ", ".join(choices))
    meta.update(airport=airport, currency="AUD", effective_date=None, note=NOTE,
                total_parks=len(chunks) + int(extra is not None), returned=len(results), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    return result_envelope(results, meta)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=900000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--airport", type=str.upper, required=True, choices=SOURCES)
    parser.add_argument("--park", help="Part of the published car park name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCES["DRW"][1], "Darwin and Alice Springs airports")
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.airport]
        meta = provenance(url, owner)
        query = plain(args.park)
        if args.park is not None and not query:
            raise Invalid("Supply a car park name or omit --park")
        page = fetch_page(url)
        meta = provenance(url, owner, licence="Copyright reserved. No open licence identified.")
        data = parse(page, args.airport, query, meta)
    except Invalid as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        data = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Cannot verify parking prices: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(owner, url, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total_parks"], "car parks.", NOTE)
        for issue in meta["skipped"]:
            print("Partial table:", issue)
        for park in data["results"]:
            print(park["car_park"])
            for note in park["access_notes"]:
                print(note)
            for warning in park["warnings"]:
                print(warning)
            for rate in park["rates"]:
                print(rate["duration"], rate["price"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
