#!/usr/bin/env python3
"""Canonical Python CLI for auckland-notices-to-mariners."""
from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html
import nztime  # noqa: E402

SOURCE_URL = "https://at.govt.nz/maritime-safety/local-notices-to-mariners"
PUBLISHER = "Auckland Transport"
LICENCE = "Auckland Transport copyright, personal non-commercial access. See source terms."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTE = ("AT listing only. Dates in the text may have passed. Current validity is unknown. "
        "Image descriptions only. Maps and weekly PDF contents excluded. Not for navigation.")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


NUMBER = r"\d+\s*[-‐‑‒–—―−]\s*\d{2}"


def notice_id(value):
    """Match the serial numerically while keeping AT's printed number for output."""
    # Plain text also contains space-separated numbers such as coordinates.
    if not re.search(r"[-‐‑‒–—―−]", html.unescape(value or "")):
        return None
    match = re.fullmatch(r"(\d+) (\d{2})", plain(value))
    if match:
        return (match[1].lstrip("0") or "0", match[2])


class PanelContent(HTMLParser):
    """Read quoted image attributes and reject prose outside the text blocks."""
    def __init__(self):
        super().__init__()
        self.images = []
        self.in_block = False

    def handle_starttag(self, tag, attrs):
        if tag == "at-text-block":
            self.in_block = True
        elif tag == "at-supporting-image":
            fields = dict(attrs)
            self.images.append({key: " ".join((fields.get("image-" + key) or "").split())
                                for key in ("alt", "caption")})

    def handle_endtag(self, tag):
        if tag == "at-text-block":
            self.in_block = False

    def handle_data(self, data):
        if not self.in_block and data.strip():
            raise ValueError("Unexpected notice text outside a text block")


def parse_notice(section):
    toggle = re.search(r'<at-accordion-toggle\s+subtitle="([^"]*)"\s+'
                       r'toggle-id="([^"]+)"\s+panel-id="([^"]+)">([^<]+)</at-accordion-toggle>', section)
    panel = re.search(r'<at-accordion-panel\s+toggle-id="([^"]+)"\s+panel-id="([^"]+)">'
                      r'(.*?)</at-accordion-panel>', section, re.S)
    if (not toggle or not panel or (toggle[2], toggle[3]) != (panel[1], panel[2])
            or section.count("<at-accordion-panel") != 1 or section.count("<at-accordion-toggle") != 1):
        raise ValueError("Missing or mismatched notice panel")
    heading = text(toggle[4])
    number = re.match(rf"({NUMBER})\s+\S", heading)
    blocks = re.findall(r"<at-text-block\b[^>]*>(.*?)</at-text-block>", panel[3], re.S)
    if (not number or not blocks or len(blocks) != section.count("<at-text-block")
            or len(blocks) != section.count("</at-text-block>") or not all(map(text, blocks))):
        raise ValueError("Missing or incomplete notice text")
    paragraphs = []
    for block in blocks:
        paragraphs.extend(text(line) for line in re.split(r"</(?:p|li|h\d)>|<br\s*/?>", block) if text(line))
    content = PanelContent()
    content.feed(panel[3])
    content.close()
    printed = re.sub(r"\D+", "-", number[1])
    return {"number": printed, "heading": heading, "images": content.images,
            "subtitle": text(toggle[1]), "text": "\n".join(paragraphs)}


def matches_text(row, term):
    wording = " ".join(row[key] for key in ("number", "heading", "subtitle", "text"))
    return term in plain(wording) or any(term in plain(value) for image in row["images"] for value in image.values())


