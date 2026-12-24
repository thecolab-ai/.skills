#!/usr/bin/env python3
"""Read the undated Air New Zealand board at Invercargill Airport."""
import argparse
import json
from pathlib import Path
import re
import sys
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


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    match = NUMBER.fullmatch(value)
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
    require(not shown or re.search(r"\b(?:[01]\d|2[0-3]):[0-5]\d\b", shown),
            "Unrecognised flight time")
    return dict(direction=direction, other_airport=text(place), flight=operating, codeshares=shares,
                time_display=shown or None, status_text=text(status) or None, gate=text(gate) or None)


def parse(page):
    require("</html>" in page and "�" not in page and
            not re.search(r'rel=["\x27]next|[?&]page=|>Next<', page, re.I),
            "Incomplete page or unexpected pagination")
    tables = re.findall(r'<table\b.*?</table>', page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>") == 2 and
            0 <= page.find("Air New Zealand") < page.index(tables[0]) < page.index(tables[1])
            < page.find("Stewart Island Flights"), "Missing or unexpected airline tables")
    board, skipped, finished = {}, [], []
    for raw in tables:
        # Keep the line break separating the operating number from its codeshares.
        raw = re.sub(r"<br\s*/?>", "|", raw.replace("&nbsp;", " ").replace("&middot;", "·"))
        table = ET.fromstring(raw)
        require(table.get("id") == "flights" and [c.tag for c in table] == ["thead", "tbody"]
                and len(table[0]) == 1 and table[0][0].tag == "tr", "Changed flight table")
        header = [text(c) for c in table[0][0]]
        require(header and header[0] in DIRECTIONS and header[1:] == ["Flight", "Time", "Status", "Gate"],
                "Changed flight columns")
        direction = DIRECTIONS[header[0]]
        require(direction not in board, "Repeated direction")
        board[direction] = []
        for pos, row in enumerate(table[1], 1):
            if (len(table[1]) == len(row) == 1 and row[0].get("colspan") == "5"
                    and text(row) == "No more flights scheduled."):
                finished.append(direction)
                continue
            try:
                board[direction].append(flight(row, direction))
            except ValueError as exc:
                label = text(row[1]) if len(row) > 1 else "unknown flight"
                skipped.append(f"{direction} row {pos} ({label}): {exc}")
    require(any(board.values()) or len(finished) == 2, "Empty flight board. Coverage unknown")
    return board, skipped, finished


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--direction", choices=DIRECTIONS.values())
    parser.add_argument("--flight", help="operating or codeshare number with airline code, e.g. NZ698")
    parser.add_argument("--json", action="store_true")

    def source():
        return provenance(URL, "Invercargill Airport")

    try:
        args = parser.parse_args(argv)
        wanted = None
        if args.flight is not None:
            try:
                wanted = number(args.flight.strip().upper())
            except ValueError as exc:
                raise Invalid(str(exc)) from exc
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=10, max_bytes=1_000_000)
        board, skipped, finished = parse(page)
        note = NOTE
        if finished:
            note += " No more flights scheduled: " + ", ".join(finished) + "."
        if skipped:
            note += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        if args.direction and not board[args.direction] and args.direction not in finished:
            raise ValueError("Selected table empty. Coverage unknown")
        rows = [r for key, group in board.items() if not args.direction or key == args.direction
                for r in group if not wanted or wanted in map(number, [r["flight"], *r["codeshares"]])]
        if wanted and not rows:
            raise Invalid("No matching readable flight. " + note)
        meta = source()
        meta.update(time_zone="Pacific/Auckland", flight_date=None, note=note,
                    counts={k: len(v) for k, v in board.items()}, total=len(rows), paging_complete=True,
                    unknown_directions=[k for k, v in board.items() if not v and k not in finished])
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
        print("Listed:", ", ".join(f"{key} {count or 'unknown'}" for key, count in meta["counts"].items()))
        for r in data["results"]:
            print(" | ".join([r["direction"], r["other_airport"], ", ".join([r["flight"], *r["codeshares"]]),
                              r["time_display"] or "time unknown", r["status_text"] or "status unknown",
                              "Gate " + (r["gate"] or "unknown")]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
