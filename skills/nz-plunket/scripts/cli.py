#!/usr/bin/env python3
"""Find New Zealand Plunket clinic and group directory listings for personal use."""
import html
import unicodedata
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.plunket.org.nz"
BASE = "https://www.plunket.org.nz/plunket-near-me/"
OWNER = "Whānau Āwhina Plunket"
LICENCE = "Personal use only without written permission. https://www.plunket.org.nz/terms-and-conditions/"
NOTE = ("Undated directory. Local NZ hours only, possibly outdated. Check detail links for closures "
        "omitted from search results. Current operation and appointment availability unknown.")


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


def fold(text):
    return "".join(c for c in plain(text) if c.isalnum())


def field(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or "�" in value or (not optional and not value.strip()):
        raise ValueError("Invalid directory text")
    return value.strip() or None


def regions(data, skipped=None):
    if not isinstance(data, list) or not data:
        raise ValueError("Missing regions")
    if skipped is None:
        skipped = []
    # A half-readable option can still make another name or slug ambiguous.
    names = Counter(fold(r["option"]) for r in data if isinstance(r, dict) and isinstance(r.get("option"), str))
    slugs = Counter(r["value"].strip() for r in data if isinstance(r, dict) and isinstance(r.get("value"), str))
    rows = []
    for pos, entry in enumerate(data, 1):
        label = f"region {pos}"
        try:
            name = field(entry["option"])
            label += f" ({name})"
            slug = field(entry["value"])
            if not fold(name) or not re.fullmatch("[a-z0-9-]+", slug):
                raise ValueError("Invalid region")
        except (ValueError, KeyError, TypeError):
            skipped.append(label)
            continue
        if names[fold(name)] > 1 or slugs[slug] > 1:
            skipped.append(label + " ambiguous")
            continue
        rows.append(dict(region=name, value=slug))
    if not rows:
        raise ValueError("No readable regions")
    return rows


def listings(data, slug, skipped=None, warnings=None):
    if (data["perPage"] is not None or fold(field(data["searchLocationNice"])) != fold(slug)
            or type(data["total"]) is not int or data["total"] < 0 or not isinstance(data["data"], list)
            or any(data.get(k) for k in ("next", "nextPage", "next_page_url", "hasMore", "error"))
            or any(data.get(k, 1) != 1 for k in ("page", "currentPage", "totalPages"))):
        raise ValueError("Unverified region, paging or result shape")
    if not data["total"] and (data["data"] or set(data) != {"perPage", "searchLocationNice", "total", "data"}):
        raise ValueError("Unverified empty regional listing")
    if skipped is None:
        skipped = []
    rows, links = [], set()
    count = 0
    for group in data["data"]:
        if not isinstance(group["results"], list):
            raise ValueError("Missing regional list")
        for entry in group["results"]:
            count += 1
            label = f"service {count}"
            try:
                name = field(entry["title"])
                label += f" ({name})"
                area = field(group["title"], optional=True)
                link = field(entry["link"])
                if (field(entry["group"], optional=True) != area or link in links
                        or not re.fullmatch(re.escape(BASE) + r"(?:[\w-]+/)+", link)):
                    raise ValueError("Unexpected group or duplicate/invalid service link")
                row = dict(name=name, area=area, url=link, address=field(entry["address"], True),
                           directory_hours=field(entry["hours"], True))
                try:
                    row["phone"] = field(entry.get("phone"), True)
                except ValueError:
                    row["phone"] = None
                    if warnings is not None:
                        warnings.append(label + " phone unreadable.")
                rows.append(row)
                links.add(link)
            except (ValueError, KeyError, TypeError, AttributeError):
                skipped.append(label)
    if count != data["total"] or (count and not rows):
        raise ValueError("Incomplete or unreadable regional listing")
    return rows


def details(row):
    """Read access information and explicitly headed holiday notices from one listing."""
    raw, _, final = nzfetch.fetch_bytes(row["url"], allowed_hosts=[HOST], timeout=15, max_bytes=1000000)
    page = raw.decode("utf-8")
    if final != row["url"] or page.count("</html>") != 1 or "�" in page:
        raise ValueError("Unexpected detail page")
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)

    def text(fragment):
        return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())

    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    (label, card), = re.findall(r'<article class="card" aria-label="([^"]+)">(.*?)</article>', page, re.S)
    if not fold(row["name"]) or fold(text(title)) != fold(row["name"]) or fold(label) != fold(row["name"]):
        raise ValueError("Detail page does not match listing")
    for item in ("Parking", "Access", "Bathroom"):
        block = re.search(fr'<h4[^>]*>{item} details</h4>(.*?)</div>', card, re.S)
        row[item.lower()] = text(block[1]) if block else None
    row["holiday_notice"] = None
    for block in re.findall(r'<div class="mt--12 cms-content">(.*?)</div>', page, re.S):
        notice = re.search(r"<p><strong>Christmas and New Year</strong></p>(.*?)(?=<h[1-6]|<p><strong>|$)",
                           block, re.S)
        if notice and text(notice[1]):
            row["holiday_notice"] = "Christmas and New Year — " + text(notice[1])
            break