def parse(document, today):
    document = visible_html(document)
    modified = re.findall(r'<meta name="modified" content="([^"]+)"', document)
    weekly = re.findall(r'href="(/media/[^"]+\.pdf)">Weekly local navigation warning summary:\s*'
                        r'(\d{1,2} [A-Za-z]+ \d{4})\s*\(PDF', document)
    listing = re.findall(r'Local notices to mariners currently in force\s*</h2>\s*'
                         r'<at-accordion\s[^>]*>(.*?)</at-accordion>', document, re.S)
    if len(modified) != 1 or len(weekly) != 1 or len(listing) != 1 or document.count("</html>") != 1:
        raise ValueError("Incomplete AT notice page or missing weekly summary")
    edited = datetime.strptime(modified[0], "%d/%m/%Y %I:%M:%S %p").date()
    summary = datetime.strptime(weekly[0][1], "%d %B %Y").date()
    if max(edited, summary) > today:
        raise ValueError("AT listing or weekly warning summary is future dated")
    section = re.compile(r"<at-accordion-section>(.*?)</at-accordion-section>", re.S)
    sections = section.findall(listing[0])
    pagination = (r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|(?:[?&]|&amp;)page=\d+"""
                  r"""|href\s*=\s*["'][^"']*/page/\d+\b|(?:load|show)\s+more""")
    if (section.sub("", listing[0]).strip() or len(sections) != document.count("<at-accordion-section")
            or len(sections) != document.count("</at-accordion-section>")
            or listing[0].count("<at-accordion-panel") != document.count("<at-accordion-panel")
            or re.search(pagination, document, re.I)):
        raise ValueError("Unexpected pagination or incomplete notice sections")
    rows, skipped = [], []
    for index, content in enumerate(sections, 1):
        try:
            rows.append(parse_notice(content))
        except ValueError:
            title = re.search(r"<at-accordion-toggle\b[^>]*>(.*?)</at-accordion-toggle>", content, re.S)
            skipped.append(text(title[1]) if title and text(title[1]) else f"Notice #{index}")
    numbers = [notice_id(r["number"]) for r in rows]
    for title in skipped:
        if match := re.match(rf"{NUMBER}\b", title):
            numbers.append(notice_id(match[0]))
    if len(set(numbers)) != len(numbers):
        raise ValueError("Duplicate AT notice number")
    return rows, edited.isoformat(), summary.isoformat(), "https://at.govt.nz" + html.unescape(weekly[0][0]), skipped


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts=["at.govt.nz"], timeout=10)
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description="Auckland Transport local notices to mariners")
    search = parser.add_subparsers(required=True).add_parser("search")
    search.add_argument("term", nargs="?", help="notice number, place or wording")
    search.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.term)
        if args.term is not None and not term:
            raise InputError("Supply a non-empty term or omit it to list notices")
        document = fetch_page(SOURCE_URL)
        rows, edited, summary, url, skipped = parse(document, nztime.now().date())
        if not rows and re.search(r"unavailable|unable to load|could not load|under maintenance|access denied|"
                                  r"something went wrong|temporarily offline|service error|not available|bad gateway",
                                  text(document), re.I):
            raise ValueError("Source unavailable")
        note = NOTE
        if (nztime.now().date() - datetime.fromisoformat(min(edited, summary)).date()).days > 14:
            note = "Listing or weekly summary over 14 days old. " + note
        number = notice_id(args.term)
        if number:
            selected = [r for r in rows if number == notice_id(r["number"])]
        else:
            selected = [r for r in rows if matches_text(r, term)]
        if skipped:
            note += f" Skipped {len(skipped)} unverifiable notices: " + ", ".join(skipped)
        elif not rows:
            note += " No local notices listed. Navigation hazards unknown."
        elif not selected:
            raise InputError("No matching local notices in AT's listing. Check the term or number.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=edited)
        meta.update(total_listed=len(rows) + len(skipped), total=len(selected), paging_complete=not skipped,
                    skipped_count=len(skipped), skipped=skipped, time_zone="Pacific/Auckland",
                    weekly_summary_date=summary, weekly_summary_url=url, note=note)
        if skipped and not selected:
            return error_envelope(6, "Cannot verify matches. " + note, meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print("© {publisher} | {total} matches of {total_listed} listed | page modified {latest_data} NZ"
              "\n{source_url} | retrieved {retrieved_at}\nWeekly summary {weekly_summary_date} "
              "{weekly_summary_url}\n{note}".format(**meta))
        for row in result["results"]:
            print("\n" + row["heading"], row["subtitle"])
            print(row["text"])
            for image in row["images"]:
                print("Image description:", image["alt"], image["caption"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
