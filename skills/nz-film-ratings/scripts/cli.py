#!/usr/bin/env python3
"""Read one page of NZ Classification Office title matches."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.classificationoffice.govt.nz/find-a-rating/"
PUBLISHER = "Classification Office"
PAGE_SIZE = 20


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def field(block, pattern, name, optional=False):
    matches = re.findall(pattern, block, re.S)
    if not matches and optional:
        return None
    if len(matches) != 1:
        raise ValueError(f"Expected one {name} in the rating listing")
    return clean(matches[0]) or None


def parse_record(block):
    title = field(block, r"<h3[^>]*>(.*?)</h3>", "title")
    label = field(block, r'#rating_([A-Za-z0-9_-]+)"', "label", optional=True)
    meaning = field(block, r'<p class="large">(.*?)</p>', "label wording")
    note = field(block, r'<p class="large mb-2">(.*?)</p>', "content note", optional=True)
    production = field(block, r'<p class="small">(.*?)</p>', "production", optional=True)
    if not title or block.count("<p ") != 1 + bool(note) + bool(production):
        raise ValueError("Unexpected title or rating paragraphs")
    if not label and ('bg-grey' not in block or not (meaning or note)):
        raise ValueError("Missing rating label or explanation")
    if label and not meaning:
        raise ValueError("Missing label wording")

    details = {}
    for row in re.findall(r"<tr>(.*?)</tr>", block, re.S):
        cells = [clean(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if len(cells) != 2 or not cells[0].endswith(":") or cells[0][:-1] in details:
            raise ValueError("Unexpected label table row")
        details[cells[0][:-1]] = cells[1]
    if not {"Label issued on", "Approved formats"} <= details.keys() or not details.get("Label issued by"):
        raise ValueError("Missing issue date, issuer or approved formats")
    date = details["Label issued on"]
    issued = datetime.strptime(date, "%d %B %Y").date().isoformat() if date else None
    return dict(title=title, label=label, wording=meaning, content_note=note,
                production=production, issued_on=issued, details=details)


def parse_page(document, query, page):
    # Featured editorials precede the numbered results and repeat the same titles.
    before, marker, tail = document.partition('<div data-listing=""')
    body, end, _ = tail.partition("</main>")
    if not marker or not end or "\ufffd" in body:
        raise ValueError("Missing or incomplete rating listing")
    echoed = field(before, r'<input name="search"[^>]* value="([^"]*)"', "search query")
    if echoed != query:
        raise ValueError("Search response does not match the requested title")
    total = field(before, r"<h2[^>]*>([0-9]+) Results?</h2>", "total", optional=True)
    if total is None and not clean(body.split(">", 1)[-1]) and "<h3" not in body:
        raise InputError("No numbered results returned. Rating unknown. Check title and page.")
    if not total:
        raise ValueError("Missing rating count")
    total = int(total)
    remaining = total - (page - 1) * PAGE_SIZE
    if remaining <= 0:
        raise InputError(f"Page outside the {total} listed matches")
    next_page = page + 1 if remaining > PAGE_SIZE else None
    links = re.findall(r'data-next-page="(\d+)"', body)
    if links != ([str(next_page)] if next_page else []) or body.count("data-last-page") != int(not next_page):
        raise ValueError("Paging controls disagree with the reported total")
    blocks = body.split("</table>")[:-1]
    expected = min(remaining, PAGE_SIZE)
    if any(n != expected for n in (len(blocks), body.count("rating-result-table"), body.count("<h3"))):
        raise ValueError("Incomplete page of rating results")
    return [parse_record(block) for block in blocks], total, next_page


def lookup(argv):
    parser = Parser(description=__doc__)
    search = parser.add_subparsers(required=True).add_parser("search", help="find labels by title")
    search.add_argument("title")
    search.add_argument("--page", type=int, default=1)
    search.add_argument("--json", action="store_true")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        title = " ".join(args.title.split())
        if not title or args.page < 1:
            raise InputError("Supply a title and a positive page number")
        url += "?" + urlencode({"search": title, "page": args.page})
        document = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000,
                                      allowed_hosts={"www.classificationoffice.govt.nz"})
        rows, total, following = parse_page(document, title, args.page)
        meta = provenance(url, PUBLISHER)
        meta.update(total=total, returned=len(rows), page=args.page, next_page=following,
                    complete=len(rows) == total)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, PUBLISHER))


def main(argv):
    payload = lookup(argv)
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['publisher']} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} | {meta['returned']} of {meta['total']} | next {meta['next_page'] or 'none'}")
        for row in payload["results"]:
            print(f"\n{row['title']} ({row['production'] or 'production unknown'})")
            print(f"{row['label'] or 'No label shown'}  {row['wording'] or ''}")
            print(f"Content note: {row['content_note'] or 'not shown'}")
            for key, value in row["details"].items():
                print(f"  {key}: {value or 'not shown'}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
