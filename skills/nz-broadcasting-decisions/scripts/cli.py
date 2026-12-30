#!/usr/bin/env python3
"""Read one BSA decision archive page or a listed decision's metadata."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

SITE = "https://www.bsa.govt.nz"
PATH = "/decisions/all-decisions/"
ARCHIVE = SITE + PATH
OWNER = "Broadcasting Standards Authority"
LICENCE = "CC BY 3.0 NZ unless otherwise indicated"
SLUG = r"[a-z0-9][a-z0-9_-]{0,255}"
NOTE = ("BSA summaries are separate from the decisions. Listed standards do not establish breaches. "
        "Check the linked ruling for findings and orders. Archive refresh date unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def single(pattern, block):
    matches = re.findall(pattern, block, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated decision field")
    return matches[0]


def plain(block):
    block = re.sub(r"</(?:p|li|div)>|<br\s*/?>", " ", block, flags=re.I)
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", "", block)).split())
    if not value:
        raise ValueError("Blank decision field")
    return value


def dated(block):
    stamp, clock, label = single(r'<time [^>]*datetime="([0-9-]+) ([0-9]{2}:[0-9]{2}:[0-9]{2})"[^>]*>([^<]+)</time>', block)
    datetime.strptime(clock, "%H:%M:%S")
    day = datetime.strptime(label, "%d %B %Y").date()
    if stamp != day.isoformat() or day > nztime.now().date():
        raise ValueError("Future or inconsistent decision date")
    return stamp


def listing(page, number):
    # Beyond the archive the BSA still includes first/last links and a
    # previous offset but omits both the current-page marker and articles.
    if number > 1 and '<article' not in page and 'aria-current="page"' not in page:
        bounds = re.findall(rf'<a href="{PATH}\?start=(\d+)" class="p--large pagination__link">(\d+)</a>', page)
        previous = single(r'<a class="pagination__prev [^"]*" href="([^"]*)"', page)
        following = single(r'<a class="pagination__next [^"]*" href="([^"]*)"', page)
        if (len(bounds) == 2 and bounds[0] == ("0", "1") and 1 < int(bounds[1][1]) < number
                and int(bounds[1][0]) == (int(bounds[1][1]) - 1) * 10
                and previous == f"{PATH}?start={(number - 2) * 10}" and not following):
            raise Invalid(f"Page outside the archive. Last page is {bounds[1][1]}")

    current = int(single(r'aria-current="page">(\d+)</span>', page))
    if current != number:
        raise ValueError("Unexpected archive page")
    numbered = re.findall(rf'<a href="{PATH}\?start=(\d+)" class="p--large pagination__link">(\d+)</a>', page)
    links = [int(n) for _, n in numbered]
    if (not links or len(links) != len(re.findall(r'class="p--large pagination__link">\d+</a>', page))
            or any(int(offset) != (int(n) - 1) * 10 for offset, n in numbered)):
        raise ValueError("Missing archive navigation")
    last = max(current, *links)
    for direction, target in (("next", current + 1), ("prev", current - 1)):
        actual = single(rf'<a class="pagination__{direction} [^"]*" href="([^"]*)"', page)
        expected = f"{PATH}?start={(target - 1) * 10}" if 1 <= target <= last else ""
        if actual != expected:
            raise ValueError("Inconsistent archive pagination")
    cards = re.findall(r'<article class="post-summary">(.*?)</article>', page, re.S)
    if (len(cards) != page.count("<article") or not 1 <= len(cards) <= 10
            or (current < last and len(cards) != 10)):
        raise ValueError("Incomplete decision listing")
    parsed, rows, skipped = [], [], []
    for pos, card in enumerate(cards, 1):
        slug = None
        try:
            slug, title = single(rf"""<a href="{PATH}({SLUG})/" class='title'[^>]*>(.*?)</a>""", card)
            summary = single(r'<div class="wysiwyg-content">(.*)</div>\s*$', card)
            parsed.append((pos, dict(title=plain(title), decision_date=dated(card), summary=plain(summary),
                                     slug=slug, url=ARCHIVE + slug + "/")))
        except ValueError as exc:
            skipped.append(dict(position=pos, slug=slug, reason=str(exc)))
    slugs = [r["slug"] for _, r in parsed]
    for pos, row in parsed:
        if slugs.count(row["slug"]) > 1:
            skipped.append(dict(position=pos, slug=row["slug"], reason="Repeated decision link"))
        else:
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable decisions on page")
    return rows, dict(page=number, pages=last, total=None, partial=True,
                      skipped=skipped, skipped_count=len(skipped),
                      next_page=current + 1 if current < last else None, paging_complete=current == last)


def details(page, url):
    title, block = single(r'<h2>([^<]+)</h2>\s*<div class="row decision-details">(.*?)</div>\s*</div>', page)
    number = plain(single(r'<h5>Number</h5>\s*<h6>([^<]+)</h6>', block))
    row = dict(title=plain(title), decision_date=dated(block), number=number, url=url)
    for label, key in (("Programme", "programmes"), ("Broadcaster", "broadcasters"),
                       ("Channel/Station", "channels"), ("Standards", "standards"),
                       ("Standards Breached", "standards_breached")):
        parts = re.findall(rf'<h5>{label}</h5>(.*?)(?=<h5>|$)', block, re.S)
        if not parts and key in ("programmes", "channels", "standards", "standards_breached"):
            row[key] = None
            continue
        values = [plain(a) for p in parts for a in re.findall(r"<a\b[^>]*>(.*?)</a>", p, re.S)]
        if not values or len(values) != sum(p.count("</a>") for p in parts):
            raise ValueError("Unrecognised " + label)
        row[key] = values
    return [row], dict(total=1, partial=False, paging_complete=True)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.bsa.govt.nz"}, timeout=15, max_bytes=2_000_000)
    requested, received = urlsplit(url), urlsplit(final)
    params = parse_qsl(received.query, keep_blank_values=True)
    # The archive links to its first page using ?start=0.
    if url == ARCHIVE and params == [("start", "0")]:
        params = []
    if (received.scheme != requested.scheme or received.netloc != requested.netloc
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or params != parse_qsl(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested BSA page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    listing_cmd = sub.add_parser("list")
    listing_cmd.add_argument("--page", type=int, default=1)
    show = sub.add_parser("show")
    show.add_argument("slug", help="Exact slug from list")
    for cmd in (listing_cmd, show):
        cmd.add_argument("--json", action="store_true")
    url = ARCHIVE
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.action == "list":
            if args.page < 1:
                raise Invalid("Page must be positive")
            if args.page > 1:
                url += f"?start={(args.page - 1) * 10}"
        else:
            if not re.fullmatch(SLUG, args.slug):
                raise Invalid("Use the decision slug from list")
            url += args.slug + "/"
        page = fetch_text(url)
        canonical = single(r'<link rel="canonical" href="([^"]+)">', page)
        if ("</html>" not in page or "\ufffd" in page
                or canonical.removesuffix("/") != url.split("?")[0].removesuffix("/")):
            raise ValueError("Incomplete or unexpected BSA page")
        rows, info = listing(page, args.page) if args.action == "list" else details(page, url)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=max(r["decision_date"] for r in rows))
        return result_envelope(rows, dict(meta, **info, returned=len(rows), warning=NOTE))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        if args.action == "show" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Decision page not found. Check the slug from list.", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Could not verify BSA records: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(NOTE)
        if "page" in meta:
            print("Page {page} of {pages}, {returned} records, total unknown".format(**meta))
            for skip in meta["skipped"]:
                print("Skipped card", skip["position"], skip["slug"] or "unknown", skip["reason"])
        for row in data["results"]:
            print(row["decision_date"], row["title"], row["url"], sep=" | ")
            if "summary" in row:
                print(row["slug"], row["summary"], sep="\n")
            else:
                print("Number", row["number"])
                for key in ("broadcasters", "channels", "programmes", "standards", "standards_breached"):
                    print(key.replace("_", " ").capitalize(), " | ".join(row[key] or ["unknown"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
