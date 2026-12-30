#!/usr/bin/env python3
"""Read the public TAIC inquiry register and individual inquiry pages."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://taic.org.nz"
INDEX = ROOT + "/inquiries-recommendations"
MAP_RESULTS = INDEX + "-map"
OWNER = "Transport Accident Investigation Commission"
LICENCE = "Crown copyright, CC BY 4.0 unless indicated. Use in context. No use in legal proceedings."
MODES = {"aviation": "9", "maritime": "261", "rail": "262"}
STATES = {"in-progress": "259", "published": "260"}
JURISDICTIONS = {"new-zealand": "11", "international": "10"}
FILTERS = {"mode": MODES, "status": STATES, "jurisdiction": JURISDICTIONS}
NUMBER = r"[AMR]O-[0-9]{4}-[0-9]{3}"
PAGE_SIZE = 12


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def filter_name(value):
    return plain(value).replace(" ", "-")


def keyword(value, use_plain):
    # Keep the register's punctuation for a complete inquiry number.
    number = filter_name(value).upper()
    if re.fullmatch(NUMBER, number):
        return number
    if not use_plain:
        return value
    normal = plain(value)
    return value if value.casefold() == normal else normal


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class InputError(ValueError):
    pass


def request(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True, parser_class=Parser)
    search = commands.add_parser("search", help="One page in TAIC search order")
    search.add_argument("keyword", nargs="?", help="TAIC full-text search")
    search.add_argument("--plain", action="store_true", help="Remove accents and quotes and replace dashes with spaces")
    for field, mapping in FILTERS.items():
        search.add_argument("--" + field, choices=mapping, type=filter_name)
    search.add_argument("--page", type=int, default=1)
    get = commands.add_parser("get", help="Inquiry metadata and report links")
    get.add_argument("number")
    for command in (search, get):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "get":
        args.number = filter_name(args.number).upper()
        if not re.fullmatch(NUMBER, args.number):
            raise InputError("Expected an inquiry number such as MO-2024-205")
        return ROOT + "/inquiry/" + args.number.lower(), args
    if args.page < 1:
        raise InputError("Pages start at 1")
    if args.keyword is not None:
        args.keyword = keyword(args.keyword.strip(), args.plain)
        if (not 1 <= len(args.keyword) <= 128 or not args.keyword.isprintable()
                or not any(c.isalnum() for c in args.keyword)):
            raise InputError("Use 1 to 128 printable characters for the keyword")
    return search_url(args, args.page), args


def search_url(args, page, base=INDEX):
    params = {}
    if args.keyword:
        params["search_api_fulltext"] = args.keyword
    for field, mapping in FILTERS.items():
        value = mapping.get(getattr(args, field))
        if value:
            params[f"field_{field}[{value}]"] = value
    if page > 1:
        params["page"] = page - 1
    return base + ("?" + urlencode(params) if params else "")


def one(pattern, body):
    matches = re.findall(pattern, body, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one TAIC field matching {pattern}")
    return matches[0]


def clean(value):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())
    if not text:
        raise ValueError("Empty TAIC field")
    return text


def record(number, title, mode, state, incident, published, fmt):
    if (not re.fullmatch(NUMBER, number) or mode.lower() not in MODES
            or state.lower().replace(" ", "-") not in STATES):
        raise ValueError("Unrecognised TAIC number, mode or status")
    event = datetime.strptime(incident, fmt).date()
    publication = None
    if published != "Not yet published":
        publication = datetime.strptime(published, fmt).date()
        if publication < event:
            raise ValueError("Publication precedes incident")
    return {
        "number": number, "title": title, "mode": mode, "status": state,
        "incident_date": event.isoformat(),
        "published_date": publication.isoformat() if publication else None,
        "url": ROOT + "/inquiry/" + number.lower(),
    }


def card_record(card):
    number = clean(one(r'<span class="card__incident">(.*?)</span>', card))
    path, title = one(r'<a href="(/inquiry/[^"]+)"[^>]*>(.*?)</a>', card)
    if path != "/inquiry/" + number.lower():
        raise ValueError("Inquiry number and link disagree")
    mode = clean(one(r'<span class="sr-only">(.*?)</span>', card))
    state = clean(one(r'<span class="card__pill">(.*?)</span>', card))
    dates = re.findall(r'<span class="date-type">(.*?)</span>\s*<span class="date-value">(.*?)</span>', card, re.S)
    if [clean(label) for label, _ in dates] != ["Incident date:", "Publish date:"]:
        raise ValueError("Unexpected inquiry date fields")
    return record(number, clean(title), mode, state, clean(dates[0][1]), clean(dates[1][1]), "%d %b %Y")


def destination(url):
    parts = urlsplit(url)
    params = parse_qsl(parts.query, keep_blank_values=True)
    if len(dict(params)) != len(params):
        raise ValueError("Repeated TAIC search parameter")
    # TAIC adds these defaults to the unfiltered directory's next link.
    defaults = [("type", "investigation"), ("search_api_fulltext", "")]
    return (parts.scheme, parts.hostname, 443 if parts.port is None else parts.port, parts.path.removesuffix("/"),
            sorted(pair for pair in params if pair not in defaults))


def check_filters(body, args, *, require_controls):
    for field, mapping in FILTERS.items():
        value = mapping.get(getattr(args, field))
        controls = re.findall(rf'(<input [^>]*name="field_{field}\[(\d+)\]"[^>]*>)', body)
        checked = [code for tag, code in controls if re.search(r'\schecked\b', tag, re.I)]
        # Require the jurisdiction controls when displayed or requested.
        required = require_controls and (field != "jurisdiction" or controls or value)
        if ((required and sorted(code for _, code in controls) != sorted(mapping.values()))
                or any(f'value="{code}"' not in tag for tag, code in controls)
                or checked != ([value] if value else [])):
            raise ValueError("TAIC returned different search filters")


def empty_page(body, args, *, check_map=False):
    visible = re.sub(r"<[^>]*>", " ", body)
    if (re.search(r"""card-type--inquiry|rel\s*=\s*['"]?next\b|href=['"]/inquiry/""", body, re.I)
            or re.search(r'maintenance|unavailable|unable to load|\berror\b', visible, re.I)):
        raise ValueError("Unverified empty TAIC response")
    evidence = {}
    if check_map:
        # The exposed search form also feeds TAIC's public JSON map results.
        # Check the whole query from page 1, independent of the HTML pager.
        url = search_url(args, 1, MAP_RESULTS)
        try:
            raw, content_type, final = nzfetch.fetch_bytes(
                url, allowed_hosts={"taic.org.nz"}, timeout=12, max_bytes=16_384,
                accept="application/json", expect_json=True)
        except (nzfetch.ResponseTooLarge, nzfetch.UnexpectedReply) as exc:
            if exc.limited:
                raise
            raise ValueError(f"TAIC JSON search could not confirm an empty list ({exc})") from exc
        if (destination(final) != destination(url)
                or content_type.partition(";")[0].strip() != "application/json"
                or json.loads(raw) != []):
            raise ValueError("TAIC JSON search did not confirm an empty list")
        evidence["zero_source_url"] = url
    if args.page > 1:
        raise InputError("Page outside search results")
    return [], dict(total=0, page=1, first=None, last=None, partial=False, skipped=[],
                    skipped_count=0, next_page=None, paging_finished=True, **evidence)


