#!/usr/bin/env python3
"""Read weekly Melbourne metropolitan train works by published line group."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "transport.vic.gov.au"
URL = "https://transport.vic.gov.au/plan-a-journey/planned-works"
OWNER = "© Copyright State of Victoria (Department of Transport and Planning)"
LICENCE = "CC BY 4.0, exclusions apply. https://transport.vic.gov.au/website-terms/copyright"
ZONE = "Australia/Melbourne"
GROUPS = {
    "Cranbourne|Pakenham|Sunbury": "cranbourne-and-pakenham-line-disruptions",
    "Sandringham": "sandringham-line-disruptions",
    "Mernda|Hurstbridge": "mernda-and-hurstbridge-lines-disruptions",
    "Frankston|Stony Point": "frankston-and-stony-point-lines-planned-works",
    "Lilydale|Belgrave|Alamein|Glen Waverley": "belgrave-lilydale-and-alamein-lines-disruptions",
    "Werribee|Williamstown": "werribee-and-williamstown-lines-disruptions",
}
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WARNING = ("Whole line group. The source labels 'This week' and omits years. Confirm dates, hours "
           "and affected stretches on the linked pages. Planned works only, no live service status.")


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def entry(fragment):
    text = clean(re.sub(r"</(?:p|tr|td|li)>\s*<(?:p|tr|td|li)\b[^>]*>", " | ", fragment))
    links = []
    for path, label in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', fragment, re.S):
        if path.startswith("/"):
            path = "https://" + HOST + path
        if not path.startswith("https://" + HOST + "/") or not clean(label):
            raise ValueError("Unexpected notice link")
        links.append(dict(label=clean(label), url=html.unescape(path)))
    if not text or len(links) != len(re.findall(r"<a\b", fragment)):
        raise ValueError("Empty service change or unreadable link")
    return dict(text=text, links=links)


def panels(node):
    if isinstance(node, dict):
        if node.get("componentName") == "AccordionItem":
            fields = node["fields"]
            yield fields["Title"]["value"], fields["Content"]["value"]
        for value in node.values():
            yield from panels(value)
    elif isinstance(node, list):
        for value in node:
            yield from panels(value)


def table(fragment):
    markup, = re.findall(r"<table\b[^>]*>(.*?)</table>", fragment, re.S)
    if fragment.count("<table") != 1 or fragment.count("</table>") != 1:
        raise ValueError("Unexpected number of tables")
    header, *body = re.findall(r"<tr>(.*?)</tr>", markup, re.S)
    if not body or len(body) + 1 != markup.count("<tr"):
        raise ValueError("Incomplete table")
    return [clean(x) for x in re.findall(r"<th>(.*?)</th>", header, re.S)], body


def current(label, fragment, warnings=None):
    header, body = table(fragment)
    if not header or header[0] not in ("When", "When and which lines") or header[1:] != ["What's changing"]:
        raise ValueError("Unexpected current table")
    # Both cells explicitly report no disruptions, sometimes without a full stop.
    if len(body) == 1 and body[0] in ("<td>No planned disruptions.</td>" * 2,
                                      "<td>No planned disruptions</td>" * 2):
        if fragment.count("<tbody>") != 1 or "<tbody><tr>" + body[0] + "</tr></tbody>" not in fragment:
            raise ValueError("Incomplete no-disruption table")
        return dict(period="This week", passengers=label, changes=[])
    changes = []
    for pos, row in enumerate(body, 1):
        cells = re.findall(r"<td>(.*?)</td>", row, re.S)
        try:
            if len(cells) != 2 or row.count("<td") != 2 or not all(clean(cell) for cell in cells):
                raise ValueError("Missing or incomplete weekly change")
            if any(clean(cell).rstrip(".") == "No planned disruptions" for cell in cells):
                raise ValueError("Conflicting no-disruption cells")
            changes.append(entry(row))
        except ValueError as exc:
            if warnings is None or len(body) == 1:
                raise
            warnings.append(f"Skipped {label}, this week row {pos}: {exc}")
    if not changes:
        raise ValueError("No verifiable weekly changes")
    return dict(period="This week", passengers=label, changes=changes)


def forecast_cell(fragment, label, warnings):
    # Separate complete published paragraphs only. Keep the original
    # aggregate text and links for callers that read a cell as one record.
    fragment = re.sub(r"<p>(?:&nbsp;|\s)*</p>", "", fragment)
    paragraphs = re.compile(r"<p>.*?</p>", re.S)
    parts = paragraphs.findall(fragment)
    if len(parts) < 2 or paragraphs.sub("", fragment).strip():
        parts = [fragment]
    notices = []
    for pos, part in enumerate(parts, 1):
        try:
            notices.append(entry(part))
        except ValueError as exc:
            warnings.append(f"Skipped {label}, notice {pos}: {exc}")
    if not notices:
        return None
    if len(parts) == 1:
        return notices[0]
    return dict(text=" | ".join(n["text"] for n in notices),
                links=[link for n in notices for link in n["links"]], notices=notices)


def forecast(label, fragment, warnings):
    header, body = table(fragment)
    if header != ["Day", "Service change"] or len(body) != 7:
        raise ValueError("Missing or unexpected forecast days")
    spans = []
    end = 0
    for i, row in enumerate(body):
        cells = re.findall(r'<td(?: rowspan="([1-7])")?>(.*?)</td>', row, re.S)
        if (len(cells) != row.count("<td") or len(cells) != (1 if i < end else 2)
                or cells[0][0] or clean(cells[0][1]) != DAYS[i]):
            raise ValueError("Unexpected forecast cell")
        if i >= end:
            size, fragment_text = cells[1]
            end = i + int(size or 1)
            cell = forecast_cell(fragment_text, f"{label}, {DAYS[i]} cell", warnings)
            if cell:
                spans.append(dict(table_days=DAYS[i:end], **cell))
    if end != 7:
        raise ValueError("Invalid forecast row span")
    return dict(period=label, changes=spans)


def parse(page, group, today, warnings=None):
    if warnings is None:
        warnings = []
    if not page.rstrip().endswith("</html>") or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item""", page, re.I):
        raise ValueError("Incomplete page")
    raw, = re.findall(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    route = json.loads(raw)["props"]["pageProps"]["page"]["layout"]["sitecore"]["route"]
    stamp, title = route["updated"], route["fields"]["Title"]["value"]
    main, = re.findall(r"<main>(.*?)</main>", page, re.S)
    main = re.sub(r"<(script|style)\b.*?</\1>", "", main, flags=re.S)
    if (not stamp.endswith("Z") or title not in clean(main)
            or any(name not in title for name in group.split("|"))):
        raise ValueError("Wrong group or unknown update date")
    modified = datetime.fromisoformat(stamp[:-1] + "+00:00").astimezone(ZoneInfo(ZONE)).date()
    if modified > today:
        raise ValueError("Future page update")
    section, = re.findall(r"This week</h2>(.*?)<h2[^>]*>Plan your journey", main, re.S)
    intro, = re.findall(r"Four-week forecast(?:</strong>)?</h2>(.*?)<h2[^>]*>Replacement buses", main, re.S)
    rows = []
    if "<table" in section:
        rows.append(current(title, section, warnings))
    extra = re.sub(r"<table\b.*?</table>", "", section, flags=re.S)
    notes = entry(extra)
    buses = re.search(r"Replacement buses</h2>(.*?)<h2[^>]*>Other helpful resources", main, re.S)
    if buses and clean(buses[1]):
        try:
            notes["replacement_buses"] = entry(buses[1])
        except ValueError as exc:
            warnings.append(f"Skipped replacement bus resources: {exc}")
    periods = []
    for label, fragment in panels(route["placeholders"]):
        if label.endswith(" passengers") and label in clean(section) and "<table" not in section:
            rows.append(current(label, fragment, warnings))
        elif re.fullmatch(r"\d{1,2} [A-Z][a-z]+ to \d{1,2} [A-Z][a-z]+", label):
            periods.append(forecast(label, fragment, warnings))
        else:
            raise ValueError("Unrecognised accordion")
    if (not rows or len({r["passengers"] for r in rows}) != len(rows)
            or len(periods) < 4 or len(rows) != (1 if "<table" in section else clean(section).count(" passengers"))
            or [p["period"] for p in periods] != re.findall(r"\d{1,2} [A-Z][a-z]+ to \d{1,2} [A-Z][a-z]+", clean(intro))):
        raise ValueError("Missing weekly panels")
    # Compare labels with the local calendar without assigning hidden years to trips.
    monday = today + timedelta(days=7 - today.weekday())
    def aligned(first):
        for i, period in enumerate(periods):
            start = first + timedelta(weeks=i)
            dates = [d.strftime("%d %B").lstrip("0") for d in (start, start + timedelta(days=6))]
            if period["period"] != " to ".join(dates):
                return False
        return True

    warning = WARNING
    if not aligned(monday):
        if not any(aligned(monday + timedelta(weeks=i)) for i in range(-53, 2)):
            raise ValueError("Discontinuous weekly forecast labels")
        warning += " Forecast dates do not align with next week. 'This week' may be out of date."
    if (today - modified).days > 8:
        warning += " Page last updated over eight days ago."
    for row in rows:
        if not row["changes"]:
            warning += " " + row["passengers"] + ". No planned disruptions this week. Service status unknown."
    # Check calendar continuity above even when one table has no readable
    # entries. Never emit an empty forecast as a claim about service.
    verified = [period for period in periods if period["changes"]]
    if not verified:
        raise ValueError("No verifiable forecast cells")
    if len(verified) != len(periods):
        notes["unavailable_periods"] = [p["period"] for p in periods if not p["changes"]]
    return rows + verified, notes, stamp, title, warning


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("line", help="one line in " + ", ".join(GROUPS))
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        line = plain(args.line).removesuffix(" line")
        group = next((g for g in GROUPS if line in plain(g).split("|")), None)
        if not group:
            raise InputError("Unknown line. Choose one of " + ", ".join(GROUPS))
        url += "/" + GROUPS[group]
        page = fetch_text(url)
        warnings = []
        rows, notes, stamp, title, warning = parse(page, group, datetime.now(ZoneInfo(ZONE)).date(), warnings)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        if warnings:
            meta.update(partial=True, skipped=len(warnings), warnings=warnings)
            warning += " Some notices could not be verified. Service changes may be missing."
        meta.update(total=len(rows) + len(notes.get("unavailable_periods", [])),
                    returned=len(rows), paging_complete=True, heading=title,
                    page_notes=notes, warning=warning, time_zone=ZONE)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify weekly forecast: {exc}", provenance(url, OWNER))


def show(item):
    print(item["text"])
    for link in item["links"]:
        print(link["label"], link["url"])


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, LICENCE, m["source_url"], sep=" | ")
        print(f"{m['heading']} | {ZONE} | updated {m['latest_data']} | retrieved {m['retrieved_at']}")
        print(m["returned"], "of", m["total"], "tables.", m["warning"])
        if m.get("partial"):
            print(f"Skipped entries {m['skipped']}", *m["warnings"], sep="\n")
        show(m["page_notes"])
        if "replacement_buses" in m["page_notes"]:
            show(m["page_notes"]["replacement_buses"])
        for row in data["results"]:
            print(row["period"], row.get("passengers", ""))
            for item in row["changes"]:
                if "table_days" in item:
                    print("Table rows", ", ".join(item["table_days"]))
                for notice in item.get("notices", [item]):
                    show(notice)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
