#!/usr/bin/env python3
"""Look up NZQA education organisation listings and provider details."""
import argparse
import unicodedata
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://www.nzqa.govt.nz"
SEARCH = ROOT + "/providers/results.do"
DETAIL = ROOT + "/providers/details.do?providerId="
OWNER = "New Zealand Qualifications Authority"
LICENCE = "NZQA copyright. CC BY 4.0 with exceptions. Apply to NZQA for commercial use."
NOTE = ("NZQA listings may include trading names and repeated locations. Missing fields are unknown. "
        "Check the source for changes, conditions and statutory actions.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)



def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(value).split())


def field(pattern, body, optional=False):
    found = re.findall(pattern, body, re.S)
    if optional and not found:
        return None
    if len(found) != 1:
        raise ValueError("Missing or repeated NZQA field")
    return text(found[0]) or None


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nzqa.govt.nz"},
                                         timeout=15, max_bytes=2_500_000, same_page=True)
    if final != url:
        raise ValueError("Unexpected NZQA redirect")
    page = body.decode("utf-8")
    if not re.search(r'<div id="footer">.*?</html>', page, re.S):
        raise ValueError("Incomplete NZQA page")
    return page


def listing(row):
    cells = re.findall(r"<td>(.*?)</td>", row, re.S)
    if len(cells) != 3 or not text(cells[0]) or "<" in cells[0] + cells[1]:
        raise ValueError("Changed NZQA listing cells")
    provider_id = field(r'<a href="/providers/details\.do\?providerId=(-?[0-9]+)">', cells[2])
    return dict(name=text(cells[0]), location=text(cells[1]) or None,
                provider_id=provider_id, url=DETAIL + provider_id)


def search(page, query):
    if "<h1>Education Organisations</h1>" not in page:
        raise ValueError("Missing NZQA provider search")
    if 'matching <b>' in page:
        raise ValueError("Unexpected filter on the NZQA register")
    empty_page.no_next_page(page)
    if "There are no providers found using those search criteria." in empty_page.visible(page):
        empty_page.check(page)
        if re.search(r"There are \d+ Education Organisations|providerId=|providerTable", page):
            raise ValueError("Provider results disagree with empty notice")
        return [], []
    total = int(field(r"There are (\d+) Education Organisations", page))
    tables = re.findall(r'<table class="tableData providerTable" id="ap">(.*?)</table>', page, re.S)
    if len(tables) != 1 or re.findall(r"<th\b[^>]*>(.*?)</th>", tables[0]) != ["Name", "Location", ""]:
        raise ValueError("Changed NZQA provider columns")
    rows = re.findall(r'<tr class="(?:odd|even)">(.*?)</tr>', tables[0], re.S)
    if len(rows) != total or tables[0].count("</tr>") != total + 1:
        raise ValueError("Incomplete NZQA register.")
    matches, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            item = listing(row)
        except ValueError:
            skipped.append(pos)
            continue
        if query in plain(item["name"]):
            matches.append(item)
    if total and len(skipped) == total:
        raise ValueError("Unreadable NZQA register")
    if total and not matches:
        if skipped:
            raise ValueError(f"No readable match, but {len(skipped)} register rows could not be read")
        raise InputError("No matching provider name")
    return matches, skipped


