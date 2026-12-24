#!/usr/bin/env python3
"""Read the drive-up tables for Nelson or Marlborough airport."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

SOURCES = {
    "nelson": ("Nelson Airport", "https://www.nelsonairport.co.nz/parking-and-transport/parking/"),
    "marlborough": ("Marlborough Airport Limited", "https://www.marlboroughairport.co.nz/transport/parking"),
}
NELSON = {
    "Main Parking": ("First 15 minutes", "Per hour (or part thereof)", "Per day (max)"),
    "Long Stay Parking": ("First 15 minutes", "Days 1 – 4 (or part thereof)", "Day 5 onwards"),
}
MARLBOROUGH = (
    "Under 30 minutes", "30 to 90 minutes", "Per hour after 90 minutes",
    "Maximum daily charge (per 24 hrs)", "Day 4 onwards (days 1 to 3 charged at max daily rate)",
    "Maximum weekly rate",
)
WARNING = "Undated public rate table. Effective date and freshness unknown. Excludes online quotes and availability."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(block):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", block)).split())


def rates(table, parks, bands):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) != table.count("<tr") or re.search("colspan|rowspan", table, re.I):
        raise ValueError("Incomplete or merged rate table")
    if len(parks) > 1:
        if not rows:
            raise ValueError("Missing car park headings")
        headings = re.findall(r"<th\b[^>]*>(.*?)</th>", rows.pop(0), re.S)
        if [clean(h) for h in headings] != ["Time duration", *parks]:
            raise ValueError("Changed car park columns")
    if len(rows) != len(bands) or table.count("<td") != len(bands) * (1 + len(parks)):
        raise ValueError("Unexpected rate table size")
    result = []
    for row, band in zip(rows, bands):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(parks) + 1 or cells[0] != band:
            raise ValueError("Unexpected rate duration or missing value")
        for park, value in zip(parks, cells[1:]):
            if not re.fullmatch(r"Free|\$[1-9]\d*(?:\.\d{2})?(?: per day)?", value):
                raise ValueError("Unexpected parking price")
            result.append(dict(car_park=park, duration=band, rate=value))
    return result


def parse(page, airport):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    blocks = re.split(r"<table\b[^>]*>(.*?)</table>", page, flags=re.S)
    count = 2 if airport == "nelson" else 1
    if (page.count("</html>") != 1 or "\ufffd" in page or page.count("<table") != count
            or len(blocks) != count * 2 + 1 or re.search(r"[?&]page=\d", page, re.I)):
        raise ValueError("Truncated or changed parking page")
    empty_page.no_next_page(page)
    rows = []
    for index in range(count):
        before, table = blocks[index*2:index*2+2]
        headings = re.findall(r"<h2\b[^>]*>(.*?)</h2>", before, re.S)
        title = clean(headings[-1]) if headings else ""
        if title != (list(NELSON)[index] if airport == "nelson" else "Parking charges"):
            raise ValueError("Unknown rate table")
        section = clean(before.rsplit("</h2>", 1)[-1])
        if re.search(r"\b20\d\d\b|effective|valid from|\$", section, re.I):
            raise ValueError("Additional tariff or date found. Check the airport page.")
        if airport == "nelson":
            if index and "no hourly rate available in the Long Stay Carpark." not in section:
                raise ValueError("Long stay conditions changed")
            rows.extend(rates(table, [title], NELSON[title]))
        else:
            rows.extend(rates(table, ["Short-term", "Long-term"], MARLBOROUGH))
    owner, url = SOURCES[airport]
    meta = provenance(url, owner)
    meta.update(total=len(rows), returned=len(rows), paging_complete=True, currency="NZD",
                timezone="Pacific/Auckland", effective_date=None, warning=WARNING)
    if airport == "nelson":
        meta["long_stay_note"] = "No hourly rate available in the Long Stay Carpark."
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("airport", choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["nelson"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.airport]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=12, max_bytes=1000000, same_page=True)
        data = parse(page, args.airport)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify rates: {exc}"
        if code == 4 and owner.startswith("Marlborough"):
            message += ". Marlborough can refuse cloud servers. Try a home connection."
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
        print(f"© {owner} | {url} | retrieved {meta['retrieved_at']}")
        print(meta["total"], "rates, full page | NZD | Pacific/Auckland |", WARNING)
        if "long_stay_note" in meta:
            print(meta["long_stay_note"])
        for row in data["results"]:
            print(row["car_park"], row["duration"], row["rate"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
