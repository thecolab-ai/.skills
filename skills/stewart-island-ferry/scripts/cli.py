#!/usr/bin/env python3
"""Read the published RealNZ Stewart Island ferry timetable and boarding conditions."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.realnz.com/en/experiences/transport/stewart-island-ferry-services/"
OWNER = "RealNZ"
ZONE = "Pacific/Auckland"
PORTS = {"Bluff": "Departing Bluff", "Oban": "Departing Stewart Island (Oban)"}
WARNING = ("Indicative timetable, including older periods. Individual sailings and availability unknown. "
           "No end date is given for 'From' lists. Keep all exceptions with the times.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def conditions(page):
    locations = {}
    for port in PORTS:
        terminal, = re.findall(rf"<li>From {port}: (.*?)</li>", page, re.S)
        locations[port] = text(terminal)
        if "Terminal" not in locations[port]:
            raise ValueError("Missing terminal name")
    limit, = re.findall(r'<a id="additional-baggage-fees"></a>(.*?)</p>', page, re.S)
    paragraph, = re.findall(r"<p>(For visitors travelling on the Stewart Island Ferry Service,.*?)</p>", page, re.S)
    # The final sentence gives a different check-in rule for cruises and tours.
    ferry, boundary, _ = text(paragraph).partition(" For all our cruises and tours,")
    if (not boundary or not re.search(r"check in \d+ minutes prior", ferry)
            or not re.search(r"boarding gates are closed \d+ minutes prior", ferry)
            or not text(limit).startswith("Ferry Service Luggage Limit:") or "arrangement" not in limit):
        raise ValueError("Changed check-in or luggage conditions")
    return locations, ferry, text(limit)


def schedule(block, today):
    blocks = re.split(r"<h3\b[^>]*>(.*?)</h3>", block, flags=re.S)
    if len(blocks) != 7 or block.count("<h3") != 3 or block.count("<h4") != 6:
        raise ValueError("Changed or incomplete schedule periods")
    previous = None
    periods = []
    for i, (title, body) in enumerate(zip(blocks[1::2], blocks[2::2])):
        label = text(title)
        prefix = "From " if i else "Valid until "
        if not label.startswith(prefix):
            raise ValueError("Unrecognised timetable date heading")
        date = datetime.strptime(label[len(prefix):], "%d %B %Y").date()
        if previous and date <= previous:
            raise ValueError("Duplicated or unordered schedule dates")
        previous = date
        halves = re.split(r"<h4\b[^>]*>(.*?)</h4>", body, flags=re.S)
        if [text(h) for h in halves[1::2]] != list(PORTS.values()):
            raise ValueError("Missing or unexpected departure port")
        for port, part in zip(PORTS, halves[2::2]):
            times, = re.findall(r"<ul\b[^>]*>(.*?)</ul>", part, re.S)
            values = [text(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", times, re.S)]
            if (not values or len(set(values)) != len(values) or len(values) != part.count("<li")
                    or any(not re.fullmatch(r"(?:[1-9]|1[0-2]):[0-5]\d(?:am|pm)", v) for v in values)):
                raise ValueError("Missing or unrecognised departure time")
            periods.append(dict(port=port, period=label, departures=values,
                                from_date=date.isoformat() if i else None,
                                until_date=None if i else date.isoformat(),
                                expired_as_printed=None if i else date < today,
                                future_start=date > today if i else None))
    return periods


def parse(page, today):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page)):
        raise ValueError("Truncated or paginated ferry page")
    block, = re.findall(r'<a id="timetable"></a></p>(.*?)</div>', page, re.S)
    notes = [text(p).lstrip("*") for p in re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)]
    if ("indicative and subject to change" not in " ".join(notes)
            or not any("Christmas Day" in n for n in notes) or len(notes) != block.count("<p")):
        raise ValueError("Incomplete timetable qualifications")
    rows = schedule(block, today)
    terminals, check_in, luggage = conditions(page)
    for row in rows:
        row["terminal"] = terminals[row["port"]]
    return rows, notes, check_in, luggage


def lookup(args):
    page = nzfetch.fetch_text(URL, timeout=12, allowed_hosts={"www.realnz.com"})
    rows, notes, check_in, luggage = parse(page, datetime.now(ZoneInfo(ZONE)).date())
    selected = [r for r in rows if not args.port or r["port"] == args.port]
    meta = provenance(URL, OWNER, latest_data=rows[-1]["from_date"])
    meta.update(date_basis="Last published From heading", timezone=ZONE, total=len(rows),
                returned=len(selected), partial=True, paging_complete=True, warning=WARNING,
                timetable_notes=notes, ferry_check_in=check_in, luggage_limit=luggage)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--port", choices=PORTS, type=str.title, help="departure port")
    parser.add_argument("--json", action="store_true")
    try:
        result = lookup(parser.parse_args(argv))
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        message = ("network error: " if code in (4, 5) else "Ferry information unknown. ") + str(exc)
        result = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(URL, result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} port/period lists | {ZONE} | {WARNING}")
        print(*meta["timetable_notes"], meta["ferry_check_in"], meta["luggage_limit"], sep="\n")
        for row in result["results"]:
            flag = " (expired)" if row["expired_as_printed"] else " (future)" if row["future_start"] else ""
            print(f"{row['port']} | {row['terminal']} | {row['period']}{flag} | " + ", ".join(row["departures"]))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
