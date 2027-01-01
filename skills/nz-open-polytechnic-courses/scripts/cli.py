#!/usr/bin/env python3
"""Read an Open Polytechnic course calendar and displayed costs."""
import argparse
import calendar
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "www.openpolytechnic.ac.nz"
BASE = "https://" + HOST + "/qualifications-and-courses/"
OWNER = "Open Polytechnic of New Zealand"
RIGHTS = "© Open Polytechnic of New Zealand. Non-commercial unchanged use only with attribution."
NOTE = ("Pacific/Auckland dates. Availability is the page label, not confirmation of open enrolment or a place. "
        "Page update and fee year unknown. Costs approximate, fees only. $ as printed (NZD assumed). "
        "A displayed zero does not confirm free study. Check course conditions and other costs.")
UNSAFE = re.compile(r"\bhidden\b|display\s*:\s*none|line-through|visibility\s*:\s*collapse|"
                    r"<(?:s|strike|del|template|script|style|noscript)\b|opacity\s*:\s*0\b|\ufffd", re.I)


def require(ok):
    if not ok:
        raise ValueError("Unverified course data")


def one(pattern, body):
    value, = re.findall(pattern, body, re.S)
    return value


def text(s):
    return " ".join(html.unescape(s).split())


def list_item(page, name):
    return one(fr'<li\b[^>]*\sclass="{name}"[^>]*>.*?</li>', page)


def study_details(page):
    # Only use the printed summary labels, never numbers in explanatory popups.
    labels = {
        "level": ("courselevel", r"Level ([1-9]\d?)</span>"),
        "credits": ("credits", r"([1-9]\d{0,2}) Credits</span>"),
        "duration_weeks": ("workload workload-weeks", r"([1-9]\d?) weeks</span>"),
        "approx_hours_per_week": ("workload workload-hours",
                                  r'Workload - Approximately ([1-9]\d?) hours per <span class="info-label__nowrap">week(?=\s*(?:<|$))'),
    }
    details = {}
    for key, (name, pattern) in labels.items():
        try:
            item = list_item(page, name)
            require(item.count('class="info-label"') == 1)
            item = item.partition("<button")[0]
            item = item.replace('<div class="greyblock__icon" aria-hidden="true">', '<div>')
            require(not UNSAFE.search(html.unescape(item)))
            details[key] = int(one(r'<span class="info-label">' + pattern, item))
        except ValueError:
            details[key] = None
    return details


def costs(page, warnings):
    result = {"NZ Domestic": None, "NZ International": None}
    try:
        item = list_item(page, "cost")
        # Only the decorative icon is hidden on the published cost item.
        item = item.replace('<div class="greyblock__icon" aria-hidden="true">', '<div>')
        require(not UNSAFE.search(html.unescape(item)))
        box = one(r'<div class="costinfo rhdiv">(.*?)</li>', item)
        require("approximate cost for fees only" in box)
        parts = re.split(r'<div class="costamount(?: costamount--single-line)?">', box)[1:]
        require(parts and len(parts) == box.count('class="costtype"'))
        for label in result:
            matches = [p for p in parts if f'<span class="costtype">{label}</span>' in p]
            if len(matches) == 1:
                amount = re.match(r'^<span class="costamount-label">(\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?)\s+'
                                  r'<span class="costtype">', matches[0])
                if amount:
                    result[label] = amount[1]
        if len(parts) != sum(bool(v) for v in result.values()):
            warnings.append("One or more cost labels or amounts could not be verified.")
    except ValueError:
        warnings.append("Course costs unavailable or unverified.")
    for label, amount in result.items():
        if amount is None:
            warnings.append(label + " cost unknown.")
    return result


def intake(cell, month, year):
    short = calendar.month_abbr[month]
    require(not UNSAFE.search(html.unescape(cell)))
    state = one(fr'aria-label="{short} - (available|not available)"', cell)
    record = dict(month=f"{year}-{month:02d}", availability=state,
                  enrol_by=None, course_starts=None, course_ends=None)
    if state == "not available":
        require("availability-not-offered" in cell and ">Not available</span>" in cell
                and "availability-offered" not in cell and "availModal" not in cell
                and 'class="dates"' not in cell)
        return record
    require("availability-offered" in cell and "availability-not-offered" not in cell
            and f'data-open="availModal--{short}"' in cell and f'id="availModal--{short}"' in cell
            and f">{calendar.month_name[month]} enrolment dates</h2>" in cell
            and "block-type--open" in cell and cell.count('class="enrolment-dates') == 1)
    labels, dates = one(r'<div class="labels">(.*?)</div>\s*<div class="dates">(.*?)</div>', cell)
    require(cell.count('class="dates"') == 1)
    require([text(x) for x in labels.split("<br/>")] == ["Enrol by -", "Course starts -", "Course ends -", ""])
    by, start, end, tail = [text(x) for x in dates.split("<br/>")]
    require(not tail)
    deadline, first, last = [datetime.strptime(x, "%d %b %Y").date() for x in (by, start, end)]
    require(deadline <= first < last and (first.year, first.month) == (year, month))
    record.update(enrol_by=by, course_starts=start, course_ends=end)
    return record


