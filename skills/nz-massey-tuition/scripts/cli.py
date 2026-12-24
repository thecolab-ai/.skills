#!/usr/bin/env python3
"""Read Massey University tuition estimates by qualification."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.massey.ac.nz"
BASE = "https://www.massey.ac.nz/study/fees-and-funding/tuition-fees-for-{}-students/"
OWNER = "Massey University"
LICENCE = "© Massey University. All rights reserved. https://www.massey.ac.nz/about/disclaimer/"
ITEM = '<div class="mu-accordion__item">'
FAKE = r'<span\b[^>]*class="table__fake-th"[^>]*>(.*?)</span>'


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def read_table(section, body, url):
    before, table, after = re.split(r"<table\b[^>]*>|</table>", body)
    notes = clean(before.partition("</summary>")[2])
    footnote = clean(after)
    head, data = table.split("</thead>")
    columns = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    if not columns:
        raise ValueError("no column headings")
    pathway = columns[0] == "Pre-degree qualification type"
    if pathway:
        if columns[1:-1] not in (["Length of study"], ["Length of study", "Credits and courses"]):
            raise ValueError("unknown pathway columns")
        label = "Estimate of total tuition fees for "
    else:
        if columns[:-1] != ["Qualification"] or "full-time study" not in notes:
            raise ValueError("unknown columns or missing study load")
        label = "Estimate of fees for "
    match = re.fullmatch(label + r"(20\d\d)", columns[-1])
    if not match:
        raise ValueError("unknown fee year or units")
    rows, skipped = [], []
    blocks = re.split(r"<tr\b[^>]*>", data)[1:]
    if not blocks or "</tbody>" not in data or data.count("</tr>") != len(blocks):
        raise ValueError("incomplete table")
    for number, block in enumerate(blocks, 1):
        row, close, _ = block.partition("</tr>")
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        headers = [clean(h) for h in re.findall(FAKE, row, re.S)]
        values = [clean(re.sub(FAKE, "", cell, flags=re.S)) for cell in cells]
        if (not close or len(values) != len(columns) or headers != columns or not all(values)
                or re.search(r"\b(?:rowspan|colspan)=|<(?:s|del|strike)\b|line-through", row)
                or not re.fullmatch(r"\$[0-9]+(?:,[0-9]{3})*(?:\.\d{2})?(?: [–-] \$[0-9]+(?:,[0-9]{3})*(?:\.\d{2})?)?"
                                    r"(?: \(.+\)| for .+)?", values[-1])
                or "�" in "".join(values)):
            skipped.append(f"{section} row {number}: {values[0] if values else 'unknown'}")
            continue
        rows.append(dict(section=section, qualification=values[0], fee_year=match[1],
                         estimate_nzd=values[-1], fee_heading=columns[-1],
                         length_of_study=values[1] if pathway else None,
                         credits_and_courses=values[2] if len(values) == 4 else None,
                         section_notes=notes, table_footnote=footnote or None, source_url=url))
    return rows, skipped


def parse(page, audience):
    empty_page.no_next_page(page)
    intro, *groups = page.split(ITEM)
    if (f"Tuition fees for {audience} students" not in clean(intro)
            or 'id="Feesdisclaimer"' not in page or "</html>" not in page
            or re.search(r"[?&]page=\d", page, re.I)):
        raise ValueError("Wrong student group, incomplete page or unexpected pagination")
    paras = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S)]
    terms = [p for p in paras if ("New Zealand dollars" in p and "GST" in p)
             or ("non-tuition fees" in p and "not included" in p)]
    if len(terms) != 2:
        raise ValueError("Missing or changed currency, GST or fee exclusions")
    entries, skipped, warnings = [], [], []
    toc = re.search(r'data-component="on-this-page"[^>]*>(.*?)</ul>', intro, re.S)
    if not toc:
        warnings.append("Unable to verify section list")
    else:
        for anchor in re.findall(r'href="#([\w-]+)"', toc[1]):
            if f'id="{anchor}"' not in page:
                warnings.append(f"Missing linked section: {anchor}")
    if len(re.findall(r"<table\b", page)) != len(groups):
        warnings.append("Unexpected number of fee tables")
    for i, group in enumerate(groups, 1):
        body, end, _ = group.partition("</details>")
        heading = re.search(r'<h2\b[^>]*id="([\w-]+)"[^>]*>(.*?)</h2>', body, re.S)
        if not heading or not end or not clean(heading[2]):
            skipped.append(f"table {i}: incomplete qualification section")
            continue
        section = clean(heading[2])
        try:
            rows, errors = read_table(section, body, BASE.format(audience) + "#" + heading[1])
        except ValueError as exc:
            skipped.append(f"{section}: {exc}")
            continue
        entries.extend(rows)
        skipped.extend(errors)
    if not entries:
        raise ValueError("No verifiable Massey estimates")
    unread = bool(skipped or warnings)
    years = sorted({row["fee_year"] for row in entries})
    for year in years:
        if int(year) < nztime.now().year:
            warnings.append(f"Historical {year} estimates. Current fees for these rows unknown.")
    return entries, dict(student_group=audience, fee_terms=terms, fee_years=years,
                         parsed=len(entries), skipped=skipped, skipped_count=len(skipped),
                         warnings=warnings, unread=unread, partial=bool(skipped or warnings), paging_complete=True)


def render(meta, results):
    print(f"{LICENCE}\n{meta['source_url']} retrieved {meta['retrieved_at']}")
    print(meta["student_group"], "tuition estimates in NZD", ", ".join(meta["fee_years"]))
    print(*meta["fee_terms"], sep="\n")
    if meta["partial"]:
        print("Partial results", *meta["warnings"], *meta["skipped"], sep="\n")
    section = None
    for row in results:
        if section != row["section"]:
            section = row["section"]
            print(section, row["fee_heading"], row["source_url"], sep=" | ")
            print(row["section_notes"])
            if row["table_footnote"]:
                print(row["table_footnote"])
        print(" | ".join(x for x in (row["qualification"], row["length_of_study"],
                                     row["credits_and_courses"], row["estimate_nzd"]) if x))
    print(f"{len(results)} matches among {meta['parsed']} readable rows")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("students", choices=["domestic", "international"])
    parser.add_argument("--qualification", help="Case-insensitive substring of qualification")
    parser.add_argument("--json", action="store_true")
    url = BASE.format("domestic")
    try:
        args = parser.parse_args(argv)
        url = BASE.format(args.students)
        query = plain(args.qualification or "")
        if args.qualification is not None and not query:
            raise InputError("Supply a qualification name")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True)
        rows, info = parse(page, args.students)
        results = [r for r in rows if query in plain(r["qualification"])]
        unread = info.pop("unread")
        if not results:
            if unread:
                raise ValueError("No match in the readable rows, but some could not be read. "
                                 + "; ".join(info["skipped"] + info["warnings"]))
            raise InputError("No matching qualification on this page. Its fees are unknown.")
        years = sorted({row["fee_year"] for row in results})
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=years[-1])
        meta.update(info, returned=len(results))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not str(exc).startswith("invalid JSON"):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        render(meta, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
