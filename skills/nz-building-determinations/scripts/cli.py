#!/usr/bin/env python3
"""Read MBIE's determinations issued register, one page at a time."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "https://www.building.govt.nz"
PATH = "/resolving-problems/resolution-options/determinations/determinations-issued"
SOURCE = HOST + PATH
OWNER = "Ministry of Business, Innovation and Employment"
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise indicated"
SIZE = 10

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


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


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    filters = sub.add_parser("filters", help="List current topics and clauses", allow_abbrev=False)
    search = sub.add_parser("search", help="Read one register page", allow_abbrev=False)
    search.add_argument("--keyword", help="Website keyword search, including numbers such as 2026/051")
    search.add_argument("--clause", help="Building Code clause, e.g. E2")
    search.add_argument("--topic", help="Primary topic, e.g. Pool safety")
    search.add_argument("--page", type=int, default=1)
    for command in (search, filters):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "search":
        if not 1 <= args.page <= 100:
            raise Invalid("Choose a page from 1 to 100.")
        if args.keyword is not None:
            args.keyword = args.keyword.strip()
            if not 1 <= len(args.keyword) <= 150 or not plain(args.keyword):
                raise Invalid("Supply a keyword of 1 to 150 characters.")
    return args


def search_fields(query):
    # A canonical URL can omit unused form fields. Keep repeated clause filters and the page offset.
    # MBIE serialises the first selected clause as bcc[0] in pagination links.
    return sorted(("bcc[]" if key == "bcc[0]" else key, value)
                  for key, value in parse_qsl(query, keep_blank_values=True, errors="strict")
                  if (key, value) not in (("topic", ""), ("keyword", ""), ("action_doSearch", "Search")))


def get(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=10, max_bytes=1_000_000,
                                        allowed_hosts={"www.building.govt.nz"})
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.netloc != requested.netloc
            or received.path not in (requested.path, requested.path + "/")
            or search_fields(received.query) != search_fields(requested.query)
            or b"</html>" not in body.lower()):
        raise ValueError("Unexpected redirect or truncated register.")
    return body.decode("utf-8")


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())


def one(pattern, body, label):
    matches = re.findall(pattern, body, re.S)
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous {label} on the register.")
    return matches[0]


def choices(page, skipped):
    rows = []
    for field, kind in (("topic", "topic"), ("bcc[]", "clause")):
        options = one(r'<select name="' + re.escape(field) + r'"[^>]*>(.*?)</select>', page, kind)
        pairs = re.findall(r'<option\b([^>]*)>(.*?)</option>', options, re.S)
        if not pairs or len(pairs) != options.count('<option') or len(pairs) != options.count('</option>'):
            raise ValueError(f"Changed {kind} options.")
        start = len(rows)
        for position, (attrs, text) in enumerate(pairs, 1):
            label = clean(text)
            if kind == "topic" and not label and attrs.strip() == 'selected="selected"':
                continue
            values = re.findall(r'\svalue="([^"]+)"', attrs)
            if len(values) != 1 or not plain(values[0]) or not plain(label):
                skipped.append(dict(filter=kind, position=position, label=label or None,
                                    value=values[0] if values else None, reason="Unreadable filter."))
                continue
            rows.append({"filter": kind, "label": label, "value": html.unescape(values[0])})
        if len(rows) == start:
            raise ValueError(f"No verifiable {kind} options.")
    return rows


def parameters(args, options):
    query = {"keyword": args.keyword or "", "topic": "", "action_doSearch": "Search"}
    for kind, field in (("topic", "topic"), ("clause", "bcc[]")):
        value = getattr(args, kind)
        if value is None:
            continue
        term = plain(value)
        if kind == "clause":
            term = re.sub(r"^(?:clause )?([a-h]) ?(\d+)\b", r"\1\2", term)
        matches = []
        for option in options:
            if option["filter"] != kind:
                continue
            names = [option["label"], option["value"]]
            if kind == "clause" and (code := re.match(r"^([a-h]\d*) ", plain(option["label"]))):
                names.append(code[1])
            if term and term in map(plain, names):
                matches.append(option["value"])
        if len(matches) != 1:
            raise Invalid(f"Unknown or ambiguous {kind}. Use filters to list choices.")
        query[field] = matches[0]
    if args.page > 1:
        query["start"] = (args.page - 1) * SIZE
    return query


def record(block):
    path, heading = one(r'<h3 class="title"><a href="([^"]+)">(.*?)</a></h3>', block, "title")
    number, title = one(r'^(\d{4}/\d{1,3})\s*:\s*(.+)$', clean(heading), "decision number")
    description = one(r'<div class="description richtext">(.*?)</div>', block, "summary")
    pdf = one(r'<a href="(/assets/[^"]+\.pdf)">', block, "PDF")
    if not path.startswith(PATH + "/"):
        raise ValueError("Unexpected decision link.")
    date_text = one(r'<span class="date">Date issued: ([^<]+)</span>', block, "issue date")
    issued = datetime.strptime(date_text.strip(), "%d %B %Y").date()
    if issued > datetime.now(NZ).date():
        raise ValueError("Unexpected future decision date.")
    fields = {}
    for key, value in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", block, re.S):
        label = clean(key).rstrip(":")
        if not label or label in fields:
            raise ValueError("Changed metadata label.")
        links = [clean(m) for m in re.findall(r"<a [^>]+>(.*?)</a>", value, re.S)]
        fields[label] = links or clean(value) or None
    # MBIE omits whole fields on some older decisions. Every published label
    # still needs a matching value, with no missing or stray opening/closing tags.
    if any(len(fields) != block.count(tag) for tag in ("<dt>", "</dt>", "<dd>", "</dd>")):
        raise ValueError("Incomplete decision metadata.")
    summary = clean(description)
    size = re.search(r'<span class="meta">\[PDF ([^<\]]+)\]</span>', block)
    return {"number": number, "title": title, "issued": issued.isoformat(),
            "pdf_size": clean(size[1]) if size else None,
            "summary": summary if summary not in ("", "N/A") else None,
            "details": fields, "url": HOST + path, "pdf_url": HOST + pdf}


def parse(page, query, index):
    page = re.sub(r"<!--(?! (?:START|END) search result item -->).*?-->|<(script|style)\b.*?</\1>",
                  "", page, flags=re.I | re.S)
    keyword = one(r'<input [^>]*id="Form_FilterSearchForm_keyword"[^>]*>', page, "keyword filter")
    echoed = re.findall(r'\svalue="([^"]*)"', keyword)
    if (len(echoed) > 1 or len(echoed) != len(re.findall(r"\svalue\s*=", keyword, re.I))
            or html.unescape(echoed[0] if echoed else "") != query.get("keyword", "")):
        raise ValueError("Register did not confirm the requested keyword.")
    # The echoed search term can itself contain an outage message or a listing marker.
    page = page.replace(keyword, "", 1)
    for key in ("topic", "bcc[]"):
        options = one(r'<select name="' + re.escape(key) + r'"[^>]*>(.*?)</select>', page, key)
        selected = []
        for option in re.findall(r'<option\b[^>]*\sselected\b[^>]*>', options, re.I):
            if key == "topic" and option == '<option selected="selected">':
                continue  # MBIE's default topic has no value attribute.
            selected.append(one(r'\svalue="([^"]+)"', option, key))
        if selected != ([query[key]] if query.get(key) else []):
            raise ValueError(f"Register did not confirm the requested {key} filter.")
    # MBIE omits the numeric count entirely for a search with no hits.
    if "<p>Sorry, there are no determinations.</p>" in page:
        empty = (r'<div class="determinations-search-results" id="results">\s*'
                 r'<div class="search-results-header">\s*<h2>Search results</h2>\s*</div>\s*'
                 r'<div class="block-alert02 h3">\s*<div class="description richtext">\s*'
                 r'<p>Sorry, there are no determinations\.</p>\s*</div>\s*</div>\s*</div>')
        if (not any(query.get(k) for k in ("keyword", "topic", "bcc[]"))
                or page.count('class="determinations-search-results"') != 1
                or not re.search(empty, page) or NEXT_LINK.search(page)
                or re.search(r"""search-matches|determination-listing-item|START search result|nav-pagination|"""
                             r"""class="next"|service unavailable|temporarily unavailable|unable to load|"""
                             r"""bad gateway|internal server error|under maintenance|gateway timeout""", page, re.I)):
            raise ValueError("Unverified empty register.")
        total = 0
    else:
        total = int(one(r'<div class="search-matches">(\d+) Determinations? match(?:es)? your query</div>',
                        page, "result count"))
        if not total:
            raise ValueError("Unverified empty register.")
    blocks = re.findall(r"<!-- START search result item -->(.*?)<!-- END search result item -->", page, re.S)
    offset = (index - 1) * SIZE
    if not blocks and index > 1 and offset >= total:
        raise Invalid("Page outside register results.")
    if len(blocks) != min(SIZE, total - offset) or len(blocks) != page.count("determination-listing-item"):
        raise ValueError("Register page does not match the advertised count.")
    more = offset + len(blocks) < total
    if total > SIZE:
        nav = one(r'<nav class="nav-pagination">(.*?)</nav>', page, "pagination")
        if int(one(r"<strong>(\d+)</strong>", nav, "current page")) != index:
            raise ValueError("Register returned a different page.")
    if page.count('class="next">Next</a>') != int(more):
        raise ValueError("Unexpected next page link.")
    if more:
        href = one(r'<a href="([^"]+)" class="next">Next</a>', nav, "next page link")
        target = urlsplit(urljoin(SOURCE, html.unescape(href)))
        expected = urlencode(dict(query, start=offset + SIZE))
        if (target.scheme != "https" or target.netloc != urlsplit(SOURCE).netloc
                or target.path not in (PATH, PATH + "/")
                or search_fields(target.query) != search_fields(expected)):
            raise ValueError("Next page link changes filters or offset.")
    rows, skipped, seen = [], [], set()
    for position, block in enumerate(blocks, offset + 1):
        try:
            row = record(block)
            if row["number"] in seen:
                raise ValueError("Repeated determination number.")
            seen.add(row["number"])
            rows.append(row)
        except ValueError as exc:
            heading = re.search(r"<h3\b[^>]*>(.*?)</h3>", block, re.S)
            name = clean(heading[1]) if heading else None
            number = re.search(r"\b\d{4}/\d{1,3}\b", name or clean(block))
            skipped.append(dict(position=position, number=number[0] if number else None,
                                title=name, reason=str(exc)))
    if blocks and not rows:
        raise ValueError("No verifiable decisions on the requested page. " + skipped[0]["reason"])
    warnings = ["Decisions concern individual cases. Summaries do not establish outcomes or current rules."]
    if skipped:
        names = ", ".join(s["number"] or s["title"] or f"result {s['position']}" for s in skipped)
        warnings.append(f"Skipped {len(skipped)} unverifiable decisions ({names}).")
    if not total:
        warnings.append("MBIE reports no matches for this search. Coverage unknown.")
    if total >= 1000:
        warnings.append("MBIE reports 1,000 or more matches. The register may cap results. Coverage unknown.")
    if total and query.get("keyword"):
        warnings.append("Website keyword matches can be broad. Verify the decision number and subject.")
    if len(blocks) < total:
        warnings.append("Partial result. Only the requested page is included.")
    return rows, dict(reported_total=total, page=index, returned=len(rows), warnings=warnings,
                      skipped_count=len(skipped), skipped=skipped, partial=len(rows) < total,
                      next_page=index + 1 if more else None, paging_complete=not more,
                      complete=len(rows) == total)


def run(argv):
    url = SOURCE
    try:
        args = arguments(argv)
        skipped_filters = []
        if args.command == "filters":
            rows = choices(get(url), skipped_filters)
            info = dict(returned=len(rows), reported_total=len(rows) + len(skipped_filters), paging_complete=True,
                        complete=not skipped_filters, partial=bool(skipped_filters), warnings=[],
                        skipped=skipped_filters, skipped_count=len(skipped_filters))
        else:
            options = choices(get(url), skipped_filters) if args.clause is not None or args.topic is not None else []
            query = parameters(args, options)
            if args.keyword or options or args.page > 1:
                url += "?" + urlencode(query)
            rows, info = parse(get(url), query, args.page)
            # Older numbers may genuinely have fewer digits. Only try another
            # spelling after MBIE explicitly confirms a first-page miss.
            short = re.fullmatch(r"(\d{4})[ /](\d{1,2})", plain(args.keyword))
            if short and not rows:
                original = url
                query["keyword"] = f"{short[1]}/{short[2].zfill(3)}"
                url = SOURCE + "?" + urlencode(query)
                rows, info = parse(get(url), query, args.page)
                info["original_search_url"] = original
                info["warnings"].append(f"MBIE reported no matches for {args.keyword}. Also searched {query['keyword']}.")
        if skipped_filters:
            names = ", ".join(f"{r['filter']} {r['label'] or r['value'] or r['position']}" for r in skipped_filters)
            info["warnings"].append(f"Skipped {len(skipped_filters)} unreadable filters ({names}).")
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6, str(exc), provenance(url, OWNER))


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['reported_total']} reported")
        for warning in meta.get("warnings", []):
            print(warning)
        if meta.get("next_page"):
            print(f"Continue with --page {meta['next_page']}")
        for row in out["results"]:
            if "filter" in row:
                print(row["filter"], row["label"], row["value"], sep=" | ")
                continue
            print(f"\n{row['number']} | {row['issued']} | {row['title']}")
            print(row["summary"] or "Summary unavailable")
            for label, value in row["details"].items():
                print(label, ", ".join(value) if isinstance(value, list) else value or "unknown", sep=": ")
            print(row["url"], row["pdf_url"], sep="\n")
            if row["pdf_size"]:
                print("PDF", row["pdf_size"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
