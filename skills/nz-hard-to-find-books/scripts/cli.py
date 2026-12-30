#!/usr/bin/env python3
"""Read one search page from Hard To Find Books NZ."""
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.hardtofind.co.nz"
BASE = "https://" + HOST
SEARCH = BASE + "/book/advancedsearch"
NOTE = ("NZD per online listing. The shop says online stock is in Dunedin and listings "
        "are updated daily. Update dates and current availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated source field")
    return values[0]


def clean(value):
    text = " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())
    return text if text and "\ufffd" not in text else None


def search_terms(value):
    # This catalogue distinguishes O'Brien from OBrien and Māori from Maori.
    value = unicodedata.normalize("NFKD", unescape(value))
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub("[‘’ʼʻ＇]", "'", value)
    value = re.sub('["“”„]', '', value)
    value = " ".join(re.sub("[-‐‑‒–—―−]", " ", value).split())
    return value[1:-1].strip() if value.startswith("'") and value.endswith("'") else value


def optional(pattern, block):
    found = re.findall(pattern, block, re.S)
    return clean(found[0]) if len(found) == 1 else None


def listing(block):
    code = clean(one(r'<div class="book-result-id">([^<]+)</div>', block))
    prices = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", block, flags=re.I | re.S)
    amount = one(r'<div class="book-result-price">\s*\$([0-9,]+\.\d{2})\s*</div>', prices)
    path, title = one(r'<a href="(/book/[^"]+)">\s*<h2 class="book-result-title">(.*?)</h2>', block)
    title = clean(title)
    if (not title or not code or not re.fullmatch(r"[a-zA-Z0-9/_-]+", code)
            or not re.fullmatch(r"/book/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", path)
            or path.split("/")[2] != code.replace("/", "-")
            or not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})*|\d+)\.\d{2}", amount)):
        raise ValueError("Unrecognised copy ID, link, price or title")
    # Only the unlabelled paragraph inside this card is the bookseller's description.
    description = optional(r'<p>((?:(?!</p>).)*)</p>\s*(?=<p><strong>PUBLISHER:)', block)
    return dict(copy_id=code, title=title, url=BASE + path, price_nzd=amount.replace(",", ""),
                description=description,
                subtitle=optional(r'<h3 class="book-result-subtitle">(.*?)</h3>', block),
                author=optional(r'<p class="book-result-author">(.*?)</p>', block),
                publisher_line=optional(r'<strong>PUBLISHER:(.*?)</strong>', block))


def parse(body, query, page):
    if "</html>" not in body or 'id="ftr-nav"' not in body:
        raise ValueError("Incomplete catalogue page")
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    if re.search(r"<(?:h1|title)\b[^>]*>[^<]*(?:service unavailable|internal server error|bad gateway)", body, re.I):
        raise ValueError("Catalogue outage heading")
    echo = one(r'<input data-field="q"[^>]+name="q" value="([^"]*)"', body)
    if unescape(echo) != query:
        raise ValueError("Unexpected search terms")
    blocks = body.split('id="ftr-nav"', 1)[0].split('<div class="book-result">')[1:]
    if "No books found matching the search criteria." in body:
        area, = re.findall(r'<div id="left-cont" class="page-content">(.*?)<div id="ftr-nav"', body, re.S)
        if (blocks or re.search(r"""rel\s*=\s*['"]?next\b|<a\b[^>]*[?&;](?:page|pgnum)=\d""", body, re.I)
                or re.search(r"Showing \d+ to \d+ of \d+ results?\.|maintenance|service unavailable|"
                             r"temporarily unavailable|internal server error", clean(body) or "", re.I)
                or area.count("<p>No books found matching the search criteria.</p>") != 1
                or re.search(r"maintenance|unavailable|unable to load|\berror\b|\bnext\b|[?&;](?:page|pgnum)=\d|"
                             r"Showing |book-result|/book/[a-zA-Z0-9_-]+/", area, re.I)):
            raise ValueError("Conflicting empty catalogue")
        if page > 1:
            raise Invalid(f"No copies found on page {page}")
        return [], dict(page=1, first=None, last=None, total=0, returned=0, next_page=None,
                        note="No books listed. Availability unknown. " + NOTE,
                        partial=False, skipped_count=0, skipped=[], paging_complete=True)
    first, last, total = map(int, one(r"Showing (\d+) to (\d+) of (\d+) results?\.", body))
    if last == total and re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", body, re.I):
        raise ValueError("Continuation beyond the last copy")
    if first > total:
        raise Invalid(f"No copies on page {page} of {total} results")
    if (first != (page - 1) * 20 + 1 or last != min(page * 20, total)
            or not blocks or last - first + 1 != len(blocks)):
        raise ValueError("Inconsistent page range or card count")
    id_pattern = r'<div class="book-result-id">([^<]+)</div>'
    counts = Counter(clean(code) for block in blocks for code in re.findall(id_pattern, block))
    rows, skipped = [], []
    for pos, block in enumerate(blocks, first):
        try:
            row = listing(block)
            if counts[row["copy_id"]] != 1:
                raise ValueError("Repeated copy")
            rows.append(row)
        except ValueError:
            code = optional(id_pattern, block)
            name = code or optional(r'<h2 class="book-result-title">(.*?)</h2>', block)
            skipped.append(f"result {pos} ({name or 'unknown ID'})")
    if not rows:
        raise ValueError("No verifiable listings on a nonempty page")
    return rows, dict(page=page, first=first, last=last, total=total, returned=len(rows),
                      next_page=page + 1 if last < total else None, note=NOTE,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                      paging_complete=first == 1 and last == total and not skipped)


def fetch_text(url, **kwargs):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **kwargs)
    expected, actual = urlsplit(url), urlsplit(final)
    requested = parse_qs(expected.query, keep_blank_values=True)
    received = parse_qs(actual.query, keep_blank_values=True)
    received.setdefault("page", ["1"])
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or received != requested):
        raise ValueError("Redirect changed the requested URL or filters")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="title, author or keywords")
    parser.add_argument("--literal", action="store_true", help="keep accents and punctuation in search terms")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Hard To Find Books Limited", licence="All rights reserved.")

    try:
        args = parser.parse_args(argv)
        query = " ".join(args.query.split()) if args.literal else search_terms(args.query)
        if not any(c.isalnum() for c in query) or len(query) > 120 or not 1 <= args.page <= 10000:
            raise Invalid("Supply keywords up to 120 characters and page 1 to 10000")
        url = SEARCH + "?" + urlencode(dict(q=query, page=args.page))
        body = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
        rows, info = parse(body, query, args.page)
        if query != args.query:
            info["note"] = f"Searched for {query!r}. " + info["note"]
        return result_envelope(rows, dict(meta(), **info))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify book catalogue ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Hard To Find Books • page", info["page"], "•", info["returned"], "of", info["total"],
              "• next page", info["next_page"] or "none")
        print(info["note"])
        if info["partial"]:
            print("Partial, skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for row in data["results"]:
            print(" • ".join(x for x in (row["title"], row["subtitle"], row["author"], row["publisher_line"]) if x))
            print("Copy", row["copy_id"], "NZD", row["price_nzd"], row["url"])
            if row["description"]:
                print("Seller description •", row["description"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
