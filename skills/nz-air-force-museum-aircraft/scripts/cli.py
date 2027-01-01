#!/usr/bin/env python3
"""Canonical Python CLI for nz-air-force-museum-aircraft."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import unicodedata
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE_URL = "https://airforcemuseum.co.nz/aircraft/"
PUBLISHER = "Air Force Museum of New Zealand"
LICENCE = "Air Force Museum of New Zealand and third parties. Permission required to reproduce material unless otherwise stated."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HOST = "airforcemuseum.co.nz"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,199}")
NOTE = ("Page modification time only. Currency of individual records and current viewing access unknown. "
        "Only the profile specifications can confirm a listed serial or display identity.")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def contents(page, url):
    canonical = re.findall(r'<link rel="canonical" href="([^"]*)"', page)
    og_urls = re.findall(r'<meta property="og:url" content="([^"]*)"', page)
    if canonical not in ([], [url]) or og_urls not in ([], [url]):
        raise ValueError("Conflicting museum page identity")
    if not canonical and (url == SOURCE_URL or not og_urls):
        raise ValueError("Missing museum page identity")
    if "</html>" not in page or (url != SOURCE_URL and "\ufffd" in page):
        raise ValueError("Unexpected or incomplete museum response")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    changed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if changed.tzinfo is None or changed > datetime.now(timezone.utc):
        raise ValueError("Invalid museum modification time")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    title, = re.findall(r"<h1>(.*?)</h1>", main, re.S)
    if not clean(title) or "\ufffd" in clean(title):
        raise ValueError("Unreadable museum heading")
    if re.search(r"""\srel\s*=\s*['"]?next\b|[?&]page=""", page, re.I) or re.search(r'load more|next page|/page/\d+', main, re.I):
        raise ValueError("Unexpected heading or pagination")
    return main, clean(title), stamp


def catalogue(main, query):
    cards = re.findall(r'<a (?=[^>]*class="hp-card")([^>]*)>(.*?)</a>', main, re.S)
    if (not cards or len(cards) != main.count('class="hp-card"')
            or len(cards) != main.count("<a ") or len(cards) != main.count("</a>")):
        raise ValueError("Missing or incomplete aircraft cards")
    rows, mentions, skipped, seen = [], [], [], set()
    damaged_descriptions = []
    for pos, (attrs, body) in enumerate(cards, 1):
        links = re.findall(r'(?:^|\s)href="([^"]+)"', attrs)
        url = links[0] if len(links) == 1 else ""
        slug = url.removeprefix(SOURCE_URL).removesuffix("/")
        titles = re.findall(r"<h2>(.*?)</h2>", body, re.S)
        title = clean(titles[0]) if len(titles) == 1 else ""
        if (not SLUG.fullmatch(slug) or SOURCE_URL + slug + "/" != url or slug in seen
                or "\ufffd" in title or not fold(title)):
            skipped.append(f"card {pos}")
            continue
        seen.add(slug)
        row = dict(title=title, slug=slug, url=url)
        if query in fold(title) or query in fold(slug):
            rows.append(row)
        elif len(query) >= 3:
            # A card may mention a different aircraft. Keep these leads separate.
            paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)]
            if (len(paragraphs) != len(re.findall(r"<p\b", body))
                    or len(paragraphs) != body.count("</p>") or any("\ufffd" in p for p in paragraphs)):
                damaged_descriptions.append(f"card {pos}")
            elif any(query in fold(p) for p in paragraphs):
                mentions.append(dict(row, matched_in="card description"))
    if not seen:
        raise ValueError("No verifiable aircraft")
    if not rows:
        skipped.extend(damaged_descriptions)
    return rows or mentions, skipped, len(cards)


def profile(main, title, slug, url):
    block, = re.findall(r'<h2>Specifications</h2>\s*<div class="wtm-divider"></div>(.*?)</div>', main, re.S)
    paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", block, re.S)
    lines = [clean(piece) for p in paragraphs for piece in re.split(r"<br\s*/?>", p) if clean(piece)]
    if (not lines or "\ufffd" in clean(block) or len(paragraphs) != block.count("<p") or len(paragraphs) != block.count("</p>") or clean(block) != " ".join(lines)
            or re.search(r"<(?:s|strike|del)\b", block)):
        raise ValueError("Unrecognised specifications panel")
    return dict(title=title, slug=slug, url=url, specification_lines=lines)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True, parser_class=ArgumentParser)
    find = sub.add_parser("search", allow_abbrev=False)
    find.add_argument("query", nargs="?", help="title or slug fragment, then card description if no direct matches")
    show = sub.add_parser("show", allow_abbrev=False)
    show.add_argument("slug", help="exact profile slug from search")
    for command in (find, show):
        command.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        if args.action == "show":
            if not SLUG.fullmatch(args.slug):
                raise InputError("Supply the aircraft slug from search")
            url += args.slug + "/"
        elif args.query is not None and not fold(args.query):
            raise InputError("Search with at least one letter or digit")
        body, _, final_url = nzfetch.fetch_bytes(
            url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000, expect_json=False)
        if args.action == "show" and final_url == "https://airforcemuseum.co.nz/404-page/":
            raise InputError("Museum page not found")
        if final_url != url:
            raise ValueError("Unexpected museum redirect")
        main, title, stamp = contents(body.decode("utf-8", "replace"), url)
        skipped = []
        if args.action == "show":
            results = [profile(main, title, args.slug, url)]
            total = 1
        else:
            if title != "Aircraft":
                raise ValueError("Expected the museum aircraft index")
            results, skipped, total = catalogue(main, fold(args.query or ""))
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=stamp)
        meta.update(total=total, returned=len(results), paging_complete=True,
                    latest_data_field="article:modified_time", partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), note=NOTE)
        if not results:
            note = " Partial list, skipped " + ", ".join(skipped) if skipped else ""
            return error_envelope(6 if meta["partial"] else 2, "No verified aircraft index match." + note, meta)
        if results[0].get("matched_in"):
            meta["note"] += " Card description mentions only. These may refer to other aircraft."
        return result_envelope(results, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        if url != SOURCE_URL and isinstance(exc, nzfetch.UnexpectedReply) and exc.status == 404:
            return error_envelope(2, "Museum page not found", provenance(url, PUBLISHER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify aircraft page: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{publisher} | retrieved {retrieved_at}\n{source_url}\nPage modified {latest_data}".format(**meta))
        print("{returned} of {total} | {note}".format(**meta))
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], ", ".join(meta["skipped"]))
        for row in data["results"]:
            print("{title} | {slug} | {url}".format(**row))
            for line in row.get("specification_lines", []):
                print(line)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
