#!/usr/bin/env python3
"""Read Home Affairs designated regional postcode listings."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://immi.homeaffairs.gov.au/visas/working-in-australia/skill-occupation-list/regional-postcodes"
HOST = "immi.homeaffairs.gov.au"
OWNER = "Australian Government Department of Home Affairs"
LICENCE = "CC BY 3.0 Australia for covered material"
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland",
          "WA": "Western Australia", "SA": "South Australia", "TAS": "Tasmania",
          "ACT": "Australian Capital Territory", "NT": "Northern Territory",
          "NI": "Norfolk Island", "OTHER": "Other Territories"}
CATEGORIES = ("Cities and major regional centres", "Regional centres and other regional areas")
NOTE = ("Page edit date only. Current legal effect unknown. A postcode alone does not establish "
        "jurisdiction. Whole-jurisdiction rules apply only if the address is there. "
        "No address or visa eligibility check.")
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)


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


def clean(cell):
    return " ".join("".join(cell.itertext()).split())


def ranges(value):
    if value == "None" or re.fullmatch("All postcodes in [^0-9*]+", value):
        return []
    parts = re.split(", | and ", value)
    spans = []
    for part in parts:
        match = re.fullmatch(r"([0-9]{4})(?: to ([0-9]{4}))?\*?", part)
        if not match:
            raise ValueError("Unrecognised postcode range")
        first, last = match.groups()
        last = last or first
        if first > last or any(first <= b and last >= a for a, b, _ in spans):
            raise ValueError("Reversed or overlapping postcode ranges")
        spans.append((first, last, part))
    return spans


def parse(page, today):
    page = visible_html(page)
    page = page.replace("\u200b", "")
    if ("</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page)
            or "Category 2 'Cities and Major Regional Centres'" not in page
            or "Category 3 'Regional Centres and Other Regional Areas'" not in page):
        raise ValueError("Incomplete or changed postcode page")
    stamp, = re.findall(r'<span id="pageModified"[^>]*>(\d{1,2}/\d{1,2}/\d{4}) [^<]+</span>', page)
    edited = datetime.strptime(stamp, "%d/%m/%Y").date()
    if edited > today:
        raise ValueError("Future page edit date")
    (body, note), = re.findall(r"(<table>.*?</table>)\s*<p>(\*[^<]+)</p>\s*<br></div>", page, re.S)
    note = html.unescape(note)
    grant = re.fullmatch(r"\*Postcodes not applicable to visas granted before (\d{1,2} [A-Za-z]+ \d{4})\.", note)
    if not grant:
        raise ValueError("Missing or changed grant-date exception")
    datetime.strptime(grant[1], "%d %B %Y")
    table = ET.fromstring(body.replace("<br>", "<br/>"))
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1
            or [clean(c) for c in table[0][0]] != ["State or Territory", "Category", "Postcodes"]):
        raise ValueError("Unexpected postcode columns")
    rows, seen, skipped = [], set(), []
    for i, tr in enumerate(table[1]):
        if tr.tag != "tr" or any(c.tag != "td" or "colspan" in c.attrib for c in tr):
            raise ValueError("Unexpected table row")
        if i % 2 == 0:
            region, cat, *cells = tr
            state = clean(region)
            if region.get("rowspan") != "2" or state not in STATES.values() or state in seen:
                raise ValueError("Unknown or duplicated jurisdiction")
            seen.add(state)
            previous = []
            exclusions_verified = False
        else:
            cat, *cells = tr
        if clean(cat) != CATEGORIES[i % 2] or "rowspan" in cat.attrib or any("rowspan" in c.attrib for c in cells):
            raise ValueError("Unexpected category or span")
        category = 2 + i % 2
        if len(cells) != 1:
            skipped.append(f"{state} Category {category} (wrong number of postcode cells)")
            continue
        codes = cells[0]
        value = clean(codes)
        if value.startswith("All postcodes in "):
            if state in ("Western Australia", "South Australia", "Tasmania"):
                expected = f"{state} not mentioned in '{CATEGORIES[0]}' category above"
            elif state == "Other Territories":
                expected = "a Territory other than the Australian Capital Territory, the Northern Territory or Norfolk Island"
            elif state in ("Northern Territory", "Australian Capital Territory"):
                expected = "the " + state
            else:
                expected = state
            if value != "All postcodes in " + expected:
                raise ValueError("Unexpected whole-jurisdiction rule")
        try:
            parts = ranges(value)
        except ValueError as exc:
            skipped.append(f"{state} Category {category} ({exc})")
            continue
        # Check printed coverage even if a damaged marker prevents returning the row.
        coverage = [(a, b) for a, b, _ in parts]
        if "not mentioned in" in value:
            if not exclusions_verified:
                skipped.append(f"{state} Category {category} (Missing category 2 exclusions)")
                continue
        elif value.startswith("All postcodes in "):
            coverage = [("0000", "9999")]
        if any(a <= end and b >= start for a, b in coverage for start, end in previous):
            raise ValueError("Overlapping categories")
        previous = coverage
        marked = [clean(c) + "*" for c in codes.findall("strong")]
        if (state == "Queensland" and category == 2 and not marked
                or len(list(codes.iter("sup"))) != value.count("*")
                or marked != [part for _, _, part in parts if part.endswith("*")]):
            skipped.append(f"{state} Category {category} (Inconsistent exception markers)")
            continue
        exclusions_verified = bool(parts)
        rows.append(dict(state=state, category=category, label=clean(cat), postcodes=value,
                         exception=note if "*" in value else None, numeric_ranges=parts))
    if seen != set(STATES.values()) or len(table[1]) != len(seen) * 2 or not rows:
        raise ValueError("Incomplete jurisdictions or no readable rows")
    places = re.search(r"<li>Category 2 [–-] 'Cities and Major Regional Centres' of ([^<]+)</li>", page)
    return edited.isoformat(), rows, skipped, html.unescape(places[1]) if places else None


def lookup(args):
    state = None
    if args.state is not None:
        name = plain(args.state)
        key = name.replace(".", "").replace(" ", "").upper()
        state = STATES.get(key) or next((v for v in STATES.values() if plain(v) == name), None)
        if not state:
            raise InputError("Use a full state name or one of " + ", ".join(STATES))
    if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("Supply four postcode digits")
    body, _, final = nzfetch.fetch_bytes(
        URL, allowed_hosts={HOST}, timeout=15, max_bytes=4_000_000, expect_json=False)
    expected, actual = urlsplit(URL), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    edited, rows, skipped, places = parse(page, today)
    matches, conditional = [], []
    for row in rows:
        if state and row["state"] != state:
            continue
        parts = row.pop("numeric_ranges")
        if args.postcode:
            hit = next((p for a, b, p in parts if a <= args.postcode <= b), None)
            if row["postcodes"].startswith("All postcodes in "):
                if any(m["state"] == row["state"] for m in matches):
                    continue  # WA, SA and Tasmania exclude their preceding numeric ranges.
                row["matched_range"] = None
                (matches if state else conditional).append(row)
                continue
            if hit is None:
                continue
            row["matched_range"] = hit
            if not hit.endswith("*"):
                row["exception"] = None
        matches.append(row)
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=edited)
    meta.update(total_rows=len(rows) + len(skipped), returned=len(matches), paging_complete=True, warning=NOTE)
    if places and not state and not args.postcode:
        meta["category_2_places"] = places
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        meta["warning"] += f" Skipped {len(skipped)} rows: " + ", ".join(skipped)
    if conditional:
        meta["conditional_rules"] = conditional
    if not matches:
        if skipped:
            return error_envelope(6, "Incomplete postcode table. " + meta["warning"], meta)
        return error_envelope(2, "No matching printed range. Check the jurisdiction with --state. "
                              "Classification unknown.", meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", help="full jurisdiction name or " + ", ".join(STATES))
    parser.add_argument("--postcode", help="four digits, supply --state for jurisdiction rules")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify regional postcode table: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_rows']} rows on one page. {meta['warning']}")
        if "category_2_places" in meta:
            print("Category 2 places listed by Home Affairs |", meta["category_2_places"])
        for row in data["results"]:
            print(f"{row['state']} | Category {row['category']} | {row['label']} | {row['postcodes']}")
            if row.get("matched_range"):
                print("Matched range", row["matched_range"])
            if row["exception"]:
                print(row["exception"])
    if "--json" not in argv and data["meta"].get("conditional_rules"):
        stream = sys.stderr if "error" in data else sys.stdout
        print("Check the address jurisdiction. These rules are conditional, not numeric matches:", file=stream)
        for row in data["meta"]["conditional_rules"]:
            print(f"{row['state']} | Category {row['category']} | {row['postcodes']}", file=stream)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
