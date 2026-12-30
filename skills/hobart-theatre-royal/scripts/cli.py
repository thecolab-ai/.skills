#!/usr/bin/env python3
"""Read one page of Theatre Royal Hobart's advertised programme."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.theatreroyal.com.au"
SOURCE = ROOT + "/what-s-on"
OWNER = "Theatre Royal Hobart"
ZONE = "Australia/Hobart"
LICENCE = "Copyright Theatre Royal Hobart. No open licence stated."
NOTE = "One programme page. Times can change and may include past sessions. Availability unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(value):
    """Normalise only for local comparisons, retaining the published wording."""
    value = re.sub("[\"'\x60\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(value or ""))
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", value).casefold().split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def optional_label(card, name):
    marker = "field--name-field-" + name
    if marker not in card:
        return None
    if card.count(marker) != 1:
        raise ValueError(f"Ambiguous {name} field")
    value = single(marker + r'(?:\s[^"]*)?">(.*?)</div>', card)
    if "<div" in value:
        raise ValueError(f"Incomplete {name} field")
    return text(value) or None


def check_range(summary, sessions):
    suffix = f" ({len(sessions)} performances)"
    if not summary.endswith(suffix):
        raise ValueError("Performance count differs from advertised number")
    # The first date can omit a month and year shared with the last date.
    dates = summary.removesuffix(suffix)
    match = re.fullmatch(r"(\d{1,2}(?: [A-Za-z]{3}(?: \d{4})?)?) - (\d{1,2} [A-Za-z]{3} \d{4})", dates)
    if match:
        start, end = (part.split() for part in match.groups())
        first = datetime.strptime(" ".join(start + end[len(start):]), "%d %b %Y").date()
        last = datetime.strptime(match[2], "%d %b %Y").date()
        if first.isoformat() != min(sessions)[:10] or last.isoformat() != max(sessions)[:10]:
            raise ValueError("Date range and performance times disagree")


def show(card, zone):
    card, end, _ = card.partition("</article>")
    if not end or not re.search(r"<article\b", card) or "\ufffd" in card:
        raise ValueError("Incomplete show card")
    path = single(r'about="(/shows/[a-z0-9-]+)"', card)
    if single(r'href="(/shows/[^"]+)"', card) != path:
        raise ValueError("Conflicting show links")
    title = text(single(r"<h4>(.*?)</h4>", card))
    summary = text(single(r'class="date-range (?:multiple|single)-dates">(.*?)</div>', card))
    if not title:
        raise ValueError("Missing title")
    times = re.findall(r'<time datetime="([^"]+)">(.*?)</time>', card, re.S)
    if not times or len(times) != card.count("<time"):
        raise ValueError("Missing performance times")
    sessions = []
    for value, label in times:
        local = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(zone)
        if local.second or local.strftime("%a, %m/%d/%Y - %H:%M") != text(label):
            raise ValueError("UTC and displayed performance times disagree")
        sessions.append(local.isoformat(timespec="minutes"))
    if len(times) == 1:
        displayed = datetime.strptime(summary, "%a %d %b %Y %I:%M %p")
        if displayed != local.replace(tzinfo=None) or summary[:3].lower() != local.strftime("%a").lower():
            raise ValueError("Wrong single performance label")
    else:
        check_range(summary, sessions)
    return dict(title=title, venue=optional_label(card, "location"), date_label=summary,
                production_company=optional_label(card, "production-company"),
                performances=sessions, url=ROOT + path)


def page_count(page, number, count):
    if not 1 <= count <= 12:
        raise ValueError("Empty or unexpected programme page")
    if 'class="pager-nav' not in page:
        if (number != 1 or "pagination" in page or "pager__item" in page
                or re.search(r"""rel\s*=\s*['"]?(?:next|last)\b""", page, re.I)):
            raise ValueError("Cannot verify paging")
        return 1
    nav = single(r'class="pager-nav[^"]*".*?</nav>', page)
    links = re.findall(r'<a href="\?field_show_categories_target_id=All&amp;field_location_target_id=All&amp;'
                       r'page=(\d+)" title="(Current page|Go to page \d+)">', nav)
    if not links or nav.count('title="Go to page ') + nav.count('title="Current page"') != len(links):
        raise ValueError("Incomplete pagination")
    first = int(links[0][0]) + 1
    end = first + len(links) - 1
    if not first <= number <= end or (first > 1 and "ellipsis" not in nav):
        raise ValueError("Missing current or first page")
    for pos, (index, label) in enumerate(links, first):
        if int(index) != pos - 1 or label != ("Current page" if pos == number else f"Go to page {pos}"):
            raise ValueError("Page sequence or current page changed")
    total = end
    if 'rel="last"' in nav:
        total = 1 + int(single(r'<a (?=[^>]*rel="last")[^>]*href="[^"]*[?&;]page=(\d+)"', nav))
    elif "ellipsis" in nav.rsplit('title=', 1)[-1]:
        raise ValueError("Missing last page")
    if number == total and re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Missing last page")
    if total < end or (total > end and "ellipsis" not in nav) or (number < total and count != 12):
        raise ValueError("Incomplete programme page")
    return total


def parse(page, number, zone):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page:
        raise ValueError("Incomplete programme")
    sections = re.split(r'view-id-what_s_on view-display-id-page_shows(?=["\s])', page)
    if len(sections) == 2:
        section, end, _ = sections[1].partition("</section>")
        programme = section.partition("view-id-")[0]
        _, content, view = programme.partition('<div class="view-content">')
        if not end or not content:
            raise ValueError("Missing programme content")
    elif not re.search(r'view-id-|view-display-id-|view-content|<section\b', page):
        # Older unwrapped listings. Without programme navigation, accept
        # only a standalone list of articles, never related content.
        view = page.partition('class="pager-nav')[0]
        if view == page:
            rest = re.sub(r"<article\b.*?</article>|</?(?:html|body)\b[^>]*>", "", page, flags=re.S)
            if rest.strip():
                raise ValueError("Unrecognised programme layout")
    else:
        raise ValueError("Missing or ambiguous programme view")
    # Isolate each article before validating its links. A broken card must
    # neither absorb the next one nor remove its siblings from the answer.
    prefix, *cards = view.split("views-field-rendered-entity")
    if not cards:
        cards = re.split(r"(?=<article\b)", view)[1:]
    elif "<article" in prefix or any(card.count("<article") > 1 for card in cards):
        raise ValueError("Ambiguous show card boundaries")
    pages = page_count(page, number, len(cards))
    rows, seen, skipped = [], set(), []
    for index, card in enumerate(cards, 1):
        try:
            row = show(card, zone)
            if row["url"] in seen:
                raise ValueError("Repeated show link")
        except (ValueError, OverflowError):
            heading = re.search(r"<h4>(.*?)</h4>", card, re.S)
            link = re.search(r'(?:about|href)="(/shows/[a-z0-9-]+)"', card)
            name = text(heading[1]) if heading else ""
            if not name and link:
                name = link[1]
            skipped.append(f"card {index}" + (f" ({name})" if name else ""))
            continue
        seen.add(row["url"])
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable shows")
    return rows, pages, skipped


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.theatreroyal.com.au"}, timeout=12, max_bytes=1_000_000)
    requested, received = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True)
    query = parse_qs(received.query, keep_blank_values=True)
    # The programme pager spells out both default filters.
    for field in ("field_show_categories_target_id", "field_location_target_id"):
        if query.get(field) == ["All"]:
            del query[field]
    if query.get("page") == ["0"] and "page" not in expected:
        del query["page"]
    if (received.scheme != requested.scheme or received.netloc.lower() != requested.netloc
            or received.path.removesuffix("/") != requested.path
            or query != expected):
        raise ValueError("Redirect changed the requested page or search")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1, help="page number starting at 1")
    parser.add_argument("--match", help="match part of a title, venue or production credit on this page only")
    parser.add_argument("--json", action="store_true")
    url = SOURCE
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Page numbers start at 1")
        term = plain(args.match)
        if args.match is not None and not term:
            raise InputError("Supply text to match")
        if args.page > 1:
            url += f"?page={args.page - 1}"
        zone = ZoneInfo(ZONE)
        page = fetch(url)
        rows, pages, skipped = parse(page, args.page, zone)
        page_show_count = len(rows)
        warning = NOTE
        if skipped:
            warning += f" Unverified listings skipped ({len(skipped)}): " + ", ".join(skipped)
        if term:
            keys = ("title", "venue", "production_company")
            rows = [row for row in rows if any(term in plain(row[key]) for key in keys)]
            if not rows and skipped:
                raise ValueError("Cannot rule out matches. " + warning)
            warning += f" Checked {page_show_count} verified listings on page {args.page} only."
        last = max((t[:10] for row in rows for t in row["performances"]), default=None)
        if last and last < datetime.now(zone).date().isoformat():
            warning += " Returned programme has only past dates."
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=last)
        if term:
            meta["match"] = args.match
        meta.update(page=args.page, total_pages=pages, page_show_count=page_show_count,
                    returned=len(rows), paging_complete=pages == 1,
                    next_page=args.page + 1 if args.page < pages else None, timezone=ZONE,
                    warning=warning, page_updated=None, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified programme: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            count = "1 show" if len(rows) == 1 else f"{len(rows)} shows"
            print(f"{OWNER} | {count} | Page {args.page} of {pages} | {ZONE}\n{warning}")
            for row in rows:
                print(f"{row['title']} | {row['venue'] or 'Venue unknown'} | {row['url']}")
                if row["production_company"]:
                    print(row["production_company"])
                print(", ".join(row["performances"]))
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
