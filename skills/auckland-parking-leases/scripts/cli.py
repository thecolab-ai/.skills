#!/usr/bin/env python3
"""Read Auckland Transport's monthly parking lease listings."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import unstruck_prices, visible_html
from nztime import NZ

URL = "https://at.govt.nz/driving-and-parking/monthly-parking-leases/lease-car-park-locations"
OWNER = "Auckland Transport"
LICENCE = "© Auckland Transport. Personal, non-commercial use only."
WARNING = ("All listed sites, subject to availability. Vacancies and current access unknown. "
           "Prices as published, not a quote. Auckland Council now manages this service.")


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normal(value):
    return plain(value)


def directory(index):
    sections = re.findall(r"<at-accordion-section>(.*?)</at-accordion-section>", index, re.S)
    entries = []
    for section in sections:
        area, = re.findall(r"<at-accordion-toggle\b[^>]*>(.*?)</at-accordion-toggle>", section, re.S)
        links = re.findall(r'<a href="#([\w-]+)"[^>]*>(.*?)</a>', section, re.S)
        if not links or not text(area):
            raise ValueError("Missing area or car park in lease index")
        entries.extend((text(area), key, text(label)) for key, label in links)
    if (not entries or len(entries) != index.count('href="#')
            or len(entries) != len({e[1] for e in entries})):
        raise ValueError("Unexpected or duplicate lease index entries")
    return entries


def paragraphs(body):
    parts = re.findall(r"<p>(.*?)</p>", body, re.S)
    if not parts or len(parts) != len(re.findall(r"<p\b", body)) or not all(map(text, parts)):
        raise ValueError("Missing or incomplete car park information")
    if text(re.sub(r"<p>.*?</p>", "", body, flags=re.S)):
        raise ValueError("Unrecognised information outside lease paragraphs")
    return list(map(text, parts))


def listing(name, block):
    headings = re.findall(r"<h5>(.*?)</h5>", block, re.S)
    banners = re.findall(r'<at-page-banner\b[^>]*title-text="([^"]+)"', block)
    if len(banners) != block.count("<at-page-banner"):
        raise ValueError("Unrecognised lease notice")
    if headings == ["Monthly lease options and prices", "Car park details"]:
        description, prices, details = map(paragraphs, re.split(r"<h5>.*?</h5>", block, flags=re.S))
        if any("$" in p for p in description + details):
            raise ValueError("Unexpected cost outside monthly lease options")
        for price in prices:
            if not re.fullmatch(r"[^$]+: \$\d+(?:\.\d{2})?\.?", price):
                raise ValueError("Missing or changed monthly price")
    elif not headings and "is closed" in text(block) and "$" not in text(block):
        description, prices, details = paragraphs(block), None, []
    else:
        raise ValueError("Missing monthly lease options or closure information")
    return dict(name=name, notices=list(map(html.unescape, banners)), description=description,
                monthly_options=prices, details=details)


def parse(page, today):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    pagination = (r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|(?:[?&]|&amp;)page=\d+"""
                  r"""|href\s*=\s*["'][^"']*/page/\d+\b|>\s*(?:load|show)\s+more\s*<""")
    if ("</html>" not in page or "�" in page or re.search(pagination, page, re.I)
            or "<title>Car parks with monthly lease options</title>" not in page):
        raise ValueError("Unexpected or incomplete lease page")
    stamp, = re.findall(r'Last updated <time datetime="([^"]+)">([^<]+)</time>', page)
    updated = date.fromisoformat(stamp[0])
    if updated.strftime("%d/%m/%Y") != stamp[1] or updated > today:
        raise ValueError("Lease page date inconsistent or in the future")
    _, body = page.split("All lease car parks by area</h2>")
    body, _ = body.split("Last updated <time")
    index, areas = body.split("</at-accordion>")
    if index.strip() == "<at-accordion>" and not areas.strip():
        return [], updated.isoformat(), []
    expected = directory(index)
    regions = {region for region, _, _ in expected}
    details = {}
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", areas, flags=re.S)
    if text(parts[0]) or len(parts) == 1:
        raise ValueError("Unexpected lease area information")
    for area, group in zip(parts[1::2], parts[2::2]):
        parks = re.split(r'<h3><a id="([\w-]+)"></a>(.*?)</h3>', group, flags=re.S)
        # A known area can lose its only detail block. Its indexed sites
        # will be reported as skipped below, just like other missing sites.
        if (text(parks[0]) or (len(parks) == 1 and text(area) not in regions)
                or group.count("<h3") != len(parks) // 3):
            raise ValueError("Missing or unknown lease park heading")
        for key, heading, block in zip(parks[1::3], parks[2::3], parks[3::3]):
            if key in details:
                raise ValueError("Duplicate car park detail anchor")
            details[key] = (text(area), text(heading), block)
    if details.keys() - {key for _, key, _ in expected}:
        raise ValueError("Extra car park outside index")
    rows, skipped = [], []
    for region, key, label in expected:
        name = label.split(",")[0]
        if key not in details or details[key][:2] != (region, name):
            skipped.append(label)
            continue
        try:
            row = listing(name, details[key][2])
        except ValueError:
            skipped.append(label)
            continue
        row.update(area=region, index_label=label, link=URL + "#" + key)
        rows.append(row)
    return rows, updated.isoformat(), skipped


def matches_site(row, term):
    if any(term in normal(field) for field in
           [row["index_label"], row["area"], *row["description"], *row["notices"], *row["details"]]):
        return True
    # In a price line "allocated" must not also select "unallocated".
    pattern = r"(?<!\w)" + re.escape(term)
    if term[-1:].isdigit():
        pattern += r"(?!\d|\.\d)"
    return any(re.search(pattern, normal(option)) for option in row["monthly_options"] or [])


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts={"at.govt.nz"}, max_bytes=1_000_000, timeout=15)
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Name, area, description, monthly option, notice or car park detail")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = normal(" ".join((args.query or "").split()))
        if args.query is not None and not term:
            raise InputError("Enter a non-empty search term")
        page = fetch_page(URL)
        today = datetime.now(NZ).date()
        rows, updated, skipped = parse(page, today)
        if not rows and re.search(r"unavailable|unable to load|could not load|under maintenance|access denied|"
                                  r"something went wrong|temporarily offline|service error|not available|bad gateway",
                                  text(page), re.I):
            raise ValueError("Source unavailable")
        warning = WARNING
        if (today - date.fromisoformat(updated)).days > 365:
            warning = "Page over 365 days old. " + warning
        matches = [r for r in rows if matches_site(r, term)]
        if skipped:
            warning += f" Skipped {len(skipped)} unverifiable sites: " + ", ".join(skipped)
        elif not rows:
            warning += " No lease car parks listed. Space availability unknown."
        elif not matches:
            raise InputError("No matching monthly lease listing")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(total=len(matches), listed=len(rows) + len(skipped), paging_complete=not skipped,
                    skipped_count=len(skipped), skipped=skipped, currency="NZD",
                    timezone="Pacific/Auckland", warning=warning)
        if skipped and not matches:
            return error_envelope(6, "Cannot verify matches. " + warning, meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check lease page format: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(LICENCE, URL)
        print(f'Updated {m["latest_data"]}, retrieved {m["retrieved_at"]}')
        print(f'{m["total"]} matches of {m["listed"]} on one page | NZD/month | Pacific/Auckland')
        print(m["warning"])
        for row in data["results"]:
            print(f'\n{row["area"]} / {row["index_label"]}')
            print(*row["notices"], *row["description"], *(row["monthly_options"] or ["Price unknown"]),
                  *row["details"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
