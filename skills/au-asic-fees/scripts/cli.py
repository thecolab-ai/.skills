#!/usr/bin/env python3
"""Read ASIC's fee indexation summary or annual company review fees."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from provenance import provenance, result_envelope, error_envelope
import nzfetch
from source_markup import visible_html

OWNER = "Australian Securities and Investments Commission"
URL = "https://download.asic.gov.au/asic-nga/data/fees-data-current.json"
PAGE = "https://www.asic.gov.au/for-business-and-companies/forms-and-fees/all-fees/fee-indexation"
REVIEW = "https://www.asic.gov.au/for-business-and-companies/companies/company-annual-review"
REVIEW_TYPES = {
    "A52": "a proprietary company (except special purpose company)",
    "A58": "a special purpose company (proprietary)",
    "A53": "a special purpose company (public)",
    "A51": "a public company (except special purpose company or a small transferring financial institution)",
}
TERMS = "ASIC copyright. Check permission before reproducing content."
GROUPS = {
    "company": ("Company Fees", {
        "I02": ("registration", "share capital"), "R01": ("company name",),
        "LPF1_ETM": ("late payment", "up to one month"), "LPF2_ETM": ("late payment", "more than one month"),
        "A15": ("voluntary deregistration",), "A52": ("annual review", "proprietary company"),
        "A54": ("annual review", "registered scheme", "public company"),
    }),
    "business-name": ("Business name fees", {
        "BZA": ("registration or renewal", "one year"), "BZB": ("registration or renewal", "three years"),
    }),
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def group_name(value):
    return plain(value).replace(" ", "-")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def content(cell):
    return " ".join("".join(cell.itertext()).split())


def labels(page, skipped, review):
    page = re.sub(r"<script\b[^>]*>.*?</script>", "", page, flags=re.S | re.I)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if re.search(r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)|class\s*=\s*['"][^'"]*pagination""", page, re.I):
        raise ValueError("Unexpected paging")
    if review:
        block, = re.findall(r"Current annual company fees are:\s*</p>\s*<ul>(.*?)</ul>", page, re.S)
        items = re.findall(r'<li><span data-fee-amount="(\w+)">\{(\w+)\}</span> for ([^<]+)</li>', block)
        if block.count("<li") > len(REVIEW_TYPES):
            raise ValueError("Unexpected annual review list")
        for code, expected in REVIEW_TYPES.items():
            matches = [(key, name.rstrip(".")) for attr, key, name in items if attr == code]
            if len(matches) != 1 or matches[0][0] != code or plain(matches[0][1]) != expected:
                skipped.append(code + " annual review label")
                continue
            yield "annual-review", "Annual review fee for " + matches[0][1], code
        return
    tables = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    for (group, (title, items)), raw in zip(GROUPS.items(), tables, strict=True):
        table = ET.fromstring(raw.replace("&nbsp;", " "))
        header, = table.findall("thead/tr")
        headings = [title, "From 1 July {YEARFEE}", "From 1 July {P_YEARFEE}"]
        if ([content(c) for c in header] != headings or [c.tag for c in header] != ["th"] * 3
                or len(header[1].findall(".//span[@data-fee-amount='YEARFEE']")) != 1):
            raise ValueError("Unrecognised indexation heading")
        body, = table.findall("tbody")
        by_code, unknown = {}, []
        for pos, row in enumerate(body, 1):
            valid = row.tag == "tr" and [c.tag for c in row] == ["td"] * 3 and len(row[1]) == 1
            code = row[1][0].get("data-fee-amount") if valid else None
            if code in items:
                by_code.setdefault(code, []).append(row)
            else:
                unknown.append(f"{group} row {pos}: {content(row)[:90]}")
        # A malformed row may also leave an expected code missing. Count it once.
        missing = [code for code in items if code not in by_code]
        for i in range(max(len(unknown), len(missing))):
            detail = unknown[i] if i < len(unknown) else ""
            prefix = missing[i] + " missing label " if i < len(missing) else ""
            skipped.append((prefix + detail).strip())
        for code, terms in items.items():
            candidates = by_code.get(code, [])
            if not candidates:
                continue
            if len(candidates) > 1:
                skipped.append(code + " repeated label")
                continue
            row = candidates[0]
            name = content(row[0])
            # ASIC uses the scheme code in the attribute and public company in the placeholder.
            placeholder = "A51" if code == "A54" else code
            if not all(t in plain(name) for t in terms) or content(row[1]) != "{"+placeholder+"}":
                skipped.append(code + " " + name)
                continue
            yield group, name, code


