#!/usr/bin/env python3
"""Read Marlborough District Council's A-Z recycling and waste directory."""
import unicodedata
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.marlborough.govt.nz"
URL = "https://www.marlborough.govt.nz/services/recycling-and-waste/a-z-recycling-and-waste-directory"
OWNER = "Marlborough District Council"
LICENCE = "© Marlborough District Council. Reuse restricted. https://www.marlborough.govt.nz/terms-and-conditions-of-use"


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).replace("\u200b", "").split())


def singular(word):
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("xes", "ches", "shes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def heading_matches(query, heading):
    heading = plain(heading)
    if query in heading:
        return True
    # Keep the number attached to the plastics category, even for shorthand.
    code = re.fullmatch(r"(?:plastics? )?(?:#|no\.?|number)? *([1-7])(?: plastics?)?", query)
    if code and ("plastic" in query or query.startswith("#")):
        return heading == f"plastics number {code[1]}"
    # Grouped headings such as “Milk, juice, stock and yoghurt cartons”.
    words = query.split()
    tokens = {singular(word) for word in re.findall(r"\w+", heading)}
    return all(singular(word) in tokens for word in words)


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(key == "rel" and value and "next" in value.casefold().split() for key, value in attrs):
            raise ValueError("Unexpected pagination")

    def check(self, page):
        try:
            self.feed(page)
            self.close()
        except AssertionError as exc:
            raise ValueError("Malformed HTML declaration") from exc


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    PagingGuard().check(page)
    article = re.search(r'<article\b[^>]*>(.*?)</article>', page, re.S)
    if (not article or page.count("<article") != 1 or page.count("</html>") != 1
            or "<h1>A-Z Recycling and waste directory</h1>" not in article[1]):
        raise ValueError("Missing or incomplete Marlborough directory")
    body = article[1]
    if re.search(r"""[?&]page=\d|class="[^"]*pagination""", page, re.I):
        raise ValueError("Unexpected pagination in the A-Z directory")
    sections = body.split('<section class="mc-accordion__section">')[1:]
    items, skipped = [], []
    seen = set()
    missing_ends = 0
    for i, chunk in enumerate(sections, 1):
        block, end, _ = chunk.partition("</section>")
        title = re.search(r'heading-text">(.*?)</span>', block, re.S)
        name = clean(title[1]) if title else ""
        anchor = re.search(r'hash-link-target" id="([a-z0-9-]+)"', block)
        content = block.partition('mc-accordion__content-inner">')[2]
        if not end:
            missing_ends += 1
        if (not end or not name or not anchor or "\ufffd" in html.unescape(block) or not re.search(r"<p\b", content)
                or len(re.findall(r"<p\b", content)) != content.count("</p>")
                or content.count("<li>") != content.count("</li>")):
            skipped.append(f"{name or f'entry {i}'}: incomplete or unreadable entry")
            continue
        if anchor[1] in seen:
            skipped.append(f"{name}: duplicate directory anchor")
            continue
        lines = [clean(part) for part in re.split(r"</(?:p|li|div)>|<br\s*/?>", content)]
        paragraphs = [line for line in lines if line]
        if not paragraphs or (len(paragraphs) == 1 and "<strong>" in content):
            skipped.append(f"{name}: missing instructions")
            continue
        links = []
        try:
            for href in re.findall(r'<a\b[^>]*href="([^"]+)"', content):
                href = html.unescape(href)
                if href.startswith(("http://", "https://", "/")):
                    # Check before joining. A bare https:// resolves back to the directory.
                    if not href.startswith("/") or href.startswith("//"):
                        target = urlsplit(href)
                        if not target.hostname or any(c.isspace() for c in target.netloc):
                            raise ValueError("Invalid host")
                        _ = target.port  # Raises ValueError for malformed or out-of-range ports.
                    links.append(urljoin(URL, href))
        except ValueError:
            skipped.append(f"{name}: invalid web link")
            continue
        seen.add(anchor[1])
        items.append(dict(item=name, paragraphs=paragraphs, links=links, source_url=URL + "#" + anchor[1]))
    if not items:
        raise ValueError("No readable directory entries")
    if (len(re.findall(r"<section\b", body)) != body.count("</section>") + missing_ends
            or any(body.count(marker) > len(sections) for marker in
                   ("mc-accordion__heading-text", "mc-accordion__hash-link-target", "mc-accordion__content-inner"))):
        raise ValueError("Directory structure changed. Entry count uncertain.")
    return items, skipped


def fetch():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=2000000,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Unexpected source page redirect")
    return parse(body.decode("utf-8", "replace"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    names = sub.add_parser("items", help="List all item headings")
    lookup = sub.add_parser("lookup", help="Search item headings by substring or words")
    lookup.add_argument("query")
    lookup.add_argument("--include-text", action="store_true", help="Also find the phrase in entry paragraphs")
    for command in (names, lookup):
        command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain(getattr(args, "query", ""))
        if args.command == "lookup" and not query:
            raise InputError("Supply part of an item name")
        items, skipped = fetch()
        if args.command == "items":
            results = [dict(item=row["item"], source_url=row["source_url"]) for row in items]
        else:
            results = []
            phrase = re.compile(rf"(?<!\w){re.escape(query)}(?!\w)")
            for row in items:
                if heading_matches(query, row["item"]):
                    results.append(dict(row, match="heading") if args.include_text else row)
                elif args.include_text and any(phrase.search(plain(p)) for p in row["paragraphs"]):
                    results.append(dict(row, match="paragraph"))
        if not results and skipped:
            raise ValueError("No verified match in an incomplete recycling directory")
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(data_date=None, returned=len(results), parsed=len(items), partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped), paging_complete=True)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) or "405" in str(exc) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        print(f"{LICENCE}\n{URL}\nUndated directory retrieved {meta['retrieved_at']}")
        print(f"{len(results)} matches among {len(items)} parsed items")
        if skipped:
            print(f"Partial results, skipped {len(skipped)}", *skipped, sep="\n")
        for row in results:
            print(row["item"], row["source_url"])
            if row.get("match") == "paragraph":
                print("Mention in entry text only")
            if "paragraphs" in row:
                print(*row["paragraphs"], *row["links"], sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
