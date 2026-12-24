#!/usr/bin/env python3
"""Search the Australian Parliament’s current Bills before Parliament listing."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

ROOT = "https://www.aph.gov.au"
URL = ROOT + "/Parliamentary_Business/Bills_Legislation/Bills_before_Parliament?ps=100"
DETAIL = "/Parliamentary_Business/Bills_Legislation/Bills_Search_Results/Result?bId="
OWNER = "Parliament of Australia"
ZONE = "Australia/Sydney"
LICENCE = "CC BY-NC-ND 4.0 with exceptions"
SIZE = 100


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, source):
    matches = re.findall(pattern, source, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated bill listing field")
    return matches[0]


def parse_page(page, number, today):
    if "WAF Block Page" in page or "Page Blocked by WAF" in page:
        raise nzfetch.Blocked("Parliament blocked access to the listing")
    if "<h1>Bills before Parliament</h1>" not in page or "</html>" not in page:
        raise ValueError("Incomplete Bills before Parliament page")
    total = int(single(r"TOTAL RESULTS:\s*(\d+)</strong>", page))
    through = datetime.strptime(single(r'name="to"[^>]*value="([0-9/]+)"', page), "%d/%m/%Y").date()
    if through > today:
        raise ValueError("Stale or future parliamentary search date")
    count = min(SIZE, total - SIZE * (number - 1))
    if total > SIZE * 10 or count < 0:
        raise ValueError("Unexpected pagination range")
    if total == 0 and "_hlTitle_" not in page:
        return [], total, through
    if total > SIZE:
        pages = re.findall(r'<li>\s*<strong>(\d+)</strong>\s*</li>', page)
        if set(pages) != {str(number)}:
            raise ValueError("Unexpected current page")
    listing = single(r'<ul class="search-filter-results">(.*?)</ul>', page)
    rows = re.findall(r"<li>(.*?)</li>", listing, re.S)
    if len(rows) != count or listing.count("<li>") != count:
        raise ValueError("Row count disagrees with parliamentary total")
    return rows, total, through


def bill(row, through):
    path, bid, title = single(r'_hlTitle_\d+" href="(' + re.escape(DETAIL) + r'([\w-]+))">(.*?)</a>', row)
    fields = {}
    for key, value in re.findall(r"<dt>([^<]*)</dt>\s*<dd>((?:(?!<d[td]>).)*?)</dd>", row, re.S):
        key = clean(key)
        if key in fields:
            raise ValueError("Repeated field")
        fields[key] = value
    chamber = clean(fields["Chamber"])
    status = clean(fields["Status"])
    stamp = datetime.strptime(clean(fields["Date"]), "%d %b %Y").date()
    if stamp > through or not clean(title) or not chamber or not status:
        raise ValueError("Invalid date, title, chamber or status")
    sponsors = [clean(x) for x in re.split(r"<br\s*/?>", fields.get("Sponsor", "")) if clean(x)]
    return dict(bill_id=bid, title=clean(title), introduced=stamp.isoformat(),
                originating_chamber=chamber, parliamentary_status=status, sponsors=sponsors,
                portfolio=clean(fields.get("Portfolio", "")) or None, url=ROOT + path)


def listing(query):
    today = datetime.now(ZoneInfo(ZONE)).date()
    rows = []
    number = 1
    while True:
        url = URL if number == 1 else URL + f"&page={number}"
        page = nzfetch.fetch_text(url, allowed_hosts={"www.aph.gov.au"}, timeout=15, max_bytes=4_000_000)
        batch, total, through = parse_page(page, number, today)
        if number == 1:
            expected = (total, through)
        elif (total, through) != expected:
            raise ValueError("Parliamentary listing changed during retrieval")
        rows.extend(batch)
        if len(rows) == total:
            break
        number += 1
    seen, skipped, matches = set(), [], []
    for index, row in enumerate(rows, 1):
        try:
            item = bill(row, through)
            if item["bill_id"] in seen:
                raise ValueError("Duplicate bill ID")
            seen.add(item["bill_id"])
        except (ValueError, KeyError) as exc:
            ident = re.search(r"bId=([\w-]+)", row)
            skipped.append(dict(row=index, id=ident[1] if ident else None, reason=str(exc)))
            continue
        if plain(query) in plain(item["title"]) or query.casefold() == item["bill_id"].casefold():
            matches.append(item)
    if rows and not seen:
        raise ValueError("No readable bills")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total_listed=total, pages=number, paging_complete=True, partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped), matches=len(matches), query=query,
                introduction_filter_through=through.isoformat())
    if (today - through).days > 1:
        meta["warning"] = "Stale introduction filter. Newer bills may be missing."
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="title substring or exact bill ID")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise InvalidInput("Enter a non-empty search term")
        return listing((args.search or "").strip())
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Canberra time zone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Unexpected parliamentary listing ({exc})"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['matches']} matches of {meta['total_listed']} bills across {meta['pages']} pages")
        print("Introduction filter through", meta["introduction_filter_through"])
        if meta.get("warning"):
            print(meta["warning"])
        for skip in meta["skipped"]:
            print("Partial listing, skipped", skip)
        for item in data["results"]:
            print(item["bill_id"], item["title"], item["parliamentary_status"], sep=" | ")
            print("Introduced", item["introduced"], "in", item["originating_chamber"])
            if item["sponsors"]:
                print("Sponsors", " / ".join(item["sponsors"]))
            if item["portfolio"]:
                print("Portfolio", item["portfolio"])
            print(item["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
