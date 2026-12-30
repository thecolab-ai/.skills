#!/usr/bin/env python3
"""Read the NZ Law Society register by name and optionally one linked regulatory record."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.lawsociety.org.nz"
BASE = "https://" + HOST
SEARCH = BASE + "/registry-lookup/"
OWNER = "New Zealand Law Society"
NOTE = ("One page of register suggestions. Some names may lack the requested words. "
        "Check identity and source link, as order can change. Missing fields and update time unknown. "
        "Certificate wording and NZ dates are the Society's, with no independent confirmation of status.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def name_words(name):
    return plain(name.replace("(", " ").replace(")", " ")).split()


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=700_000)
    if not same_request(url, final) or b"</html>" not in body:
        raise ValueError("Incomplete or redirected register page")
    return body.decode("utf-8")


def search_row(item, pos):
    company, = re.findall(r'<small class="c-lawyer-list__company">(.*?)</small>', item, re.S)
    (path, label), = re.findall(r'<h3 class="c-lawyer-list__name">\s*<a href="'
                                r'(/register/[a-z0-9-]+/)">([^<]+)</a>\s*</h3>', item)
    cities = re.findall(r'<small class="c-lawyer-list__city">(.*?)</small>', item, re.S)
    if (not clean(label) or len(cities) > 1 or item.count("<small") != 1 + len(cities)
            or item.count("<a ") != 1 or clean(item) != clean(" ".join([company, label, *cities]))):
        raise ValueError("Unexpected register row")
    return dict(record=pos, name=clean(label), workplace=clean(company) or None,
                city=(clean(cities[0]) or None) if cities else None, profile_url=BASE + path)


def listing(page, name, number, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    field, = re.findall(r'<input\b[^>]*id="lawyer-lookup"[^>]*>', page)
    echo, = re.findall(r'\bvalue="([^"]*)"', field)
    if html.unescape(echo) != name:
        raise ValueError("Wrong lookup returned")
    (total, current, size, block), = re.findall(
        r'js-paginated-listing\s*"\s+data-total="(\d+)"\s+data-page="(\d+)"'
        r'\s+data-page-size="(\d+)"\s*>(.*?)</ul>', page, re.S)
    total, size = int(total), int(size)
    if int(current) != number or not size:
        raise ValueError("Wrong register page")
    items = re.findall(r'<li\b([^>]*)>(.*?)</li>', block, re.S)
    offset = (number - 1) * size
    if (len(items) != max(0, min(size, total - offset)) or len(items) != block.count("<li")
            or len(items) != block.count("</li>")):
        raise ValueError("Missing search result")
    rows = []
    terms = name_words(name)
    seen = set()
    for pos, (attrs, item) in enumerate(items, 1):
        try:
            if attrs.strip() != 'class="c-lawyer-list__item"':
                raise ValueError("Unexpected register row")
            row = search_row(item, pos)
            if row["profile_url"] in seen:
                raise ValueError("Repeated register link")
        except ValueError:
            label = re.search(r'<h3 class="c-lawyer-list__name">(.*?)</h3>', item, re.S)
            skipped.append(f"record {pos}" + (f" ({clean(label[1])})" if label else ""))
            continue
        seen.add(row["profile_url"])
        words = name_words(row["name"])
        row["name_contains_terms"] = bool(terms) and all(term in words for term in terms)
        rows.append(row)
    if items and not rows:
        raise ValueError("No readable register rows")
    text = clean(page)
    counts = re.findall(r"Showing ([\d,]+) of ([\d,]+) results?", text)
    if counts and [(int(n.replace(",", "")), int(t.replace(",", ""))) for n, t in counts] != [(len(items), total)]:
        raise ValueError("Conflicting register counts")
    if not total and (not counts or block.strip()
                      or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
                      or re.search(r"unavailable|unable to load|maintenance|try again later", text, re.I)):
        raise ValueError("Contradictory empty register")
    if not rows and number > 1:
        raise Invalid("Page outside the register results. Registration unknown.")
    return rows, total, size


def regulatory(page, name, today):
    title, = re.findall(r"<h1>(.*?)</h1>", page, re.S)
    if clean(title) not in (name, clean(re.sub(r"\([^()]*\)", "", name))):
        raise ValueError("Profile name differs from search")
    block, = re.findall(r"<h2>Regulatory details</h2>\s*<div[^>]*>\s*<dl[^>]*>(.*?)</dl>", page, re.S)
    fields = [(clean(k), clean(v)) for k, v in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", block, re.S)]
    if ([k for k, _ in fields] != ["Regulatory details", "Admitted", "Real estate services"]
            or not fields[0][1] or clean(block) != " ".join(x for pair in fields for x in pair if x)):
        raise ValueError("Changed regulatory fields")
    certificate, admission, services = [v or None for _, v in fields]
    issue = expiry = None
    if "currently holds" in certificate.lower():
        (start, end), = re.findall(r"issued on (\d{2}/\d{2}/\d{4}) and expires on (\d{2}/\d{2}/\d{4})", certificate)
        issue, expiry = [datetime.strptime(s, "%d/%m/%Y").date() for s in (start, end)]
        if not issue <= today <= expiry:
            raise ValueError("Certificate wording conflicts with its dates")
    return dict(registered_name=clean(title), regulatory_details=certificate, admitted=admission,
                real_estate_services=services, issued=issue and issue.isoformat(), expires=expiry and expiry.isoformat())


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--record", type=int, help="Read one linked record by one-based position on this page")
    parser.add_argument("--json", action="store_true")
    url = SEARCH
    try:
        args = parser.parse_args(argv)
        name = unicodedata.normalize("NFC", " ".join(args.name.split()))
        if (not 3 <= len(name) <= 120 or not any(c.isalpha() for c in name)
                or args.page < 1 or (args.record is not None and args.record < 1)):
            raise Invalid("Supply a lawyer name (3–120 characters) and positive page and record numbers")
        url += "?" + urlencode(dict(Name=name, page=args.page))
        skipped = []
        rows, total, size = listing(fetch(url), name, args.page, skipped)
        more = size * args.page < total
        meta = provenance(url, OWNER, licence="Copyright New Zealand Law Society")
        meta.update(latest_data=None, total=total, page=args.page, page_size=size, page_count=len(rows) + len(skipped),
                    skipped=skipped, skipped_count=len(skipped),
                    next_page=args.page+1 if more else None, paging_complete=not more,
                    all_matches_returned=(total == len(rows) and (args.record is None or total == 1)), note=NOTE)
        if skipped:
            meta["note"] += f" Skipped {len(skipped)} unreadable or duplicate rows: " + ", ".join(skipped) + "."
        if args.record is not None:
            if args.record > meta["page_count"]:
                raise Invalid("Record outside the selected page")
            row = next((r for r in rows if r["record"] == args.record), None)
            if row is None:
                raise ValueError("Unreadable selected record")
            url = row["profile_url"]
            row.update(regulatory(fetch(url), row["name"], nztime.now().date()))
            row["profile_retrieved_at"] = provenance(url, OWNER)["retrieved_at"]
            rows = [row]
        if not rows:
            meta["note"] += " No lawyers listed. Registration unknown."
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify register page, names, count or dates",
                              provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], meta["retrieved_at"])
        print("Page {page}, {returned} returned of {total} matches.".format(**meta), meta["note"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value if value is not None else 'unknown'}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
