#!/usr/bin/env python3
"""Read Waitangi Treaty Grounds admission and seasonal schedules."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from nztime import NZ

ROOT = "https://www.waitangi.org.nz"
URLS = {"prices": ROOT + "/book/waitangi-admissions", "hours": ROOT + "/visit/opening-hours"}
TIME = r"(?:[1-9]|1[0-2])(?::[0-5]\d)?[ap]m"
OWNER = "Waitangi Treaty Grounds"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def table(markup, heading):
    rows = [[text(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)]
            for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.S)]
    if (len(rows) < 2 or rows[0] != heading or any(len(row) != len(heading) for row in rows)
            or text(markup) != " ".join(v for row in rows for v in row)):
        raise ValueError("Unexpected columns")
    return rows[1:]


def prices(body, today):
    (intro, dates, matrix, note), = re.findall(
        r'(<h2[^>]*>Admission is valid .*?)<h3>Admission Pricing</h3>(.*?)'
        r'<table\b[^>]*>(.*?)</table>.*?<p>(.*?)</p>', body, re.S)
    start, end = text(dates).removeprefix("Prices from ").split(" - ")
    first, last = (datetime.strptime(d, "%d %B %Y").date() for d in (start, end))
    if not first <= today <= last:
        raise ValueError("Price period expired or not yet in force")
    validity, = re.findall(r"<h2[^>]*>(.*?)</h2>", intro, re.S)
    inclusions = [text(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", intro, re.S)]
    terms = text(note)
    if (not terms.startswith("*") or "parent or caregiver" not in terms or "groups or schools" not in terms
            or not any("paying adult" in x for x in inclusions)
            or not all(word in text(intro).lower() for word in ("guided tour", "cultural", "museum"))):
        raise ValueError("Missing admission conditions")
    headers = ["Ticket", "International", "NZ Resident (ID required)"]
    entries = table(matrix, headers)
    if [r[0].split()[0] for r in entries if r[0]] != ["Adult", "Youth", "Child"] or len(entries) != 3:
        raise ValueError("Ticket categories changed")
    rows = []
    for label, overseas, resident in entries:
        if not all(re.fullmatch(r"Free|\$\d+(?:\.\d\d)?", v) for v in (overseas, resident)):
            raise ValueError("Invalid price")
        if label != "Adult" and not re.fullmatch(r"(?:Youth|Child) \(\d+-\d+ inclusive\) \*", label):
            raise ValueError("Missing age band or condition marker")
        rows.append(dict(ticket=label, international=overseas, nz_resident=resident))
    warning = "Rates may change. Keep resident ID and accompaniment conditions with prices."
    if "under 12" in text(intro).lower() and "0-12 inclusive" in rows[-1]["ticket"]:
        warning += " The list says under 12 but the table includes age 12. Applicability at age 12 is unclear."
    return rows, dict(latest_data=first.isoformat(), valid_through=last.isoformat(), currency="NZD",
                      resident_column=headers[-1], validity=text(validity), inclusions=inclusions,
                      conditions=terms, warning=warning)


def seasons(group, entries):
    # Check that the ranges cover a non-leap calendar except Christmas, with no gaps or overlaps.
    days = set()
    rows = []
    for period, times in entries:
        start, end = period.strip("* ").split(" to ")
        a, b = (datetime.strptime(d + " 2001", "%d %B %Y").timetuple().tm_yday for d in (start, end))
        span = {1 + i % 365 for i in range(a - 1, b if b >= a else 365 + b)}
        if span & days:
            raise ValueError("Overlapping seasons")
        days |= span
        form = rf"{TIME} to {TIME}" if group == "Opening hours" else rf"{TIME}(?:(?:, | and ){TIME})*"
        if not re.fullmatch(form, times):
            raise ValueError("Changed schedule times")
        rows.append(dict(activity=group, period=period, times=times))
    christmas = datetime(2001, 12, 25).timetuple().tm_yday
    if days != set(range(1, 366)) - {christmas}:
        raise ValueError("Incomplete seasonal schedule")
    return rows


def hours(body):
    opening, tours = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    regular = table(opening, ["Dates", "Hours"])
    holidays = regular[-2:]
    if ([r[0] for r in holidays] != ["Christmas Day (25 December)", "Waitangi Day (6 February)"]
            or holidays[0][1] != "Closed" or "closed" not in holidays[1][1].lower()):
        raise ValueError("Holiday exception changed")
    rows = seasons("Opening hours", regular[:-2])
    rows.extend(dict(activity="Holiday exception", period=p, times=t) for p, t in holidays)
    guided, = re.findall(r"<h2[^>]*>(Guided Tour schedule \(\d+ mins\))</h2>", body)
    rows.extend(seasons(guided, table(tours, ["Dates", "Tour times"])))
    (label, content), = re.findall(r"<h2>(Cultural Performance schedule \(\d+ mins\))</h2>(.*?)"
                                  r"<h2>Whare Waka Café</h2>", body, re.S)
    shows = [text(p) for p in re.findall(r"<p>(.*?)</p>", content, re.S)]
    if text(content) != " ".join(shows):
        raise ValueError("Unrecognised performance details")
    rows.extend(seasons(label, [x.split(": ", 1) for x in shows]))
    note, = re.findall(r"\*\s*(Schedules are subject to change[^.]*Waitangi Week[^.]*\.)", text(body))
    return rows, dict(latest_data=None, schedule_note=note,
                      warning="No year or update date. Current times unknown. Keep both holiday exceptions "
                              "and Waitangi Week caveat. No 29 February tour or performance time confirmed.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=URLS)
    parser.add_argument("--json", action="store_true")
    url = ROOT

    def meta():
        return provenance(url, OWNER, licence="© Waitangi Treaty Grounds. No open licence found.")

    try:
        args = parser.parse_args(argv)
        url = URLS[args.command]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.waitangi.org.nz"}, timeout=16, max_bytes=500_000, same_page=True)
        if page.count("</html>") != 1 or "\ufffd" in page:
            raise ValueError("Incomplete page")
        empty_page.whole_list(page, aside=("Oops! Something went wrong while submitting the form.",))
        body, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
        if args.command == "prices":
            if body.count("<table") != 1:
                raise ValueError("Unexpected price tables")
            rows, info = prices(body, datetime.now(NZ).date())
        else:
            rows, info = hours(body)
        return result_envelope(rows, dict(meta(), total=len(rows), returned=len(rows), paging_complete=True,
                                          timezone="Pacific/Auckland", **info))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Missing, expired or changed Waitangi information. Check the source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} rows | Pacific/Auckland | {licence}".format(**info))
        print(info["warning"])
        if "currency" in info:
            print("NZD | {latest_data} through {valid_through}".format(**info))
            print(info["validity"], *info["inclusions"], sep="\n")
            print("Ticket | International |", info["resident_column"])
            print(info["conditions"])
            pattern = "{ticket} | {international} | {nz_resident}"
        else:
            print(info["schedule_note"])
            pattern = "{activity} | {period} | {times}"
        for row in result["results"]:
            print(pattern.format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