def parse(page, url, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    require(one(r'<link rel="canonical" href="([^"]+)"', page) == url)
    title, code = one(r'<h1 class="hero-block__heading--text Course"[^>]*>([^<]*)</h1>\s*<h2>([^<]*)</h2>', page)
    title, code = text(title), text(code)
    require(title and "\ufffd" not in title and code.casefold() == url[len(BASE):].split("-")[0]
            and code == one(r'<meta name="op_externalcode" content="([^"]+)"', page)
            and title == text(one(r'<meta name="op_title" content="([^"]+)"', page)))
    item = list_item(page, "availability-bar")
    # Reject a withdrawn calendar, but isolate damaged cells in intake().
    wrappers = re.sub(r"<td\b.*?</td>", "", item, flags=re.S)
    require(not UNSAFE.search(html.unescape(wrappers)))
    table = one(r'<table class="coure-availabilities-table">(.*?)</table>', item)
    require(table.count("<tr") == table.count("</tr>") == 1)
    require("Monthly course availability for upcoming periods" in table)
    cells = re.findall(r'<td\b.*?</td>', table, re.S)
    require(len(cells) == 12 == table.count("<td") == table.count("</td>"))
    # The rolling calendar labels the year at January only.
    jan, = [i for i, c in enumerate(cells) if 'class="year-label"' in c]
    anchor = cells[jan]
    year = int(one(r'<span class="year-label" aria-label="Year (20\d\d)">\1</span>', anchor))
    require('aria-label="Jan - ' in anchor and "start-of-year" in anchor and table.count("year-label") == 1)
    entries, skipped, warnings = [], [], []
    for pos, cell in enumerate(cells):
        month = (pos - jan) % 12 + 1
        y = year - (pos < jan)
        try:
            entries.append(intake(cell, month, y))
        except ValueError:
            skipped.append(f"{y}-{month:02d} (calendar cell {pos + 1})")
    require(entries)
    through = f"{year:04d}-{12 - jan:02d}"
    if through < today.strftime("%Y-%m"):
        warnings.append("The published calendar has ended. Current availability unknown.")
    amounts = costs(page, warnings)
    meta = provenance(url, OWNER, licence=RIGHTS)
    meta.update(**study_details(page), course=title, code=code, costs=amounts, note=NOTE, january_year=year,
                calendar_through=through, page_updated=None, total=len(cells), returned=len(entries),
                skipped=skipped, skipped_count=len(skipped), partial=bool(warnings or skipped),
                paging_complete=True, warnings=warnings)
    return result_envelope(entries, meta)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("course", help="Exact course URL or its code-and-title slug")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        slug = args.course.removeprefix(BASE).removesuffix("/")
        if not re.fullmatch(r"[a-z0-9]*\d[a-z0-9]*-[a-z0-9][a-z0-9-]*", slug) or len(slug) > 200:
            raise Invalid("Supply the published course URL or exact lowercase slug, including the title")
        url = BASE + slug + "/"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=1500000)
        require(final == url)
        return parse(raw.decode("utf-8-sig"), url, datetime.now(NZ).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        if code == 6 and str(exc).startswith("HTTP 404 "):
            return error_envelope(2, "No course page at that address", provenance(url, OWNER))
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify course identity or availability calendar", provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(RIGHTS, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["code"], m["course"], m["returned"], "of", m["total"], "months.", NOTE)
        print("Level", m["level"] or "unknown", "| Credits", m["credits"] or "unknown",
              "| Duration (weeks)", m["duration_weeks"] or "unknown",
              "| Approx. hours per week", m["approx_hours_per_week"] or "unknown")
        for label, amount in m["costs"].items():
            print(label, amount or "Unknown")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], *m["warnings"])
        print("Month | Availability | Enrol by | Course starts | Course ends")
        for r in doc["results"]:
            print(*(v or "—" for v in r.values()), sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
