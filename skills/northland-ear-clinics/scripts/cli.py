#!/usr/bin/env python3
"""Read Health NZ's published Northland mobile ear clinic schedules."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

OWNER = "Health New Zealand | Te Whatu Ora"
URL = "https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/mobile-ear-clinic"
RIGHTS = "Health NZ, extracted and reformatted under CC BY 4.0 with exceptions. https://www.healthnz.govt.nz/copyright"
WARNING = ("Years are not inferred. Weekdays and dates may conflict, and some visits may have passed. "
           "Keep per-date times with their dates, even if they differ from the separate time heading. "
           "Confirm before travelling. No current opening or appointment availability.")
AREA = re.compile(r'(?=<div\b[^>]*\btewhatuora__elemental__accordionelemental\b)')
PANEL = re.compile(r'(?=<div\b[^>]*\bclass="accordion-item")')
HIDDEN = re.compile(r"<(?:del|strike|s|template|script|style)\b|<[^>]*(?:\shidden\b|aria-hidden=.true|"
                    r"display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|line-through|opacity\s*:\s*0(?![.\d]))|\ufffd", re.I)
DAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
CLOCK = r"\b(?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ap]m\b"
HOURS = CLOCK + " to " + CLOCK


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    s = re.sub(r"</?a\b[^>]*>", "", s)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def verified(s):
    if HIDDEN.search(s) or not clean(s):
        raise ValueError("Hidden or missing clinic information")
    return clean(s)


def clinic(panel, area, town):
    block, end, tail = panel.partition('<div class="row">')
    if not end or HIDDEN.search(block) or block.count('class="accordion-body"') != 1:
        raise ValueError("incomplete or withdrawn panel")
    if clean(tail):
        raise ValueError("additional notice after booking rule, check source")
    before, place = block.split("<h4>Location</h4>")
    location, heading, rule = re.split(r"<h4>(Appointments|Drop in clinic)</h4>", place)
    address = verified(location)
    access = verified(rule)
    expected = "booked appointments only" if heading == "Appointments" else "no appointment is needed"
    if expected not in access or "<h4" in rule or "<h4" in location:
        raise ValueError("unverified booking rule")
    lead, dates = before.split("<h4>Dates</h4>")
    if clean(lead) != town:
        raise ValueError("additional notice before dates, check source")
    hours = None
    if "<h4>Time</h4>" in dates:
        dates, label = dates.split("<h4>Time</h4>")
        hours = verified(label)
        if not re.fullmatch(HOURS, hours):
            raise ValueError("unverified time")
    dates = re.sub(r"<h[45]>\s*" + MONTH + r"\s*</h[45]>", "", dates)
    lines = [clean(m[0]) for m in re.finditer(r"<(li|p)>.*?</\1>", dates, re.S)]
    if not lines or " ".join(lines) != clean(dates):
        raise ValueError("changed date list")
    pending = len(lines) == 1 and lines[0].rstrip(".").lower() == "to be confirmed"
    if not pending:
        for line in lines:
            times = re.findall(r"\b[\d:]+[ap]m\b", line)
            if (not re.match(DAY + r" \d{1,2} " + MONTH + r"\b", line)
                    or (not hours and not re.search(HOURS, line))
                    or any(not re.fullmatch(CLOCK, time) for time in times)):
                raise ValueError("unverified date or time")
            for day in re.findall(DAY + r" (\d{1,2} " + MONTH + r")\b", line):
                # Check month lengths while allowing 29 February on a yearless schedule.
                datetime.strptime(day + " 2000", "%d %B %Y")
    return dict(area=area, clinic=town, location=address, date_lines=lines, dates_pending=pending,
                time_heading=hours, access=heading, appointment_note=access)


def parse(page, today, missing_areas=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "<!--" in page or NEXT_LINK.search(page) or re.search(r"[?&]page=\d", page, re.I):
        raise ValueError("Incomplete or paginated clinic page")
    title, = re.findall(r"<h1\b.*?</h1>", page, re.S)
    if verified(title) != "Mobile ear clinic":
        raise ValueError("Wrong service page")
    (stamp, label), = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"[^>]*>(.*?)</time>', page, re.S)
    updated = datetime.strptime(verified(label), "%d %B %Y").date()
    if updated.isoformat() != stamp or updated > today:
        raise ValueError("Inconsistent or future page date")
    paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", page.split("<h1", 1)[1], re.S)
    notes = []
    for phrase in ("free clinics across Northland", "via your school", "does not carry out hearing tests",
                   "including dates and venues"):
        line, = [p for p in paragraphs if phrase in p]
        notes.append(verified(line))
    if "0800" not in notes[-1]:
        raise ValueError("Missing clinic contact")
    # The introduction gives only the upper age. The service list gives both limits.
    services = re.search(r"(<p\b[^>]*>Services provided for [^<]+</p>)\s*(<ul\b[^>]*>.*?</ul>)", page, re.S)
    if services:
        lead, items = map(verified, services.groups())
        lines = [clean(m[1]) for m in re.finditer(r"<li\b[^>]*>(.*?)</li>", services[2], re.S)]
        if not lines or " ".join(lines) != items:
            raise ValueError("Changed service list")
        notes.insert(1, lead + " " + ", ".join(lines))
    elif "Services provided for" in page:
        raise ValueError("Incomplete service list")
    schedule, = re.findall(r">Ear clinic schedules</span>(.*?)<span\b[^>]*>Contact us</span>", page, re.S)
    intro, *sections = AREA.split(schedule)
    if not sections or clean(intro) or len(sections) != schedule.count("<h3"):
        raise ValueError("Changed area boundaries or schedule notice")
    rows, skipped = [], []
    for body in sections:
        header, *panels = PANEL.split(body)
        heading, = re.findall(r"<h3\b.*?</h3>", header, re.S)
        area = verified(heading)
        if verified(header).removesuffix(" Open all") != area:
            raise ValueError("Additional notice in " + area)
        if not panels:
            if not re.fullmatch(r"\s*</div>\s*(?:<h2>)?", header.split("</h3>")[-1]):
                raise ValueError("Changed clinic panels for " + area)
            notes.append(f"{area} has no clinic panels. Visits unknown. Confirm with the clinic.")
            if missing_areas is not None:
                missing_areas.append(area)
        for pos, panel in enumerate(panels, 1):
            town = f"panel {pos}"
            try:
                heading, = re.findall(r'<h4 class="accordion-header">(.*?)</h4>', panel, re.S)
                town = verified(heading)
                rows.append(clinic(panel, area, town))
            except ValueError as exc:
                skipped.append(f"{area} / {town} ({exc})")
    if schedule.count('class="accordion-body"') > len(rows) + len(skipped) or not rows:
        raise ValueError("Missing or unreadable clinics")
    return updated, rows, skipped, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="part of a town, area or location, or the access type 'drop-in' or 'appointments'")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        term = plain((args.find or "").strip())
        if args.find is not None and not term:
            raise Invalid("Enter a town or omit --find")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.healthnz.govt.nz"},
                                             timeout=20, max_bytes=2000000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected redirect away from the requested page.")
        page = body.decode("utf-8")
        today = datetime.now(NZ).date()
        missing_areas = []
        updated, rows, skipped, notes = parse(page, today, missing_areas)
        access = {"drop in": "Drop in clinic", "drop ins": "Drop in clinic", "drop in clinic": "Drop in clinic",
                  "appointments": "Appointments", "appointment": "Appointments"}.get(term)
        results = [r for r in rows if r["access"] == access or
                   any(term in plain(r[field]) for field in ("area", "clinic", "location"))]
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=updated.isoformat())
        warning = WARNING
        if (today - updated).days > 180:
            warning += " Page over 180 days old. Confirm dates with the clinic."
        if missing_areas:
            meta["missing_areas"] = missing_areas
        meta.update(updated_days_ago=(today - updated).days, timezone="Pacific/Auckland", notes=notes, warning=warning,
                    total=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    partial=bool(skipped or missing_areas), skipped_count=len(skipped), skipped=skipped)
        if not results:
            if meta["partial"]:
                return error_envelope(6, "No verified match on incomplete clinic page", meta)
            raise Invalid("No matching clinic listed. Other school visits may exist.")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify clinic schedule: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(RIGHTS, "updated", m["latest_data"], m["updated_days_ago"], "days ago", m["timezone"])
        print(m["returned"], "of", m["total"], "clinic listings on one page")
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        print(*m["notes"], m["warning"], sep="\n")
        for r in data["results"]:
            print(r["area"], r["clinic"], r["location"], r["access"], sep=" | ")
            print(r["appointment_note"])
            if r["time_heading"]:
                print("Time heading", r["time_heading"])
            print(*r["date_lines"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
