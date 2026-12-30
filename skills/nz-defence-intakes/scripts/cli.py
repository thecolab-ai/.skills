#!/usr/bin/env python3
"""Read one NZ Defence Careers intake schedule, including closed courses."""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
import html
import unicodedata
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.defencecareers.mil.nz"
ROOT = "https://" + HOST
SERVICES = ("army", "navy", "air-force")
OWNER = "New Zealand Defence Force"
NOTE = ("NZ dates. Active Intakes means applications closed. Application and selection months "
        "give no exact deadline. Roles may be omitted and dates may change. Schedule update date unknown.")


def read_source(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=800000)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return data.decode("utf-8-sig")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def source(service):
    return ROOT + "/" + service + "/careers/upcoming-intakes"


def text(node):
    return " ".join(" ".join(node.itertext()).split())


def role_matches(query, title):
    title = plain(title)
    return query in title or re.sub(r"\band\b", "&", query) in re.sub(r"\band\b", "&", title)


def iso(value, month=False):
    parsed = datetime.strptime(value.replace("Sept ", "Sep "), "%b '%y" if month else "%d %b '%y")
    return parsed.date().isoformat()[:7 if month else 10]


def course(item, recruiting, today):
    header, = item.findall('.//div[@class="table-row"]')
    cells = [text(e) for e in header if "table-cell" in e.get("class", "").split()]
    name, window, dates = cells[:3]
    if not name or "\ufffd" in text(header) or len(cells) != (4 if recruiting else 3):
        raise ValueError("Invalid course cells")
    start, end = [iso(x) for x in dates.split(" - ")]
    if today > end or start > end:
        raise ValueError("Expired or reversed course dates")
    row = dict(course=name, course_start=start, course_end=end, applications_from=None,
               applications_to=None, selection_confirmed=None, closing_soon=None)
    if recruiting:
        first, last = [iso(x, True) for x in window.split(" - ")]
        if (first > last or last < today[:7] or last > start[:7] or start < today
                or cells[3] not in ("", "Closing Soon")):
            raise ValueError("Check application window or notice")
        row.update(applications_from=first, applications_to=last, closing_soon=bool(cells[3]))
    else:
        selection = iso(window, True)
        if selection > start[:7]:
            raise ValueError("Selection after course start")
        row["selection_confirmed"] = selection
    return row


def role(entry, service):
    link, = entry.findall("a")
    path = link.get("href", "")
    title = text(link)
    if (not title or "\ufffd" in text(entry)
            or not re.fullmatch("/" + service + "/careers/browse-roles/[a-z0-9-]+", path)):
        raise ValueError("Unknown role or link")
    if [c.tag for c in entry] not in (["a"], ["a", "p"]) or (link.tail or "").strip():
        raise ValueError("Unrecognised role note")
    return dict(title=title, url=ROOT + path, note=text(entry[1]) if len(entry) == 2 else None)