def parse(page, data, today, skipped=None, review=False):
    page = visible_html(page)
    if skipped is None:
        skipped = []
    if not isinstance(data, list) or not data:
        raise ValueError("Missing fee list")
    records = {}
    for pos, item in enumerate(data, 1):
        if not isinstance(item, dict) or not isinstance(item.get("code"), str) or not item["code"].strip():
            skipped.append(f"download row {pos} without fee code")
            continue
        records.setdefault(item["code"].upper(), []).append(item)

    def unique(code, key):
        values = [item.get(key) for item in records.get(code, [])]
        if not values or not isinstance(values[0], str) or any(v != values[0] for v in values):
            raise ValueError(f"Missing or conflicting {key} for {code}")
        return values[0]

    year = unique("YEARFEE", "amount")
    if not re.fullmatch(r"[1-9]\d{3}", year) or int(year) > today.year - (today.month < 7):
        raise ValueError("Invalid or future fee year")
    rows = []
    for group, name, code in labels(page, skipped, review):
        try:
            amount = unique(code, "amount")
            if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*", amount):
                raise ValueError("Invalid AUD fee")
            scope = None
            if code == "A54" and amount != unique("A51", "amount"):
                raise ValueError("Inconsistent scheme and public company amounts")
            scope_code = "A51" if code == "A54" else code
            if scope_code in ("A51", "A52"):
                scope = " ".join(html.unescape(unique(scope_code, "description")).split())
                subject = "public" if scope_code == "A51" else "proprietary"
                if (not plain(scope).startswith(f"a {subject} company (except ")
                        or not scope.endswith(")") or "special purpose" not in plain(scope) or "<" in scope):
                    raise ValueError("Unexpected annual review qualifications")
                if review and plain(scope).replace("(except a ", "(except ") != REVIEW_TYPES[code]:
                    raise ValueError("Annual review exclusions disagree with the list")
            elif review:
                # The download describes the public rate as non-proprietary.
                description = re.sub(r"</?span\b[^>]*>", "", unique(code, "description"), flags=re.I)
                verb = "is" if code == "A58" else "is not"
                if plain(description).rstrip(" *") != f"a special purpose company that {verb} a proprietary company":
                    raise ValueError("Special purpose company type disagrees with the list")
            rows.append(dict(group=group, item=name, aud=int(amount[1:].replace(",", "")), company_scope=scope))
        except ValueError as exc:
            skipped.append(f"{code} {name}: {exc}")
    if not rows:
        raise ValueError("No verifiable fee entries")
    return rows, year + "-07-01"


def fetch(url, limit):
    download = url == URL
    host = "download.asic.gov.au" if download else "www.asic.gov.au"
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={host}, timeout=12, max_bytes=limit,
                                        expect_json=download)
    if final.rstrip("/") != url:
        raise ValueError("Unexpected fee source redirect")
    return raw.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", type=group_name, choices=[*GROUPS, "all", "annual-review"])
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        review = args.group == "annual-review"
        url = REVIEW if review else PAGE
        page = fetch(url, 800000)
        url = URL
        data = json.loads(fetch(URL, 300000))
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        skipped = []
        rows, date = parse(page, data, today, skipped, review)
        matches = [r for r in rows if args.group in ("all", r["group"])]
        scope = "Annual company review fees" if review else "Current fee indexation tables only"
        if int(date[:4]) < today.year - (today.month < 7):
            scope = "Old fee year. Current fees unknown."
        meta = dict(provenance(URL, OWNER, licence=TERMS), latest_data=date, effective_from=date,
                    indexation_page=PAGE, total=len(rows), returned=len(matches), currency="AUD",
                    scope=scope, complete_page=not skipped, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if review:
            meta["annual_review_page"] = REVIEW
        if not matches:
            return error_envelope(6, "No verifiable fees in requested group", meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify ASIC fees: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"].get("skipped", []), file=sys.stderr)
    else:
        print("ASIC | {scope} | from {effective_from} | {returned}/{total} items".format(**data["meta"]))
        if data["meta"]["partial"]:
            print("Partial. Skipped", data["meta"]["skipped_count"], *data["meta"]["skipped"])
        if "annual_review_page" in data["meta"]:
            print(data["meta"]["annual_review_page"])
        for row in data["results"]:
            print("{group} | {item} | AUD {aud}".format(**row))
            if row["company_scope"]:
                print("Company scope", row["company_scope"])
        print("{indexation_page} | {source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
