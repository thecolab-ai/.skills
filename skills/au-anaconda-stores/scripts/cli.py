#!/usr/bin/env python3
"""Find Australian Anaconda branch links and read one store's posted trading tables."""
import argparse
from datetime import date, datetime, timezone, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.anacondastores.com"
ROOT = f"https://{HOST}/en-au/"
INDEX = ROOT + "sitemap/store/store-sitemap.xml"
STATES = {"new-south-wales": "NSW", "victoria": "VIC", "queensland": "QLD",
          "south-australia": "SA", "western-australia": "WA", "tasmania": "TAS",
          "northern-territory": "NT", "australian-capital-territory": "ACT"}
NOTICE = ("Store pages in the sitemap only. Branch coverage and freshness unknown. "
          "Modified dates describe sitemap entries. Store hours are local, special dates have no year. "
          "Current opening and service availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=12)


def directory(xml):
    root = ET.fromstring(xml)
    namespace, _, tag = root.tag.rpartition("}")
    prefix = namespace + "}"
    if (tag != "urlset" or not namespace.endswith("/schemas/sitemap/0.9")
            or any(child.tag != prefix + "url" for child in root)):
        raise ValueError("Expected one store URL set")
    rows = []
    for child in root:
        url = child.findtext(prefix + "loc") or ""
        if re.fullmatch(re.escape(ROOT) + r"store/(?:[a-z0-9-]+/){1,2}[0-9]+", url):
            continue  # Numeric supplier pages lack branch IDs.
        parts = re.fullmatch(re.escape(ROOT) + r"store/([a-z-]+)/([a-z0-9-]+)/(a[0-9]+)", url)
        if not parts or parts[1] not in STATES:
            raise ValueError("Unrecognised store URL or state")
        stamp = date.fromisoformat(child.findtext(prefix + "lastmod") or "")
        if stamp > datetime.now(timezone.utc).date() + timedelta(days=1):
            raise ValueError("Future sitemap date")
        rows.append(dict(state=STATES[parts[1]], place=parts[2].replace("-", " "),
                         code=parts[3], url=url, sitemap_modified=stamp.isoformat()))
    if not rows or len({r["code"] for r in rows}) != len(rows):
        raise ValueError("Empty or duplicate store directory")
    return rows


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def single(pattern, text):
    found = re.findall(pattern, text, re.S)
    if len(found) != 1 or not found[0].strip():
        raise ValueError("Changed or missing store section")
    return found[0]


def hours(table):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr"):
        raise ValueError("Incomplete hours table")
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 2:
            raise ValueError("Expected a label and hours")
        time = clean(cells[1])
        clock = r"(?:[1-9]|1[0-2]):[0-5][0-9][ap]m"
        if time != "Closed" and not re.fullmatch(clock + " to " + clock, time):
            raise ValueError("Unknown trading hours format")
        yield cells[0], time


def detail(page, row):
    canonical = single(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical != row["url"] or f'data-storeid="{row["code"]}"' not in page or "</html>" not in page:
        raise ValueError("Truncated page or different store")
    block = single(r'<div class="store-detail-desc [^"]*">(.*?)Standard Opening Hours</div>', page)
    name = clean(single(r"<h2[^>]*>(.*?)</h2>", block))
    address = clean(single(r"<ul[^>]*>(.*?)</ul>", block.split("Telephone")[0]))
    phone = clean(single(r"""<a href='tel:[^']+'>([^<]+)</a>""", block))
    if "Telephone" not in block or not name.startswith("Anaconda ") or not phone or not re.search(
            rf"\b{row['state']} \*?[0-9]{{4}} Australia$", address):
        raise ValueError("Unexpected branch contact details")
    services = single(r'<ul class="[^"]*store-services">(.*?)</ul>', block)
    labels = [clean(s) for s in re.findall(r'<span class="store-service-link-desc">(.*?)</span>', services, re.S)]
    if not labels or not all(labels) or services.count("<li") != len(labels):
        raise ValueError("Incomplete services")
    tables = page.split("Standard Opening Hours</div>", 1)[1]
    normal = single(r"^\s*<table\b[^>]*>(.*?)</table>", tables)
    week = [(clean(day), time) for day, time in hours(normal)]
    if [day for day, _ in week] != "Mon Tue Wed Thu Fri Sat Sun".split():
        raise ValueError("Missing or repeated day in standard hours")
    specials = []
    if "extend-hours" in tables or "Special Opening Hours" in tables:
        extra = tables.split("Special Opening Hours</div>")
        if len(extra) != 2 or "extend-hours" not in extra[0]:
            raise ValueError("Unrecognised special hours")
        groups = re.findall(r"<table\b[^>]*>(.*?)</table>", extra[1], re.S)
        if not groups or len(groups) != extra[1].count("<table"):
            raise ValueError("Incomplete special hours")
        for table in groups:
            if "<tr" not in table and not clean(table):
                continue
            for label, time in hours(table):
                tags = [clean(v) for v in re.findall(r"<div[^>]*>(.*?)</div>", label, re.S)]
                if len(tags) != 3 or not all(tags) or not re.fullmatch(r"[A-Z][a-z]+day, [A-Z][a-z]+ [0-9]{1,2}", tags[1]):
                    raise ValueError("Unknown special date format")
                specials.append(dict(date_label=tags[1], occasion=tags[2], hours=time))
        if not specials or len({s["date_label"] for s in specials}) != len(specials):
            raise ValueError("Missing or duplicate special dates")
    elif tables.count("<table") != 1 or "special-opening" in block:
        raise ValueError("Unverified special hours table")
    return dict(name=name, address=address, telephone=phone, services=labels,
                standard_hours=dict(week), special_hours=specials or None)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--state", type=str.upper, choices=sorted(STATES.values()), help="list branch links")
    mode.add_argument("--store", help="exact branch place from the URL or store ID")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, "Anaconda Group", licence="Personal non-commercial use only")

    try:
        args = parser.parse_args(argv)
        place = " ".join((args.store or "").lower().replace("-", " ").split())
        if args.store is not None and not place:
            raise Invalid("Enter a store place or ID")
        entries = directory(fetch(url))
        index = meta()
        rows = [r for r in entries if (r["state"] == args.state if args.state else place in (r["code"], r["place"]))]
        if not rows or (not args.state and len(rows) != 1):
            raise Invalid("No unique branch found. List the state and use a store ID.")
        if args.store:
            url = rows[0]["url"]
            rows[0].update(detail(fetch(url), rows[0]))
            info = dict(meta(), directory=index)
        else:
            info = index
        info.update(latest_data=max(r["sitemap_modified"] for r in rows), listed=len(entries),
                    total=len(rows), returned=len(rows), paging_complete=True, partial=True, scope=NOTICE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Unusable store data: {exc}", meta())


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        source = info.get("directory", info)
        print(f"{info['returned']} of {info['listed']} branch pages. {NOTICE}")
        print(source["source_url"], "retrieved", source["retrieved_at"])
        for row in data["results"]:
            print(row["code"], row["place"], row["state"], row["url"], "modified", row["sitemap_modified"])
            if "name" in row:
                print(row["name"], row["address"], row["telephone"], "retrieved", info["retrieved_at"])
                print("Services:", ", ".join(row["services"]))
                for day, time in row["standard_hours"].items():
                    print(day, time)
                if not row["special_hours"]:
                    print("Special hours unknown")
                for event in row["special_hours"] or []:
                    print(event["date_label"], event["occasion"], event["hours"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
