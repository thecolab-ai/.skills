#!/usr/bin/env python3
"""Find Australian business program pages or read one published grant summary."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Commonwealth of Australia"
LICENCE = "© Commonwealth of Australia 2020, CC BY 3.0 Australia with exceptions"
SITEMAP = "https://business.gov.au/sitemap.xml"
BASE = "https://business.gov.au/grants-and-programs/"
SLUG = r"[a-z0-9][a-z0-9-]*"
MIN_PROGRAMS = 400


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--keywords", help="match all words in the program URL slug")
    group.add_argument("--program", help="exact URL slug from search results")
    parser.add_argument("--limit", type=int, help="1–50 search matches, default 10")
    parser.add_argument("--offset", type=int, help="skip search matches, default 0")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.program is not None:
        if not re.fullmatch(SLUG, args.program) or len(args.program) > 250:
            raise InvalidInput("Use only a program slug from --keywords")
        if args.limit is not None or args.offset is not None:
            raise InvalidInput("Pagination applies only to --keywords")
    else:
        if not re.fullmatch("[a-zA-Z0-9 -]{1,120}", args.keywords) or not words(args.keywords):
            raise InvalidInput("Use letters, digits, spaces or hyphens with --keywords")
        args.limit = args.limit if args.limit is not None else 10
        args.offset = args.offset if args.offset is not None else 0
        if not 1 <= args.limit <= 50 or not 0 <= args.offset < 50000:
            raise InvalidInput("Require limit 1–50 and offset 0–49999")
    return args


def words(value):
    return set(re.findall("[a-z0-9]+", value.lower()))


def page(rows, url, latest, warning, offset=0, limit=1):
    selected = rows[offset:offset + limit]
    end = offset + len(selected)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
    meta.update(total=len(rows), returned=len(selected), offset=offset, partial=len(selected) < len(rows),
                next_offset=end if end < len(rows) else None, paging_finished=end == len(rows), warning=warning)
    return result_envelope(selected, meta)


def search(text, args, now):
    root = ET.fromstring(text)
    ns = root.tag.removesuffix("urlset")
    if not ns.endswith("/schemas/sitemap/0.9}") or root.tag != ns + "urlset":
        raise ValueError("unexpected sitemap format")
    programs = {}
    for entry in root:
        loc = entry.findtext(ns + "loc")
        if entry.tag != ns + "url" or not loc:
            raise ValueError("missing sitemap URL")
        if not loc.startswith(BASE):
            continue
        slug = loc[len(BASE):]
        if "/" in slug:
            continue
        modified = datetime.fromisoformat(entry.findtext(ns + "lastmod").replace("Z", "+00:00"))
        if (not re.fullmatch(SLUG, slug) or slug in programs or not modified.tzinfo
                or modified > now + timedelta(days=1)):
            raise ValueError("unexpected program URL, duplicate or invalid date")
        programs[slug] = modified
    if len(programs) < MIN_PROGRAMS:
        raise ValueError("program sitemap appears incomplete")
    latest = max(programs.values())
    if now - latest > timedelta(days=45):
        raise ValueError("program sitemap appears stale")
    query = words(args.keywords)
    rows = [dict(program=slug, url=BASE + slug, last_modified=programs[slug].isoformat())
            for slug in sorted(programs) if query <= words(slug)]
    if not rows:
        raise InvalidInput("No matching URL words in the sitemap. Program availability unknown.")
    if args.offset >= len(rows):
        raise InvalidInput(f"Offset outside {len(rows)} matching URLs")
    return page(rows, SITEMAP, latest.isoformat(),
                "URL matches only, including closed programs. Application status unknown.",
                args.offset, args.limit)


def plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1 or not matches[0].strip():
        raise ValueError("missing or repeated grant summary field")
    return matches[0]


def detail(text, url, now):
    if "</html>" not in text or single(r'<link rel="canonical" href="([^"]+)"', text) != url:
        raise ValueError("incomplete or redirected page")

    def field(name):
        return html.unescape(single(r'<meta name="dcterms\.' + name + r'" content="([^"]+)"', text))

    if field("type") not in ("grant", "grant page"):
        raise ValueError("no supported grant summary on this page")
    title = field("title").removesuffix(" | business.gov.au")
    date = datetime.strptime(field("date"), "%d %B %Y").date()
    if date > now.date() + timedelta(days=1):
        raise ValueError("future page date")
    main = single(r"<main\b[^>]*>(.*?)</main>", text)
    panel = single(r'<div id="status-indicator"[^>]*>(.*?)<h3[^>]*>What do you get\?</h3>', main)
    label = plain(single(r'<span class="[^"]*text-nowrap[^"]*">(.*?)</span>', panel))
    if label not in ("Open", "Closed", "Coming soon"):
        raise ValueError("unrecognised program status")
    # Keep absolute dates, times and application caveats. Ignore duplicated mobile dates and countdowns.
    if 'id="status-days"' in panel and 'date-value-desktop' not in panel:
        raise ValueError("countdown without absolute date")
    panel = re.sub(r'<svg\b.*?</svg>|<span [^>]*id="[^"]*date-mobile-value"[^>]*>.*?</span>', '', panel, flags=re.S)
    panel = re.sub(r'(?:Closes|Opens) in\s*<span id="status-days">.*?</span>', '', panel, flags=re.S)
    notice = plain(panel)
    if not notice.startswith(label) or "status-days" in panel:
        raise ValueError("changed status panel")
    notes = notice[len(label):].strip()
    if re.search(r'date:\s*(?:$|Application detail:)', notes, re.I):
        raise ValueError("empty date field")
    benefits = single(r'<h3[^>]*>What do you get\?</h3>(.*?)<h3[^>]*>Who is this for\?</h3>', main)
    audience = single(r'<h3[^>]*>Who is this for\?</h3>(.*?)</div>', main)
    if not plain(benefits) or not plain(audience) or re.search(r'<(?:div|h[1-6])\b', benefits + audience):
        raise ValueError("changed grant summary layout")
    if "\ufffd" in title + notice + benefits + audience:
        raise ValueError("undecodable grant summary")
    row = dict(title=title, published_status=label, application_notes=notes or None,
               benefits=plain(benefits), audience=plain(audience), availability=None)
    return page([row], url, date.isoformat(),
                "Published summary only. Current availability and eligibility unknown. "
                "Page date may predate changes. Streams can close separately.")


def run(argv):
    url = SITEMAP

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        args = parse(argv)
        if args.program:
            url = BASE + args.program
        text = nzfetch.fetch_text(url, allowed_hosts={"business.gov.au"}, timeout=20, max_bytes=2_000_000)
        now = datetime.now(timezone.utc)
        return detail(text, url, now) if args.program else search(text, args, now)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404 and not exc.asked_to_wait and exc.retry_after is None and url != SITEMAP:
            return fail(2, "Program page not found. Availability unknown.")
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, AttributeError, ET.ParseError) as exc:
        return fail(6, f"Cannot verify program data: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['warning']} · source date {meta['latest_data']}")
        print(f"{meta['returned']} of {meta['total']} · offset {meta['offset']} · "
              f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
        for row in payload["results"]:
            if "program" in row:
                print(f"{row['program']} · {row['last_modified']} · {row['url']}")
            else:
                print(f"{row['title']} · published label {row['published_status']}")
                print(row["application_notes"] or "Application dates unknown")
                print(f"Support · {row['benefits']}\nAudience · {row['audience']}")
        print(f"{LICENCE} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
