#!/usr/bin/env python3
"""Read Marlborough District Council's Harbour Notices index."""
import unicodedata
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Marlborough District Council"
BASE = "https://www.marlborough.govt.nz"
URL = BASE + "/environment/harbours/harbour-notices"
NOTICE = ("Index entries only. Dates are publication times. Currency, expiry and coverage unknown. "
          "Old notices may still be listed. Excludes radio warnings. Do not use for navigation.")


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


def clean(block):
    text = " ".join(html.unescape(re.sub("<[^>]+>", " ", block)).replace("\u200b", "").split())
    if not text or "\ufffd" in text:
        raise ValueError("Missing notice text")
    return text


def listing(block, now):
    (path, title), = re.findall(r'<a href="(\?item=id:[a-z0-9]+)"> <h2 class="mc-textual-child-listing-like-item-heading">(.*?)</h2>', block)
    (raw, label), = re.findall(r'<time datetime="([^"]+)">([^<]+)</time>', block)
    summary, = re.findall(r'<p>(.*?)</p>', block)
    categories = [clean(c) for c in re.findall(r'<div class="category">(.*?)</div>', block)]
    if "Harbour Notices" not in categories:
        raise ValueError("Missing Harbour Notices category")
    posted = datetime.fromisoformat(raw)
    if (posted.tzinfo is None or posted > now or posted.utcoffset() != posted.astimezone(nztime.NZ).utcoffset()
            or datetime.strptime(label, "%d %b %Y, %I:%M %p") != posted.replace(tzinfo=None)):
        raise ValueError(f"Unverified posting time {label}")
    return dict(kind="listing", title=clean(title), posted=posted.isoformat(), summary=clean(summary), url=URL + path)


def document(block):
    (path, title), = re.findall(r'<a href="(/repository/[^"]+\.pdf)"> <span class="name">(.*?)</span>', block, re.I)
    path = html.unescape(path)
    if "\ufffd" in path:
        raise ValueError("Unreadable document link")
    return dict(kind="document", title=clean(title), posted=None, summary=None, url=BASE + path)


def list_items(content):
    pattern = r"<li>(.*?)</li>"
    blocks = re.findall(pattern, content)
    if re.sub(pattern, "", content).strip() or len(blocks) != content.count("<li"):
        raise ValueError("Incomplete harbour notice list")
    return [block.strip() for block in blocks]


def read_rows(blocks, parse_row, kind, skipped):
    rows, seen = [], set()
    for i, block in enumerate(blocks, 1):
        try:
            row = parse_row(block)
            if row["url"] in seen:
                raise ValueError("Duplicate link")
        except (ValueError, OverflowError):
            heading = re.search(r'<h2\b[^>]*>(.*?)</h2>|<span class="name">(.*?)</span>', block)
            name = html.unescape(heading[1] or heading[2] or "").strip() if heading else ""
            skipped.append(f"{kind} {i} {name}: invalid or duplicate entry")
            continue
        seen.add(row["url"])
        text = row["title"] + " " + (row["summary"] or "")
        number = re.search(r"\bHarbour Notice\s+(\d{1,4}[-\u2010-\u2015\u2212/]\d{4})\b", text, re.I)
        row["notice_number"] = number[1] if number else None
        rows.append(row)
    return rows


def search_text(text):
    # The index uses both “No.2” and “No. 2” for the same place.
    return re.sub(r"\bno\.? *(?=\d)", "no ", text)


def matches(row, query):
    text = plain(row["title"] + " " + (row["summary"] or ""))
    number = re.fullmatch(r"(?:harbour notice )?(\d{1,4})(?: | */ *)(\d{4})", query)
    if number:
        # Preserve literal references even without a label, but never find 7 inside 47.
        serial, year = number.groups()
        return bool(re.search(rf"(?<!\d){re.escape(query)}(?!\d)", text)
                    or re.fullmatch(rf"0*{int(serial)}[ /]{year}", plain(row["notice_number"])))
    return query in text or search_text(query) in search_text(text)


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


def parse(page, query, now):
    PagingGuard().check(page)
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if (page.count("</html>") != 1 or page.count("<h1>Harbour Notices</h1>") != 1
            or re.search(r"""[?&]page=\d""", page, re.I)):
        raise ValueError("Changed or incomplete harbour index")
    pager, = re.findall(r'<nav class="pagination">(.*?)</nav>', page)
    if ('<a ' in pager or clean(pager) != "Current page: 1 Next page"
            or 'class="link disabled"><span class="hide-visually">Next page</span>' not in pager):
        raise ValueError("More pages or changed notice pagination")
    index, = re.findall(r'</form> <ul>\s*(.*?)\s*</ul> <nav class="pagination">', page)
    blocks = list_items(index)
    marker = 'class="mc-textual-child-listing-like-item-heading"'
    if ((blocks and marker not in index) or page.count(marker) > len(blocks)
            or page.count('href="?item=id:') > len(blocks)):
        raise ValueError("Changed harbour listings")
    groups = re.findall(r'<div class="mc-document-links-ffa__actual">\s*(?:<div class="prebem-shim">\s*)?'
                        r'<ul>(.*?)</ul>\s*</div>', page)
    if not groups or len(groups) != page.count('class="mc-document-links-ffa__actual"'):
        raise ValueError("Changed direction or exemption links")
    links = [block for group in groups for block in list_items(group)]
    if links and not any('<span class="name">' in link for link in links):
        raise ValueError("Changed document list")
    skipped = []
    listings = read_rows(blocks, lambda block: listing(block, now), "listing", skipped)
    documents = read_rows(links, document, "document", skipped)
    rows = listings + documents
    latest = max((datetime.fromisoformat(row["posted"]) for row in listings), default=None)
    term = plain(query)
    selected = [row for row in rows if matches(row, term)]
    warnings = []
    if not listings:
        warnings.append("Coverage of dated listings unknown.")
    if not documents or any(not group.strip() for group in groups):
        warnings.append("Coverage of document links unknown.")
    if skipped:
        warnings.append(f"Entries skipped: {len(skipped)}.")
    if warnings and not selected:
        raise ValueError("No verified match in incomplete harbour index")
    if not selected:
        raise InputError("No matching index entry. Current conditions unknown.")
    meta = provenance(URL, OWNER, latest_data=latest.isoformat() if latest else None)
    meta.update(total=len(rows), listings=len(listings), documents=len(documents), returned=len(selected),
                paging_complete=True, timezone="Pacific/Auckland", warning=NOTICE,
                partial=bool(warnings), skipped=skipped, skipped_count=len(skipped))
    if warnings:
        meta["warning"] = "Partial index. " + " ".join(warnings) + " " + NOTICE
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="title or summary substring, or notice number (e.g. 07/2025)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise InputError("Use a nonblank search term")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.marlborough.govt.nz"}, timeout=12,
                                             max_bytes=600000, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected source page redirect")
        page = body.decode("utf-8", "replace")
        data = parse(page, (args.search or "").strip(), nztime.now())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify index: {exc}"
        if code == 4:
            message += ". Marlborough can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"© {OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(meta["returned"], "of", meta["total"], "index entries | Pacific/Auckland |", meta["warning"])
        for skipped in meta["skipped"]:
            print(skipped)
        for row in data["results"]:
            print(row["posted"] or "Undated PDF link", row["title"], row["summary"] or "", row["url"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
