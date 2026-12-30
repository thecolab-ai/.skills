#!/usr/bin/env python3
"""Read the New Zealand Supreme Court upcoming cases calendar."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.courtsofnz.govt.nz"
URL = f"https://{HOST}/going-to-court/calendar/supreme-court"
NUMBER = r"SC [1-9]\d*/\d{4}"
INACTIVE = re.compile(
    r"""<(?:del|s|strike|template)\b|<[^>]*(?:[\s'"]hidden(?=[\s'"=>])|display\s*:\s*none|line-through)""", re.I)
NOTE = ("Published entries only. Freshness unknown. Dates may change or be past. "
        "Check the court page for changes and any publication restrictions.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def require(ok):
    if not ok:
        raise ValueError("Incomplete or changed Supreme Court calendar")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def hearing_dates(heading, month):
    labels = re.split(r"\s*[-\u2010-\u2015\u2212]\s*", heading)
    require(len(labels) in (1, 2) and len(labels[-1].split()) == 4)
    days = []
    for label in labels:
        if len(label.split()) == 2:
            label += " " + month
        elif len(label.split()) == 3:
            label += " " + month.split()[-1]
        day = datetime.strptime(label, "%A %d %B %Y").date()
        require(day.strftime("%A") == label.split()[0] and day.strftime("%B %Y") == month)
        days.append(day)
    require(days[0] <= days[-1])
    return days[0].isoformat(), days[-1].isoformat()


def parse_month(block, month, skipped):
    parts = re.split(r"<h3>(.*?)</h3>", block, flags=re.S)
    require(len(parts) >= 3 and not clean(parts[0]))
    candidates = []
    counts = Counter()
    for group, (heading, body) in enumerate(zip(parts[1::2], parts[2::2]), 1):
        label = clean(heading)
        try:
            dates = hearing_dates(label, month)
        except ValueError:
            dates = None
        # One heading may cover several separately numbered cases.
        require(not re.search(r"<h[1-46]\b", body))
        cases = re.split(r"<p>\s*<strong>(?:<br>)?Case number", body)
        require(len(cases) > 1 and not clean(cases[0]))
        for pos, case in enumerate(cases[1:], 1):
            reference = f"{month} group {group} item {pos}"
            field, closing, rest = case.partition("</p>")
            number = clean(field)
            if re.fullmatch(NUMBER, number):
                reference += f" (field {number})"
                # Count the printed field even if the summary is damaged.
                if dates:
                    counts[dates[0], number] += 1
            links = re.findall(r"<a\b[^>]*>(.*?)</a>", rest, re.S)
            linked = clean(links[0]) if len(links) == 1 else ""
            if (not dates or not closing or not re.fullmatch(NUMBER, number)
                    or not re.fullmatch(NUMBER, linked) or rest.count("<h5>Case name") != 1
                    or "\ufffd" in case or INACTIVE.search(heading + case)):
                skipped.append(reference)
                continue
            row = dict(hearing=label, start_date=dates[0], end_date=dates[1],
                       number_field=number, link_label=linked,
                       case_number=number if number == linked else None)
            candidates.append((reference, row))
    rows = []
    for reference, row in candidates:
        if counts[row["start_date"], row["number_field"]] > 1:
            skipped.append("duplicate " + reference)
        else:
            rows.append(row)
    return rows


def parse(page, blank_months=None, skipped=None):
    skipped = [] if skipped is None else skipped
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    require("</html>" in page and not re.search(r'rel\s*=\s*["\x27]?next\b|[?&]page=', page, re.I)
            and "Upcoming cases - Supreme Court</h1>" in page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    stamp, = re.findall(r"Latest updates (\d{1,2} \w+ \d{4})\.", main)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    index = re.findall(r'class="table-of-contents__link-text">([^<]+)</span>', main)
    headings = re.findall(r'class="accordion__header-text">([^<]+)</span>', main)
    blocks = re.findall(r'<div [^>]*class="block__description accordion__content [^>]*>(.*?)</div>', main, re.S)
    require(index and headings == index and len(index) == len(blocks) == len(set(index)))
    rows = []
    for month, block in zip(index, blocks):
        datetime.strptime(month, "%B %Y")
        if not block.strip():
            if blank_months is not None:
                blank_months.append(month)
            continue
        rows.extend(parse_month(block, month, skipped))
    # A missing name marker invalidates that case. Extra markers could
    # indicate an unrecognised boundary between two cases.
    if any(not block.strip() for block in blocks):
        require(not re.search(r"unavailable|unable to load|maintenance|failed to load", main, re.I))
        require(main.count("<h3>") == sum(block.count("<h3>") for block in blocks))
    require((rows or not skipped) and len(rows) + len(skipped) == main.count("Case number") >= main.count("<h5>Case name"))
    return updated, rows


def lookup(args, today):
    number = None
    if args.case is not None:
        text = args.case.strip().strip("\"'‘’“”").strip().upper()
        match = re.fullmatch(r"SC\s*[-\u2010-\u2015\u2212]?\s*([1-9][0-9]*)\s*/\s*([0-9]{4})", text)
        if not match:
            raise Invalid("Use --case 'SC N/YYYY'")
        number = f"SC {match[1]}/{match[2]}"
    if args.month is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", args.month):
        raise Invalid("Use --month YYYY-MM")
    page = read_source(URL)
    blank, skipped = [], []
    updated, rows = parse(page, blank, skipped)
    require(updated <= today)
    matches = [r for r in rows if (not args.month or r["start_date"][:7] == args.month)
               and (not number or number in (r["number_field"], r["link_label"]))]
    warning = NOTE
    if blank:
        warning = "Partial calendar. Hearings unknown for " + ", ".join(blank) + ". " + NOTE
    requested = datetime.strptime(args.month, "%Y-%m").strftime("%B %Y") if args.month else None
    empty_listing = not skipped and (not rows or requested in blank)
    if empty_listing:
        warning = "No hearings listed. Hearing status unknown. " + warning
    if skipped:
        warning = f"Partial calendar. Skipped {len(skipped)}. " + ", ".join(skipped) + ". " + warning
    return matches, dict(empty_listing=empty_listing, latest_data=updated.isoformat(), calendar_total=len(rows) + len(skipped), total=len(matches),
                         skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                         partial=bool(blank or skipped), time_zone="Pacific/Auckland", warning=warning,
                         all_dates_past=bool(matches) and all(r["end_date"] < today.isoformat() for r in matches),
                         number_conflicts=sum(r["case_number"] is None for r in matches))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="calendar month YYYY-MM")
    parser.add_argument("--case", help="exact SC case number, including either label in a conflict")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        rows, fields = lookup(args, datetime.now(NZ).date())
        if fields.pop("empty_listing") or rows:
            payload = result_envelope(rows, fields)
        elif fields["partial"]:
            payload = error_envelope(6, "Cannot verify a match. " + fields["warning"], fields)
        else:
            payload = error_envelope(2, "No matching calendar entry. A missing entry cannot rule out a hearing.", fields)
    except Invalid as exc:
        payload = error_envelope(2, str(exc), {})
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), {},
                                 retry_after=exc.retry_after)
    except ValueError:
        payload = error_envelope(6, "Calendar format, update date or case grouping could not be verified.", {})
    meta = payload["meta"]
    meta.update(provenance(URL, "Courts of New Zealand"))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(URL, "retrieved", meta["retrieved_at"])
        print("Latest updates", meta["latest_data"], "|", len(rows), "of", meta["calendar_total"],
              "entries | Pacific/Auckland | single page")
        print(meta["warning"])
        if meta["all_dates_past"]:
            print("All matching date ranges have ended.")
        for row in rows:
            print(row["hearing"], "|", row["case_number"] or
                  f"Number unconfirmed (field {row['number_field']}, link {row['link_label']})")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
