#!/usr/bin/env python3
"""Read the default one-month Audax Australia event register."""
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://audax.org.au/ride/event-register/"
REGIONS = ("ACT", "National", "NSW", "Other", "QLD", "SA/NT", "TAS", "VIC", "WA")
HEAD = ["ID", "Region", "Name", "Date", "Ride Organiser", "Event Status", "Action"]
NOTE = ("One month from the printed filter date. Times as printed, zone unspecified. "
        "No status update time. Read all labels together. Places and operation unverified.")
UNSAFE = re.compile(r'<(?:s|strike|del)\b|\s(?:hidden\b|rowspan=|colspan=)|display\s*:\s*none|line-through', re.I)
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


def age_warning(days):
    return " This register starts more than a day ago. Some rides may have passed or changed." if days > 1 else ""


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


def calendar_day(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("use YYYY-MM-DD")
    return date.fromisoformat(value)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def event(block, start):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
    if (len(cells) != 7 or block.count("<td") != 7 or block.count("</tr>") != 1
            or UNSAFE.search(block) or "\ufffd" in html.unescape(block)):
        raise ValueError("changed, hidden or incomplete cells")
    number, region, name = map(text, cells[:3])
    if not re.fullmatch("[1-9][0-9]*", number) or region not in REGIONS or not name:
        raise ValueError("invalid event ID, region or name")
    ids = set(re.findall(r'data-id="([^"]*)"', cells[6]))
    if ids != {number}:
        raise ValueError("inconsistent action ID")
    # Drop only the moon-phase tooltip. A second date or note must not disappear.
    stamp = re.sub(r' [\U0001f311-\U0001f318] '
                   r'(?:(?:First |Last )?Quarter|Full|New|(?:Waxing|Waning) (?:Crescent|Gibbous)) Moon$',
                   "", text(cells[3]))
    moment = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
    if stamp != moment.strftime("%Y-%m-%d %H:%M") or not 0 <= (moment.date() - start).days <= 31:
        raise ValueError("date outside the register window")
    # The progress label alone misses cancellations in the status icon tooltip.
    status = cells[5]
    labels = " ".join(re.sub("[◼◻]", "", text(status)).split())
    progress = re.findall(r"<label>([^<]*)</label>", status)
    tooltips = re.findall(r'role="tooltip">([^<]*)</span>', status)
    if (len(progress) != 1 or len(tooltips) != len(re.findall(r"<i\b", status))
            or any(not any(c.isalnum() for c in text(v)) for v in progress + tooltips)):
        raise ValueError("unverified event status")
    return dict(event_id=number, region=region, name=name, date=stamp[:10],
                time=stamp[11:], event_status=labels)


def parse(page, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "<!--" in page or
            NEXT_LINK.search(page) or re.search(r"""[?&]page=|class="[^"]*pagination""", page, re.I)):
        raise ValueError("incomplete or paginated register")
    stamp, = re.findall(r'<input [^>]*id="filter_from_date"[^>]* value="([^"]+)"', page)
    start = calendar_day(stamp)
    if start > today:
        raise ValueError("stale or future register start")
    period, = re.findall(r'<select [^>]*id="filter_from_period"[^>]*>(.*?)</select>', page, re.S)
    if re.findall(r'<option [^>]*selected[^>]*>(.*?)</option>', period) != ["1 month"]:
        raise ValueError("changed register period")
    head, body = single_table(page)
    if [text(v) for v in re.findall(r'<th\b[^>]*>(.*?)</th>', head, re.S)] != HEAD:
        raise ValueError("changed register headings")
    blocks = re.split(r"(?=<tr\b)", body)[1:]
    if not blocks or body.count("</tr>") > len(blocks):
        raise ValueError("Incomplete table")
    rows, skipped = [], []
    ids = [re.search(r'<td\b[^>]*>\s*([0-9]+)\s*</td>', b) for b in blocks]
    counts = Counter(m[1] for m in ids if m)
    for pos, (block, match) in enumerate(zip(blocks, ids), 1):
        try:
            if match and counts[match[1]] > 1:
                raise ValueError("duplicate event ID")
            rows.append(event(block, start))
        except ValueError as exc:
            skipped.append(dict(row=pos, event_id=match[1] if match else None, reason=str(exc)))
    return stamp, rows, skipped


def single_table(page):
    if page.count('id="register_events_table"') != 1:
        raise ValueError("missing or duplicate register")
    table, = re.findall(r'<table\b[^>]*id="register_events_table"[^>]*>.*?</table>', page, re.S)
    head, body = table.split("</thead>")
    if (UNSAFE.search(head) or UNSAFE.search(body.split("<tr", 1)[0])
            or body.count("<tbody") != 1 or body.count("</tbody>") != 1):
        raise ValueError("unverified register table")
    return head, body


def sydney_today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=str.casefold, choices=[r.casefold() for r in REGIONS])
    parser.add_argument("--on", type=calendar_day, metavar="YYYY-MM-DD")
    parser.add_argument("--name", help="part of event name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Audax Australia", licence="Copyright Audax Australia. All rights reserved.")
    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if args.name is not None and not term:
            raise Invalid("Enter part of a name")
        today = sydney_today()
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["audax.org.au"], timeout=18, max_bytes=3000000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Unexpected redirect away from the requested source")
        page = body.decode("utf-8", "replace")
        start, rows, skipped = parse(page, today)
        results = [r for r in rows if term in plain(r["name"])
                   and (not args.region or args.region == r["region"].casefold())
                   and (not args.on or args.on.isoformat() == r["date"])]
        meta.update(window_start=start, note=NOTE + age_warning((today - calendar_day(start)).days), total=len(rows) + len(skipped), returned=len(results),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in incomplete register", meta)
            raise Invalid("No match in the default one-month register from " + start)
        return result_envelope(results, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone data required", meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Audax register ({exc})", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], m.get("skipped", ""), file=sys.stderr)
    else:
        print("Audax Australia", URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries from", m["window_start"], m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
