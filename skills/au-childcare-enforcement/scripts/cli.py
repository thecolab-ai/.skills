#!/usr/bin/env python3
"""Read the Australian Government child care enforcement action register."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.education.gov.au"
URL = (f"https://{HOST}/early-childhood/providers/compliance-and-enforcement/"
       "enforcement-action-register")
OWNER = "Australian Government Department of Education"
CREDIT = "© Commonwealth of Australia, CC BY 4.0 with exclusions"
NOTICE = ("Published Family Assistance Law entries only. Dates are as printed and may be historical. "
          "Name matches do not establish identity, current status or compliance. "
          "Missing fields are unknown. Separate state registers and archives are excluded.")
LABELS = {
    "Provider": "provider",
    "Location": "location",
    "Service type": "service_type",
    "Type of sanction": "sanction",
    "Conditions of approval or grounds for sanction": "conditions_or_grounds",
    "Date of effect": "date_of_effect",
    "End date": "end_date",
    "Charge": "charge",
    "Plea": "plea",
    "Date charged": "date_charged",
    "Date of sentence": "date_of_sentence",
}
DATES = {"date_of_effect", "end_date", "date_charged", "date_of_sentence"}


STATES = {
    "nsw": "new south wales", "vic": "victoria", "qld": "queensland",
    "sa": "south australia", "wa": "western australia", "tas": "tasmania",
    "nt": "northern territory", "act": "australian capital territory",
}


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


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def search_text(text):
    return plain(text)


def location_matches(location, query):
    # A suburb can contain a state code (e.g. Belmont contains NT).
    for code, name in STATES.items():
        if query in (code, name):
            return plain(location.rsplit(",", 1)[-1]) in (code, name)
    return query in plain(location)


def entry(block, number):
    headings = re.findall(r"<h2\b[^>]*>(.*?)</h2>", block, re.S)
    if len(headings) != 1 or not clean(headings[0]) or re.search(r"<(?:s|strike|del)\b|line-through", block, re.I):
        raise ValueError("unverified heading or amended entry")
    row = dict(entry=number, heading=clean(headings[0]))
    fields = re.findall(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", block, re.S)
    if any(block.count(t) != len(fields) for t in ("<dt", "</dt>", "<dd", "</dd>")):
        raise ValueError("incomplete fields")
    for title, body in fields:
        key = LABELS.get(clean(title).rstrip(":"))
        if not key or key in row:
            raise ValueError("changed or repeated label")
        value = clean(body)
        if key in DATES and value:
            value = datetime.strptime(value, "%d %B %Y").date().isoformat()
            stamps = re.findall(r'<time\b[^>]*datetime="([^"]+)"', body)
            if len(stamps) != 1 or stamps[0][:10] != value:
                raise ValueError("inconsistent date")
        row[key] = value or None
    if not all(row.get(k) for k in ("provider", "location", "date_of_effect")):
        raise ValueError("missing provider, location or date of effect")
    if not (row.get("conditions_or_grounds") or row.get("charge")):
        raise ValueError("missing conditions, grounds or charge")
    if row.get("charge") and not row.get("sanction"):
        raise ValueError("missing sanction on charge entry")
    for key in LABELS.values():
        row.setdefault(key, None)
    return row


def parse(page, today):
    page = visible_html(page, markers={"comment": "<!-- -->", "script": "<script></script>",
                                       "template": "<template></template>"})
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|class="pager\b""", page, re.I)):
        raise ValueError("Unexpected, paginated or incomplete register")
    if re.search(r"<title\b[^>]*>[^<]*(?:unavailable|maintenance|error 50[0234]|"
                 r"bad gateway|gateway timeout|internal server error)", page, re.I):
        raise ValueError("Register unavailable")
    marker = 'id="block-gurney-views-block-childcare-enforcement-register"'
    if marker not in page:
        raise ValueError("Missing or hidden enforcement register")
    content = page.split("<h1", 1)[-1].partition("</main>")[0]
    intro, sep, register = content.partition(marker)
    if not sep or "</main>" not in page or "Enforcement action register" not in intro or "Family Assistance Law" not in intro:
        raise ValueError("Wrong enforcement register")
    stamps = re.findall(r"Last updated (\d{1,2}/\d{1,2}/\d{4})", clean(intro))
    if len(stamps) != 1:
        raise ValueError("Missing or repeated register date")
    updated = datetime.strptime(stamps[0], "%d/%m/%Y").date()
    if updated > today:
        raise ValueError("Future register update")
    # Drupal repeats closing dl tags within individual rows. Split at row wrappers instead.
    header, *blocks = re.split(r'<div class="views-row(?: [^"]*)?"[^>]*>', register)
    # The empty view ends immediately after the four dropdowns. A filtered
    # view cannot establish that the full register is empty.
    filters = re.findall(r'<select [^>]*name="field_eccc_(\w+)_value"[^>]*>(.*?)</select>', header, re.S)
    if not blocks and re.fullmatch(r"Now showing [01] - 0 of 0 services\.", clean(header).lstrip("> ")):
        if ("</div>" not in register or re.search(
                r"<!--|<script|<template|<form|<select|<a\b|<dl\b|views-row", register, re.I)):
            raise ValueError("Inconsistent zero count")
        return updated.isoformat(), [], []
    if filters or not blocks:
        expected = ["date_of_effect", "sanction_status", "type_of_sanction", "state_or_territory"]
        if ([name for name, _ in filters] != expected
                or any(re.findall(r'<option value="([^"]*)" selected="selected"', options) != ["All"]
                       for _, options in filters)):
            raise ValueError("Unexpected register filters")
    if not blocks:
        view = register.partition('<div id="block-gurney-monsidojs"')[0]
        before, end, tail = view.partition("</form>")
        if (not end or 'class="view-filters"' not in before
                or 'id="edit-submit-childcare-enforcement-register"' not in before
                or not re.fullmatch(r"(?:\s*</div>){5}\s*", tail)
                or re.search(r"<!--|<script|<template|views-row|view-header|view-content|<dl\b|"
                             r"unavailable|maintenance|unable to load|now showing", before, re.I)):
            raise ValueError("Unverified empty register")
        return updated.isoformat(), [], []
    counts = re.findall(r"Now showing 1 - ([0-9]+) of ([0-9]+) services\.", clean(header))
    if counts != [(str(len(blocks)), str(len(blocks)))]:
        raise ValueError("Incomplete register or additional pages")
    rows, skipped = [], []
    for i, block in enumerate(blocks, 1):
        block = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", block, flags=re.S | re.I)
        try:
            rows.append(entry(block, i))
        except ValueError as exc:
            headings = re.findall(r"<h2\b[^>]*>(.*?)</h2>", block, re.S)
            heading = clean(headings[0]) if len(headings) == 1 else None
            skipped.append(dict(entry=i, heading=heading, reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable enforcement entries")
    return updated.isoformat(), rows, skipped


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
    if final != url:
        raise ValueError("Unexpected register URL or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", type=search_text, help="text in entry heading or provider")
    location = parser.add_mutually_exclusive_group()
    location.add_argument("--location", type=search_text, help="state name/code or location fragment")
    location.add_argument("--location-contains", type=search_text, help="location fragment, even for state codes")
    parser.add_argument("--sanction", type=plain, help="exact Type of sanction label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        if "" in (args.name, args.location, args.location_contains, args.sanction):
            raise Invalid("Supply nonblank name, location or sanction text")
        page = fetch(URL)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        updated, rows, skipped = parse(page, today)
        selected = [r for r in rows if (not args.location or location_matches(r["location"], args.location))
                    and (not args.location_contains or args.location_contains in plain(r["location"]))
                    and (not args.sanction or args.sanction == plain(r["sanction"]))
                    and (not args.name or any(args.name in search_text(r[k]) for k in ("heading", "provider")))]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=updated)
        meta.update(total=len(rows)+len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, notice=NOTICE)
        if (today - datetime.fromisoformat(updated).date()).days > 180:
            meta["notice"] += " The latest update is over 180 days old. Information may be stale."
        if not rows:
            meta["notice"] += " No enforcement entries listed. Compliance unknown."
        elif not selected:
            message = "No matching published entry. Compliance and identity unknown."
            if args.sanction:
                message = "No exact published sanction label match for these filters. Missing labels unknown."
            if skipped:
                message = "No verified match in incomplete register. Skipped entries unknown."
            return error_envelope(6 if skipped else 2, message, meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify enforcement register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print("{publisher} | {licence}\n{source_url}\nUpdated {latest_data} | retrieved {retrieved_at}".format(**m))
        print("{returned} of {total} entries. {notice}".format(**m))
        if m["partial"]:
            print("Partial. Skipped {skipped_count} {skipped}".format(**m))
        for row in data["results"]:
            print("\n#{entry} {heading}".format(**row))
            for label, key in LABELS.items():
                if row[key] or key in ("service_type", "sanction", "end_date"):
                    print(label, row[key] or "unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
