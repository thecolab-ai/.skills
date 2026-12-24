#!/usr/bin/env python3
"""Read Environment Canterbury regional park notices, including undated and historical items."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.ecan.govt.nz/your-region/living-here/regional-parks/notices"
OWNER = "Environment Canterbury"
ZONE = "Pacific/Auckland"
NOTICE = ("Published notices only. Dates may be headings or work periods. Older, undated and "
          "future items can appear together. Current access, conditions and safety are unknown. "
          "Check the original notice and maps. Absence of a notice does not mean open.")
CARD = '<div class="row listpage-item">'


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def timing(label, today):
    if not label:
        return "undated"
    if " to " in label:
        first, last = (datetime.strptime(part, "%B %Y").date() for part in label.split(" to "))
        if first > last:
            raise ValueError("Reversed notice period")
        reference = today.replace(day=1)
    else:
        first = last = datetime.strptime(label, "%d %B %Y").date()
        reference = today
    if first > reference:
        return "future label"
    return "past label" if last < reference else "label includes today"


def notice(card, today):
    header, body = card.split('<div class="listpage-item__text">')
    title, = re.findall(r"<h3>(.*?)</h3>", header, re.S)
    dates = re.findall(r'<div class="listpage-item__subtitle">(.*?)</div>', header, re.S)
    if len(dates) > 1 or len(dates) != header.count("listpage-item__subtitle"):
        raise ValueError("Changed date heading")
    label = clean(dates[0]) if dates else None
    if not clean(title) or (dates and not label) or not re.search(r"</div>\s*</div>\s*</div>\s*$", body):
        raise ValueError("Incomplete notice")
    if "<div" in body or re.search(r"<(?:script|style|iframe|form)\b", card, re.I):
        raise ValueError("Unexpected content in notice")
    if any(len(re.findall(rf"<{tag}\b", body)) != body.count(f"</{tag}>") for tag in ("p", "li", "h3")):
        raise ValueError("Incomplete notice text")
    blocks = [clean(x) for x in re.split(r"</(?:p|li|h3)>|<br\s*/?>", body) if clean(x)]
    if not blocks:
        raise ValueError("Missing notice text")
    links = []
    for path in re.findall(r'(?:src|href)="([^"]+)"', card):
        if path.startswith("data:image/"):
            continue
        if not path.startswith("/assets/") or ".." in path:
            raise ValueError("Unexpected notice link")
        url = urljoin(URL, html.unescape(path))
        if url not in links:
            links.append(url)
    return dict(title=clean(title), date_label=label, label_timing=timing(label, today),
                notice_lines=blocks, linked_assets=links)


def parse(page, today):
    if ("</html>" not in page or "\ufffd" in page or "pagination" in page.lower()
            or re.search(r"""rel=['"]next['"]""", page)):
        raise ValueError("Incomplete or paginated notices")
    _, main = page.split("<h1>Regional parks notices</h1>")
    listing, footer = main.split('<div class="contentfooter">')
    updated, = re.findall(r'Last updated:</strong>\s*<time datetime="([^"]+)"', footer)
    page_date = datetime.strptime(updated, "%Y-%m-%d %H:%M:%S").date()
    if page_date > today:
        raise ValueError("Future page update")
    rows = [notice(card, today) for card in listing.split(CARD)[1:]]
    if (not rows or len(rows) != listing.count("listpage-item__content")
            or len(rows) != listing.count("listpage-item__text") or len({r["title"] for r in rows}) != len(rows)):
        raise ValueError("Missing or repeated notice")
    return rows, page_date


def lookup(query=None):
    if query is not None and not query.strip():
        raise Invalid("Enter text to find")
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.ecan.govt.nz"}, timeout=15, max_bytes=1_000_000)
    today = datetime.now(ZoneInfo(ZONE)).date()
    rows, page_date = parse(page, today)
    matches = [r for r in rows if query is None or query.strip().casefold() in
               " ".join([r["title"], *r["notice_lines"]]).casefold()]
    if not matches:
        raise Invalid("No matching notice text. Access remains unknown. Omit --find to see all notices.")
    meta = provenance(URL, OWNER, licence="Council copyright, personal informational non-commercial use only")
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, timezone=ZONE,
                page_footer_date=page_date.isoformat(), page_footer_over_year_old=(today - page_date).days > 365,
                warning=NOTICE)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="text in a notice title or body, ignoring case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.find)
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Notices unknown. {exc}"
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Notices unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"Page footer {meta['page_footer_date']} | {meta['returned']}/{meta['total']} notices | {ZONE}")
        print(NOTICE)
        for row in data["results"]:
            print(row["title"], row["date_label"] or "unknown date", row["label_timing"], sep=" | ")
            print(*row["notice_lines"], *row["linked_assets"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