def details(page, provider_id):
    """The provider's published details, or None when NZQA says the ID has no provider."""
    if "No provider was found with the given provider ID." in empty_page.visible(page):
        empty_page.check(page)
        if (not re.search(r"<h1>Organisations >> NZQA -\s*</h1>", page) or "<h2>Statutory Actions</h2>" not in page
                or re.search(r"Education Organisation\s+(?:number|location)</span>|[=?](?:org|providerId)=", page)):
            raise ValueError("Provider details disagree with empty notice")
        return None
    name = field(r"<h1>Organisations >> NZQA - ([^<]*)</h1>", page)
    references = re.findall(r'href="/(?:nzqf/search/results\.do\?org|providers/nqf-accreditations\.do\?providerId)=(-?\d+)"', page)
    if not name or any(value != provider_id for value in references) or "<h2>Statutory Actions</h2>" not in page:
        raise ValueError("Mismatched or incomplete NZQA detail page")
    number = field(r"Education Organisation\s+number</span></td>\s*<td>(-?[0-9]+)</td>", page, provider_id.startswith("-"))
    location = field(r"Education Organisation\s+location</span></td>\s*<td>(-?[0-9]+)</td>", page, provider_id.startswith("-"))
    category = field(r">Provider Category</td>\s*<td>\s*([1-4])\s*<div", page, True)
    if category is None and ">Provider Category</td>" in page:
        raise ValueError("Unrecognised provider category")
    date = field(r">Date first registered with NZQA\s*<div[^>]*>.*?</div>\s*</td>\s*<td>([^<]*)</td>", page, True)
    statement = field(r"<h4>International students</h4>\s*<p>([^<]+)<", page, True)
    if statement is not None and "Code of Practice" not in statement:
        raise ValueError("Changed international student statement")
    return dict(provider_id=provider_id, name=name, organisation_number=number, location_number=location,
                provider_category=category, first_registered_as_shown=date, international_student_code=statement,
                url=DETAIL + provider_id)


def run(argv):
    meta = provenance(ROOT + "/providers/index.do", OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--name", help="Search NZQA education organisation names")
    options.add_argument("--id", help="Follow a provider_id from a name search")
    parser.add_argument("--limit", type=int, help="First 1 to 1000 search listings (default 20)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.name is not None:
            query = " ".join(args.name.split())
            limit = 20 if args.limit is None else args.limit
            if not 1 <= limit <= 1000 or not 1 <= len(query) <= 150 or not query.isprintable():
                raise InputError("Enter a name up to 150 characters and a limit from 1 to 1000")
            query = plain(query)
            if not query:
                raise InputError("Enter a provider name")
            url = SEARCH + "?" + urlencode(dict(regionCode=0, typeCode="", category="",
                                               copApprovalStatus="", nameQuery=""))
            meta["source_url"] = url
            rows, skipped = search(fetch(url), query)
        else:
            if args.limit is not None or not re.fullmatch(r"-?[0-9]{1,12}", args.id):
                raise InputError("Use the exact NZQA detail ID without --limit")
            url = DETAIL + args.id
            meta["source_url"] = url
            row = details(fetch(url), args.id)
            rows = [row] if row else []
            limit = 1
        meta = provenance(url, OWNER, licence=LICENCE)
        note = NOTE
        if not rows and not skipped:
            note += (" No providers listed for this search. Check NZQA for current information." if args.name else
                     " NZQA lists no provider under this detail ID. Use a provider_id from a name search. "
                     "This does not show whether an organisation is registered.")
        if skipped:
            note += f" Skipped {len(skipped)} unreadable register rows at positions {skipped}. Matches may be missing."
        meta.update(skipped=skipped, skipped_count=len(skipped), partial=bool(skipped or len(rows) > limit),
                    total=len(rows), returned=min(len(rows), limit), paging_complete=len(rows) <= limit,
                    register_update_date="unknown", note=note)
        return result_envelope(rows[:limit], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | register update unknown | retrieved {meta['retrieved_at']}")
        print(meta["source_url"])
        coverage = "complete" if not meta["partial"] else "partial"
        print(f"{meta['returned']} of {meta['total']} listings | {coverage}")
        print(meta["note"])
        for row in result["results"]:
            print(row["name"], "| detail ID", row["provider_id"])
            if "location" in row:
                print("  Location", row["location"] or "unknown", "|", row["url"])
            else:
                print("  Organisation", row["organisation_number"] or "unknown", "| location number", row["location_number"] or "unknown")
                print("  Category", row["provider_category"] or "unknown", "| first registered",
                      row["first_registered_as_shown"] or "unknown")
                print("  International student Code statement", row["international_student_code"] or "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
