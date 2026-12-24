#!/usr/bin/env python3
"""Read one NSW port's published daily vessel movements."""
import unicodedata
import argparse
from datetime import date, datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.portauthoritynsw.com.au"
BASE = "https://www.portauthoritynsw.com.au"
PORTS = {"newcastle": "newcastle-harbour", "kembla": "port-kembla", "yamba": "port-yamba",
         "eden": "port-eden", "botany": "port-botany"}
OWNER = "Port Authority of New South Wales"
LICENCE = "Port Authority of NSW copyright. Check permission for copying, storage, publication or commercial use."
NOTICE = ("Scheduled movements only. Update time unknown. Year inferred, Australia/Sydney time assumed. "
          "Expected and In port are separate board fields. Times may change. Unsuitable for navigation.")
HEADERS = ["Date & Time", "Expected", "ARR / DEP", "Vessel", "Vessel type", "Agent", "From", "To", "In port"]
MOVES = ("arrival", "departure", "shift")
CLOCK = r"(?:[01]\d|2[0-3]):[0-5]\d"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def url(port):
    slug = PORTS[port]
    return f"{BASE}/port-operations/{slug}/{slug}-daily-vessel-movements"


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def schedule_time(label, now):
    # The board has weekday, day, month and clock only. Check the weekday too.
    pattern = r"([A-Z][a-z]{2}) (\d{1,2}) ([A-Z][a-z]{2}) (" + CLOCK + ")"
    match = re.fullmatch(pattern, label)
    if not match:
        raise ValueError("Unrecognised schedule clock")
    weekday, day, month, clock = match.groups()
    for delta in range(-1, 16):
        d = now.date() + timedelta(days=delta)
        if (d.day == int(day) and "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[d.month-1] == month
                and "Mon Tue Wed Thu Fri Sat Sun".split()[d.weekday()] == weekday):
            return datetime.fromisoformat(f"{d}T{clock}")
    raise ValueError(f"Stale or unverifiable board date: {label}")


def parse(page, source_url, now):
    if (f'<link rel="canonical" href="{source_url}"' not in page or "</html>" not in page
            or page.count("<table") != 1 or "\ufffd" in page
            or re.search(r"""class=['"][^'"]*\bpager\b""", page)):
        raise ValueError("Missing, paged, incomplete or different port board")
    empty_page.no_next_page(page)
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    header, body = table.split("<tbody>")
    fields = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if (fields != HEADERS or not body.rstrip().endswith("</tbody>") or len(lines) != body.count("<tr")
            or body.count("<td") != len(lines) * len(fields)):
        raise ValueError("Incomplete or changed movement table")
    if not lines:
        empty_page.check(page)
        if text(body):
            raise ValueError("Unrecognised text in an empty movement table")
    rows = []
    for line in lines:
        cells = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        label, expected, move, vessel, kind, _, origin, dest, present = cells
        if (not vessel or not kind or not (origin or dest) or move.lower() not in MOVES
                or present not in ("Yes", "No") or (expected != "N/A" and not re.fullmatch(CLOCK, expected))):
            raise ValueError("Missing vessel or changed movement fields")
        when = schedule_time(label, now)
        rows.append(dict(board_time=label, local_date=when.date().isoformat(), expected=expected,
                         movement=move, vessel=vessel, vessel_type=kind, origin=origin or None,
                         destination=dest or None, in_port=present))
    return rows


def date_filter(value, today):
    if value in ("today", "tomorrow"):
        return (today + timedelta(days=int(value == "tomorrow"))).isoformat()
    if value is not None:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise InputError("Supply today, tomorrow or YYYY-MM-DD") from None
    return value


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("port", choices=PORTS)
    parser.add_argument("--date", help="today, tomorrow or YYYY-MM-DD in NSW")
    parser.add_argument("--move", choices=MOVES)
    parser.add_argument("--vessel", help="vessel name fragment")
    parser.add_argument("--json", action="store_true")
    source = url("newcastle")
    try:
        args = parser.parse_args(argv)
        source = url(args.port)
        term = plain(args.vessel) if args.vessel is not None else None
        if term == "":
            raise InputError("Supply a vessel name fragment")
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(source, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=16, same_page=True)
        now = datetime.now(zone)
        day = date_filter(args.date, now.date())
        rows = parse(page, source, now)
        matches = [r for r in rows if (not day or r["local_date"] == day)
                   and (not args.move or r["movement"].lower() == args.move)
                   and (not term or term in plain(r["vessel"]))]
        if rows and not matches:
            raise InputError("No matching entry on this board. Other movements unknown.")
        meta = provenance(source, OWNER, licence=LICENCE, retrieved_at=now.isoformat())
        notice = NOTICE
        if not rows:
            notice += " No movements listed. Actual movements are unknown."
        cutoff = now.replace(tzinfo=None) - timedelta(hours=6)
        if any(datetime.fromisoformat(r["local_date"] + "T" + r["board_time"][-5:]) < cutoff for r in rows):
            notice += " Board includes movements over six hours old. Current status unknown."
        if args.port in ("botany", "yamba") or "duplicate listings" in page:
            notice += " Possible duplicate listings during the OnePort transition."
        if args.port == "eden":
            notice += " The port may withhold some movements for security reasons."
        if args.port == "botany":
            if "arrival times are at Botany Pilot Boarding Ground" not in page:
                raise ValueError("Missing Botany arrival reference")
            notice += " Arrivals refer to Botany Pilot Boarding Ground."
        meta.update(port=args.port, board_total=len(rows), returned=len(matches), paging_complete=True,
                    updated_at=None, first_listed=rows[0]["board_time"] if rows else None,
                    last_listed=rows[-1]["board_time"] if rows else None,
                    notice=notice, terms=BASE + "/terms-use")
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Source unavailable: {exc}", provenance(source, OWNER, licence=LICENCE),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify movement board: {exc}"
    return error_envelope(code, message, provenance(source, OWNER, licence=LICENCE))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{LICENCE} {meta['terms']}\n{meta['notice']}")
        print(f"{meta['returned']} of {meta['board_total']} board entries, {meta['first_listed']} to {meta['last_listed']}")
        for r in data["results"]:
            print(f"{r['board_time']} ({r['local_date']}) | {r['movement']} | {r['vessel']} ({r['vessel_type']}) | "
                  f"{r['origin'] or 'unknown'} to {r['destination'] or 'unknown'} | "
                  f"Expected {r['expected']} | In port {r['in_port']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
