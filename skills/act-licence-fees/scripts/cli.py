#!/usr/bin/env python3
"""Read the Australian Capital Territory driver and rider licence schedule."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from provenance import error_envelope, provenance, result_envelope

HOST = "www.accesscanberra.act.gov.au"
URL = f"https://{HOST}/driving-transport-and-parking/vehicle-and-transport-related-fees/driver-licence-fees"
OWNER = "Access Canberra © Australian Capital Territory"
LICENCE = "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
GROUPS = {
    "learner": "Learner licence fees",
    "provisional": "Provisional licence fees",
    "full": "Full licence fees",
    "other": "Other licence fees",
    "replacement": "Replacement licence fees",
    "assessment": "Driving assessment fees",
    "history": "Licence history search fees",
}
WARNING = ("Fees can change without notice. Published amounts only, concessions not applied. "
           "Filtered table data with whitespace normalised.")


WITHDRAWN = re.compile(r"<(?:s|strike|del|template|script|style)\b|\bhidden\b|line-through|"
                       r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def require(condition):
    if not condition:
        raise ValueError("incomplete or changed fee schedule")


class ScheduleCheck(HTMLParser):
    """Verify page boundaries and table visibility before extracting cells."""

    VOID = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.tables = 0

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "rel":
                require("next" not in (value or "").casefold().split())
        if tag not in self.VOID and (self.hidden or WITHDRAWN.search(self.get_starttag_text())):
            self.hidden.append(tag)
        if tag == "table":
            require(not self.hidden)
            self.tables += 1

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()


def parse(page, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(re.search(r"<h1\b[^>]*>Driver licence fees</h1>", page) and "</html>" in page
            and "<!--" not in page and "\ufffd" not in page)
    check = ScheduleCheck()
    check.feed(page)
    check.close()
    section, = re.findall(r"<h3>Fees</h3>(.*?)</main>", page, re.S)
    date, = re.findall(r"Fees are correct as at (\d{1,2} [A-Za-z]+ \d{4})\.", clean(section))
    as_at = datetime.strptime(date, "%d %B %Y").date()
    if as_at > today:
        raise ValueError("future fee schedule")
    tables = re.findall(r"<table\b[^>]*>.*?</table>", section, re.S)
    require(len(tables) == len(GROUPS) == check.tables == page.count("<table") == page.count("</table>"))
    rows, skipped, empty = [], [], []
    for (group, heading), table in zip(GROUPS.items(), tables):
        headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        require(headers == [heading, "Fee"])
        frame, body, tail = re.split(r"<tbody>(.*?)</tbody>", table, flags=re.S)
        require(not WITHDRAWN.search(frame + tail))
        if not body.strip():
            empty.append(heading)
            continue
        entries = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
        require(entries and len(entries) == body.count("<tr") == body.count("</tr>"))
        for position, entry in enumerate(entries, 1):
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", entry, re.S)
            item = clean(cells[0]) if cells else ""
            amount = clean(cells[1]) if len(cells) == 2 else ""
            if (not item or WITHDRAWN.search(entry) or entry.count("<td") != 2 or clean(entry) != f"{item} {amount}"
                    or not re.fullmatch(r"Nil|\$\d+(?:,\d{3})*(?:\.\d{2})?", amount)):
                skipped.append(dict(group=group, item=item or f"row {position}", position=position))
                continue
            rows.append(dict(group=group, section=heading, item=item, fee_aud=amount))
    return as_at.isoformat(), rows, skipped, empty


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def lookup(args):
    page = fetch_text(URL)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    as_at, rows, skipped, empty = parse(page, today)
    warning = WARNING
    if (today - datetime.fromisoformat(as_at).date()).days > 366:
        warning += " Old schedule. Current charges are unknown."
    selected = [r for r in rows if args.group in ("all", r["group"])]
    require(selected)
    if empty:
        warning += " Charges unknown in empty tables. " + ", ".join(empty)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=as_at)
    meta.update(total=len(rows) + len(skipped), partial=bool(skipped or empty), empty_tables=empty,
                skipped_count=len(skipped), skipped=skipped,
                returned=len(selected), currency="AUD", paging_complete=True, warning=warning)
    return result_envelope(selected, meta)


def display(data):
    m = data["meta"]
    print(OWNER, LICENCE, URL, "| fees as at", m["latest_data"], "| retrieved", m["retrieved_at"])
    print(m["warning"])
    print(m["returned"], "of", m["total"], "entries | all sections read")
    if m["skipped"]:
        print("Partial schedule. Skipped", m["skipped_count"], "unverified entries:")
        for entry in m["skipped"]:
            print(entry["group"], entry["item"], sep=" | ")
    for r in data["results"]:
        print(r["section"], r["item"], "AUD " + r["fee_aud"], sep=" | ")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=["all", *GROUPS])
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = str(exc) if code == 2 else "cannot verify fee schedule or dates"
        if code in (4, 5):
            message = f"network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
