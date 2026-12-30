#!/usr/bin/env python3
"""Search public NZSL class listings on TeachSign."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.teachsign.org.nz"
URL = "https://www.teachsign.org.nz/learners/nzsl-class-listings"
OWNER = "New Zealand Sign Language Teachers Association"
LICENCE = "© NZSLTA. Restricted terms. Public class facts only."
NOTICE = ("Update date unknown. Listings may be outdated. NZ local times (NZST/NZDT assumed), "
          "cost as listed ($ assumed NZD). Session dates, fees and availability need confirmation.")
SIZE = 10
MAX_PAGES = 6


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


DAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
CLOCK = r"(?:1[012]|[1-9])[:.][0-5]\d ?[ap]m"
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
DAY_MONTH = rf"\d{{1,2}}(?:st|nd|rd|th)? {MONTH}"


def overview_facts(body, dates, times, warnings):
    # Only extract scheduling facts and level terms. Free text can include contacts.
    match = re.search(r"<strong>Course overview:</strong>(.*?)</p>", body, re.S)
    overview = clean(match[1]) if match else ""
    facts = []
    if not dates or not dates[0]:
        years = sorted(set(re.findall(r"\b20\d\d\b", overview)))
        if years:
            warnings.append("Undated listing. Overview mentions " + ", ".join(years))
        if re.search(r"\bdates?:? (?:TBC|TBD|to be confirmed)\b", overview, re.I):
            facts.append("Date to be confirmed")
    term = re.search(rf"Term \d+ Dates: ({DAY_MONTH} [-–] {DAY_MONTH})", overview)
    if term:
        facts.append(term[0])
        printed = re.sub(r"(\d)(?:st|nd|rd|th) ", r"\1 ", term[1]).replace("–", "-")
        if dates and dates[0] and printed != " - ".join(re.findall(DAY_MONTH, dates[0])):
            warnings.append("Overview dates differ from listing")

    def clocks(value):
        return [plain(t).replace(".", ":").replace(" ", "") for t in re.findall(CLOCK, value, re.I)]

    for slot in re.finditer(rf"\b({DAY})s? \(?({CLOCK} [-–] {CLOCK})\)?", overview, re.I):
        facts.append(slot[0])
        if dates and dates[0] and any(day != slot[1].title() for day in re.findall(DAY, dates[0])):
            if "Overview weekday differs from listing" not in warnings:
                warnings.append("Overview weekday differs from listing")
        if clocks(slot[2]) not in [clocks(t) for t in times]:
            if "Overview times differ from listing" not in warnings:
                warnings.append("Overview times differ from listing")
    if re.search(r"\bbeginners?\b", overview, re.I):
        facts.append("Mentions beginner")
    return facts


def card(block, url):
    head, body = block.split('<div class="classContent">')
    if "\ufffd" in block or re.search(r"<(?:del|s|strike)\b|text-decoration[^>]*line-through", block, re.I):
        raise ValueError("Damaged or withdrawn class")
    name, = re.findall(r"<h2>(.*?)</h2>", head, re.S)
    area, = re.findall(r"<h3>(.*?)</h3>", head, re.S)
    facts, = re.findall(r'<div class="classDate">(.*?)</div>', head, re.S)
    def values(field):
        return [clean(v) for v in re.findall(fr'<p class="{field}">(.*?)</p>', facts, re.S)]

    dates = values("coursedate")
    times = values("coursetime")
    sessions, = values("sessions")
    venues = values("location")
    if (len(dates) > 1 or len(venues) > 1 or not times or not all(times)
            or not re.fullmatch(r"[1-9]\d* sessions?", sessions) or not clean(name) or not clean(area)):
        raise ValueError("Incomplete class facts")
    labels = re.findall(r"<p><strong>(Type of tuition|Course category|Course cost):</strong>(.*?)</p>", body, re.S)
    details = {key: clean(value) for key, value in labels}
    if (len(details) != len(labels) or not details.get("Type of tuition") or not details.get("Course category")
            or ("Course cost:" in body and not details.get("Course cost"))):
        raise ValueError("Missing or repeated tuition details")
    warnings = []
    if not dates or not dates[0]:
        warnings.append("Dates unknown")
    else:
        start, end = [datetime.strptime(part, "%A %d %B %Y").date() for part in dates[0].split(" - ")]
        if end < start or dates[0] != " - ".join(day.strftime(f"%A {day.day} %B %Y") for day in (start, end)):
            raise ValueError("Unverified date range")
        if end < datetime.now(NZ).date():
            warnings.append("Past end date")
        if start.weekday() != end.weekday():
            warnings.append("Different start and end weekdays")
    if "12:00 am - 12:00 am" in times:
        warnings.append("Midnight placeholder, times unknown")
    if not details.get("Course cost"):
        warnings.append("Cost unknown")
    return dict(title=clean(name), area=clean(area), venue=venues[0] if venues else None,
                dates=dates[0] if dates else None, times=times, sessions=sessions,
                tuition=details["Type of tuition"], category=details["Course category"],
                overview_facts=overview_facts(body, dates, times, warnings),
                cost=details.get("Course cost"), warnings=warnings, source_url=url)


def page_url(number):
    return URL if number == 1 else f"{URL}?s={(number - 1) * SIZE}"


def parse(page, number, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.I | re.S)
    visible = clean(page)
    if re.search(r"\b(?:service unavailable|temporarily unavailable|something went wrong|internal server error"
                 r"|bad gateway|error loading|failed to load|unable to load|site under maintenance)\b", visible, re.I):
        raise ValueError("Source reports a loading error")
    if "</html>" not in page or "Find an NZSL Class" not in page:
        raise ValueError("Incomplete TeachSign response")
    count, = re.findall(r"currently <strong>(\d+)</strong> class listings?", page)
    total = int(count)
    if total == 0:
        if (number != 1 or "There are currently <strong>0</strong> class listings." not in page
                or re.search(r"""classListings|classDate|classContent|pagination|(?:aria-label|rel)\s*=\s*['"]?next"""
                             r"|unavailable|unable to load|failed to load|maintenance", page, re.I)):
            raise ValueError("Inconsistent empty class directory")
        return 0, []
    if not 1 <= total <= MAX_PAGES * SIZE:
        raise ValueError("No verifiable listings or directory exceeds scan limit")
    pages = (total + SIZE - 1) // SIZE
    if pages > 1:
        nav, = re.findall(r'<nav class="pagination".*?</nav>', page, re.S)
        active, = re.findall(r'<li class="active">(.*?)</li>', nav, re.S)
        if clean(active) != f"Page {number} current page":
            raise ValueError("Wrong page returned")
    links = re.findall(r'<a href="([^"]+)" aria-label="Next"', page)
    expected = [page_url(number + 1).removeprefix("https://" + HOST)] if number < pages else []
    next_tags = re.findall(r"""<a\b[^>]*\b(?:aria-label|rel)\s*=\s*['"]?next\b[^>]*>""", page, re.I)
    if links != expected or len(next_tags) != len(expected) or page.count('aria-label="Next"') != len(expected):
        raise ValueError("Changed pagination")
    blocks = page.split('<div class="classListings">')[1:]
    if (len(blocks) != min(SIZE, total - (number - 1) * SIZE)
            or page.count('class="classDate"') > len(blocks)):
        raise ValueError("Truncated class list")
    rows = []
    for position, block in enumerate(blocks, 1):
        try:
            rows.append(card(block, page_url(number)))
        except ValueError:
            name = re.search(r"<h2>(.*?)</h2>", block, re.S)
            label = clean(name[1]) if name else "unknown title"
            skipped.append(f"page {number} class {position} ({label})")
    return total, rows


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
    requested, received = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True)
    query = parse_qs(received.query, keep_blank_values=True)
    if query.get("s") == ["0"] and "s" not in expected:
        del query["s"]
    if (received.scheme != requested.scheme or received.netloc.lower() != requested.netloc
            or received.path.removesuffix("/") != requested.path
            or query != expected):
        raise ValueError("Redirect changed the requested page or search")
    return body.decode("utf-8", "replace")


