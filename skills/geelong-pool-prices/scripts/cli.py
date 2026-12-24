#!/usr/bin/env python3
"""Read one Greater Geelong aquatic centre's published price list."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "app.geelongcity.vic.gov.au"
ZONE = "Australia/Melbourne"
CENTRES = {
    "leisurelink": ("Leisurelink", "leisurelink", "8d49c6d6a254589"),
    "lara": ("Lara Swimming Pool", "larapool", "8d49dd74d1b3533"),
    "basc": ("BASC", "basc", "8d49d3c998a8ed8"),
    "splashdown": ("Splashdown", "splashdown", "8d49d2a0101784d"),
    "norlane": ("Norlane ARC", "norlanearc", "8d49d3711a96ac7"),
    "kardinia": ("Kardinia Aquatic Centre", "kardiniaaquatic", "8d49dd63ad3eab0"),
}
LICENCE = "© City of Greater Geelong or respective owner. Personal or internal use only, no commercial reuse."
NOTE = "Entry price table only. Opening, seasonal availability, membership and concession eligibility unknown."


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def source(key):
    _, path, code = CENTRES[key]
    return f"https://{HOST}/{path}/visit/prices/article/item/{code}.aspx"


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def prices(table):
    if re.search(r"<(?:s|strike|del)\b|line-through|rowspan", table, re.I):
        raise ValueError("Ambiguous prices")
    section = None
    rows, seen = [], set()
    parts = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(parts) != table.count("<tr") or len(parts) != table.count("</tr>"):
        raise ValueError("Incomplete price rows")
    for part in parts:
        title = re.fullmatch(r'\s*<th colspan="2">(.*?)</th>\s*', part, re.S)
        if title:
            if section and (not rows or rows[-1]["section"] != section):
                raise ValueError("Empty price section")
            section = clean(title[1])
            if not section:
                raise ValueError("Missing price heading")
            continue
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", part, re.S)
        if not section or len(cells) != 2 or part.count("<td") != 2 or "<th" in part:
            raise ValueError("Incomplete price or missing heading")
        item, price = map(clean, cells)
        if (not item or (section, item) in seen or "$" in item
                or not re.fullmatch(r"Free|\$\d+\.\d{2}", price)):
            raise ValueError("Invalid or duplicate price")
        seen.add((section, item))
        rows.append(dict(section=section, item=item, price=price))
    if (table.count("<td") != 2 * len(rows) or not rows or rows[-1]["section"] != section or rows[0]["section"] != "Casual Aquatics Entry"
            or not all((rows[0]["section"], k) in seen for k in ("Swim Concession", "Swim Adult"))):
        raise ValueError("Incomplete swim table")
    return rows


def parse(page, centre, today):
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    if (clean(title) != f"Entry prices at {centre} - City of Greater Geelong"
            or "</html>" not in page or re.search("load more", page, re.I)):
        raise ValueError("Wrong centre or incomplete page")
    empty_page.no_next_page(page)
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    text = clean(page)
    end, = re.findall(r"Prices valid until (\d{1,2} \w+ 20\d\d)\.", text)
    stamp, = re.findall(r"Page last updated: (\w+, \d{1,2} \w+ 20\d\d)", text)
    expires = datetime.strptime(end, "%d %B %Y").date()
    updated = datetime.strptime(stamp, "%A, %d %B %Y").date()
    if updated.strftime("%A") != stamp.split(",")[0] or not updated <= today <= expires:
        raise ValueError(f"Expired or inconsistent price dates ({updated} to {expires})")
    concession, = re.findall(r'<div class="alert alert-warning">(.*?)</div>', page, re.S)
    concession = clean(concession)
    if not concession.startswith("Concession holders") or "Accepted cards include:" not in concession:
        raise ValueError("Concession conditions changed")
    return prices(table), dict(centre=centre, currency="AUD", latest_data=updated.isoformat(),
                               valid_until=expires.isoformat(), concession_notice=concession)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("centre", choices=CENTRES, type=str.lower)
    parser.add_argument("--json", action="store_true")
    url = source("leisurelink")

    def meta():
        return provenance(url, "City of Greater Geelong", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        url = source(args.centre)
        today = datetime.now(ZoneInfo(ZONE)).date()
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=500_000, same_page=True)
        rows, fields = parse(page, CENTRES[args.centre][0], today)
        details = meta()
        details.update(**fields, time_zone=ZONE, total=len(rows), returned=len(rows), paging_complete=True, note=NOTE)
        return result_envelope(rows, details)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing time zone data for {ZONE}", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}. Try an Australian connection.", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify centre prices: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{centre} | AUD | {total} prices | updated {latest_data} | valid until {valid_until}".format(**meta))
        for r in data["results"]:
            print("{section} | {item} | {price}".format(**r))
        print(meta["concession_notice"])
        print(meta["note"])
        print("{licence} | {source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
