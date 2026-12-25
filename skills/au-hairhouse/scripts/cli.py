#!/usr/bin/env python3
"""Read Hairhouse Australian branch links and in-salon starting prices."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.hairhouse.com.au"
ROOT = "https://" + HOST + "/store/"
INDEX = ROOT + "sitemap.xml"
SLUG = re.compile("[a-z0-9][a-z0-9-]{0,99}")
TERMS = "Hairhouse website terms apply. No open licence identified."
SECTIONS = {"Cut & Style": 3, "Styling": 4, "Colour": 7}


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
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=12, same_page=True)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing text")
    return value.strip()


def directory(xml):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.rpartition("}")
    if tag != "urlset" or not ns.endswith("/schemas/sitemap/0.9"):
        raise ValueError("unexpected store sitemap")
    rows = []
    for child in root:
        url = text(child.findtext(ns + "}loc"))
        slug = url.removeprefix(ROOT)
        if child.tag != ns + "}url" or not url.startswith(ROOT) or not SLUG.fullmatch(slug):
            raise ValueError("unexpected store URL")
        stamp = text(child.findtext(ns + "}lastmod"))
        date = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%f%z")
        if date > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise ValueError("future sitemap timestamp")
        rows.append(dict(branch=slug, url=url, lastmod=stamp))
    if not rows or len({r["branch"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate branch list")
    return rows


def branch_info(page, url):
    scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    branch, = (r for r in (empty_page.no_error(json.loads(one)) for one in scripts)
               if isinstance(r, dict) and r.get("@type") == "HealthAndBeautyBusiness")
    name = text(branch["name"])
    address = branch["address"]
    headings = re.findall(r"<h2[^>]*>([^<]* salon services)</h2>", page)
    if ("</html>" not in page or branch["url"] != url or branch["@id"] != url
            or address["addressCountry"] != "AU" or list(map(unescape, headings)) != [name + " salon services"]):
        raise ValueError("branch mismatch or no published salon menu")
    return dict(name=name, locality=text(address["addressLocality"]), state=text(address["addressRegion"]),
                postcode=text(address["postalCode"]))


def prices(page):
    empty_page.whole_list(page)
    _, *blocks = re.split(r'<div class="_serviceBlock_[\w]+">', page)
    rows, seen = [], set()
    for block in blocks:
        heading = re.match(r'<div><h3[^>]*>([^<]+)</h3>', block)
        if not heading:
            raise ValueError("unrecognised menu heading")
        section = unescape(heading[1])
        items = re.findall(r'(?:<p class="[^"]*_textTitle_\w+[^"]*">([^<]+)</p>\s*)?'
                           r'<div class="_listItem_\w+">(.*?)</div>', block, re.S)
        if section in seen or SECTIONS.get(section) != len(items):
            raise ValueError("unexpected salon section or service count")
        seen.add(section)
        if sum(bool(title) for title, _ in items) != block.count("_textTitle_"):
            raise ValueError("unmatched service heading")
        for title, item in items:
            service, raw = re.findall(r"<p[^>]*>(.*?)</p>", item, re.S)
            price = None
            if raw != "POA":
                match = re.fullmatch(r'<span[^>]*>from</span><span>\$([1-9]\d*\.\d{2})</span>', raw)
                if not match:
                    raise ValueError("unrecognised price or qualifier")
                price = match[1]
            if "<" in service:
                raise ValueError("unexpected service markup")
            service = text(unescape(service))
            if "smoothing" in service.casefold() and not title:
                raise ValueError("missing styling qualification")
            if title:
                service = f"{text(unescape(title))} {service}"
            rows.append(dict(section=section, service=service,
                             qualifier="from" if price else "POA", from_aud=price))
    if (seen != set(SECTIONS) or len(rows) != page.count('class="_listItem_')
            or len({(r["section"], r["service"]) for r in rows}) != len(rows)):
        raise ValueError("incomplete or duplicated salon menu")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="command", required=True)
    branches = actions.add_parser("branches")
    branches.add_argument("query", nargs="?", help="part of branch URL name")
    menu = actions.add_parser("menu", allow_abbrev=False)
    menu.add_argument("branch", help="exact branch from branches")
    menu.add_argument("--service", dest="query", help="part of a service name")
    for action in (menu, branches):
        action.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, "Hairhouse", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if args.query is not None and (not plain(args.query) or len(args.query.strip()) > 100):
            raise Invalid("enter a phrase of 1–100 characters")
        if args.command == "branches":
            rows = directory(fetch(url))
            field = "branch"
            info = dict(meta(), scope="Store sitemap only. Lastmod dates apply to entries. Salon coverage unknown.")
        else:
            if not SLUG.fullmatch(args.branch):
                raise Invalid("use a branch slug from branches")
            url = ROOT + args.branch
            page = fetch(url)
            info = dict(meta(), **branch_info(page, url), currency="AUD",
                        scope="Displayed salon menu only. Undated starting prices or POA. "
                              "Final price, freshness and appointment availability unknown.")
            rows = prices(page)
            field = "service"
        info.update(total=len(rows), paging_complete=True)
        if args.query is not None:
            term = plain(args.query)
            rows = [r for r in rows if term in plain(r[field])]
            if not rows:
                raise Invalid(f"No matching {field} in this listing.")
        info["returned"] = len(rows)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify branch listing ({exc})", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{info['returned']} of {info['total']}. {info['scope']}")
        if "name" in info:
            print(info["name"], info["locality"], info["state"], info["postcode"])
        for row in result["results"]:
            if "branch" in row:
                print(row["branch"], row["lastmod"], row["url"])
            else:
                price = "from AUD " + row["from_aud"] if row["from_aud"] else "POA"
                print(row["section"], row["service"], price, sep=" | ")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
