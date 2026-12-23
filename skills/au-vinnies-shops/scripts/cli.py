#!/usr/bin/env python3
"""Read one Australian Vinnies regional directory and optionally one shop page."""
import argparse
from datetime import datetime, timezone, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "St Vincent de Paul Society Australia"
HOST = "www.vinnies.org.au"
ROOT = "https://" + HOST
MAP = ROOT + "/sitemap.xml"
REGIONS = {"ACT": "/act-surrounds/shops", "NSW": "/nsw/shops", "QLD": "/qld/find-a-store",
           "SA": "/sa/shops", "TAS": "/tas/shops", "VIC": "/vic/shops"}
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("One regional directory including depots. ACT covers surrounding NSW too. "
        "Sitemap dates describe pages. Freshness and donation acceptance unknown. "
        "Displayed hours are store-local, undated and subject to exceptions. Current opening unknown.")
LICENCE = "© St Vincent de Paul Society. Non-commercial use subject to national and council terms."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=2_000_000)


def plain(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def check_page(page, url):
    if ("</html>" not in page or "\ufffd" in page or 'rel="next"' in page
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete, paginated or different page")


def listings(page, region, xml):
    path = REGIONS[region]
    check_page(page, ROOT + path)
    dates = {}
    root = ET.fromstring(xml)
    if not root.tag.endswith("}urlset"):
        raise ValueError("Expected one sitemap")
    for item in root:
        url = item.findtext("{*}loc") or ""
        if url.startswith(ROOT + path + "/"):
            stamp = item.findtext("{*}lastmod") or ""
            # Vinnies omits trailing zeros, including entire fractions.
            fmt = "%Y-%m-%dT%H:%M:%S" + (".%f" if "." in stamp else "") + "%z"
            when = datetime.strptime(stamp, fmt)
            if (when.tzinfo is None or when > datetime.now(timezone.utc) + timedelta(minutes=5)
                    or url in dates):
                raise ValueError("Duplicate link or unexpected sitemap date")
            dates[url] = when.astimezone(timezone.utc).isoformat(timespec="microseconds")
    cards = re.findall(r'<li class="break-words">(.*?)</li>', page, re.S)
    if not dates or len(cards) != len(dates):
        raise ValueError("Directory count disagrees with sitemap")
    rows = []
    for card in cards:
        match = re.fullmatch(r'<b><a href="(' + re.escape(path) + r'/([a-z0-9-]+))">([^<]+)</a></b>'
                             r'\s*<span>- <!-- -->([^<]+)</span>', card)
        if not match:
            raise ValueError("Changed listing format")
        link, slug, name, address = match.groups()
        url = ROOT + link
        name, address = plain(name), plain(address)
        postcode = re.search(r"\b([0-9]{4})$", address)
        if not name or not postcode or url not in dates:
            raise ValueError("Missing address, duplicate or unverified link")
        rows.append(dict(name=name, address=address, postcode=postcode[1], slug=slug,
                         url=url, page_modified=dates.pop(url)))
    return rows


def displayed(page, url):
    check_page(page, url)
    visible = page.split('id="__NEXT_DATA__"')[0]
    sections = re.findall(r"Opening hours</h3>(.*?)<strong>Public Holidays:</strong>(.*?)</p>", visible, re.S)
    if len(sections) != 1:
        raise ValueError("Cannot verify displayed hours and holiday field")
    block, holidays = sections[0]
    fields = [plain(p) for p in re.findall(r'<p class="m-0">(.*?)</p>', block, re.S)]
    if (len(fields) != 14 or fields[::2] != DAYS or not all(fields)
            or " ".join(fields) != plain(block)):
        raise ValueError("Expected exactly seven complete daily rows")
    return dict(displayed_hours=dict(zip(DAYS, fields[1::2])), public_holidays=plain(holidays) or None)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("region", type=str.upper, choices=sorted(REGIONS))
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--find", help="name or address substring, or four-digit postcode")
    choice.add_argument("--shop", help="exact listing slug for displayed hours")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "/vinnies-shops"

    def meta():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        term = (args.find if args.find is not None else args.shop).strip().casefold()
        if not term or (term.isdigit() and not re.fullmatch("[0-9]{4}", term)):
            raise Invalid("Enter a name, four-digit postcode or listing slug")
        url = ROOT + REGIONS[args.region]
        page = fetch(url)
        directory = meta()
        url = MAP
        xml = fetch(url)
        sitemap = meta()
        url = directory["source_url"]
        rows = listings(page, args.region, xml)
        if args.shop:
            matches = [r for r in rows if term == r["slug"]]
        elif term.isdigit():
            matches = [r for r in rows if term == r["postcode"]]
        else:
            matches = [r for r in rows if term in r["name"].casefold() or term in r["address"].casefold()]
        if not matches:
            raise Invalid("No matching regional listing. Check the directory and search term.")
        info = dict(directory, sitemap=sitemap)
        if args.shop:
            url = matches[0]["url"]
            matches[0].update(displayed(fetch(url), url))
            info["shop"] = meta()
        info.update(latest_data=max(r["page_modified"] for r in matches),
                    listed=len(rows), total=len(matches), returned=len(matches),
                    paging_complete=True, scope=NOTE)
        return result_envelope(matches, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Unverified Vinnies data: {exc}", meta())


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(LICENCE)
        print(f"{info['returned']} of {info['listed']} entries. {NOTE}")
        for src in [info, info["sitemap"]] + ([info["shop"]] if "shop" in info else []):
            print(src["source_url"], "retrieved", src["retrieved_at"])
        for row in data["results"]:
            print(row["name"], row["address"], "--shop", row["slug"])
            print(row["url"], "modified", row["page_modified"])
            if "displayed_hours" in row:
                for day, hours in row["displayed_hours"].items():
                    print(day, hours)
                print("Public holidays:", row["public_holidays"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
