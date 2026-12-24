#!/usr/bin/env python3
"""Find Massey scholarship pages and read a single award overview."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.massey.ac.nz"
MAP = "https://www.massey.ac.nz/cms_sitemap.xml"
ROOT = "https://www.massey.ac.nz/study/scholarships-and-awards/"
OWNER = "Massey University"
LICENCE = "© Massey University. All rights reserved. https://www.massey.ac.nz/about/disclaimer/"
HTTP = dict(allowed_hosts={HOST}, timeout=18, max_bytes=3000000)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    value = unicodedata.normalize("NFD", text.casefold()).replace("\u0304", "")
    return " ".join(value.replace("-", " ").split())


def index(xml):
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError("Incomplete sitemap") from exc
    if not root.tag.endswith("}urlset") or any(not node.tag.endswith("}url") for node in root):
        raise ValueError("Unexpected sitemap or additional pages")
    rows, skipped = [], []
    seen = set()
    for i, node in enumerate(root, 1):
        link = node.findtext("{*}loc")
        if not link:
            skipped.append(f"sitemap entry {i}: missing URL")
            continue
        if not link.startswith(ROOT) or link in (ROOT, ROOT + "scholarship-applications-advice-and-guidance/"):
            continue
        slug = unquote(link[len(ROOT):].removesuffix("/"))
        if (not re.fullmatch(r"[a-z0-9%-]+/", link[len(ROOT):], re.I)
                or not re.fullmatch(r"[^\W_]+(?:-+[^\W_]+)*", slug) or slug in seen):
            skipped.append(f"sitemap entry {i}: unexpected or repeated award URL")
            continue
        seen.add(slug)
        modified = node.findtext("{*}lastmod")
        if modified:
            try:
                date.fromisoformat(modified)
            except ValueError:
                modified = None
                skipped.append(f"{slug}: unreadable page date")
        rows.append(dict(slug=slug, source_url=link, page_modified=modified))
    if not rows:
        raise ValueError("No verifiable award links in sitemap")
    return rows, skipped


def overview(page, record):
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    section = re.search(r'<div class="scholarship__overview">(.*?)<div class="scholarship__main">(.*?)<h2', page, re.S)
    if (not title or not clean(title[1]) or not section or "</html>" not in page
            or f'content="{record["source_url"]}" property="og:url"' not in page
            or re.search(r'rel=["\x27]next', page, re.I)):
        raise ValueError("Incomplete or unexpected award page")
    block = section[1]
    if "�" in block or re.search(r"<(?:del|strike|s)\b|line-through", block, re.I):
        raise ValueError("Damaged or struck award facts")
    labels = re.findall(r"<strong>([^<]+):</strong>(.*?)</div>", block, re.S)
    fields = {clean(key): clean(value) or None for key, value in labels}
    if (len(labels) != len(fields) or len(labels) != block.count("scholarship__overview-item") + 1
            or not fields.get("Status") or "Scholarship overview" not in block):
        raise ValueError("Missing or repeated award headings")
    notes = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", section[2], re.S) if clean(p)]
    warnings = []
    dates = []
    for key in ("Applications open", "Closing date"):
        try:
            dates.append(datetime.strptime(fields.get(key) or "", "%d %B %Y").date())
        except ValueError:
            warnings.append(f"{key} unknown or non-standard")
            dates.append(None)
    start, end = dates
    today = nztime.now().date()
    if start and end and start > end:
        warnings.append("Opening follows closing date")
    if end and end < today:
        warnings.append("Published closing date has passed")
    if start and start > today and fields["Status"].casefold() == "open":
        warnings.append("Open label precedes published start")
    if start and end and start <= today <= end and fields["Status"].casefold() == "closed":
        warnings.append("Closed label within published date range")
    if not fields.get("Value"):
        warnings.append("Value not listed in overview")
    result = dict(record, title=clean(title[1]), overview=fields, introductory_notes=notes,
                  opens=start.isoformat() if start else None, closes=end.isoformat() if end else None)
    return result, warnings


def render(meta, results):
    print(f"{LICENCE}\n{meta['source_url']} retrieved {meta['retrieved_at']}")
    print(f"{len(results)} matches among {meta['indexed']} indexed pages")
    if meta["partial"]:
        print("Partial results", *meta["skipped"], *meta["warnings"], sep="\n")
    for row in results:
        print(row["slug"], row["source_url"], "page modified", row["page_modified"] or "unknown")
        if "title" in row:
            print(row["title"], "(published overview only, availability unverified)")
            for label, value in row["overview"].items():
                print(label, value or "unknown", sep=" | ")
            for note in row["introductory_notes"]:
                print(note)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Find pages by URL words, or list all")
    search.add_argument("query", nargs="?")
    award = commands.add_parser("award", help="Read one page from the index")
    award.add_argument("slug")
    for child in (search, award):
        child.add_argument("--json", action="store_true")
    url = MAP
    try:
        args = parser.parse_args(argv)
        if args.command == "search" and args.query is not None and not fold(args.query):
            raise InputError("Supply search words or omit query")
        if args.command == "award" and not re.fullmatch(r"[^\W_]+(?:-+[^\W_]+)*", args.slug):
            raise InputError("Use a slug from search")
        entries, skipped = index(nzfetch.fetch_text(MAP, **HTTP))
        warnings = []
        if args.command == "search":
            terms = fold(args.query or "").split()
            results = [r for r in entries if all(t in fold(r["slug"]) for t in terms)]
        else:
            match = next((r for r in entries if r["slug"] == args.slug), None)
            if not match:
                if skipped:
                    raise ValueError("Cannot verify award in incomplete index")
                raise InputError("Unknown award. Use a slug from search.")
            url = match["source_url"]
            row, warnings = overview(nzfetch.fetch_text(url, **HTTP), match)
            results = [row]
        meta = provenance(url, OWNER, licence=LICENCE)
        if args.command == "award" and row["page_modified"]:
            meta["latest_data"] = row["page_modified"]
        meta.update(index_url=MAP, indexed=len(entries), returned=len(results), skipped=skipped,
                    skipped_count=len(skipped), warnings=warnings, partial=bool(skipped or warnings),
                    paging_complete=True, timezone="Pacific/Auckland")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not str(exc).startswith("invalid JSON"):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        render(meta, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
