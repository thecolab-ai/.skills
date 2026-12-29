#!/usr/bin/env python3
"""Search Auckland water and wastewater projects or read one project header."""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch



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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def folded(value):
    return plain(value)


HOST = "www.watercare.co.nz"
PATH = "/home/projects-and-updates/projects-around-auckland"
ROOT = "https://" + HOST + PATH
LICENCE = "© Watercare Services Limited. Personal, informational or non-commercial use with acknowledgment."


class PaginationCheck(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in ("link", "a", "area"):
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    raise ValueError("Unexpected next page")


def content(page, directory_page=False):
    page = re.sub(r"<!--.*?-->|<(script|style|svg|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    headings = re.findall(r"<(title|h1)\b[^>]*>(.*?)(?:</\1>|\Z)", page, re.I | re.S)
    if (any(re.search(r"\b(?:service unavailable|temporarily unavailable|under maintenance)\b",
                      plain(re.sub(r"<[^>]*>", " ", heading))) for _, heading in headings)
            or re.search(r"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh\b", page, re.I)):
        raise ValueError("Source unavailable or redirecting")
    if page.count("</html>") != 1 or (not directory_page and "\ufffd" in page):
        raise ValueError("Incomplete page")
    pagination = PaginationCheck()
    pagination.feed(page)
    pagination.close()
    body, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    return body


def card_fields(card, desktop):
    slug, = re.findall(r'<a href="' + PATH + r'/([\w-]+)"', card)
    # Mobile cards wrap both paragraphs in the project link.
    fields = card if desktop else card.partition("</a>")[0]
    title, summary = [text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", fields, re.S)]
    expected = f"{title} {summary}" + (" Learn more" if desktop else "")
    if (not title or not summary or text(card) != expected or "\ufffd" in card
            or card.count("<a ") != 1 or card.count("</a>") != 1):
        raise ValueError("Incomplete project card")
    return slug, title, summary


def directory(page, skipped=None):
    body = content(page, directory_page=True)
    listing, = re.findall(r">Projects around Auckland\s*</h2>(.*)", body, re.S)
    # Pair by position before reading fields. A damaged card must not shift later pairs.
    prefix, *cards = re.split(r'(?=<(?:div|a)\b[^>]* class="card )', listing)
    n = len(cards) // 2
    if (not n or len(cards) != 2 * n or text(prefix)
            or not all(c.startswith("<div ") for c in cards[:n])
            or not all(c.startswith("<a ") for c in cards[n:])
            or listing.count("<a ") > 2 * n or listing.count("</a>") > 2 * n
            or re.search(r"\b(load more|next page|show more|service unavailable)\b", text(listing), re.I)):
        raise ValueError("Changed project list")
    rows = []
    slug_pattern = r'href="' + PATH + r'/([\w-]+)"'
    counts = Counter(re.findall(slug_pattern, listing))
    for i, (desktop, mobile) in enumerate(zip(cards[:n], cards[n:]), 1):
        try:
            fields = card_fields(desktop, True)
            if fields != card_fields(mobile, False) or counts[fields[0]] != 2:
                raise ValueError("Project views disagree")
        except ValueError:
            names = re.findall(slug_pattern, desktop + mobile)
            if skipped is not None:
                skipped.append(f"card {i} (" + ", ".join(dict.fromkeys(names or ["unknown slug"])) + ")")
            continue
        slug, title, summary = fields
        rows.append(dict(title=title, summary=summary, slug=slug, url=f"{ROOT}/{slug}"))
    if not rows:
        raise ValueError("No verifiable project pairs")
    return rows


def documents(body):
    """Report public PDF links only. Never fetch the linked files."""
    links = {}
    sections = []
    # Some summaries contain the PDF list itself after the heading.
    boundary = r"(<details\b[^>]*>|<summary\b[^>]*>.*?(?=<a\b|</summary>)|</details>)"
    for part in re.split(boundary, body, flags=re.S):
        if part.startswith("<details"):
            sections.append(None)
        elif part.startswith("<summary") and sections:
            sections[-1] = text(part) or None
        elif part == "</details>":
            if sections:
                sections.pop()
        else:
            section = sections[-1] if sections else None
            for href, label in re.findall(r'<a\b[^>]*\shref="([^"]+)"[^>]*>(.*?)</a>', part, re.S):
                if re.fullmatch(r"https://assets\.watercare\.co\.nz/media/[\w.%-]+\.pdf", href, re.I) and text(label):
                    links.setdefault(href, dict(label=text(label), url=href, section=section))
    return list(links.values())


def detail(page, row, include_documents=False):
    body = content(page)
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
    if not titles or folded(text(titles[0])) != folded(row["title"]):
        raise ValueError("Project mismatch")
    pairs = re.findall(r'<p class="typography-body-4 [^"]*">([^<]+)</p>\s*'
                       r'<p class="typography-title-4 [^"]*">(.*?)</p>', body, re.S)
    if [label for label, _ in pairs] != ["Duration", "Location", "Status"]:
        raise ValueError("Missing or changed labels")
    duration, location, stage = [text(v) for _, v in pairs]
    header = f"Duration {duration} Location {location} Status {stage}".rstrip()
    if not duration or not location or header not in text(body):
        raise ValueError("Missing header")
    headings = [text(x) for x in re.findall(r"<h[123]\b[^>]*>(.*?)</h[123]>", body, re.S)]
    links = documents(body)
    result = dict(row, duration=duration, location=location, project_status=stage or None,
                  headings=list(dict.fromkeys(filter(None, headings[1:]))), document_count=len(links))
    if include_documents:
        result["documents"] = links
    return result


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def fetch(url):
    return fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=3_000_000)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "project"])
    parser.add_argument("query", nargs="?", help="words together in title or summary, or exact slug for project")
    parser.add_argument("--documents", action="store_true", help="include Watercare PDF links for one project")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    skipped = []

    def meta():
        info = provenance(url, "Watercare Services Limited", licence=LICENCE)
        info.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return info

    try:
        args = parser.parse_args(argv)
        if args.documents and args.command != "project":
            raise InputError("Use --documents with a project slug")
        query = (args.query or "").strip()
        if (args.query is not None and not folded(query)) or (args.command == "project" and not query):
            raise InputError("Supply search text or a project slug from search")
        rows = directory(fetch(ROOT), skipped)
        if args.command == "project":
            match = next((r for r in rows if query == r["slug"]), None)
            if not match and skipped:
                raise ValueError("Incomplete directory")
            if not match:
                raise InputError("Unknown slug. Copy the exact slug from search.")
            url = match["url"]
            selected = [detail(fetch(url), match, args.documents)]
        else:
            selected = [r for r in rows if any(folded(query) in folded(r[k]) for k in ("title", "summary"))]
            if not selected and skipped:
                raise ValueError("Incomplete directory")
            if not selected:
                raise InputError("No matching title or summary. Local works unknown.")
        warning = ("Undated listings may be stale. Current stage and completion are unknown. "
                   "Header labels can conflict with updates in the body. Check the linked project page.")
        if skipped:
            warning += f" Skipped {len(skipped)} incomplete or inconsistent projects: " + ", ".join(skipped)
        return result_envelope(selected, dict(meta(), directory=ROOT, total=len(selected), listed=len(rows) + len(skipped),
                                              latest_data=None, timezone="Pacific/Auckland",
                                              paging_complete=True, warning=warning))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        message = "Cannot verify Watercare directory or project header. Check the source."
        if skipped:
            message += f" Skipped {len(skipped)}: " + ", ".join(skipped)
        return error_envelope(6, message, meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{source_url} | retrieved {retrieved_at} | {total} of {listed} projects | {timezone}".format(**info))
        print(info["licence"], info["warning"], sep="\n")
        for row in result["results"]:
            print("{title} | {slug}\n{summary}\n{url}".format(**row))
            if "duration" in row:
                stage = row["project_status"] or "unknown"
                print(f"{row['location']} | {row['duration']} | header status {stage}")
                print("Page headings", *row["headings"], sep=" | ")
                if row["document_count"] and "documents" not in row:
                    print(f"{row['document_count']} PDF links available with --documents")
                for doc in row.get("documents", []):
                    print(doc["section"] or "PDF", doc["label"], doc["url"], sep=" | ")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
