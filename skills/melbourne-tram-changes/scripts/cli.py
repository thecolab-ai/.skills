#!/usr/bin/env python3
"""Read the Yarra Trams planned disruptions calendar for Melbourne."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "yarratrams.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/planned-disruptions"
ZONE = "Australia/Melbourne"
COPYRIGHT = "© Yarra Journey Makers Pty Ltd trading as Yarra Trams. All rights reserved. Personal non-commercial use only."
COLUMNS = ["Date", "Time", "Routes affected", "Event / area", "Further information"]
NOTE = "Planned calendar only. Dates may include past events. No match cannot establish normal service."
HIDDEN = re.compile(r"""\shidden(?=[\s=]|$)|\saria-hidden\s*=\s*["']?true\b""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def search_key(text):
    """Normalise comparisons only, preserving the published wording."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(text or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def dates(text, month):
    values = []
    for part in text.split(" to "):
        if len(part.split()) == 3:
            part += f" {month.year}"
        day = datetime.strptime(part, "%A %d %B %Y").date()
        if day.strftime("%A") != part.split()[0]:
            raise ValueError(f"Weekday mismatch in {text}")
        values.append(day)
    if (len(values) > 2 or values[0] > values[-1]
            or values[0].replace(day=1) != month):
        raise ValueError(f"Ambiguous dates {text}")
    return values[0].isoformat(), values[-1].isoformat()


def notice(attrs, row, month):
    if HIDDEN.search(attrs):
        raise ValueError("Hidden calendar row")
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if len(cells) != len(COLUMNS) or row.count("<td") != len(COLUMNS):
        raise ValueError("Missing or extra calendar cells")
    if re.sub(r"<td\b[^>]*>.*?</td>", "", row, flags=re.S).strip():
        raise ValueError("Unexpected content outside calendar cells")
    label, time, _, area, _ = map(plain, cells)
    start, end = dates(label, month)
    routes = [plain(li) for li in re.findall(r"<li>(.*?)</li>", cells[2], re.S)]
    if not routes or " ".join(routes) != plain(cells[2]) or (
            routes != ["All Trams"] and not all(re.fullmatch("[0-9]+[a-zA-Z]?", r) for r in routes)):
        raise ValueError("Unrecognised affected routes")
    match = re.search(r'data-url="([^"]+)"', attrs)
    link = match[1].strip() if match else None
    if link is not None and not re.fullmatch(r"/service-changes/[a-zA-Z0-9_/-]+", link):
        raise ValueError("Unexpected notice URL")
    description = plain(re.sub(r'<a class="sr-only".*?</a>', "", cells[-1], flags=re.S))
    if not description:
        raise ValueError("Missing disruption information")
    return dict(date_label=label, start_date=start, end_date=end, time=time or None, routes=routes,
                area=area or None, information=description, detail_url=BASE + link if link else None)


def parse(page, route, meta, today, on=None, search=None):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "<h1>Planned Disruptions Calendar</h1>" not in page or "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete or unexpected calendar page")
    for rel in re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I):
        if "next" in rel.strip("\"'").casefold().split():
            raise ValueError("Unexpected pagination")
    guides = {r.casefold() for r in re.findall(r'<a href="/route-guides/route-([0-9]+[a-zA-Z]?)"', page)}
    sections = re.findall(r'<h2><div class="expanding-toggle">([^<]+)</div></h2>\s*'
                          r'<div class="expanding-view">\s*<div class="planned-disruptions">\s*'
                          r'<table[^>]*>(.*?)</table>', page, re.S)
    if (not sections or len(sections) != page.count("<table") or not guides
            or len(sections) != page.count('class="planned-disruptions"')):
        raise ValueError("Missing calendar tables or route guide")
    records, skipped, months, unverified = [], [], [], []
    for heading, table in sections:
        month = datetime.strptime(heading, "%B %Y").date()
        key = month.strftime("%Y-%m")
        if key in months:
            raise ValueError("Repeated calendar month")
        months.append(key)
        if any(HIDDEN.search(attrs) for attrs in re.findall(r"<t(?:head|body)\b([^>]*)>", table)):
            raise ValueError("Hidden calendar section")
        rows = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", table, re.S)
        if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
            raise ValueError("Incomplete calendar rows")
        hdr = [plain(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0][1], re.S)]
        if hdr != COLUMNS:
            raise ValueError("Changed calendar headings")
        # HTML permits rows directly under the table or a separate header group.
        # Keep checking the spaces between rows for unexpected notices.
        body = re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)
        if not re.fullmatch(r"\s*(?:<thead\b[^>]*>\s*</thead>\s*)?(?:<tbody\b[^>]*>\s*</tbody>\s*)?", body):
            raise ValueError("Unexpected calendar body")
        if len(rows) == 1:
            unverified.append(heading)
        for idx, (attrs, row) in enumerate(rows[1:], 1):
            try:
                records.append(notice(attrs, row, month))
            except ValueError as exc:
                cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
                label = plain(cells[3]) if len(cells) == len(COLUMNS) else ""
                if not label and cells:
                    label = plain(cells[0])
                skipped.append(f"{heading} row {idx} ({label or 'unnamed'}): {exc}")
    partial = bool(skipped or unverified)
    note = NOTE
    if unverified:
        note += " No rows to verify for " + ", ".join(unverified) + ". Disruptions unknown."
    meta.update(skipped=skipped, skipped_count=len(skipped), partial=partial, months=months, note=note)
    if not records and skipped:
        raise ValueError("No verifiable notices. " + skipped[0])
    if unverified and re.search(r"service unavailable|unable to load|failed to load", page, re.I):
        raise ValueError("Cannot verify empty calendar tables")
    known = guides | {r.casefold() for row in records for r in row["routes"]}
    if route and route.casefold() not in known:
        if partial:
            raise ValueError("Cannot verify route in partial calendar")
        raise Invalid("Unknown tram route in the public route guide and calendar")
    key = search_key(search)
    selected = [r for r in records
                if (not route or "All Trams" in r["routes"]
                    or any(v.casefold() == route.casefold() for v in r["routes"]))
                and (not on or r["start_date"] <= on <= r["end_date"])
                and (not key or any(key in search_key(r[k]) for k in ("area", "information")))]
    if records and partial and not selected:
        raise ValueError("Cannot verify matches in partial calendar. " + (skipped[0] if skipped else note))
    if on:
        if not selected and on[:7] not in months:
            raise Invalid("Date outside published calendar months")
        note += " Date matches use inclusive spans. Changes may apply on selected days only."
    if not records:
        note += " No notices listed in the published tables."
    elif not selected:
        note += " No matching rows in the published tables for these filters."
    latest = max((row["end_date"] for row in records), default=None)
    meta.update(latest_data=latest, time_zone=ZONE, route=route, on=on, search=search, local_date=today,
                all_dates_past=bool(latest and latest < today), total=len(records)+len(skipped), returned=len(selected),
                paging_complete=True, note=note)
    return result_envelope(selected, meta)


def read_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def run(argv):
    meta = provenance(URL, "Yarra Trams", licence=COPYRIGHT)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--route", help="Exact route number such as 86, includes All Trams notices")
    parser.add_argument("--on", help="Melbourne date YYYY-MM-DD within a listed span")
    parser.add_argument("--search", help="part of the event, area or further information")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.route is not None:
            match = re.fullmatch(r"(?:(?:route|tram)\s+)?([0-9]+[a-z]?)", args.route.strip(), re.I | re.ASCII)
            if not match:
                raise Invalid("Use the tram route number")
            args.route = match[1]
        if args.search is not None and not search_key(args.search):
            raise Invalid("Supply non-blank search text")
        if args.on is not None:
            try:
                if date.fromisoformat(args.on).isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use a valid YYYY-MM-DD date")
        today = datetime.now(ZoneInfo(ZONE)).date().isoformat()
        page = read_page(URL)
        return parse(page, args.route, meta, today, args.on, args.search)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing system time zone data for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    doc = run(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
        for issue in m.get("skipped", []):
            print("Skipped", issue, file=sys.stderr)
    else:
        print(COPYRIGHT, URL, "retrieved", m["retrieved_at"])
        print(ZONE, m["local_date"], m["note"])
        if m["all_dates_past"]:
            print("Stale calendar. All verified dates have passed.")
        print(f"{m['returned']} matching notices of {m['total']} rows across", *m["months"])
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in doc["results"]:
            print(row["start_date"], "to", row["end_date"], "|", row["time"] or "time unknown",
                  "|", ", ".join(row["routes"]), "|", row["area"] or "area unknown")
            print(row["information"], row["detail_url"] or "")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
