#!/usr/bin/env python3
"""Read NSW Resources Regulator mine safety document listings."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.resources.nsw.gov.au"
ROOT = f"https://{HOST}/regulator-library"
OWNER = "NSW Resources Regulator"
LICENCE = "© State of New South Wales. CC BY 4.0 with exclusions."
TYPES = {"alert": ("29", "Safety alert"), "bulletin": ("28", "Safety bulletin"),
         "incident": ("30", "Incident summary")}
ITEM = '<div class="nsw-list-item views-row">'
NOTE = ("Library publication dates in NSW. Titles may refer to other dates. "
        "Document status as listed. No live incidents or PDF contents.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def title_key(text):
    return re.sub(r"\b(sa|sb) ?([0-9]{2}) ?([0-9]{2})\b", r"\1\2 \3", text)


def matches_title(title, term):
    # Keep partial references searchable as printed, even in compact titles.
    text = plain(title)
    return term in text or title_key(term) in title_key(text)


def selected(page, name):
    choices, = re.findall(r'<select [^>]*name="' + name + r'"[^>]*>(.*?)</select>', page, re.S)
    chosen, = re.findall(r'<option value="([^"]+)" selected="selected">([^<]+)</option>', choices)
    return chosen


def read_page(kind, year_code, year, page_num):
    code, label = TYPES[kind]
    link = ROOT + "?" + urlencode(dict(document_type_target_id=code, display_date_value=year_code, page=page_num))
    raw, _, final = nzfetch.fetch_bytes(link, timeout=16, max_bytes=1500000, allowed_hosts={HOST})
    target = urlsplit(final)
    if (target._replace(query="", fragment="").geturl().rstrip("/") != ROOT
            or sorted(parse_qsl(target.query, keep_blank_values=True)) != sorted(parse_qsl(urlsplit(link).query))):
        raise ValueError("Library redirect changed the requested filters or page")
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", raw.decode("utf-8"), flags=re.S | re.I)
    filters = re.findall(r"""<input\b[^>]*\sname\s*=\s*["']keywords["'][^>]*>""", page, re.I)
    filtered = any(not re.search(r"""\svalue\s*=\s*(?:""|'')""", tag, re.I) for tag in filters)
    if ("<title>Resources Regulator library | NSW Resources</title>" not in page or "</html>" not in page
            or filtered
            or selected(page, "document_type_target_id") != (code, label)
            or selected(page, "document_status_value")[0] != "All"
            or selected(page, "sort_by")[0] != "display_date_value_1"):
        raise ValueError("Unexpected library filters or incomplete page")
    key, label_year = selected(page, "display_date_value")
    if (key != year_code or not re.fullmatch(r"[0-9]{4}", label_year)
            or (year is not None and label_year != str(year))):
        raise ValueError("Published year filter does not match the requested year")
    return page, link


def entries(page, number):
    counts = re.findall(r"<p>Showing page ([0-9]+) of ([0-9]+) pages</p>", page)
    pagers = re.findall(r'<ul class="nsw-pagination js-pager__items">(.*?)</ul>', page, re.S)
    if not counts or "No results found." in page:
        # The library renders an explicit result panel and an empty pager.
        panels = re.findall(r'<div class="nsw-search-results">(.*?)</div>', page, re.S)
        if (number or counts or [p.strip() for p in panels] != ["<p>No results found.</p>"]
                or re.search(r"service unavailable|unable to load|failed to load|under maintenance", page, re.I)
                or [p.strip() for p in pagers] != [""]
                or re.search(r"""nsw-list-item|\.pdf|Showing page|rel\s*=\s*['"]?next|<time\b""", page, re.I)):
            raise ValueError("Missing or conflicting library results")
        return [], 0
    (current, total), = counts
    pages = int(total)
    if not number + 1 == int(current) <= pages <= 12:
        raise ValueError("Unexpected library page count")
    if int(current) == pages and re.search(r"""rel\s*=\s*['"]?next\b|nsw-pagination__item--next-page""", page, re.I):
        raise ValueError("Library pager conflicts with the published page count")
    # Numbered links use zero-based URL indexes, even without rel="next".
    for pager in pagers:
        for href in re.findall(r"""href=["']([^"']+)["']""", pager):
            for key, value in parse_qsl(urlsplit(html.unescape(href)).query):
                if key == "page" and not 0 <= int(value) < pages:
                    raise ValueError("Library link exceeds the published page count")
    items = re.findall(re.escape(ITEM) + r"(.*?)</span></div></div>", page, re.S)
    content = 'class="nsw-list-item__content"'
    if (not items or len(items) != page.count(ITEM) or sum(item.count(content) for item in items) != page.count(content)
            or number + 1 < pages and len(items) != 10):
        raise ValueError("Incomplete library page")
    return items, pages


def document(raw, label, year, today):
    if raw.count('class="nsw-list-item__content"') != 1:
        raise ValueError("Unexpected document structure")
    if re.search(r'<(?:s|strike|del)\b|line-through|\ufffd|display\s*:\s*none|\shidden\b', raw, re.I):
        raise ValueError("Withdrawn or unreadable item")
    category, = re.findall(r'<div class="field field-document-type [^"]*">(.*?)</div>', raw, re.S)
    (iso, display), = re.findall(r'<time datetime="([^"]+)">([^<]+)</time>', raw)
    day = datetime.strptime(display, "%d %B %Y").date()
    if (clean(category) != label or datetime.fromisoformat(iso.replace("Z", "+00:00")).date() != day
            or day.year != year or day > today):
        raise ValueError("Unexpected date or type")
    heading, = re.findall(r'<h3 class="nsw-list-item__title">(.*?)</h3>', raw, re.S)
    (href, text), = re.findall(r'<a href="([^"]+)">(.*?)</a>', heading, re.S)
    href = html.unescape(href)
    caption = clean(text)
    suffix = re.search(r"(?:^| )\(PDF(?:, ([^()]+))?\)$", caption, re.I)
    title = caption[:suffix.start()] if suffix else caption
    if re.fullmatch(r"PDF(?:, .*|)", title, re.I):
        raise ValueError("File label without document title")
    if not title or not re.fullmatch(r"https://www\.resources\.nsw\.gov\.au/sites/default/files/[^?#\s]+\.pdf", href, re.I):
        raise ValueError("Missing title or unexpected PDF link")
    status = re.findall(r"<h5>Document Status</h5>\s*([^<]*)</div>", raw)
    value = clean(status[0]) if len(status) == 1 else None
    return dict(document_type=label, published=day.isoformat(), title=title, pdf_url=href,
                document_status=value or None, pdf_size=suffix.group(1) if suffix else None)


def listing(args, today):
    year = int(args.year) if args.year else today.year
    if year > today.year or year < 1900:
        raise Invalid("Use a published year")
    # The library uses relative year numbers. Verify the selected label on every page.
    code = "1"
    first, url = read_page(args.type, "1", None if args.year else today.year, 0)
    if args.year:
        choices, = re.findall(r'<select [^>]*name="display_date_value"[^>]*>(.*?)</select>', first, re.S)
        years = {y: key for key, y in re.findall(r'<option value="([0-9]+)"[^>]*>([0-9]{4})</option>', choices)}
        if args.year not in years:
            raise Invalid("Choose a single year from " + ", ".join(years))
        code = years[args.year]
        if code == "1" and selected(first, "display_date_value")[1] != args.year:
            raise ValueError("Published year filter does not match the requested year")
        if code != "1":
            first, url = read_page(args.type, code, year, 0)
    items, pages = entries(first, 0)
    records, skipped = [], []
    counts = Counter()
    for number in range(pages):
        if number:
            page, _ = read_page(args.type, code, year, number)
            items, count = entries(page, number)
            if count != pages:
                raise ValueError("Library page count changed")
        for i, item in enumerate(items, 1):
            where = f"page {number+1} item {i}"
            try:
                row = document(item, TYPES[args.type][1], year, today)
                records.append((where, row))
                counts[row["pdf_url"]] += 1
            except (ValueError, OverflowError):
                # Even a damaged item can repeat another document's link.
                counts.update({html.unescape(url) for url in re.findall(r'<a href="([^"]+)"', item)})
                heading = re.search(r"<h3\b[^>]*>(.*?)</h3>", item, re.S)
                if heading:
                    where += " " + clean(heading.group(1))
                skipped.append(where + ": invalid document")
    verified = []
    for where, row in records:
        if counts[row["pdf_url"]] > 1:
            skipped.append(where + " " + row["title"] + ": repeated PDF link")
        else:
            verified.append(row)
    term = plain(args.search)
    rows = [r for r in verified if matches_title(r["title"], term)]
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=max((r["published"] for r in rows), default=None))
    meta.update(total=len(verified)+len(skipped), returned=len(rows), pages=pages, paging_complete=True,
                year=year, partial=bool(skipped or any(not r["document_status"] for r in rows)),
                skipped_count=len(skipped), skipped=skipped, note=NOTE)
    if pages and not rows:
        if skipped:
            return error_envelope(6, "No verified match in incomplete results", meta)
        return error_envelope(2, "No matching document title", meta)
    if not pages:
        meta["note"] += " None listed. Check the regulator for updates."
    return result_envelope(rows, meta)


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--type", choices=TYPES, default="alert")
    parser.add_argument("--year", help="Publication year, default current NSW year")
    parser.add_argument("--search", help="Title substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.year is not None and not re.fullmatch(r"[0-9]{4}", args.year):
            raise Invalid("Use YYYY for the publication year")
        if args.search is not None and not plain(args.search):
            raise Invalid("Enter a title or document number")
        return listing(args, today or datetime.now(ZoneInfo("Australia/Sydney")).date())
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Library network error: {exc}", provenance(ROOT, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        code, message = 6, f"Cannot verify NSW document library: {exc}"
    return error_envelope(code, message, provenance(ROOT, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
        if m.get("skipped"):
            print("Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print("{returned} matches of {total} listings in {year} across {pages} page(s)".format(**m))
        print(m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["published"], row["document_type"], "|", row["title"], "|",
                  row["document_status"] or "status unknown", row["pdf_url"], row["pdf_size"] or "")
        print(OWNER, LICENCE, m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
