#!/usr/bin/env python3
"""Read Adelaide Metro's disruption index or the text of one notice."""
import argparse
from collections import Counter
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
HOST = "www.adelaidemetro.com.au"
INDEX = "https://www.adelaidemetro.com.au/routes-and-schedules/disruptions"
BASE = "https://www.adelaidemetro.com.au/service-disruptions/"
SLUG = r"[A-Za-z0-9][A-Za-z0-9_-]{0,255}"
ZONE = "Australia/Adelaide"
LICENCE = "CC BY 3.0 Australia with exceptions"
WARNING = ("Index labels and service dates only. Index refresh time unknown. "
           "Check notice text for hours, exceptions and changes. Current impact unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, text):
    value, = re.findall(pattern, text, re.S)
    return value


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def routes(block):
    codes = one(r'data-service-routes-affected="([^"]*)"', block).split(",")
    if len(codes) != len(set(codes)) or not all(re.fullmatch(r"[A-Za-z0-9]+", code) for code in codes):
        raise ValueError("Invalid affected routes")
    return codes


def stamp(raw, fmt):
    parsed = datetime.strptime(raw, fmt)
    if "%A" in fmt and parsed.strftime("%A") != raw.split()[0]:
        raise ValueError("Inconsistent weekday")
    return parsed


CARD = re.compile(r"<li\s[^>]*>.*?</li>", re.S)
WITHDRAWN = re.compile(
    r"<(?:s|strike|del|template)\b|<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['\"]?true\b|"
    r"display\s*:\s*none|visibility\s*:\s*hidden|line-through)", re.I)


def listing(block, group, today):
    if "\ufffd" in html.unescape(block) or WITHDRAWN.search(block):
        raise ValueError("Unreadable or withdrawn listing")
    title = clean(one(r"<span>(.*?)</span>", block))
    modes = re.findall(r'aria-label="([^"]+) service"', block)
    if not title or not modes or len(modes) != block.count("</i>"):
        raise ValueError("Missing title or mode")
    raw = one(r"<p>([^<]+)</p>\s*<div class=\"service-update__affecting\">", block)
    first, last = (raw[:-10], None) if raw.endswith(" (ongoing)") else raw.split(" to ")
    start = stamp(first, "%A %d %B %Y").date()
    end = stamp(last, "%A %d %B %Y").date() if last is not None else None
    if end and end < start:
        raise ValueError("Reversed dates")
    url = html.unescape(one(r'data-fb-result="([^"]+)"', block))
    if re.fullmatch(r"http://matrix/service-updates/[0-9]+", url):
        url = None
    elif not url.startswith(BASE) or not re.fullmatch(SLUG, url[len(BASE):]):
        raise ValueError("Unknown notice link format")
    return dict(title=title, listed_as=group, modes=modes, routes=routes(block),
                start_date=str(start), end_date=str(end) if end else None, date_label=raw,
                past_end_date=bool(end and end < today), url=url, slug=url[len(BASE):] if url else None)


def index(page, args, now, meta):
    # Preserve offsets so a commented-out card still has a position in the
    # published counts, but never read its contents as a visible listing.
    raw = page
    page = re.sub(r"<!--.*?-->", lambda m: " " * len(m[0]), raw, flags=re.S)
    if "<!--" in page or "-->" in page:
        raise ValueError("Incomplete comment")
    total = int(one(r">All \((\d+)\)</a>", page))
    rows, skipped = [], []
    counts = {}
    links = Counter(re.findall(r'data-fb-result="([^"]+)"', raw))
    for group in ("Current", "Future"):
        count = int(one(group + r" disruptions \((\d+)\)</button>", page))
        counts[group.lower()] = count
        if not count:
            continue
        section, = re.finditer("<h2>" + group + r" disruptions</h2>\s*<ol[^>]*>(.*?)</ol>", page, re.S)
        start, end = section.span(1)
        cards = list(CARD.finditer(raw, start, end))
        if count != len(cards) or count != len(re.findall(r"<li\b", raw[start:end])):
            raise ValueError("Incomplete disruption section")
        for pos, match in enumerate(cards, 1):
            card = page[match.start():match.end()]
            if not card.startswith("<li"):
                skipped.append(f"{group} listing {pos}")
                continue
            link = one(r'data-fb-result="([^"]+)"', card)
            try:
                if links[link] > 1:
                    raise ValueError("Duplicate listing")
                rows.append(listing(card, group.lower(), now.date()))
            except ValueError:
                public = link if link.startswith(BASE) and re.fullmatch(SLUG, link[len(BASE):]) else ""
                skipped.append(f"{group} listing {pos} {public}".strip())
    if (len(rows) + len(skipped) != total or total != raw.count('data-fb-result=')
            or re.search(r'rel="next"', page)):
        raise ValueError("Incomplete or paginated disruption index")
    result = [r for r in rows if (not args.route or args.route.upper() in [x.upper() for x in r["routes"]])
              and (not args.text or args.text.casefold() in r["title"].casefold())]
    meta.update(total=total, returned=len(result), listed_counts=counts, paging_complete=True,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                warning=WARNING, missing_public_links=sum(not r["url"] for r in result))
    if not rows or (not result and skipped):
        return error_envelope(6, "No verified match on incomplete index. Service conditions unknown", meta)
    if not result:
        return error_envelope(2, "No matching listing. Service conditions unknown", meta)
    return result_envelope(result, meta)


def detail(page, now, meta):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page or "-->" in page:
        raise ValueError("Incomplete comment")
    page = page[page.rindex("<h1>"):]
    title = clean(one(r"<h1>(.*?)</h1>\s*<div class=\"service-update__modes-affected\">", page))
    codes = routes(page)
    body, published, updated = one(
        r'(<div id="component_\d+">.*?)<strong>Published:</strong>\s*([^<]+)<br\s*/?>\s*'
        r'(?:<strong>Last updated:</strong>\s*([^<]+))?</div>', page)
    if WITHDRAWN.search(page[:page.index("<strong>Published:")]) or "\ufffd" in html.unescape(body + title):
        raise ValueError("Withdrawn or unreadable notice")
    # Some notices include an empty feedback placeholder after the text.
    body = re.sub(r'<form id="form_feedback"[^>]*>\s*<div class="page_useful">\s*(?:&nbsp;)?\s*</div>\s*</form>',
                  "", body)
    if re.search(r"<(?:script|form|style|iframe)\b", body, re.I):
        raise ValueError("Unexpected notice markup")
    if len(re.findall(r"<p\b", body)) != body.count("</p>"):
        raise ValueError("Incomplete notice text")
    blocks = re.split(r"</(?:p|li|tr|h[1-6])>|<br\s*/?>", body)
    lines = [clean(block) for block in blocks if clean(block)]
    if not title or not lines:
        raise ValueError("Missing notice")
    fmt = "%A %d %B %Y %I:%M %p"
    first = stamp(clean(published), fmt)
    last = stamp(clean(updated), fmt) if updated else first
    if first > last or last > now.replace(tzinfo=None):
        raise ValueError("Inconsistent publication times")
    data = dict(title=title, routes=codes, notice_lines=lines,
                published_local=first.isoformat(), updated_local=last.isoformat() if updated else None)
    meta.update(total=1, returned=1, paging_complete=True, latest_data=last.isoformat(),
                warning="Notice text only. Check the original for maps, links and layout. Current impact unknown.")
    return result_envelope([data], meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--route", type=str.strip, help="exact affected route code")
    parser.add_argument("--text", type=str.strip, help="title substring")
    parser.add_argument("--notice", help="read a single notice by slug from the index")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.text == "" or args.route == "":
            raise InputError("Provide nonblank filters")
        if args.notice is not None:
            if args.route or args.text or not re.fullmatch(SLUG, args.notice):
                raise InputError("Use a single notice slug from the index without other filters")
            url = BASE + args.notice
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
        if "</html>" not in page:
            raise ValueError("Truncated or unreadable page")
        now = datetime.now(ZoneInfo(ZONE))
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(timezone=ZONE)
        if args.notice:
            return detail(page, now, meta)
        return index(page, args, now, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Adelaide time zone data"
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked) or getattr(exc, "status", None) == 405
        message = f"network error: {exc}"
        if blocked and not isinstance(exc, nzfetch.RateLimited):
            message += ". Adelaide Metro can refuse cloud connections. Try a home connection."
        return error_envelope(4 if blocked else 5, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        code, message = 6, f"Cannot verify Adelaide Metro notices: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *meta.get("skipped", []), file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {meta['source_url']}")
        print(f"{meta['returned']} of {meta['total']} | {ZONE} | {meta['warning']}")
        if meta.get("partial"):
            print("Partial index. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["title"], ", ".join(row["routes"]), sep=" | ")
            if "notice_lines" in row:
                print(f"Published {row['published_local']} | updated {row['updated_local'] or 'not listed'}")
                print(*row["notice_lines"], sep="\n")
            else:
                print(row["listed_as"], row["date_label"], ", ".join(row["modes"]), sep=" | ")
                if row["past_end_date"]:
                    print("Past listed end date")
                print(row["url"] or "Public link unavailable")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
