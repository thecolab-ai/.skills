#!/usr/bin/env python3
"""Read the current and upcoming NGV exhibition cards for private research."""
import argparse
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.ngv.vic.gov.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/whats-on/exhibitions/"
OWNER = "National Gallery of Victoria"
LICENCE = "© NGV and other rights holders. Restricted use. See https://www.ngv.vic.gov.au/about/reports-and-documents/copyright-and-reproductions/"
NOTE = ("NGV current and upcoming listings only. Melbourne dates (AEST/AEDT), touring zone unknown. "
        "No listing update date. Opening hours and ticket availability unknown.")
VENUES = ("International", "Australia", "Touring")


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dates(label):
    if label == "Ongoing":
        return None, None, None
    first, last = re.split(r"\s+[-‐‑‒–—−]\s+", label)
    if len(first.split()) == 2:
        first += " " + last.split()[-1]
    start = datetime.strptime(first, "%d %b %y").date()
    if len(last.split()) == 2:
        month = datetime.strptime(last, "%b %y").strftime("%Y-%m")
        if month < start.isoformat()[:7]:
            raise ValueError("Reversed exhibition months")
        return start.isoformat(), None, month
    end = datetime.strptime(last, "%d %b %y").date()
    if end < start:
        raise ValueError("Reversed exhibition dates")
    return start.isoformat(), end.isoformat(), None


def fetch_page():
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST],
                                        timeout=60, max_bytes=3000000, expect_json=False)
    if final.split("#", 1)[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Source redirected to a different listing")
    return raw.decode("utf-8")


def parse(page, today, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)""", page, re.I):
        raise ValueError("Incomplete or paged exhibition listing")
    body, = re.findall(r'<section[^>]*data-section-label="whats-on-listing"[^>]*>(.*?)</section>', page, re.S)
    cards = re.findall(r'<a(?: href="([^"]*)")? class="feature rd-card grid-item [^"]*"[^>]*>(.*?)</a>', body, re.S)
    if (not cards or re.search("show more|load more|next page", text(body), re.I)
            or any(body.count(tag) != len(cards) for tag in ("<a ", "</a>"))):
        raise ValueError("Changed or incomplete exhibition grid")
    rows = []
    counts = Counter(url for url, _ in cards)
    for position, (url, card) in enumerate(cards, 1):
        try:
            if "\ufffd" in card or counts[url] > 1 or card.count("rd-card__info") != 1:
                raise ValueError("Ambiguous card")
            rows.append(parse_card(url, card, today))
        except ValueError:
            title = re.search(r'<span class="rd-card__title">(.*?)</span>', card, re.S)
            name = text(title[1]) if title else ""
            skipped.append(f"card {position}" + (f" ({name})" if name else ""))
    if not any(r["start_date"] for r in rows):
        raise ValueError("Missing verifiable exhibition programme")
    return rows


def parse_card(url, card, today):
    if not re.fullmatch(re.escape(ROOT) + r"/exhibition/[a-z0-9-]+/", url):
        raise ValueError("Unexpected exhibition link")
    tags, = re.findall(r'<div class="rd-tag-wrap">(.*?)</div>', card, re.S)
    phase, kind, place = [text(x) for x in re.findall(r"<span [^>]+>(.*?)</span>", tags, re.S)]
    if (phase not in ("Current", "Upcoming") or kind != "Exhibition"
            or place not in [f"NGV {v}" for v in VENUES]):
        raise ValueError("Unknown exhibition type, location or period")
    title, = re.findall(r'<span class="rd-card__title">(.*?)</span>', card, re.S)
    subtitle, info = [text(x) for x in re.findall(r'<span class="rd-card__small">(.*?)</span>', card, re.S)]
    label, _, entry = info.partition(", ")
    if not text(title) or entry not in ("free entry", "ticketed", ""):
        raise ValueError("Missing title or changed admission text")
    start, end, month = dates(label)
    now = today.isoformat()
    if ((end and end < now) or (month and month < now[:7])
            or (start and (phase == "Current") != (start <= now))):
        raise ValueError("Stale or inconsistent NGV exhibition dates")
    return dict(title=text(title), subtitle=subtitle, venue=place, period=phase, dates=label,
                start_date=start, end_date=end, end_month=month, admission=entry or None, url=url)


def venue(value):
    name = plain(value).removeprefix("ngv ")
    if name.removeprefix("the ") in ("ian potter centre", "ian potter centre: ngv australia"):
        return "Australia"
    return name.title()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--venue", type=venue, choices=VENUES)
    parser.add_argument("--period", type=lambda s: plain(s).title(), choices=("Current", "Upcoming"))
    parser.add_argument("--admission", type=plain, choices=("free", "free entry", "ticketed"))
    parser.add_argument("--search", help="text in the exhibition title or subtitle")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Supply title text or omit --search")
        page = fetch_page()
        skipped = []
        rows = parse(page, datetime.now(ZoneInfo("Australia/Melbourne")).date(), skipped)
        admission = "free entry" if args.admission == "free" else args.admission
        matches = [r for r in rows if (not args.venue or "NGV " + args.venue == r["venue"])
                   and (not args.period or args.period == r["period"])
                   and (not admission or admission == r["admission"])
                   and (not args.search or plain(args.search) in plain(r["title"] + " " + r["subtitle"]))]
        if not matches:
            if skipped:
                raise ValueError("Cannot verify filtered listings. Skipped " + ", ".join(skipped))
            raise Invalid("No matching exhibition in this section. Check the filters.")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Exhibitions unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, latest_data=None,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                timezone="Australia/Melbourne", warning=NOTE)
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(f"NGV | {len(matches)} of {meta['total']} | {URL} retrieved {meta['retrieved_at']}")
        print(meta["warning"])
        for row in matches:
            print(row["title"], row["subtitle"], row["period"], row["venue"], row["dates"],
                  row["admission"] or "admission unknown", row["url"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
