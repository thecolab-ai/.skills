#!/usr/bin/env python3
"""Read NSW architect nominations or one individual registration."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "NSW Architects Registration Board"
HOST = "https://www.architects.nsw.gov.au"
ROOT = HOST + "/architects-register"
# The Board's own search form is untidy: it closes a label it never opened and leaves a div open.
FORM_DAMAGE = ("<label/> does not close itself in <div>", "<div> not closed before </fieldset> in <fieldset>")
LICENCE = "NSW Architects Registration Board copyright. Personal purposes only without permission."
NOTE = ("Possible matches only. No register update date or completeness guarantee. "
        "Business results count nominations and can repeat a firm. "
        "Check the Board record. Identity, current authority and insurance are unverified.")
FIRM = ["Business Entity Name", "Nominated Architect", "Suburb", "Postcode", "Telephone"]
PERSON = ["Full name", "Reg No.", "Category", "Suburb", "Postcode", "PII"]
SIZE = 20


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def normal(text):
    return "".join(c for c in text.upper() if c.isalnum())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--firm", help="company or trading name")
    group.add_argument("--registration", help="individual registration number")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.registration is not None:
        if not re.fullmatch("[0-9]{1,10}", args.registration) or args.page != 1:
            raise InvalidInput("Use a numeric registration number with page 1")
        return ROOT + "/architects?" + urlencode({"regSearchNo": args.registration}), args
    args.firm = args.firm.strip()
    if not 1 <= args.page <= 1000 or len(args.firm) > 100 or not args.firm.isprintable() or not normal(args.firm):
        raise InvalidInput("Use a company or trading name up to 100 characters and page 1–1000")
    params = {"regSearchName": args.firm}
    if args.page > 1:
        params["start"] = (args.page - 1) * SIZE
    return ROOT + "/firms?" + urlencode(params), args


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def record(row, args):
    fields = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if len(fields) != 6 or row.count("<td") != 6:
        raise ValueError("unexpected register columns")
    individual = args.registration is not None
    name = fields[0 if individual else 1]
    paths = re.findall(r'href="(/architects-register/architect/[0-9]+)"', name)
    if not clean(name) or len(paths) > 1 or ("<a " in name and not paths):
        raise ValueError("missing or ambiguous architect")
    profile = HOST + paths[0] if paths else None
    if individual:
        if clean(fields[1]) != args.registration or not clean(fields[2]):
            raise ValueError("registration number or category mismatch")
        result = dict(name=clean(name), registration=args.registration, category=clean(fields[2]))
        suburb, postcode = fields[3:5]
    else:
        if not clean(fields[0]):
            raise ValueError("missing business name")
        result = dict(business_name=clean(fields[0]), nominated_architect=clean(name))
        suburb, postcode = fields[2:4]
    return dict(result, suburb=clean(suburb) or None, postcode=clean(postcode) or None, profile_url=profile)


def parse(text, args):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("incomplete register")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", text, re.S)
    noun = "architects" if args.registration else "business entities"
    notice = f"There are no {noun} found that meet your search criteria."
    if notice in clean(main) and 'id="arbresults"' not in main:
        asked = {"regSearchNo": args.registration} if args.registration else {"regSearchName": args.firm}
        empty_page.check(text, region="#no_results", notice=notice, fields=asked, damage=FORM_DAMAGE)
        field = "regSearchNo" if args.registration else "regSearchBusName"
        asked, = re.findall(rf'<input\b[^>]*\bid="{field}"[^>]*\bvalue="([^"]*)"', main)
        if normal(html.unescape(asked)) != normal(args.registration or args.firm) or "<table" in main:
            raise ValueError("empty search not confirmed by the Board")
        if args.page > 1:
            raise InvalidInput("No additional page confirmed for this search")
        return [], 1
    heading, = re.findall(r'<h3 class="title\s*">(.*?)</h3>', main, re.S)
    label = "Individuals with registration number" if args.registration else "Business entities with Name"
    match = re.fullmatch(label + r' "(.+)"', clean(heading))
    if not match or normal(match[1]) != normal(args.registration or args.firm):
        raise ValueError("search not confirmed by the Board")
    table, = re.findall(r'<table id="arbresults"[^>]*>(.*?)</table>', main, re.S)
    headers = [clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    blocks = re.findall(r'<tr class="(?:odd|even)">(.*?)</tr>', body, re.S)
    if (headers != (PERSON if args.registration else FIRM) or not blocks
            or len(blocks) != body.count("<tr") or len(blocks) != body.count("</tr>")):
        raise ValueError("unexpected register layout")
    if main.count(f'<option value="{SIZE}" selected="selected">{SIZE}</option>') != 1:
        raise ValueError("page size changed")
    pages = 1
    page = args.page
    counts = re.findall(r"Page (\d+) of (\d+)", main)
    if counts or 'aria-label="Pagination"' in main:
        (current, total), = counts
        pages = int(total)
        marker, = re.findall(r'aria-current="page">(\d+)</span>', main)
        if int(current) != page or marker != current or not 1 <= page <= pages:
            raise ValueError("requested page not confirmed")
    elif page != 1:
        raise InvalidInput("No additional page confirmed for this search")
    empty_page.loaded(text)
    links = re.findall(r'<a class="next" href="([^"]+)"', main)
    if page < pages:
        link, = links
        target = urlsplit(html.unescape(link))
        expected = {"regSearchName": [match[1]], "start": [str(page * SIZE)]}
        if target.path != "/architects-register/firms" or parse_qs(target.query) != expected or len(blocks) != SIZE:
            raise ValueError("incomplete or inconsistent next page")
    elif links or len(blocks) > SIZE:
        raise ValueError("unexpected register pagination")
    else:
        empty_page.whole_list(text)
    if args.registration and (len(blocks) != 1 or pages != 1):
        raise ValueError("ambiguous individual registration")
    return [record(row, args) for row in blocks], pages


def run(argv):
    url = ROOT
    try:
        url, args = arguments(argv)
        text = nzfetch.fetch_text(url, allowed_hosts={"www.architects.nsw.gov.au"}, timeout=20, max_bytes=1500000, same_page=True)
        rows, pages = parse(text, args)
        page = args.page
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(latest_data=None, page=page, pages=pages, returned=len(rows), warning=NOTE,
                    total=(page - 1) * SIZE + len(rows) if page == pages else None,
                    next_page=page + 1 if page < pages else None, paging_finished=page == pages)
        if not rows:
            meta["warning"] += " No Board matches. Registration unknown."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify Board register. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE)
        print(f"Page {meta['page']}/{meta['pages']} · {meta['returned']} rows · total {meta['total'] if meta['total'] is not None else 'unknown'}")
        print(meta["warning"])
        for row in data["results"]:
            print(" | ".join(f"{k}={v if v is not None else 'unknown'}" for k, v in row.items()))
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
