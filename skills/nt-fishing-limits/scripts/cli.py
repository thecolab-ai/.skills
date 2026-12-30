#!/usr/bin/env python3
"""Read Northern Territory recreational fishing possession limit tables."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


HOST = "nt.gov.au"
URL = f"https://{HOST}/marine/recreational-fishing/possession-and-size-limits/possession-limits-for-fish"
OWNER = "Northern Territory Government"
LICENCE = "NT Government copyright. See https://nt.gov.au/page/copyright-disclaimer-and-privacy"
NOTE = ("Summary only. Page modification is not an effective date. Current legal position, "
        "closures and additional local rules unknown. Keep all exceptions and protected species "
        "with the table. The at-risk column does not cover every vessel rule.")
CONTROL = "Special controls and key information"
HEADERS = (["Fish", "Personal possession limit", "At risk species with a vessel limit", CONTROL],
           ["Species exempt from the 15 fish general possession limit", "Personal possession limits", CONTROL])
OTHER = "All other fish species not subject to specific individual limits"
SECTIONS = ["Personal possession limits", "Limits for specific species", "Vessel limits for at-risk species",
            "Protected species", "Swim bladders"]


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(value):
    return plain(value)


def text(value):
    value = re.sub(r"<li\b[^>]*>", " • ", value)
    value = re.sub(r"<br\s*/?>|</(?:p|li|h3)>", " ", value)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def table(body, index):
    match = re.fullmatch(r"<p>(.*?)</p><table[^>]*>(.*?)</table>", body, re.S)
    if not match:
        raise ValueError("Unexpected table structure")
    intro, raw = match.groups()
    headings = [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", raw, re.S)]
    if headings != HEADERS[index] or re.search(r"rowspan|colspan", raw) or "15" not in text(intro):
        raise ValueError("Changed limit headings or scope")
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw, re.S)
    if (len(records) < (19, 10)[index] or raw.count("<tr") != len(records)
            or raw.count("</tr>") != len(records)
            or text(re.sub(r"<tr\b[^>]*>.*?</tr>", "", raw, flags=re.S))):
        raise ValueError("Incomplete or changed species list")
    rows = []
    for number, record in enumerate(records[1:], 1):
        cells = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)]
        if (len(cells) != len(headings) or record.count("<td") != len(cells) or not cells[0]
                or re.sub(r"<td\b[^>]*>.*?</td>", "", record, flags=re.S).strip()):
            label = (cells and cells[0]) or f"table {index + 1} row {number}"
            rows.append(dict(species=label, error=f"Skipped {label}: incomplete species cells"))
            continue
        name, limit, *risk, controls = cells
        valid_limit = re.fullmatch(r"[1-9]\d*(?: litres \([^)]+\))?", limit)
        if name == OTHER:
            if index or risk != [""] or not valid_limit:
                raise ValueError("Changed general row")
        elif not valid_limit or not controls or (not index and risk[0] not in ("Yes", "No")):
            rows.append(dict(species=name, error=f"Skipped {name}: unverified limit, controls or vessel flag"))
            continue
        rows.append(dict(species=name, personal_possession_limit=limit, scope=text(intro),
                         general_limit_exempt=bool(index), at_risk_vessel_flag=(risk[0] or None) if risk else None,
                         special_controls=controls or None))
    verified = [row for row in rows if "error" not in row]
    if not verified:
        raise ValueError("No verifiable limits in table")
    if not index and verified[-1]["species"] != OTHER:
        raise ValueError("Missing or incomplete general row")
    return rows


def parse(page, today):
    if ("</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page)
            or page.count("<table") != 2 or page.count("<h1>Possession limits for fish</h1>") != 1):
        raise ValueError("Missing, changed or paged NT summary")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if modified > today:
        raise ValueError("Future page date")
    intro, *cards = page.split('<div class="card-body">')
    names = [text(h) for h in re.findall(r'<h3 class="card-header[^"]*"[^>]*>(.*?)</h3>', page, re.S)]
    if len(cards) != 5 or names != SECTIONS:
        raise ValueError("Changed NT summary sections")
    general, = [text(p) for p in re.findall("<p>(.*?)</p>", intro, re.S) if "permanent place of residence" in p]
    if "15 fish" not in general:
        raise ValueError("General possession limit changed")
    bodies = []
    for card in cards:
        body, close, _ = card.partition("</div>")
        if not close:
            raise ValueError("Truncated section")
        bodies.append(body.strip())
    rows = table(bodies[0], 0) + table(bodies[1], 1)
    names = [r["species"] for r in rows if "error" not in r]
    if len(set(names)) != len(names):
        raise ValueError("Repeated species")
    for body, minimum in zip(bodies[2:], [3, 2, 6]):
        paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)
        if (not body.endswith("</p>") or len(paragraphs) < minimum
                or len(paragraphs) != body.count("</p>") or len(paragraphs) != len(re.findall(r"<p\b", body))
                or not all(text(p) for p in paragraphs)):
            raise ValueError("Incomplete possession notes")
    items = re.findall(r"<li\b[^>]*>(.*?)</li>", bodies[3], re.S)
    protected_entries = [text(item).rstrip(".") for item in items]
    if (len(protected_entries) < 4 or len(protected_entries) != bodies[3].count("</li>")
            or len(items) != len(re.findall(r"<li\b", bodies[3])) or not all(protected_entries)):
        raise ValueError("Incomplete protected species")
    return stamp, rows, dict(general_limit=general, at_risk_vessels=text(bodies[2]),
                             protected_entries=protected_entries,
                             protected_species=text(bodies[3]), swim_bladders=text(bodies[4]))


def rule_matches(term, rules):
    # Keep restrictions separate from the numeric limits of broader groups.
    protected = rules["protected_species"]
    matches = []
    for label in rules["protected_entries"]:
        name = fold(label)
        # The source shares the final noun in "northern river and speartooth sharks".
        if term in name or (name.endswith(" sharks") and term in name.partition(" and ")[0] + " sharks"):
            matches.append((label, SECTIONS[3], protected))
    if term == fold(SECTIONS[3]):
        matches = [(SECTIONS[3], SECTIONS[3], protected)]
    if term in fold(SECTIONS[4]) or ("swim bladder" in term and term in fold(rules["swim_bladders"])):
        matches.append((SECTIONS[4], SECTIONS[4], rules["swim_bladders"]))
    return [dict(record_type="rule", species=label, scope=section, personal_possession_limit=None,
                 general_limit_exempt=None, at_risk_vessel_flag=None, special_controls=wording)
            for label, section, wording in matches]


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=12, max_bytes=500_000)
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("species", help="species, group, protected species or swim bladders")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.species)
        if not term:
            raise Invalid("Enter a listed species or group")
        page = fetch_page(URL)
        stamp, rows, rules = parse(page, datetime.now(timezone(timedelta(hours=9, minutes=30))).date())
        warnings = [r["error"] for r in rows if "error" in r]
        matches = [r for r in rows if "error" not in r and term in fold(r["species"])]
        if not matches or term == fold(SECTIONS[3]):
            matches = rule_matches(term, rules)
        if not matches and warnings:
            raise ValueError("No verified match in partial summary. " + " ".join(warnings))
        if not matches:
            raise Invalid("No matching species or rule label. Limit unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Limits unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, latest_data=stamp,
                modification_zone="unspecified", warning=NOTE, **rules)
    if args.json:
        data = result_envelope(matches, meta)
        if warnings:
            meta.update(partial=True, skipped=len(warnings))
            data["warnings"] = warnings
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(f"{OWNER} | {URL} retrieved {meta['retrieved_at']}")
        is_rule = matches[0].get("record_type") == "rule"
        count = "Published rule" if is_rule else f"{len(matches)} of {len(rows)} rows"
        print(f"Modified {stamp} (zone unknown) | {count}")
        print(NOTE)
        if warnings:
            print("Skipped rows", len(warnings))
        for warning in warnings:
            print(warning)
        print(rules["general_limit"])
        for row in matches:
            if is_rule:
                print("Matched rule", row["species"], sep=" | ")
                continue
            print(row["species"], row["personal_possession_limit"], row["scope"], sep=" | ")
            print("At-risk vessel flag", row["at_risk_vessel_flag"] or "not listed")
            print(row["special_controls"] or "Controls unknown")
        for key in ("at_risk_vessels", "protected_species", "swim_bladders"):
            print(key.replace("_", " ").title(), rules[key], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
