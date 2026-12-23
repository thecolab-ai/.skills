#!/usr/bin/env python3
"""Read New Zealand Winegrowers directory listings and cellar door addresses."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nzwine.com"
DIRECTORY = ROOT + "/en/winery-directory/"
PROFILE = ROOT + "/en/winery/"
REGIONS = ("northland", "auckland", "waikato-bay-of-plenty", "gisborne", "hawkes-bay",
           "wairarapa", "marlborough", "nelson", "north-canterbury", "central-otago",
           "waitaki-valley", "other")
FACILITIES = {"cellar-door": "Cellar Door", "restaurant": "Restaurant",
              "experiences": "Experiences", "accommodation": "Accommodation"}
WARNING = ("Undated listings. A region filter may match a winery with facilities elsewhere. "
           "Check the profile address. Unlisted facilities, hours and availability are unknown.")
SLUG = r"[a-z0-9][a-z0-9-]*"
PAGE_SIZE = 50


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def fetch(url):
    data = nzfetch.fetch_text(url, max_bytes=1_000_000, allowed_hosts={"www.nzwine.com"}, timeout=12)
    if "</html>" not in data or "\ufffd" in data or '<link rel="canonical" href="' + html.escape(url) + '"' not in data:
        raise ValueError("Incomplete or unexpected NZ Wine page")
    return data


def listing(block):
    match = re.fullmatch(
        rf'\s*<a href="/en/winery/({SLUG})" class="item-title theme-link">([^<]+)</a>\s*'
        r'(?:<ul class="o-list--reset o-list--inline icon-list-items">(.+?)</ul>\s*)?', block, re.S)
    if not match or not clean(match[2]):
        raise ValueError("Changed winery listing")
    icons = match[3] or ""
    icon = r'<li><span class="iconf-[\w-]+" title="([^"]+)"></span></li>'
    labels = re.findall(icon, icons)
    if (re.sub(icon, "", icons).strip() or (icons and not labels)
            or not set(labels) <= set(FACILITIES.values())):
        raise ValueError("Unknown visitor facility")
    return dict(name=clean(match[2]), slug=match[1], profile_url=PROFILE + match[1],
                listed_facilities=labels)


def directory(url, region):
    rows = []
    total = None
    for page in range(1, 11):
        data = fetch(url if page == 1 else f"{url}&page={page}")
        selected = re.findall(r'value="([^"]+)" data-status-value="[^"]+"\s+checked\s*/>', data)
        blocks = re.findall(r'<div class="c-winery-directory__item-content">(.*?)</div>', data, re.S)
        if (selected != [region] or not blocks or len(blocks) > PAGE_SIZE
                or len(blocks) != data.count('class="c-winery-directory__item"')
                or len(blocks) != data.count('class="item-title theme-link"')):
            raise ValueError("Missing or incomplete region results")
        rows.extend(listing(block) for block in blocks)
        ranges = re.findall(r'Displaying (\d+) to (\d+) of (\d+)', data)
        following = re.findall(r'href="([^"]+)" class="u-ml">Next</a>', data)
        if ranges:
            first, last, count = map(int, ranges[0])
            if (len(set(ranges)) != 1 or first != (page - 1) * PAGE_SIZE + 1
                    or last != len(rows) or last != min(page * PAGE_SIZE, count)
                    or total not in (None, count)):
                raise ValueError("Directory page range or total changed")
            total = count
        elif page != 1 or 'c-pagination' in data or len(rows) >= PAGE_SIZE:
            raise ValueError("Missing directory page range")
        else:
            total = len(rows)
        if len(rows) == total:
            if following or 'c-pagination__next-link' in data:
                raise ValueError("Unexpected additional page")
            if len({r["slug"] for r in rows}) != total:
                raise ValueError("Duplicate winery profile")
            return rows, page
        if set(map(html.unescape, following)) != {f"{url}&page={page + 1}#active-top"}:
            raise ValueError("Missing or changed next page")
    raise ValueError("Too many directory pages")


def profile(url):
    data = fetch(url)
    header = re.search(r'<h1 class="u-h1 js-winery-name u-text--center ss360-title">([^<]+)</h1>\s*'
                       r'<div class="c-layout-header__lede u-text--center u-weight--bold u-mb--large">'
                       r'([^<]*)</div>', data)
    addresses = re.findall(r'<h4 class="c-winery-visit__item-subtitle">Cellar door address</h4>\s*'
                           r'<p class="c-winery-visit__item-text">(.*?)</p>', data, re.S)
    if (not header or not clean(header[1]) or data.count("Cellar door address") != len(addresses)
            or len(addresses) > 1):
        raise ValueError("Changed winery profile")
    address = re.sub(r"<br\s*/?>", ", ", addresses[0]) if addresses else ""
    if "<" in address:
        raise ValueError("Unexpected markup in address")
    return dict(name=clean(header[1]), profile_url=url, profile_region=clean(header[2]) or None,
                cellar_door_address=clean(address) or None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    search = subs.add_parser("list")
    search.add_argument("region", choices=REGIONS)
    search.add_argument("--facility", choices=FACILITIES)
    search.add_argument("--name", help="winery name substring")
    detail = subs.add_parser("profile")
    detail.add_argument("slug")
    for sub in (search, detail):
        sub.add_argument("--json", action="store_true")
    url = DIRECTORY

    def meta():
        return provenance(url, "New Zealand Winegrowers")

    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            term = fold((args.name or "").strip())
            if args.name is not None and not any(c.isalnum() for c in term):
                raise InputError("Supply a winery name")
            url += "?filter-region=" + args.region
            rows, pages = directory(url, args.region)
            matches = [r for r in rows if term in fold(r["name"]) and
                       (not args.facility or FACILITIES[args.facility] in r["listed_facilities"])]
            if not matches:
                raise InputError("No matching directory listings for these filters")
        else:
            if not re.fullmatch(SLUG, args.slug):
                raise InputError("Use the profile slug returned by list")
            url = PROFILE + args.slug
            rows = matches = [profile(url)]
            pages = 1
        result = result_envelope(matches, dict(meta(), total=len(matches), scanned=len(rows),
                                                pages=pages, paging_complete=True, update_date=None,
                                                warning=WARNING))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(WARNING)
        print(f"{len(matches)} of {len(rows)} results across {pages} page(s), complete")
        for row in matches:
            if args.command == "list":
                print(row["name"], row["slug"], ", ".join(row["listed_facilities"]) or "facilities unknown",
                      row["profile_url"], sep=" — ")
            else:
                print(row["name"], row["profile_region"] or "region unknown", sep=" — ")
                print("Cellar door address", row["cellar_door_address"] or "unknown")
        print("New Zealand Winegrowers", url, "retrieved", result["meta"]["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
