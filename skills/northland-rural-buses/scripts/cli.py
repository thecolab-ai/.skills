#!/usr/bin/env python3
"""Read one recurring Northland BusLink timetable, including return runs."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.buslink.co.nz"
BASE = "https://www.buslink.co.nz/bus-services"
FAR = BASE + "/far-north-link"
OWNER = "Northland Regional Council"
LICENCE = "© Northland Regional Council. Commercial reproduction requires permission. https://www.buslink.co.nz/copyright"
ROUTES = {
    'hikurangi': ('hikurangi-link/hikurangi-to-whangarei-via-te-kamo',
                  'Hikurangi to Whangārei via Te Kamo'),
    'bream-bay': ('bream-bay-link/kaiwaka-to-whangarei-via-mangawhai-waipu-and-ruakaka-and-back',
                  'Kaiwaka to Whangārei via Mangawhai, Waipū and Ruakākā and back'),
    'hokianga': ('hokianga-link/omapereopononi-to-kaikohe-and-back', 'Omapere/Opononi to Kaikohe and back'),
    'mid-north-2': ('mid-north-link/kaikohe-to-kerikeriwaipapa', 'Kaikohe to Kerikeri/Waipapa'),
    'mid-north-3': ('mid-north-link/kaikohe-to-waipapa-via-waitangi', 'Kaikohe to Waipapa via Waitangi'),
    'mangonui': ('far-north-link/mangonui-to-kaitaia-and-back', 'Mangonui to Kaitaia and back'),
    'ahipara': ('far-north-link/ahipara-to-kaitaia-and-back', 'Ahipara to Kaitaia and back'),
    'pukenui': ('far-north-link/pukenui-to-kaiataia-and-back', 'Pukenui to Kaiataia and back'),
    'kaitaia': ('far-north-link/kaitaia-service', 'Kaitaia service'),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def check_page(page, title):
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if ("</html>" not in page or list(map(text, headings)) != [title]
            or re.search(
                    r"""\bhref\s*=\s*["']?[^"'\s<>#]*(?:\?|&(?:amp;)?)page=\d+|"""
                    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|class="pagination""", page, re.I)):
        raise ValueError("Incomplete or unexpected BusLink page")


def parse_run(block):
    header, table = block.split('<table class="timetable-table">')
    table, _ = table.split("</table>", 1)
    name, period = map(text, re.findall(r"<h3>(.*?)</h3>", header, re.S))
    days, = map(text, re.findall(r"<h4>(.*?)</h4>", header, re.S))
    if not name or "�" in header or period not in ("(Morning - AM)", "(Afternoon - PM)") or not re.search(
            r"(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day", days):
        raise ValueError("Unknown timetable header")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete stop list")
    stops = []
    skipped = []
    warnings = []
    previous = 0
    previous_row = 0
    for i, row in enumerate(rows, 1):
        match = re.fullmatch(r'\s*<td>(.*?)</td>\s*<td class="timetable-time">([^<]+)</td>\s*', row, re.S)
        label = row.partition("</td>")[0]
        clock = match[2] if match else ""
        role = "Depart" if i == 1 else "Arrive" if i == len(rows) else None
        stop = text(re.sub(r"<b>.*?</b>", "", label))
        if role:
            stop = re.sub(rf"^{role}:?\s+", "", stop)
        if (row.count("<td") != 2 or "�" in html.unescape(row) or not stop
                or re.findall("<b>(.*?)</b>", label) != ([role + " "] if role else [])
                or not re.fullmatch(r"(?:0?[1-9]|1[012]):[0-5]\d", clock)):
            skipped.append(dict(row=i, stop=stop or "unnamed stop"))
            continue
        hour, minute = map(int, clock.split(":"))
        # Only check order. Do not turn the morning table's final 12:00 into midnight.
        order = (hour % 12 if "PM" in period else hour) * 60 + minute
        if order < previous:
            warnings.append(f"Published times run backwards at rows {previous_row}–{i}. Correct times unknown.")
        previous, previous_row = order, i
        stops.append(dict(stop=stop, time=clock, role=role))
    if skipped:
        labels = ", ".join(f"row {s['row']} ({s['stop']})" for s in skipped)
        warnings.append(f"Skipped {len(skipped)} unverifiable stops: {labels}. Times unknown.")
    return dict(heading=name, period=period, operating_days=days, stops=stops,
                skipped_stops=skipped, warnings=warnings)


def pickup_notes(page):
    # Bream Bay uses h3. Other routes wrap the h2 in a header div.
    headings = re.finditer(r'<h[23]\b[^>]*>([^<]+)</h[23]>\s*(?:</div>\s*)?', page)
    paragraph = re.compile(r'<p\b[^>]*>(.*?)</p>\s*', re.S)
    for heading in headings:
        label = text(heading[1])
        if (label in {"Route information", "Alternate stops", "Hail and ride", "Stops"}
                or label.rstrip(".") == "Please clearly signal the driver to stop"):
            lines = []
            pos = heading.end()
            while part := paragraph.match(page, pos):
                line = text(part[1])
                if line:
                    lines.append(line)
                pos = part.end()
            if not lines or any("�" in line for line in lines):
                raise ValueError("Unreadable route information")
            yield "\n".join([label, *lines])


