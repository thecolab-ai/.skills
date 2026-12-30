#!/usr/bin/env python3
"""Read the Hato Hone St John Waka Ora Health Shuttle contact table."""
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.stjohn.org.nz"
URL = "https://www.stjohn.org.nz/what-we-do/community-programmes/health-shuttles-stjohn/"
OWNER = "Hato Hone St John"
NOTE = ("Undated Waka Ora Health Shuttle directory. Phone hours only, Pacific/Auckland assumed. "
        "No confirmed service boundaries, pickup times or trip availability.")
LICENCE = "© Hato Hone St John. All rights reserved."

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)
HIDDEN = re.compile(r"<(?:s|del|strike|script|template|style)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)", re.I)


class VisiblePage(HTMLParser):
    """Mask hidden content before extracting tables, paragraphs and FAQ answers."""

    def visible(self, page):
        self.offsets = [0] + [m.end() for m in re.finditer("\n", page)]
        self.depth = 0
        self.ranges = []
        self.feed(page)
        self.close()
        if self.depth:
            raise ValueError("Unclosed hidden section")
        parts, pos = [], 0
        for start, end in self.ranges:
            # Leave a marker so an interrupted fee or phone is still rejected.
            parts.extend((page[pos:start], "<span hidden></span>"))
            pos = end
        return "".join(parts) + page[pos:]

    def position(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if self.depth:
            if tag == self.container:
                self.depth += 1
        elif tag in {"script", "style", "template", "s", "del", "strike"} or (
                tag in {"html", "body", "main", "section", "article", "div", "aside", "dl"}
                and any(k == "hidden" or (k == "style" and re.search(r"display\s*:\s*none|line-through", v or "", re.I))
                        for k, v in attrs)):
            self.container, self.depth = tag, 1
            self.start = self.position() + len(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.depth and tag == self.container:
            self.depth -= 1
            if not self.depth:
                self.ranges.append((self.start, self.position()))


class Invalid(Exception):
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


def lines(cell):
    # Word markup splits words between inline spans but locations between paragraphs or breaks.
    parts = re.split(r"</p>|<br\b[^>]*>", cell, flags=re.I)
    texts = [" ".join(html.unescape(re.sub(r"<[^>]*>", "", part)).split()) for part in parts]
    return [t for t in texts if t]


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def service_notes(page):
    """Keep general service descriptions separate from local contacts."""
    notes = {}
    for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", page, re.S):
        if HIDDEN.search(paragraph) or "�" in paragraph:
            continue
        text = " ".join(lines(paragraph))
        if "pick you up from your home" in text and "bring you home" in text:
            notes["return_trip"] = text
        if "Some of our shuttles" in text and "wheelchair access" in text:
            notes["accessibility"] = text
    questions = {
        "When are shuttles available?": ("service_days", "volunteers"),
        "Can I book regular trips?": ("repeat_trips", "repeat appointments"),
        "Who pays for the service?": ("funding", "koha"),
    }
    for title, (key, marker) in questions.items():
        answers = re.findall(r"<dt>" + re.escape(title) + r"\s*</dt>\s*(<dd>.*?</dd>)", page, re.S)
        if len(answers) == 1 and not HIDDEN.search(answers[0]) and "�" not in answers[0]:
            text = " ".join(lines(answers[0]))
            if marker in text:
                notes[key] = text
    return notes


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    page = VisiblePage().visible(page)
    if "</html>" not in page or "<!--" in page or NEXT_LINK.search(page) or "Waka Ora Health Shuttle" not in page:
        raise ValueError("Incomplete shuttle page")
    booking, = re.findall(r"<h2>Book a shuttle</h2>(.*?)<h2>Questions</h2>", page, re.S)
    hours, contact = lines(booking)
    phone, = re.findall(r"\((0800 [0-9 ]+)\)", contact)
    if "Our phone lines" not in hours or "�" in booking or not re.fullmatch(r"0800 \d{3,4} \d{3,4}", phone):
        raise ValueError("Unrecognised phone information")
    table, = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if HIDDEN.search(re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S)) or HIDDEN.search(booking):
        raise ValueError("Hidden shuttle contact information")
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if not records or len(records) != table.count("<tr") or len(records) != table.count("</tr>") or "rowspan" in table:
        raise ValueError("Incomplete contact table")
    rows, skipped, unknown = [], [], []
    for i, record in enumerate(records):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", record, re.S)
        spans = [re.findall(r'colspan="([^"]*)"', a) for a, _ in cells]
        if (HIDDEN.search(record) or spans not in ([[], ["2"], []], [[], [], [], []])
                or len(cells) != record.count("<td") or len(cells) != record.count("</td>")):
            if i == 0:
                raise ValueError("Unexpected contact columns")
            skipped.append(f"Region row {i} (hidden or unreadable columns)")
            continue
        values = [lines(cell) for _, cell in cells]
        if i == 0:
            if values != [["Region"], ["Location"], ["Contact"]]:
                raise ValueError("Unrecognised contact headings")
            continue
        region = " ".join(values[0])
        regional = " ".join(values[-1])
        if not region or "�" in region:
            skipped.append(f"Region row {i}")
            continue
        if not re.fullmatch(r"0800 \d{3} \d{3,4}", regional):
            regional = None
            unknown.append(region)
        for col, names in enumerate(values[1:-1], 1):
            if not names:
                skipped.append(f"{region} location column {col}")
            for j, name in enumerate(names, 1):
                if not fold(name) or "�" in name:
                    skipped.append(f"{region} location column {col} line {j}")
                    continue
                rows.append(dict(region=region, location=name, regional_phone=regional))
    if not rows:
        raise ValueError("No readable locations")
    return rows, dict(phone_hours=hours, general_phone=phone, service_notes=service_notes(page),
                      skipped=skipped, skipped_count=len(skipped),
                      unknown_phone_regions=unknown, partial=bool(skipped or unknown))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="part of published region heading")
    parser.add_argument("--location", help="part of listed location name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not fold(s) for s in (args.region, args.location)):
            raise Invalid("Enter non-empty location or region text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=700000)
        if final != URL:
            raise ValueError("Unexpected shuttle directory redirect")
        rows, info = parse(raw.decode("utf-8", "replace"))
        matches = [r for r in rows if fold(args.region or "") in fold(r["region"])
                   and fold(args.location or "") in fold(r["location"])]
        if not matches:
            if info["skipped"]:
                raise ValueError("No verified match in incomplete contact table")
            raise Invalid("No matching location in the shuttle directory. Omit filters to list all.")
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(total=len(rows), returned=len(matches), paging_complete=True, notice=NOTE, **info)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify shuttle table ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["returned"], "of", meta["total"], "readable locations on one page")
        print(meta["notice"])
        print("General phone", meta["general_phone"], meta["phone_hours"])
        if meta["service_notes"]:
            print("General service information", *meta["service_notes"].values(), sep="\n")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"],
                  "Unknown regional numbers:", *meta["unknown_phone_regions"])
        for r in data["results"]:
            print(r["region"], r["location"], r["regional_phone"] or "Phone unknown", sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
