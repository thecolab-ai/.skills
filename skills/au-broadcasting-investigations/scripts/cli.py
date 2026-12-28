#!/usr/bin/env python3
"""Read ACMA television or radio investigations by report publication year."""
import html
import unicodedata
import argparse
from collections import Counter
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.acma.gov.au"
BASE = "https://" + HOST
OWNER = "Australian Communications and Media Authority"
CREDIT = OWNER + " © Commonwealth of Australia. CC BY 4.0 with exceptions. Selected and reformatted."
HEADER = ["program_or_subject", "station_or_licensee", "issue", "findings", "linked_content", "report_published"]
NOTE = ("ACMA report publication dates, Australian calendar. No overall update date supplied. "
        "Keep all findings together. Check linked reports for context.")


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def boundary(page, number, path):
    if "</html>" not in page or f'href="{path}"' not in page:
        raise ValueError("Missing ACMA export link or incomplete listing")
    current, = re.findall(r'href="\?page=(\d+)" title="Current page"', page)
    dates = re.findall(r"<label>\s*Report published\s*</label>\s*([^<]*)</div>", page)
    if int(current) != number or not dates or page.count('class="expandable-record"') != len(dates):
        raise ValueError("Cannot verify listing size")
    return [s.strip() for s in dates]


def coverage(url, path):
    first = fetch(url)
    initial = boundary(first, 0, path)
    last, = re.findall(r'href="\?page=(\d+)" title="Go to last page"', first)
    if not 0 < int(last) < 1000:
        raise ValueError("Unexpected final page number")
    end = fetch(url + "?page=" + last)
    final = boundary(end, int(last), path)
    if len(final) > len(initial) or 'title="Go to next page"' in end or 'title="Go to last page"' in end:
        raise ValueError("Listing changed during lookup")
    bounds = int(last) * len(initial) + len(final), initial, final
    pages = {0: first, int(last): end}

    def linked_titles(pos, raw):
        # A combined report may list its BI numbers only on the download card.
        number, offset = divmod(pos, len(initial))
        source = url if not number else url + "?page=" + str(number)
        if number not in pages:
            page = fetch(source)
            if len(boundary(page, number, path)) != len(initial):
                raise ValueError("Incomplete report listing")
            pages[number] = page
        block = pages[number].split('class="expandable-record"')[offset + 1]
        # A separate download following this record is not evidence for it.
        depth = 1
        for tag in re.finditer(r"</?div\b[^>]*>", block, re.I):
            depth += -1 if tag[0].startswith("</") else 1
            if depth == 0:
                block = block[:tag.start()]
                break
        else:
            raise ValueError("Incomplete report record")
        fields = re.findall(r"<label>\s*([^<]+?)\s*</label>\s*([^<]*?)\s*</div>", block)
        labels = ["Program or subject", "Station or licensee", "Report published"]
        values = [html.unescape(value) for _, value in fields[:3]]
        if [key for key, _ in fields[:3]] != labels or values != [raw[0], raw[1], raw[-1]]:
            raise ValueError("Report listing and CSV disagree")
        anchors = re.findall(r'<a class="file-title" href="[^"]+"[^>]*>([^<]+)'
                             r'(?:<span\b[^>]*>[^<]*</span>\s*)?</a>', block)
        titles = [" ".join(clean(html.unescape(t)).split()) for t in anchors]
        if not titles or not all(titles) or len(titles) != block.count('class="file-title"'):
            return source, []
        return source, titles

    return bounds, linked_titles


def clean(text):
    if "\ufffd" in text or "\x00" in text or "<" in text or ">" in text:
        raise ValueError("Unreadable text")
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def record(row, today):
    program, station, issue, findings, link, published = map(clean, row)
    if not program or not station or not findings:
        raise ValueError("Missing subject, broadcaster or findings")
    if link and not re.fullmatch(r"https://www\.acma\.gov\.au/publications/[a-zA-Z0-9_/-]+", link):
        raise ValueError("Unrecognised report link")
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", published):
        raise ValueError("Missing or changed publication date")
    day = datetime.strptime(published, "%d/%m/%Y").date()
    if day > today:
        raise ValueError("Future publication date")
    return dict(program_or_subject=program, station_or_licensee=station, issue=issue or None, findings=findings,
                linked_content=link or None, report_published=day.isoformat())


def phrase(text):
    # plain() collapses whitespace, so a newline can mark the whole word
    # without matching the "and" in "Standard" or the "&" in "Q&A".
    return re.sub(r"(?<!\w)(?:and|&)(?!\w)", "\n", text)


def references(text):
    return ["BI-" + digits for digits in re.findall(r"\bbi *(\d{3,})\b", plain(text))]


