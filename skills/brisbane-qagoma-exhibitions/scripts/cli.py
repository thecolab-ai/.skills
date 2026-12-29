#!/usr/bin/env python3
"""Read the current and upcoming QAGOMA exhibition cards for private research."""
import argparse
import unicodedata
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.qagoma.qld.gov.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/whats-on/exhibitions"
OWNER = "Queensland Art Gallery | Gallery of Modern Art"
LICENCE = "© QAGOMA and other rights holders. See https://www.qagoma.qld.gov.au/copyright/"
NOTE = ("Current & Upcoming section only. Brisbane dates (AEST). No listing update date. "
        "Advertised dates and admission labels do not establish opening, prices or ticket availability.")


# This parser reads one page. Reject evidence of a continuation.
PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])"""
    r"""|\bhref\s*=\s*["']?\?page=[1-9]\d*\b""", re.I
)


class Invalid(ValueError):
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


def title_key(value):
    return re.sub(r"[\s,:]+", " ", plain(value)).strip()


def venue(value):
    key = plain(value)
    return {"queensland art gallery": "QAG", "gallery of modern art": "GOMA"}.get(key, key.upper())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dates(label):
    if label == "Permanent":
        return None, None
    first, last = re.split(r"\s*[-–—]\s*", label)
    if len(first.split()) == 2 and last:
        first += " " + last.split()[-1]
    start, end = [datetime.strptime(s, "%d %b %Y").date() for s in (first, last)]
    if end < start:
        raise ValueError("Reversed exhibition dates")
    return start.isoformat(), end.isoformat()


def parse(page, today):
    if "</html>" not in page or "\ufffd" in page or PAGING.search(page):
        raise ValueError("Incomplete or paged exhibition listing")
    body, = re.findall(r'<h2 class="heading-lg">Current (?:&|&amp;) Upcoming</h2>(.*?)</section>', page, re.S)
    if (not body.rstrip().endswith("</li></ul>") or not body.count('<li class="card">')
            or re.search("show more|load more|next page", text(body), re.I)):
        raise ValueError("Missing or incomplete exhibition grid")
    cards = body.split('<li class="card">')[1:]
    if len(re.findall(r"</ul>\s*</li>", body)) != len(cards):
        raise ValueError("Changed exhibition grid")
    rows, ended, skipped = [], [], []
    for index, card in enumerate(cards, 1):
        heading = re.search(r'<h1[^>]*>(.*?)</h1>', card, re.S)
        name = text(heading[1]) if heading else ""
        try:
            row = parse_card(card)
        except ValueError as exc:
            skipped.append(f"card {index} {name}: {exc}")
            continue
        if row["end_date"] and row["end_date"] < today.isoformat():
            ended.append(row["title"])
            continue
        rows.append(row)
    if len({r["url"] for r in rows}) != len(rows) or not any(r["end_date"] for r in rows):
        raise ValueError("Repeated links or missing dated programme")
    return rows, ended, skipped


def parse_card(card):
    link = re.search(r'<h1 class="heading-md">\s*<a href="(/exhibition/[a-z0-9-]+)">(.+?)</a>\s*</h1>', card, re.S)
    if (not link or not text(link[2]) or card.count('<h1') != 1 or card.count('card__header"') != 1
            or card.count('href="/exhibition/') != 2 or card.count(f'href="{link[1]}"') != 2):
        raise ValueError("Missing or inconsistent title or link")
    path, title = link.groups()
    subtitle = re.search(r"<span>(.*?)</span>", title, re.S)
    fields = re.findall(r'<li class="card__(when|where|admission)">(.*?)</li>', card, re.S)
    if [key for key, _ in fields] != ["when", "where", "admission"] or card.count('<li class="card__') != 3:
        raise ValueError("Missing or changed listing fields")
    when, where, admission = [text(value).removeprefix(key.title() + " ") for key, value in fields]
    if where not in ("QAG", "GOMA") or admission not in ("Free", "Buy Tickets"):
        raise ValueError("Changed gallery or admission label")
    start, end = dates(when)
    return dict(title=text(title), subtitle=text(subtitle[1]) if subtitle else None,
                venue=where, dates=when, start_date=start, end_date=end,
                admission=admission, url=ROOT + path)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--venue", type=venue, choices=("QAG", "GOMA"), help="gallery code or full name")
    parser.add_argument("--search", help="text in the exhibition title or subtitle")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Supply title text or omit --search")
        # Keep literal substring searches when folding would erase the whole query.
        key = title_key if title_key(args.search) else plain
        query = key(args.search)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=12, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        rows, ended, skipped = parse(page, datetime.now(timezone(timedelta(hours=10))).date())
        matches = [r for r in rows if (not args.venue or args.venue == r["venue"])
                   and (not query or query in key(r["title"]))]
        if not matches and skipped:
            raise ValueError(f"Cannot verify matches. Skipped {len(skipped)}: " + ", ".join(skipped))
        if not matches:
            raise Invalid("No matching exhibition in this section. Check the venue and title.")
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
    meta.update(total=len(rows) + len(ended) + len(skipped), returned=len(matches), paging_complete=True, latest_data=None,
                timezone="Australia/Brisbane", warning=NOTE)
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta["warning"] += f" Skipped {len(skipped)} unreadable exhibitions: " + ", ".join(skipped)
    if ended:
        meta["warning"] += f" Skipped {len(ended)} ended exhibitions: " + ", ".join(ended)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(f"QAGOMA | {len(matches)} of {meta['total']} | {URL} retrieved {meta['retrieved_at']}")
        print(meta["warning"])
        for row in matches:
            print(row["title"], row["venue"], row["dates"], row["admission"], row["url"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
