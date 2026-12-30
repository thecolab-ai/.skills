#!/usr/bin/env python3
"""Read NSW SES Local plans and guides links for one council area."""
import html
import unicodedata
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

ROOT = "https://www.ses.nsw.gov.au"
INDEX = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/local-information/"
OWNER = "NSW State Emergency Service"
CREDIT = "© State of New South Wales (NSW State Emergency Service) 2023"
NOTICE = ("Links only. Page modification time from sitemap. Document dates, "
          "availability and currency unknown. No warnings, evacuation directions or property assessment.")
# XML namespace identifier only. No requests to the namespace host.
SITEMAP_SCHEMA = "www.sitemaps.org/schemas/sitemap/0.9"


def has_pagination(page, url):
    if NEXT_PAGE.search(page) or re.search(r"""\bclass\s*=\s*['"](?:[^'"<>]*\s)?pager""", page, re.I):
        return True
    # Numbered links may omit rel=next. Ignore links to other directories.
    for href in re.findall(r"""<a\b[^>]*?\shref\s*=\s*['"]([^'"<>]+)['"]""", page, re.I):
        href = unescape(href).partition("#")[0]
        if re.search(r"[?&]page=\d+", href, re.I):
            path = href.partition("?")[0]
            if urljoin(url, path).rstrip("/") == url:
                return True
    return False


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def area_name(name):
    # Drupal omits short words from the published names in council URLs.
    name = plain(name).removeprefix("the ").removesuffix(" council").removesuffix(" lga")
    return name.replace("city of ", "city ").replace(" ", "-")


def resolve(xml, term, now, skipped):
    root = ET.fromstring(xml)
    NS, _, _ = root.tag.partition("}")
    if NS.removeprefix("{http://") != SITEMAP_SCHEMA or not NS.startswith("{http://"):
        raise ValueError("Unexpected sitemap namespace")
    NS += "}"
    if root.tag != NS + "urlset" or any(child.tag != NS + "url" for child in root):
        raise ValueError("Unexpected sitemap or multiple pages")
    areas = {}
    for number, item in enumerate(root, 1):
        locations = item.findall(NS + "loc")
        if len(locations) != 1 or not locations[0].text:
            skipped.append(f"sitemap entry {number}")
            continue
        loc = locations[0]
        if not loc.text.startswith(PREFIX):
            continue
        slug = loc.text[len(PREFIX):]
        if not re.fullmatch("[a-z0-9-]+", slug):
            skipped.append(f"sitemap entry {number}")
            continue
        stamps = item.findall(NS + "lastmod")
        if len(stamps) != 1 or not stamps[0].text or slug in areas:
            skipped.append("sitemap " + slug)
            areas[slug] = None
        else:
            areas[slug] = stamps[0].text
    if not areas:
        raise ValueError("Missing local information directory")
    # Keep literal URL names ahead of council aliases, including "the-".
    if term not in areas:
        term = area_name(term)
    matches = [term] if term in areas else [k for k in areas if k.replace("-", "") == term.replace("-", "")]
    if not matches:
        matches = [k for k in areas if term in k]
    if not matches:
        if skipped:
            raise ValueError("Incomplete sitemap. Skipped " + ", ".join(skipped))
        raise InputError("No matching council URL name. Check " + PREFIX.rstrip("/"))
    if len(matches) > 1:
        raise InputError("Ambiguous area. Matches include " + ", ".join(sorted(matches)[:8]))
    slug, = matches
    stamp = areas[slug]
    if stamp is None:
        raise ValueError("Missing date or duplicate sitemap record for " + slug)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > now:
        raise ValueError("Local information page undated or future dated")
    return PREFIX + slug, stamp, len(areas)


def plan_cards(section, url, skipped):
    header, *cards = section.split('<div class="nsw-card__title">')
    if ("<a " in header or section.count("nsw-card__title") != len(cards)
            or re.search(r"unavailable|under maintenance|unable to load", section, re.I)):
        raise ValueError("Unexpected local plans layout or outage")
    rows = []
    seen = set()
    for number, card in enumerate(cards, 1):
        label = f"plan card {number}"
        match = re.match(r'\s*<a href="([^"]*)" target="_blank">([^<]*)</a>\s*</div>', card)
        if not match or card.count("<a ") != 1:
            text = re.search(r'<a\b[^>]*>([^<]*)</a>', card.partition("</div>")[0])
            skipped.append(unescape(text[1]).strip() if text and text[1].strip() else label)
            continue
        title = unescape(match[2]).strip()
        try:
            target = urljoin(url, unescape(match[1]))
            parsed = urlsplit(target)
        except ValueError:
            skipped.append(title or label)
            continue
        if (not title or parsed.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+\.gov\.au", parsed.netloc)
                or parsed.query or not parsed.path.lower().endswith(".pdf") or "\\" in target or target in seen):
            skipped.append(title or label)
            continue
        seen.add(target)
        rows.append(dict(title=title, url=target))
    if not rows:
        raise ValueError("Missing or unreadable local plan cards")
    return rows


