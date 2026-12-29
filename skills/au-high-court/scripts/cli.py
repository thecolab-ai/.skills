#!/usr/bin/env python3
"""Read one page of High Court of Australia judgment listings since 1998."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.hcourt.gov.au"
PATH = "/cases-and-judgments/judgments/judgments-1998-current"
ROOT = f"https://{HOST}{PATH}"
OWNER = "High Court of Australia"
SIZE = 100
NOTE = ("Unofficial copy of High Court of Australia listings at the source URL. "
        "Search uses the Court's matching rules. Verify each citation and case number at its link.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8", "replace")


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def field(row, key, label):
    openings = list(re.finditer(r'<div class="field field--' + key + r'(?: [^"]*)?">', row))
    if len(openings) != 1:
        raise ValueError(f"Missing or repeated {key} field")
    # The bench may span several child divs. Read to the matching outer close.
    content = row[openings[0].end():]
    depth = 1
    for tag in re.finditer(r"</?div\b[^>]*>", content, re.I):
        depth += -1 if tag[0].startswith("</") else 1
        if not depth:
            break
    else:
        raise ValueError(f"Unclosed {key} field")
    parts = re.split(r"<br\s*/?>", content[:tag.start()], flags=re.I)
    value = " | ".join(filter(None, map(clean, parts)))
    if not value and key in ("citation", "hca-date-issued", "hca-matter-number", "legacy-before"):
        return None
    if not value.startswith(label) or not value[len(label):].strip():
        raise ValueError(f"Unexpected {key} in judgment")
    return value[len(label):].strip()


def judgment(path, row, citation):
    if "\ufffd" in row:
        raise ValueError("Unreadable text")
    if not re.fullmatch(re.escape(PATH) + r"/[\w.%-]+", path) or ".." in path:
        raise ValueError("Unexpected judgment link")
    title = field(row, "title", "")
    if citation and not re.fullmatch(r"\[[0-9]{4}\] HCA [1-9][0-9]*", citation):
        raise ValueError("Unexpected neutral citation")
    issued = field(row, "hca-date-issued", "Date:")
    numbers = field(row, "hca-matter-number", "Case Number:")
    warnings = []
    justices = None
    if "field--legacy-before" in row:
        try:
            justices = field(row, "legacy-before", "Before:")
        except ValueError:
            warnings.append("Unrecognised bench format in index.")
    if not citation:
        warnings.append("Citation unknown in index.")
    if issued:
        issued = datetime.strptime(issued, "%d %b %Y").date().isoformat()
        if citation and issued[:4] != citation[1:5]:
            warnings.append("Issue year differs from citation year.")
    else:
        warnings.append("Date unknown in index.")
    if not numbers:
        warnings.append("Case number unknown in index.")
    return dict(title=title, citation=citation, date=issued, case_numbers=numbers, justices=justices,
                url=f"https://{HOST}{path}", warnings=warnings)


CARD = re.compile(r"""<a class=['"]views-row-item views-row-item-judgement['"]([^>]*)>(.*?)</a>""", re.S)


def read_cards(records, start, skipped):
    parsed = {}
    counts = {"citation": Counter(), "url": Counter()}
    for index, (attrs, body) in enumerate(records, start):
        href = re.fullmatch(r'\s*href="([^"]+)"\s*', attrs)
        path = href[1] if href else ""
        # A damaged field elsewhere on the card cannot resolve an identity conflict.
        if path:
            counts["url"][f"https://{HOST}{path}"] += 1
        try:
            citation = field(body, "citation", "Citation:")
            if citation:
                counts["citation"][citation] += 1
            parsed[index] = judgment(path, body, citation)
        except ValueError as exc:
            try:
                name = field(body, "title", "")
            except ValueError:
                name = clean(body)[:120] or "unknown title"
            skipped.append(f"Listing {index} ({name}): {exc}")

    # Neither version of a conflicting identity is safe to cite.
    rows = []
    for index, row in parsed.items():
        duplicate = next((key for key, values in counts.items() if values[row[key]] > 1), None)
        if duplicate:
            skipped.append(f"Listing {index} ({row['title']}): repeated {duplicate}")
        else:
            rows.append(row)
    if not rows:
        raise ValueError(f"No verifiable judgments. Skipped {len(skipped)}. {skipped[0]}")
    return rows


def check_next(listing, page, search, more):
    links = re.findall(r"""<a\b[^>]*\brel=["']next["'][^>]*>""", listing, re.I)
    if len(links) != int(more):
        raise ValueError("Inconsistent Court pagination")
    if more:
        href = re.search(r'\shref="([^"]+)"', links[0])
        target = urlsplit(urljoin(ROOT, html.unescape(href[1]) if href else ""))
        expected = dict(search, items_per_page=str(SIZE), page=str(page))
        if (target[:3] != urlsplit(ROOT)[:3]
                or parse_qs(target.query, keep_blank_values=True) != {k: [v] for k, v in expected.items()}):
            raise ValueError("Court next link changed the requested page or search")


