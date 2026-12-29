#!/usr/bin/env python3
"""Read one page of the ATSB investigations register."""
import unicodedata
import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://www.atsb.gov.au"
URL = ROOT + "/investigations"
OWNER = "Australian Transport Safety Bureau"
LICENCE = "CC BY 4.0 unless excluded. " + ROOT + "/copyright"
NOTICE = ("One register page only. Refresh time unknown. Cached pages can differ or overlap. "
          "The card date can differ from dates in the title. No incident time or report status inferred.")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    text = " ".join(html.unescape(value).split())
    if not text or not text.isprintable() or "\ufffd" in text:
        raise ValueError("Invalid register text")
    return text


def card(block):
    (stamp, label), = re.findall(r'<time class="ct-timestamp__start" datetime="([^"]+)">([^<]+)</time>', block)
    day = date.fromisoformat(stamp.split("T")[0])
    if clean(label) != f"{day.day} {MONTHS[day.month - 1]} {day.year}":
        raise ValueError("Conflicting card dates")
    (path, number), = re.findall(
        r'<a\s+class="ct-promo-card__title-link"\s+href="(/investigations/[A-Za-z0-9._-]+)"\s*>([^<]+)</a>', block)
    summary, = re.findall(r'<div class="[^"]*ct-promo-card__summary"[^>]*>([^<]*)</div>', block)
    if path.rsplit("/", 1)[1] in (".", ".."):
        raise ValueError("Invalid investigation link")
    return dict(number=clean(number), listed_date=day.isoformat(), title=clean(summary), url=ROOT + path)


def parse(page, requested):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ('</html>' not in page or '<option value="occurrence_date_desc" selected="selected"' not in page
            or 'aria-label="Remove filter:' in page):
        raise ValueError("Incomplete or unexpected register")
    # ATSB also displays this message beyond the last page, with a clamped pager.
    empty = '<p class="ct-text-large">No results found, try searching again using different filters</p>'
    if empty in page:
        if (requested != 1 or page.count(empty) != 1 or "<title>Investigations | ATSB</title>" not in page
                or not re.search(r"<h1\b[^>]*>Investigations</h1>", page)
                or re.search(r"outage|unable to load|internal server error|bad gateway", page, re.I)
                or re.search(r"""promo-card|ct-pagination|[?&]page=\d|rel\s*=\s*['"]?next|maintenance|unavailable""", page, re.I)):
            raise ValueError("Inconsistent empty register or page outside register")
        return [], 1, []
    if page.count('class="ct-pagination ') != 1:
        raise ValueError("Missing or repeated register pagination")
    (index, label), = re.findall(
        r'href="\?page=(\d+)"\s+title="Current page"[^>]*>\s*<span[^>]*>(\d+)</span>', page)
    if int(index) != requested - 1 or int(label) != requested:
        raise ValueError("Register did not return the requested page")
    last_links = re.findall(r'href="\?page=(\d+)"\s+title="Go to last page"', page)
    next_links = re.findall(r'href="\?page=(\d+)"\s+title="Go to next page - page (\d+)"', page)
    disabled = bool(re.search(r'disabled\s+title="Go to next page"', page))
    if disabled and not last_links and not next_links:
        last = requested
    elif (not disabled and len(last_links) == 1 and int(last_links[0]) >= requested
          and next_links == [(str(requested), str(requested + 1))]):
        last = int(last_links[0]) + 1
    else:
        raise ValueError("Inconsistent pagination")
    parts = page.split('data-component-id="civictheme:promo-card">')[1:]
    if (page.count('class="ct-promo-card__title-link"') > len(parts) or not 1 <= len(parts) <= 12
            or (last > requested and len(parts) != 12)):
        raise ValueError("Empty or incomplete register page")
    rows, skipped, links = [], [], []
    for position, part in enumerate(parts, 1):
        try:
            rows.append(card(part))
            links.append(rows[-1]["url"])
        except ValueError:
            number = re.search(r'ct-promo-card__title-link"[^>]*>([^<]+)</a>', part)
            slug = re.search(r'href="/investigations/([A-Za-z0-9._-]+)"', part)
            if slug:
                links.append(URL + "/" + slug[1])
            name = number or slug
            label = " ".join(html.unescape(name[1]).split()) if name else ""
            skipped.append(f"card {position} {label}".strip())
    if not rows:
        raise ValueError("No verifiable investigation cards")
    if len(set(links)) != len(links):
        raise ValueError("Duplicate investigation link")
    return rows, last, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1, help="register page starting at 1")
    parser.add_argument("--keyword", help="text in the title or number on this page")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.keyword)
        if args.page < 1 or (args.keyword is not None and not term):
            raise InputError("Use a positive page number and a non-empty keyword")
        url += f"?page={args.page - 1}"
        page = fetch_text(url, timeout=15, max_bytes=1_200_000, allowed_hosts={"www.atsb.gov.au"})
        rows, last, skipped = parse(page, args.page)
        matches = [r for r in rows if term in plain(r["number"]) or term in plain(r["title"])]
        if skipped and not matches:
            raise ValueError(f"Cannot rule out matches in {len(skipped)} skipped cards ({', '.join(skipped)})")
        if rows and not matches:
            raise InputError(f"No match on page {args.page} of {last}. Other pages were not searched.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=max((r["listed_date"] for r in matches), default=None))
        meta.update(total=len(matches), returned=len(matches), page=args.page, page_count=last,
                    page_rows=len(rows) + len(skipped), next_page=args.page + 1 if args.page < last else None,
                    paging_complete=last == 1, register_total=None, warning=NOTICE if rows else "None listed. Investigation status unknown.")
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped, paging_complete=False)
            meta["warning"] += f" Skipped {len(skipped)} unreadable records ({', '.join(skipped)})."
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=LICENCE),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATSB register page: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']} | {LICENCE}")
        print(f"Page {meta['page']} of {meta['page_count']} | {meta['total']} matches of {meta['page_rows']} cards")
        print(meta["warning"])
        for row in data["results"]:
            print(row["listed_date"], row["number"], row["title"])
            print(" ", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