def flood_insights(page, skipped):
    section = page.partition("<h2>Local Flood Insights</h2>")[2].partition('<div class="nsw-component-wrapper')[0]
    cards = section.split('<div class="nsw-card__title">')[1:]
    insights = []
    seen = set()
    for number, card in enumerate(cards, 1):
        match = re.match(r'\s*<a href="([^"]+)" target="_blank">([^<]+)</a>', card)
        title = unescape(match[2]).strip() if match else ""
        if (title and match[1] not in seen
                and re.fullmatch(r"https://storymaps\.arcgis\.com/stories/[0-9a-f]{32}", match[1])):
            seen.add(match[1])
            insights.append(dict(title=title, url=match[1]))
        else:
            skipped.append(title or f"Local Flood Insights card {number}")
    return insights


def links(page, url, skipped):
    if ("</html>" not in page or "\ufffd" in page or has_pagination(page, url)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete, wrong or paged local information")
    name, = re.findall(r'<h1\b[^>]*>\s*<div class="notranslate">([^<]+)</div>\s*</h1>', page)
    if (plain(name).replace(" ", "-") != url.removeprefix(PREFIX)
            and area_name(name).replace("-", "") != url.removeprefix(PREFIX).replace("-", "")):
        raise ValueError("Council heading does not match local information URL")
    # These unincorporated areas omit the entire plans component. Confirm
    # both neighbouring sections before reporting no published links.
    if "Local plans and guides" not in page:
        area = url.removeprefix(PREFIX)
        next_heading = {
            "unincorporated-botany-bay-area": "Latest News",
            "unincorporated-sydney-harbour-area": "Latest News",
            "unincorporated-far-west-area": "Local SES units",
        }.get(area)
        gap = (r'<h2>Local Flood Insights</h2>(?:<p>(?:(?!</?p[ >]).)*</p>)*\s*(?:</div>\s*){4}'
               r'<div class="nsw-p-bottom-md">\s*<div class="views-element-container"></div>\s*'
               r'(?:</div>\s*){4}<div class="nsw-component-wrapper nsw-edge-to-edge [^"]+">\s*'
               r'(?:<(?:div|header)\b[^>]*>\s*)+<h2 class="nsw-h2 no-bottom-highlights[^"]*">([^<]+)</h2>')
        if (next_heading and plain(name).replace(" ", "-") == area
                and re.findall(gap, page) == [next_heading]
                and not re.search(r"\.pdf|unavailable|maintenance|unable to load", page, re.I)):
            return unescape(name).strip(), []
    if page.count(">Local plans and guides</h2>") != 1:
        raise ValueError("No unique Local plans and guides section. Coverage unknown.")
    section, = re.findall(r'<h2\b[^>]*>Local plans and guides</h2>(.*?)<div class="nsw-component-wrapper', page, re.S)
    return unescape(name).strip(), plan_cards(section, url, skipped)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ses.nsw.gov.au"}, timeout=16, max_bytes=1500000,
        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", help="council URL name or unique fragment")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        term = plain(args.area).replace(" ", "-")
        if not re.fullmatch("[a-z0-9][a-z0-9-]*", term):
            raise InputError("Supply words from the local information URL using spaces or hyphens")
        now = datetime.now(timezone.utc)
        skipped = []
        url, modified, count = resolve(fetch(INDEX), term, now, skipped)
        page = fetch(url)
        name, rows = links(page, url, skipped)
        insights = flood_insights(page, skipped)
        rivers = re.findall(r'<div class="catchment_name"[^>]*>([^<]+)</div>', page)
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=modified)
        meta.update(area=name, sitemap_url=INDEX, local_pages=count, total=len(rows), returned=len(rows),
                    skipped_count=len(skipped), skipped=skipped, flood_insights=insights,
                    river_catchments=[unescape(r).strip() for r in rivers if r.strip()],
                    paging_complete=True, partial=True, warning=NOTICE, document_dates=None)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} incomplete or duplicate records: " + ", ".join(skipped)
        if now - datetime.fromisoformat(modified.replace("Z", "+00:00")) > timedelta(days=366):
            meta["warning"] += " Page over 366 days old."
        if not rows:
            meta["warning"] += " No local plans listed. Check with NSW SES for current information."
        return result_envelope(rows, meta)
    except (ValueError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify SES local plans: "}.get(code, "")
        return error_envelope(code, prefix + str(exc), provenance(url, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(f"{meta['area']} | {meta['total']} links | page modified {meta['latest_data']}")
        print(CREDIT, meta["source_url"], "retrieved " + meta["retrieved_at"], meta["warning"], sep="\n")
        for r in data["results"]:
            print(r["title"], r["url"], sep=" | ")
        if meta["river_catchments"]:
            print("River catchments", ", ".join(meta["river_catchments"]), sep=" | ")
        for r in meta["flood_insights"]:
            print("Local Flood Insights", r["title"], r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
