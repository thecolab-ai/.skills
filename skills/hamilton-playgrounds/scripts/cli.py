#!/usr/bin/env python3
"""Read Hamilton City Council's playground facility filters or one page of matches."""
import argparse
from collections import Counter
import html
from html import unescape
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sys
import time
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "hamilton.govt.nz"
BASE = "https://" + HOST
PATH = "/community-spaces/playgrounds"
URL = BASE + PATH
OWNER = "Hamilton City Council"
LICENCE = "© Hamilton City Council. Personal, informational and non-commercial use only with acknowledgement."
NOTE = ("Undated directory. Check the facility label and park link. Equipment condition, "
        "closures and suitability for an individual are unknown.")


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


def clean(text):
    text = " ".join(unescape(text).split())
    if not text or "\ufffd" in text:
        raise ValueError("Blank label")
    return text


def filters(page, selected, suburb=None):
    if (not page.rstrip().endswith("</html>") or page.count("</main>") != 1
            or "<title>Finding a playground | Hamilton City Council</title>" not in page):
        raise ValueError("Wrong or incomplete directory")
    items = re.findall(r'<input id="facility-(\d+)" name="facility\[\]" type="checkbox" value="\1"\s*(checked)?\s*/>'
                       r'\s*<label for="facility-\1">([^<]+)</label>', page)
    choices = {key: clean(text) for key, _, text in items}
    suburbs = re.findall(r'<input\b[^>]*name="suburb"[^>]*\bchecked\b[^>]*>', page)
    radio = f'id="suburb-{suburb or "all"}" name="suburb" type="radio" value="{suburb or ""}" checked'
    if (not choices or len(items) != len(choices) or len(items) != page.count('name="facility[]"')
            or len(items) != page.count('for="facility-') or len(suburbs) != 1
            or radio not in suburbs[0]):
        raise ValueError("Incomplete facility filters")
    if selected and selected not in choices:
        raise Invalid("Unknown facility ID. Use --facilities to see the current list.")
    if [key for key, checked, text in items if checked] != ([selected] if selected else []):
        raise ValueError("Council did not apply the requested filter")
    return choices


def suburb_choices(page):
    items = re.findall(r'<input id="suburb-(\d+)" name="suburb" type="radio" value="\1"\s*(?:checked)?\s*/>'
                       r'\s*<label for="suburb-\1">([^<]+)</label>', page)
    choices = {key: clean(text) for key, text in items}
    if not choices or len(items) != len(choices) or len(items) + 1 != page.count('name="suburb"'):
        raise ValueError("Incomplete suburb list")
    return choices


def resolve(value, choices, kind):
    if value is None or value.isascii() and value.isdigit():
        return value
    hits = [key for key, label in choices.items() if plain(label) == plain(value)]
    if len(hits) != 1:
        raise Invalid(f"Use one exact {kind} name or ID from the directory.")
    return hits[0]


def matches(page, start, selected, suburb=None, skipped=None, suburb_label=None):
    if skipped is None:
        skipped = []
    if 'class="message noresults rtf"' in page:
        notice, = re.findall(r'<div class="message noresults rtf">(.*?)</div>', page, re.S)
        if (not re.fullmatch(r"\s*<h2>No results</h2>\s*"
                             r"<p>Your current filter settings did not return any results\.</p>\s*", notice)
                or PATH + "/detail/" in page or "card-grid" in page or "<p>Showing " in page
                or re.search(r"""(?:rel|class)\s*=\s*['"]?next\b|[?&]start=|unable to load|unavailable|under maintenance|error loading""", page, re.I)):
            raise ValueError("Inconsistent empty result")
        if start:
            raise Invalid("Page beyond the last result")
        return [], 0, 0
    summary, = re.findall(r"<p>Showing ([^<]+)</p>", page)
    if summary == "1 result":
        first = last = total = 1
    else:
        match = re.fullmatch(r"(\d+)-(\d+) of (\d+) results", summary)
        if not match:
            raise ValueError("Unexpected count")
        first, last, total = map(int, match.groups())
    if first != start + 1 or last != min(start + 10, total) or last < first:
        raise ValueError("Unexpected results range")
    links = re.findall('<a class="next" href="([^"]+)">Next</a>', page)
    query = {}
    if selected:
        query["facility[0]"] = [selected]
    if suburb:
        query["suburb"] = [suburb]
    query["start"] = [str(last)]
    if len(links) != int(last < total):
        raise ValueError("Pagination mismatch")
    if links:
        target = urlsplit(unescape(links[0]))
        if (target.scheme or target.netloc or target.path != PATH or target.fragment
                or parse_qs(target.query, keep_blank_values=True, strict_parsing=True) != query):
            raise ValueError("Pagination mismatch")
    if page.count('class="next"') != len(links):
        raise ValueError("Pagination mismatch")
    grid, = re.findall('<ul class="card-grid">(.*?)</ul>', page, re.S)
    cards = re.findall("<li>(.*?)</li>", grid, re.S)
    if (len(cards) != last - start or grid.count("<li") != len(cards)
            or page.count(PATH + "/detail/") != sum(card.count(PATH + "/detail/") for card in cards)):
        raise ValueError("Incomplete page")
    rows = []
    for index, card in enumerate(cards, first):
        names = re.findall(r"<h3>([^<]+)</h3>", card)
        try:
            (path, title), = re.findall(r'<a href="(' + PATH + r'/detail/[a-z0-9-]+/)" title="([^"]+)">', card)
            name, = names
            area, = re.findall(r'<p class="suburb"><span>Suburb:</span>([^<]+)</p>', card)
            if clean(name) != clean(title) or card.count("</a>") != 1 or card.count(PATH + "/detail/") != 1:
                raise ValueError("Ambiguous playground")
            row = dict(name=clean(name), suburb=clean(area), url=BASE + path)
            if suburb_label and plain(row["suburb"]) != plain(suburb_label):
                raise ValueError("Card conflicts with the selected suburb")
            description = re.search(r"</h3>\s*<p>([^<]+)</p>", re.sub(r"<br\s*/?>", " ", card, flags=re.I))
            if description and description[1].strip():
                row["description"] = clean(description[1])
            rows.append(row)
        except ValueError:
            label = unescape(names[0]).strip() if names else ""
            skipped.append(label or f"playground {index}")
    counts = Counter(r["url"] for r in rows)
    duplicates = {url for url, count in counts.items() if count > 1}
    skipped.extend(r["name"] for r in rows if r["url"] in duplicates)
    rows = [r for r in rows if r["url"] not in duplicates]
    if not rows:
        raise ValueError("No verifiable playgrounds")
    return rows, total, last


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    expected = parse_qs(requested.query, keep_blank_values=True, strict_parsing=True)
    actual = parse_qs(landed.query, keep_blank_values=True, strict_parsing=True)
    # Council pagination uses an indexed array for the same single filter.
    if "facility[0]" in actual and "facility[]" not in actual:
        actual["facility[]"] = actual.pop("facility[0]")
    if (landed.scheme != "https" or landed.netloc.lower() != requested.netloc.lower()
            or landed.path.rstrip("/") != requested.path.rstrip("/") or expected != actual):
        raise ValueError("Redirect changed the requested page or filters")
    return body.decode("utf-8", "replace")


