#!/usr/bin/env python3
"""Look up Open Polytechnic withdrawal dates for a listed start and duration."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.openpolytechnic.ac.nz"
URL = f"https://{HOST}/study-with-us/how-to-apply/course-start-end-and-withdrawal-dates/"
OWNER = "Open Polytechnic of New Zealand"
HEADERS = ["Duration weeks", "Last date to withdraw with refund",
           "Last date to withdraw with no refund", "Course end date"]
NOTICE = ("Excludes micro-credentials. Match both the course start and duration. "
          "Refund eligibility, cutoff time and calendar update date are unknown.")
WITHDRAWN = re.compile(r"""\shidden(?=[\s=>])|aria-hidden\s*=\s*['"]?true\b|display\s*:\s*none|"""
                       r"visibility\s*:\s*(?:collapse|hidden)|line-through|"
                       r"<(?:s|strike|del|template|script|style|noscript)\b", re.I)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def record(values, month):
    first, weeks, refund, no_refund, last = values
    start, with_date, without_date, end = [datetime.strptime(s, "%d %b %Y").date()
                                           for s in (first, refund, no_refund, last)]
    if not weeks.isdecimal() or start.strftime("%B %Y") != month:
        raise ValueError("Invalid month or duration")
    if not start <= with_date <= without_date <= end or (end - start).days + 1 != 7 * int(weeks):
        raise ValueError("Dates disagree with sequence or duration")
    return dict(start=start.isoformat(), duration_weeks=int(weeks),
                withdraw_with_refund_by=with_date.isoformat(), withdraw_without_refund_by=without_date.isoformat(),
                end=end.isoformat())


def parse(page, empty=None, skipped=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    wrappers = re.findall(r"<t(?:able|head|body|foot)\b[^>]*>", page)
    if ("</html>" not in page or "does not include Micro-credentials" not in page
            or any(WITHDRAWN.search(html.unescape(tag)) for tag in wrappers)
            or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)
            or not tables or len(tables) != page.count("<table") or len(tables) != page.count("</table>")):
        raise ValueError("Missing or incomplete calendar or changed exclusions")
    rows = {}
    conflicts = set()
    if skipped is None:
        skipped = []
    months = []
    for table in tables:
        items = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
        if len(items) != table.count("<tr") or len(items) != table.count("</tr>"):
            raise ValueError("Truncated schedule")
        sections = {}
        month = None
        for number, item in enumerate(items, 1):
            cells = re.findall(r"<(t[hd])\b[^>]*>(.*?)</\1>", item, re.S)
            values = [clean(body) for _, body in cells]
            if not any(values) and len(values) in (1, 5) and not clean(item):
                continue  # spacer between months
            withdrawn = WITHDRAWN.search(html.unescape(item))
            if cells and all(tag == "th" for tag, _ in cells):
                if withdrawn or not values[0].startswith("Course start in ") or values[1:] != HEADERS:
                    raise ValueError("Changed withdrawal headings")
                month = values[0].removeprefix("Course start in ")
                if month in months:
                    raise ValueError("Repeated month")
                months.append(month)
                sections[month] = 0
                continue
            if not month or not cells or any(tag != "td" for tag, _ in cells):
                raise ValueError("Missing month header or mixed columns")
            sections[month] += 1
            label = f"{month} row {number} ({' / '.join(values[:2])[:60]})"
            try:
                if withdrawn or len(re.findall(r"<td\b", item)) != 5:
                    raise ValueError("Unverified calendar row")
                row = record(values, month)
            except ValueError:
                skipped.append(label)
                continue
            key = row["start"], row["duration_weeks"]
            if key in conflicts:
                skipped.append(label)
            elif key in rows:
                previous, previous_label = rows[key]
                if previous != row:
                    # No way to tell which set of deadlines is current.
                    conflicts.add(key)
                    del rows[key]
                    skipped.append(previous_label)
                skipped.append(label)
            else:
                rows[key] = row, label
        rest = re.sub(r"<tr\b[^>]*>.*?</tr>|</?t(?:head|body|foot)\b[^>]*>", "", table, flags=re.S)
        if rest.strip():
            raise ValueError("Unexpected calendar content")
        if not all(sections.values()):
            if empty is None:
                raise ValueError("Missing course starts for a published month")
            empty.extend(name for name, count in sections.items() if not count)
        if len(sections) != 3:
            raise ValueError("Incomplete quarterly table")
    sequence = [datetime.strptime(m, "%B %Y") for m in months]
    numbers = [t.year * 12 + t.month for t in sequence]
    if numbers != list(range(numbers[0], numbers[0] + len(numbers))):
        raise ValueError("Gap in calendar")
    return [rows[key][0] for key in sorted(rows)]


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--start", required=True, help="published start date or month (YYYY-MM-DD or YYYY-MM)")
    parser.add_argument("--weeks", type=int, help="listed course duration in weeks")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        try:
            stamp = args.start + "-01" if len(args.start) == 7 else args.start
            if date.fromisoformat(stamp).isoformat() != stamp:
                raise ValueError
        except ValueError:
            raise Invalid("Use YYYY-MM or YYYY-MM-DD for the course start") from None
        if args.weeks is not None and args.weeks < 1:
            raise Invalid("Duration must be a positive number of weeks")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected calendar redirect")
        page = raw.decode("utf-8", "replace")
        empty, skipped = [], []
        rows = parse(page, empty, skipped)
        requested_month = datetime.strptime(stamp, "%Y-%m-%d").strftime("%B %Y")
        today = datetime.now(NZ).date().isoformat()
        matches = [row for row in rows if row["start"].startswith(args.start)
                   and args.weeks in (None, row["duration_weeks"])]
        meta = provenance(URL, OWNER, latest_data=rows[-1]["start"] if rows else None)
        meta.update(first_start=rows[0]["start"] if rows else None, last_start=meta.get("latest_data"),
                    listed=len(rows) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(empty or skipped),
                    returned=len(matches), total=len(matches), paging_complete=True,
                    today_nz=today, timezone="Pacific/Auckland", notice=NOTICE)
        if empty:
            meta["notice"] += " No starts listed for " + ", ".join(empty) + ". Deadlines unknown."
        if skipped:
            meta["notice"] += f" Skipped {len(skipped)} rows with unverified or repeated dates. " + ", ".join(skipped)
        if empty and re.search(r"service unavailable|unable to load|down for maintenance|[?&]page=", page, re.I):
            raise ValueError("Unverified calendar")
        if requested_month in empty and not skipped:
            return result_envelope([], meta)
        if not rows and not skipped:
            raise Invalid("Month outside the listed calendar")
        if not matches and skipped:
            return error_envelope(6, "Cannot verify requested deadlines. " + meta["notice"], meta)
        if max(row["end"] for row in rows) < today:
            meta["notice"] += " Old calendar. All listed courses have ended."
        if not matches:
            return error_envelope(2, f"No listed combination. Starts span {rows[0]['start']} to {rows[-1]['start']}.", meta)
        for row in matches:
            row["past_dates"] = [field for field in ("withdraw_with_refund_by", "withdraw_without_refund_by", "end")
                                 if row[field] < today]
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify withdrawal calendar ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{meta['total']} of {meta['listed']} combinations | NZ dates | today {meta['today_nz']}")
        print(meta["notice"])
        for row in data["results"]:
            print(row["start"], row["duration_weeks"], "weeks")
            for key, label in (("withdraw_with_refund_by", "Withdraw with refund by"),
                               ("withdraw_without_refund_by", "Withdraw without refund by"), ("end", "Course end")):
                print(" ", label, row[key], "(past)" if key in row["past_dates"] else "")
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
