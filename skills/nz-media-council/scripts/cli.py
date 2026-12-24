#!/usr/bin/env python3
"""Read NZ Media Council ruling index pages or a structured ruling header."""
import unicodedata
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

OWNER = "New Zealand Media Council"
HOST = "www.mediacouncil.org.nz"
URL = "https://www.mediacouncil.org.nz/rulings/"
SLUG = r"[a-z0-9][a-z0-9-]{0,400}"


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


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def lines(raw):
    return [s for part in re.split("<br */?>", raw) if (s := clean(part))]


def archive(page, requested, query):
    links = re.findall(r'<a class="button([^"]*)" href="/rulings/(?:\?index=(\d+))?">(\d+)</a>', page)
    pages = [int(n) for _, _, n in links]
    count = len(pages) // 2
    if (not count or pages != list(range(count)) * 2
            or any(int(offset or 0) != int(n) * 100 for _, offset, n in links)):
        raise ValueError("Missing or unexpected archive pagination")
    if requested >= count:
        raise Invalid(f"Page must be between 0 and {count - 1}")
    if [int(n) for css, _, n in links if "current" in css.split()] != [requested, requested]:
        raise ValueError("Archive returned a different page")
    content, = re.findall(r'<ul class="rulings__list">(.*?)</ul>', page, re.S)
    blocks = re.findall("<li>(.*?)</li>", content, re.S)
    if not blocks or len(blocks) != content.count("<li"):
        raise ValueError("Changed archive structure")
    complete = requested == count - 1
    total = len(blocks) - 1  # Exclude the column headings.
    if total > 100 or (not total and count != 1) or (not complete and total != 100):
        raise ValueError("Unexpected number of rulings")
    if complete:
        empty_page.no_next_page(page)
    if not total:
        empty_page.check(page, notice="Case Number")
    rows, skipped = [], []
    for i, block in enumerate(blocks):
        columns = re.findall(r'<p class="rulings__title [^"]+">(.*?)</p>', block, re.S)
        if i == 0:
            if [clean(c) for c in columns] != ["Case Number", "Ruling Name", "Council Meeting", "Principle"]:
                raise ValueError("Changed archive columns")
            continue
        if len(columns) != 4:
            skipped.append(f"row {i}")
            continue
        number, name, meeting, principles = columns
        number, name = clean(number), clean(name)
        anchors = re.findall(r'<a\b([^>]*)>', block)
        if not number or not name or len(anchors) > 1:
            skipped.append(f"row {i}")
            continue
        attrs = anchors[0] if anchors else ""
        case = re.search(r'\stitle="([^"]*)"', attrs)
        if case and html.unescape(case[1]).strip() != number:
            skipped.append(f"row {i} (case {number})")
            continue
        link = re.search(r'\shref="([^"]*)"', attrs)
        href = link[1] if link else ""
        match = re.fullmatch(r"/rulings/(" + SLUG + r")/", href)
        slug = match[1] if match else None
        url = URL + slug + "/" if slug else None
        if re.fullmatch(r"/media/website_posts/[0-9]+/[a-zA-Z0-9_.-]+[.]docx", href):
            url = "https://" + HOST + href
        rows.append(dict(case_number=number, title=name, meeting_label=clean(meeting) or None,
                         principles=lines(principles), slug=slug, url=url))
    if total and not rows:
        raise ValueError("No readable archive rows")
    warning = ("One archive page only. Meeting labels may be incomplete. "
               "Listed principles do not establish breaches. Index update date unknown.")
    links = [r["url"] for r in rows if r["url"]]
    if len(links) < len(rows):
        warning += " A null URL means no supported ruling link was found."
    if len(set(links)) < len(links):
        warning += " A link is shared by multiple rows. Check the case number before using a decision."
    if skipped:
        warning += f" Partial page. Skipped {len(skipped)} unreadable rows: " + ", ".join(skipped)
    results = rows
    if not total:
        warning += " The source lists no rulings."
    if query and rows:
        term = plain(query)
        results = [r for r in rows if query.casefold() in r["case_number"].casefold()
                   or term in plain(" ".join([r["title"], *r["principles"]]))]
        if not results and skipped:
            raise ValueError("Cannot confirm no match. " + warning)
        if not results:
            raise Invalid(f"No match on page {requested} of 0–{count - 1}. Other pages were not searched.")
    return results, dict(page=requested, pages=count, page_total=total, total=None, paging_complete=complete,
                         next_page=None if complete else requested + 1,
                         partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), warning=warning)


