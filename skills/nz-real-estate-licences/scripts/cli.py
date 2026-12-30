#!/usr/bin/env python3
"""Read one search page or one licence from the REA public register."""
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

HOST = "publicregister.rea.govt.nz"
ROOT = "https://" + HOST + "/"
OWNER = "Real Estate Authority"
TERMS = "REA copyright. Personal or in-house reproduction only without further permission."
BUSINESS = ["Business Name", "Suburb", "Town/City", "Status"]
INDIVIDUAL = ["Individual Name", "Preferred Name", *BUSINESS]
UUID = r"[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}"
LINK = rf"licence\?licenceid={UUID}(?:&empid={UUID})?"
PAGE_SIZE = 25
NOTICE = "Register update and publication dates unknown. Check the linked entry for identity and full details."


class InputError(ValueError):
    pass


class OutsidePage(InputError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Unexpected REA page structure")
    return matches[0]


def plain(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", text)).split())


def name_variants(term):
    """REA distinguishes the two apostrophes and hyphens from spaces."""
    literal = unicodedata.normalize("NFC", term.strip()).strip('“”„‟"').strip()
    literal = re.sub(r"[^\S ]", " ", literal)
    if not literal.isprintable() or not any(c.isalnum() for c in literal) or len(literal) < 3:
        raise InputError("Supply a name or name fragment of at least 3 characters")
    # A dash at the end of a fragment is significant. Replacing it with
    # whitespace could search for a much wider set of unrelated businesses.
    dash = r"[-‐‑‒–—―−]"
    term = re.sub("[‘’‛ʻʼ´`′＇]", "'", " ".join(literal.split()))
    if re.fullmatch(dash, literal[0]) or re.fullmatch(dash, literal[-1]):
        forms = [term]
    else:
        term = re.sub(r"\s*" + dash + r"\s*", "-", term)
        forms = [term, term.replace("-", " ")]
    variants = list(dict.fromkeys(t.replace("'", mark)
                                  for t in forms for mark in ("'", "’")))
    if literal not in variants:
        variants.insert(0, literal)
    return variants


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc, parts.path.removesuffix("/"),
            parse_qs(parts.query, keep_blank_values=True, errors="strict"))


def fetch(url, info, key):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=750_000, expect_json=False)
    if request_key(url) != request_key(final):
        raise ValueError("Register redirect changed page or query")
    body = raw.decode("utf-8", "replace")
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete or corrupt REA page")
    stamp = one(r"<!-- Generated at ([^<>]+) -->", body)
    generated = datetime.strptime(stamp, "%m/%d/%Y %I:%M:%S %p")
    info[key] = stamp
    # The portal gives no zone. Allow for a difference of one calendar day.
    age = (datetime.now(timezone.utc).date() - generated.date()).days
    if age < -1:
        raise ValueError("Future REA page generation date")
    if age > 1:
        info["notice"] = info.get("notice", "") + f" {key.split('_')[0].title()} page generated over a day ago."
    return re.sub(r"<!--.*?-->", "", body, flags=re.S)


def record_path(cell):
    path = html.unescape(one(r'<a href="([^"]+)">', cell))
    if not re.fullmatch(LINK, path):
        raise ValueError("Invalid register link")
    return path


def record(row, personal):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != (6 if personal else 4) or row.count("<td") != len(cells):
        raise ValueError("Changed REA search columns")
    path = record_path(cells[0])
    values = [plain(cell) or None for cell in cells]
    if not values[0] or not values[-1]:
        raise ValueError("Missing register name or status")
    keys = ["business", "suburb", "town_city", "status"]
    if personal:
        keys = ["individual", "preferred_name", *keys]
    return dict(zip(keys, values), url=ROOT + path)


