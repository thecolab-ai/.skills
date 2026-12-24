#!/usr/bin/env python3
"""Read one page of BreastScreen Queensland location results for a public town centre."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.breastscreen.qld.gov.au"
URL = "https://" + HOST + "/find-a-location"
OWNER = "State of Queensland (Queensland Health)"
NOTICE = "© The State of Queensland (Queensland Health). CC BY-ND 4.0 unless otherwise indicated."
NOTE = ("Undated finder results for a search point. The list can include distant sites. Visit wording "
        "may be approximate or historical. Freshness, missing dates and availability unknown. "
        "Queensland calendar dates (AEST). Detail links can be blank. Verify with the finder.")
SIZE = 10


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(unescape(re.sub("<[^>]*>", " ", value)).split())


def card(block):
    path, name = re.findall(r'<a href="([^"]+)" class="qhealth__service-list_title">([^<]+)</a>', block)[0]
    if not re.fullmatch(re.escape(URL) + r"/[a-zA-Z0-9_ -]+", path) or not text(name):
        raise ValueError("Invalid site link")
    prefix, address = block.split('<div class="qhealth__service-list_address">')
    between = text(prefix.split("</a>", 1)[1])
    if between and (not between.startswith("Mobile van site: ") or 'class="qhealth__service-list_dates"' not in prefix):
        raise ValueError("Changed visit wording")
    if not between and "service-list_dates" in prefix:
        raise ValueError("Missing visit wording")
    section, = re.findall(r"<h5>Street address:</h5>(.*?)</div>", address, re.S)
    lines = [text(s) for s in re.findall(r"<span>(.*?)</span>", section, re.S)]
    if not lines or not all(lines) or " ".join(lines) != text(section):
        raise ValueError("Incomplete street address")
    return dict(site=text(name), address_lines=lines, visit_text=between or None, url=path.replace(" ", "%20"))


def confirm_point(html, origin):
    """The finder's own links carry the search point, on empty pages too."""
    links = re.findall(r"""\bhref\s*=\s*["'](""" + re.escape(URL) + r"""\?[^"']*)["']""", html)
    points = [parse_qs(urlsplit(unescape(link)).query).get("origin") for link in links]
    if [origin] not in points or any(point not in (None, [origin]) for point in points):
        raise ValueError("Cannot verify search point")


def parse(page, origin, number):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete location page")
    html = re.sub("<!--.*?-->", "", page, flags=re.S)
    # Empty searches and pages past the end omit all three count spans.
    if re.search(r"""<div class="qhealth__search-result-count">\s*<h2>No results for 'Queensland'</h2>""", html):
        if re.search(r'id="search-(?:page-start|page-end|total-matching)"|qhealth__service-list_(?:item|title|address|dates)"', html):
            raise ValueError("Conflicting finder results")
        empty_page.check(page, notice="No results for 'Queensland'")
        confirm_point(html, origin)
        if number != 1:
            raise Invalid("No matching page. Site availability unknown.")
        return [], 0, 0
    counts = []
    for field in ("page-start", "page-end", "total-matching"):
        value, = re.findall(r'<span id="search-' + field + r'">([0-9]+)</span>', html)
        counts.append(int(value))
    start, end, total = counts
    if not total:
        if start or end or re.search(r"qhealth__service-list_(?:item|title|address|dates)", html):
            raise ValueError("Conflicting finder results")
        empty_page.check(page)
        confirm_point(html, origin)
        if number == 1:
            return [], 0, 0
    if not total or (number - 1) * SIZE >= total:
        raise Invalid("No matching page. Site availability unknown.")
    if start != (number - 1) * SIZE + 1 or end != min(number * SIZE, total):
        raise ValueError("Wrong result page")
    confirm_point(html, origin)
    if bool(empty_page.next_page(page)) and end == total:
        raise ValueError("Next page link past the published total")
    cards = re.findall(r'<li class="qhealth__service-list_item">(.*?)</li>', html, re.S)
    if not len(cards) == end - start + 1 == html.count('class="qhealth__service-list_title"') == html.count(
            'class="qhealth__service-list_item"'):
        raise ValueError("Incomplete listing page")
    rows = [card(c) for c in cards]
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated site on page")
    return rows, total, end


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--origin", required=True, help="Public Queensland point, e.g. --origin=-23.38,150.51")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = URL

    def meta():
        return provenance(url, OWNER, licence=NOTICE)

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"-[0-9]{1,2}(?:\.[0-9]{1,6})?,[0-9]{3}(?:\.[0-9]{1,6})?", args.origin):
            raise Invalid("Use --origin=-23.38,150.51 (public latitude,longitude)")
        lat, lon = map(float, args.origin.split(","))
        if not (-30 <= lat <= -9 and 137 <= lon <= 154) or args.page < 1:
            raise Invalid("Supply a Queensland point and positive page")
        query = {"origin": args.origin, "query-text": "Queensland"}
        if args.page > 1:
            query["start_rank"] = (args.page - 1) * SIZE + 1
        url = URL + "?" + urlencode(query)
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=1_500_000, same_page=True)
        rows, total, end = parse(page, args.origin, args.page)
        info = meta()
        info.update(latest_data=None, total=total, returned=len(rows), page=args.page,
                    next_page=args.page + 1 if end < total else None, paging_finished=end == total, warning=NOTE)
        if not rows:
            info["warning"] += " No screening sites listed for this search. Site availability is unknown."
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Could not verify finder page: {exc}", meta())


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(NOTICE, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("Page", meta["page"], meta["returned"], "of", meta["total"], "next", meta["next_page"])
        print(meta["warning"])
        for row in result["results"]:
            print(row["site"], *row["address_lines"], row["visit_text"] or "No visit dates shown",
                  row["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