def parse(page, service, query, today):
    url = source(service)
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if ("</html>" not in page or canonical.removesuffix("/") != url.removesuffix("/")
            or re.search(r"""rel=['"]next|load more""", page, re.I)):
        raise ValueError("Wrong service, incomplete page or pagination")
    fragment, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    main = ET.fromstring('<main xmlns:xlink="http://www.w3.org/1999/xlink">' + fragment + "</main>")
    current, = main.findall('.//div[@class="grid-filter intakes-current"]')
    active, = main.findall('.//div[@class="grid-filter intakes-upcoming"]')
    items = main.findall(".//*[@data-intakeid]")
    ids = Counter(e.get("data-intakeid") for e in items)
    rows, skipped, unspecified = [], [], []
    total = 0
    for section, heading, recruiting in ((current, "Currently Recruiting", True), (active, "Active Intakes", False)):
        title, = section.findall(".//h2")
        summary, = section.findall('./p[@class="intakes-summary"]')
        header, = section.findall('.//div[@class="table-header"]')
        expected = ["Intake type", "Applications open" if recruiting else "Selection confirmed",
                    "Course start - end date"]
        if (text(title) != heading or [text(e) for e in header if text(e)] != expected
                or "\ufffd" in text(summary)
                or (not recruiting and "applications have closed" not in text(summary))):
            raise ValueError("Changed schedule headings or application conditions")
        body, = section.findall('.//div[@class="table-body"]')
        if not len(body):
            if text(body):
                raise ValueError("Unexpected intake message")
            skipped.append(f"Cannot verify empty intake table for {heading}")
        total += len(body)
        for pos, item in enumerate(body, 1):
            ident = item.get("data-intakeid", "")
            name = item.findtext(".//h3") or ident
            label = f"{heading} row {pos} {name}"
            try:
                if (item.get("data-intake-service") != service.replace("-", "")
                        or not ident.isdecimal() or ids[ident] != 1):
                    raise ValueError("Unexpected or duplicate intake")
                row = course(item, recruiting, today)
                answer, = item.findall('.//div[@class="accordion-answer"]')
                entries = answer.findall('./ul[@class="intakes-role-list"]/li')
                notes = answer.findall("./div")
                if (len(entries) != len(item.findall(".//li")) or (not entries and (len(answer) or text(answer)))
                        or (entries and len(answer) != 1 + len(notes))):
                    raise ValueError("Changed role list")
                row["course_note"] = " ".join(text(note) for note in notes) or None
                if "\ufffd" in (row["course_note"] or ""):
                    raise ValueError("Unreadable course note")
            except ValueError as exc:
                skipped.append(f"{label}: {exc}")
                continue
            roles = []
            for i, entry in enumerate(entries, 1):
                try:
                    roles.append(role(entry, service))
                except ValueError:
                    skipped.append(f"{label}, role {i}: {text(entry)[:90]}")
            row.update(section=heading, applications_closed=not recruiting, roles=roles or None)
            if not entries:
                unspecified.append(row["course"])
            if not query or any(role_matches(query, r["title"]) for r in roles):
                rows.append(row)
    if len(items) > total or len(main.findall(".//h3")) > total:
        raise ValueError("Cannot reconcile intake totals")
    meta = provenance(url, OWNER)
    meta.update(service=service, timezone="Pacific/Auckland", schedule_updated=None, notice=NOTE,
                total=total, returned=len(rows), paging_complete=True, partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped, courses_without_listed_roles=unspecified)
    if query and unspecified:
        meta["notice"] += " No role list to search for " + ", ".join(unspecified) + "."
    if not rows:
        if skipped:
            return error_envelope(6, "No verifiable match in incomplete schedule", meta)
        return error_envelope(2, "No match among listed roles. NZDF may omit roles.", meta)
    return result_envelope(rows, meta)


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=SERVICES)
    parser.add_argument("--role", help="Keep courses listing this role title fragment")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url = source(args.service)
        query = plain(args.role)
        if args.role is not None and not query:
            raise Invalid("Supply nonblank role text")
        page = read_source(url)
        return parse(page, args.service, query, today or datetime.now(NZ).date().isoformat())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify NZDF intake schedule: {exc}", provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    else:
        out = sys.stderr if "error" in result else sys.stdout
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], file=out)
        if "error" in result:
            print(result["error"]["message"], file=out)
        if "total" in m:
            print(m["returned"], "of", m["total"], "courses.", m["notice"], file=out)
        if m.get("partial"):
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], file=out)
        for row in result["results"]:
            print(row["course"], row["course_start"], "to", row["course_end"], "|", row["section"])
            if row["applications_closed"]:
                print("Applications closed. Selection confirmed by", row["selection_confirmed"])
            else:
                print("Application months", row["applications_from"], "to", row["applications_to"],
                      "Closing Soon" if row["closing_soon"] else "")
            if not row["roles"]:
                print("Roles unknown")
            for r in row["roles"] or []:
                print(" ", r["title"], r["url"], r["note"] or "")
            if row["course_note"]:
                print(row["course_note"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
