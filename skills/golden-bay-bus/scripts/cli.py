#!/usr/bin/env python3
"""Read scheduled Go Bus Golden Bay departures and posted fares."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://gobusgoldenbay.co.nz/"
OWNER = "Go Bus Golden Bay"
URLS = {"timetable": ROOT + "timetables/", "fares": ROOT + "fares/", "faq": ROOT + "faq/"}
LICENCE = "© Go Bus Golden Bay. All rights reserved."
STANDARD = ["Nelson", "Richmond", "Motueka", "Riwaka", "Canaan", "Tākaka", "Wainui"]
LOCAL = ["Tākaka", "Pohara", "Tata Beach", "Wainui"]
ROUTES = {("Tākaka", "Nelson/Whakatū"): 7, ("Nelson/Whakatū", "Tākaka"): 7,
          ("Tākaka", "Wainui"): 4, ("Wainui", "Tākaka"): 4}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"gobusgoldenbay.co.nz"}, timeout=12, max_bytes=500000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def source(key, now):
    url = URLS[key]
    page = fetch(url)
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if page.count("</html>") != 1 or re.search(
            r"""\srel\s*=\s*(?:"[^"]*\bnext\b[^"]*"|'[^']*\bnext\b[^']*'|next\b)|[?&]page=\d""", page, re.I):
        raise ValueError("Incomplete or paged source")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Future page update")
    return page, provenance(url, OWNER, licence=LICENCE, latest_data=stamp)


def check_visible(raw):
    if re.search(r"<(?:s|strike|del|template)\b"
                 r"|<[^>]*(?:\shidden\b|display\s*:\s*none|line-through|visibility\s*:\s*hidden)", raw, re.I):
        raise ValueError("Hidden or withdrawn table entry")


def table(raw):
    pattern = r"<tr\b[^>]*>.*?</tr>"
    rows = re.findall(pattern, raw)
    if (not rows or len(rows) != raw.count("<tr") or len(rows) != raw.count("</tr>")
            or "rowspan" in raw or "colspan" in raw):
        raise ValueError("Changed table layout")
    check_visible(re.sub(pattern, "", raw))
    result = []
    for row in rows:
        cell_pattern = r"<t[dh]\b[^>]*>.*?</t[dh]>"
        cells = re.findall(cell_pattern, row)
        if len(re.findall(r"</?t[dh]\b", row, re.I)) != 2 * len(cells):
            result.append([])
            continue
        try:
            check_visible(re.sub(cell_pattern, "", row))
        except ValueError:
            result.append([])
            continue
        values = []
        for cell in cells:
            try:
                check_visible(cell)
                value = clean(cell)
                values.append(None if "\ufffd" in value else value)
            except ValueError:
                values.append(None)
        result.append(values)
    return result


def detail_rows(lines, fields, group, skipped):
    result = []
    for i, line in enumerate(lines, 1):
        if len(line) != len(fields) or not all(line):
            skipped.append(f"{group} row {i} ({next(filter(None, line), 'unnamed')})")
        else:
            result.append(dict(zip(fields, line)))
    return result


def faq_text(page):
    """Do not quote a condition from a hidden or struck-through paragraph."""
    def visible(match):
        try:
            check_visible(match.group())
        except ValueError:
            return " "
        return match.group()

    return clean(re.sub(r"<p\b[^>]*>.*?</p>", visible, page, flags=re.I))


def faq_detail(text, pattern):
    """Return a single supplementary operator statement when identifiable."""
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1 or "\ufffd" in matches[0].group():
        return None
    return " ".join(matches[0].groups()) or matches[0].group()


def fares(page, faq):
    if "All fares are in New Zealand dollars, include GST and are subject to change." not in clean(page):
        raise ValueError("Unverified fare terms")
    groups = re.findall(r'<h2 class="condensed">(.*?)</h2> <div [^>]+> <table [^>]*>(.*?)</table>', page)
    if page.count("<table") != 3 or [plain(clean(name)) for name, _ in groups] != [
            "standard fares", "takaka wainui local fares", "children"]:
        raise ValueError("Unexpected fare groups")
    rows, skipped = [], []
    for (name, raw), places in zip(groups, (STANDARD, LOCAL)):
        head, *matrix = table(raw)
        if (not head or head[0] != "" or [plain(h) for h in head[1:]] != [plain(p) for p in places]
                or len(matrix) != len(places)):
            raise ValueError("Unexpected fare headers")
        for expected, line in zip(places, matrix):
            aligned = len(line) == len(head) and plain(line[0]) == plain(expected)
            for i, destination in enumerate(head[1:], 1):
                blank = plain(expected) == plain(destination) or {expected, places[i - 1]} == {"Nelson", "Richmond"}
                if blank and (not aligned or not line[i]):
                    continue
                # A short row cannot safely map any of its prices to destinations.
                if not aligned or not re.fullmatch(r"\$[1-9]\d*(?:\.\d\d)?", line[i] or ""):
                    skipped.append(f"{clean(name)}: {expected} to {destination}")
                    continue
                rows.append(dict(group=clean(name), origin=line[0], destination=destination,
                                 price_nzd=float(line[i][1:])))
    total = len(rows) + len(skipped)
    header, *ages = table(groups[-1][1])
    if header != ["Age Range", "Price"] or len(ages) != 2:
        raise ValueError("Changed child fares")
    children = detail_rows(ages, ("age", "price"), "Children", skipped)
    text = faq_text(faq)
    adult, = re.findall(r"Adult fares to Wainui Bay are (?:[^.]|\.(?=\d))+\.(?=\s|$)", text)
    child, = re.findall(r"Children aged [^.]+ travel for half price (?:[^.]|\.(?=\d))+\.(?=\s|$)", text)
    onboard = faq_detail(text, r"(Can I buy my tickets as I board\? [^.]+\.) [^?]{0,300}?"
                               r"(There are no eftpos [^.]+\.)")
    return rows, dict(total=total, skipped=skipped, faq_onboard=onboard,
                      currency="NZD", gst_included=True, children=children, faq_wainui=adult, faq_children=child,
                      warning="Compare both sources. Wainui fares from Motueka and Riwaka and the rate for age 4 "
                              "may conflict. Actual fares unknown. Blank cells omitted. No fare calculations.")


def route_stops(start, end, parts, skipped):
    candidates = []
    names = Counter()
    for i, part in enumerate(parts, 1):
        row = part.split("</div> </div>", 1)[0] + "</div>"
        fields = [clean(x) for x in re.findall(r'<div class="col-[36] medium-text [^>]+>(.*?)</div>', row)]
        name = fields[0] if fields and fields[0] else "unnamed"
        if fields:
            names[plain(fields[0].rstrip("*"))] += 1
        label = f"{start} to {end} stop {i} ({name})"
        try:
            check_visible(row)
            stop, am, pm = fields
            value = am or pm
            if (not plain(stop) or "\ufffd" in stop or bool(am) == bool(pm)
                    or not value.endswith("am" if am else "pm")):
                raise ValueError("Incomplete stop")
            when = datetime.strptime(value, "%I:%M%p").time()
        except ValueError:
            skipped.append(label)
            continue
        candidates.append((stop, value, when, label))
    # If two stops conflict, neither can reliably be used in isolation.
    conflicts = {i for i, (stop, *_) in enumerate(candidates) if names[plain(stop.rstrip("*"))] > 1}
    for i, (_, _, when, _) in enumerate(candidates):
        for j, (_, _, earlier, _) in enumerate(candidates[:i]):
            if earlier > when:
                conflicts.update((i, j))
    for i, (stop, value, _, label) in enumerate(candidates):
        if i in conflicts:
            skipped.append(label + " duplicate or conflicting time")
            continue
        yield dict(origin=start, destination=end, stop=stop, time=value)


def timetable(page, faq):
    days, = re.findall(r"<p>Services operate ([^<]+)\.</p>", page)
    booking, = re.findall(r"Bookings are essential for stops marked\*\*\.", clean(page))
    routes = page.split('class="list-routes ')[1:]
    rows, skipped = [], []
    expected = {(plain(a), plain(b)): n for (a, b), n in ROUTES.items()}
    found = set()
    for block in routes:
        label, = re.findall(r'<div class="condensed sub-heading">([^<]+)</div>', block)
        count, = re.findall(r'condensed stop-text"> (\d+) stops', block)
        start, = re.findall(r'locations-text-start condensed uppercase"> ([^<]+) </div>', block)
        end, = re.findall(r'locations-text-end condensed uppercase"> ([^<]+) </div>', block)
        pair = plain(start), plain(end)
        if pair in found or int(count) != expected.get(pair) or clean(label).rstrip(".") != days:
            raise ValueError("Unexpected route, service days or stop count")
        found.add(pair)
        # Keep the opening tag so a hidden row cannot supply a departure.
        parts = re.split(r'(?=<div\b[^>]* row timetable-row"[^>]*>)', block)[1:]
        if len(parts) != int(count) or re.findall(r'small-text-heading text-center"> (\w+) </div>', block) != ["AM", "PM"]:
            raise ValueError("Timing columns changed")
        rows.extend(route_stops(start, end, parts, skipped))
    total = len(rows) + len(skipped)
    if found != set(expected) or total != page.count(' row timetable-row"'):
        raise ValueError("Incomplete route list")
    raw, = re.findall(r"<table[^>]*>(.*?)</table>", faq)
    headers, *stops = table(raw)
    if headers != ["Stop", "Location", "Address"] or len(stops) != 6:
        raise ValueError("Changed FAQ stops")
    locations = detail_rows(stops, ("stop", "location", "address"), "FAQ stops", skipped)
    text = faq_text(faq)
    holiday, = re.findall(r"Do you run on Christmas day\? (?:[^.]|\.(?=\d))+\.(?=\s|$)", text)
    wainui, = re.findall(r"Bookings are essential for all Wainui stops\.", text)
    arrival = faq_detail(text, r"Passengers need to report to the departure point [^.]+\.")
    airport = faq_detail(text, r"(We only go into the airport [^.,]+)(?:, so please [^.]+)?\.")
    connection = faq_detail(text, r"The Nelson bus arrives [^?]{1,300}?Wainui service leaves [^?]{1,60}?\. "
                                  r"It is the same bus [^.]+\.")
    return rows, dict(total=total, skipped=skipped, faq_arrival=arrival, faq_airport=airport,
                      faq_connection=connection,
                      days=days, booking=booking, faq_christmas=holiday, faq_wainui=wainui, faq_stops=locations,
                      warning="Schedules only. Current operation and exact boarding points unknown. Compare FAQ "
                              "addresses with timetable labels, especially Richmond and Nelson. No service guarantee.")


def lookup(mode, now):
    page, meta = source(mode, now)
    faq, info = source("faq", now)
    rows, notes = (fares if mode == "fares" else timetable)(page, faq)
    if not rows:
        raise ValueError("No verifiable bus records")
    meta.update(returned=len(rows), paging_complete=True, timezone="Pacific/Auckland", faq=info,
                partial=bool(notes["skipped"]), skipped_count=len(notes["skipped"]), **notes)
    for source_meta in (meta, info):
        if (now - datetime.fromisoformat(source_meta["latest_data"])).days > 366:
            meta["warning"] += " Over 366 days old: " + source_meta["source_url"]
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("timetable", "fares"))
    parser.add_argument("--json", action="store_true")
    url, owner = URLS["timetable"], OWNER
    try:
        args = parser.parse_args(argv)
        url = URLS[args.mode]
        data = lookup(args.mode, nztime.now())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify bus listing: {exc}"
        if code == 4:
            message += ". The operator can refuse cloud servers. Try a home connection."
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
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Updated", meta["latest_data"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], " | ".join(meta["skipped"]))
        info = meta["faq"]
        print("FAQ", info["source_url"], "updated", info["latest_data"], "retrieved", info["retrieved_at"])
        print(meta["faq_wainui"])
        for key in ("faq_arrival", "faq_airport", "faq_connection", "faq_onboard"):
            if meta.get(key):
                print(meta[key])
        if args.mode == "fares":
            print("NZD including GST", meta["children"], meta["faq_children"])
        else:
            print(meta["days"], meta["booking"], meta["faq_christmas"])
            for item in meta["faq_stops"]:
                print(item["stop"], item["location"], item["address"], sep=" | ")
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
