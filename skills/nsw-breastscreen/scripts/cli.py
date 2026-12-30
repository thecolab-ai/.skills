#!/usr/bin/env python3
"""Read BreastScreen NSW clinic and mobile van listings by site name."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.breastscreen.nsw.gov.au"
BASE = "https://" + HOST
PAGE = BASE + "/screening-location/"
API = BASE + "/api/search/locations"
OWNER = "Cancer Institute NSW"
COPYRIGHT = "https://www.cancer.nsw.gov.au/what-we-do/get-in-touch/copyright"
CREDIT = ("© State of New South Wales (Cancer Institute NSW). For current information go to "
          "www.cancer.nsw.gov.au. Personal, clinical, educational or research use only.")
WARNING = ("Undated listings. Visit and booking notes may be past or provisional. Hours are site "
           "local and subject to exceptions. Current opening, appointments and unlisted details unknown. "
           "A false wheelchair flag is inconclusive. The individual page may give different access information.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=20, max_bytes=2000000)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected directory redirect")
    return body.decode("utf-8-sig")


def clean(value):
    return " ".join(value.split())


def visible_text(value):
    if re.search(r"<(?:del|strike|s|script|style)\b", value, re.I):
        raise ValueError("Ambiguous text")
    return clean(unescape(re.sub(r"<[^>]*>", " ", value)))


def notices(page):
    if '</html>' not in page or 'api-url="/api/search/locations"' not in page:
        raise ValueError("Location page missing or incomplete")
    items = []
    blocks = page.split('class="notification-block ')[1:]
    for block in blocks:
        classes, _, body = block.partition('"')
        if "isEnabled" in classes.split():
            note, end, _ = body.partition('aria-label="Close"')
            msg = visible_text(note.split(">", 1)[-1].split("<button", 1)[0])
            if not end or not msg:
                raise ValueError("Incomplete service notice")
            items.append(msg)
    if page.count("notification-block") != len(blocks):
        raise ValueError("Unrecognised service notice")
    return items


def hours(value):
    match = re.fullmatch(r"(.*?)<table>(.*?)</table>(.*)", value, re.S)
    if not match:
        raise ValueError("Missing hours table")
    heading, table, notes = match.groups()
    row = r"<tr><td>([^<]+)</td><td>([^<]+)</td><td>([^<]*)</td></tr>"
    entries = []
    for day, times, note in re.findall(row, table):
        if not visible_text(day) or not visible_text(times):
            raise ValueError("Empty hours")
        entries.append(dict(day=visible_text(day), hours=visible_text(times), note=visible_text(note) or None))
    if not entries or re.sub(row, "", table).strip() or "<table" in notes:
        raise ValueError("Incomplete hours")
    return dict(heading=visible_text(heading) or None, days=entries, notes=visible_text(notes) or None)


def listing(hit):
    fields = hit["metaData"]
    title = clean(hit["title"])
    path = hit["url"]
    kind = fields["locationType"]["stringValue"]
    address = visible_text(fields["address"]["stringValue"])
    access = fields["wheelChairAccessible"]["booleanValue"]
    if (not title or not address or type(access) is not bool
            or fields["type"]["stringValue"] != "location"
            or kind not in ("Screening Clinic", "Mobile Van")
            or kind != fields["locationTypeDisplayName"]["stringValue"]
            or not re.fullmatch(r"/screening-location/[\w-]+/[\w-]+/[\w-]+/", path, re.ASCII)):
        raise ValueError("Invalid site")
    return dict(name=title, service=kind, address=address, url=BASE + path,
                wheelchair_access_flag=access, visit_note=clean(fields["locationNote"]["stringValue"]) or None,
                booking_note=clean(fields["bookingNote"]["stringValue"]) or None,
                schedule=hours(fields["openingHours"]["stringValue"]))


def panel_text(content):
    # Some access notes use one nested div per line.
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", content, re.I):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            return visible_text(content[:tag.start()])
    raise ValueError("Incomplete location details")


def site_details(page, row):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    canonical = re.findall(r'<link href="([^"]+)" rel="canonical"', page)
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if ("</html>" not in page or canonical != [row["url"]]
            or [plain(visible_text(x)) for x in headings] != [plain(row["name"])]):
        raise ValueError("Unverified location page")
    labels = {"Disability and accessibility": "accessibility", "Transport": "transport", "Parking": "parking"}
    panels = re.finditer(r"<div class='text-2xl font-semibold'>\s*([^<]+)</div>", page)
    details = {}
    for panel in panels:
        key = labels.get(clean(panel[1]))
        if key:
            content = page[panel.end():]
            start = re.match(r"\s*</div>\s*<div class='rich-text'>", content)
            if not start:
                raise ValueError(f"Unverified {key} panel")
            body = panel_text(content[start.end():])
            if key in details or not body:
                raise ValueError("Ambiguous location details")
            details[key] = body
    if not details:
        raise ValueError("No verifiable location details")
    return details


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="Part of the listing title or a four-digit NSW postcode")
    parser.add_argument("--address", action="store_true", help="Search published address text instead of titles")
    parser.add_argument("--details", action="store_true", help="Read accessibility, parking and transport for up to 3 matches")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(API, OWNER, licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        term = plain(clean(args.name))
        postcode = re.fullmatch(r"[0-9]{4}", term)
        if not postcode and (len(term) < 3 or not any(c.isalpha() for c in term)):
            raise Invalid("Enter at least three characters of a site name")
        alerts = notices(fetch(PAGE))
        data = json.loads(fetch(API))
        hits = data["hits"]
        if (not isinstance(hits, list) or not hits or data["errorMessage"] != ""
                or any(type(data[k]) is not int or data[k] != 0 for k in ("pageNumber", "pageSize"))
                or any(data.get(k) for k in ("term", "placeId", "geometry", "scope", "interactedWithMap",
                                             "next", "nextPage", "pagination", "hasMore", "error", "errors"))
                or any(item["selected"] is not False for group in data.get("filters", []) for item in group["items"])
                or data["defaultResults"]["booleanValue"] is not True
                or type(data["totalMatching"]) is not int or len(hits) != data["totalMatching"]):
            raise ValueError("Directory empty, filtered or incomplete")
        paths = Counter(h["url"] for h in hits if isinstance(h, dict) and isinstance(h.get("url"), str))
        results, skipped = [], []
        for pos, hit in enumerate(hits, 1):
            label = hit.get("title") if isinstance(hit, dict) else None
            record = dict(position=pos, name=label if isinstance(label, str) else None)
            if isinstance(hit, dict) and isinstance(hit.get("url"), str) and paths[hit["url"]] > 1:
                skipped.append(dict(record, reason="Repeated location URL"))
                continue
            try:
                row = listing(hit)
                if postcode:
                    address = plain(row["address"])
                    # A few towns omit NSW. Avoid matching street numbers and visit years.
                    matches = (re.search(r"\bnsw[\s,]+" + term + r"\b", address)
                               or address.endswith(plain(row["name"]) + " " + term))
                else:
                    matches = term in plain(row["address" if args.address else "name"])
                if matches:
                    results.append(row)
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped.append(record)
        if not results:
            if skipped:
                raise ValueError(f"No verified match. Unreadable records: {skipped}")
            raise Invalid("No match in the published directory text")
        if args.details:
            if len(results) > 3:
                raise Invalid("Narrow the search to three or fewer locations for --details")
            for row in results:
                try:
                    row["details"] = site_details(fetch(row["url"]), row)
                except nzfetch.UnexpectedReply as exc:
                    if exc.limited or exc.status not in (404, 410):
                        raise
                    skipped.append(dict(name=row["name"], url=row["url"], reason=f"HTTP {exc.status}"))
                except ValueError as exc:
                    skipped.append(dict(name=row["name"], url=row["url"], reason=str(exc)))
            if not any("details" in row for row in results):
                raise ValueError(f"Unverified detail pages. Skipped {len(skipped)}: {skipped}")
        info = dict(meta(), directory_url=PAGE, copyright_url=COPYRIGHT, source_date=None,
                    service_notices=alerts, warning=WARNING, listed=len(hits), returned=len(results),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(results, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify BreastScreen NSW directory. {exc}", meta())


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], PAGE, m["retrieved_at"], file=sys.stderr)
    else:
        print(CREDIT, COPYRIGHT)
        print(API, "retrieved", m["retrieved_at"], m["returned"], "of", m["listed"])
        print(m["warning"])
        for notice in m["service_notices"]:
            print("Service notice", notice, PAGE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(r["name"], r["service"], r["url"], sep=" | ")
            print(r["address"], "Wheelchair access flag", r["wheelchair_access_flag"])
            for label, note in r.get("details", {}).items():
                print(label.capitalize(), note)
            print("Visit note:", r["visit_note"] or "Unknown")
            print("Booking note:", r["booking_note"] or "Unknown")
            schedule = r["schedule"]
            print(schedule["heading"] or "Published schedule")
            for day in schedule["days"]:
                print(day["day"], day["hours"], day["note"] or "")
            if schedule["notes"]:
                print(schedule["notes"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