def detail(page, url):
    if 'id="rulings-details"' not in page:
        raise ValueError(f"No structured ruling header. Read {url}")
    if f'<link rel="canonical" href="{url}"' not in page:
        raise ValueError("Ruling link mismatch")
    title, = re.findall(r'<div id="rulings-details">\s*<h1>(.*?)</h1>', page, re.S)
    section = re.search(r'<div class="rulings-hero">(.*?)</div>', page, re.S)
    if not section:
        raise ValueError("No structured ruling header. Read the original ruling.")
    fields = {}
    for key, value in re.findall(r"<span>([^<>]+):</span>\s*<span>(.*?)</span>", section[1], re.S):
        if key in fields:
            raise ValueError("Duplicate header label")
        fields[key] = lines(value)
    if len(fields) != section[1].count("<p") or not clean(title):
        raise ValueError("Changed ruling header")
    known = {"Case Number", "Council Meeting", "Decision", "Publication", "Principle", "Ruling Categories"}
    if fields.keys() - known or len(fields.get("Case Number", [])) != 1:
        raise ValueError("Unexpected ruling labels or missing case number")
    number, = fields["Case Number"]
    meeting, = fields.get("Council Meeting") or [None]
    decision, = fields.get("Decision") or [None]
    return dict(title=clean(title), case_number=number, meeting_label=meeting, decision_label=decision,
                publications=fields.get("Publication", []), principles=fields.get("Principle", []),
                categories=fields.get("Ruling Categories", []), url=url)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    index = commands.add_parser("list", allow_abbrev=False)
    index.add_argument("--page", type=int, default=0, help="Council archive page number, starting at 0")
    index.add_argument("--query", help="Case number, title or principle substring on this page only")
    show = commands.add_parser("show", allow_abbrev=False)
    show.add_argument("slug")
    for sub in (index, show):
        sub.add_argument("--json", action="store_true")
    url = URL
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            if not 0 <= args.page <= 999 or (args.query is not None and not plain(args.query)):
                raise Invalid("Use a non-negative page up to 999 and nonempty search terms")
            if args.page:
                url += f"?index={100 * args.page}"
        else:
            if not re.fullmatch(SLUG, args.slug):
                raise Invalid("Use a ruling slug from list")
            url += args.slug + "/"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True)
        page = raw.decode("utf-8")
        if final != url or "</html>" not in page:
            raise ValueError("Unexpected redirect or incomplete page")
        if args.command == "list":
            results, info = archive(page, args.page, args.query.strip() if args.query else None)
        else:
            results = [detail(page, url)]
            info = dict(total=1, paging_complete=True, warning="Header label only. Check the full ruling for "
                        "individual findings and qualifications. Nulls and empty lists mean unknown. Update date unknown.")
        meta = provenance(url, OWNER, licence="Copyright New Zealand Media Council")
        meta.update(**info, returned=len(results), timezone="Pacific/Auckland")
        return result_envelope(results, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Media Council ruling data: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["warning"])
        if "page" in meta:
            print("{returned} of {page_total} on page {page} | pages {pages} | next {next_page}".format(**meta))
        for row in data["results"]:
            print(row["case_number"], row["title"], "NZ meeting", row["meeting_label"] or "unknown",
                  row["url"] or "no supported ruling link")
            print("Principles", " | ".join(row["principles"]) or "unknown")
            if "decision_label" in row:
                print("Published decision", row["decision_label"] or "unknown", " | ".join(row["publications"]) or "unknown")
                print("Categories", " | ".join(row["categories"]) or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
