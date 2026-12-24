#!/usr/bin/env python3
"""Read the Local Court of NSW fee schedule with all conditions per list item."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://localcourt.nsw.gov.au/locations--lists-and-forms/forms-and-fees/fees.html"
OWNER = "Local Court of New South Wales"
LICENCE = "CC BY 4.0 for covered NSW Government material"
SECTIONS = {"civil": "Local Court Civil Fees", "miscellaneous": "Miscellaneous Fees",
            "criminal": "Local Court Criminal Fees", "sheriff": "Sheriff's Fees"}
NOTE = ("Published schedule only. Excludes the Chief Industrial Judge's Court. "
        "Keep amounts with conditions. N/A does not establish a zero fee.")


class InvalidInput(ValueError):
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


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", "").split())


def check_charges(standard):
    # Check each price band independently, before the separate corporation rate.
    wording = standard.casefold()
    if "execution of a writ for the levy of property" in wording or "proceeds of enforcement" in wording:
        rate = r"([0-9]+(?:\.[0-9]+)?)%"
        exception = re.search(r"the " + rate + r" levy \(below\) is not payable in relation to "
                              r"writs executed by the marshal in admiralty", wording)
        charge = re.search(r"plus " + rate + r" of the proceeds of enforcement", wording)
        if not exception or not charge or exception[1] != charge[1] or wording.count("%") != 2:
            raise ValueError("Missing or inconsistent Sheriff levy and exception")
    bands = re.split(r"\([ab]\)", wording)
    if "guard property" in wording and "per sheriff's officer per day -" in wording:
        expected = [2]
    elif "transcript" in wording:
        expected = [0, 2, 2]
    elif ("standard retrieval request" in wording
          or "filing a notice of appeal" in wording and "district court" in wording
          or "for up to 20 pages" in wording):
        expected = [0, 1, 1]
    elif "10 pages" in wording:
        expected = [2]
    else:
        return
    if [len(re.findall(r"\$[0-9]", band)) for band in bands] != expected:
        raise ValueError("Incomplete or changed multi-part fee")


def parse(page, today):
    if "\ufffd" in page or "</html>" not in page:
        raise ValueError("Incomplete schedule")
    empty_page.no_next_page(page)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    intro, *panels = main.split('<div class="nsw-accordion__title">')
    names = [text(p.split("</div>", 1)[0]) for p in panels]
    if names != [*SECTIONS.values(), "Chief Industrial Judge's Court Fees"]:
        raise ValueError("Changed fee schedule headings")
    start, = re.findall(r"These fees apply from (\d{1,2} [A-Za-z]+ \d{4})\.", text(intro))
    effective = datetime.strptime(start, "%d %B %Y").date()
    stamp, = re.findall(r'Last updated:\s*</span>\s*<time datetime="([0-9-]+)">', main)
    updated = datetime.strptime(stamp, "%Y-%m-%d").date()
    if max(updated, effective) > today:
        raise ValueError(f"Future schedule effective {effective}, edited {updated}. Current fees unknown")

    rows = []
    for (key, title), panel in zip(SECTIONS.items(), panels[:-1], strict=True):
        before, _, body = panel.partition("<ol>")
        items, end, after = body.partition("</ol>")
        if (not end or "<li" in before + after or "<ol" in after or "$" in text(before + after)
                or not items.strip().endswith("</li>")):
            raise ValueError(f"Incomplete fee list in {title}")
        for number, item in enumerate(items.strip().split("</li>")[:-1], 1):
            if not item.strip().startswith("<li>") or item.count("<li") != 1:
                raise ValueError(f"Malformed entry in {title}")
            wording = text(item)
            prices = re.findall(r"\$[0-9][0-9,]*", wording)
            standard = re.split("corporation fee:", wording, flags=re.I)[0]
            check_charges(standard)
            if (not prices or re.search(r"\$(?![0-9]|N/A)", wording)
                    or (key != "sheriff" and not re.search(r"standard fees?: .*?\$[0-9]", standard, re.I))
                    or re.search(r"standard fees?: (?!\$[0-9]|\(a\))", standard, re.I)
                    or (key in ("civil", "miscellaneous")
                        and not re.search(r"Corporation fee: \$?(?:[0-9]|N/A)", wording, re.I))):
                raise ValueError(f"Missing fee in {title} item {number}")
            row = dict(section=key, heading=title, list_position=number, wording=wording)
            if "guard property" in wording.casefold() and len(set(prices)) > 1:
                row["warning"] = "Conflicting amounts printed for guarding property. Applicable amount unknown."
            rows.append(row)
    return rows, effective.isoformat(), updated.isoformat()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=SECTIONS)
    parser.add_argument("--search", help="substring in the fee wording")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise InvalidInput("Enter a non-blank search")
        page = nzfetch.fetch_text(URL, allowed_hosts={"localcourt.nsw.gov.au"}, timeout=10,
                                  max_bytes=1_000_000, same_page=True)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, effective, updated = parse(page, today)
        matches = [r for r in rows if (not args.section or args.section == r["section"])
                   and term in plain(r["wording"])]
        if not matches:
            raise InvalidInput("No matching fee wording in the selected sections. Fee unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(effective_from=effective, currency="AUD", total=len(rows), returned=len(matches),
                    paging_complete=True, coverage=NOTE)
        if (today - datetime.fromisoformat(effective).date()).days >= 365:
            meta["coverage"] += " Schedule at least 365 days old. Current fees unknown."
        result = result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | AUD | effective {effective} | updated {updated} | retrieved {meta['retrieved_at']}")
        print(f"{len(matches)} of {len(rows)} items on one page | {URL}\n{meta['coverage']}")
        for row in matches:
            print(f"{row['heading']} ({row['list_position']}) | {row['wording']}")
            if row.get("warning"):
                print(row["warning"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
