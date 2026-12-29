#!/usr/bin/env python3
"""Read one Penguin Books Australia ISBN and its published edition list."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from http.client import HTTPException
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.penguin.com.au"
BOOKS = ROOT + "/books/"
OWNER = "Penguin Books Australia"
CREDIT = "© Penguin Books Australia and identified contributors. Personal reference. Commercial use requires a licence."
NOTE = ("Publication dates can change. RRP is the publisher's Australian recommended price for the selected ISBN only. "
        "Unlisted details, retailer prices, stock and completeness of edition history are unknown.")
PATH = r"/books/[a-zA-Z0-9_-]+-(97[89][0-9]{10})"
CARD = '<div class="c-editions__edition">'


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def valid(isbn):
    return re.fullmatch(r"97[89][0-9]{10}", isbn) and sum(int(c) * (1 if i % 2 == 0 else 3)
                                                        for i, c in enumerate(isbn)) % 10 == 0


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.penguin.com.au"}, timeout=16, max_bytes=1500000)
    page = raw.decode("utf-8", "replace")
    # The ISBN route redirects to a slug. resolve() also verifies the requested
    # edition, including when a work initially opens on another edition.
    if final.split("#", 1)[0].removesuffix("/") not in (url, identify(page)[0]):
        raise ValueError("Redirect does not match the book page")
    return page


def identify(page):
    if "</html>" not in page or re.search(
            r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))""", page, re.I):
        raise ValueError("Incomplete or paginated book page")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    match = re.fullmatch(PATH, canonical.removeprefix(ROOT))
    if not match or not canonical.startswith(BOOKS) or not valid(match[1]):
        raise ValueError("Unexpected edition URL")
    return canonical, match[1]


def edition_cards(page):
    return re.findall(r'<a href="([^"]*)">\s*' + CARD + r'(.*?)</a>', page, re.S)


def resolve(page, isbn):
    canonical, primary = identify(page)
    if primary == isbn:
        return page, canonical
    links = [path for path, _ in edition_cards(page) if path.endswith("-" + isbn) and re.fullmatch(PATH, path)]
    if not links:
        raise ValueError("Penguin returned another ISBN with no verified link to the requested edition")
    path, = links
    page = fetch(ROOT + path)
    canonical, primary = identify(page)
    if primary != isbn:
        raise ValueError("Edition link redirected to another ISBN")
    return page, canonical