def parse(text, page, search, skipped=None):
    text = visible_html(text)
    text = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", text, flags=re.I | re.S)
    # Do not mistake words in the echoed query for a warning or a record.
    listing = re.sub(r"<input\b[^>]*>", "", text)
    outside = CARD.sub("", listing)
    if ("\ufffd" in outside or "</html>" not in text
            or not re.search(r'(?<=["\s])view-id-judgments(?=["\s])', outside)):
        raise ValueError("Incomplete or unexpected judgment listing")
    if re.search(r"unavailable|maintenance|unable to load|something went wrong|bad gateway|"
                 r"internal server error|gateway timeout|(?:search|service|site) is (?:currently )?down\b|"
                 r"unexpected error|service outage|try again later", clean(outside), re.I):
        raise ValueError("Court listing reports a service problem")
    for key in ("keywords", "case_number"):
        values = re.findall(r'<input [^>]*name="' + key + r'" value="([^"]*)"', text)
        if len(values) != 1 or html.unescape(values[0]) != search.get(key, ""):
            raise ValueError("Court did not confirm the requested search")
    summary = re.findall(r'<div class="view-summary">Displaying (\d+) - (\d+) of (\d+) results?</div>', text)
    # The Court omits the summary for an unmatched search. Both facets
    # are explicitly empty and the judgments view contains only whitespace.
    if page == 1 and search and (not summary or summary == [("0", "0", "0")]):
        if re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|views-row-item|field--citation|"""
                     r"unavailable|maintenance|unable to load", listing, re.I):
            raise ValueError("Inconsistent empty Court index")
        if summary and listing.count("view-summary") == 1:
            return [], 0, 0, 0
        facets = re.findall(r'data-drupal-facet-id="([^"]+)" class="facet-empty facet-hidden"', text)
        if (facets == ["justices", "judgment_date"] and listing.count("view-id-judgments") == 1
                and re.search(r'<option value="100" selected="selected">100</option>', text)
                and re.search(r'<div class="views-element-container"><div class="view view-judgments '
                              r'view-id-judgments view-display-id-page_judgement_past_2000 '
                              r'js-view-dom-id-[a-f0-9]+">\s*</div>\s*</div>', text)
                and "view-summary" not in listing):
            return [], 0, 0, 0
    if len(summary) != 1:
        raise ValueError("No verifiable result count. Check search, page or changed Court format.")
    start, end, total = map(int, summary[0])
    if page > 1 and (page - 1) * SIZE >= total and not end:
        raise InputError("Page outside judgment results")
    if start != (page - 1) * SIZE + 1 or total < start or end != min(page * SIZE, total):
        raise ValueError("Inconsistent Court pagination")
    check_next(listing, page, search, end < total)
    records = CARD.findall(listing)
    if len(records) != end - start + 1 or listing.count("views-row-item-judgement") != len(records):
        raise ValueError("Incomplete judgment page")
    rows = read_cards(records, start, skipped if skipped is not None else [])
    return rows, start, end, total


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--keywords", help="Court keyword search")
    group.add_argument("--case-number", help="Court case number search, e.g. M105/2025")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Page numbers start at 1")
        search = {}
        if args.keywords is not None:
            term = " ".join(args.keywords.split())
            if not any(c.isalnum() for c in term) or len(term) > 255:
                raise InputError("Supply up to 255 characters of keyword text including a letter or digit")
            search["keywords"] = term
        if args.case_number is not None:
            number = re.fullmatch(r"([A-Z])\s*([0-9]{1,6})\s*/\s*([0-9]{4})", args.case_number.strip().upper())
            if not number:
                raise InputError("Use a Court case number such as M105/2025")
            search["case_number"] = f"{number[1]}{number[2]}/{number[3]}"
        query = dict(search, items_per_page=SIZE)
        if args.page > 1:
            query["page"] = args.page - 1
        url = ROOT + "?" + urlencode(query)
        text = fetch_text(url)
        skipped = []
        rows, start, end, total = parse(text, args.page, search, skipped)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    meta = provenance(url, OWNER)
    complete = not total or (start == 1 and end == total)
    meta.update(total=total, start=start, end=end, returned=len(rows), page=args.page,
                partial=bool(skipped) or not complete, skipped_count=len(skipped), skipped=skipped,
                paging_complete=complete, next_page=args.page + 1 if end < total else None,
                note=NOTE if complete else "Partial results, one page only. " + NOTE)
    if skipped:
        meta["note"] += f" Skipped {len(skipped)} unverifiable listings. Results are partial."
    # Keywords search names. A citation can yield unrelated hits and omit the judgment.
    term = search.get("keywords", "").strip("\"'‘’“”")
    citation = re.fullmatch(r"\[?([0-9]{4})\]?\s*HCA\s*([1-9][0-9]*)", term, re.I)
    if citation:
        target = f"[{citation[1]}] HCA {citation[2]}"
        meta["note"] += " The Court searches case and party names."
        if any(row["citation"] == target for row in rows):
            meta["note"] += f" Exact citation {target} appears on this page."
        else:
            meta["note"] += f" No exact citation match for {target} in returned rows. Its status is unknown."
    if not total:
        meta["note"] += " No judgments listed. Other decisions unknown."
    return result_envelope(rows, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{m['note']}\n{m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['start']}-{m['end']} of {m['total']} | next page {m['next_page'] or 'none'}")
        for skipped in m["skipped"]:
            print(skipped)
        for r in data["results"]:
            print(f"\n{r['citation'] or 'unknown citation'} | {r['date'] or 'unknown date'} | {r['title']}")
            print(f"{r['case_numbers'] or 'unknown case number'} | {r['url']}")
            if r["justices"]:
                print("Before:", r["justices"])
            for warning in r["warnings"]:
                print(warning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
