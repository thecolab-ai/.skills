#!/usr/bin/env python3
"""Read Otago Polytechnic's international fees comparison table."""
import argparse
from collections import defaultdict
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.op.ac.nz"
URL = f"https://{HOST}/international/fees-and-scholarship/international-fees-table"
OWNER = "Otago Polytechnic"
NOTE = ("Undated comparison table. Fees change annually. Confirm the year and fee on the programme page. "
        "Tuition only, NZD per year. Quote Scholarship applied as printed, without assuming a discount, "
        "payable amount or eligibility. Missing values and unlisted years unknown. Non-commercial use only.")
HEADERS = ["Programmes", "Level", "Location", "Duration", "Intake", "IELTS (overall)",
           "Total fees NZD (per year)", "Scholarship applied", ""]
SPANS = ["12", "2", "4", "4", "4", "3", "4", "4", "2"]
WITHDRAWN = re.compile(r'<(?:s|strike|del|script|template|style)\b|<[^>]*(?:\bhidden\b|line-through|'
                       r'display\s*:\s*none|visibility\s*:\s*collapse)', re.I)
PRICE = re.compile(r"\$[1-9]\d{0,2}(?:,\d{3})*")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def fields(row, tag):
    cells = re.findall(fr"<{tag}\b.*?</{tag}>", row, re.S)
    if (len(cells) != len(SPANS) or len(cells) != row.count(f"<{tag}") or "rowspan" in row
            or re.findall(r'colspan="(\d+)"', row) != SPANS or WITHDRAWN.search(row)):
        raise ValueError("Changed or withdrawn cells")
    values = [plain(cell) for cell in cells]
    if any("\ufffd" in value for value in values):
        raise ValueError("Unreadable cell text")
    return values


def programme(row, area):
    title, level, location, duration, intake, ielts, fee, applied, link = fields(row, "td")
    href, = re.findall(r'<a href="(/programmes/nzqa/[a-z0-9-]+/?)"', row)
    if (not title or not area or link or f'data-href="{href}"' not in row
            or 'data-student-type="International"' not in row or not PRICE.fullmatch(fee)
            or (applied and not PRICE.fullmatch(applied))
            or (ielts and not re.fullmatch(r"[1-9](?:\.5)?", ielts))
            or (level and not re.fullmatch(r"10|[1-9]|—", level))):
        raise ValueError("Unrecognised programme")
    return dict(study_area=area, programme=title, level=level or None, location=location or None,
                duration=duration or None, intake=intake or None, ielts_overall=ielts or None,
                tuition_nzd_per_year=fee, scholarship_applied=applied or None,
                programme_url=f"https://{HOST}{href}")


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page
            or re.search(r"""rel\s*=\s*['"]?next\b|class="[^"]*pagination""", page, re.I)):
        raise ValueError("Incomplete or paged comparison table")
    intro, table, after = re.split(r'(<table class="study-area__table">.*?</table>)', page, flags=re.S)
    wrapper = re.search(r"<div\b[^>]*>\s*\Z", intro)
    if not wrapper or "study-area__table-wrapper" not in wrapper[0] or WITHDRAWN.search(wrapper[0]):
        raise ValueError("Missing or withdrawn tuition table wrapper")
    title, = re.findall(r'<h1 class="standard-header-subtitle">(.*?)</h1>', intro, re.S)
    if (plain(title) != "International fees table" or "tuition only" not in intro or
            'data-student-type="International"' not in intro or page.count("<table") != 1):
        raise ValueError("Unrecognised tuition schedule")
    foot, = re.findall(r'^(.*?)<h2\b[^>]*>Frequently asked questions</h2>', after, re.S)
    head, opening, body, closing, end = re.split(r'(<tbody\b[^>]*>|</tbody>)', table)
    if not opening.startswith("<tbody") or closing != "</tbody>" or WITHDRAWN.search(opening):
        raise ValueError("Missing or withdrawn tuition table body")
    notes = plain(foot)
    header, = re.findall(r"<tr\b.*?</tr>", head, re.S)
    if (fields(header, "th") != HEADERS or WITHDRAWN.search(head + end + foot)
            or "\ufffd" in notes or "Studying full-time from July" not in notes or "online only" not in notes):
        raise ValueError("Changed headings or missing fee notes")
    blocks = re.findall(r"<tr\b.*?</tr>", body, re.S)
    if not blocks or len(blocks) != body.count("<tr") or len(blocks) != body.count("</tr>"):
        raise ValueError("Broken table rows")
    area = None
    fees, skipped = [], []
    versions = defaultdict(set)
    for i, block in enumerate(blocks, 1):
        if ("data-href=" not in block and block.count("<td") == 1) or "category-row" in block or "category-cell" in block or 'colspan="39"' in block:
            area = plain(block)
            if (not area or "\ufffd" in area or WITHDRAWN.search(block) or block.count("<td") != 1
                    or 'colspan="39"' not in block or "data-href=" in block):
                raise ValueError(f"Unverified study area at row {i}")
            continue
        try:
            row = programme(block, area)
        except ValueError:
            skipped.append(f"Row {i} {plain(block)[:100]}")
            continue
        versions[row["programme_url"]].add(tuple(v for k, v in row.items() if k != "study_area"))
        fees.append(row)
    if not fees:
        raise ValueError("No verifiable international tuition entries")
    for row in fees:
        row["conflicting_listings"] = len(versions[row["programme_url"]]) > 1
    meta = provenance(URL, OWNER, licence="Non-commercial use only")
    meta.update(latest_data=None, fee_year=None, currency="NZD", warning=NOTE, source_notes=notes,
                total=len(fees) + len(skipped), verified_programme_links=len(versions),
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True)
    return fees, meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Text in programme, study area or location")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Enter nonblank search text")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=25)
        fees, meta = parse(page)
        matches = [r for r in fees if any(term in fold(r[key] or "") for key in ("study_area", "programme", "location"))]
        if not matches:
            if meta["partial"]:
                raise ValueError("No verified match in partial table")
            raise Invalid("No matching listing. Omit --search to see the table.")
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify international tuition table. {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("{returned} of {total} listings | {verified_programme_links} verified links across one page".format(**meta))
        print(NOTE)
        print(meta["source_notes"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(" | ".join(f"{key} = {value if value is not None else 'unknown'}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
