#!/usr/bin/env python3
"""Read the undated Air New Zealand board at Invercargill Airport."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "invercargillairport.co.nz"
URL = f"https://{HOST}/flight-information/"
DIRECTIONS = {"Departing To": "departures", "Arriving From": "arrivals"}
NOTE = ("Undated Air New Zealand board only. Flight dates, freshness and full-day coverage unknown. "
        "Displayed times assumed local. Missing flights do not imply cancellations.")
NUMBER = re.compile(r"([A-Z0-9]{2}) *([0-9]{1,4})")
CLOCK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    match = NUMBER.fullmatch(plain(value).upper())
    require(match and int(match[2]) > 0, "Expected airline code and flight number")
    return match[1], int(match[2])


def text(node):
    return " ".join(" ".join(node.itertext()).split())


def flight(row, direction):
    require(row.tag == "tr" and len(row) == 5 and all(c.tag == "td" for c in row),
            "Expected five flight cells")
    place, codes, clock, status, gate = row
    operating, *shares = [s.strip() for s in re.split(r"\s*·\s*|\s*\|\s*", text(codes))]
    require(text(place) and number(operating)[0] == "NZ", "Missing route or unexpected operator")
    for code in shares:
        number(code)
    shown = text(clock)
    struck = [text(s) for s in clock.iter("span") if "time-strike" in s.get("class", "").split()]
    revised = [text(s) for s in clock.iter("span") if "time-delay" in s.get("class", "").split()]
    if struck or revised:
        require(len(struck) == len(revised) == 1 and shown == f"{struck[0]} {revised[0]}"
                and all(CLOCK.fullmatch(t) for t in struck + revised), "Unrecognised time change")
    else:
        require(not shown or CLOCK.fullmatch(re.sub(r" NZ[DS]T$", "", shown)), "Unrecognised flight time")
    return dict(direction=direction, other_airport=text(place), flight=operating, codeshares=shares,
                time_struck=struck[0] if struck else None, time_revised=revised[0] if revised else None,
                time_display=shown or None, status_text=text(status) or None, gate=text(gate) or None)


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    # A notice for the separate Stewart Island service does not describe this board.
    notices = re.sub(r"<tr\b.*?</tr>", "", page, flags=re.S)
    notices = re.sub(r"Stewart Island Flights (?:are )?(?:temporarily )?unavailable", "", notices, flags=re.I)
    require("</html>" in page and not re.search(
            r"unavailable|under maintenance|unable to load flights|�", notices, re.I) and
            not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|>Next<""", page, re.I),
            "Incomplete page or unexpected pagination")
    tables = re.findall(r'<table\b.*?</table>', page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>") == 2 and
            0 <= page.find("Air New Zealand") < page.index(tables[0]) < page.index(tables[1])
            < page.find("Stewart Island Flights"), "Missing or unexpected airline tables")
    board, skipped, finished = {}, [], []
    for raw in tables:
        # Keep the line break separating the operating number from its codeshares.
        raw = re.sub(r"<br\s*/?>", "|", raw.replace("&nbsp;", " ").replace("&middot;", "·"))
        # Isolate row markup so a broken tag in one flight cannot lose both tables.
        head, opening, body = re.split(r"(<tbody\b[^>]*>)", raw)
        body, tail = body.split("</tbody>")
        table = ET.fromstring(head + opening + "</tbody>" + tail)
        require(table.get("id") == "flights" and [c.tag for c in table] == ["thead", "tbody"]
                and len(table[0]) == 1 and table[0][0].tag == "tr", "Changed flight table")
        header = [text(c) for c in table[0][0]]
        require(header and header[0] in DIRECTIONS and header[1:] == ["Flight", "Time", "Status", "Gate"],
                "Changed flight columns")
        direction = DIRECTIONS[header[0]]
        require(direction not in board, "Repeated direction")
        records = re.findall(r"<tr\b.*?</tr>", body, re.S)
        require(len(records) == body.count("<tr") and
                not re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S).strip(), "Unexpected board text")
        board[direction] = []
        for pos, record in enumerate(records, 1):
            try:
                row = ET.fromstring(record)
            except ET.ParseError:
                code = re.search(r"\bNZ\s*\d{1,4}\b", record)
                skipped.append(f"{direction} row {pos} ({code[0] if code else 'unknown flight'}): invalid markup")
                continue
            if text(row) == "No more flights scheduled.":
                require(len(records) == len(row) == 1 and row[0].tag == "td"
                        and row[0].get("colspan") == "5" and text(row[0]) == text(row),
                        "Unverified end of flight schedule")
                finished.append(direction)
                continue
            try:
                require("�" not in record, "Unreadable flight text")
                board[direction].append(flight(row, direction))
            except ValueError as exc:
                label = text(row[1]) if len(row) > 1 else "unknown flight"
                skipped.append(f"{direction} row {pos} ({label}): {exc}")
    return board, skipped, finished


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--direction", choices=DIRECTIONS.values())
    parser.add_argument("--airport", help="exact displayed origin or destination, e.g. Christchurch")
    parser.add_argument("--flight", help="operating or codeshare number with airline code, e.g. NZ698")
    parser.add_argument("--json", action="store_true")

    def source():
        return provenance(URL, "Invercargill Airport")

    try:
        args = parser.parse_args(argv)
        airport = plain(args.airport)
        if args.airport is not None and not airport:
            raise Invalid("Specify the other airport")
        wanted = None
        if args.flight is not None:
            try:
                wanted = number(args.flight)
            except ValueError as exc:
                raise Invalid(str(exc)) from exc
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000)
        target = urlsplit(final)
        require(target.scheme == "https" and target.hostname == HOST and not target.query
                and target.path.removesuffix("/") == urlsplit(URL).path.removesuffix("/"),
                "Redirect changed the flight board")
        page = body.decode("utf-8")
        board, skipped, finished = parse(page)
        note = NOTE
        if finished:
            note += " No more flights scheduled: " + ", ".join(finished) + "."
        if skipped:
            note += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        unknown = [key for key, group in board.items() if not group and key not in finished]
        if unknown:
            note += " No readable flights for " + ", ".join(unknown) + ". Coverage unknown."
        if finished:
            note += " No flights listed for " + ", ".join(finished) + "."
        rows = [r for key, group in board.items() if not args.direction or key == args.direction
                for r in group if (not airport or airport == plain(r["other_airport"]))
                and (not wanted or wanted in map(number, [r["flight"], *r["codeshares"]]))]
        if not rows and unknown and (not args.direction or args.direction in unknown):
            raise ValueError("Unverified flight direction. " + note)
        if not rows and any(not args.direction or s.startswith(args.direction + " ") for s in skipped):
            raise ValueError("Unreadable flight may match. " + note)
        if (wanted or airport) and not rows and (board[args.direction] if args.direction else any(board.values())):
            raise Invalid("No matching readable flight. " + note)
        meta = source()
        meta.update(time_zone="Pacific/Auckland", flight_date=None, note=note,
                    counts={k: len(v) for k, v in board.items()}, total=len(rows), paging_complete=True,
                    unknown_directions=unknown)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, (nzfetch.ResponseTooLarge, nzfetch.UnexpectedReply)):
            code = 6
        return error_envelope(code, f"Flight board request failed: {exc}", source(), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify flight board: {exc}", source())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("{note} {time_zone} | {total} matching".format(**meta))
        print("Listed:", ", ".join(f"{key} {count}" for key, count in meta["counts"].items()))
        for r in data["results"]:
            clock = r["time_display"] or "time unknown"
            if r["time_revised"]:
                clock = f"{r['time_revised']} ({r['time_struck']} crossed out)"
            print(" | ".join([r["direction"], r["other_airport"], ", ".join([r["flight"], *r["codeshares"]]),
                              clock, r["status_text"] or "status unknown",
                              "Gate " + (r["gate"] or "unknown")]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