def parse(payload, bounds, year, search, today, meta, linked_titles=None):
    expected, first, last = bounds
    reader = csv.reader(io.StringIO(payload.lstrip("\ufeff"), newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unrecognised ACMA columns")
    data = list(reader)
    if len(data) != expected:
        raise ValueError("CSV count differs from the public listing")
    # Several different investigations can point to one publication.
    counts = Counter(tuple(row) for row in data)
    boundary_dates = dict(enumerate(first))
    boundary_dates.update(enumerate(last, len(data) - len(last)))
    verified, skipped, reference_warnings = [], [], []
    title_failure = None
    for pos, raw in enumerate(data):
        try:
            row = record(raw, today)
            if counts[tuple(raw)] > 1:
                raise ValueError("Repeated investigation row")
        except ValueError as exc:
            label = " / ".join(v for v in raw[:2] if v and not re.search(r"[<>\ufffd]", v))
            skipped.append(f"CSV record {pos+1} {label} ({exc})")
            continue
        if pos in boundary_dates and raw[-1] != boundary_dates[pos]:
            raise ValueError("Publication dates disagree with public listing")
        if row["report_published"][:4] == year:
            refs = references(row["findings"])
            if not refs and row["linked_content"] and linked_titles:
                # The CSV fields remain usable even if an extra listing page
                # fails. Stop requesting pages after a block or network error.
                try:
                    if title_failure:
                        raise ValueError("Report listing unavailable")
                    source, titles = linked_titles(pos, raw)
                    if not titles:
                        raise ValueError("Unrecognised report titles")
                    row.update(linked_titles=titles, titles_source_url=source)
                    refs = [ref for title in titles for ref in references(title)]
                except (ValueError, nzfetch.FetchError) as exc:
                    if isinstance(exc, nzfetch.FetchError):
                        title_failure = exc
                    reference_warnings.append(f"CSV record {pos+1} {raw[0]} / {raw[1]} ({exc})")
            row["report_references"] = list(dict.fromkeys(refs))
        verified.append(row)
    if not verified:
        raise ValueError("No verifiable investigation records")
    annual = [r for r in verified if r["report_published"][:4] == year]
    reference = re.fullmatch(r"bi *(\d{3,})", search)
    equivalent = phrase(search)

    def matches_row(row):
        if reference and "BI-" + reference[1] in row["report_references"]:
            return True
        for field in HEADER[:4]:
            value = plain(row[field])
            if search in value or equivalent in phrase(value):
                return True
        return False

    matches = [r for r in annual if matches_row(r)]
    meta.update(latest_data=max(r["report_published"] for r in verified), year=year, total=len(data),
                year_count=len(annual), returned=len(matches), paging_complete=True,
                partial=bool(skipped or reference_warnings), reference_warnings=reference_warnings,
                skipped=skipped, skipped_count=len(skipped), note=NOTE)
    if not matches:
        if reference and reference_warnings:
            if title_failure:
                raise title_failure
            return error_envelope(6, "Cannot verify all report references", meta)
        return error_envelope(6 if skipped else 2, "No verified match in partial export" if skipped else
                              "No match in published ACMA records for this year and search", meta)
    return result_envelope(matches, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("medium", choices=["tv", "radio"])
    parser.add_argument("year", help="Publication year YYYY")
    parser.add_argument("--search", help="Phrase within a subject, broadcaster, issue or findings")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE, OWNER)
    try:
        args = parser.parse_args(argv)
        url = f"{BASE}/investigations-{args.medium}-broadcasters"
        path = f"/data/investigations-{args.medium}-broadcasting/csv"
        meta = provenance(BASE + path, OWNER, licence=CREDIT)
        meta.update(medium=args.medium, listing_url=url)
        search = plain(args.search or "")
        if args.search is not None and not search:
            raise Invalid("Supply non-blank search text")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        if not re.fullmatch(r"[0-9]{4}", args.year) or not 1 <= int(args.year) <= today.year:
            raise Invalid("Use a publication year YYYY through the current Australian year")
        bounds, linked_titles = coverage(url, path)
        payload = fetch(BASE + path)
        meta["retrieved_at"] = provenance(BASE + path, OWNER)["retrieved_at"]
        return parse(payload, bounds, args.year, search, today, meta, linked_titles)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify ACMA export ({exc})", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *m.get("skipped", []),
              *m.get("reference_warnings", []), file=sys.stderr)
    else:
        print(CREDIT, m["source_url"], m["listing_url"], "Retrieved " + m["retrieved_at"], NOTE, sep="\n")
        print(m["medium"], m["year"], m["returned"], "matches of", m["year_count"], "verified in year.",
              m["total"], "source records. Newest publication", m["latest_data"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["reference_warnings"]:
            print("Partial report references", *m["reference_warnings"], sep="\n")
        for row in doc["results"]:
            print(row["report_published"], row["program_or_subject"], row["station_or_licensee"], sep=" | ")
            if row["report_references"]:
                print("Report references", ", ".join(row["report_references"]))
            if "linked_titles" in row:
                print(row["titles_source_url"], *row["linked_titles"], sep="\n")
            print("Issue", row["issue"] or "unknown", "Findings", row["findings"],
                  row["linked_content"] or "Report link unknown", sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