def search(body, option, page, info):
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", body, flags=re.I | re.S)
    section = one(r'id="searchResult"(.*?)id="searchFAQs"', body)
    if "Please enter at least 3 characters for search." in section:
        raise InputError("REA requires at least 3 characters for search.")
    if "No matches were found for the search criteria entered." in section:
        message = ("No matches were found for the search criteria entered. Please check that the "
                   "Individual name, Business name, Location and/or Licence number are correct and resubmit your search")
        warning = (r' class="container gap-3">\s*<div class="row alert alert-warning">\s*'
                   r'<div class="col-md-12 text-center">\s*<p>' + re.escape(message)
                   + r'</p>\s*</div>\s*</div>\s*</div>\s*<div\s+')
        if not re.fullmatch(warning, section):
            raise ValueError("Contradictory REA search page")
        if page > 1:
            raise OutsidePage("Page outside REA search results")
        info.update(skipped=[], skipped_count=0, partial=False, page=page, pages=0, total=0, returned=0, paging_complete=True,
                    notice="No entries listed. Licence status unknown. " + NOTICE + info.get("notice", ""))
        return []
    total = int(one(r"<h3>Search Result - (\d+) found</h3>", section))
    if total == 0:
        raise ValueError("Missing REA no-match warning")
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if page > pages:
        raise OutsidePage("Page outside REA search results")
    if pages > 1:
        href, current = one(r'<li class="active page-item">\s*<a [^>]*href="([^"]+)"[^>]*>\s*(\d+)</a>', section)
        expected = request_key(info["source_url"])[-1]
        expected["page"] = [str(page)]
        if int(current) != page or request_key(html.unescape(href))[-1] != expected:
            raise ValueError("REA returned a different page")
    elif 'class="pagination"' in section:
        raise ValueError("Unexpected REA pagination")
    headers = re.findall(r'<th scope="col">([^<]+)</th>', section)
    personal = headers == INDIVIDUAL
    if (not personal and headers != BUSINESS) or (option == 2 and not personal) or (option == 3 and personal):
        raise ValueError("Unexpected REA search headers")
    table = one(r"<tbody>(.*?)</tbody>", section)
    raw = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    expected = min(PAGE_SIZE, total - (page - 1) * PAGE_SIZE)
    if len(raw) != expected or table.count("<tr") != expected:
        raise ValueError("Incomplete REA search results")
    rows, skipped, seen = [], [], {}
    skipped_ids = set()
    for index, item in enumerate(raw, 1 + (page - 1) * PAGE_SIZE):
        try:
            row = record(item, personal)
        except ValueError:
            if option == 1:
                path = record_path(item.partition("</td>")[0])
                skipped_ids.add(one(rf"licenceid=({UUID})", path))
        else:
            if row["url"] not in seen:
                seen[row["url"]] = row
                rows.append(row)
                continue
            if seen[row["url"]] != row:
                raise ValueError("Conflicting rows for the same REA record")
        name = plain(item.partition("</td>")[0])[:100] or "unknown name"
        skipped.append(f"row {index} ({name})")
    info.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped) or pages > 1)
    if not rows:
        raise ValueError("No readable REA search rows")
    if skipped_ids and skipped_ids != {one(rf"licenceid=({UUID})", r["url"]) for r in rows}:
        raise ValueError("Cannot verify the licence ID across all number search rows")
    info.update(page=page, pages=pages, returned=len(rows), total=total, paging_complete=pages == 1,
                notice=("Partial results, one page only. " if pages > 1 else "") + NOTICE + info.get("notice", ""))
    return rows


def add_details(body, number, row):
    section = one(r'id="licenceDetail">(.*?)</div>\s*</div>\s*</div>', body)
    pairs = re.findall(r'<div class="col-md-4 fw-semibold">([^<]+)</div>\s*<div class="col-md-8">([^<]*)', section)
    if [k for k, v in pairs] != ["Licence number", "Licence type", "Licence class", "Current status",
                                "Date first entered in register", "Current licence period", "Expiry date"]:
        raise ValueError("Unexpected licence details")
    found, kind, category, status, entered, period, expiry = [plain(v) for k, v in pairs]
    if (number != found or row["status"] != status or not category
            or kind != ("Individual" if "individual" in row else "Company")):
        raise ValueError("Details do not match the licence search")
    row.update(number=found, licence_type=kind, licence_class=category,
               first_entered=entered or None, current_period=period or None, expiry=expiry or None)

    if kind == "Company":
        for label, key in (("Trading name/s", "trading_names"), ("Franchise group", "franchise_group"),
                           ("Type of Real Estate work", "work_type")):
            values = re.findall(r'<div class="col-md-4 fw-semibold">' + re.escape(label)
                                + r'</div>\s*<div class="col-md-8">([^<]*)</div>', body)
            if len(values) == 1 and plain(values[0]):
                row[key] = plain(values[0])


