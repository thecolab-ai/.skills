#!/usr/bin/env python3
"""Canonical Python CLI for nz-electrical-training."""
from __future__ import annotations

import argparse
import html
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import json
import sys

from provenance import error_envelope, provenance, result_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>?#\s]*\?(?:[^"'<>#\s]*&(?:amp;)?)?page=\d""", re.I,
)

SOURCE_URL = "https://www.ewrb.govt.nz/courses-and-exams/find-a-training-provider/"
PUBLISHER = "Electrical Workers Registration Board"
LICENCE = "Crown copyright with exceptions, acknowledge source and copyright status"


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


PATH = "/courses-and-exams/find-a-training-provider/"
NOTE = ("Regions and courses are independent provider-level lists. Course location, "
        "dates and current approval unknown. Check Show details for restrictions and omitted notes.")
HIDDEN = re.compile(
    r"<(?:s|del|strike|template)\b|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)"
    r"|line-through|\shidden\b", re.I,
)
NOTE_PHRASES = ("On demand subject to numbers", "Limited Certificates only",
                "Online training only", "Distance and international learning")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def listing(page, previous):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or '<h1>Find a training provider</h1>' not in page:
        raise ValueError("Incomplete provider page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    day = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    article, = re.findall(r'<article id="main-article".*?</article>', page, re.S)
    _, body = article.split('<ul class="c-provider-list">')
    cards, pager = body.split('<div class="c-provider-list-pagination">')
    blocks = re.split(r'(?=<li\b[^>]*\sclass="c-provider-list__item\b)', cards)
    if (blocks[0].strip() or not re.search(r"</li>\s*</ul>\s*</div>\s*$", cards) or len(blocks) <= 1
            or len(blocks) - 1 != cards.count('id="training-provider-item-')):
        raise ValueError("Unrecognised provider list")
    items, names = blocks[1:], []
    for pos, item in enumerate(items, 1):
        if f'id="training-provider-item-{pos}"' not in item:
            raise ValueError("Missing or repeated provider position")
        titles = re.findall(r'<h2 class="c-provider-list-title">(.*?)</h2>', item, re.S)
        names.append(clean(titles[0]) if len(titles) == 1 else None)
    if len(names) <= len(previous) or names[:len(previous)] != previous:
        raise ValueError("Directory changed while paging")
    links = re.findall(r'href="([^"]+)"', pager)
    if links:
        if links != [PATH + "?start=" + str(len(names))] or "Show more training providers" not in pager:
            raise ValueError("Unexpected next page")
    elif (not re.fullmatch(r"\s*</div>\s*</div>\s*</article>", pager)
          or re.search(r"""href\s*=\s*['"][^'"]*[?&]start=\d""", page, re.I)
          or PAGING_LINK.search(page) or re.search(r"Show more training providers", page, re.I)):
        raise ValueError("Incomplete pagination")
    return day, names, items, bool(links)


def provider(item, name, url, *, searching_notes=False):
    if not name or HIDDEN.search(item) or "�" in name:
        raise ValueError
    area, = re.findall(r'<p class="c-provider-list__region">(.*?)</p>', item, re.S)
    regions = [part.strip() for part in clean(area).split(",")]
    group, = re.findall(r'<ul class="c-provider-list__courses-list">(.*?)</ul>', item, re.S)
    pattern = r'<li class="c-provider-list__course">(.*?)</li>'
    courses = [clean(c) for c in re.findall(pattern, group, re.S)]
    if (not courses or re.sub(pattern, "", group, flags=re.S).strip()
            or len(courses) != item.count('class="c-provider-list__course"')
            or any(not v or "�" in v for v in regions + courses)):
        raise ValueError
    notes = re.findall(r'<div class="c-provider-list__notes">(.*?)</div>', item, re.S)
    if len(notes) != item.count('class="c-provider-list__notes"'):
        raise ValueError
    # Return only recognised phrases. Free text can also include contact details.
    excerpts = []
    for note in notes:
        if searching_notes and "�" in clean(note):
            raise ValueError
        previous = ""
        end = 0
        for paragraph in re.finditer(r"<p\b[^>]*>(.*?)</p>", note, re.S):
            part = clean(paragraph[1])
            if part in NOTE_PHRASES:
                # Only carry an explicit, adjacent course heading. Other paragraphs
                # can contain contact details or refer to unrelated courses.
                adjacent = not note[end:paragraph.start()].strip()
                heading = previous if adjacent and previous == "Safety training:" else None
                excerpts.append(dict(heading=heading, text=part))
            previous = part
            end = paragraph.end()
    return dict(provider=name, regions=regions, courses=courses, notes_present=bool(notes),
                note_excerpts=[e["text"] for e in excerpts], note_details=excerpts, directory_url=url)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source path or query")
    return body.decode("utf-8", "replace")


def directory():
    previous, pages, modified = [], [], None
    while len(pages) < 20:
        url = SOURCE_URL + (f"?start={len(previous)}" if previous else "")
        page = fetch_text(url, allowed_hosts={"www.ewrb.govt.nz"}, timeout=18)
        day, names, items, more = listing(page, previous)
        if modified and day != modified:
            raise ValueError("Directory dates changed while paging")
        pages.append(url)
        if not more:
            return day, names, items, pages
        previous, modified = names, day
    raise ValueError("More pages than expected")


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--provider", help="Provider name fragment")
    parser.add_argument("--region", help="Exact published area label")
    parser.add_argument("--course", help="Course title fragment")
    parser.add_argument("--note", help="Fragment of a recognised note excerpt only")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        for arg in (args.provider, args.region, args.course, args.note):
            if arg is not None and not plain(arg):
                raise InputError("Supply nonblank filters")
        day, names, items, pages = directory()
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=day.isoformat())
        age = (nztime.now().date() - day).days
        if age < 0:
            raise ValueError("Future page date")
        rows, skipped = [], []
        for pos, (name, item) in enumerate(zip(names, items), 1):
            try:
                row = provider(item, name, pages[-1], searching_notes=bool(args.note))
            except ValueError:
                skipped.append(dict(position=pos, provider=name, reason="Missing, hidden or damaged fields"))
                continue
            if (plain(args.provider or "") in plain(name)
                    and (not args.region or plain(args.region) in map(plain, row["regions"]))
                    and (not args.note or any(plain(args.note) in plain(n) for n in row["note_excerpts"]))
                    and any(plain(args.course or "") in plain(c) for c in row["courses"])):
                rows.append(row)
        warnings = ["Page date over a year old. Verify directly with EWRB."] if age > 365 else []
        meta.update(pages=pages, paging_complete=True, total=len(names), returned=len(rows),
                    partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped),
                    warnings=warnings, note=NOTE, provider_dates=None)
        if not rows:
            message = "No verified provider matches"
            if args.note:
                message += " using recognised note excerpts only. Other notes are omitted."
            return error_envelope(6 if skipped else 2, message, meta)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify training directory ({exc})", meta)


def main(argv):
    result = lookup(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE_URL, m.get("skipped", ""), file=sys.stderr)
    else:
        print(PUBLISHER, "© Crown copyright", m["pages"][-1])
        print("Page modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "providers on", len(m["pages"]), "pages.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], *m["warnings"])
        for row in result["results"]:
            print(row["provider"], "|", ", ".join(row["regions"]))
            print("Courses", " / ".join(row["courses"]))
            if row["notes_present"]:
                print("Read provider notes at source.")
                for excerpt in row["note_details"]:
                    print(excerpt["heading"] or "Note excerpt", excerpt["text"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
