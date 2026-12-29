#!/usr/bin/env python3
"""Read the City of Fremantle all-day parking table by name or car park ID."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import html
import unicodedata
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "City of Fremantle"
HOST = "www.fremantle.wa.gov.au"
URL = "https://" + HOST + "/services-and-support/parking-and-transport/parking-locations/"
PERTH = timezone(timedelta(hours=8))
COLUMNS = ["Car park", "Car park ID", "Price per day (Ticket machine)", "Price per day (EasyPark)"]
NOTE = ("All-day HTML table only. The linked fee schedule can cover other locations or conditions. "
        "Check signs, payment minimums and app fees. No bay availability, hours or total cost.")
HIDDEN = re.compile(r"<(?:del|s|strike|style|template|script|noscript)\b|<!--|\bhidden\b|"
                    r"display\s*:\s*none|line-through|visibility\s*:\s*collapse|\ufffd", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_text(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def fields(row, tag="td"):
    return [visible_text(s) for s in re.findall(fr"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S)]


def check_row(row, tag="td"):
    values = fields(row, tag)
    require(not HIDDEN.search(unescape(row)) and not re.search("colspan|rowspan", row, re.I) and
            len(values) == len(re.findall(r"<t[dh]\b", row, re.I)) == len(re.findall(r"</t[dh]>", row, re.I)) == 4
            and visible_text(row) == " ".join(v for v in values if v), "Unverified cells")
    return values


def canonical_id(number):
    return re.sub(r"\b0+(?=\d)", "", number)


def group_rates(group):
    name, number, *_ = check_row(group[0])
    require(name and re.fullmatch(r"[a-z][a-z .]*", plain(name)) and
            re.fullmatch(r"\d+[A-Z]?(?: & \d+[A-Z]?)*", number), "Missing name or ID")
    # Blank name and ID cells extend these particular rows in the City table.
    expected = ["p/day"]
    if canonical_id(number) == "31":
        require(plain(name) == "fishing boat harbour", "Unverified harbour group")
        expected = ["p/day (Mon-Fri) All Day Parking Area Only", "per hr (Sat & Sun)", "(3hr limit area) (Mon-Sun)"]
    if canonical_id(number) == "56":
        require(plain(name) == "norfolk street", "Unverified Norfolk group")
        expected = ["p/day (Mon-Fri)", "per hr (Sat & Sun)"]
    require(len(group) == len(expected), "Check continuation rows")
    charges = []
    for row, suffix in zip(group, expected):
        _, _, machine, app = check_row(row)
        for rate in (machine, app):
            require(re.fullmatch(r"\$\d+\.\d\d " + re.escape(suffix), rate.replace("p/ day", "p/day")),
                    "Check amount, unit or restriction")
        charges.append(dict(ticket_machine=machine, easypark=app))
    return dict(car_park=name, car_park_id=number, rates=charges)


def rates(markup):
    pattern = re.compile(r"<tr\b.*?</tr>", re.S)
    rows = pattern.findall(markup)
    outside = pattern.sub("", markup)
    require(len(rows) >= 1 and len(rows) == markup.count("<tr") == markup.count("</tr>") and
            not visible_text(outside) and not HIDDEN.search(outside) and check_row(rows[0], "th") == COLUMNS,
            "Incomplete table or changed columns")
    groups, skipped = [], []
    span_end = 0
    affected = set()
    for pos, row in enumerate(rows[1:], 1):
        for value in re.findall(r"""\browspan\s*=\s*['"]?\s*(\d+)""", row, re.I):
            span_end = max(span_end, pos + int(value) if int(value) else len(rows))
        if fields(row)[:2] == ["", ""] and groups:
            groups[-1].append(row)
        else:
            groups.append([row])
        if pos < span_end:
            affected.add(len(groups))
    candidates, counts = [], Counter()
    for pos, group in enumerate(groups, 1):
        first = fields(group[0])
        label = f"Group {pos} ({first[0] if first else 'unknown'})"
        if len(first) > 1:
            counts.update(canonical_id(first[1]).split(" & "))
        try:
            require(pos not in affected, "Overlapping rows")
            candidates.append((label, group_rates(group)))
        except ValueError as exc:
            skipped.append(f"{label}: {exc}")
    verified = []
    for label, item in candidates:
        if any(counts[n] != 1 for n in canonical_id(item["car_park_id"]).split(" & ")):
            skipped.append(label + ": duplicate ID")
        else:
            verified.append(item)
    require(verified, "No verified car parks")
    return verified, dict(total=len(groups), source_rows=len(rows)-1, verified=len(verified),
                          partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), paging_complete=True)