def get(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=3000000,
                                        accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc != expected.netloc
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested page or filters")
    return json.loads(raw.decode("utf-8"))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="full region name from directory")
    parser.add_argument("--keyword", help="part of name, area or address")
    parser.add_argument("--details", action="store_true", help="read one matching service page for access and holiday details")
    parser.add_argument("--json", action="store_true")
    url = BASE + "locationFilters"
    try:
        args = parser.parse_args(argv)
        if args.keyword is not None and (not args.region or not fold(args.keyword)):
            raise Invalid("Supply a region and non-empty keyword")
        if args.details and not args.region:
            raise Invalid("Supply a region and narrow the search to one service for --details")
        skipped = []
        warnings = []
        options = get(url)
        rows = regions(options, skipped)
        total = len(options)
        region = None
        if args.region is not None:
            match = next((r for r in rows if fold(r["region"]) == fold(args.region)), None)
            if not match and skipped:
                raise ValueError("Region list incomplete. Skipped " + ", ".join(skipped))
            if not match:
                raise Invalid("Unknown region. Omit filters to list names.")
            region, slug = match["region"], match["value"]
            url = BASE + "search?" + urlencode(dict(region=slug, page=1))
            data = get(url)
            rows = listings(data, slug, skipped, warnings)
            total = data["total"]
        if args.keyword and total:
            rows = [r for r in rows if any(fold(args.keyword) in fold(r[k] or "") for k in ("name", "area", "address"))]
            if not rows and skipped:
                raise ValueError("Cannot rule out matches. Skipped " + ", ".join(skipped))
            if not rows:
                raise Invalid("No matching directory entries in this region")
        if args.details and total:
            if len(rows) != 1:
                raise Invalid("Narrow --keyword to one service for --details")
            search_url, url = url, rows[0]["url"]
            details(rows[0])
            url = search_url
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(region=region, total=total, returned=len(rows), paging_complete=True, notice=NOTE,
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or warnings))
        if warnings:
            meta["notice"] = " ".join(warnings) + " " + meta["notice"]
        if not total:
            meta["notice"] = "No services listed. Availability unknown. " + NOTE
        if skipped:
            meta["notice"] = f"Partial directory. Skipped {len(skipped)}: {', '.join(skipped)}. " + meta["notice"]
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Plunket directory ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["region"] or "Regions", "|", meta["returned"], "of", meta["total"], "listed")
        print(meta["notice"])
        for row in data["results"]:
            if meta["region"]:
                print(row["name"], row["area"] or "Area unknown", row["address"] or "Address unknown",
                      row["directory_hours"] or "Hours unknown", row["phone"] or "Phone unknown", row["url"], sep=" | ")
                for key in ("parking", "access", "bathroom", "holiday_notice"):
                    if row.get(key):
                        print(key.replace("_", " ").capitalize(), "|", row[key])
            else:
                print(row["region"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