def search_page(body, args):
    body = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "<!-- hidden -->", body, flags=re.I | re.S)
    keyword = one(r'<input [^>]*name="search_api_fulltext"[^>]*value="([^"]*)"', body)
    if html.unescape(keyword) != (args.keyword or ""):
        raise ValueError("TAIC returned a different search")
    section = one(r'<section [^>]*aria-label="Search results">(.*?)</section>', body)

    check_filters(body, args, require_controls=not section.strip())
    if not section.strip():
        # A filtered miss can omit the count and list entirely.
        if (not (args.keyword or args.mode or args.status or args.jurisdiction)
                or "<title>Inquiries &amp; Recommendations | TAIC</title>" not in body
                or "results-count" in body.lower()
                or not re.search(r'<div class="page-wrapper__main-inner">\s*'
                                 r'<section class="container search-results mt-12 mb-24" aria-label="Search results">'
                                 r'\s*</section>\s*</div>\s*</main>', body)):
            raise ValueError("Unverified empty TAIC response")
        return empty_page(body, args, check_map=True)

    summary = clean(one(r'<output class="results-count"[^>]*>(.*?)</output>', section))
    match = re.fullmatch(r"(\d+)-(\d+) of (\d+) results?", summary)
    if not match:
        raise ValueError("Missing or changed result count")
    start, end, total = map(int, match.groups())
    if start == end == total == 0:
        if (body.count('class="results-count"') != 1 or "<!--" in section
                or clean(section.split("<output")[0]) != "Search Results"
                or not re.fullmatch(r'\s*<div class="search-results__list [^"]*">\s*</div>\s*',
                                    section.split("</output>", 1)[1])):
            raise ValueError("Inconsistent empty results")
        return empty_page(body, args)
    cards = section.split('<div class="card card-type--inquiry ')[1:]
    more = end < total
    if (start != 1 + PAGE_SIZE * (args.page - 1) or end != min(total, start + PAGE_SIZE - 1)
            or not cards or len(cards) != end - start + 1 or more != ('rel="next"' in section)):
        raise ValueError("Unexpected page, incomplete inquiry list or inconsistent pager")
    if more:
        next_link = one(r'<a href="([^"]+)"[^>]*rel="next"', section)
        expected = search_url(args, args.page + 1)
        if destination(urljoin(INDEX, html.unescape(next_link))) != destination(expected):
            raise ValueError("TAIC next link changed the search or page")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, start):
        try:
            row = card_record(card)
            if row["number"] in seen:
                raise ValueError("Duplicate inquiry on page")
        except ValueError as exc:
            number = re.search(NUMBER, card)
            label = number[0] if number else f"result {pos}"
            skipped.append(f"{label}: {exc}")
            continue
        seen.add(row["number"])
        rows.append(row)
    if not rows:
        raise ValueError("No readable TAIC inquiry cards")
    for field in ("mode", "status"):
        wanted = getattr(args, field)
        if wanted and any(r[field].lower().replace(" ", "-") != wanted for r in rows):
            raise ValueError(f"TAIC returned a different {field}")
    return rows, {"total": total, "page": args.page, "first": start, "last": end,
                  "partial": bool(skipped), "skipped": skipped, "skipped_count": len(skipped),
                  "next_page": args.page + 1 if more else None, "paging_finished": not more}


