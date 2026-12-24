#!/usr/bin/env python3
"""Read the South Island IQP register maintained by Timaru District Council."""
import argparse
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Timaru District Council"
HOST = "www.timaru.govt.nz"
PATH = "/services/building/independent-qualified-persons/iqp-search"
BASE = "https://" + HOST
URL = BASE + PATH
NOTE = ("Personal, informational and non-commercial use only. One undated register response. "
        "No independent total or update date. Listed area does not establish service coverage. "
        "SS7 includes inspection-only records. Read the number record for restrictions.")
CODE = r"(?:SS[0-9]+(?:\.[A-Z0-9]+)?|[A-Z])"
RECORD_START = r"""<div class=(?:"iqp-record"|'iqp-record')>"""


class RegisterPage(HTMLParser):
    results = 0

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if not value:
                continue
            if key == "rel" and "next" in value.lower().split():
                raise ValueError("Unexpected next page")
            if key == "class":
                if "pagin" in value.lower():
                    raise ValueError("Unexpected pagination")
                self.results += sum(token in ("iqp-record", "iqp-results") for token in value.split())
                if self.results > 1:
                    raise ValueError("Multiple result blocks")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def areas(page):
    block, = re.findall(r'<select id="AreaName" name="Area"[^>]*>(.*?)</select>', page, re.S)
    pairs = re.findall(r'<option value="([^"]*)"[^>]*>([^<>]*)</option>', block)
    names = [html.unescape(value) for value, label in pairs if value and html.unescape(value) == clean(label)]
    if (not names or len(names) != len(set(names)) or len(names)+1 != len(pairs)
            or pairs[0][0] or len(pairs) != block.count("<option")):
        raise ValueError("Incomplete area list")
    return names


def choices(page):
    pairs = re.findall(r'<input type="checkbox" name="Systems" value="(SI[0-9]+[A-Z]?)"[^>]*>([^<]+)</label>', page)
    options = {key: clean(label) for key, label in pairs}
    if (not pairs or len(options) != len(pairs) or len(pairs) != page.count('name="Systems"')
            or any(not re.fullmatch(CODE + r" .+", label) for label in options.values())):
        raise ValueError("Missing or unexpected system options")
    return options


def check_rows(block, *, allow_empty=False):
    rows = re.findall(r"<tr>(.*?)</tr>", block, re.S)
    if (not rows and not allow_empty) or len(rows) != block.count("<tr") or len(rows) != block.count("</tr>"):
        raise ValueError("Missing or incomplete register rows")
    return rows


def form_only(page, number=None):
    return (not re.search(r"<table\b|iqp-(?:record|results)|\?IqpNumber=|<h2>IQP |Person Details", page, re.I)
            and bool(areas(page) and choices(page)) and nothing_listed(page, number))


def nothing_listed(page, number=None):
    """The register prints records above its form. With none, only the introduction is left there.

    A number search is repeated in the form's number box. An area or system search is not repeated.
    """
    empty_page.check(page, query=number)
    above, = re.findall(r'<div id="content"[^>]*>.*?(?=<div id="iqp-search-form")', page, re.S)
    return empty_page.visible(above).removeprefix("Listen ") == "Use the form below to search our IQP register."


def by_area(page, area, *, filtered=False):
    if area not in areas(page):
        raise Invalid("Use the exact area spelling from --areas")
    if re.search(RECORD_START, page):
        # A single hit goes directly to a detail page.
        number, = re.findall(r'<h2>IQP ([0-9]+):', page)
        record = by_number(page, number)
        if (record["area"] or "").casefold() != area.casefold():
            raise ValueError("Wrong area")
        return [record]
    if 'class="iqp-results"' not in page:
        # A valid area and system with no hits returns just the search form.
        if filtered and form_only(page):
            return []
        raise ValueError("No verifiable results table")
    table, = re.findall(r'<div class="iqp-results"><h2>IQP Search Results</h2><table [^>]+>(.*?)</table></div>', page, re.S)
    head, body = table.split("<tbody>")
    if clean(head) != "IQP # Name Area Company Systems" or not body.endswith("</tbody>"):
        raise ValueError("Changed register headings")
    output = []
    for row in check_rows(body, allow_empty=True):
        match = re.fullmatch(r'<th>([0-9]+)</th><td><a href="(' + re.escape(PATH) +
                             r'\?IqpNumber=\1)">([^<]+)</a></td><td>([^<]*)</td><td>([^<]*)</td>'
                             r'<td[^>]*>([^<]+)</td>', row)
        if not match:
            raise ValueError("Incomplete search result")
        number, link, name, location, company, codes = match.groups()
        systems = [clean(code) for code in codes.split(",")]
        if (not clean(name) or clean(location).casefold() != area.casefold()
                or not all(re.fullmatch(CODE, code) for code in systems)):
            raise ValueError("Unexpected register name, area or systems")
        output.append(dict(number=number, name=clean(name), area=clean(location),
                           company=clean(company) or None, system_codes=systems, record_url=BASE + link))
    if len({r["number"] for r in output}) != len(output) or page.count("?IqpNumber=") != len(output):
        raise ValueError("Repeated number or incomplete table")
    if not output:
        empty_page.check(page, notice="IQP Search Results")
    return output


