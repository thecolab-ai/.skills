#!/usr/bin/env python3
"""Find works and read catalogue fields at Auckland Art Gallery Toi o Tāmaki."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://www.aucklandartgallery.com/explore/art-and-artists"
OWNER = "Auckland Art Gallery Toi o Tāmaki, Tātaki Auckland Unlimited"
LICENCE = "Copyright Tātaki Auckland Unlimited. No commercial exploitation. Check individual rights."
RECORD_PATTERN = r"[1-9]\d*/[a-z0-9-]+"
FIELDS = {"Artist": "artist", "Title": "title", "Production date": "production_date",
          "Medium": "medium", "Dimensions": "dimensions", "Credit line": "credit_line",
          "Accession No": "accession_no", "Copyright": "copyright_label",
          "Department": "department", "Display status": "display_status"}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


def clean(text):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())
    if not text or "\ufffd" in text:
        raise ValueError("Unreadable catalogue text")
    return text


def search(markup, query, page):
    markup = visible_html(markup)
    total_text, = re.findall(r">Showing ([0-9,]+) results?</h5>", markup)
    total = int(total_text.replace(",", ""))
    keywords = re.findall(r'<input\b[^>]*role="searchbox"[^>]*placeholder="Search art and artists"[^>]*value="([^"]*)"', markup)
    if [html.unescape(value) for value in keywords] != [query]:
        raise ValueError("Keyword not confirmed")
    cards = markup.split('<div class="group relative block">')[1:]
    if total == 0 and not cards:
        if (total_text != "0" or ">Showing 0 results</h5>" not in markup
                or 'role="status" aria-live="polite"' not in markup):
            raise ValueError("Unverified empty catalogue")
        visible = re.sub(r"<[^>]*>", " ", markup)
        if (re.search(r"maintenance|unavailable|unable to load|outage|internal server error|bad gateway", visible, re.I)
                or re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=\d+""", markup, re.I)
                or any(x in markup for x in ("/art-and-artists/artwork/", ">Artwork</div>",
                                              'aria-label="Page ', 'aria-label="Next page"'))):
            raise ValueError("Inconsistent empty catalogue")
        if page > 1:
            raise Invalid("Page beyond last search result")
        return [], dict(total=0, page=1, pages=1, next_page=None, paging_complete=True)
    pages = (total + 11) // 12
    current = re.findall(r'aria-label="Page (\d+)" aria-current="page"', markup)
    forward = markup.count('aria-label="Next page"')
    if (page > pages and not cards and not current and not forward
            and f'aria-label="Page {pages}"' in markup and "/art-and-artists/artwork/" not in markup):
        raise Invalid("Page beyond last search result")
    if forward != int(page < pages):
        raise ValueError("Inconsistent next page control")
    if (page > pages or (current != [str(page)] and (current or pages > 1))
            or len(cards) != min(12, total - 12 * (page - 1))):
        raise ValueError("Incomplete or unexpected result page")
    rows, skipped, numbers = [], [], []
    for position, card in enumerate(cards, 1):
        try:
            rows.append(artwork_card(card))
            numbers.append(rows[-1]["key"].split("/")[0])
        except ValueError:
            key = re.search(r'href="/explore/art-and-artists/artwork/(' + RECORD_PATTERN + r')"', card)
            if key:
                numbers.append(key[1].split("/")[0])
            skipped.append(f"card {position} {key[1]}" if key else f"card {position}")
    if not rows:
        raise ValueError("No verifiable artwork cards")
    if len(set(numbers)) != len(numbers):
        raise ValueError("Duplicate artwork")
    info = dict(total=total, page=page, pages=pages, next_page=page + 1 if page < pages else None,
                paging_complete=pages == 1 and not skipped)
    if skipped:
        info.update(skipped_count=len(skipped), skipped=skipped)
    return rows, info


def artist_urls(markup):
    keys = re.findall(r'href="/explore/art-and-artists/artist/(' + RECORD_PATTERN + r')"', markup)
    return [URL + "/artist/" + key for key in dict.fromkeys(keys)]


def artwork_card(card):
    body, marker, _tail = card.partition(">Artwork</div>")
    if not marker:
        raise ValueError("Unknown record type")
    link, = re.finditer(r'href="/explore/art-and-artists/artwork/(' + RECORD_PATTERN + r')"[^>]*>(.*?)</a>', body, re.S)
    key = link[1]
    dates = re.findall(r"<p[^>]*>(.*?)</p>", body[link.end():], re.S)
    date, = dates
    return dict(key=key, title=clean(link[2]), artist=clean(body[:link.start()].rsplit("<", 1)[0]),
                production_date=clean(date), url=URL + "/artwork/" + key,
                artist_urls=artist_urls(body[:link.start()]))


def detail(markup, key, url):
    canonical, = re.findall(r'<meta property="og:url" content="([^"]+)"', markup)
    if canonical.removesuffix("/") != url:
        raise ValueError("Record URL does not match")
    section, = re.findall(r">Artwork information</p>.*?<dl[^>]*>(.*?)</dl>", markup, re.S)
    values = {}
    profiles = []
    for label, value in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", section, re.S):
        label = clean(label)
        if label in values:
            raise ValueError("Duplicate artwork field")
        values[label] = clean(value)
        if label == "Artist":
            profiles = artist_urls(value)
    if len(values) != section.count("<dt") or not {"Title", "Accession No", "Display status", "Copyright"} <= values.keys():
        raise ValueError("Incomplete artwork fields")
    row = {name: values.get(label) for label, name in FIELDS.items()}
    row.update(key=key, url=url, artist_urls=profiles)
    return [row], dict(total=1, paging_complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    find = sub.add_parser("search", allow_abbrev=False)
    find.add_argument("keywords")
    find.add_argument("--page", type=int, default=1)
    show = sub.add_parser("show", allow_abbrev=False)
    show.add_argument("key", help="Number and slug from search")
    for cmd in (find, show):
        cmd.add_argument("--json", action="store_true")
    url, retry = URL, None
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            query = args.keywords.strip()
            if not 1 <= len(query) <= 120 or args.page < 1:
                raise Invalid("Use 1–120 characters and a positive page")
            url += "?" + urlencode(dict(keywords=query, page=args.page, limit=12, sort_by="relevance"))
        else:
            if not re.fullmatch(RECORD_PATTERN, args.key):
                raise Invalid("Use the number/slug key from search")
            url += "/artwork/" + args.key
        markup = fetch_text(url, allowed_hosts={"www.aucklandartgallery.com"}, timeout=15, max_bytes=4000000)
        markup = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", markup, flags=re.S | re.I)
        if "</html>" not in markup:
            raise ValueError("Truncated catalogue")
        if args.action == "search":
            rows, info = search(markup, query, args.page)
        else:
            rows, info = detail(markup, args.key, url)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, returned=len(rows), warning="Catalogue update date unknown. Dates describe production. "
                    "Display and copyright labels cannot confirm current access or permission to reuse.")
        if info.get("skipped"):
            meta["warning"] += f" Skipped {info['skipped_count']} unreadable records ({', '.join(info['skipped'])})."
        if not rows:
            meta["warning"] += " No works listed. Collection coverage unknown."
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify gallery catalogue: {exc}"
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
        print(LICENCE, meta["warning"])
        if "page" in meta:
            print("Page {page} of {pages} | {returned} of {total}".format(**meta))
        for row in data["results"]:
            print(row["key"], row["url"])
            for profile in row["artist_urls"]:
                print("Artist profile", profile, sep=" — ")
            for label, name in FIELDS.items():
                if name in row:
                    print(label, row[name] or "unknown", sep=" — ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
