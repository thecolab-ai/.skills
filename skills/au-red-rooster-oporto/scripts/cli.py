#!/usr/bin/env python3
"""Find Australian Red Rooster and Oporto restaurants and listed weekly trading hours."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

CHAINS = {"red-rooster": ("Red Rooster", "www.redrooster.com.au"), "oporto": ("Oporto", "www.oporto.com.au")}
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("No effective date supplied. Regular branch-local times only. Missing days, holiday changes, "
        "current opening and pickup or delivery windows unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def directory(page):
    links = re.findall(r'<a\b[^>]*href="/locations/([^"]+)/"[^>]*>(.*?)</a>', page, re.S)
    if (not links or len(links) != len(re.findall(r'href="/locations/[^"]+"', page))
            or "</html>" not in page or "Sitemap" not in page or "\ufffd" in page or 'rel="next"' in page):
        raise ValueError("Incomplete branch directory")
    branches = {}
    for slug, markup in links:
        name = " ".join(html.unescape(re.sub(r"<[^>]*>", "", markup)).split())
        if not name or not re.fullmatch("[a-zA-Z0-9-]+", slug) or branches.get(slug, name) != name:
            raise ValueError("Invalid or conflicting branch link")
        branches[slug] = name
    return branches, len(links)


def detail(page, url, brand):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete location page")
    raw, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    obj = json.loads(raw)
    if (obj["@type"] != "Restaurant" or obj["url"] != url or not obj["name"].startswith(brand + " ")
            or obj.get("specialOpeningHoursSpecification")):
        raise ValueError("Mismatched restaurant or changed schedule")
    a = obj["address"]
    if (a["addressCountry"] != "AU" or a["@type"] != "PostalAddress"
            or a["addressRegion"] not in "NSW VIC ACT TAS QLD SA NT WA".split()
            or not a["streetAddress"].strip() or not a["addressLocality"].strip()):
        raise ValueError("Unexpected branch address")
    postcode = a["postalCode"]
    # NT pages can drop a leading zero. Preserve the published string.
    if not re.fullmatch(r"[0-9]{4}", postcode) and not (a["addressRegion"] == "NT"
                                                        and re.fullmatch(r"8[0-9]{2}", postcode)):
        raise ValueError("Unexpected postcode")
    result = dict(name=obj["name"], street=a["streetAddress"], locality=a["addressLocality"],
                  state=a["addressRegion"], postcode_as_printed=postcode)
    periods = obj["openingHoursSpecification"]
    if not isinstance(periods, list):
        raise ValueError("Invalid weekly schedule")
    hours = {}
    for spec in periods:
        days = spec["dayOfWeek"]
        if (spec["@type"] != "OpeningHoursSpecification" or not isinstance(days, list) or not days
                or set(spec) != {"@type", "dayOfWeek", "opens", "closes"}):
            raise ValueError("Unexpected hours format or date restriction")
        start, end = spec["opens"], spec["closes"]
        if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d", t) for t in (start, end)):
            raise ValueError("Unknown time format")
        for day in days:
            if day not in DAYS or day in hours:
                raise ValueError("Invalid or repeated day")
            hours[day] = dict(opens=start, closes=end)
            if end <= start:
                hours[day]["note"] = "Closing day unspecified. Do not infer duration."
    result.update(hours=hours, unknown_days=[day for day in DAYS if day not in hours])
    return result


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    chains = parser.add_subparsers(dest="chain", required=True)
    for key, (name, _) in CHAINS.items():
        branch = chains.add_parser(key, help=f"{name} restaurants", allow_abbrev=False)
        branch.add_argument("command", choices=["find", "hours"])
        branch.add_argument("query", help="Branch name fragment for find, exact slug for hours")
        branch.add_argument("--json", action="store_true")
    brand, host = CHAINS.get(argv[0] if argv else "", CHAINS["red-rooster"])
    url = f"https://{host}/sitemap/"

    def meta():
        rights = "© " + brand + ". All rights reserved."
        if brand == "Red Rooster":
            rights += " Personal non-commercial home use only."
        return provenance(url, brand, licence=rights)

    try:
        args = parser.parse_args(argv)
        brand, host = CHAINS[args.chain]
        url = f"https://{host}/sitemap/"
        query = args.query.strip()
        if not query or (args.command == "find" and not plain(query)) or (args.command == "hours" and not re.fullmatch("[a-zA-Z0-9-]+", query)):
            raise Invalid("Supply a name fragment or exact branch slug")
        page = nzfetch.fetch_text(url, allowed_hosts=[host], timeout=15, max_bytes=700_000)
        branches, count = directory(page)
        if args.command == "find":
            rows = [dict(slug=slug, name=name, url=f"https://{host}/locations/{slug}/")
                    for slug, name in branches.items() if plain(query) in plain(name)]
            if not rows:
                raise Invalid("No matching branch name")
        else:
            if query not in branches:
                raise Invalid("Use the exact slug from find, including capital letters")
            url = f"https://{host}/locations/{query}/"
            page = nzfetch.fetch_text(url, allowed_hosts=[host], timeout=20, max_bytes=8_000_000)
            rows = [dict(slug=query, url=url, directory_name=branches[query], **detail(page, url, brand))]
        info = meta()
        info.update(directory=f"https://{host}/sitemap/", total=len(branches), repeated_links=count-len(branches),
                    returned=len(rows), paging_complete=True, note=NOTE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify branch listing: {exc}", meta())


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "unique branch links.", m["note"])
        for row in data["results"]:
            print(row["slug"], row["name"], row["url"])
            if "hours" in row:
                print(row["street"], row["locality"], row["state"], row["postcode_as_printed"])
                for day in DAYS:
                    h = row["hours"].get(day)
                    print(day, (h["opens"] + " - " + h["closes"] + " " + h.get("note", "")) if h else "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