def by_number(page, number):
    (found, name, person, systems), = re.findall(
        RECORD_START + r'<h2>IQP ([0-9]+): ([^<]+)</h2><h3>Person Details</h3>'
        r'<table [^>]*>(.*?)</table><h3>Systems</h3><table [^>]*>(.*?)</table></div>', page, re.S)
    if found != number or not clean(name):
        raise ValueError("Wrong IQP record")
    area, = re.findall(r"<th>Area</th><td>([^<]*)</td>", person)
    company, = re.findall(r"<th>Company</th><td>([^<]*)</td>", person)
    head, body = systems.split("<tbody>")
    if clean(head) != "System Description" or not body.endswith("</tbody>"):
        raise ValueError("Changed system headings")
    entries = []
    for row in check_rows(body):
        pair = re.fullmatch(r"<th>([^<]*)</th><td>([^<]*)</td>", row)
        if not pair or not re.fullmatch(CODE, clean(pair[1])) or not clean(pair[2]):
            raise ValueError("Invalid system description")
        entries.append(dict(code=clean(pair[1]), description=clean(pair[2])))
    return dict(number=found, name=clean(name), area=clean(area) or None, company=clean(company) or None,
                system_codes=[entry["code"] for entry in entries], systems=entries,
                record_url=URL + "?IqpNumber=" + found)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--systems", action="store_true")
    mode.add_argument("--areas", action="store_true")
    mode.add_argument("--area", help="Exact location from --areas")
    mode.add_argument("--number", help="IQP number from a search result")
    parser.add_argument("--system", help="Council filter ID from --systems, e.g. SI009")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.system is not None and (not args.area or not re.fullmatch(r"SI[0-9]+[A-Z]?", args.system)):
            raise Invalid("Use --system with --area and an ID from --systems")
        if args.area is not None:
            if not args.area.strip() or len(args.area) > 80:
                raise Invalid("Choose a location with --areas")
            query = (dict(Area=args.area, Systems=args.system) if args.system
                     else dict(Surname="", OtherNames="", Company="", Area=args.area))
            url += "?" + urlencode(query)
        if args.number is not None:
            if not re.fullmatch(r"[1-9][0-9]{0,8}", args.number):
                raise Invalid("Expected an IQP number")
            url += "?IqpNumber=" + args.number
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=600000, same_page=True)
        if ('id="iqp-search-form"' not in page or "</html>" not in page or "\ufffd" in page
                or re.search(r"[?&]page=\d", page, re.I)):
            raise ValueError("Incomplete, changed or paginated register response")
        register = RegisterPage()
        register.feed(page)
        register.close()
        empty_page.no_next_page(page)
        label = None
        if args.areas:
            rows = [dict(area=a) for a in areas(page)]
        elif args.systems:
            rows = [dict(filter_id=k, label=v) for k, v in choices(page).items()]
        elif args.area:
            if args.system:
                label = choices(page).get(args.system)
                if label is None:
                    raise Invalid("Unknown system ID. See --systems.")
            rows = by_area(page, args.area, filtered=label is not None)
            if label and not all(label.split()[0] in r["system_codes"] for r in rows):
                raise ValueError("Search returned different system codes")
        else:
            rows = [] if form_only(page, args.number) else [by_number(page, args.number)]
        meta = provenance(url, OWNER, licence="Personal, informational and non-commercial use only")
        meta.update(latest_data=None, rows_on_page=len(rows), reported_total=None, returned=len(rows),
                    paging_complete=True, coverage="unknown", system_filter=args.system, filter_label=label, note=NOTE if rows else NOTE +
                    " No IQP records listed for this search. The register shows no message for this, so check the "
                    "number or area. Registration unknown.")
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(2 if isinstance(exc, Invalid) else 6,
                              str(exc) if isinstance(exc, Invalid) else "Cannot verify IQP table or record. Coverage unknown.",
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
        print("{returned} returned of {rows_on_page} on page.".format(**meta), meta["note"])
        if meta["filter_label"]:
            print("Council filter", meta["system_filter"], meta["filter_label"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value if value is not None else 'unknown'}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
