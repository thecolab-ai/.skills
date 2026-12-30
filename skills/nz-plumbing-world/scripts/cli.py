#!/usr/bin/env python3
"""Read Plumbing World NZ branch listings or a selected branch's regular hours."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.plumbingworld.co.nz"
BASE = "https://" + HOST
INDEX = BASE + "/stores"
EXPECTED = (9, 56)
COMBINED = {"bay of plenty", "central plateau"}
NOTE = ("Personal use only. Undated directory. Regular hours in Pacific/Auckland time only. "
        "Holidays and temporary changes unknown. No confirmation of opening today.")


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def verify(page, *, listing=False):
    page = re.sub(r"<script\b.*?</script>", "", page, flags=re.I + re.S)
    if ("Plumbing World" not in page or "</html>" not in page or (not listing and "\ufffd" in page)
            or re.search(r"""\brel\s*=\s*['"]?next\b|next page|load more""", page, re.I)):
        raise ValueError("incomplete or paged response")


def directory(page, skipped=None):
    verify(page, listing=True)
    if skipped is None:
        skipped = []
    areas = re.findall(r'<a href="#location-1-(\d+)">(\d+)\) ([^<]+)</a><ul id="location-1-(\d+)">(.*?)</ul>',
                       page, re.S)
    if len(areas) != EXPECTED[0]:
        raise ValueError("changed region count")
    if page.count('class="store-link"') != sum(area[-1].count('class="store-link"') for area in areas):
        raise ValueError("unaccounted branch outside directory regions")
    rows = []
    slugs = set()
    for i, (key, number, region, tag, branch_list) in enumerate(areas, 1):
        region = clean(region)
        if not (key == number == tag == str(i) and region and "\ufffd" not in region):
            raise ValueError("unexpected region numbering")
        entries = re.findall(r'<li\b.*?</li>', branch_list, re.S)
        if not entries or len(entries) != branch_list.count("<li"):
            raise ValueError("incomplete region")
        for pos, entry in enumerate(entries, 1):
            match = re.fullmatch(r'<li class="store-link" data-store-id="[0-9]+"><a href="/([-a-z0-9]+)">'
                                 r'([^<]+)</a></li>', entry)
            # A damaged label can still identify a conflicting branch link.
            for slug in re.findall(r'<a href="/([-a-z0-9]+)"', entry):
                if slug in slugs:
                    raise ValueError("duplicate branch link")
                slugs.add(slug)
            label = clean(entry)
            if not match or not label or "\ufffd" in label:
                skipped.append(f"{region} entry {pos} ({label or 'unnamed'})")
                continue
            slug = match[1]
            rows.append(dict(region=region, branch=label, slug=slug, url=BASE + "/" + slug))
    if not rows or len(rows) + len(skipped) != EXPECTED[1]:
        raise ValueError("missing branches")
    return rows


def matches_region(term, region):
    # The directory groups these two areas together.
    name = plain(region)
    return term in name or (name == "bop/cent plateau" and term in COMBINED)


def detail(page, row):
    verify(page)
    name, = re.findall(r'<h1 itemprop="name">(.*?)</h1>', page, re.S)
    if clean(name) != row["branch"]:
        raise ValueError("branch heading mismatch")
    address, = re.findall(r'<div class="address"><h2>Address</h2>(.*?)<div class="opening-hours">', page, re.S)
    # Some pages repeat streetAddress for suburb. Wellington has a bare
    # postalCode attribute inside the region span. Preserve the visible digits.
    address = re.sub(r'(?<!<span) itemprop="postalCode">([0-9]{4})</span>',
                     r'</span><span itemprop="postalCode">\1</span>', address)
    fields = re.findall(r'<span itemprop="([a-zA-Z]+)">(.*?)</span>', address, re.S)
    keys = " ".join(k for k, _ in fields)
    if not re.fullmatch(r"(?:streetAddress )+(?:addressLocality )?addressRegion postalCode addressCountry", keys):
        raise ValueError("unexpected address fields")
    parts = [clean(v) for _, v in fields]
    phone, = re.findall(r'<a itemprop="telephone"[^>]*>(.*?)</a>', address, re.S)
    if not all(parts) or not re.fullmatch("[0-9]{4}", parts[-2]) or parts[-1] != "New Zealand" or not re.fullmatch(r"[0-9 ()+-]+", clean(phone)):
        raise ValueError("missing branch contact details")
    hours, = re.findall(r'<div class="opening-hours"><h2>Opening Hours</h2>(.*?)<div class="directions"', page, re.S)
    chunks = re.split(r'<h2 itemprop="name">(Trade|Winter) Hours</h2>', hours)
    headings = chunks[1::2]
    sections = dict(zip(["Opening", *headings], chunks[::2]))
    if (len(sections) != len(headings) + 1 or hours.count("<h2") != len(headings)
            or hours.count('itemprop="department"') != len(headings)
            or any('itemprop="openingHours"' not in x or not re.search("Mon|Closed", clean(x), re.I)
                   for x in sections.values())):
        raise ValueError("missing or changed hours")
    if "Winter" in sections:
        period, = re.findall(r'<p itemprop="description">(.*?)</p>', sections["Winter"], re.S)
        if not clean(period):
            raise ValueError("missing winter period")
    schedules = {key.lower() + "_hours": clean(value) for key, value in sections.items()}
    coordinates = {}
    for key, bound in (("latitude", 90), ("longitude", 180)):
        values = re.findall(r'<meta itemprop="' + key + r'" content="([^"]*)"', page)
        if (len(values) == 1 and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", values[0])
                and abs(float(values[0])) <= bound):
            coordinates[key] = float(values[0])
    if len(coordinates) != 2:
        coordinates.clear()
    return {**row, **coordinates, "address": ", ".join(parts), "phone": clean(phone),
            "trade_hours": None, "winter_hours": None, **schedules}


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=20, max_bytes=350_000, browser_headers=False,
        headers={"User-Agent": "Python-urllib/" + f"{sys.version_info.major}.{sys.version_info.minor}"})
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Unexpected directory or branch redirect")
    return raw.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--find", help="part of region or branch name")
    group.add_argument("--branch", help="exact directory slug or label for branch details")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    skipped = []

    def meta():
        return dict(provenance(url, "Plumbing World", licence="Personal use only"),
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))

    try:
        args = parser.parse_args(argv)
        term = plain(args.find.strip()) if args.find is not None else ""
        branch = plain(args.branch)
        if (args.find is not None and not term) or (args.branch is not None and not branch):
            raise Invalid("Supply a nonblank search or branch")
        rows = directory(fetch(INDEX), skipped)
        note = NOTE
        if args.branch is None:
            if term in COMBINED:
                note += " Includes the whole BOP/CENT PLATEAU directory group, which spans multiple regions."
            results = [r for r in rows if term in plain(r["branch"]) or matches_region(term, r["region"])]
            if not results and skipped:
                raise ValueError("cannot verify search with skipped branches")
            if not results:
                raise Invalid("No matching branch or region in directory")
        else:
            matches = [r for r in rows if branch in (plain(r["slug"]), plain(r["branch"]))]
            if len(matches) > 1 or (not matches and skipped):
                raise ValueError("cannot verify a unique branch")
            if not matches:
                raise Invalid("Unknown branch slug. Use --find to locate it.")
            url = matches[0]["url"]
            results = [detail(fetch(url), matches[0])]
        return result_envelope(results, dict(meta(), total=len(rows) + len(skipped), returned=len(results),
                                             paging_complete=True, directory=INDEX, note=note))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"{exc}. Some cloud servers receive 404. Try a NZ home connection.",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify branch directory or hours ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Plumbing World", info["returned"], "of", info["total"])
        print(info["note"])
        if info["skipped"]:
            print("Skipped", info["skipped_count"], ", ".join(info["skipped"]))
        for r in data["results"]:
            print(r["region"], "•", r["branch"], "•", r["slug"], r["url"])
            if "address" in r:
                print(r["address"], r["phone"])
                if "latitude" in r:
                    print("Latitude", r["latitude"], "longitude", r["longitude"])
                print("Opening hours", r["opening_hours"])
                if r["winter_hours"]:
                    print("Winter hours", r["winter_hours"])
                print("Trade hours", r["trade_hours"] or "not separately listed")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
