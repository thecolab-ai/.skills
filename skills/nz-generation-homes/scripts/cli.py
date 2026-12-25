#!/usr/bin/env python3
"""Find Generation Homes package URLs or read a single advertised package."""
import argparse
import unicodedata
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Generation Homes"
HOST = "www.generation.co.nz"
BASE = "https://" + HOST
HOME = BASE + "/house-and-land-packages"
REGIONS = ("northland", "auckland-north", "auckland-south", "hamilton-waikato-north", "waikato-central",
           "bay-of-plenty", "central-north-island", "canterbury", "southern-lakes")
PACKAGE = re.compile(re.escape(BASE) + "/(" + "|".join(REGIONS) + r")/house-and-land-packages/([a-z0-9-][a-z0-9.-]*)")
NS = "{*}"  # Match XML elements independently of the namespace prefix.
NOTE = ("Page modification dates only. Availability, final pricing and package inclusions unknown. "
        "URL words may omit the town or differ from the title. No independent inventory total.")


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


def stamp(raw):
    value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if value.utcoffset() is None or value > datetime.now(timezone.utc):
        raise ValueError("Missing timezone or future package date.")
    return value


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000, same_page=True)
    if final != url:
        raise ValueError("Package or sitemap redirected.")
    return data.decode("utf-8")


def child(page, region):
    root = ET.fromstring(page)
    if root.tag.split("}")[-1] != "sitemapindex":
        raise ValueError("Missing regional index.")
    target = re.escape(BASE + "/" + region) + r"/sitemaps-2-section-houseAndLandPackages-\d+-sitemap.xml"
    links = [node.text for node in root.findall(NS + "sitemap/" + NS + "loc")]
    url, = [v for v in links if v and "houseAndLandPackages" in v]
    if not re.fullmatch(target, url):
        raise ValueError("Unexpected package sitemap.")
    return url


def listing(page, region):
    root = ET.fromstring(page)
    if (root.tag.removeprefix("{http://") != "www.sitemaps.org/schemas/sitemap/0.9}urlset" or len(root) >= 50000
            or any((text or "").strip() for text in (root.text, *(item.tail for item in root)))):
        raise ValueError("Missing or potentially capped package sitemap.")
    if not len(root):
        raise ValueError("The package sitemap has no links, which does not confirm that there are no packages.")
    rows, seen = [], set()
    for item in root:
        loc, = item.findall(NS + "loc")
        modified, = item.findall(NS + "lastmod")
        match = PACKAGE.fullmatch(loc.text or "")
        if item.tag.split("}")[-1] != "url" or not match or match[1] != region or loc.text in seen:
            raise ValueError("Duplicate or unexpected package link.")
        seen.add(loc.text)
        rows.append(dict(url=loc.text, slug=match[2], modified=stamp(modified.text or "").isoformat()))
    return rows


def clean(text):
    return " ".join(html.unescape(text).split())


def details(page, url):
    if ("</html>" not in page or "\ufffd" in page or
            re.findall(r'<link href="([^"]+)" rel="canonical">', page) != [url]):
        raise ValueError("Incomplete or unexpected package page.")
    title, = re.findall(r"<h1 [^>]+>([^<]+)</h1>", page)
    modified, = re.findall(r'"dateModified":"([^"]+)"', page)
    published, = re.findall(r'"datePublished":"([^"]+)"', page)
    if not clean(title) or stamp(published) > stamp(modified):
        raise ValueError("Missing name or inconsistent page dates.")
    prices = re.findall(r'id="title-price">\s*<span class="price\s*">\s*(\$[1-9]\d{0,2}(?:,\d{3})*)\s*</span>\s*</div>', page)
    if len(prices) != 2 or prices[0] != prices[1] or page.count('id="title-price"') != 2:
        raise ValueError("No matching, unqualified package prices.")
    values = re.findall(r'src="/assets/images/([a-zA-Z]+).svg"[^>]*>\s*'
                        r'<span class="flex items-center mx-auto !text-14">([^<]+)</span>', page)
    labels = ["floorArea", "beds", "bath", "living", "garage"]
    if [k for k, v in values] != labels * 2 or values[:5] != values[5:]:
        raise ValueError("Unrecognised or inconsistent property measurements.")
    floor, beds, baths, living, garage = [clean(v) for _, v in values[:5]]
    fields = re.findall(r'<div class="font-bold basis-1/3[^"]*">([^<]+)</div>\s*'
                        r'<div class=" basis-2/3">([^<]*)</div>', page)
    if [k for k, v in fields] != ["Plan:", "Levels:", "Lot size:", "Region:", "Subdivision:",
                                  "Town:", "Lot Number:", "Location:"]:
        raise ValueError("Changed package details.")
    info = {k[:-1].lower().replace(" ", "_"): clean(v) or None for k, v in fields}
    lot = info.pop("lot_size") or ""
    if (not all(re.fullmatch(r"[1-9]\d*(?:\.\d+)? ㎡", a) for a in (floor, lot)) or
            not all(re.fullmatch(r"\d+(?:\.5)?", a) for a in (beds, baths, living, garage))):
        raise ValueError("Unknown units or room counts.")
    banner = page.split("<h1 ", 1)[1].split("Plan:</div>", 1)[0]
    badges = re.findall(r'<span class="uppercase text-center [^"]*">([^<]+)</span>', banner)
    return dict(title=clean(title), url=url, published=published, modified=modified,
                price_nzd=prices[0][1:].replace(",", ""), floor_m2=floor.split()[0], lot_m2=lot.split()[0],
                beds=beds, baths=baths, living=living, garage=garage, labels=list(map(clean, badges)), **info)


def run(argv):
    meta = provenance(HOME, OWNER, licence="Copyright Generation Homes")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
        search = commands.add_parser("search", allow_abbrev=False)
        search.add_argument("region", choices=REGIONS)
        search.add_argument("words", nargs="?", help="words in the URL slug")
        show = commands.add_parser("show", allow_abbrev=False)
        show.add_argument("url")
        for sub in (search, show):
            sub.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.command == "search":
            terms = plain(args.words).split()
            if args.words is not None and not terms:
                raise Invalid("Enter non-empty URL words.")
            index = BASE + "/" + args.region + "/sitemaps-2-sitemap.xml"
            meta.update(source_url=index)
            url = child(fetch(index), args.region)
            meta.update(source_url=url, index_url=index)
            time.sleep(5)
            all_rows = listing(fetch(url), args.region)
            rows = [r for r in all_rows if all(t in plain(r["slug"]) for t in terms)]
            meta.update(listed=len(all_rows), scope="This regional package sitemap only")
            if not rows:
                raise Invalid("No matching URL words. Package availability unknown.")
        else:
            url = args.url
            if not PACKAGE.fullmatch(url):
                raise Invalid("Use the exact HTTPS package URL from search.")
            meta.update(source_url=url)
            rows = [details(fetch(url), url)]
        newest = max(stamp(r["modified"]) for r in rows)
        meta.update(provenance(url, OWNER, latest_data=newest.isoformat()), note=NOTE, total=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify Generation Homes data: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["total"], "matches of", meta.get("listed", 1), meta["note"])
        for row in out["results"]:
            print(" | ".join(f"{key} {value}" for key, value in row.items()))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
