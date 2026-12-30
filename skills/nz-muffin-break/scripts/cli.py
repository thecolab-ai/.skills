#!/usr/bin/env python3
"""Find New Zealand Muffin Break stores in the public map directory."""
import html
import argparse
from collections import Counter
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "muffinbreak.co.nz"
SOURCE = "https://" + HOST + "/wp-json/store-locator/v1/store/"
SITEMAP = "https://" + HOST + "/stores-sitemap.xml"
ROOT = "https://" + HOST + "/stores/"
OWNER = "Muffin Break New Zealand"
WARNING = ("Undated locator. Page modification dates may be years old and do not verify operation. "
           "Address lines can repeat or omit street numbers. Map pins approximate, in decimal degrees.")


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


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected destination for requested feed")
    reply = json.loads(raw.decode("utf-8"))
    if isinstance(reply, dict) and isinstance(reply.get("data"), dict):
        status = reply["data"].get("status")
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"WordPress denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"WordPress unavailable ({status})")
    return reply


def matches(row, term):
    fields = [row[k] for k in ("branch", "address", "address2")]
    if any(term in plain(value) for value in fields):
        return True
    # Match words across the lines, including joined names such as LynnMall.
    words = re.findall(r"\w+", term)
    location = " ".join(fields)
    location += " " + re.sub(r"(?<=[a-z])(?=[A-Z])", " ", location)
    return bool(words) and set(words) <= set(re.findall(r"\w+", plain(location)))


def phone_number(value):
    phone = value.strip() or None
    if phone and not re.fullmatch(r"0\d{8,10}", re.sub(r"[() -]", "", phone)):
        raise ValueError("Unexpected phone number")
    return phone