def selected(page, canonical, isbn, problems):
    title, = re.findall(r'<h1 class="c-book-details__title">(.*?)</h1>', page, re.S)
    blocks = re.findall(r'<div class="c-book-details__info [^"]+">\s*<ul\b[^>]*>(.*?)</ul>', page, re.S)
    if not text(title) or "\ufffd" in title or not blocks:
        raise ValueError("Missing or unreadable edition details")
    details = []
    marked_price = False
    for block in blocks:
        fields = {}
        for label, raw in re.findall(r"<li><span>([^:]+):</span>(.*?)</li>", block, re.S):
            if label in fields and label in ("ISBN", "Published", "Format", "Imprint", "RRP", "Pages", "Narrator"):
                raise ValueError("Duplicate edition field")
            if label == "RRP" and "<" in raw:
                marked_price = True
            fields[label] = text(raw)
        if fields.get("ISBN") != isbn or "\ufffd" in block:
            raise ValueError("Unreadable or mismatched ISBN details")
        details.append(fields)
    info = details[0]
    if any(v != info for v in details):
        raise ValueError("Conflicting edition details")
    book, = [json.loads(s) for s in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    if (book["@type"] != "Book" or book["isbn"] != isbn or book["url"] != canonical
            or not isinstance(book["name"], str) or plain(text(book["name"])) != plain(text(title))):
        raise ValueError("Publisher structured data does not identify this edition")
    day = datetime.strptime(info["Published"], "%d %B %Y").date().isoformat()
    if day != book["datePublished"] or not info["Format"]:
        raise ValueError("Publication date conflict or missing format")
    price = info.get("RRP")
    offer = book.get("offers") or {}
    if not isinstance(offer, dict):
        price = None
        problems.append("Unverified RRP")
    elif marked_price or price or offer.get("price") is not None:
        if (marked_price or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", price or "") or offer.get("priceCurrency") != "AUD"
                or str(offer.get("price")) != price[1:]):
            price = None
            problems.append("Unverified RRP")
    pages = info.get("Pages")
    if pages and (not re.fullmatch(r"[1-9][0-9]*", pages) or str(book.get("numberOfPages")) != pages):
        pages = None
        problems.append("Unverified page count")
    if not info.get("Imprint"):
        problems.append("Unknown imprint")
    authors = [text(s) for s in re.findall(r'<a class="c-book-details__author"[^>]*>(.*?)</a>', page, re.S)]
    if not authors or any(not name or "\ufffd" in name for name in authors):
        problems.append("Unverified author list")
        authors = []
    subtitles = re.findall(r'<p class="c-book-details__subtitle">(.*?)</p>', page, re.S)
    subtitle = text(subtitles[0]) if len(subtitles) == 1 else None
    if len(subtitles) > 1 or "\ufffd" in (subtitle or ""):
        problems.append("Unverified subtitle")
        subtitle = None
    return dict(isbn=isbn, title=text(title), subtitle=subtitle or None, authors=authors,
                narrator=info.get("Narrator") or None, url=canonical, published=day,
                format=info["Format"], imprint=info.get("Imprint") or None, pages=int(pages) if pages else None,
                rrp_aud=price or None), book.get("workExample")


def related(page, isbn, examples, problems):
    cards = edition_cards(page)
    total = len(examples) if isinstance(examples, list) else None
    if total is None:
        examples = []
        problems.append("Unknown related edition count")
    if len(cards) != page.count(CARD) or ((cards or examples) and len(cards) != len(examples) + 1):
        problems.append("Edition links and structured list differ")
    counts = Counter(path[-13:] for path, card in cards)
    if cards and counts[isbn] != 1:
        problems.append("Selected ISBN missing or repeated in edition list")
    rows, skipped = [], []
    for pos, (path, card) in enumerate(cards, 1):
        try:
            match = re.fullmatch(PATH, path)
            if not match or not valid(match[1]) or counts[match[1]] != 1:
                raise ValueError("Missing or duplicate edition ISBN")
            other = match[1]
            if other == isbn:
                continue
            label, = re.findall(r'<div class="c-editions__format">(.*?)</div>', card, re.S)
            stamp, = re.findall(r'<div class="c-editions__format-date">(.*?)</div>', card, re.S)
            stamp = text(stamp).replace(" Sept ", " Sep ")
            try:
                day = datetime.strptime(stamp, "%d %b %Y").date()
            except ValueError:
                day = datetime.strptime(stamp, "%d %B %Y").date()
            matches = [e for e in examples if isinstance(e, dict) and e.get("isbn") == other]
            if len(matches) != 1:
                raise ValueError("Missing or duplicate structured ISBN")
            example = matches[0]
            if (example["url"] != ROOT + path or example["datePublished"] != day.isoformat()
                    or not text(label) or "\ufffd" in label):
                raise ValueError("Unverified edition date, format or link")
            rows.append(dict(isbn=other, url=ROOT + path, format=text(label), published=day.isoformat()))
        except (ValueError, KeyError) as exc:
            name = path[-13:] if path and valid(path[-13:]) else f"Edition card {pos}"
            skipped.append(dict(position=pos, name=name, reason=str(exc)))
    # Each card accounts for at most one structured entry, even on duplicate ISBNs.
    unnamed = [entry for entry in skipped if entry["name"].startswith("Edition card ")]
    for pos, example in enumerate(examples, 1):
        other = example.get("isbn") if isinstance(example, dict) else None
        if not isinstance(other, str) or not valid(other):
            continue
        if other == isbn:
            skipped.append(dict(position=pos, name=other, reason="Selected ISBN repeated as a related edition"))
        elif counts[other]:
            counts[other] -= 1
        else:
            if unnamed:
                # Count a broken link once. Do not assign an ISBN by card order.
                unnamed.pop()
                problems.append(f"Unmatched structured ISBN {other}")
                continue
            skipped.append(dict(position=pos, name=other, reason="No matching edition link for structured ISBN"))
    # Invalid structured entries may also have no readable card. A card already
    # counted as skipped can account for one such entry.
    for pos, example in enumerate(examples, 1):
        if len(rows) + len(skipped) >= len(examples):
            break
        other = example.get("isbn") if isinstance(example, dict) else None
        if not isinstance(other, str) or not valid(other):
            skipped.append(dict(position=pos, name=f"Structured edition {pos}", reason="Missing or invalid ISBN"))
    return rows, skipped, total


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("isbn", help="ISBN-13, optional spaces and hyphens")
    parser.add_argument("--json", action="store_true")
    url = BOOKS
    try:
        args = parser.parse_args(argv)
        isbn = plain(args.isbn).replace(" ", "")
        if not valid(isbn):
            raise InputError("Supply a valid ISBN-13 starting 978 or 979")
        url += isbn
        page, url = resolve(fetch(url), isbn)
        problems = []
        row, examples = selected(page, url, isbn, problems)
        editions, skipped, total = related(page, isbn, examples, problems)
        row["other_editions"] = editions
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=row["published"])
        meta.update(total=1, returned=1, paging_complete=True, partial=bool(problems or skipped),
                    issues=problems, other_editions_listed=total, other_editions_returned=len(editions),
                    skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        if total == 0 and not editions and not skipped and not problems:
            meta["warning"] += " No other editions listed."
        return result_envelope([row], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            try:
                reply = nzfetch.error_reply(exc)
            except (OSError, HTTPException):
                reply = b""
            if (getattr(exc.__cause__, "url", None) == url
                    and b"<title>404 - Penguin Books Australia</title>" in reply
                    and b'<h1 class="banner__title">404</h1>' in reply and b"</html>" in reply):
                return error_envelope(2, "No Penguin page for this edition", provenance(url, OWNER))
            return error_envelope(5, "Unverified Penguin HTTP 404. Edition unknown", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify Penguin edition: {exc}", provenance(url, OWNER))


def main(argv):
    data = query(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        row, = data["results"]
        print(row["title"], ", ".join(row["authors"]) or "Authors unknown", row["isbn"], sep=" | ")
        if row["subtitle"]:
            print(row["subtitle"])
        if row["narrator"]:
            print("Narrator", row["narrator"])
        print(row["published"], row["format"], row["imprint"] or "Imprint unknown",
              "pages", row["pages"] or "unknown", "AUD RRP", row["rrp_aud"] or "unknown")
        print(m["warning"])
        total = m["other_editions_listed"]
        print("Other editions |", m["other_editions_returned"], "of", total if total is not None else "unknown")
        if m["partial"]:
            print("Partial", m["issues"], "skipped", m["skipped_count"], m["skipped"])
        for e in row["other_editions"]:
            print(e["isbn"], e["format"], e["published"], e["url"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
