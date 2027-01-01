#!/usr/bin/env python3
"""Read one NZ On Air funding search page, ordered by source date."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlsplit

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


def check_url(requested, final):
    # Compare decoded parameters, including blank filters and repeated values.
    def identity(url):
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict").removesuffix("/")
        return (parts.scheme, parts.netloc.lower(), path,
                parse_qs(parts.query, keep_blank_values=True, errors="strict"))

    if identity(requested) != identity(final):
        raise ValueError("Source changed the requested page or search")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def spellings(query):
    """Keep the original search first. Never combine counts from different queries."""
    canonical = unicodedata.normalize("NFC", query)
    canonical = re.sub("[‘’ʻʼ`´]", "'", canonical)
    canonical = " ".join(re.sub("[-‐‑‒–—―−]", " ", canonical).split())
    # NZ On Air indexes Māori and Maori separately, even in multi-word searches.
    marked = re.sub(r"\bMaori\b", "Māori", canonical, flags=re.I)
    variants = [query]
    for alternate in (canonical, marked, plain(query)):
        if alternate and alternate.casefold() not in {q.casefold() for q in variants}:
            variants.append(alternate)
    return variants


def decision(block):
    if "\ufffd" in html.unescape(block):
        raise ValueError("Unreadable decision")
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
    if (len(fields) != block.count("<dt>") or len(fields) != block.count("<dd>")
            or not fields.get("Funding type") or "Year" in fields):
        raise ValueError("Missing or changed decision fields")
    month = datetime.strptime(fields["Date"], "%b %Y").strftime("%Y-%m") if fields.get("Date") else None
    return {
        "title": clean(title), "amount_nzd": int(amount[1:].replace(",", "")),
        "month": month, "future_dated": month > datetime.now(NZ).strftime("%Y-%m") if month else None,
        "funding_type": fields["Funding type"], "subtype": fields.get("Funding Subtype") or None,
        "production_company": fields.get("Production company") or None,
        "platform": fields.get("Primary Platform") or None, "genre": fields.get("Genre") or None,
        "episodes_duration": fields.get("Episodes & Duration") or None,
        "synopsis": fields.get("Synopsis") or None,
    }


def parse(document, query, page):
    document = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", document, flags=re.I | re.S)
    before, marker, tail = document.partition('class="search-page__results-wrapper">')
    body, end, _ = tail.partition("</main>")
    if not marker or not end:
        raise ValueError("Missing or incomplete funding results")
    echoed, = re.findall(r'name="q"\s+value="([^"]*)"', before)
    if html.unescape(echoed) != query:
        raise ValueError("Search term mismatch")
    # A decision's synopsis can itself quote the site's empty-search notice.
    notice = "<p>No results found for"
    if notice in body and notice in re.sub(r"<dd>.*?</dd>", "", body, flags=re.S):
        panel, divider, footer = body.partition('<div class="content-width">')
        match = re.fullmatch(r"<p>No results found for '([^<>]*)'</p>\s*</div>\s*</div>", panel.strip())
        if (not query or not match or html.unescape(match[1]) != query or "\ufffd" in document
                or not re.search(r'id="search_type_decisions"\s+checked\s*/?>', before)
                or re.search(r"""result--decision|decisions? found|pagination|rel\s*=\s*['"]next""", footer, re.I)
                or (divider and not re.fullmatch(r'<div class="search-page__footer">\s*<h2>[^<>]+</h2>'
                                                 r'\s*<p>.*?</p>\s*<p>.*?</p>\s*</div>\s*</div>',
                                                 footer.strip(), re.S))
                or re.search(r"unavailable|unable to load|maintenance|something went wrong|error occurred|"
                             r"temporarily (?:down|offline)|bad gateway|technical issues|search failed|"
                             r"service outage|internal server error|gateway timeout",
                             clean(before + footer), re.I)):
            raise ValueError("Inconsistent empty funding page")
        if page > 1:
            raise InputError("Page outside results")
        return [], 0, 1, []
    (count, suffix), = re.findall(r"<strong>([0-9,]+)</strong> decisions? found([^<]*)</p>", body)
    if html.unescape(suffix.rstrip()) != (f" for '{query}'" if query else "."):
        raise ValueError("Decision count refers to a different search")
    total = int(count.replace(",", ""))
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if page > pages:
        raise InputError(f"Page outside {pages} pages of results")
    nav = re.findall(r'pagination__info">(.*?)</p>', body, re.S)
    if [clean(n) for n in nav] != ([f"Page {page} of {pages}"] if pages > 1 else []):
        raise ValueError("Unexpected pagination or wrong page")
    links = re.findall(r'<a\b[^>]*\brel="next"[^>]*>', body)
    if len(links) != int(page < pages):
        raise ValueError("Next page link disagrees with count")
    if links:
        href, = re.findall(r'href="([^"]+)"', links[0])
        check_url(search_url(query, page + 1), urljoin(SOURCE, html.unescape(href)))
    blocks = body.split('class="search-page__result search-page__result--decision">')[1:]
    if len(blocks) != min(PAGE_SIZE, total - PAGE_SIZE * (page - 1)):
        raise ValueError("Incomplete decision page")
    rows, skipped = [], []
    for position, block in enumerate(blocks, 1):
        item, end, _ = block.partition("</details>")
        try:
            if not end:
                raise ValueError("Truncated decision details")
            rows.append(decision(item))
        except ValueError:
            titles = re.findall(r"<h3>(.*?)</h3>", item, re.S)
            title = clean(titles[0]) if len(titles) == 1 else ""
            skipped.append(dict(position=position, title=title if title and "\ufffd" not in title else None))
    if not rows:
        raise ValueError("No verifiable decisions")
    months = [r["month"] for r in rows if r["month"]]
    if months != sorted(months, reverse=True):
        raise ValueError("Unexpected date ordering")
    return rows, total, pages, skipped


