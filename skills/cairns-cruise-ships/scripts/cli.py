#!/usr/bin/env python3
"""Read planned Cairns Seaport cruise calls in the dated Ports North schedule."""
import html, re, unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Ports North"
HOST = "portsnorth-web.s3.ap-southeast-2.amazonaws.com"
URL = f"https://{HOST}/CruiseSchedule.pdf"
AEST = timezone(timedelta(hours=10))
NOTICE = ("Published plans only. Current operations and coverage unknown. "
          "Cairns local time (AEST, UTC+10) assumed. Check flagged dates and times with the port.")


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pages(pdf):
    """Only accept the observed unencrypted Crystal Reports layout and ASCII maps."""
    require(pdf.startswith(b"%PDF-1.7") and pdf.rstrip().endswith(b"%%EOF")
            and b"/Title (Cruise Liner Schedule)" in pdf and b"/Encrypt" not in pdf, "Unexpected PDF")
    ids = re.findall(rb"/Contents \[ (\d+) 0 R +\]", pdf)
    counts = re.findall(rb"/Count (\d+)", pdf)
    require(0 < len(ids) == len(set(ids)) == pdf.count(b"/Type /Page\n") <= 50
            and counts and all(int(c) == len(ids) for c in counts), "Incomplete page list")
    maps = re.findall(rb"/ToUnicode (\d+) 0 R", pdf)
    require(len(set(maps)) == len(maps) == 2, "Unrecognised schedule fonts")
    streams = {}
    pattern = rb"(?m)^(\d+) 0 obj\n<<\n/Filter \[ /FlateDecode \]\n/Length (\d+)\n>>\nstream\n"
    for m in re.finditer(pattern, pdf):
        if m[1] not in ids + maps:
            continue
        decoder = zlib.decompressobj()
        end = m.end() + int(m[2])
        data = decoder.decompress(pdf[m.end():end], 100_000)
        require(m[1] not in streams and decoder.eof and not decoder.unused_data
                and pdf[end:].lstrip().startswith(b"endstream"), "Invalid compressed stream")
        streams[m[1]] = data.decode("ascii")
    for key in maps:
        mapping = streams[key]
        codes = re.findall(r"<(\w\w)> <(\w\w)> <(\w{4})>", mapping)
        total, = re.findall(r"(\d+) beginbfrange", mapping)
        require(codes and len(codes) == int(total) and all(a == b and c == "00" + a for a, b, c in codes),
                "Changed text encoding")
    return [streams[key] for key in ids]


def cells(page):
    # Crystal Reports emits the columns out of order. Td positions are relative
    # to the last text line origin, even across changes of typeface.
    require(re.findall(r"^.* cm$", page, re.M) == ["1 0 0 1 0 595.35 cm"], "Changed page scale")
    blocks = re.findall(r"^BT\n(.*?)\nET$", page, re.S | re.M)
    require(len(blocks) == page.count("BT\n") == page.count("\nET\n"), "Broken text block")
    for block in blocks:
        x = y = None
        for line in block.splitlines():
            if line.endswith(" Tm"):
                require(line.startswith("1 0 0 1 "), "Changed text scale")
                x, y = map(float, line.split()[4:-1])
            elif line.endswith(" Td"):
                dx, dy = map(float, line.split()[:-1])
                x += dx
                y += dy
            elif line.endswith(("Tj", "TJ")):
                token = r"\(((?:[^()\\]|\\[()])*)\)"
                require(x is not None and re.fullmatch(r"[\d.\[\] -]*", re.sub(token, "", line[:-2])),
                        "Unsupported text operator")
                text = "".join(re.findall(token, line[:-2])).strip()
                require(text and text.isprintable(), "Unknown cell")
                yield round(x, 2), round(-y, 2), text
            else:
                require(line.endswith((" sc", " Tf", " Tr")), "Unsupported layout")


DETAIL_COLUMNS = [(416, 490, "agent", ["Agent"]), (490, 560, "port_from", ["Port from"]),
                  (560, 630, "port_to", ["Port to"]), (630, 690, "loa_metres", [r"\(metres\)", "LOA"]),
                  (690, 755, "passenger_capacity", ["Passengers", "capacity"]),
                  (755, 830, "crew_capacity", ["capacity", "Crew"])]
