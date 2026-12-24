#!/usr/bin/env python3
"""Find Auckland Live show pages or read one show's advertised details and times."""
import unicodedata
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.aucklandlive.co.nz"
BASE = "https://www.aucklandlive.co.nz/"
SHOW = BASE + "show/"
INDEX = BASE + "sitemap.xml"
MAP = BASE + "sitemap-0.xml"
SLUG = r"[a-z0-9-]+"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=4_000_000, expect_json=False)
    return body.decode("utf-8", "replace"), final


def locations(url, root, item):
    tree = ET.fromstring(fetch(url)[0])
    namespace, _, element = tree.tag.rpartition("}")
    if element != root or not namespace or not len(tree):
        raise ValueError("Unexpected or empty sitemap")
    for child in tree:
        loc = child.findtext(namespace + "}loc")
        if child.tag != namespace + "}" + item or not loc or not loc.startswith(BASE):
            raise ValueError("Unexpected sitemap entry")
        yield loc


def search(query):
    term = re.sub(r"\s+", "-", plain(query))
    if not re.fullmatch(SLUG, term) or not term.strip("-"):
        raise Invalid("Use words or part of a URL slug with letters, digits and hyphens")
    if list(locations(INDEX, "sitemapindex", "sitemap")) != [MAP]:
        raise ValueError("Sitemap paging changed")
    links = [u for u in locations(MAP, "urlset", "url") if u.startswith(SHOW)]
    if not links or len(links) != len(set(links)) or any(not re.fullmatch(SLUG, u[len(SHOW):]) for u in links):
        raise ValueError("Empty, duplicate or unrecognised show URLs")
    rows = [dict(slug=u[len(SHOW):], url=u) for u in links if plain(term) in plain(u[len(SHOW):])]
    if not rows:
        raise Invalid("No matching URL. Show coverage unknown.")
    return rows, len(links)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def details(page, url):
    if (f'rel="canonical" href="{url}"' not in page or "</html>" not in page or "\ufffd" in page
            or page.count('class="hero-information"') != 1):
        raise ValueError("Missing or incomplete Auckland Live show page")
    hero = page.split('class="hero-information">', 1)[1].split("</div>", 1)[0]
    title, = re.findall(r'<h1 class="heading">(.*?)</h1>', hero, re.S)
    show = dict(title=clean(title), url=url)
    for field in ("date", "price", "location"):
        text, = re.findall(fr'<p class="{field}"><span class="sr-only">[^<]+</span>(.*?)</p>', hero, re.S)
        show[field + "_label"] = clean(text)
    if not all(show.values()):
        raise ValueError("Incomplete advertised details")

    starts = []
    seen = set()
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        for node in json.loads(block).get("@graph", []):
            if "Event" not in node.get("@type", []) and "startDate" not in node:
                continue
            key = node["@id"]
            start = datetime.fromisoformat(node["startDate"])
            if (node["url"] != url or not key.startswith(url + "#performance-") or key in seen
                    or start.tzinfo is None or start.astimezone(NZ).utcoffset() != start.utcoffset()):
                raise ValueError("Unexpected performance ID, show URL or Auckland time")
            seen.add(key)
            starts.append(dict(start=node["startDate"], event_status=node.get("eventStatus")))
    show["performances"] = starts or None
    return show


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--search", help="find words in show URL names, including past events")
    mode.add_argument("--show", help="exact URL slug after /show/")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.show is None:
            url = MAP
            rows, total = search(args.search)
            note = "URL matches only, including past shows. Dates and current status unknown."
            meta = provenance(url, "Auckland Live")
            meta.update(index_url=INDEX, listed=total)
        else:
            if not re.fullmatch(SLUG, args.show):
                raise Invalid("Use an exact show slug")
            requested = SHOW + args.show
            url = requested
            page, final_url = fetch(requested)
            if not final_url.startswith(SHOW) or not re.fullmatch(SLUG, final_url[len(SHOW):]):
                raise ValueError("Redirected outside Auckland Live show pages")
            url = final_url
            row = details(page, url)
            rows = [row]
            note = ("Advertised NZD prices only. Performance list may be incomplete. "
                    "Ticket availability, fees and changes unknown.")
            meta = provenance(url, "Auckland Live", latest_data=row["date_label"])
            if url != requested:
                meta["requested_url"] = requested
            meta.update(time_zone="Pacific/Auckland", performances_listed=(
                len(row["performances"]) if row["performances"] else None))
        meta.update(matches=len(rows), partial=True, warning=note, paging_complete=True, updated_at=None)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            if str(exc).startswith("HTTP 404 "):
                code = 2
        message = "Missing or changed Auckland Live listing" if code == 6 else str(exc)
        result = error_envelope(code, message, provenance(url, "Auckland Live"),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"Auckland Live | {url} | retrieved {meta['retrieved_at']} | {note}")
        if args.show is None:
            print(f"{len(rows)} matches out of {total} show URLs")
            for item in rows:
                print(item["slug"], item["url"])
        else:
            print(row["title"], row["date_label"], row["location_label"], row["price_label"], sep=" | ")
            print("Auckland performance times:", meta["performances_listed"] or "unknown")
            for performance in row["performances"] or []:
                print(performance["start"], performance["event_status"] or "status unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
