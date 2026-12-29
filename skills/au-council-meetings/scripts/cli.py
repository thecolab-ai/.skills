#!/usr/bin/env python3
"""Read meeting dates and document links on a council’s current InfoCouncil page."""
import unicodedata
import argparse
import html
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

COUNCILS = {
    "orange": ("Orange City Council", "orange.infocouncil.biz", "Australia/Sydney"),
    "georges-river": ("Georges River Council", "georgesriver.infocouncil.biz", "Australia/Sydney"),
    "whitehorse": ("Whitehorse City Council", "whitehorse.infocouncil.biz", "Australia/Melbourne"),
}
URL = "https://orange.infocouncil.biz/"
OWNER = "InfoCouncil public listing"
NOTICE = ("Current index only. Meeting dates are local, publication date unknown. Supplementary papers "
          "can have separate rows. Missing links and times are unknown. Meetings and files unconfirmed.")
MAX_AGE = timedelta(days=90)
KINDS = {"Agenda": "agenda", "Minutes": "minutes", "Attachments": "attachments"}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(label, term):
    # Keep literal substring searches. Only a separate word can stand for &.
    def alternate(value):
        return " ".join(re.sub(r"\band\b|&", " & ", value).split())

    text = plain(label)
    return term in text or alternate(term) in alternate(text)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--council", required=True, choices=COUNCILS)
    p.add_argument("--month", help="YYYY-MM within the listed year")
    p.add_argument("--meeting", help="part of meeting or committee name")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[012])", args.month):
        p.error("expected YYYY-MM")
    if args.meeting is not None and not plain(args.meeting):
        p.error("blank meeting name")
    return args


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def documents(cell, url):
    papers = []
    links = re.findall(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>', cell, re.S)
    if len(links) != cell.count("<a ") or clean(re.sub(r"<a .*?</a>", "", cell, flags=re.S)):
        raise ValueError("unrecognised document cell")
    for path, label in links:
        if not re.fullmatch(r"RedirectToDoc\.aspx\?URL=Open/\d{4}/\d{2}/[\w-]+\.PDF", path, re.I):
            raise ValueError("unexpected paper URL")
        papers.append(dict(label=clean(label), url=url + path))
    return papers


def meeting(raw, url, year):
    pairs = re.findall(r'<td class="bpsGrid(\w+)">(.*?)</td>', raw, re.S)
    cells = dict(pairs)
    if set(cells) != {"Date", "Committee", *KINDS} or len(pairs) != 5 or raw.count("<td") != 5:
        raise ValueError("meeting columns changed")
    name = clean(cells["Committee"])
    when = clean(cells["Date"]).split(" ", 3)
    if len(when) < 3 or not name or when[2] != str(year):
        raise ValueError("unexpected meeting date or name")
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(when[1]) + 1
    day = datetime(year, month, int(when[0])).date().isoformat()
    result = dict(meeting=name, date=day, local_time_text=when[3] if len(when) == 4 else None)
    for field, key in KINDS.items():
        result[key] = documents(cells[field], url)
    return result


def listing_years(today):
    return {str(today.year), str((today - MAX_AGE).year)}


def parse(raw, url, today):
    raw = visible_html(raw)
    paging = r"""\brel\s*=\s*(?:["'][^"'<>]*\s|["']?)next\b|[?&]page="""
    if "</html>" not in raw or "\ufffd" in raw or re.search(paging, raw, re.I):
        raise ValueError("truncated or paginated listing")
    for key, allowed in (("Committee", {"0"}), ("Month", {"0"}), ("Year", listing_years(today))):
        selection = re.findall(r'<select name="ddl' + key + r'"[^>]*>(.*?)</select>', raw, re.S)
        values = re.findall(r'<option selected="selected" value="([^"]*)"', selection[0]) if len(selection) == 1 else []
        if len(values) != 1 or values[0] not in allowed:
            raise ValueError(f"stale or unexpected {key} selection")
        if key == "Year":
            year = int(values[0])
    grids = re.findall(r'<table class="bpsGridMenu"[^>]*>(.*?)</table>', raw, re.S)
    if len(grids) != 1:
        raise ValueError("missing meeting index")
    grid = grids[0]
    items = re.findall(r'<tr class="bpsGridMenu(?:Alt)?Item">(.*?)</tr>', grid, re.S)
    if grid.count("<tr") != len(items) + 1 or grid.count("</tr>") != len(items) + 1:
        raise ValueError("empty or incomplete table, or unexpected paging")
    header = re.search(r'<tr class="bpsRowHeader">(.*?)</tr>', grid, re.S)
    if not header or clean(header[1]) not in {
        "Date Meeting Agenda Attachments Minutes",
        "Date Meeting Agenda Attachments (excluded from Agenda) Minutes",
        "Date Meeting name Agenda Minutes Attachments",
        "Meeting Date Meeting Agenda Minutes Attachments",
    }:
        raise ValueError("Unexpected meeting columns")
    # Committee names also occur in the selector and can mention maintenance.
    status = re.sub(r'<select\b.*?</select>|<td class="bpsGridCommittee">.*?</td>', "", raw, flags=re.S)
    if (re.search(r"service unavailable|unable to load", clean(raw), re.I)
            or re.search(r"scheduled maintenance", clean(status), re.I)):
        raise ValueError("Meeting index unavailable")
    if not items:
        if grid.strip() != header[0] or re.search(r"unavailable|maintenance", clean(raw), re.I):
            raise ValueError("Unexpected empty meeting index")
        return [], None, year, []
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            rows.append(meeting(item, url, year))
        except ValueError as exc:
            skipped.append(f"Row {pos} {clean(item)[:100]} ({exc})")
    if not rows:
        raise ValueError("No readable meetings")
    latest = max(r["date"] for r in rows)
    return rows, latest, year, skipped


def display(rows, meta):
    print(f"{meta['publisher']} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"{meta['timezone']} | listing year {meta['listing_year']} | {len(rows)} matching rows of {meta['listing_rows']} listed")
    for row in rows:
        print(f"{row['date']} {row['local_time_text'] or 'time unknown'} | {row['meeting']}")
        for kind in KINDS.values():
            for doc in row[kind]:
                print(f"  {kind} {doc['label']} {doc['url']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        args = arguments(argv)
        owner, host, zone = COUNCILS[args.council]
        url = f"https://{host}/"
        today = datetime.now(ZoneInfo(zone)).date()
        if args.month and args.month[:4] not in listing_years(today):
            raise InvalidInput("month outside the possible listing years")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[host], timeout=20, max_bytes=2_000_000)
        if final.removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Unexpected meeting index redirect")
        page = raw.decode("utf-8")
        listed, latest, year, skipped = parse(page, url, today)
        if args.month and not args.month.startswith(str(year)):
            raise InvalidInput(f"the current index only lists {year}")
        term = plain(args.meeting)
        rows = [r for r in listed if r["date"].startswith(args.month or "") and matches(r["meeting"], term)]
        if not rows and skipped:
            raise ValueError("No verified match in incomplete index")
        if not rows and listed:
            raise InvalidInput("no matching entries on the current index, check filters")
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid meeting index: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, owner, licence="No open licence identified")
    meta.update(latest_data=latest, listing_rows=len(listed) + len(skipped), listing_year=year, timezone=zone,
                total_count=len(rows), returned=len(rows), paging_finished=True, warning=NOTICE)
    if not listed:
        meta["warning"] = "No meetings listed. Schedule unknown. " + NOTICE
    elif today - datetime.fromisoformat(latest).date() > MAX_AGE:
        meta["warning"] = "Latest listed meeting over 90 days old. " + NOTICE
    if skipped:
        meta.update(partial=True, skipped=skipped, skipped_count=len(skipped))
        meta["warning"] += f" Partial list. Skipped {len(skipped)}: " + ", ".join(skipped)
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