DETAIL_ISSUE = "Unverified supplementary columns"


def call_details(row):
    # The right-hand columns have independent alignment and can be blank.
    details = {}
    for lo, hi, key, _ in DETAIL_COLUMNS:
        values = [value for x, value in row if lo <= x < hi]
        if not values:
            details[key] = None
            continue
        value, = values
        if key.endswith("_capacity"):
            require(value.isdecimal(), "Invalid capacity")
            details[key] = int(value)
        elif key == "loa_metres":
            require(re.fullmatch(r"\d+\.\d{2}", value), "Invalid length")
            details[key] = value
        else:
            details[key] = re.sub(r"\\([()])", r"\1", value)
    require(sum(v is not None for v in details.values()) == len(row), "Unknown call column")
    return details


def parse(pdf, now, missing_years=None, skipped=None):
    if skipped is None:
        skipped = []
    records = []
    stamps = set()
    year, month, number = None, None, 0
    content = pages(pdf)
    if missing_years is None:
        missing_years = []
    for page_no, page in enumerate(content, 1):
        columns = list(cells(page))
        printed = [(x, y, t) for x, y, t in columns if x < 416]
        # Optional columns must never change grouping or numbering in the timetable.
        extra = sorted((x, t) for x, y, t in columns if x >= 416 and y < 90)
        supplements = {y: [] for x, y, _ in printed if 20 <= x < 32 and 90 <= y < 570}
        verified = not any(x >= 416 for x, _, _ in columns) or (
            len(extra) == sum(len(labels) for _, _, _, labels in DETAIL_COLUMNS)
            and all([t for x, t in extra if lo <= x < hi] == labels
                    for lo, hi, _, labels in DETAIL_COLUMNS))
        for x, y, value in columns:
            if x >= 416 and 90 <= y < 570:
                nearby = [pos for pos in supplements if abs(y - pos) <= 3]
                if len(nearby) != 1:
                    verified = False
                    break
                supplements[nearby[0]].append((x, value))
        heads = sorted((x, t) for x, y, t in printed if y < 90)
        require([t for x, t in heads] == ["Vessel", "Day", "ARRIVAL", "Date", "Time", "Date",
                                          "DEPARTURE", heads[7][1], "CAIRNS SEAPORT", "Time"],
                "Unexpected timetable columns")
        title = re.fullmatch(r"CRUISE LINER SCHEDULE - (20\d\d)", heads[7][1])
        require(title, "Missing year")
        if title[1] != year:
            require(year is None or int(title[1]) == int(year) + 1, "Missing schedule year")
            year, month, number = title[1], None, 0
        stamp, = [t for x, y, t in printed if y >= 570]
        stamps.add(datetime.strptime(stamp, "Last updated: %d %B %Y at %I:%M %p"))
        body = sorted((y, x, t) for x, y, t in printed if 90 <= y < 570)
        before = number
        while body:
            y, x, text = body[0]
            if x < 20:
                month = datetime.strptime(text, "%B").month
                body.pop(0)
                continue
            row = sorted((col, val) for pos, col, val in body if pos - y <= 2)
            baseline = next((pos for pos, col, _ in body[:len(row)] if 20 <= col < 32), None)
            bounds = [(20, 32), (40, 55), (140, 160), (176, 200), (237, 270), (289, 325), (360, 400)]
            del body[:len(row)]
            # Keep sequence checks independent of whether the call is readable.
            number += 1
            require(20 <= row[0][0] < 32 and int(row[0][1]) == number, "Missing or repeated call")
            try:
                require(len(row) == len(bounds) and all(lo <= col < hi for (col, _), (lo, hi) in zip(row, bounds)),
                        "Partial or reordered call")
                _, ship, weekday, date_in, time_in, date_out, time_out = [v for _, v in row]
                arrival = datetime.strptime(date_in + " " + time_in, "%d %b %y %H:%M")
                departure = datetime.strptime(date_out + " " + time_out, "%d %b %y %H:%M")
                require(arrival.year == int(year) and arrival.month == month
                        and weekday in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), "Inconsistent call")
            except ValueError:
                name = next((v for col, v in row if 40 <= col < 55), "unknown vessel")
                skipped.append(f"{year} call {number} ({name}, page {page_no})")
                continue
            issues = []
            try:
                require(verified, DETAIL_ISSUE)
                details = call_details(supplements[baseline])
            except ValueError:
                details = call_details([])
                issues.append(DETAIL_ISSUE)
            if weekday != arrival.strftime("%a"):
                issues.append("Printed weekday differs from arrival date")
            if departure <= arrival:
                issues.append("Departure at or before arrival")
            records.append(dict(page=page_no, number=number, vessel=ship, printed_day=weekday,
                                arrival=arrival.isoformat(timespec="minutes"),
                                departure=departure.isoformat(timespec="minutes"), issues=issues, **details))
        # A standalone year has independent numbering. A gap within a
        # year's sequence still invalidates the document.
        require(year not in missing_years, "Missing calls on preceding page")
        if number == before:
            require(not number, "Empty continuation page")
            missing_years.append(year)
    require(records, "Schedule has no verifiable calls")
    modified, = stamps
    local = now.astimezone(AEST).replace(tzinfo=None)
    require(modified <= local, "Future update time")
    return records, modified, (local - modified).days, len(content)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="arrival month YYYY-MM")
    parser.add_argument("--ship", help="case-insensitive part of vessel name")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.month is not None and not re.fullmatch("20[0-9]{2}-(0[1-9]|1[012])", args.month):
        raise Invalid("Use YYYY-MM for the arrival month")
    if args.ship is not None and not plain(args.ship):
        raise Invalid("Supply a ship name")
    pdf, _, final = nzfetch.fetch_bytes(URL, timeout=16, max_bytes=1_000_000, allowed_hosts={HOST})
    require(final == URL, "Unexpected schedule redirect")
    now = datetime.now(timezone.utc)
    missing, skipped = [], []
    rows, stamp, age, count = parse(pdf, now, missing, skipped)
    matches = [r for r in rows if (not args.month or r["arrival"][:7] == args.month)
               and (not args.ship or plain(args.ship) in plain(r["vessel"]))]
    if not matches:
        require(not skipped and (not missing or (args.month and args.month[:4] not in missing)),
                "No verified match on partial schedule")
        raise Invalid("No matching call in this schedule. Service unknown.")
    meta = provenance(URL, OWNER, latest_data=stamp.isoformat(timespec="minutes"), retrieved_at=now.isoformat())
    warning = NOTICE + (" Schedule over 30 days old. May be stale." if age > 30 else "")
    if missing:
        warning += " Partial schedule. No verifiable calls for " + ", ".join(missing) + "."
    if skipped:
        warning += f" Skipped {len(skipped)} unreadable calls: " + ", ".join(skipped) + "."
    incomplete = [f"{r['vessel']} (page {r['page']}, call {r['number']})"
                  for r in rows if DETAIL_ISSUE in r["issues"]]
    if incomplete:
        warning += f" Withheld supplementary fields for {len(incomplete)} calls: " + ", ".join(incomplete) + "."
    meta.update(total=len(rows), returned=len(matches), pages=count, paging_complete=True,
                partial=bool(missing or skipped or incomplete), skipped_count=len(skipped), skipped=skipped,
                warning=warning, age_days=age, zone="Australia/Brisbane", zone_assumed=True)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = lookup(argv)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zlib.error, nzfetch.FetchError) as exc:
        code, message = 6, "Cannot verify the Ports North cruise schedule"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "calls across", m["pages"], "pages.", m["warning"])
        for r in data["results"]:
            fields = (("agent", "Agent"), ("port_from", "From"), ("port_to", "To"),
                      ("loa_metres", "LOA (m)"), ("passenger_capacity", "Passenger capacity"),
                      ("crew_capacity", "Crew capacity"))
            details = [f"{label} {r[key]}" for key, label in fields if r[key] is not None]
            print(f"Call {r['number']}", r["vessel"], r["printed_day"], r["arrival"], "to", r["departure"],
                  f"page {r['page']}", *r["issues"], *details, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