def directory(skipped):
    rows = []
    total = None
    for number in range(1, MAX_PAGES + 1):
        if number > 1:
            time.sleep(1)
        page = fetch(page_url(number))
        count, batch = parse(page, number, skipped)
        if total is not None and count != total:
            raise ValueError("Directory changed while paging")
        total = count
        rows.extend(batch)
        if len(rows) + len(skipped) == total:
            return rows, number
    raise ValueError("Incomplete directory")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="class, area, venue, category, tuition, date or time fragment")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Supply non-empty search text")
        rows, pages = directory(skipped)
        fields = ["title", "area", "venue", "category", "tuition", "dates"]
        selected = [r for r in rows if any(term in plain(r[f]) for f in fields)
                    or any(term in plain(t) for t in r["times"] + r["overview_facts"])
                    or (term == "beginner" and plain(r["title"]).startswith("beg "))]
        meta.update(page_updated=None, listed=len(rows) + len(skipped), returned=len(selected), total=len(selected),
                    pages=pages, paging_complete=True, notice=NOTICE, skipped_count=len(skipped), skipped=skipped)
        if skipped:
            warning = f"Skipped {len(skipped)} unreadable classes: " + ", ".join(skipped)
            if not selected:
                raise ValueError("Cannot verify matches. " + warning)
            meta["notice"] += " " + warning
        if rows and not selected:
            raise Invalid("No matching classes. Omit --search to see all listings.")
        if not rows:
            meta["notice"] += " No classes listed. Availability unknown."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify class listings ({exc}). Check TeachSign.", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["total"], "of", meta["listed"], "listings across", meta["pages"], "pages")
        print(meta["notice"])
        for row in data["results"]:
            print(row["title"], row["area"], row["venue"] or "Venue unknown", sep=" | ")
            print(row["tuition"], row["category"], row["dates"] or "Undated", *row["times"],
                  row["sessions"], row["cost"] or "—", *("Overview: " + f for f in row["overview_facts"]),
                  *row["warnings"], row["source_url"], sep=" | ")
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