def lookup(option, key, terms, page, info):
    searches, unique = [], {}
    for term in terms:
        query = {"searchOption": option, key: term}
        if page > 1:
            query["page"] = page
        url = ROOT + "?" + urlencode(query)
        info["source_url"] = url
        current = {"source_url": url}
        try:
            rows = search(fetch(url, current, "search_generated"), option, page, current)
        except OutsidePage:
            # One spelling can have fewer pages than the others.
            continue
        except ValueError:
            info.update(current)
            raise
        searches.append(current)
        for row in rows:
            if unique.setdefault(row["url"], row) != row:
                raise ValueError("Register entry changed between spellings")
    if not searches:
        raise OutsidePage("Page outside REA search results")
    info.update(next((s for s in searches if s["returned"]), searches[0]))
    if len(searches) > 1:
        pages = max(s["pages"] for s in searches)
        skipped = [item for s in searches for item in s["skipped"]]
        info.update(searches=searches, pages=pages, paging_complete=pages <= 1,
                    partial=bool(skipped) or pages > 1, skipped=skipped, skipped_count=len(skipped),
                    returned=len(unique), total=sum(s["total"] for s in searches))
        info["notice"] += " Total counts rows across spelling searches before deduplication by record link."
    return list(unique.values())


def run(argv):
    info = provenance(ROOT, OWNER, licence=TERMS)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--business")
    group.add_argument("--individual")
    group.add_argument("--number")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Use a positive page number")
        if args.number is not None:
            if not re.fullmatch("[0-9]{3,}", args.number) or args.page != 1:
                raise InputError("Use a numeric licence number (at least 3 digits) and page 1")
            option, key, terms = 1, "lic", [args.number]
        else:
            option, key, term = (2, "ind", args.individual) if args.individual is not None else (3, "org", args.business)
            terms = name_variants(term)
        rows = lookup(option, key, terms, args.page, info)
        if args.number and rows:
            licence_ids = {one(rf"licenceid=({UUID})", row["url"]) for row in rows}
            if info["pages"] != 1 or len(licence_ids) != 1:
                raise InputError("Licence number was ambiguous. Check the REA register.")
            info["detail_url"] = rows[0]["url"]
            detail_body = fetch(info["detail_url"], info, "detail_generated")
            verified = []
            for row in rows:
                try:
                    add_details(detail_body, args.number, row)
                except ValueError:
                    if len(rows) == 1:
                        raise
                    info["skipped"].append(f"Unverified workplace ({row['business'] or row['url']})")
                else:
                    verified.append(row)
            rows = verified
            info.update(returned=len(rows), skipped_count=len(info["skipped"]), partial=bool(info["skipped"]))
            if not rows:
                raise ValueError("No matching licence details")
        info["retrieved_at"] = provenance(info["source_url"], OWNER)["retrieved_at"]
        return result_envelope(rows, info)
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
        print(f"Page generated {info['search_generated']} (zone unspecified)")
        print(f"Page {info['page']}/{info['pages']} | {info['returned']} of {info['total']} | {info['notice']}")
        for part in info.get("searches", []):
            print(part["source_url"], "|", part["total"], "found | generated", part["search_generated"])
        for row in data["results"]:
            print(" | ".join(f"{key}: {value or 'unknown'}" for key, value in row.items()))
    if "--json" not in argv and data["meta"].get("skipped"):
        print("Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
