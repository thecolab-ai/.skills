#!/usr/bin/env python3
"""Check a building practitioner's public LBP register listing."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Ministry of Business, Innovation and Employment"
HOST = "kete-lbp.mbie.govt.nz"
ROOT = "https://" + HOST
SEARCH = ROOT + "/advanced-building-practitioner-search/"
PROFILE = r"/practitioner/\?id=[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
NOTICE = ("Only for finding or checking a building practitioner. Includes people not currently licensed. "
          "Confirm the number, identity and licence classes on the linked record. "
          "Register update date and result completeness unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not same_request(url, final):
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Unexpected building practitioner register page structure")
    return matches[0]


def plain(text):
    if "<" in text:
        raise ValueError("Unexpected register field markup")
    return " ".join(html.unescape(text).split())


def search_text(value):
    # The register distinguishes typographic punctuation and repeated spaces.
    term = unicodedata.normalize("NFC", " ".join(value.split()))
    term = re.sub("[‘’ʼʻ＇]", "'", re.sub("[‐‑‒–—―−]", "-", term))
    if not any(c.isalpha() for c in term) or any(not c.isalpha() and c not in " -'" for c in term):
        raise InputError("Supply names and towns without wildcards")
    return term


def record(row):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != 4 or row.count("<td") != 4:
        raise ValueError("Unexpected LBP columns")
    path, label = one(r'<a href="([^"]+)">([^<]+)</a>', cells[0])
    name = plain(label)
    licensed = plain(cells[3])
    if not name or not re.fullmatch(PROFILE, path) or licensed not in ("Yes", "No"):
        raise ValueError("Unexpected practitioner name, link or licence flag")
    return {"name": name, "town_city": plain(cells[1]) or None, "region": plain(cells[2]) or None,
            "licensed": licensed, "url": ROOT + path}


def parse(body, query, info, today):
    if "Liquid error" in body:
        raise ValueError("LBP reported an internal page error. Licence unknown.")
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete or corrupt LBP response")
    stamp = one(r"<!-- Generated at ([^<>]+) -->", body)
    info["page_generated"] = stamp
    age = (today - datetime.strptime(stamp, "%m/%d/%Y %I:%M:%S %p").date()).days
    if age < -1:
        raise ValueError("Future LBP search page")
    visible = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body, flags=re.I | re.S)
    for field in ("pid", "lname", "fname", "city"):
        if field in ("fname", "city") and not query[field] and f'name="{field}"' not in visible:
            continue
        if html.unescape(one(r'name="' + field + r'" value="([^"]*)"', visible)) != query[field]:
            raise ValueError("LBP did not confirm the search term")
    if 'name="includeall" value="true" checked' not in visible:
        raise ValueError("LBP did not confirm inclusion of non-current licences")
    message = "Sorry we could not find any records matching your search criteria."
    if re.search(r"""\brel\s*=\s*['"]?next\b|class=['"]pagination""", visible, re.I):
        raise ValueError("Unexpected register pagination")
    if message in visible:
        panel, = re.findall(r"<h3>\s*Search Results\s*</h3>(.*)", visible, re.S)
        # Echoed names also appear in input values and navigation links.
        text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", visible)).split())
        if (not panel.strip().startswith(f"<p>{message}</p>") or visible.count(message) != 1
                or re.search(r'id=["\x27]data["\x27]|<tbody|<tr\b', panel, re.I)
                or re.search(r'unavailable|unable to load|maintenance|try again later', text, re.I)
                or re.search(r'<table\b[^>]*id=["\x27]data', visible, re.I)):
            raise ValueError("Inconsistent register results")
        info.update(returned=0, total=0, skipped_count=0, skipped=[], paging_complete=True, data_date="unknown",
                    notice="No matching records listed. Registration and licensing unknown. " + NOTICE)
        if age > 1:
            info["notice"] += " Page generated over a day ago."
        return result_envelope([], info)
    table = one(r'<table id="data"[^>]*>(.*?)</table>', visible)
    if re.findall(r"<th [^>]+>([^<]+)</th>", table) != [
            "Full Name", "Town/City", "Region", "Licensed?"]:
        raise ValueError("Changed LBP search headers")
    content = one(r'<tbody style="">(.*?)</tbody>', table)
    items = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", content, re.S)
    if len(items) != content.count("<tr") or len(items) != content.count("</tr>"):
        raise ValueError("Incomplete LBP table")
    if query["pid"] and len(items) > 1:
        raise ValueError("Multiple LBP records for this number. Check directly.")
    rows, skipped = [], []
    seen = set()
    for pos, (attrs, item) in enumerate(items, 1):
        if re.search(r"""\shidden\b|\saria-hidden\s*=\s*['"]?true\b|display\s*:\s*none\b""", attrs, re.I):
            skipped.append(f"row {pos} (hidden)")
            continue
        try:
            row = record(item)
            if row["url"] in seen:
                raise ValueError("Duplicate LBP record")
        except ValueError:
            label = re.search(r'<a\b[^>]*>([^<]+)</a>', item)
            skipped.append(f"row {pos}" + (f" ({plain(label[1])})" if label else ""))
            continue
        seen.add(row["url"])
        rows.append(row)
    if not rows:
        raise ValueError("No readable LBP records")
    info.update(data_date="unknown", returned=len(rows), total=None, paging_complete=None, notice=NOTICE,
                skipped_count=len(skipped), skipped=skipped)
    if skipped:
        info["notice"] += f" Skipped {len(skipped)} hidden, unreadable or duplicate rows: " + ", ".join(skipped) + "."
    if age > 1:
        info["notice"] += " Page generated over a day ago. Current status unknown."
    return result_envelope(rows, info)


def run(argv):
    info = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--surname", help="Last name without wildcards")
    group.add_argument("--number", help="Practitioner number including BP prefix")
    parser.add_argument("--first-name", help="Narrow a surname search by first name")
    parser.add_argument("--city", help="Narrow a surname search by town or city")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = dict.fromkeys("fname mname lname pname pid city postcode lclass aop company".split(), "")
        query.update(includeall="true", btnSearch="Search")
        if args.number is not None:
            if args.first_name is not None or args.city is not None:
                raise InputError("Use --first-name and --city only with --surname")
            number = re.sub(r"^BP[\s‐‑‒–—―−-]+", "BP", args.number.strip().upper())
            if not re.fullmatch(r"BP[0-9]+", number):
                raise InputError("Supply the practitioner number with BP prefix and digits")
            query["pid"] = number
        else:
            query["lname"] = search_text(args.surname)
            if args.first_name is not None:
                query["fname"] = search_text(args.first_name)
            if args.city is not None:
                query["city"] = search_text(args.city)
        url = SEARCH + "?" + urlencode(query)
        info["source_url"] = url
        body = fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000)
        return parse(body, query, provenance(url, OWNER), datetime.now(timezone.utc).date())
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | {info['source_url']} | retrieved {info['retrieved_at']}")
        print(f"Page generated {info['page_generated']} (zone unspecified) | {info['returned']} rows")
        print(info["notice"])
        for row in data["results"]:
            print(f"{row['name']} | {row['town_city'] or 'unknown'} | {row['region'] or 'unknown'}")
            print(f"  Licensed? {row['licensed']} | {row['url']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