def parse(page, service):
    check_page(page, ROUTES[service][1])
    blocks = page.split('<div class="timetable">')[1:]
    if not blocks or len(blocks) != page.count('class="timetable-table"'):
        raise ValueError("Missing or unrecognised timetable")
    runs = [parse_run(block) for block in blocks]
    tables = re.findall(r'<table class="timetable-table">(.*?)</table>', page, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", "".join(tables), re.S)
    if sum(row.count('class="timetable-time"') for row in rows) != page.count('class="timetable-time"'):
        raise ValueError("Unaccounted stop times")
    if not any(r["stops"] for r in runs):
        raise ValueError("No verifiable stop rows")
    if (len(runs) != len({(r["period"], r["operating_days"]) for r in runs})
            or len(runs) % 2 or len(runs) < (4 if service in ("mangonui", "kaitaia") else 2)
            or sum("AM" in r["period"] for r in runs) * 2 != len(runs)):
        raise ValueError("Incomplete or duplicate morning and afternoon runs")
    if service != "kaitaia":
        morning = sorted(r["operating_days"] for r in runs if "AM" in r["period"])
        afternoon = sorted(r["operating_days"] for r in runs if "PM" in r["period"])
        if morning != afternoon:
            raise ValueError("Unpaired operating days")
        for run in runs:
            if "PM" in run["period"] and any(
                    r["heading"] == run["heading"] and " to " in r["heading"] and "AM" in r["period"]
                    for r in runs):
                run["warnings"].append("Heading repeats the morning direction. Check the printed stop order.")
    notes = list(dict.fromkeys(map(text, re.findall(r'<div class="timetable--message">(.*?)</div>', page, re.S))))
    notes.extend(text(h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", page, re.S) if "holiday" in h.lower())
    if (not notes or not all(notes) or "�" in "".join(notes)
            or (service == "hikurangi" and not any("holiday" in n.lower() for n in notes))):
        raise ValueError("Missing timetable notes")
    notes.extend(pickup_notes(page))
    return runs, notes


def far_north_notes(page):
    check_page(page, "Far North Link")
    cards = re.findall(r'<h2 class="feature-card--heading">(.*?)</h2>\s*'
                       r'<div class="feature-card--text text-block">(.*?)</div>', page, re.S)
    if not cards or len(cards) != page.count('class="feature-card--heading"'):
        raise ValueError("Unrecognised Far North Link notices")
    notices, skipped = [], []
    for i, (heading, body) in enumerate(cards, 1):
        if "Lost property" in text(heading):
            continue
        if not text(heading) or not text(body) or "�" in html.unescape(heading + body):
            skipped.append(text(heading) or f"unnamed notice {i}")
            continue
        # A separate paragraph can carry a different day's exception.
        body = re.sub(r"</?(?:span|sup|u)\b[^>]*>", "", body)
        lines = map(text, re.split(r"</p>|<br\s*/?>", body))
        notices.append(dict(heading=text(heading), detail="\n".join(filter(None, lines))))
    return notices, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=ROUTES, type=lambda s: plain(s).replace(" ", "-"))
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        service = parser.parse_args(argv).service
        url += "/" + ROUTES[service][0]
        page = fetch(url)
        meta = provenance(url, OWNER, licence=LICENCE)
        runs, notes = parse(page, service)
        skipped = sum(len(r["skipped_stops"]) for r in runs)
        meta.update(service=service, timetable_date="unknown", timezone="Pacific/Auckland",
                    total_runs=len(runs), total_stops=skipped + sum(len(r["stops"]) for r in runs),
                    partial=bool(skipped), skipped=skipped,
                    paging_complete=True, notes=notes, council_url="https://www.nrc.govt.nz/",
                    caution="Undated recurring tables only. Service on a particular date is unknown. "
                            "Holiday schedules and other changes may override these times.")
        if url.startswith(FAR + "/"):
            url = FAR
            notices, missing = far_north_notes(fetch(url))
            meta["far_north"] = dict(provenance(url, OWNER, licence=LICENCE), notices=notices,
                                     skipped=len(missing), skipped_notices=missing)
            if missing:
                meta["partial"] = True
                meta["caution"] += (f" Skipped {len(missing)} unreadable Far North notices: "
                                    + ", ".join(missing) + ". Service exceptions unknown.")
        return result_envelope(runs, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check BusLink page format: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(m["licence"], m["council_url"])
        print(m["source_url"], m["retrieved_at"], m["timezone"])
        print(m["caution"], *m["notes"], sep="\n")
        if "far_north" in m:
            extra = m["far_north"]
            print(extra["source_url"], extra["retrieved_at"])
            for note in extra["notices"]:
                print(note["heading"], note["detail"], sep="\n")
        print(f'{m["total_runs"]} runs, {m["total_stops"]} stop rows on this single page')
        for r in data["results"]:
            print(r["heading"], r["period"], r["operating_days"])
            for warning in r["warnings"]:
                print("Warning:", warning)
            omitted = {s["row"] for s in r["skipped_stops"]}
            positions = range(1, len(r["stops"]) + len(omitted) + 1)
            for i, stop in zip((n for n in positions if n not in omitted), r["stops"]):
                print(f'{i:2}  {stop["time"]:>5}  {stop["role"] or "":6} {stop["stop"]}')
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
