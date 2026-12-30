#!/usr/bin/env python3
"""Read public City of Greater Geelong event listings and schedules."""
import argparse
import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.geelongcity.vic.gov.au"
PATH = "/whats-happening/events"
BASE = "https://" + HOST + PATH
SLUG = "[a-z0-9][a-z0-9-]{0,199}"
NOTE = ("Council listings can change. Years and session times can be absent on cards. "
        "Check the event page. Availability and cancellations unknown.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "event"])
    parser.add_argument("value", type=str.strip)
    parser.add_argument("--page", type=int)
    parser.add_argument("--literal", action="store_true", help="send the original search keyword to the council")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "event":
        if args.page is not None or args.literal or not re.fullmatch(SLUG, args.value):
            raise Invalid("Use the event slug from search without --page or --literal")
        return BASE + "/" + args.value, None, args.value
    if not args.literal:
        args.value = plain(args.value)
    if not 1 <= len(args.value) <= 128 or not args.value.isprintable() or not any(c.isalnum() for c in args.value):
        raise Invalid("Enter a keyword of up to 128 characters")
    page = args.page if args.page is not None else 1
    if not 1 <= page <= 100:
        raise Invalid("Use --page 1 to 100")
    params = {"search_api_fulltext": args.value}
    if page > 1:
        params["page"] = page - 1
    return BASE + "?" + urlencode(params), page, args.value


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def attr(tag, name):
    key, = re.findall(r'\s' + name + r'="([^"]*)"', tag)
    return html.unescape(key)


def pagination(body, term, page, count):
    links = re.findall(r'<a\b[^>]*href="\?[^"]*page=[0-9]+[^"]*"[^>]*>', body)
    if body.count('rel="next"') != sum('rel="next"' in tag for tag in links):
        raise ValueError("Unrecognised pagination")
    if not links:
        if page != 1 or "js-pager__items" in body:
            raise ValueError("Missing calendar pager")
        return None, 1
    titles = {}
    for link in links:
        params = parse_qs(urlsplit(attr(link, "href")).query, keep_blank_values=True)
        index, = params.pop("page")
        if params != {"search_api_fulltext": [term]} or not index.isdigit():
            raise ValueError("Unexpected calendar paging link")
        title = attr(link, "title")
        if title in titles:
            raise ValueError("Duplicate calendar paging link")
        titles[title] = int(index) + 1
    last = max(titles.values())
    following = titles.get("Go to next page")
    if (body.count('rel="next"') != int(following is not None)
            or titles.get("Current page") != page or (page > 1 and titles.get("Go to previous page") != page - 1)
            or (last > page and (following != page + 1 or titles.get("Go to last page") != last or count != 12))
            or (last == page and following is not None)):
        raise ValueError("Incomplete page or inconsistent links")
    return following, last


def event_card(card):
    block, end, _ = card.partition("</div></div></div></span></div></div>")
    if not end:
        raise ValueError("Incomplete event card")
    slug, = re.findall(r'<a href="' + PATH + '/(' + SLUG + ')"', block)
    title, = re.findall(r'<div class="[^"]*text-set3-star-command-blue[^"]*">\s*<span>(.*?)</span>', block, re.S)
    when, = re.findall(r'<div class="text-sm font-normal [^"]*text-set3-black[^"]*">(.*?)</div>', block, re.S)
    locations = re.findall(r'<div class="event-location [^"]*">.*?</svg>([^<]*)</div>', block, re.S)
    if len(locations) != block.count("event-location") or len(locations) > 1:
        raise ValueError("Cannot verify event location")
    where = text(locations[0]) if locations else None
    if not text(title) or not text(when):
        raise ValueError("Incomplete event card")
    return dict(slug=slug, title=text(title), when=text(when), where=where or None, url=BASE + "/" + slug)


class SearchBox(HTMLParser):
    """Only inspect input attributes, never words within the echoed keyword."""

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            value = (value or "").strip().lower()
            if (key == "hidden" or (key == "type" and value == "hidden")
                    or (key == "aria-hidden" and value == "true")
                    or (key == "style" and re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", value))):
                raise ValueError("Missing visible search input")


def search(body, term, page, meta):
    visible = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", body, flags=re.I | re.S)
    box, = re.findall(r'<input [^>]*name="search_api_fulltext"[^>]*>', visible)
    SearchBox().feed(box)
    if attr(box, "value") != term:
        raise ValueError("Search keyword was not applied")
    cards = visible.split('class="views-row event-item">')[1:]
    visible = visible.replace(box, "")
    if "Your search has no results" in visible:
        panel = (r'<div class="container-places">\s*<div id="js-places-filter-toggle" class="places-filter">\s*'
                 r'<div class="places-filter__no-results">\s*<p>Your search has no results</p>\s*</div>\s*</div>\s*</div>')
        # Keywords also occur in link URLs. Check class names separately from visible notices.
        classes = re.findall(r"""\sclass\s*=\s*['"]([^'"]*)['"]""", visible, re.I)
        tokens = " ".join(classes).split()
        if (cards or tokens.count("container-places") != 1 or tokens.count("places-filter__no-results") != 1
                or not re.search(panel, visible)
                or any(c.startswith("pager") or c in {"event-node", "views-row", "js-pager__items"} for c in tokens)
                or re.search(r"""rel\s*=\s*['"]next|[?&]page=""", visible, re.I)
                or re.search(r"unavailable|unable to load|maintenance|service error|something went wrong|"
                             r"temporar(?:y|ily) offline|bad gateway|gateway timeout|internal server error", text(visible), re.I)):
            raise ValueError("Inconsistent empty search")
        if page > 1:
            raise Invalid("No such results page")
        meta.update(page=page, next_page=None, pages=1, total=0, paging_complete=True, partial=False,
                    skipped_count=0, skipped=[])
        meta["note"] += " No events listed for this search. Other dates unknown."
        return []
    if not 1 <= len(cards) <= 12 or visible.count('class="event-node ') > len(cards):
        raise ValueError("Missing or incomplete calendar cards")
    following, last = pagination(visible, term, page, len(cards))
    skipped = []
    seen = {}
    for index, card in enumerate(cards, 1):
        try:
            if card.count('class="event-node ') != 1:
                raise ValueError("Missing or repeated event node")
            row = event_card(card)
        except ValueError:
            link = re.search(r'<a href="' + PATH + '/(' + SLUG + ')"', card)
            label = re.search(r'text-set3-star-command-blue[^"]*">\s*<span>(.*?)</span>', card, re.S)
            name = link[1] if link else text(label[1]) if label else None
            skipped.append(name or f"card {index}")
            continue
        slug = row["slug"]
        if slug in seen:
            if seen[slug] is not None and seen[slug] != row:
                # The cards disagree. Neither is a reliable summary of this event.
                skipped.append(slug)
                seen[slug] = None
            skipped.append(slug)
        else:
            seen[slug] = row
    rows = [row for row in seen.values() if row is not None]
    if not rows:
        raise ValueError("No verifiable calendar cards")
    meta.update(page=page, next_page=following, pages=last, total=len(cards) if last == 1 else None,
                paging_complete=following is None, partial=last > 1 or bool(skipped),
                skipped=skipped, skipped_count=len(skipped))
    if skipped:
        meta["note"] += f" Skipped {len(skipped)} event cards: " + ", ".join(skipped)
    return rows


def event(body, slug, meta):
    heading, = re.findall(r"<h1\b[^>]*>([^<]+)</h1>", body)
    # Restrict output to the named calendar fields. Exclude contacts and booking links.
    parts = re.split(r"<h2\b[^>]*>\s*([^<>]+?)\s*</h2>", body)
    labels = parts[1::2]
    if labels.count("When") != 1 or labels.count("Where") != 1:
        raise ValueError("Missing event schedule sections")
    i = labels.index("Where")
    # The next section bounds the schedule even when the council omits Cost.
    if i + 2 >= len(labels) or labels[i+1] != "When":
        raise ValueError("Changed event layout")
    where = text(parts[2*i+2]).removeprefix("View map ").removesuffix(" Get directions")
    schedule = parts[2*i+4]
    partial = bool(re.search(r"\b(?:load|show) more\b", text(schedule), re.I))
    # Collapsed sessions are already in the list. Only strip the controls.
    when = text(re.sub(r"<button\b[^>]*>.*?</button>", " ", schedule, flags=re.I | re.S))
    if not text(heading) or not where or not re.search(r"\b20[0-9]{2}\b", when):
        raise ValueError("Unknown event date, title or location")
    updated, = re.findall(r"Page last updated:\s*</span>\s*([^<]+)</div>", body)
    meta.update(latest_data=text(updated), total=1, paging_complete=not partial, partial=partial)
    if partial:
        meta["note"] += " Partial schedule. The page offers more dates. Check the full list on the event page."
    row = dict(slug=slug, title=text(heading), where=where, when=when, url=BASE + "/" + slug)
    for label in ("Cost", "Categories", "Facilities"):
        values = []
        if labels.count(label) == 1:
            section = parts[2 * labels.index(label) + 2].split("Page last updated:", 1)[0]
            if label == "Cost":
                listing = re.match(r"\s*<ul\b[^>]*>(.*?)</ul>", section, re.S)
                if listing:
                    values = re.findall(r"<li\b[^>]*>(.*?)</li>", listing[1], re.S)
            else:
                values = re.findall(r'<div class="field field--name-name [^"]*field__item">([^<]+)</div>', section)
        row[label.lower()] = [text(v) for v in values if text(v)] or None
    return [row]


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    params = parse_qs(actual.query, keep_blank_values=True, errors="strict")
    if expected.path == PATH and params.get("page") == ["0"]:
        del params["page"]  # Drupal numbers the first page zero.
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path
            or params != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested path or query")
    return raw.decode("utf-8")


def read(argv):
    meta = provenance(BASE, "City of Greater Geelong", licence="Council terms, no commercial reuse")
    meta.update(timezone="Australia/Melbourne", note=NOTE, latest_data=None)
    try:
        url, page, value = query(argv)
        meta.update(source_url=url)
        body = fetch(url)
        if not re.search(r"</html>\s*$", body, re.I) or (not page and 'rel="next"' in body):
            raise ValueError("Incomplete page or unexpected pagination")
        rows = search(body, value, page, meta) if page else event(body, value, meta)
        meta.update(returned=len(rows))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Calendar request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        return error_envelope(6, f"Could not verify the Geelong calendar: {exc}", meta)


def main(argv):
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Greater Geelong | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"Australia/Melbourne | update {m['latest_data'] or 'unknown'} | {m['note']}")
        if "page" in m:
            print(f"Page {m['page']}/{m['pages']} | {m['returned']} of {m['total'] if m['total'] is not None else 'unknown'} | "
                  f"next {m['next_page'] or 'none'}")
        for r in data["results"]:
            print(f"{r['title']} | {r['when']} | {r['where'] or 'Venue unknown'} | {r['url']}")
            for key in ("cost", "categories", "facilities"):
                if r.get(key):
                    print(key.title(), " | ".join(r[key]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