def page_details(row):
    url = row["page_url"]
    page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    canonicals = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    title, = re.findall(r'<h1 class="page-hero__title[^"]*">([^<]+)</h1>', page)
    address, = re.findall(r'<span itemprop="streetAddress">([^<]+)</span>', page)
    address = html.unescape(address).strip()
    phone, = re.findall(r'<span itemprop="telephone">([^<]*)</span>', page)
    if (set(canonicals) != {url} or plain(title) != plain(row["branch"])
            or "</html>" not in page or "\ufffd" in page or not address
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected branch page")
    row.update(page_address=address, page_phone=phone_number(html.unescape(phone)))


def page_dates(xml):
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
        raise ValueError("Unexpected XML declarations")
    index = ET.fromstring(xml)
    ns, _, _ = index.tag.rpartition("}")
    ns += "}"
    if not ns.endswith("www.sitemaps.org/schemas/sitemap/0.9}") or index.tag != ns + "urlset":
        raise ValueError("Unexpected store sitemap")
    dates = {}
    for item in index:
        if item.tag != ns + "url":
            raise ValueError("Changed sitemap format")
        url = item.findtext(ns + "loc") or ""
        if url in dates:
            dates[url] = None
            continue
        try:
            if ([node.tag for node in item] != [ns + "loc", ns + "lastmod"]
                    or not re.fullmatch(re.escape(ROOT) + r"(?:muffin-break-[a-z0-9-]+/)?", url)):
                raise ValueError
            stamp = datetime.fromisoformat(item[1].text or "")
            if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
                raise ValueError
            dates[url] = stamp.astimezone(timezone.utc).isoformat()
        except ValueError:
            dates[url] = None
    if not dates.pop(ROOT, None) or not any(dates.values()):
        raise ValueError("Missing store pages")
    return dates


def branch(item, dates):
    if not isinstance(item, dict):
        raise ValueError("Unknown branch format")
    for field in ("locname", "address", "address2", "web", "phone"):
        value = item[field]
        if (not isinstance(value, str) or "\ufffd" in value or "<" in value
                or (field != "phone" and not value.strip())):
            raise ValueError(f"Invalid store {field}")
    lat, lon = float(item["lat"]), float(item["lng"])
    phone = phone_number(item["phone"])
    if not (-48 < lat < -34 and 166 < lon < 179):
        raise ValueError("Unexpected map coordinates")
    url = item["web"]
    if not dates.get(url) or not item["locname"].strip().startswith("Muffin Break "):
        raise ValueError("Repeated or unknown store")
    return dict(branch=item["locname"].strip(), address=item["address"].strip(),
                address2=item["address2"].strip(), phone=phone, latitude=lat, longitude=lon,
                page_url=url, page_modified=dates[url])


def parse(data, xml):
    dates = page_dates(xml)
    if not isinstance(data, list) or not data:
        raise ValueError("Missing store directory")
    mapped = Counter(item["web"] for item in data
                     if isinstance(item, dict) and isinstance(item.get("web"), str))
    # Only entries without a known URL could account for a missing sitemap branch.
    missing = sum(1 for url, stamp in dates.items() if stamp and url not in mapped)
    unidentified = len(data) - sum(mapped[url] for url in dates)
    if missing > unidentified:
        raise ValueError("Store directory incomplete or inconsistent with sitemap")
    rows, skipped = [], []
    for number, item in enumerate(data, 1):
        try:
            row = branch(item, dates)
            if mapped[row["page_url"]] != 1:
                raise ValueError("Duplicate store")
            rows.append(row)
        except (ValueError, KeyError, TypeError, OverflowError):
            name = item.get("locname") if isinstance(item, dict) else None
            label = name.strip() if isinstance(name, str) and name.strip() else "unidentified"
            skipped.append(f"{label} (locator row {number})")
    if not rows:
        raise ValueError("Store directory incomplete or inconsistent with sitemap")
    for url, stamp in dates.items():
        if not stamp and url not in mapped:
            name = url.removeprefix(ROOT).strip("/") if url.startswith(ROOT) else "unidentified"
            skipped.append(f"{name} (sitemap)")
    return rows, skipped, len(data)


def fetch():
    data = fetch_json(SOURCE, allowed_hosts={HOST}, timeout=15, max_bytes=150_000)
    xml = fetch_text(SITEMAP, allowed_hosts={HOST}, timeout=15, max_bytes=150_000)
    return parse(data, xml)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="part of branch or address")
    parser.add_argument("--details", action="store_true", help="Include the linked page address and phone for a single match")
    parser.add_argument("--json", action="store_true")

    def meta():
        return dict(provenance(SOURCE, OWNER), sitemap_url=SITEMAP)

    try:
        args = parser.parse_args(argv)
        term = plain(args.place)
        if not term:
            raise InputError("Supply a branch or address")
        directory, skipped, listed = fetch()
        rows = [r for r in directory if matches(r, term)]
        info = dict(meta(), total=len(rows), listed=listed, paging_complete=True,
                    latest_data=None, coordinate_units="decimal degrees", warning=WARNING,
                    skipped_count=len(skipped), skipped=skipped)
        if not rows and skipped:
            return error_envelope(6, "Cannot verify a match with incomplete locations.", info)
        if not rows:
            raise InputError("No matching Muffin Break location")
        if args.details:
            if len(rows) != 1:
                return error_envelope(2, "Narrow the search to one store for --details.", info)
            page_details(rows[0])
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify locations: {exc}", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = result["meta"]
        print("Muffin Break", info["total"], "of", info["listed"], "locations")
        print(info["warning"])
        for row in result["results"]:
            print(row["branch"], row["address"], row["address2"], row["phone"] or "phone unknown", sep=" | ")
            print("  Lat, lon", row["latitude"], row["longitude"], row["page_url"], "modified", row["page_modified"])
            if "page_address" in row:
                print("  Branch page", row["page_address"], row["page_phone"] or "phone unknown", sep=" | ")
        print(SOURCE, "and", SITEMAP, "retrieved", info["retrieved_at"])
    if "--json" not in argv and result["meta"].get("skipped"):
        print("Skipped", result["meta"]["skipped_count"], "rows:", ", ".join(result["meta"]["skipped"]), file=sys.stderr)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