def search_url(query, page):
    return SOURCE + "&" + urlencode({"ordering": "-date", "q": query, "p": page})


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
        symbols_only = bool(q) and not any(c.isalnum() for c in q)
        variants = spellings(q) if opts.page == 1 and not symbols_only else [q]
        tried = []
        for term in variants:
            tried.append(term)
            url = search_url(term, opts.page)
            raw, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=2_000_000, expect_json=False,
                                                allowed_hosts={"www.nzonair.govt.nz"})
            check_url(url, final)
            rows, total, pages, skipped = parse(raw.decode("utf-8", "replace"), term, opts.page)
            if rows:
                break
        latest = next((r["month"] for r in rows if r["month"]), None)
        meta = provenance(url, "NZ On Air", latest_data=latest, licence=TERMS)
        meta.update(total=total, page=opts.page, pages=pages, returned=len(rows), complete=pages == 1 and not skipped,
                    search_query=term, queries_tried=tried, alternate_queries=variants[len(tried):],
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    next_page=opts.page + 1 if opts.page < pages else None)
        if not rows:
            meta["note"] = "None listed. Funding status unknown."
        elif symbols_only:
            meta["note"] = "The site can return broad results for symbols. Check each decision for a literal match."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, "NZ On Air"))
    except nzfetch.FetchError as exc:
        if opts.page > 1 and exc.status == 404 and not exc.limited:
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
        if len(meta["queries_tried"]) > 1:
            print("Search spellings tried in order:", ", ".join(meta["queries_tried"]))
        if meta["alternate_queries"]:
            print("Other spellings may have separate decisions:", ", ".join(meta["alternate_queries"]))
        if "note" in meta:
            print(meta["note"])
        if meta["skipped_count"]:
            print("Partial results. Skipped", meta["skipped_count"])
        for entry in meta["skipped"]:
            print("Decision", entry["position"], entry["title"] or "title unknown")
        for r in data["results"]:
            flag = " (future date)" if r["future_dated"] else ""
            print(f"\n{r['month'] or 'Month unknown'}{flag} | {r['title']} | NZD {r['amount_nzd']:,}")
            for key in ("production_company", "funding_type", "subtype", "platform", "genre", "episodes_duration", "synopsis"):
                if r[key]:
                    print(f"  {key.replace('_', ' ').title()}: {r[key]}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