def directory(url):
    return re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", fetch_page(url), flags=re.I | re.S)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--facilities", action="store_true", help="List current facility IDs and names")
    mode.add_argument("--suburbs", action="store_true", help="List current suburb IDs and names")
    parser.add_argument("--facility", help="One facility ID or exact name from --facilities")
    parser.add_argument("--suburb", help="One suburb ID or exact name from --suburbs")
    parser.add_argument("--page", type=int, help="Results page starting at 1")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        listing = args.facilities or args.suburbs
        values = [v for v in (args.facility, args.suburb) if v is not None]
        if (listing and (values or args.page is not None)) or (not listing and not values):
            raise Invalid("List filters or request a facility, suburb or both.")
        number = args.page if args.page is not None else 1
        if not 1 <= number <= 999:
            raise Invalid("Use --page 1 to 999")
        start = (number - 1) * 10
        facility, suburb = args.facility, args.suburb
        for value in values:
            if not plain(value) or (not any(c.isalpha() for c in value) and not re.fullmatch("[1-9][0-9]{0,8}", value)):
                raise Invalid("Use a positive ID or an exact filter name.")
        if any(not v.isdigit() for v in values):
            index = directory(URL)
            facility = resolve(facility, filters(index, None), "facility")
            if suburb:
                suburb = resolve(suburb, suburb_choices(index), "suburb")
            time.sleep(5)
        query = []
        if facility:
            query.append("facility%5B%5D=" + facility)
        if suburb:
            query.append("suburb=" + suburb)
        if start:
            query.append(f"start={start}")
        if query:
            url += "?" + "&".join(query)
        page = directory(url)
        choices = filters(page, facility, suburb)
        areas = suburb_choices(page) if suburb or args.suburbs else {}
        meta = provenance(url, OWNER, licence=LICENCE)
        skipped = []
        if listing:
            rows = ([dict(id=k, suburb=v) for k, v in areas.items()] if args.suburbs else
                    [dict(id=k, facility=v) for k, v in choices.items()])
            total = last = len(rows)
        else:
            if facility:
                if resolve(args.facility, choices, "facility") != facility:
                    raise ValueError("Facility label changed")
                meta.update(facility_id=facility, facility=choices[facility])
            if suburb:
                if suburb not in areas or resolve(args.suburb, areas, "suburb") != suburb:
                    raise ValueError("Suburb label changed")
                meta.update(suburb_id=suburb, suburb=areas[suburb])
            rows, total, last = matches(page, start, facility, suburb, skipped, areas.get(suburb))
        meta.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        meta.update(total=total, returned=len(rows), page=number, next_page=number+1 if last < total else None,
                    paging_complete=last == total, all_results_returned=len(rows) == total,
                    latest_data=None, note=NOTE, terms_url=BASE + "/terms-of-use")
        if not total:
            meta["note"] = "No playgrounds listed for these filters. Availability unknown. " + NOTE
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        message = str(exc) if isinstance(exc, Invalid) else "Cannot confirm directory, filter or results page. Matches unknown."
        return error_envelope(2 if isinstance(exc, Invalid) else 6, message, provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, meta["terms_url"])
        print(meta["source_url"], meta["retrieved_at"], meta["note"])
        labels = [meta[key] for key in ("facility", "suburb") if key in meta]
        print(" / ".join(labels) or "Directory filters", "page {page}, {returned} of {total}".format(**meta))
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(" | ".join(row.values()))
        if meta["next_page"]:
            print("Next page", meta["next_page"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
