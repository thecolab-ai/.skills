#!/usr/bin/env python3
"""Read ACT Government vacancy labels for personal or internal non-commercial use."""
import unicodedata
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.jobs.act.gov.au/opportunities/all"
OWNER = "Australian Capital Territory"
LICENCE = "ACT copyright, unaltered personal or internal non-commercial use only"
TILE = re.compile(
    r'<a href="(https://www\.jobs\.act\.gov\.au/jobs/[\w.,/-]+)" data-salary="[^"]*" '
    r'data-closingDate="([^"]+)" data-advertisedDate="([^"]+)" class="position-tile">(.*?)</a>'
    r'\s*<!--\.position-->', re.S)
LABELS = re.compile(r'<p>\s*([^<>]+?)\s*<br>\s*([^<>]+?)\s*<br>\s*(Closes: [^<]+?)\s*<br>')
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class NoteParser(HTMLParser):
    """Keep the text through nested formatting in each appointment note."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "span":
            classes = (dict(attrs).get("class") or "").split()
            if self.depth or any(c.startswith("position-notes-") for c in classes):
                self.depth += 1
        elif tag == "br" and self.depth:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == "span" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.parts.append(" ")

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)


def advert(card, now):
    match = TILE.fullmatch(card)
    if not match:
        raise ValueError("Unrecognised advert fields")
    url, closing, advertised, body = match.groups()
    heading, = re.findall(r"<h3>([^<]+)</h3>", body)
    (classification, organisation, closes), = LABELS.findall(body)
    heading, classification, organisation = [html.unescape(s).strip() for s in
                                              (heading, classification, organisation)]
    if (".." in url or " | " not in heading or " | PN" not in classification
            or not organisation or not all(part.strip() for part in heading.split(" | "))):
        raise ValueError("Malformed advert")
    start = datetime.strptime(advertised, "%d-%b-%Y").date()
    end = datetime.strptime(closing, "%Y-%m-%d %H:%M:%S")
    visible = datetime.strptime(closes, "Closes: %d %B %Y").date()
    if end.date() != visible or start > min(visible, now.date()):
        raise ValueError("Inconsistent advertised or closing dates")
    notes = NoteParser()
    notes.feed(body)
    notes.close()
    if notes.depth or ("position-notes-" in body and not notes.parts):
        raise ValueError("Incomplete advert notes")
    note = "".join(notes.parts).strip()
    return dict(heading=heading, classification_and_position=classification,
                organisation=organisation, closes=closes, closing_time=closing,
                advertised=advertised, url=url, deadline_passed=end <= now,
                notes=note or None), start


def parse(page, now):
    page = visible_html(page, markers={"comment": lambda text: "<!--.position-->" if text == ".position" else ""})
    page = re.sub(r"<!--(?!\.position-->).*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    tile = re.compile(r'<a\b[^>]*class="position-tile"[^>]*>.*?</a>\s*<!--\.position-->', re.S)
    if ("<title>All opportunities - Careers and Employment</title>" not in page
            or "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page)
            or re.search(r"under maintenance|temporarily unavailable|unable to load", tile.sub("", page), re.I)):
        raise ValueError("unexpected page, encoding or pagination")
    cards = tile.findall(page)
    for marker in ('class="position-tile"', '<!--.position-->'):
        if page.count(marker) != len(cards):
            raise ValueError("empty or incomplete opportunities list")
    if page.count("data-closingDate=") != sum(card.count("data-closingDate=") for card in cards):
        raise ValueError("Unrecognised opportunity outside listing")
    if not cards:
        agencies = re.findall(r'<p>\s*((?:<h2 class="agency-heading"[^>]*>[^<]+</h2>\s*'
                              r'<p>There are currently no positions available\.</p>\s*)+)</p>', page)
        if (len(agencies) != 1 or agencies[0].count("agency-heading") != page.count("agency-heading")
                or re.search(r"""href\s*=\s*['"]?(?:(?:https?:)?//www\.jobs\.act\.gov\.au)?/jobs/""", page, re.I)
                or re.search(r"maintenance|unavailable|unable to load|temporarily offline|[?&]page=", page, re.I)):
            raise ValueError("Unverified opportunities board")
        return [], None, []
    results = []
    dates = []
    seen = set()
    skipped = []
    for i, card in enumerate(cards, 1):
        # A broken date or label must not hide a repeated advert URL.
        link = re.match(r'<a\b[^>]*\shref="([^"]+)"', card)
        if link:
            if link[1] in seen:
                raise ValueError("Duplicate advert")
            seen.add(link[1])
        try:
            row, start = advert(card, now)
        except ValueError:
            heading = re.search(r"<h3>([^<]+)</h3>", card)
            name = html.unescape(heading[1]).strip() if heading else ""
            skipped.append(f"Advert {i} {name}".strip())
            continue
        dates.append(start)
        results.append(row)
    if not results:
        raise ValueError("No verifiable adverts")
    return results, max(dates).isoformat(), skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.jobs.act.gov.au"},
                                         timeout=12, max_bytes=2_000_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", type=plain, help="text in the title")
    parser.add_argument("--organisation", type=plain, help="exact organisation label")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if "" in (args.title, args.organisation):
            raise InvalidInput("empty search text")
        page = fetch_text(URL)
        now = datetime.now(ZoneInfo("Australia/Sydney")).replace(tzinfo=None)
        rows, latest, skipped = parse(page, now)
        results = [r for r in rows if (not args.title or args.title in
                                      plain(r["heading"].split(" | ")[0]))
                   and (not args.organisation or args.organisation == plain(r["organisation"]))]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(total=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    latest_data_kind="latest advertised date on board", timezone="Australia/Sydney",
                    availability="unknown", currency="AUD")
        if skipped:
            meta.update(skipped=len(skipped), skipped_names=skipped,
                        latest_data_kind="latest advertised date among verified adverts")
            meta["warning"] = f"Skipped {len(skipped)} unverifiable adverts. Matches may be incomplete."
            if not results:
                return error_envelope(6, "Cannot verify matches on an incomplete board", meta)
        elif not rows:
            meta["warning"] = "None listed. Check the agencies for current vacancies."
        if rows and all(r["deadline_passed"] for r in rows):
            stale = "All verified deadlines have passed. The board may be out of date."
            meta["warning"] = (meta.get("warning", "") + " " + stale).strip()
        if rows and not results:
            raise InvalidInput("no advertised title and organisation match these filters")
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Canberra time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ACT opportunities: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
