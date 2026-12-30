#!/usr/bin/env python3
"""Read one public page of New Zealand volunteering opportunities."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "volunteers.org.nz"
BASE = "https://volunteers.org.nz/opportunities"
OWNER = "Volunteers.org.nz (PurposeTech)"
LICENCE = "No open licence identified. See PurposeTech terms linked in SKILL.md."
NOTE = "Undated directory. Listings may be stale. Date labels omit the year. Availability unknown. Totals as published. Roles can repeat between pages."
REGIONS = ("Northland|Auckland|Waikato|Bay of Plenty|Gisborne|Hawke's Bay|Taranaki|Manawatu-Whanganui|"
           "Wellington|Tasman|Nelson|Marlborough|West Coast|Canterbury|Otago|Southland|Nationwide|Remote").split("|")
TYPES = ("one-off", "regular", "flexible")
SIZE = 24


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def canonical(value, choices):
    key = plain(value)
    return next((choice for choice in choices if plain(choice) == key), value)


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True))
    return parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"), query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if search_key(final) != search_key(url):
        raise ValueError("Redirect changed the requested source or search")
    return body.decode("utf-8", "replace")


def search_url(region, commitment, keyword, team, page):
    params = dict(region=region, commitment=commitment, q=keyword, team=int(team), page=page if page > 1 else None)
    query = urlencode({k: v for k, v in params.items() if v})
    return "/opportunities" + ("?" + query if query else "")


def parse(body, region, commitment, page, *, keyword=None, team=False, skipped=None):
    if skipped is None:
        skipped = []
    if "</html>" not in body or "�" in body:
        raise ValueError("Incomplete HTML")
    body = re.sub(r"<!--(?! -->).*?-->|<(script|style|template|svg)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    for label, value in (("region", region), ("commitment type", commitment)):
        menu, = re.findall(f'aria-label="Filter by {label}">(.*?)</select>', body, re.S)
        selected, = re.findall('<option value="([^"]*)" selected="">', menu)
        if unescape(selected) != (value or ""):
            raise ValueError("Unconfirmed filter")
    search_input = r'<input\b[^>]*type="search"[^>]*value="([^"]*)"[^>]*>'
    searches = re.findall(search_input, body)
    if (keyword or searches) and list(map(unescape, searches)) != [keyword or ""]:
        raise ValueError("Unconfirmed keyword")
    # Echoed search text such as "unavailable" is not a site status or paging link.
    body = re.sub(search_input, "", body)
    toggles = re.findall(r'<button\b[^>]*aria-pressed="([^"]+)"[^>]*>Team-friendly</button>', body)
    if (team or toggles) and toggles != ["true" if team else "false"]:
        raise ValueError("Unconfirmed team filter")
    counts = re.findall(r'>(\d+)<!-- --> <!-- -->opportunit(?:y|ies)<!-- --> found</p>', body)
    panel = body.rsplit("</select>", 1)[1]
    if "No opportunities found" in panel:
        # The map and Coming up soon links are shown even on an empty search.
        message = (r'<h2\b[^>]*>No opportunities found</h2>\s*<p\b[^>]*>'
                   r'Try adjusting your filters or search terms\. New opportunities are added regularly\.</p>')
        if counts or len(re.findall(message, panel)) != 1:
            raise ValueError("Inconsistent empty listing")
        if re.search(r"\b(?:unavailable|unable to load|access denied|try again later|maintenance|load more)\b"
                     r"""|(?:rel|aria-label)\s*=\s*['"]?next\b|<a\b[^>]*>\s*next\b"""
                     r"""|[?&;]page=|aria-current=['"]page""", body, re.I):
            raise ValueError("Unavailable or paginated results")
        listing = re.sub(r'<h3\b[^>]*>Coming up soon</h3>|<a href="/opportunities/[^"]+" '
                         r'class="text-sm text-amber-[^"]+">.*?</a>|<a href="/opportunities/map"[^>]*>.*?</a>',
                         "", panel, flags=re.S)
        if re.search(r"/opportunities/|<h3\b", listing, re.I):
            raise ValueError("Contradictory empty listing")
        if page != 1:
            raise Invalid("No opportunities found on this page")
        return [], 0, 1
    count, = counts
    total = int(count)
    pages = (total + SIZE - 1) // SIZE
    if not total:
        raise ValueError("Unconfirmed zero listing count")
    if page > pages:
        raise Invalid(f"Page outside range 1 to {pages}")
    current = re.findall(r'aria-current="page">(\d+)</a>', body)
    if current != ([str(page)] if pages > 1 else []):
        raise ValueError("Unexpected pagination")
    if page < pages:
        expected = search_url(region, commitment, keyword, team, page + 1)
        links = re.findall(r'<a [^>]*href="(/opportunities\?[^"]*)"[^>]*>' + str(page + 1) + r'</a>', panel)
        if not links or any(search_key(unescape(link)) != search_key(expected) for link in links):
            raise ValueError("Missing or changed next page")

    rows, seen = [], set()
    for path, card in re.findall(r'<a [^>]*href="(/opportunities/[^"]+)"[^>]*>(.*?)</a>', panel, re.S):
        if "<h3" not in card and "w-18 text-center" not in card:
            continue
        if path in seen:
            raise ValueError("Duplicate listing")
        seen.add(path)
        badge = bool(re.search(r'<span [^>]*>\s*· Teams welcome</span>', card))
        kinds = re.findall('<span class="[^"]*w-18 text-center">([^<]+)</span>', card)
        if (team and not badge) or (commitment and any(k.lower() in TYPES and k.lower() != commitment for k in kinds)):
            raise ValueError("Role filter mismatch")
        try:
            title, = re.findall('<h3 [^>]*>([^<]+)</h3>', card)
            org, = re.findall('<p [^>]*>([^<]+)<span ', card)
            area, = re.findall('<span class="w-32 text-right truncate">([^<]+)</span>', card)
            kind, = kinds
            date, = re.findall('<span class="w-14[^"]*">([^<]*)</span>', card)
            if (not re.fullmatch(r"/opportunities/[\w-]+", path) or kind.lower() not in TYPES
                    or not all(unescape(v).strip() for v in (title, org, area))):
                raise ValueError("Invalid card")
        except ValueError:
            skipped.append(path)
            continue
        rows.append(dict(title=unescape(title), organisation=unescape(org), region=unescape(area),
                         commitment=kind, date_label=unescape(date) or None, url="https://" + HOST + path,
                         teams_welcome=badge))
    if not rows or len(seen) != min(SIZE, total - (page - 1) * SIZE):
        raise ValueError("Listing count mismatch")
    return rows, total, pages


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", choices=REGIONS, type=lambda s: canonical(s, REGIONS))
    parser.add_argument("--commitment", choices=TYPES, type=lambda s: canonical(s, TYPES))
    parser.add_argument("--keyword", type=str.strip, help="directory search for role, organisation or keyword")
    parser.add_argument("--team-friendly", action="store_true", help="require the Teams welcome badge")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Page numbers start at 1")
        if args.keyword is not None and not plain(args.keyword):
            raise Invalid("Enter a nonblank keyword")
        url = "https://" + HOST + search_url(args.region, args.commitment, args.keyword, args.team_friendly, args.page)
        body = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1000000)
        skipped = []
        rows, total, pages = parse(body, args.region, args.commitment, args.page,
                                   keyword=args.keyword, team=args.team_friendly, skipped=skipped)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(total=total, returned=len(rows), page=args.page, pages=pages, paging_complete=pages == 1,
                    next_page=args.page + 1 if args.page < pages else None, notice=NOTE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not total:
            meta["notice"] = "No roles listed for this search. Other opportunities unknown. " + NOTE
        if args.region == "Remote":
            meta["notice"] += " Remote is a region filter. Other regions may list remote work."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify volunteer listings ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| page", meta["page"], "of", meta["pages"], "|", meta["returned"], "of", meta["total"])
        print(meta["notice"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["title"], row["organisation"], row["region"], row["commitment"],
                  row["date_label"] or "No date shown", *(["Teams welcome"] if row["teams_welcome"] else []),
                  row["url"], sep=" | ")
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