def detail(body, number):
    heading = one(r"<h1>(.*?)</h1>", body)
    if clean(one(r'class="heading heading--accent">(.*?)</span>', heading)) != number:
        raise ValueError("TAIC returned a different inquiry")
    title = clean(one(r'class="heading heading--english"[^>]*>(.*)', heading))
    mode = clean(one(r'class="screen-head__pill">(.*?)</div>', body))
    fields = re.findall(r'<dt class="metadata__label">(.*?)</dt>\s*<dd class="metadata__value[^"]*">(.*?)</dd>', body, re.S)
    data = {clean(k): clean(v) for k, v in fields}
    if len(data) != len(fields) or not {"Status", "Jurisdiction", "Accident/Incident date", "Published date"} <= data.keys():
        raise ValueError("Missing or duplicate TAIC metadata")
    row = record(number, title, mode, data["Status"], data["Accident/Incident date"],
                 data["Published date"], "%d %B %Y")
    row["jurisdiction"] = data["Jurisdiction"]
    downloads = one(r'<div class="download-reports-container">(.*?)</header>', body)
    reports = []
    for classes, item in re.findall(r'<div class="([^"]*)">(.*?)</div>', downloads, re.S):
        if "download-report" not in classes.split():
            continue
        label = clean(one(r'class="download-report__label">(.*?)</span>', item))
        path = one(r'<a href="(/sites/default/files/[^"]+\.pdf)"', item)
        reports.append({"label": label, "url": ROOT + html.unescape(path)})
    if len(reports) != len(re.findall(r"<a\b", downloads, re.I)) or "</div>" not in downloads:
        raise ValueError("Missing or changed report links")
    if not reports and downloads.strip() != "</div>":
        raise ValueError("Unrecognised TAIC download panel")
    row["reports"] = reports
    row["report_note"] = None if reports else "TAIC lists no report links in the download panel."
    return [row], {"total": 1, "paging_finished": True, "next_page": None}


def run(argv):
    url = INDEX
    try:
        url, args = request(argv)
        raw, _, final = nzfetch.fetch_bytes(url, timeout=12, allowed_hosts={"taic.org.nz"},
                                            max_bytes=4_000_000, expect_json=False)
        if destination(final) != destination(url):
            raise ValueError("Redirect changed the TAIC inquiry or search")
        body = raw.decode("utf-8")
        if "</html>" not in body:
            raise ValueError("Incomplete TAIC page")
        if args.action == "get":
            rows, counts = detail(body, args.number)
        else:
            rows, counts = search_page(body, args)
            counts.update(keyword=args.keyword, jurisdiction_filter=args.jurisdiction)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(counts, returned=len(rows), source_updated_at=None)
        if not rows:
            meta["note"] = "None listed. Other inquiries may exist. Coverage unknown."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if args.action == "get" and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Inquiry page not found. Check the number in the register.", provenance(url, OWNER))
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {meta['source_url']} | retrieved {meta['retrieved_at']} | update time unknown")
        print(f"{meta['returned']} of {meta['total']} | next page {meta['next_page'] or 'none'}")
        if meta.get("keyword"):
            print("TAIC keyword", meta["keyword"])
        if meta.get("jurisdiction_filter"):
            print("Jurisdiction filter", meta["jurisdiction_filter"])
        if not result["results"]:
            print(meta["note"])
        if meta.get("partial"):
            print(f"  Partial page. Skipped {meta['skipped_count']}", *meta["skipped"], sep="\n  ")
        for row in result["results"]:
            print(f"{row['number']} | {row['mode']} | {row['status']} | {row['title']}")
            print(f"  Incident {row['incident_date']} | Published {row['published_date'] or 'Not yet published'}")
            print(" ", row["url"])
            if "reports" in row:
                print("  Jurisdiction", row["jurisdiction"])
                if row["report_note"]:
                    print(" ", row["report_note"])
                for report in row["reports"]:
                    print(" ", report["label"], report["url"])
        print(LICENCE)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
