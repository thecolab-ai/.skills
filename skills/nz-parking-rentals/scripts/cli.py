#!/usr/bin/env python3
"""Read weekly and monthly parking advertisements from Carparks.nz."""
import argparse
import html
import unicodedata
from collections import Counter
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Carparks.nz"
BASE = "https://carparks.nz"
URL = BASE + "/?view=list"
AMENITIES = ("Covered", "Uncovered", "CCTV", "Power", "Secured", "Garage", "Gate", "EV charger")
NOTICE = ("Directory advertisements only. Dates, fees beyond advertised rent, current vacancy and "
          "start dates unknown. Published counts can include future spaces. Amenities apply to listings, "
          "not necessarily every bay. Repeated addresses can have separate ads.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def address(value):
    aliases = {"st": "street", "rd": "road", "mt": "mount", "tce": "terrace", "ave": "avenue",
               "cres": "crescent", "ln": "lane"}
    return " ".join(aliases.get(word, word) for word in re.sub(r"[,.]", " ", plain(value)).split())


def amenity(value):
    return next((tag for tag in AMENITIES if plain(tag) == plain(value)), value)


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def single(pattern, source):
    item, = re.findall(pattern, source, re.S)
    return item


def listing(ident, body):
    require("</a>" in body, "Missing listing link")
    body = body.split("</a>", 1)[0] + "</a>"
    title = text(single(r"<h2[^>]*>(.*?)</h2>", body))
    require(title and "\ufffd" not in title and body.count("<h2") == 1, "Missing or ambiguous ad title")
    body = body.split("</h2>", 1)[1]
    description = text(single(r"<p[^>]*>(.*?)</p>", body))
    private = description == "Private listing advertised by the owner"
    spaces = available = None
    if not private:
        match = re.fullmatch(r"([0-9]+) spaces?, ([0-9]+) available", description)
        require(match, "Unknown advertised space count")
        spaces, available = map(int, match.groups())
        require(0 <= available <= spaces and spaces > 0, "Inconsistent space counts")
    tail = body.split("</p>", 1)[1]
    href, action = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', tail, re.S)[0]
    require(href == "/car-park/" + ident and text(action) == ("Enquire" if private else "View Details"),
            "Listing link or type mismatch")
    price_area = text(tail.split("<a ", 1)[0])
    match = re.fullmatch(r"(.*?)\$([0-9]+\.[0-9]{2}) /(weekly|monthly)", price_area)
    require(match, "Missing price, changed units or extra terms")
    labels, rent, period = match.groups()
    return advert(title, href, private, rent, period, spaces, available, labels)


def advert(title, href, private, rent, period, spaces, available, labels):
    more = re.search(r"\+([1-9][0-9]*) more\s*$", labels)
    if more:
        labels = labels[:more.start()]
    amenities = []
    while labels.strip():
        tag = re.match(r"^\s*[^\w\s]+\s+(" + "|".join(AMENITIES) + r")(?=\s|$)", labels)
        require(tag and tag[1] not in amenities, "Unknown or repeated amenity")
        amenities.append(tag[1])
        labels = labels[tag.end():]
    return dict(title=title, listing_url=BASE + href, owner_ad=private, rent_nzd=rent, period=period,
                advertised_spaces=spaces, advertised_available=available, listed_amenities=amenities,
                extra_amenities=int(more[1]) if more else 0)


def park_card(ident, body):
    href, heading = single(r'<h2[^>]*>\s*<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>\s*</h2>', body)
    title = text(heading)
    require(title and "\ufffd" not in title and href == "/car-park/" + ident, "Missing title or mismatched park link")
    lines = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
    if len(lines) > 1 and re.fullmatch(r"or from \$[0-9]+(?:\.[0-9]{2})? an hour", lines[1]):
        del lines[1]
    require(len(lines) in (2, 3), "Unexpected park details")
    price = re.fullmatch(r"\$([0-9]+(?:\.[0-9]{2})?) a (week|month)", lines[0])
    require(price, "Unknown park price or period")
    private = lines[1] == "Private listing"
    count = re.fullmatch(r"([0-9]+) available", lines[1])
    require(private or count, "Unknown availability label")
    return advert(title, href, private, price[1], price[2] + "ly", None,
                  int(count[1]) if count else None, lines[2] if len(lines) == 3 else "")


def same_request(url, final):
    # Query order, equivalent escaping and a closing slash can change on redirect.
    def parts(value):
        u = urlsplit(value)
        return (u.scheme, u.netloc.lower(), u.path.removesuffix("/"),
                sorted(parse_qsl(u.query, keep_blank_values=True, errors="strict")))

    return parts(url) == parts(final)


def parse(page):
    require("</html>" in page.lower(), "Truncated directory")
    empty_page.no_failure(page)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I), "Unexpected listing pagination")
    footer_counts = re.findall(r"(\d+) car parks listed across \d+ centres?", page)
    require(len(footer_counts) <= 1, "Ambiguous footer park count")
    footer = int(footer_counts[0]) if footer_counts else None
    if 'class="finder-list"' in page:
        count = int(single(r"<strong>(\d+) car parks?</strong>", page))
        grid = single(r'<div class="finder-list">(.*?)<h2[^>]*>Car parks by suburb</h2>', page)
        cards = []
        for attrs, body in re.findall(r"<article\b([^>]*)>(.*?)</article>", grid, re.S):
            keys = re.findall(r'\bdata-park="([^"]*)"', attrs)
            cards.append((keys[0] if len(keys) == 1 else "", body))
        require(len(cards) == grid.count("<article"), "Incomplete park list")
        require(grid.count(' href="/car-park/') == sum(body.count(' href="/car-park/') for _, body in cards),
                "Park link outside a card")
        parse_card = park_card
    else:
        require(footer is not None, "Missing footer count for the older list view")
        count = int(single(r">(\d+) found</p>", page))
        grid = single(r'<div id="spaceGrid"[^>]*>(.*?)<h2[^>]*>Car parks by suburb</h2>', page)
        cards = [fragment.split('"', 1) for fragment in grid.split('data-href="/car-park/')[1:]]
        require(grid.count("<h2") <= count, "Extra listing headings")
        parse_card = listing
    require(len(cards) == count, "Incomplete list view or changed count")
    if not count:
        require(footer == 0 and re.fullmatch(r"\s*</div>\s*(?:<p>Other information</p>\s*)?", grid)
                and not re.search(r"/car-park/|unable to load|unavailable|failed to load|maintenance", page, re.I),
                "Conflicting empty directory")
        return [], footer, []
    ids = Counter(key for key, _ in cards)
    rows, skipped = [], []
    for pos, (key, body) in enumerate(cards, 1):
        if not re.fullmatch("[1-9][0-9]*", key):
            skipped.append(f"card {pos}")
            continue
        try:
            require(ids[key] == 1 and body.count(' href="/car-park/') == 1, "Ambiguous ad ID or link")
            require(not re.search(r"<(?:del|s|strike)\b|line-through", body, re.I), "Withdrawn listing terms")
            rows.append(parse_card(key, body))
        except (ValueError, IndexError):
            skipped.append(key)
    require(rows, "No readable park listings")
    return rows, footer, skipped


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of advertised location")
    parser.add_argument("--period", type=plain, choices=("weekly", "monthly"))
    parser.add_argument("--amenity", type=amenity, choices=AMENITIES, action="append", default=[],
                        help="repeat to require all")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.query)
        location = address(term)
        if args.query is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply location text")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"carparks.nz"}, timeout=12, max_bytes=1_000_000)
        require(same_request(URL, final), "Redirect changed the parking list view")
        rows, footer, skipped = parse(body.decode("utf-8"))
        total = len(rows) + len(skipped)
        candidates = [r for r in rows if (term in plain(r["title"]) or location in address(r["title"]))
                      and (not args.period or args.period == r["period"])]
        selected = [r for r in candidates if all(a in r["listed_amenities"] for a in args.amenity)]
        meta = provenance(URL, OWNER)
        meta.update(skipped=skipped, skipped_count=len(skipped))
        if skipped:
            notice = f"Skipped {len(skipped)} unreadable ads by ID: {', '.join(skipped)}. "
        else:
            notice = ""
        if not selected and skipped:
            return error_envelope(6, notice + "No verified match in partial directory", meta)
        if total and args.query and not candidates:
            raise InputError(notice + "No matching location in this selection. Availability unknown.")
        notice += NOTICE
        incomplete = sum(bool(r["extra_amenities"]) for r in candidates)
        if incomplete:
            notice += f" Partial amenities on {incomplete} ads. Amenity filters match visible tags only and may miss ads."
        if footer is not None and footer != total:
            notice += f" Footer reports {footer} parks, differing from the {total} ads found."
        if not total:
            notice += " No ads listed. Availability unknown."
        elif not selected:
            require(not incomplete, "Unnamed amenities prevent verifying a match")
            raise InputError("No matching ads in the published list. Supply unknown.")
        meta.update(total=total, returned=len(selected), paging_complete=not skipped, footer_parks=footer,
                    notice=notice, partial_amenities=incomplete, listing_date=None, currency="NZD")
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected directory response: {exc}", provenance(URL, OWNER),
                              retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Carparks.nz advertisements: {exc}", provenance(URL, OWNER))


def show(data):
    m = data["meta"]
    print(f"© {OWNER} | {URL} | retrieved {m['retrieved_at']}")
    print("{returned}/{total} ads | NZD | {notice}".format(**m))
    for row in data["results"]:
        print("{title} | NZD {rent_nzd} {period} | {listing_url}".format(**row))
        if row["owner_ad"]:
            print("  Owner listing, counts unknown")
        elif row["advertised_spaces"] is None:
            print("  Advertised available", row["advertised_available"], "of unknown total")
        else:
            print("  Advertised available {advertised_available} of {advertised_spaces}".format(**row))
        print("  Amenities:", ", ".join(row["listed_amenities"]) or "unknown")
        if row["extra_amenities"]:
            print("  Additional unnamed amenities:", row["extra_amenities"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
