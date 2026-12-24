#!/usr/bin/env python3
"""Read New Zealand Red Cross first aid course listings."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "first-aid.redcross.org.nz"
URL = f"https://{HOST}/book-course/"
OWNER = "New Zealand Red Cross"
NOTE = ("Published timetable only. Spaces, changes, update date and coverage beyond these rows "
        "are unknown. Listed duration may exclude online learning.")
NONE_LISTED = "Sorry but there are no results for the given date."


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).replace("\u200b", "").split())


def one(pattern, text):
    hits = re.findall(pattern, text, re.S)
    if len(hits) != 1 or not clean(hits[0]):
        raise ValueError("Missing or repeated course field")
    return clean(hits[0])


def options(page):
    if "</html>" not in page or "Book a first aid course" not in page:
        raise ValueError("Missing or incomplete course page")
    empty_page.no_next_page(page)
    rows = []
    for kind in ("region", "course"):
        body, = re.findall(fr'<select [^>]*id="id_{kind}"[^>]*>(.*?)</select>', page, re.S)
        items = re.findall(r'<option value="([A-Za-z0-9-]+)">(.*?)</option>', body, re.S)
        if (not items or len(items) + 1 != body.count("<option")
                or len(dict(items)) != len(items) or any(not clean(label) for _, label in items)):
            raise ValueError("Incomplete course or region options")
        rows.extend(dict(kind=kind, code=code, label=clean(label)) for code, label in items)
    return rows


def when(label, clock):
    day, time = clock.split()
    value = datetime.strptime(label + " " + time, "%d %B %Y %H:%M" if "," not in label
                              else "%d %b, %Y %H:%M").replace(tzinfo=NZ)
    if value.strftime("%a") != day or value.utcoffset() != value.replace(fold=1).utcoffset():
        raise ValueError("Inconsistent weekday or ambiguous time")
    return value


def session(row):
    fields = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
    if (len(fields) != 5 or row.count("<td") != 5 or row.count('class="course-time"') != 2
            or 'class="course-date"' not in row):
        raise ValueError("Changed session cells")
    date, start, end = map(clean, fields[:3])
    first = last = date
    if " - " in date:
        first, last = date.split(" - ")
        first += ", " + last.split(", ")[-1]
    a, b = when(first, start), when(last, end)
    if b <= a:
        raise ValueError("Reversed dates")
    return dict(start=a.isoformat(), end=b.isoformat())


def listings(page, region, course, choices, meta):
    labels = {}
    for kind, code in (("region", region), ("course", course)):
        lookup = {r["code"]: r["label"] for r in choices if r["kind"] == kind}
        if code not in lookup:
            raise Invalid(f"Unknown {kind} code. Use --options for exact codes.")
        if f'''option[value='{code}']").attr("selected", "selected")''' not in page:
            raise ValueError("Selections not confirmed")
        labels[kind] = lookup[code]
    header, *blocks = page.split('<h3 class="course__location">')
    if one("<h2>(.*?)</h2>", header) != labels["course"]:
        raise ValueError("Course heading changed")
    fee = one("<strong>Cost:</strong>(.*?)</li>", header)
    if not re.fullmatch(r"\$\d+\.\d\d", fee):
        raise ValueError("Unrecognised cost")
    duration = one("<strong>Duration:</strong>(.*?)</li>", header)
    if (len(blocks) != page.count("<table") or len(blocks) != page.count("</table>")
            or re.search(r"[?&]page=", page)):
        raise ValueError("Unexpected tables or pagination")
    if not blocks:
        empty_page.check(page, notice=NONE_LISTED)
    rows = []
    for block in blocks:
        venue = one(r"^(.*?)</h3>", block)
        address = one(r'<p class="text-small">(.*?)</p>', block.split("<table>")[0])
        table, = re.findall("<table>(.*?)</table>", block, re.S)
        heading, *items = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if (clean(heading) != "Date Start End Spaces Available"
                or len(items) + 1 != table.count("<tr") or len(items) + 1 != table.count("</tr>")):
            raise ValueError("Incomplete schedule or changed table headers")
        rows.extend(dict(venue=venue, address=address, **session(item)) for item in items)
    if len(rows) != page.count('class="course-date"'):
        raise ValueError("Missing course dates")
    if blocks and not rows:
        empty_page.check(page)
    rows.sort(key=lambda r: r["start"])
    today = datetime.now(NZ).date().isoformat()
    for row in rows:
        row["past_start_date"] = row["start"][:10] < today
    if rows and rows[-1]["past_start_date"]:
        raise ValueError("Only past start dates found")
    meta.update(labels, cost_nzd=fee[1:], duration=duration, timezone="Pacific/Auckland",
                latest_data=rows[-1]["start"][:10] if rows else None, notice=NOTE)
    if not rows:
        meta["notice"] += " No sessions listed for this course and region. Future dates and availability are unknown."
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--options", action="store_true", help="list region and course codes")
    parser.add_argument("--region")
    parser.add_argument("--course")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.options:
            if args.region is not None or args.course is not None:
                raise Invalid("Use --options alone")
        else:
            if not all(re.fullmatch("[A-Za-z0-9-]{1,100}", s or "") for s in (args.region, args.course)):
                raise Invalid("Use --options or supply --region and --course codes")
            url += "?" + urlencode(dict(course=args.course, region=args.region))
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], max_bytes=3000000, timeout=16, same_page=True)
        page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
        meta = provenance(url, OWNER)
        rows = options(page)
        if args.options:
            meta["notice"] = "Undated selector codes. Some combinations may have no listed dates."
        else:
            rows = listings(page, args.region, args.course, rows, meta)
        meta.update(total=len(rows), returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected schedule ({exc}). Check the course page.", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        if "course" in meta:
            print(meta["course"], meta["region"], "NZD", meta["cost_nzd"], meta["duration"], meta["timezone"])
        print(meta["notice"])
        for row in data["results"]:
            if "code" in row:
                print(row["kind"], row["code"], row["label"], sep=" | ")
            else:
                print(row["start"], row["end"], row["venue"], row["address"],
                      sep=" | ", end=" | PAST START DATE\n" if row["past_start_date"] else "\n")
        print(meta["returned"], "listed.", meta["notice"])
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
