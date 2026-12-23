#!/usr/bin/env python3
"""Read the public TAIC inquiry register and individual inquiry pages."""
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

ROOT = "https://taic.org.nz"
INDEX = ROOT + "/inquiries-recommendations"
OWNER = "Transport Accident Investigation Commission"
LICENCE = "Crown copyright, CC BY 4.0 unless indicated. Use in context. No use in legal proceedings."
MODES = {"aviation": "9", "maritime": "261", "rail": "262"}
STATES = {"in-progress": "259", "published": "260"}
NUMBER = r"[AMR]O-[0-9]{4}-[0-9]{3}"
PAGE_SIZE = 12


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
    search.add_argument("--mode", choices=MODES)
    search.add_argument("--status", choices=STATES)
    search.add_argument("--page", type=int, default=1)
    get = commands.add_parser("get", help="Inquiry metadata and report links")
    get.add_argument("number")
    for command in (search, get):
        command.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "get":
        args.number = args.number.upper()
        if not re.fullmatch(NUMBER, args.number):
            raise InputError("Expected an inquiry number such as MO-2024-205")
        return ROOT + "/inquiry/" + args.number.lower(), args
    if args.page < 1:
        raise InputError("Pages start at 1")
    params = {}
    if args.keyword is not None:
        args.keyword = args.keyword.strip()
        if not 1 <= len(args.keyword) <= 128 or not args.keyword.isprintable():
            raise InputError("Use 1 to 128 printable characters for the keyword")
        params["search_api_fulltext"] = args.keyword
    for field, mapping in (("mode", MODES), ("status", STATES)):
        value = mapping.get(getattr(args, field))
        if value:
            params[f"field_{field}[{value}]"] = value
    if args.page > 1:
        params["page"] = args.page - 1
    return INDEX + ("?" + urlencode(params) if params else ""), args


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


def search_page(body, args):
    keyword = one(r'<input [^>]*name="search_api_fulltext"[^>]*value="([^"]*)"', body)
    if html.unescape(keyword) != (args.keyword or ""):
        raise ValueError("TAIC returned a different search")
    section = one(r'<section [^>]*aria-label="Search results">(.*?)</section>', body)
    if not section.strip():
        raise ValueError("No inquiry cards or count returned. No match or page unavailable.")
    summary = clean(one(r'<output class="results-count"[^>]*>(.*?)</output>', section))
    match = re.fullmatch(r"(\d+)-(\d+) of (\d+) results?", summary)
    if not match:
        raise ValueError("Missing or changed result count")
    start, end, total = map(int, match.groups())
    cards = section.split('<div class="card card-type--inquiry ')[1:]
    more = end < total
    if (start != 1 + PAGE_SIZE * (args.page - 1) or end != min(total, start + PAGE_SIZE - 1)
            or not cards or len(cards) != end - start + 1 or more != ('rel="next"' in section)):
        raise ValueError("Unexpected page, incomplete inquiry list or inconsistent pager")
    rows = [card_record(card) for card in cards]
    if len({r["number"] for r in rows}) != len(rows):
        raise ValueError("Duplicate inquiry on page")
    for field in ("mode", "status"):
        wanted = getattr(args, field)
        if wanted and any(r[field].lower().replace(" ", "-") != wanted for r in rows):
            raise ValueError(f"TAIC returned a different {field}")
    return rows, {"total": total, "page": args.page, "first": start, "last": end,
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
    for item in downloads.split('<div class="download-report">')[1:]:
        label = clean(one(r'class="download-report__label">(.*?)</span>', item))
        path = one(r'<a href="(/sites/default/files/[^"]+\.pdf)"', item)
        reports.append({"label": label, "url": ROOT + html.unescape(path)})
    if len(reports) != downloads.count("<a ") or (row["published_date"] and not reports):
        raise ValueError("Missing or changed report links")
    row["reports"] = reports
    return [row], {"total": 1, "paging_finished": True, "next_page": None}


def run(argv):
    url = INDEX
    try:
        url, args = request(argv)
        body = nzfetch.fetch_text(url, timeout=12, allowed_hosts={"taic.org.nz"}, max_bytes=4_000_000)
        if "</html>" not in body:
            raise ValueError("Incomplete TAIC page")
        if args.action == "get":
            rows, counts = detail(body, args.number)
        else:
            rows, counts = search_page(body, args)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(counts, returned=len(rows), source_updated_at=None)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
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
        for row in result["results"]:
            print(f"{row['number']} | {row['mode']} | {row['status']} | {row['title']}")
            print(f"  Incident {row['incident_date']} | Published {row['published_date'] or 'Not yet published'}")
            print(" ", row["url"])
            if "reports" in row:
                print("  Jurisdiction", row["jurisdiction"])
                for report in row["reports"]:
                    print(" ", report["label"], report["url"])
        print(LICENCE)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
