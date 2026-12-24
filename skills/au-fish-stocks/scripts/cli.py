#!/usr/bin/env python3
"""Read the stock status determination table of an Australian species report."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

BASE = "https://fish.gov.au/reports/species"
OWNER = "Fisheries Research and Development Corporation"
LICENCE = "CC BY 3.0 AU"
WARNING = ("Historical report table only. Assessment data may be older than publication. "
           "Current conditions, fishing rules and permissions unknown.")
HEADERS = ["Jurisdiction", "Stock", "Stock status", "Indicators"]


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


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def parse(page, url):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete, paged or unexpected species report")
    empty_page.no_next_page(page)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    name, = re.findall(r'data-share-title="([^"]+)"', page)
    species = clean(name)
    stamp, = re.findall(r'>Published</span>\s*<span[^>]*>([^<]+)</span>', page)
    published = datetime.strptime(stamp, "%B %Y").date()
    if (not species or clean(heading) != f"{species} ({published.year})"
            or published > datetime.now(timezone(timedelta(hours=10))).date()):
        raise ValueError("Unverified species or publication date")
    count, = re.findall(r"No\. of stocks \(([0-9]+)\)", page)
    chart, = re.findall(r'role="img" aria-label="([0-9]+ [a-z, 0-9]+)"', page)
    table, = re.findall(r'<table class="sortable-table [^"]*">(.*?)</table>', page, re.S)
    header, *body = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if ([clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)] != HEADERS
            or not body or int(count) != len(body) or table.count("<tr") != len(body) + 1):
        raise ValueError("Changed columns or stock count")
    rows = []
    seen = set()
    for tr in body:
        place, stock, label, indicators = [clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
        if (not place or not stock or not label or tr.count("<td") != 4 or (place, stock) in seen):
            raise ValueError("Incomplete or duplicated stock")
        seen.add((place, stock))
        rows.append(dict(jurisdiction=place, stock=stock, stock_status=label, indicators=indicators or None))
    counts = Counter(r["stock_status"].lower() for r in rows)
    if sorted(chart.split(", ")) != sorted(f"{n} {key}" for key, n in counts.items()):
        raise ValueError("Overview and determination table disagree")
    warning = WARNING
    if species == "Barramundi" and "South-East Coast stock" in clean(page) and re.search(
            r"South-East Coast stock[^.]+is undefined\.", clean(page)):
        warning += (" The report introduction calls the South-East Coast stock undefined. "
                    "Use the table label only with this discrepancy disclosed.")
    return species, published.strftime("%Y-%m"), rows, warning


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("species", help="exact species report URL slug, e.g. barramundi")
    parser.add_argument("--stock", help="substring of the published stock name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        slug = args.species.lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", slug):
            raise Invalid("Use the species slug from a fish.gov.au report URL")
        if args.stock is not None and not plain(args.stock):
            raise Invalid("Supply a nonblank stock name")
        url += "/" + slug
        page = nzfetch.fetch_text(url, allowed_hosts={"fish.gov.au"}, timeout=16, max_bytes=1_500_000, same_page=True)
        species, stamp, rows, warning = parse(page, url)
        query = plain(args.stock)
        matches = [r for r in rows if query in plain(r["stock"])]
        if not matches:
            raise Invalid("No matching stock in this report. Omit --stock for all listed stocks.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(species=species, published=stamp, total=len(rows), returned=len(matches),
                    paging_complete=True, warning=warning)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify fish report: {exc}", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(f"{OWNER} - {LICENCE} | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['species']} published {m['published']} | {m['returned']}/{m['total']} stocks")
        print(m["warning"])
        for row in data["results"]:
            print(row["jurisdiction"], row["stock"], row["stock_status"],
                  row["indicators"] or "indicators unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
