#!/usr/bin/env python3
"""Read the DAFF Live Animal Export Advisory Notices index."""
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.agriculture.gov.au"
ORIGIN = "https://" + HOST
PATH = "/biosecurity-trade/export/controlled-goods/live-animals/advisory-notices"
URL = ORIGIN + PATH
OWNER = "Department of Agriculture, Fisheries and Forestry"
SECTIONS = ("Latest notices", "Recently issued export advisory notices",
            "Export advisory notices containing regulatory requirements")
NUMBER = r"[0-9]{4}-[0-9]{2}"
NOTICE = ("Index snapshot only. Publication dates appear only in Latest notices. Some notice numbers "
          "are absent. The department moves ongoing requirements onto other pages. Check linked notices "
          "and current DAFF requirements separately. No determination of current effect.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def search_key(value):
    return plain(value.replace("/", " "))


def text(node):
    return " ".join("".join(node.itertext()).split())


def record(row, section, updated):
    if (row.tag != "tr" or row.attrib or len(row) != (3 if section == SECTIONS[0] else 2)
            or any(c.tag != "td" or c.attrib for c in row) or any(len(c) for c in row[:-1])):
        raise ValueError("Unexpected notice cells")
    number, title = map(text, row[-2:])
    link, = row[-1]
    if (not re.fullmatch(NUMBER, number) or int(number[:4]) > updated.year
            or not title or "\ufffd" in title or link.tag != "a" or len(link) or text(link) != title
            or any(k not in {"href", "title"} and not k.startswith("data-entity-") for k in link.attrib)
            or link.get("href", "").removeprefix(ORIGIN) != PATH + "/" + number):
        raise ValueError("Unverified notice title, number or link")
    published = None
    if len(row) == 3:
        day = datetime.strptime(text(row[0]), "%d %B %Y").date()
        if day > updated or day.year != int(number[:4]):
            raise ValueError("Date conflicts with number or update")
        published = day.isoformat()
    return dict(section=section, number=number, title=title, published=published, notice_url=URL + "/" + number)


def parse(page, now, zone):
    page = visible_html(page, retain_hidden=r'<tr\b')
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page or re.search(r"""rel\s*=\s*['"]?next\b|pager__item""", page, re.I)
            or page.count("<h2>Export advisory notices</h2>") != 1):
        raise ValueError("Incomplete, paged or changed notice index")
    stamp, = re.findall(r'Page last updated: </span><span class="field-content">'
                        r'<time datetime="([^"]+)" class="datetime">([^<]+)</time>', page)
    raw, displayed = stamp
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+(?:10|11):00", raw):
        raise ValueError("Unexpected update timestamp or offset")
    updated = datetime.fromisoformat(raw)
    if (not updated.tzinfo or updated > now or updated.astimezone(zone).utcoffset() != updated.utcoffset()
            or datetime.strptime(displayed, "%d %B %Y").date() != updated.date()):
        raise ValueError("Future or inconsistent page timestamp")
    body, end, _ = page.split("<h2>Export advisory notices</h2>")[1].partition("<h2>Market access notices</h2>")
    tables = re.findall(r'<table class="table"(?: style="width:100%;")?>.*?</table>', body, re.S)
    if not end or len(tables) != len(SECTIONS) or body.count("<table") != len(tables):
        raise ValueError("Expected three advisory tables")
    # Inspect section wrappers separately so a hidden row affects just that notice.
    shared = body
    for table in tables:
        shared = shared.replace(table, "")
    if re.search(r"<(?:del|strike|s|template|script|noscript)\b|<[^>]*\bhidden\b"
                 r"|display\s*:\s*none|visibility\s*:\s*hidden|line-through", shared, re.I):
        raise ValueError("Hidden or withdrawn advisory section")
    parsed, skipped, totals = [], [], {}
    for section, table in zip(SECTIONS, tables):
        before, _, body = body.partition(table)
        if before.count("<h3") != 1 or not re.search(">" + re.escape(section) + r"(?:</button>)?</h3>", before):
            raise ValueError("Unexpected advisory section")
        header = "<th>Date</th>" if section == SECTIONS[0] else ""
        start = "<thead><tr>" + header + "<th>Number</th><th>Title</th></tr></thead><tbody>"
        content = table.split(">", 1)[1]
        if not content.startswith(start) or not content.endswith("</tbody></table>"):
            raise ValueError("Changed notice headings or table structure")
        records = content[len(start):-len("</tbody></table>")]
        blocks = re.findall(r"<tr\b[^>]*>.*?</tr>", records, re.S)
        if not blocks or len(blocks) != records.count("<tr") or "".join(blocks) != records:
            raise ValueError("Incomplete notice rows")
        totals[section] = len(blocks)
        for pos, block in enumerate(blocks, 1):
            ident = dict(section=section, position=pos)
            try:
                row = ET.fromstring(block.replace("&nbsp;", " "))
                if len(row) >= 2 and re.fullmatch(NUMBER, text(row[-2])):
                    ident["number"] = text(row[-2])
                parsed.append((ident, record(row, section, updated.date())))
            except (ValueError, ET.ParseError):
                skipped.append(dict(ident, reason="Unverified fields, date or notice link"))
    counts = Counter(item["number"] for _, item in parsed)
    rows = []
    for ident, item in parsed:
        if counts[item["number"]] > 1:
            skipped.append(dict(ident, reason="Duplicate notice number"))
        else:
            rows.append(item)
    if not rows:
        raise ValueError("No verifiable notices")
    stale = now - updated > timedelta(days=90)
    return rows, dict(latest_data=raw, page_over_90_days_old=stale, total=sum(totals.values()),
                      section_totals=totals, paging_complete=True, partial=bool(skipped or stale),
                      skipped=skipped, skipped_count=len(skipped), notice=NOTICE)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def notice_details(row, today):
    """Verify the linked page independently. Leave the index's date untouched."""
    url = row["notice_url"]
    page = re.sub(r"<!--.*?-->", "", fetch_text(url), flags=re.S)
    if not page.rstrip().endswith("</html>") or "\ufffd" in page:
        raise ValueError("Incomplete notice page")
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    articles = re.findall(r"<article\b[^>]*>(.*?)</article>", page, re.S)
    if len(headings) != 1 or len(articles) != 1:
        raise ValueError("Expected one linked notice heading and article")
    title = " ".join(html.unescape(re.sub(r"<[^>]*>", "", headings[0])).split())
    if not re.match(re.escape(row["number"]) + r"(?:\s*[:–—-]|\s+)", title):
        raise ValueError("Linked notice number does not match the index")
    article = articles[0]
    # Older pages wrap the opening date in nested divs and strong tags.
    opening = re.search(r'<div class="[^"]*\bfield--name-body\b[^"]*">\s*'
                        r'(?:<div\b[^>]*>\s*)*<p>((?:<strong>)?[^<]+(?:</strong>)?)</p>', article)
    if not opening:
        raise ValueError("Missing linked notice date")
    date_text = html.unescape(re.sub(r"</?strong>", "", opening[1])).replace("\u200b", "").strip()
    day = datetime.strptime(date_text, "%d %B %Y").date()
    if (day > today or str(day.year) != row["number"][:4]
            or row["published"] and day.isoformat() != row["published"]):
        raise ValueError("Linked notice date conflicts with index or current date")
    body = article[opening.end():]
    paragraphs = list(re.finditer(r"<h2>Purpose(?:\s|&nbsp;)*</h2>\s*<p>(.*?)</p>", body, re.S))
    purpose = None
    # Check wrappers leading into Purpose too, but exclude unrelated hidden footers.
    if len(paragraphs) == 1 and not re.search(
            r"<(?:s|strike|del|script|style|template|noscript)\b|<[^>]*\bhidden\b"
            r"|display\s*:\s*none|visibility\s*:\s*hidden|line-through", body[:paragraphs[0].end()], re.I):
        paragraph = re.sub(r"<br\s*/?>", " ", paragraphs[0][1])
        purpose = " ".join(html.unescape(re.sub(r"<[^>]*>", "", paragraph)).split()) or None
    return dict(provenance(url, OWNER), published=day.isoformat(), purpose_first_paragraph=purpose)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--search", help="Part of the printed notice title")
    group.add_argument("--number", help="Exact advisory number YYYY-NN")
    parser.add_argument("--details", action="store_true", help="Read date and opening purpose paragraph for one --number")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
    try:
        args = parser.parse_args(argv)
        term = search_key(args.search or "")
        if args.search is not None and not term:
            raise InputError("Supply title text")
        if args.details and args.number is None:
            raise InputError("--details requires --number")
        if args.number is not None:
            parts = re.fullmatch(r"([0-9]{4})\s*[-‐‑‒–—―−]\s*([0-9]{1,2})", args.number.strip())
            if not parts:
                raise InputError("Supply the printed number as YYYY-NN")
            args.number = f"{parts[1]}-{parts[2].zfill(2)}"
        zone = ZoneInfo("Australia/Sydney")
        page = fetch_text(URL)
        rows, detail = parse(page, datetime.now(timezone.utc), zone)
        found = [r for r in rows if term in search_key(r["title"]) and (not args.number or args.number == r["number"])]
        year = detail["latest_data"][:4]
        credit = (f"{OWNER}. {year}. Live Animal Export Advisory Notices. {URL} © {OWNER} {year}. "
                  "Selected and reformatted. CC BY 4.0 with exceptions. https://www.agriculture.gov.au/about/copyright")
        meta = provenance(URL, OWNER, licence=credit)
        meta.update(detail, returned=0)
        if not found and detail["skipped"]:
            raise ValueError("No verified match in partial listing")
        if not found:
            raise InputError("No matching verified notice in this index. Check coverage and archives.")
        if args.details:
            meta["detail_url"] = found[0]["notice_url"]
            found[0]["details"] = notice_details(found[0], datetime.now(zone).date())
        meta["returned"] = len(found)
        return result_envelope(found, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney timezone data required", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify advisory data: {exc}", meta)


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