class Ancestors(HTMLParser):
    """Keep only tags still open at the all-day heading, ignoring inactive siblings."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.maps = []
        self.map_href = None

    def handle_starttag(self, tag, attrs):
        # The map label is plain text in a single link.
        self.map_href = None
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, unescape(self.get_starttag_text())))
        if tag == "a":
            links = [v for k, v in attrs if k == "href"]
            if len(links) == 1 and re.fullmatch(r"https://www\.fremantle\.wa\.gov\.au/document/[\w-]+/", links[0] or ""):
                self.map_href = links[0]
                self.link_text = ""

    def handle_data(self, data):
        if self.map_href:
            self.link_text += data

    def handle_endtag(self, tag):
        if (tag == "a" and self.map_href and self.link_text.strip() == "View or download parking location map"
                and not any(HIDDEN.search(markup) for _, markup in self.stack)):
            self.maps.append(self.map_href)
        self.map_href = None
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def parse(page, now):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    require(f'rel="canonical" href="{URL}"' in page and "</html>" in page and
            page.count("<table") == page.count("</table>") == 1 and
            not re.search(r"""rel\s*=\s*['"]?next""", page, re.I), "Missing, paged or changed location page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:[0-5]\d)", stamp),
            "Malformed page timestamp")
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(updated.tzinfo and updated <= now, "Future page")
    # Other accordions repeat the fee link. Only this panel can date the table.
    heading = "<h4>All day parking</h4>"
    before, _ = page.split(heading)
    parents = Ancestors()
    parents.feed(before)
    require(not any(HIDDEN.search(tag) for _, tag in parents.stack), "Inactive parking panel")
    panel, = [s for s in re.findall(r"<section\b.*?</section>", page, re.S) if heading in s]
    item, = [s for s in re.split(r'(?=<div\b[^>]*class="accordion-item[ "])', panel) if heading in s]
    prefix, section = item.split(heading)
    require('class="accordion-item' in prefix and 'class="accordion-body"' in prefix and
            'class="wysiwyg"' in prefix and not HIDDEN.search(panel.split(">", 1)[0] + prefix),
            "Unverified parking panel")
    first, rest = section.split("</table>")
    require(not HIDDEN.search(rest), "Unverified fee schedule")
    year = now.year - (now.month < 7)
    period = f"{year}-{str(year+1)[-2:]}"
    schedule, = set(re.findall(r'<a href="(https://www\.fremantle\.wa\.gov\.au/wp-content/uploads/[\w./-]+\.pdf)"'
                           r'[^>]*>\s*<span class="text">Car Parks Fee Schedule \| ' + period + r'</span>', rest))
    require(".." not in schedule, "Unexpected fee link")
    intro, table = first.split("<table")
    require("offer all day parking rates" in visible_text(intro) and not HIDDEN.search(intro), "Unverified introduction")
    rows, meta = rates("<table" + table + "</table>")
    # The City uses these same IDs on its location map. Return the public
    # document link without following it or assuming the file format.
    if len(parents.maps) == 1:
        meta["map_url"] = parents.maps[0]
    meta.update(latest_data=stamp, linked_schedule=period, schedule_url=schedule, currency="AUD",
                timezone="AWST (UTC+8)", note=NOTE)
    if now - updated > timedelta(days=400):
        meta["note"] += " Page over 400 days old. Confirm current fees."
    if schedule.endswith("Car-Parks-Fee-Schedule-2026-2027-V1.pdf") and any(
            "12B" in row["car_park_id"] for row in rows):
        meta["note"] += " Beach Street groups 12A and 12B. The 2026-27 V1 PDF lists 12a. Check 12B separately."
    return rows, meta


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def park_query(arg):
    if arg is None:
        return "", None
    query = plain(arg)
    if not any(c.isalnum() for c in query):
        raise Invalid("Enter a name or ID")
    # The same page calls Parry Street both car park 01 and ID 1.
    match = re.fullmatch(r"(?:car ?park )?(?:id )?#? *(\d+ *[a-z]?(?: *& *\d+ *[a-z]?)*)", query)
    if match:
        parts = match[1].replace(" ", "").upper().split("&")
        return None, canonical_id(" & ".join(parts))
    return re.sub(r"\bharbor\b", "harbour", query), None


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", help="Part of name or exact ID, e.g. 12A")
    parser.add_argument("--json", action="store_true")
    try:
        arg = parser.parse_args(argv).park
        name, number = park_query(arg)
        page = fetch(URL)
        rows, detail = parse(page, datetime.now(PERTH))
        if number is None:
            selected = [r for r in rows if name in plain(r["car_park"])]
        else:
            selected = [r for r in rows if number == canonical_id(r["car_park_id"])
                        or number in canonical_id(r["car_park_id"]).split(" & ")]
        if not selected:
            if detail["partial"]:
                raise ValueError(f"No verified match. Check {detail['skipped']}")
            raise Invalid("No matching name or ID in the all-day table")
        meta = provenance(URL, OWNER, licence="Copyright " + OWNER)
        meta.update(detail, returned=len(selected))
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Fremantle parking ({exc})", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "page edited", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "groups, AUD, Perth time")
        print(m["note"], m["linked_schedule"], m["schedule_url"])
        if "map_url" in m:
            print("Location map", m["map_url"])
        if m["partial"]:
            print("Partial |", *m["skipped"])
        for row in data["results"]:
            print(row["car_park_id"], row["car_park"])
            for pair in row["rates"]:
                print("Machine", pair["ticket_machine"], "| EasyPark", pair["easypark"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
