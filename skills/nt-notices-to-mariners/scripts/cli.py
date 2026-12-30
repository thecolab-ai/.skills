#!/usr/bin/env python3
"""Read the NT Government's two Notice to Mariners indexes."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://nt.gov.au/marine/marine-safety/directions-and-notices/notice-to-mariners"
OWNER = "Northern Territory Government"
LICENCE = "Copyright NT Government. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
ACST = timezone(timedelta(hours=9, minutes=30))
SECTIONS = {"local": "Port of Darwin", "coastal": "NT coastal waters"}
HEADER = ["NtM number and name", "Date published", "Notice type"]
TYPES = ("Temporary", "Permanent", "Preliminary")
NOTICE = re.compile(r"(local|coastal) ntm (\d{4}) (\d+) (.+)")
NOTE = ("Index entries only. Dates are publication dates in the NT (ACST). "
        "Current validity, cancellations and navigational conditions unknown. "
        "Use the official notices and updates for details.")


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


class NoticeLinks(HTMLParser):
    """Count actual href attributes, including links on otherwise damaged rows."""

    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.urls.extend(value for key, value in attrs if key == "href")


def parse_table(section, body, today, counts=None):
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", body, re.S)]
    expected = HEADER + (["Publish Date"] if section == "local" else [])
    if headers != expected or body.count("<tbody>") != 1 or body.count("</tbody>") != 1:
        raise ValueError(f"Changed {section} table headings or layout")
    layout = re.fullmatch(
        r"\s*<thead\b[^>]*>\s*<tr\b[^>]*>\s*(?:<th\b[^>]*>[^<]*</th>\s*)+</tr>\s*</thead>\s*"
        r"<tbody>(.*?)</tbody>\s*", body, re.S)
    if not layout:
        raise ValueError(f"Incomplete {section} table")
    rows = []
    data = layout[1]
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", data, re.S)
    if (len(records) + 1 != len(re.findall(r"<tr\b", body))
            or len(records) + 1 != body.count("</tr>")
            or re.sub(r"<tr\b[^>]*>.*?</tr>", "", data, flags=re.S).strip()):
        raise ValueError(f"Incomplete {section} listings")
    for number, tr in enumerate(records, 1):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", tr, re.S)
        first = cells[0][1] if cells else tr
        title = re.sub(r" PDF \([0-9.]+ [KM]B\)$", "", clean(first))
        links = NoticeLinks()
        links.feed(tr)
        links.close()
        if counts is not None:
            counts.update(links.urls)
        url = links.urls[0] if len(links.urls) == 1 else None
        anchor = re.search(r"<a\b[^>]*>(.*?)</a>", first, re.S)
        identifier = NOTICE.fullmatch(plain(title))
        if (len(cells) != len(expected) or len(cells) != len(re.findall(r"<td\b", tr))
                or re.sub(r"<td\b[^>]*>.*?</td>", "", tr, flags=re.S).strip()
                or len(re.findall(r"<a\b", tr)) != 1 or not url or not anchor
                or not re.fullmatch(r"https://nt\.gov\.au/(?:__data/assets/pdf_file|_media/docs)/[\w/.,-]+\.pdf", url, re.I)
                or clean(anchor[1]) != clean(first) or not identifier or identifier[1] != section):
            rows.append(dict(title=title or f"{section} row {number}", published=None))
            continue
        kind = clean(cells[2][1])
        try:
            published = datetime.strptime(clean(cells[1][1]), "%d %b %Y").date()
        except ValueError:
            published = None
        if (not published or published > today or f'data-order="{published:%Y%m%d}"' not in cells[1][0]
                or kind not in TYPES):
            published = None
        rows.append(dict(section=section, area=SECTIONS[section], title=title,
                         published=published.isoformat() if published else None, notice_type=kind, pdf_url=url))
    return rows


def parse(page, today, empty=None):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    tables = re.findall(r'<table\b[^>]*id="noticeToMariners-([^"]+)"[^>]*>(.*?)</table>', page, re.S)
    if (len(tables) != 2 or {k for k, _ in tables} != set(SECTIONS)
            or "</html>" not in page or NEXT_LINK.search(page)
            or re.search(r'serverSide["\']?\s*:\s*true', page, re.I)):
        raise ValueError("NT notice tables missing or paging changed")
    rows = []
    counts = Counter()
    for key, body in tables:
        entries = parse_table(key, body, today, counts)
        if not entries and re.search(r"service unavailable|unable to load|failed to load|under maintenance", page, re.I):
            raise ValueError("Cannot verify empty notice table")
        if not entries and empty is not None:
            empty.append(key)
        rows.extend(entries)
    for row in rows:
        if row["published"] and counts[row["pdf_url"]] > 1:
            row["published"] = None
    verified = [r for r in rows if r["published"]]
    if rows and not verified:
        raise ValueError("No verifiable notices")
    return verified, [r["title"] for r in rows if not r["published"]]


def search_key(text):
    return "".join(c for c in plain(text) if c.isalnum())


def title_matches(title, query):
    # A short number identifies a notice, even when the index omits zero padding.
    number = re.fullmatch(r"(?:(local|coastal) )?(?:ntm )?(?:(\d{4})[ /]+)?#? *(\d{1,3})", plain(query))
    if number:
        section, year, serial = number.groups()
        entry = NOTICE.fullmatch(plain(title))
        return ((not section or section == entry[1]) and (not year or year == entry[2])
                and serial.lstrip("0") == entry[3].lstrip("0"))
    return search_key(query) in search_key(title)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, accept="text/html", timeout=16, max_bytes=1500000,
                                         allowed_hosts={"nt.gov.au"})
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS, type=plain)
    parser.add_argument("--type", choices=TYPES, type=lambda s: plain(s).title(), help="listed notice type")
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--find", help="title substring, notice number or year-number")
    search.add_argument("--contains", help="title substring even for partial numbers")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = args.find if args.contains is None else args.contains
        term = search_key(query or "")
        if query is not None and not term:
            raise InputError("Search text must not be blank")
        page = fetch_page(SOURCE)
        now = datetime.now(ACST)
        empty = []
        rows, skipped = parse(page, now.date(), empty)
        warning = f"Skipped {len(skipped)} unverified notices: " + ", ".join(skipped) if skipped else ""
        found = [r for r in rows if (term in search_key(r["title"]) if args.contains is not None
                                     else title_matches(r["title"], args.find or ""))
                 and (not args.type or r["notice_type"] == args.type)
                 and (not args.section or r["section"] == args.section)]
        if rows and not found and args.section not in empty:
            if skipped:
                raise ValueError("No verified match in partial index. " + warning)
            raise InputError("No matching index entries. Conditions unknown.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=max((r["published"] for r in rows), default=None),
                          retrieved_at=now.isoformat())
        meta.update(latest_data_kind="newest verified publication across both tables", total_notices=len(rows),
                    matched_notices=len(found), paging_complete=True, note=NOTE,
                    section_counts={key: sum(r["section"] == key for r in rows) for key in SECTIONS})
        if warning:
            meta.update(partial=True, skipped_count=len(skipped), warning=warning)
        if empty:
            meta["note"] += f" None listed for {', '.join(empty)}. Conditions unknown."
        data = result_envelope(found, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"NT notices unavailable: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {SOURCE} · retrieved {meta['retrieved_at']}")
        print(f"{len(found)} of {len(rows)} notices across both tables · latest publication {meta.get('latest_data', 'unknown')}")
        print(meta["note"])
        if warning:
            print(warning)
        for row in found:
            print(f"{row['published']} · {row['area']} · {row['notice_type']} · {row['title']}\n{row['pdf_url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
