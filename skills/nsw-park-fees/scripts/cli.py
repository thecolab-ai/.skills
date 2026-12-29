#!/usr/bin/env python3
"""Read the NSW parks list of motor vehicle entry fees."""
import html, re, unicodedata
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nationalparks.nsw.gov.au"
URL = ROOT + "/passes-and-fees/fee-collecting-parks"
PUBLISHER = "NSW National Parks and Wildlife Service"
CREDIT = "© State of New South Wales (DCCEEW), CC BY 4.0 extracts. Personal non-commercial site use."
NOTICE = ("Motor vehicle entry fees in AUD. Publication date and freshness unknown. "
          "The list includes entries under review. Missing listings do not imply free entry. "
          "Vehicle-specific rates may differ when the list does not specify a vehicle type.")
HEADING = "See which parks charge motor vehicle entry fees"

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


def page_link(href, url):
    target, _, query = href.partition("?")
    return (not target or target.rstrip("/") in (url, url.removeprefix(ROOT))) and bool(
        re.search(r"(?:^|&)(?:page|start)=\d+", query, re.I))


def paged(page, url):
    links = re.findall(r"""<a\b[^>]*?\shref\s*=\s*["']?([^"'\s>]+)""", page, re.I)
    return any(page_link(html.unescape(link), url) for link in links)


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


PARK_LINK = r'href="(/visit-a-park/parks/[a-z0-9-]+)"'


def park(block):
    title, body = block.strip().split("</p>", 1)
    path, = re.findall(PARK_LINK, title)
    name = clean(title)
    if not title.startswith("<p>") or not name or "$" in name:
        raise ValueError("Invalid park title")
    # Keep every paragraph and bullet together. A simple price field
    # would drop exceptions for individual locations or seasons.
    if not re.fullmatch(r"\s*(?:<p>[^<]+</p>\s*)?(?:<ul>\s*(?:<li>[^<]+</li>\s*)+</ul>\s*)?", body):
        raise ValueError(f"Unrecognised fee structure for {name}")
    lines = [clean(s) for s in re.findall(r"<(?:p|li)>([^<]+)<", body)]
    if not lines or not all(lines):
        raise ValueError(f"Missing fee text for {name}")
    if lines != ["Park entry under review - no fees collected"]:
        count = re.match(r"(\d+) areas within the park charge fees", lines[0])
        charges = lines[1:] if count else lines
        if not charges or any(not re.search(r"\$[0-9]", s) for s in charges):
            raise ValueError(f"Missing charge for {name}")
        if count and int(count[1]) != len(lines) - 1:
            raise ValueError(f"Incomplete area list for {name}")
    return dict(park=name, park_url=ROOT + path, fee_lines=lines)


def parse(page):
    if "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page) or paged(page, URL):
        raise ValueError("Incomplete or paginated page")
    if re.search(r"service unavailable|unable to load|temporarily unavailable|under maintenance", clean(page), re.I):
        raise ValueError("Unavailable fee listing")
    total, = re.findall(r"Motor vehicle entry fees are charged at (\d+) of the", page)
    _, panel = re.split(HEADING + r"\s*</h3>", page)
    content, _ = panel.split("</accordion-panel>", 1)
    *blocks, rest = content.split("<hr />")
    if not blocks or rest.strip() or len(blocks) != int(total):
        raise ValueError("Fee listing count mismatch")
    # Count identities before validating charges. A malformed price does
    # not make another listing for the same name or URL trustworthy.
    titles = [block.partition("</p>")[0] for block in blocks]
    names = Counter(clean(title).casefold() for title in titles)
    urls = Counter(path for title in titles for path in re.findall(PARK_LINK, title))
    rows, skipped = [], []
    for number, block in enumerate(blocks, 1):
        try:
            row = park(block)
            if names[row["park"].casefold()] > 1 or urls[row["park_url"].removeprefix(ROOT)] > 1:
                raise ValueError("Duplicate fee listing")
            rows.append(row)
        except ValueError:
            name = clean(block.split("</p>", 1)[0])
            skipped.append(name[:100] or f"listing {number}")
    if not rows:
        raise ValueError("No verifiable fee listings")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--park", type=str.strip, help="park or reserve name fragment, then fee text if unmatched")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, PUBLISHER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        if args.park is not None and not plain(args.park):
            raise InvalidInput("Enter a nonblank park name")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.nationalparks.nsw.gov.au"},
                                             timeout=15, max_bytes=500000)
        if final not in (URL, URL + "/"):
            raise ValueError("Unexpected redirect away from the requested page.")
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body.decode("utf-8"), flags=re.I | re.S)
        meta = provenance(URL, PUBLISHER, licence=CREDIT)
        rows, skipped = parse(page)
        total = len(rows)
        notice = NOTICE
        basis = re.findall(r"<p>(This fee relates to motor vehicles[^<]+)</p>", page)
        if len(basis) == 1:
            meta["entry_basis"] = clean(basis[0])
        if skipped:
            meta["partial"] = True
            notice += f" Skipped {len(skipped)} fee listings: " + ", ".join(skipped)
        if args.park:
            term = plain(args.park)
            matches = [r for r in rows if term in plain(r["park"])]
            if not matches:
                matches = [r for r in rows if any(term in plain(line) for line in r["fee_lines"])]
                if matches:
                    notice += " Matched fee text instead of a park name."
            rows = matches
        if not rows:
            if skipped:
                raise ValueError("Cannot rule out a match. " + notice)
            raise InvalidInput("No matching fee listing. Fee unknown. Omit --park for the published list.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW fee list: {exc}", meta)
    meta.update(total=total, returned=len(rows), paging_complete=True, latest_data=None,
                currency="AUD", timezone="Australia/Sydney", notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{CREDIT}\n{URL} • retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} listings • NSW local time • {meta['notice']}")
        if "entry_basis" in meta:
            print(meta["entry_basis"])
        for row in data["results"]:
            print(row["park"], row["park_url"])
            for line in row["fee_lines"]:
                print("  " + line)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
