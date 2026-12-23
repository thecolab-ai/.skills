#!/usr/bin/env python3
"""Read one NZ On Air funding search page, ordered by source date."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE = "https://www.nzonair.govt.nz/search/?search_type=decisions"
TERMS = "© NZ On Air, https://www.nzonair.govt.nz/copyright-and-terms-use/"
PAGE_SIZE = 20


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def decision(block):
    title, = re.findall(r"<h3>(.*?)</h3>", block, re.S)
    amount, = re.findall(r'class="search-page__result-amount">(.*?)</div>', block, re.S)
    amount = clean(amount)
    if not clean(title) or not re.fullmatch(r"\$[0-9]{1,3}(?:,[0-9]{3})*", amount):
        raise ValueError("Missing title or unexpected NZD amount")
    fields = {}
    for key, value in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", block, re.S):
        label = clean(key).removesuffix(":")
        if label in fields:
            raise ValueError("Duplicated decision field")
        fields[label] = clean(value)
    if len(fields) != block.count("<dt>") or not all(fields.get(k) for k in ("Funding type", "Date")):
        raise ValueError("Missing decision fields")
    month = datetime.strptime(fields["Date"], "%b %Y").strftime("%Y-%m")
    return {
        "title": clean(title), "amount_nzd": int(amount[1:].replace(",", "")),
        "month": month, "future_dated": month > datetime.now(NZ).strftime("%Y-%m"),
        "funding_type": fields["Funding type"], "subtype": fields.get("Funding Subtype") or None,
        "production_company": fields.get("Production company") or None,
        "platform": fields.get("Primary Platform") or None, "genre": fields.get("Genre") or None,
        "episodes_duration": fields.get("Episodes & Duration") or None,
    }


def parse(document, query, page):
    before, marker, tail = document.partition('class="search-page__results-wrapper">')
    body, end, _ = tail.partition("</main>")
    if not marker or not end or "\ufffd" in body:
        raise ValueError("Missing or incomplete funding results")
    if query:
        echoed, = re.findall(r'name="q"\s+value="([^"]*)"', before)
        if html.unescape(echoed) != query:
            raise ValueError("Search term mismatch")
    if "No results found for" in body and "result--decision" not in body:
        raise InputError("No matching decisions returned. Try another spelling or page.")
    counts = re.findall(r"<strong>([0-9,]+)</strong> decisions? found", body)
    if len(counts) != 1:
        raise ValueError("Missing decision count")
    total = int(counts[0].replace(",", ""))
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if page > pages:
        raise InputError(f"Page outside {pages} pages of results")
    nav = re.findall(r'pagination__info">(.*?)</p>', body, re.S)
    if [clean(n) for n in nav] != ([f"Page {page} of {pages}"] if pages > 1 else []):
        raise ValueError("Unexpected pagination or wrong page")
    if ('rel="next"' in body) != (page < pages):
        raise ValueError("Next page link disagrees with count")
    blocks = body.split('class="search-page__result search-page__result--decision">')[1:]
    if len(blocks) != min(PAGE_SIZE, total - PAGE_SIZE * (page - 1)):
        raise ValueError("Incomplete decision page")
    rows = []
    for block in blocks:
        item, end, _ = block.partition("</details>")
        if not end:
            raise ValueError("Truncated decision details")
        rows.append(decision(item))
    if [r["month"] for r in rows] != sorted((r["month"] for r in rows), reverse=True):
        raise ValueError("Unexpected date ordering")
    return rows, total, pages


def lookup(args):
    url = SOURCE
    try:
        parser = Parser(description=__doc__)
        search = parser.add_subparsers(required=True).add_parser("search", help="find funding decisions")
        search.add_argument("query", nargs="?", help="title, producer or artist keyword. Platform is output only. Omit for all.")
        search.add_argument("--page", type=int, default=1)
        search.add_argument("--json", action="store_true")
        opts = parser.parse_args(args)
        q = (opts.query or "").strip()
        if opts.page < 1 or (opts.query is not None and not q):
            raise InputError("Use a positive page number and omit the query for all decisions")
        url += "&" + urlencode({"ordering": "-date", "q": q, "p": opts.page})
        document = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000,
                                      allowed_hosts={"www.nzonair.govt.nz"})
        rows, total, pages = parse(document, q, opts.page)
        meta = provenance(url, "NZ On Air", latest_data=rows[0]["month"], licence=TERMS)
        meta.update(total=total, page=opts.page, pages=pages, returned=len(rows), complete=pages == 1,
                    next_page=opts.page + 1 if opts.page < pages else None)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, "NZ On Air"))
    except nzfetch.FetchError as exc:
        if opts.page > 1 and "HTTP 404" in str(exc):
            return error_envelope(2, "Page not found. Check pages on page 1.", provenance(url, "NZ On Air"))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, "NZ On Air"), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Unexpected funding page: {exc}", provenance(url, "NZ On Air"))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{TERMS}\n{meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} of {meta['pages']} | {meta['returned']} of {meta['total']} decisions")
        for r in data["results"]:
            flag = " (future date)" if r["future_dated"] else ""
            print(f"\n{r['month']}{flag} | {r['title']} | NZD {r['amount_nzd']:,}")
            for key in ("production_company", "funding_type", "subtype", "platform", "genre", "episodes_duration"):
                if r[key]:
                    print(f"  {key.replace('_', ' ').title()}: {r[key]}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
