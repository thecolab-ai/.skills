#!/usr/bin/env python3
"""Read one search page from New Zealand's Family Services Directory."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "directory.familyservices.govt.nz"
BASE = f"https://{HOST}/directory/"
SOURCE = BASE + "searchresultspublic.htm"
REGIONS = {
    -1: "all of New Zealand", 1: "Wellington", 2: "Auckland", 3: "Bay of Plenty", 4: "Canterbury",
    5: "Chatham Islands", 6: "Hawkes Bay", 7: "Manawatu-Whanganui", 8: "Marlborough", 9: "Nelson",
    10: "Northland", 11: "Otago", 12: "Southland", 13: "Taranaki", 14: "Tasman", 15: "Waikato",
    16: "West Coast", 17: "Gisborne",
}
NOTE = ("Directory matches only. Current services, hours and availability unknown. "
        "Regional results can include providers without a Local tag.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def normal(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if c.isalnum())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("keywords", help="public service or provider keywords, no private details")
    parser.add_argument("--region", help=", ".join(list(REGIONS.values())[1:]))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    query = args.keywords.strip()
    if not normal(query) or not query.isprintable() or len(query) > 255 or not 1 <= args.page <= 9999:
        parser.error("Use a keyword up to 255 characters and page 1–9999")
    region = -1
    if args.region is not None:
        region = next((k for k, v in REGIONS.items() if normal(v) == normal(args.region)), None)
        if region is None:
            parser.error("Unknown region. Choose from " + ", ".join(REGIONS.values()))
    return dict(searchTerms=query, searchRegion=region, pageNumber=args.page, pageSize=10)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def require(pattern, source, field):
    match = re.search(pattern, source, re.S)
    if not match:
        raise ValueError(f"Missing or changed {field}")
    return match.groups()


def contact(block, label, prefix):
    values = re.findall(r'<div class="' + label + r'">(.*?)</div>', block, re.S)
    if not values:
        return None
    if len(values) != 1 or not text(values[0]).startswith(prefix):
        raise ValueError(f"Unexpected {label} format")
    return text(values[0]).removeprefix(prefix).strip() or None


def provider(block, today):
    number, title = require(r'<h3 id="provider-(\d+)">\s*<a href="viewprovider\.htm\?id=\1(?:&amp;[^"]*)?"[^>]*>'
                            r'(.*?)</a>\s*</h3>', block, "provider identity")
    fsd, = require(r'<div class="fsdId">\s*(FSD\d+)\s*</div>', block, "directory identifier")
    if int(number) != int(fsd[3:]) or not text(title):
        raise ValueError("Mismatched or missing provider identity")
    stamp, = require(r'<div class="updated">\s*Last updated (\d{2}/\d{2}/\d{4})\s*</div>', block, "update date")
    updated = datetime.strptime(stamp, "%d/%m/%Y").date()
    if updated > today:
        raise ValueError("Future provider date")
    info, = require(r'<div class="result-info">(.*?)</div>', block, "service notes")
    summary = re.search(r"<p>(.*?)</p>", block, re.S)
    notes = [text(s) for s in re.findall(r"<li>(.*?)</li>", info, re.S)]
    if not notes or not all(notes) or len(notes) != info.count("<li"):
        raise ValueError("Missing or incomplete service notes")
    return dict(id=fsd, name=text(title), url=BASE + "viewprovider.htm?id=" + number,
                excerpt=text(summary[1]) if summary else None,
                address=contact(block, "address", "Address:"), phone=contact(block, "contact", "Phone:"),
                local_tag='<div class="local">Local</div>' in block, notes=notes, updated=updated.isoformat(),
                older_than_365_days=(today - updated).days > 365)


def parse(body, params, meta):
    if "Request Rejected" in body:
        raise nzfetch.Blocked("Directory refused the request. Try a home connection.")
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete directory response")
    if "<h2>No results found</h2>" in body:
        raise InvalidInput("Directory found no matches. Service availability is unknown.")
    region = params["searchRegion"]
    page = params["pageNumber"]
    query, = require(r'<input name="searchTerms" value="([^"]*)" type="hidden">', body, "keyword filter")
    location, = require(r'<select id="location" name="searchRegion">(.*?)</select>', body, "region filter")
    selected, label = require(r'<option value="(-?\d+)" selected="selected">([^<]+)</option>', location, "region")
    if int(selected) != region or text(label) != REGIONS[region] or html.unescape(query) != params["searchTerms"]:
        raise ValueError("Directory did not apply requested filters")
    first, last, total, local = require(
        r'<h2>Displaying (\d+)-(\d+) results? of (\d+)(?: \(<span class="local">(\d+) local</span>\))?</h2>',
        body, "result counts")
    first, last, total = int(first), int(last), int(total)
    blocks = body.split('<div class="result">')[1:]
    if (first != (page - 1) * 10 + 1 or last != min(page * 10, total) or last < first
            or len(blocks) != last - first + 1 or len(blocks) != body.count('<div class="result-title">')):
        raise ValueError("Incomplete results or incorrect page")
    today = datetime.now(NZ).date()
    rows = [provider(b, today) for b in blocks]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate provider on this page")
    local_total = int(local) if local else None
    tagged = sum(r["local_tag"] for r in rows)
    if local_total is not None and not tagged <= local_total <= total - len(rows) + tagged:
        raise ValueError("Inconsistent local total")
    meta.update(latest_data=max(r["updated"] for r in rows), region=REGIONS[region], page=page,
                total=total, local_total=local_total, returned=len(rows), first=first, last=last,
                next_page=None if last == total else page + 1, complete=last == total, note=NOTE)
    return result_envelope(rows, meta)


def run(argv):
    meta = provenance(SOURCE, "Ministry of Social Development", licence="Crown copyright, CC BY 4.0 unless otherwise stated")
    try:
        params = arguments(argv)
        meta["source_url"] += "?" + urlencode(params)
        body = nzfetch.fetch_text(meta["source_url"], timeout=15, allowed_hosts={HOST}, max_bytes=1_000_000)
        return parse(body, params, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 400 else 5
        hint = " Try a home connection." if code == 4 and not exc.limited else ""
        return error_envelope(code, f"network error: {exc}.{hint}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"{m['region']} • {m['first']}–{m['last']} of {m['total']} • {NOTE}")
        if m["local_total"] is not None:
            print(f"Tagged Local across all pages: {m['local_total']}")
        for r in result["results"]:
            print(f"\n{r['name']} • {r['id']} • updated {r['updated']}" + (" • Local" if r["local_tag"] else ""))
            if r["older_than_365_days"]:
                print("Listing over a year old")
            if r["excerpt"]:
                print("Excerpt:", r["excerpt"])
            print(f"{r['address'] or 'Address unknown'} • {r['phone'] or 'Phone unknown'}")
            print(" • ".join(r["notes"]))
            print(r["url"])
        print("Last page" if m["complete"] else f"Next page: --page {m['next_page']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
