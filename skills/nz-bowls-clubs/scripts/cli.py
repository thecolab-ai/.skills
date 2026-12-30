#!/usr/bin/env python3
"""Find lawn bowls clubs listed by Bowls New Zealand."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.bowlsnewzealand.co.nz"
BASE = "https://" + HOST
URL = BASE + "/play-bowls/find-a-club"
OWNER = "Bowls New Zealand"
SIZE = 100
NOTE = "Site publication only. Club update dates and directory coverage unknown. Personal, non-commercial use only."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def place_key(value):
    value = re.sub(r"\bmt\b\.?", "mount", plain(value))
    value = re.sub(r"\bpt\b\.?", "point", value)
    return re.sub(r"\brd\b\.?", "road", value)


def coordinates(tag):
    def number(attribute):
        value, = re.findall(rf'\s{attribute}="([^"]*)"', tag)
        if not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", value):
            raise ValueError
        return float(value)

    try:
        lat, lon = number("data-lat"), number("data-lng")
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except ValueError:
        pass
    return None, None


def parse(page, number):
    stamp = re.search(r"Last Published: (.{24}) GMT\+0000", page)
    if not stamp or "</html>" not in page:
        raise ValueError("Incomplete or changed club directory")
    published = datetime.strptime(stamp[1], "%a %b %d %Y %H:%M:%S").replace(tzinfo=timezone.utc)
    if published > datetime.now(timezone.utc):
        raise ValueError("Unexpected future publication date")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    section, sep, nav = page.partition('class="w-pagination-wrapper">')
    nav, end, _ = nav.partition('<div id="club-map"')
    if not sep or not end:
        raise ValueError("Missing club pagination")
    cards = re.split(r'(?=<div (?:data-centre-id=|[^>]*class="centrecard"))', section)[1:]
    if 'class="w-dyn-empty"' in section:
        # Webflow also renders "No clubs found" in a filter overlay on populated pages.
        marker = (r'<div fs-cmsload-mode="render-all" fs-cmsload-element="list" '
                  r'class="collection-list-wrapper-2 w-dyn-list">\s*'
                  r'<div class="w-dyn-empty"><div>No items found\.</div></div>\s*'
                  r'<div role="navigation" aria-label="List"\s*$')
        if (number != 1 or cards or "\ufffd" in page or "<title>Find a Club</title>" not in section
                or re.search(r"maintenance|unavailable|unable to load", re.sub(r"<[^>]*>", " ", page), re.I)
                or not re.search(marker, section) or nav.strip() != "</div></div>"
                or re.search(r"""rel=['"]next|ab18457a_page=|class="centrecard"|href="/play-bowls/our-clubs/""", page)):
            raise ValueError("Unverified empty directory or missing continuation page")
        return published.strftime("%Y-%m-%dT%H:%M:%SZ"), [], False, []
    if not cards or len(cards) < len(re.findall(r'\shref="/play-bowls/our-clubs/', page)):
        raise ValueError("Missing or incomplete club listings")
    links = re.findall(r'<a href="\?ab18457a_page=(\d+)" aria-label="(Next|Previous) Page"', nav)
    expected = [(str(number - 1), "Previous")] if number > 1 else []
    # A full page without a forward link is ambiguous, including at a multiple of 100.
    more = len(cards) == SIZE
    if more:
        expected.append((str(number + 1), "Next"))
    if (len(cards) > SIZE or links != expected or nav.count("<a ") != len(expected)
            or nav.count("Next Page") != int(more) or nav.count('rel="prerender"') != int(more)):
        raise ValueError("Unexpected page size or missing, changed or repeated page links")
    clubs, skipped = [], []
    for pos, card in enumerate(cards, 1):
        tag = card.partition(">")[0]
        slug = re.match(r'<div data-centre-id="([a-z0-9-]+)"', tag)
        row = {}
        for key in ("name", "address", "centre"):
            values = re.findall(f'fs-cmsfilter-field="{key}"[^>]*>([^<]*)</div>', card)
            row[key] = html.unescape(values[0]).strip() if len(values) == 1 else ""
        if (not slug or 'class="centrecard"' not in tag or not all(row.values()) or "\ufffd" in card
                or not re.search(rf'<a\b[^>]*\shref="/play-bowls/our-clubs/{slug[1]}"', card)):
            label = row["name"] or (slug[1] if slug else "unknown club")
            skipped.append(f"page {number} card {pos} ({label})")
            continue
        row["club_url"] = BASE + "/play-bowls/our-clubs/" + slug[1]
        row["latitude"], row["longitude"] = coordinates(tag)
        clubs.append(row)
    if not clubs and len(cards) > 1:
        raise ValueError("No verifiable club cards on page " + str(number))
    return published.strftime("%Y-%m-%dT%H:%M:%SZ"), clubs, more, skipped


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=10, max_bytes=750_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8", "replace")


def directory():
    clubs = []
    skipped = []
    seen = set()
    pages = []
    stamp = None
    for number in range(1, 11):
        url = URL + (f"?ab18457a_page={number}" if number > 1 else "")
        page = fetch_reply(url)
        published, batch, more, unreadable = parse(page, number)
        skipped.extend(unreadable)
        if stamp and stamp != published:
            raise ValueError("Publication changed between pages")
        stamp = published
        pages.append(url)
        counts = Counter(c["club_url"] for c in batch)
        if seen.intersection(counts):
            raise ValueError("Duplicate clubs across pages")
        seen.update(counts)
        for club in batch:
            if counts[club["club_url"]] > 1:
                skipped.append(f"page {number} duplicate ({club['name']})")
            else:
                clubs.append(club)
        if not more:
            return stamp, clubs, pages, skipped
    raise ValueError("More than ten pages, directory incomplete")


def feature(row):
    point = None
    if row["latitude"] is not None:
        point = dict(type="Point", coordinates=[row["longitude"], row["latitude"]])
    return dict(type="Feature", properties=row, geometry=point)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    fields = ("name", "centre", "address")
    for field in fields:
        parser.add_argument("--" + field, help="substring of club " + field)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v) for k in fields if (v := getattr(args, k)) is not None}
        if any(not v for v in filters.values()):
            raise Invalid("Supply non-empty filters")
        published, clubs, pages, skipped = directory()
        listed = len(clubs) + len(skipped)
        rows = []
        for row in clubs:
            if not all(term in plain(row[k]) or place_key(term) in place_key(row[k]) for k, term in filters.items()):
                continue
            if args.bbox:
                west, south, east, north = args.bbox
                if row["latitude"] is None:
                    skipped.append(row["name"] + " (missing map point)")
                    continue
                if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                    continue
            rows.append(row)
        meta = provenance(URL, OWNER, latest_data=published, licence="Personal, non-commercial use only")
        meta.update(pages=pages, listed=listed, matches=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped, partial=True, club_update_date=None,
                    warning=NOTE if listed else "No clubs listed. Coverage unknown.")
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        if listed and not rows:
            result = error_envelope(6 if skipped else 2, "No verified match. " + meta["warning"], meta)
        elif args.format == "geojson":
            result = geojson_envelope([feature(r) for r in rows], meta)
        else:
            result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | published {published} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} matches out of {listed} listed | all {len(pages)} pages | {meta['warning']}")
        for row in rows:
            point = f"{row['latitude']}, {row['longitude']}" if row["latitude"] is not None else "Map point unknown"
            print(row["name"], row["address"], row["centre"], row["club_url"], point, sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
