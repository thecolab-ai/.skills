#!/usr/bin/env python3
"""Read Northern Territory standard ferry timetable rows from Island Connections."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.islandconnections.com.au"
BASE = f"https://{HOST}/"
URLS = {"mandorah": BASE + "darwin/ferry-information/timetable/",
        "groote": BASE + "groote-eylandt/ferry-information/timetable/"}
PORTS = {"mandorah": ("Cullen Bay", "Mandorah"),
         "groote": ("Groote Eylandt", "Bickerton Island", "Numbulwar")}
ALIASES = {"darwin": "Cullen Bay", "darwin (cullen bay)": "Cullen Bay",
           "groote": "Groote Eylandt", "bickerton": "Bickerton Island"}
OWNER = "Island Connections Northern Territory"
COPYRIGHT = "© Journey Beyond. All rights reserved."
DELETED = re.compile(r"line-through|<(?:s|del|strike)\b", re.I)
NOTES = {"mandorah": "Each column is a departure. The weekday asterisk and midnight date are unresolved.",
         "groote": "Keep the printed day group names. Specific operating weekdays for each group are unknown."}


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


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def cells(row, tag):
    pattern = rf"<{tag}\b[^>]*>(.*?)</{tag}>"
    content = re.sub(r"^<tr\b[^>]*>|</tr>$", "", row)
    if re.sub(pattern, "", content, flags=re.S).strip() or re.search(r"rowspan|colspan", row) or DELETED.search(row):
        raise ValueError("Unexpected cell layout")
    fields = [clean(c) for c in re.findall(pattern, row, re.S)]
    if not fields or any("\ufffd" in c for c in fields):
        raise ValueError("Unreadable cells")
    return fields


def clock(label):
    if not re.fullmatch(r"(?:[1-9]|1[0-2]):[0-5][0-9] ?(?:am|pm)(?: midnight)?", label):
        raise ValueError("Unrecognised departure or arrival")
    if "midnight" in label and label != "12:00 am midnight":
        raise ValueError("Ambiguous midnight")
    return label


def groote_cells(row, tag):
    values = cells(row, tag)
    if len(values) == 6 and not values[-1]:
        values.pop()
    if len(values) != 5:
        raise ValueError("Unexpected Groote columns")
    return values


def sailings(row, group):
    if group is None:
        day, outward, back = cells(row, "td")
        if (plain(day) not in ("daily", "fri, sat & public holiday eve")
                and not re.fullmatch(r"Mon\s*[-\u2010-\u2015\u2212]\s*Fri\*", day, re.I)):
            raise ValueError("Unrecognised day label")
        return [dict(day_label=day, origin=port, departure=clock(label), destination=None, arrival=None)
                for port, label in zip(PORTS["mandorah"], (outward, back))]
    depart, start, blank1, arrive, end = groote_cells(row, "td")
    if blank1 or start not in PORTS["groote"] or end not in PORTS["groote"] or start == end:
        raise ValueError("Unexpected ports or qualifiers")
    return [dict(day_label=group, origin=start, departure=clock(depart), destination=end, arrival=clock(arrive))]


def parse(page, route, origin, meta, now):
    if (f'<link href="{URLS[route]}" rel="canonical">' not in page or "</html>" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|load more|pagination""", page, re.I)):
        raise ValueError("Unexpected, paged or incomplete timetable page")
    stamp, = re.findall(r'"dateModified":"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified > now:
        raise ValueError("Invalid page change time")
    main, = re.findall(r"<h1>.*? ferry timetable</h1>(.*?)</main>", page, re.S)
    if route == "groote":
        main, _ = main.split("<span>Groote Eylandt Bus Service Timetable</span>")
    if len(re.findall(r"<span>Standard ferry timetable</span>", main, re.I)) != 1:
        raise ValueError("Missing or additional standard timetable")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", main, re.S)
    if len(tables) != (1 if route == "mandorah" else 2) or main.count("<table") != len(tables):
        raise ValueError("Unexpected number of ferry timetables")
    notes = [clean(t) for t in re.findall(r"<p\b[^>]*>(.*?)</p>", main.split("</table>")[-1].split("<h2")[0], re.S)
             if clean(t).startswith("*")]
    if route == "groote":
        for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", main.split("<table")[0], re.S):
            text = clean(paragraph)
            if "operate" in text or "subject to" in text:
                if DELETED.search(paragraph):
                    raise ValueError("Changed Groote service conditions")
                notes.append(text)
        if not all(any(word in t for t in notes) for word in ("weekends", "public holidays", "weather")):
            raise ValueError("Cannot verify Groote service conditions")
    else:
        # The second departure column is not an arrival. Use only a quoted trip time.
        for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", main.split("</table>")[-1], re.S):
            if DELETED.search(paragraph):
                continue
            sentence = re.split(r"(?<=\.) ", clean(paragraph), maxsplit=1)[0]
            if re.search(r"\b\d+ minute journey from cullen bay to mandorah\b", plain(sentence)):
                notes.append(sentence)
    if any("\ufffd" in n for n in notes):
        raise ValueError("Unreadable service conditions")
    seen, groups, skipped, results = set(), set(), [], []
    empty = []
    total = 0
    for table in tables:
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
        if len(rows) < (1 if route == "mandorah" else 2) or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
            raise ValueError("Incomplete schedule rows")
        header = cells(rows.pop(0), "th") if route == "mandorah" else groote_cells(rows.pop(0), "th")
        group = None
        if route == "mandorah":
            if header != ["Day", "Depart Cullen Bay", "Depart Mandorah"]:
                raise ValueError("Changed departure columns")
        else:
            group = header[0]
            if (not group.endswith(" Days") or group in groups or header[1:] != ["Depart", "", "", "Arrive"]
                    or groote_cells(rows.pop(0), "td") != ["Time", "", "", "Time", ""]):
                raise ValueError("Changed ferry group or columns")
            groups.add(group)
        if not rows:
            rest = re.sub(r"<tr\b[^>]*>.*?</tr>|</?t(?:head|body|foot)\b[^>]*>", "", table, flags=re.S)
            if rest.strip() or re.search("unavailable|unable to load", clean(main), re.I):
                raise ValueError("Unexpected content in empty timetable")
            empty.append(group or "Mandorah")
        for i, raw in enumerate(rows, 1):
            total += 1
            try:
                calls = sailings(raw, group)
                key = tuple(tuple(call.values()) for call in calls)
                if key in seen:
                    raise ValueError("Duplicate timetable row")
                seen.add(key)
                results.extend(c for c in calls if not origin or c["origin"] == origin)
            except ValueError as exc:
                skipped.append(f"{group or 'Mandorah'} row {i} ({clean(raw)[:120]}): {exc}")
    if not results:
        raise ValueError("No verifiable departures for this origin. " + " ".join(skipped))
    meta.update(latest_data=stamp, latest_data_kind="page modification", origin=origin,
                total_rows=total, returned=len(results), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped or empty), paging_complete=True, time_zone="Australia/Darwin",
                conditions=notes, warning=NOTES[route], page_over_year_old=now-modified > timedelta(days=366))
    if empty:
        meta["warning"] += f" No departures listed for {', '.join(empty)}. Service unknown."
    return result_envelope(results, meta)


