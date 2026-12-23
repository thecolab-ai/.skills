#!/usr/bin/env python3
"""Read the Otago Farmers Market category list or all vendor profiles for one tag."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "otagofarmersmarket.org.nz"
BASE = "https://" + HOST
URL = BASE + "/vendors"
OWNER = "Otago Farmers Market Trust"
NOTICE = ("Undated directory. Tags can be incomplete. Attendance, stock, prices and payment options "
          "at a particular market are unknown.")
OPTIONS = dict(allowed_hosts={HOST}, timeout=12, max_bytes=500_000)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    value = " ".join(html.unescape(raw).split())
    if not value or len(value) > 160 or not value.isprintable() or "\ufffd" in value:
        raise ValueError("Invalid directory label")
    return value


def categories(page):
    pairs = re.findall(
        r'<input type="?checkbox"? class="?vendor-tag-checkbox"? id="?tag-(\d+)"? name="?tag-\1"? value="?\1"?>'
        r'\s*<label for="?tag-\1"?>([^<]*)</label>', page)
    rows = [{"category": clean(name), "url": URL + "?tags=" + tag} for tag, name in pairs]
    if (not rows or len(rows) != page.count("vendor-tag-checkbox") or "</html>" not in page
            or len({r["category"].casefold() for r in rows}) != len(rows)
            or len({r["url"] for r in rows}) != len(rows)):
        raise ValueError("Category list missing, incomplete or duplicated")
    return rows


def vendor_page(data, path, number):
    body, paging = data["html"], data["PaginationLinks"]
    pages = paging["Total"]
    if not isinstance(body, str) or type(pages) is not int or "\ufffd" in body:
        raise ValueError("Invalid directory response")
    if pages == 0 and "No Vendor Found" in body:
        raise ValueError("No matching profiles returned. Vendor coverage is unknown.")
    if not 1 <= number <= pages <= 12 or not body.strip().endswith("</div>"):
        raise ValueError("Unexpected directory page count or incomplete page")
    active = re.findall(r'<span class="pagination--active">(\d+)</span>', body)
    prev_link = f"{path}&start={(number - 2) * 9}" if number > 1 else None
    next_link = f"{path}&start={number * 9}" if number < pages else None
    if (active != [str(number)] or paging.get("NextLink") != next_link
            or paging.get("PrevLink") != prev_link or (">Next</a>" in body) != bool(next_link)):
        raise ValueError("Unexpected page number or vendor navigation")
    cards = re.findall(r'<a class="group" href="(/vendors/[a-z0-9-]+)">(.+?)</a>', body, re.S)
    count = len(cards)
    if (not 1 <= count <= 9 or (next_link and count != 9) or count != body.count('href="/vendors/')
            or count != body.count("<h2") or count != body.count("Meet Us")):
        raise ValueError("Unexpected or incomplete vendor cards")
    rows = []
    for link, card in cards:
        title, = re.findall(r"<h2[^>]*>([^<]*)</h2>", card)
        rows.append({"vendor": clean(title), "url": BASE + link})
    return rows, pages


def lookup(category):
    rows = categories(nzfetch.fetch_text(URL, **OPTIONS))
    meta = provenance(URL, OWNER)
    if category is None:
        meta.update(kind="categories", pages=1)
    else:
        selected = [r for r in rows if r["category"].casefold() == category.strip().casefold()]
        if not selected:
            raise Invalid("Unknown category. Omit --category to list the market's labels.")
        item, = selected
        path = item["url"].removeprefix(BASE)
        pages, number, rows = None, 1, []
        while True:
            offset = f"&start={(number - 1) * 9}" if number > 1 else ""
            data = nzfetch.fetch_json(item["url"].replace("/vendors?", "/vendors/filterVendors?") + offset, **OPTIONS)
            batch, total = vendor_page(data, path, number)
            if pages is not None and total != pages:
                raise ValueError("Vendor page count changed during lookup")
            pages = total
            rows.extend(batch)
            if number == pages:
                break
            number += 1
        if len({r["url"] for r in rows}) != len(rows):
            raise ValueError("Repeated vendor profile across results")
        meta = provenance(item["url"], OWNER)
        meta.update(kind="vendors", category=item["category"], pages=pages)
    meta.update(total=len(rows), paging_complete=True, warning=NOTICE, data_date=None)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", help="exact category, ignoring case. Omit to list categories")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.category)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Directory unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Directory unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} {meta['kind']} | {meta.get('category', 'All categories')} | "
              f"{meta['pages']} page(s) complete | {NOTICE}")
        for row in data["results"]:
            print(row.get("vendor", row.get("category")), row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
