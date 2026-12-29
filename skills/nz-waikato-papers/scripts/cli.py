#!/usr/bin/env python3
"""Read the University of Waikato's published paper details for one academic year."""
import argparse
from datetime import date, datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.waikato.ac.nz/study/papers/"
OWNER = "University of Waikato"
RIGHTS = "© University of Waikato unless stated otherwise. Prior written permission required for resale or redistribution."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("code", type=str.upper, help="paper code such as COMPX201")
    parser.add_argument("--year", required=True, help="four-digit teaching year")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch("[A-Z]{3,6}[0-9]{3}[A-Z]?", args.code) or not re.fullmatch("20[0-9]{2}", args.year):
        parser.error("Expected a paper code such as COMPX201 and a year such as 2027")
    return args


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def metadata(body, code, url):
    course = []
    pages = []
    for script in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
        doc = empty_page.no_error(json.loads(script))
        if not isinstance(doc, dict):
            raise ValueError("Unexpected structured data")
        if doc.get("@type") == "Course":
            course.append(doc)
        for obj in doc.get("@graph", []):
            if isinstance(obj, dict) and obj.get("@type") == "WebPage" and obj.get("@id") == url:
                pages.append(obj)
    if len(course) != 1 or course[0].get("courseCode") != code or course[0].get("url") != url or len(pages) != 1:
        raise ValueError("Page does not identify the requested paper and year")
    modified = pages[0].get("dateModified")
    if not isinstance(modified, str):
        raise ValueError("Missing update timestamp")
    updated = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > datetime.now(timezone.utc):
        raise ValueError("Invalid update timestamp")
    instances = course[0].get("hasCourseInstance")
    if not isinstance(instances, list) or not instances:
        raise ValueError("No verifiable teaching occurrences for this year")
    return modified, instances


def occurrences(body, instances, code, year):
    columns = {}
    for key in ("Occurrence Code", "Teaching Period", "Location", "Delivery mode"):
        values = re.findall(r'<div data-label="' + key + r'"[^>]*>[^<]*<glossary-tooltip[^>]*>\s*'
                            r'</glossary-tooltip>\s*<div class="paper-page-table__item-value">(.*?)</div>',
                            body, re.S)
        if len(values) != len(instances):
            raise ValueError(f"Incomplete or changed {key} column")
        columns[key] = values
    rows = []
    for i, instance in enumerate(instances):
        if not isinstance(instance, dict) or instance.get("@type") != "CourseInstance":
            raise ValueError("Unknown offering structure")
        occurrence = plain(columns["Occurrence Code"][i])
        period = plain(columns["Teaching Period"][i])
        place = plain(columns["Location"][i])
        value = columns["Delivery mode"][i]
        tooltip = re.search(r'<glossary-tooltip term="([^"]+)"', value)
        mode = html.unescape(tooltip[1]) if tooltip else plain(value)
        if (not place or not mode or not occurrence.startswith(year[2:])
                or code + "-" + occurrence != instance.get("name") or place != instance.get("location")):
            raise ValueError("Offering identity or location mismatch")
        start = date.fromisoformat(instance.get("startDate", ""))
        end = date.fromisoformat(instance.get("endDate", ""))
        dates = re.findall(r"\b\d{1,2} [A-Za-z]{3} \d{4}\b", period)
        if start > end or [datetime.strptime(s, "%d %b %Y").date() for s in dates] != [start, end]:
            raise ValueError("Unverified teaching dates")
        rows.append(dict(occurrence=occurrence, teaching_period=period, start=start.isoformat(),
                         end=end.isoformat(), location=place, delivery=mode))
    if len({r["occurrence"] for r in rows}) != len(rows):
        raise ValueError("Repeated offering")
    return rows


def parse(body, code, year, meta):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete or unreadable paper page")
    empty_page.whole_list(body)
    modified, instances = metadata(body, code, meta["source_url"])
    headings = {}
    for key in ("code", "title", "year"):
        values = re.findall(r'class="paper-page__' + key + r'">([^<]+)<', body)
        if len(values) != 1 or not plain(values[0]):
            raise ValueError(f"Missing or ambiguous paper {key}")
        headings[key] = plain(values[0])
    if headings["code"] != code or headings["year"] != year:
        raise ValueError("Paper heading does not match request")
    fields = re.findall(r'<glossary-tooltip term="([^"]+)"[^>]*class-names="key-info__item-title">\s*'
                        r'</glossary-tooltip>\s*<p class="key-info__item-value">(.*?)</p>', body, re.S)
    info = {html.unescape(label): plain(value) for label, value in fields}
    if (len(info) != len(fields) or len(fields) != body.count('class="key-info__item-value"')
            or not {"Points", "Level"} <= info.keys() or not all(info.values())):
        raise ValueError("Incomplete paper requirements or points")
    boxes = re.findall(r'<section class="[^"]*paper-page__body-info-box[^"]*">((?:(?!<section).)*?)</section>',
                       body, re.S)
    notes = [plain(box) for box in boxes]
    if len(notes) != body.count("paper-page__body-info-box") or not all(notes):
        raise ValueError("Incomplete additional paper notes")
    rows = occurrences(body, instances, code, year)
    meta.update(latest_data=modified, total_occurrences=len(rows), complete=True,
                scope="Complete occurrence list only. Check the paper page for other requirements. "
                      "Enrolment availability unknown.")
    return result_envelope([{**headings, "key_information": info, "additional_notes": notes,
                             "occurrences": rows}], meta)


def run(argv):
    meta = provenance(BASE, OWNER, licence=RIGHTS)
    try:
        args = arguments(argv)
        meta["source_url"] += f"{args.code.lower()}/{args.year}/"
        body = nzfetch.fetch_text(meta["source_url"], timeout=12, max_bytes=1_000_000,
                                  allowed_hosts={"www.waikato.ac.nz"}, same_page=True)
        return parse(body, args.code, args.year, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (TypeError, ValueError) as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            return error_envelope(2, "Paper page not found for this code and year", meta)
        if isinstance(exc, nzfetch.UnexpectedReply):
            return error_envelope(6, str(exc), meta)
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        paper, = result["results"]
        print(f"{paper['code']} • {paper['title']} • {paper['year']}")
        print(f"{meta['source_url']} • updated {meta['latest_data']} • retrieved {meta['retrieved_at']}")
        print(RIGHTS)
        for label, value in paper["key_information"].items():
            print(f"{label}: {value}")
        for note in paper["additional_notes"]:
            print(f"Additional paper notes: {note}")
        print(f"All {meta['total_occurrences']} published occurrences • {meta['scope']}")
        for row in paper["occurrences"]:
            print(" • ".join(row[key] for key in ("occurrence", "teaching_period", "location", "delivery")))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
