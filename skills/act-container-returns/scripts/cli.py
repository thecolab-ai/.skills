#!/usr/bin/env python3
"""Read the ACT container deposit directory or one point's hours and notices."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, geojson_envelope, provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html


HOST = "actcds.org.au"
URL = "https://actcds.org.au/return-points/"
OWNER = "Exchange for Change, ACT Container Deposit Scheme"
TERMS = "https://actcds.org.au/terms-conditions/"
INDEX = ("Directory only. Use --point with a listed slug for notices, refund options and hours. "
         "A listing does not establish availability or a cash refund.")
DETAIL = ("Canberra local time (Australia/Sydney). Check notices before quoting hours. "
          "Hours and notices have no separate dates. Current operation and refund eligibility unknown.")
HIDDEN = re.compile(r"<(?:del|s|strike|template)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden"
                    r"""|<[^>]*\s(?:hidden(?=\s|=|/?>)|aria-hidden\s*=\s*['"]?true\b)""", re.I)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(raw):
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())
    if not value or "\ufffd" in value:
        raise ValueError("unreadable text")
    return value


def search_text(value):
    term = re.sub(r"\s*&\s*", " and ", plain(value)).strip()
    return re.sub(r"\bcashback\b", "cash back", re.sub(r"\brvm\b", "reverse vending machine", term))


def single(pattern, raw):
    raw = visible_html(raw)
    matches = re.findall(pattern, raw, re.S)
    if len(matches) != 1:
        raise ValueError("missing or ambiguous field")
    return matches[0]


def content(page, url):
    page = visible_html(page, retain_hidden=r'<(?:html|body|main|article)\b|\bid="notes"')
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>/]+)""", page, re.I)
    if (f'<link rel="canonical" href="{url}"' not in page or "</html>" not in page or "<!--" in page
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)
            or re.search(r"pagination|>Load more", page, re.I)):
        raise ValueError("incomplete or unexpected page")
    if HIDDEN.search("".join(re.findall(r"<(?:html|body)\b[^>]*>", page))):
        raise ValueError("hidden page")
    main, = re.findall(r'<main id="main" class="site-main">(.*?)</main>', page, re.S)
    return main


def point(card, marker, coordinate_issues=None):
    if HIDDEN.search(card + marker):
        raise ValueError("hidden or withdrawn listing")
    slug, title = single(r'<a href="' + re.escape(URL) + r'([a-z0-9-]+)/" aria-label="Find out more - ([^"]+)">', card)
    name = text(single(r'<h2 class="location-name">([^<>]+)</h2>', card))
    kind = text(single(r'<div class="name [a-z-]+">([^<>]+)</div>', card))
    address = text(single(r'<div id="address">([^<>]+)</div>', card))
    url = URL + slug + "/"
    link, label = single(r'<h4><a href="([^"]+)" rel="bookmark">([^<>]+)</a></h4>', marker)
    full = text(single(r'<p class="address">([^<>]+)</p>', marker))
    if (name != text(title) or name != text(label) or url != link or not full.startswith(address)
            or text(card) != f"{kind} {name} {address} Find out more →"):
        raise ValueError("conflicting directory and map details")
    lat = lon = None
    tag = marker.split(">", 1)[0]
    if "data-lat" in tag or "data-lng" in tag:
        try:
            lat = float(single(r'\bdata-lat="([^"]+)"', tag))
            lon = float(single(r'\bdata-lng="([^"]+)"', tag))
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("invalid map coordinates")
        except ValueError:
            lat = lon = None
            if coordinate_issues is not None:
                coordinate_issues.append(f"{name}: invalid map coordinates")
    return dict(slug=slug, name=name, point_type=kind, address=full, url=url, longitude=lon, latitude=lat)


def directory(page, coordinate_issues=None):
    raw = content(page, URL)
    listing, markers = raw.split("<div id='full-return-points-map'>")
    prefix, cards = listing.split('<div id="all-return-points">')
    if HIDDEN.search(prefix):
        raise ValueError("hidden directory")
    entries = re.split(r'<div(?= [^>]*class="return-point-container\b)', cards)[1:]
    pins = re.split(r'<div(?= [^>]*class="marker")', markers)[1:]
    if not entries:
        raise ValueError("incomplete directory listing")
    by_id = {}
    for pin in pins:
        keys = re.findall(r'data-id="(\d+)"', pin)
        if len(keys) == 1:
            by_id.setdefault(keys[0], []).append("<div" + pin)
    parsed, issues, listed = [], [], set()
    for pos, card in enumerate(entries, 1):
        try:
            card = "<div" + card
            key = single(r'data-id="(\d+)"', card)
            listed.add(key)
            matches = by_id.get(key, [])
            if len(matches) != 1:
                raise ValueError("missing or ambiguous map ID")
            parsed.append((pos, key, point(card, matches[0], coordinate_issues)))
        except ValueError as exc:
            label = re.search(r'<h2[^>]*>([^<>]+)</h2>', card)
            name = html.unescape(label[1]).strip() if label else "unreadable name"
            issues.append(f"entry {pos} {name}: {exc}")
    # A map-only point has no verified card. Ambiguous pins for a listed ID
    # are already counted against that card above.
    if len(pins) > len(entries):
        for pos, pin in enumerate(pins, 1):
            keys = re.findall(r'data-id="(\d+)"', pin)
            if len(keys) != 1 or keys[0] not in listed:
                label = re.search(r'rel="bookmark">([^<>]+)</a>', pin)
                name = html.unescape(label[1]).strip() if label else "unreadable name"
                issues.append(f"map entry {pos} {name}: no verified listing")
    ids = Counter(k for _, k, _ in parsed)
    slugs = Counter(row["slug"] for _, _, row in parsed)
    rows = []
    for pos, key, row in parsed:
        if ids[key] != 1 or slugs[row["slug"]] != 1:
            issues.append(f"entry {pos} {row['name']}: repeated ID or link")
        else:
            rows.append((key, row))
    if not rows:
        raise ValueError("no verified points")
    return rows, issues


def details(page, key, row, now):
    main = content(page, row["url"])
    if HIDDEN.search(main) or f'<article id="post-{key}"' not in main:
        raise ValueError("hidden or mismatched detail")
    kind = text(single(r'<div class="name [a-z-]+" role="heading" aria-level="1">([^<>]+)</div>', main))
    address = text(single(r'<div id="address">(.*?)</div>', main))
    if kind != row["point_type"] or not row["address"].replace(",", "").startswith(address):
        raise ValueError("detail type or address mismatch")
    stamps = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = None
    if stamps:
        value, = stamps
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp > now:
            raise ValueError("invalid point revision")
    hours = []
    pattern = (r'<div class="grid-45 suffix-5 grid-parent tablet-grid-45 tablet-suffix-5">([^<>]+)</div>\s*'
               r'<div class="grid-50 grid-parent tablet-grid-50">([^<>]+)</div>')
    for days, interval in re.findall(pattern, main):
        hours.append(dict(days=text(days), hours=text(interval)))
    clock = r"(?:[1-9]|1[0-2]):[0-5][0-9] [ap]m"
    if any(not re.fullmatch(clock + " - " + clock + "|Closed", h["hours"]) for h in hours):
        raise ValueError("unrecognised hours")
    if not hours or len({h["days"].casefold() for h in hours}) != len(hours):
        raise ValueError("missing or repeated hours")
    notes = None
    if 'id="notes"' in main:
        notes = text(single(r'<div id="notes">\s*<h3>Notes</h3>(.*?)</div>', main))
    features = [text(s) for s in re.findall(r'<div class="feature">(.*?)</div>', main, re.S)]
    # Require every visible word, including service notices and holiday exceptions, to be accounted for.
    expected = [kind, address, "Get directions", "Opening hours"]
    for h in hours:
        expected.extend([h["days"], h["hours"]])
    if notes:
        expected.extend(["Notes", notes])
    expected.extend(["About this return point", *features])
    if text(main) != " ".join(expected) or main.count('class="feature"') != len(features):
        raise ValueError("unaccounted text or changed opening hours")
    return dict(row, notes=notes, hours=hours, features=features,
                modified=stamp.isoformat() if stamp else None,
                revision_over_one_year=now - stamp > timedelta(days=365) if stamp else None)


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=850000, expect_json=False)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError(f"Unexpected redirect from {url}")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--search", help="part of name, address or point type")
    options.add_argument("--point", help="one exact slug from the directory")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="No open licence identified")
    try:
        args = parser.parse_args(argv)
        term = search_text(args.search)
        if args.search is not None and not term:
            raise ValueError("Supply nonblank search text")
        if args.point is not None and not re.fullmatch("[a-z0-9-]+", args.point):
            raise ValueError("Use the listed point slug")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        coordinate_issues = []
        points, issues = directory(fetch(URL), coordinate_issues)
        total = len(points) + len(issues)
        found = [(k, r) for k, r in points if (not args.point or r["slug"] == args.point)
                 and any(term in search_text(r[field]) for field in ("name", "address", "point_type"))]
        if args.bbox or args.format == "geojson":
            west, south, east, north = args.bbox or (-180, -90, 180, 90)
            mapped = []
            for key, row in found:
                if row["longitude"] is None:
                    issues.append(f"{row['name']}: missing map coordinates")
                elif west <= row["longitude"] <= east and south <= row["latitude"] <= north:
                    mapped.append((key, row))
            found = mapped
        meta.update(total=total, returned=0, partial=bool(issues or coordinate_issues), skipped=issues,
                    coordinate_issues=coordinate_issues,
                    skipped_count=len(issues), paging_complete=True, latest_data=None, terms=TERMS,
                    scope=DETAIL if args.point else INDEX)
        if not found:
            message = "Cannot verify a match in the partial directory." if issues else "No verified return point matched."
            return error_envelope(6 if issues else 2, message, meta)
        rows = [r for _, r in found]
        if args.point:
            key, row = found[0]
            meta.update(directory_url=URL, source_url=row["url"])
            page = fetch(row["url"])
            rows = [details(page, key, row, datetime.now(timezone.utc))]
            meta.update(latest_data=rows[0]["modified"])
        meta.update(returned=len(rows), retrieved_at=provenance(URL, OWNER)["retrieved_at"])
        if args.format == "geojson":
            return geojson_envelope([
                dict(type="Feature", properties=r,
                     geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                for r in rows], meta)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              "Network error fetching ACT scheme listing", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify return point data: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["scope"])
        for issue in m["skipped"]:
            print("Partial:", issue)
        for issue in m["coordinate_issues"]:
            print("Map warning:", issue)
        for row in doc["results"]:
            print(row["slug"], row["name"], row["point_type"], row["address"], row["url"], sep=" | ")
            if row["longitude"] is not None:
                print("Map longitude", row["longitude"], "latitude", row["latitude"])
            if "hours" in row:
                print("Page revised", row["modified"] or "unknown",
                      "(over one year old)" if row["revision_over_one_year"] else "")
                print("Notices", row["notes"] or "none shown")
                print("Features", " | ".join(row["features"]) or "unknown")
                for h in row["hours"]:
                    print(h["days"], h["hours"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
