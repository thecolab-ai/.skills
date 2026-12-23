#!/usr/bin/env python3
"""Read Transperth disruption and service change listings."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.transperth.wa.gov.au/Service-Updates"
OWNER = "Transperth, Public Transport Authority of Western Australia"
SECTIONS = ("Service Disruptions", "Planned Service Changes")
HEADERS = ["Icon", "Notices", "Services Affected", "From", "Until"]
WARNING = ("Listing only. Dates are Perth local (AWST, UTC+8). Year, update time and current "
           "service state unknown. Check notice links for details.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def date_label(text):
    if not re.fullmatch(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (0?[1-9]|[12]\d|3[01]) "
                        r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", text):
        raise ValueError(f"Unrecognised date label: {text[:50]}")
    return text


def notice(row, section):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if len(cells) != 5:
        raise ValueError(f"Expected five {section} cells")
    links = re.findall(r'<a\b[^>]*href="([^"]+)"', cells[1])
    if len(links) != 1 or not re.fullmatch(re.escape(URL) + r"/Service-Update-Details/[\w-]+", links[0]):
        raise ValueError("Missing or unexpected notice URL")
    _, title, services, start, end = map(clean, cells)
    if not title or not services:
        raise ValueError("Missing title or affected services")
    return dict(title=title, services=services, start=date_label(start),
                until=date_label(end) if end else None, url=links[0], categories=[section])


def parse(page):
    # The sidebar repeats a three-column preview. Only full tables have this exact class.
    tables = re.findall(r'<table class="service-wid-tbl">(.*?)</table>', page, re.S)
    if len(tables) != 2 or "</html>" not in page.lower() or re.search(r'rel="next"', page, re.I):
        raise ValueError("Missing, paged or truncated Transperth tables")
    found = {}
    counts = {}
    for table in tables:
        caption = re.search(r"<caption>(.*?)</caption>", table, re.S)
        section = clean(caption[1]) if caption else ""
        headings = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        if section not in SECTIONS or section in counts or headings != HEADERS:
            raise ValueError("Changed Transperth notice headings")
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)[1:]
        if not rows or len(rows) != table.count('class="tp-news-article-link"') or table.count("<tr") != len(rows)+1:
            raise ValueError(f"Empty or incomplete section: {section}")
        counts[section] = len(rows)
        for row in rows:
            item = notice(row, section)
            existing = found.get(item["url"])
            if existing is None:
                found[item["url"]] = item
            elif section in existing["categories"] or dict(existing, categories=[section]) != item:
                raise ValueError("Conflicting or repeated notice")
            else:
                existing["categories"].append(section)
    return list(found.values()), counts


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", help="word, route number or phrase in Services Affected or title")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.service is not None and not args.service.strip():
            raise InputError("Supply a service name or number")
        page = nzfetch.fetch_text(URL, timeout=12, max_bytes=2000000, allowed_hosts={"www.transperth.wa.gov.au"})
        items, counts = parse(page)
        meta.update(section_rows=counts, unique_notices=len(items), paging_complete=True,
                    update_date_known=False, warning=WARNING)
        if args.service:
            pattern = re.compile(r"(?<!\w)" + re.escape(args.service.strip()) + r"(?!\w)", re.I)
            for item in items:
                fields = ["services", "title"]
                # Dates in titles such as "29 November Service Changes" are not route numbers.
                if args.service.strip().isdigit() and not re.search(r"\broutes?\b", item["title"], re.I):
                    fields.remove("title")
                item["matched_fields"] = [field for field in fields if pattern.search(item[field])]
            items = [item for item in items if item["matched_fields"]]
            if not items:
                raise InputError("No matching affected service in the tables. Service state unknown")
        meta["matched"] = len(items)
        payload = result_envelope(items, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        payload = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                                 meta, retry_after=exc.retry_after)
    except ValueError as exc:
        payload = error_envelope(6, str(exc), meta)

    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {URL} · retrieved {meta['retrieved_at']}")
        print(f"{len(items)} of {meta['unique_notices']} distinct notices. {WARNING}")
        for item in items:
            print(f"\n{', '.join(item['categories'])} · {item['title']}\n{item['services']}")
            if item.get("matched_fields") == ["title"]:
                print("Matched the notice title only")
            print(f"From {item['start']} · until {item['until'] or 'unknown'}\n{item['url']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
