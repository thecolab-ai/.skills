#!/usr/bin/env python3
"""Find dated notices on one NZ council's alerts page."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

SITES = {
    "central-otago": ("Central Otago", "https://www.codc.govt.nz/your-council/alerts", "Alerts"),
    "grey": ("Grey", "https://www.greydc.govt.nz/04your-council/b-alerts", "Alerts"),
    "masterton": ("Masterton", "https://www.mstn.govt.nz/council/news/public-notices-and-alerts",
                  "Public Notices and Alerts"),
}
SIZE = 10
WARNING = ("Partial coverage. Index entries only, including past and future notices. Dates are as listed. "
           "Index update date, current conditions and completeness of history unknown. See linked notices.")
HEADING = "mc-textual-child-listing-like-item-heading"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different resource")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(markup):
    value = html.unescape(re.sub(r"<[^>]*>", " ", markup)).replace("\u200b", "")
    return " ".join(value.split())


def fold(value):
    return "".join(c for c in plain(value) if c.isalnum())


def notice(card, url):
    if "\ufffd" in card:
        raise ValueError("Damaged notice text")
    link, = re.findall(r'<a href="(\?item=id%3A[a-z0-9]+)">', card)
    title, = re.findall(r'<h2 class="' + HEADING + r'">(.*?)</h2>', card, re.S)
    category, = re.findall(r'<div class="category">(.*?)</div>', card, re.S)
    (stamp, label), = re.findall(r'<time datetime="([^"]+)">(.*?)</time>', card, re.S)
    title, category = clean(title), clean(category)
    if not title or not category:
        raise ValueError("Missing title or category")
    dt = datetime.fromisoformat(stamp)
    visible = (f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}, {dt.hour % 12 or 12}:{dt.minute:02d} "
               f"{'am' if dt.hour < 12 else 'pm'}")
    if (dt.tzinfo is None or dt.astimezone(NZ).utcoffset() != dt.utcoffset()
            or clean(label).replace("Sept ", "Sep ") != visible):
        raise ValueError("Notice date or NZ offset mismatch")
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", card, re.S)
    if len(paragraphs) != len(re.findall(r"<p\b", card)) or len(paragraphs) != card.count("</p>"):
        raise ValueError("Incomplete notice summary")
    summary = clean(" ".join(paragraphs))
    return dict(title=title, category=category, listed_at=dt.isoformat(), url=url + link, summary=summary or None)


def parse(page, url, heading, skipped):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    section = page[page.rfind("<h1"):]
    if not section.rstrip().endswith("</html>"):
        raise ValueError("Incomplete page")
    if (re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I) or "pagination" in section.lower()
            or "</article>" not in section or clean(section.split("</h1>", 1)[0]) != heading):
        raise ValueError("Changed index or pagination")
    listing = section.split("</article>", 1)[0]
    if re.fullmatch(r"<h1\b[^>]*>[^<]+</h1>\s*<ul\b[^>]*>\s*</ul>\s*", listing):
        if re.search(r"[?&](?:item|page)=|unavailable|unable to load|maintenance", section, re.I):
            raise ValueError("Unverified alerts index")
        return []
    cards = re.findall(r'<li\b[^>]*>(.*?)</li>', listing, re.S)
    if (not cards or len(cards) != listing.count("</li>") or len(cards) != len(re.findall(r"<li\b", listing))
            or any(listing.count(marker) != sum(card.count(marker) for card in cards)
                   for marker in (HEADING, "?item=", "<time ", "\ufffd"))):
        raise ValueError("Missing or incomplete notice list")
    links = [re.findall(r'\?item=id%3A[a-z0-9]+', card) for card in cards]
    counts = Counter(link for items in links for link in items)
    rows = []
    for position, (card, items) in enumerate(zip(cards, links), 1):
        try:
            if len(items) != 1 or counts[items[0]] != 1 or card.count("?item=") != 1:
                raise ValueError("Missing or repeated notice link")
            if (not re.fullmatch(r'\s*<a href="[^"]+">.*</a>\s*', card, re.S)
                    or len(re.findall(r"</?a\b", card, re.I)) != 2):
                raise ValueError("Unexpected notice markup")
            rows.append(notice(card, url))
        except (ValueError, OverflowError) as exc:
            title = re.search(r"<h2\b[^>]*>(.*?)</h2>", card, re.S)
            skipped.append(dict(position=position, title=clean(title[1]) if title else None,
                                item=items[0] if items else None, reason=str(exc)))
    return rows


def matches_text(query, text):
    # Check word boundaries before folding "Sun | Planned" into "sunplanned".
    if query.startswith("planned"):
        return any(query in fold(part) for part in re.split(r"\bun\s*planned", plain(text)))
    return query in fold(text)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", type=lambda s: plain(s).replace(" ", "-"), choices=SITES)
    parser.add_argument("--find", help="text in title, category or index summary")
    parser.add_argument("--page", type=int, default=1, help="local page, 10 per page")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SITES["central-otago"][1], "Central Otago, Grey and Masterton District Councils")
    try:
        args = parser.parse_args(argv)
        district, url, heading = SITES[args.council]
        owner = district + " District Council"
        meta = provenance(url, owner)
        query = fold(args.find or "")
        if args.page < 1 or (args.find is not None and not query):
            raise InputError("Supply a positive page and non-empty search text")
        page = fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=2_000_000)
        meta = provenance(url, owner, licence="© " + owner + ". See council terms for reuse.")
        skipped = []
        rows = parse(page, url, heading, skipped)
        meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        matches = []
        for row in rows:
            if query:
                row["matched_fields"] = [key for key in ("title", "category", "summary")
                                         if matches_text(query, row[key])]
                if not row["matched_fields"]:
                    continue
            matches.append(row)
        start = (args.page - 1) * SIZE
        subset = matches[start:start + SIZE]
        if not subset and skipped:
            raise ValueError("No verified entries on this page of the partial index")
        if not subset and (rows or args.page > 1):
            raise InputError(f"No entries on this page ({len(matches)} matches among {len(rows)} notices). "
                             "Check search text or page. Current conditions unknown.")
        more = start + SIZE < len(matches)
        meta.update(indexed=len(rows), matched=len(matches), returned=len(subset), page=args.page,
                    next_page=args.page + 1 if more else None, paging_complete=not more,
                    latest_data=max((r["listed_at"][:10] for r in matches), default=None), timezone="Pacific/Auckland",
                    warning=WARNING if rows else "No alerts listed. " + WARNING)
        return result_envelope(subset, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        # These indexes refuse some networks with HTTP 405 on the same public GET.
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"Network error: {exc}. Try a New Zealand home connection.",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify alerts ({exc}). Notices unknown.", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" not in argv and data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], "notices", *data["meta"]["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} shown, {meta['matched']} matches from {meta['indexed']} notices. "
              f"Latest matching notice date {meta['latest_data'] or 'unknown'} (Pacific/Auckland)")
        print(meta["warning"])
        for row in data["results"]:
            print(row["listed_at"], row["category"], row["title"], row["url"])
            if row.get("matched_fields"):
                print("  Matched", ", ".join(row["matched_fields"]))
            if row["summary"]:
                print("  ", row["summary"])
        print(f"Next page {meta['next_page']}" if meta["next_page"] else "Last page")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