def run(argv):
    meta = provenance(BASE, OWNER, licence=COPYRIGHT)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", type=plain, choices=URLS)
    parser.add_argument("--from", dest="origin", help="Departure port, including Darwin for Cullen Bay")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        ports = PORTS[args.route]
        origin = None
        if args.origin is not None:
            name = plain(args.origin)
            origin = next((p for p in ports if name == plain(p) or ALIASES.get(name) == p), None)
            if not origin:
                raise Invalid("Choose from " + ", ".join(ports))
        url = URLS[args.route]
        meta["source_url"] = url
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=700000,
                                             expect_json=False)
        target = urlsplit(final)
        if (target.scheme != "https" or target.hostname != HOST or target.port not in (None, 443)
                or target.path.rstrip("/") != urlsplit(url).path.rstrip("/") or target.query):
            raise ValueError("Unexpected timetable redirect")
        page = body.decode("utf-8")
        meta = provenance(url, OWNER, licence=COPYRIGHT)
        return parse(page, args.route, origin, meta, datetime.now(timezone.utc))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ferry timetable. {exc}", meta)


def main(argv):
    doc = run(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, COPYRIGHT, m["source_url"], "retrieved", m["retrieved_at"])
        print("Page modified", m["latest_data"], "Standard timetable only. ACST.", m["warning"])
        if m["page_over_year_old"]:
            print("Page over a year old. May be stale.")
        for note in m["conditions"]:
            print(note)
        print(m["returned"], "departures from", m["total_rows"], "table rows")
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for r in doc["results"]:
            print(r["day_label"], "|", r["origin"], r["departure"], "|",
                  r["destination"] or "", r["arrival"] or "")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
