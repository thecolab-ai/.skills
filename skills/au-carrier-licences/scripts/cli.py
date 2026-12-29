#!/usr/bin/env python3
"""Find carrier licences in the Australian Communications and Media Authority register."""
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


HOST = "www.acma.gov.au"
URL = f"https://{HOST}/register-licensed-carriers"
COUNTS = f"https://{HOST}/register-carrier-licences-and-nominated-carrier-declarations"
OWNER = "Australian Communications and Media Authority"
LICENCE = OWNER + " © Commonwealth of Australia. CC BY 4.0 with exclusions."
COLUMNS = ["Carrier licence number", "Carrier name", "ACN/ABN/Place of registration",
           "Status of carrier licence", "Date granted", "Date surrendered or cancelled",
           "Carrier licence", "Standard carrier licence conditions", "Additional carrier licence conditions", "Notes"]
KEYS = ["number", "name", "registration", "licence_status", "granted", "surrendered_or_cancelled",
        "licence", "standard_conditions", "additional_conditions", "notes"]
LINK = r'href="(https://(?:(?:www\.)?data\.gov\.au|www\.legislation\.gov\.au)/[^"]+)"'
MONTHS = "January February March April May June July August September October November December".split()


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def as_date(value, today):
    day, month, year = value.split()
    stamp = date(int(year), MONTHS.index(month) + 1, int(day))
    if stamp > today:
        raise ValueError("Future register date")
    return stamp


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
    actual = urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != HOST or actual.query
            or actual.path.rstrip("/") != urlsplit(url).path.rstrip("/")):
        raise ValueError("Unexpected register URL or filters")
    return body.decode("utf-8", "replace")


def get(url):
    page = fetch_page(url)
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|>\s*Next(?: page)?\s*(?:[›»→]|&(?:rsaquo|raquo);)?\s*<|class="pager\b""",
                         page, re.I)):
        raise ValueError("Incomplete register")
    return page


def table_rows(table):
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if ((not rows and body.strip()) or len(rows) != body.count("<tr") or re.search("rowspan|colspan", table)
            or body.count("<td") != table.count("<td")):
        raise ValueError("Unexpected register layout")
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != row.count("<td"):
            raise ValueError("Incomplete row")
        yield cells


def summary(page, today):
    table, = [t for t in re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
              if "Total carrier licences granted" in t]
    stamp, = re.findall(r"Status Number \((\d{1,2} \w+ \d{4})\)", text(table))
    counts = [(text(label), int(text(n))) for label, n in table_rows(table)]
    if [key for key, _ in counts] != ["Active", "Surrendered", "Cancelled", "Total carrier licences granted"]:
        raise ValueError("Unexpected headline counts")
    actual = dict(counts)
    # This cumulative register includes surrendered and cancelled licences.
    total = actual["Total carrier licences granted"]
    if total <= 0 or sum(value for _, value in counts[:3]) != total:
        raise ValueError("Inconsistent totals")
    return as_date(stamp, today), actual


def carrier(cells):
    if len(cells) != len(KEYS):
        raise ValueError("Incomplete carrier fields")
    row = {k: text(v) or None for k, v in zip(KEYS, cells)}
    if (not (row["name"] and row["registration"] and row["number"] and row["number"].isdecimal())
            or row["licence_status"] not in ("Current", "Surrendered", "Cancelled")):
        raise ValueError("Missing or unexpected licence details")
    links = {}
    for key, cell in zip(KEYS, cells):
        urls = re.findall(LINK, cell)
        if len(urls) != cell.count("<a ") or len(urls) > 1:
            raise ValueError("Unexpected register link")
        if urls:
            links[key] = html.unescape(urls[0])
    warnings = []
    if not row["granted"]:
        warnings.append("Grant date unknown.")
    if row["licence_status"] == "Current":
        if (row["surrendered_or_cancelled"] or "standard_conditions" not in links
                or ("licence" not in links and not (row["licence"] == "See note" and row["notes"]))
                or bool(row["additional_conditions"]) != ("additional_conditions" in links)):
            raise ValueError("Incomplete current licence or inconsistent status")
    elif not row["surrendered_or_cancelled"]:
        warnings.append("Surrender or cancellation date unknown.")
    row.update(links=links, warnings=warnings)
    return row


def register(page, today, counts):
    stamp, = re.findall(r'Last updated:\s*(\d{1,2} \w+ \d{4})\s*</div>', page)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(tables) != 4 or page.count("<table") != 4:
        raise ValueError("Missing or unexpected register section")
    raw = []
    for table in tables:
        headers = [text(x).replace("/ ", "/") for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
        if headers != COLUMNS:
            raise ValueError("Changed carrier columns")
        raw.extend(table_rows(table))
    expected = Counter(Current=counts["Active"], Cancelled=counts["Cancelled"], Surrendered=counts["Surrendered"])
    statuses = Counter(text(c[3]) for c in raw if len(c) > 3)
    if (len(raw) != counts["Total carrier licences granted"]
            or any(statuses[key] > expected[key] for key in expected)):
        raise ValueError("Licence counts disagree with ACMA summary")

    numbers = Counter(text(c[0]) for c in raw if c)
    entries, skipped = [], []
    for pos, cells in enumerate(raw, 1):
        try:
            row = carrier(cells)
            if numbers[row["number"]] > 1:
                raise ValueError("Duplicate licence number")
            entries.append(row)
        except ValueError as exc:
            label = " ".join(text(cell) for cell in cells[:2])
            skipped.append(f"Row {pos} {label} ({exc})")
    if not entries:
        raise ValueError("No verifiable carrier records")
    return as_date(stamp, today), entries, skipped


def identifiers(row):
    # Some entries have both current and former ABNs in one cell.
    for value in re.findall(r"(?<!\w)\d+(?: +\d+)*(?!\w)", plain(row["registration"])):
        yield value.replace(" ", "")


def match_field(row, term):
    number = re.fullmatch(r"(?:(?:carrier )?licen[cs]e(?: number| no\.?)? *)?#? *([0-9 ]+)", term)
    if number:
        digits = number[1].replace(" ", "")
        if digits == row["number"]:
            return "number"
        if term == number[1] and digits in identifiers(row):
            return "registration"
        return None
    registration = re.fullmatch(r"(acn|abn) *:? *([0-9 ]+)", term)
    if registration:
        digits = registration[2].replace(" ", "")
        length = 9 if registration[1] == "acn" else 11
        # A foreign registration number can also have nine digits.
        value = plain(row["registration"])
        # Preserve text fragments as printed, without treating partial digits
        # as an identifier or adding a label to an unlabelled field.
        if len(digits) < length and term in value:
            return "registration"
        if not re.fullmatch(r"[0-9 ]+", value) and not re.search(r"\b" + registration[1] + r"\b", value):
            return None
        return "registration" if len(digits) == length and digits in identifiers(row) else None
    for field in ("name", "registration", "notes"):
        if term in plain(row[field]):
            return field
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="company name fragment, licence number or registration text")
    parser.add_argument("--json", action="store_true")
    url = URL
    skipped = []
    try:
        args = parser.parse_args(argv)
        term = plain(args.query)
        if not term:
            raise Invalid("Enter carrier, licence number or registration text")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        url = COUNTS
        count_date, counts = summary(get(url), today)
        count_source = provenance(url, OWNER, licence=LICENCE, latest_data=count_date.isoformat())
        url = URL
        updated, rows, skipped = register(get(url), today, counts)
        matches = []
        for row in rows:
            field = match_field(row, term)
            if field:
                matches.append(dict(row, matched_field=field))
        if not matches:
            if skipped:
                raise ValueError(f"No verified match in partial register. Skipped {len(skipped)}: " + ", ".join(skipped))
            raise Invalid("No matching entry. Licence status unknown.")
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error. Check the register and try again" if code in (4, 5) else "Licence status unknown") + f": {exc}"
        if code == 3:
            message = "Sydney time zone unavailable. Configure IANA time zone data for Australia/Sydney."
        if "--json" in argv:
            info = provenance(url, OWNER, licence=LICENCE)
            if skipped:
                info.update(partial=True, skipped=skipped, skipped_count=len(skipped))
            print(json.dumps(error_envelope(code, message, info,
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence=LICENCE)
    warning = "Status as published. Live changes and retail provider identity unknown. Licence dates as printed."
    if (today - min(updated, count_date)).days > 90:
        warning += " Register or summary over 90 days old. May be stale."
    meta.update(latest_data=updated.isoformat(), summary_source=count_source, counts=counts,
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                total=counts["Total carrier licences granted"], returned=len(matches), paging_complete=True, warning=warning)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        for source in (meta, count_source):
            print(source["source_url"], source["latest_data"], "retrieved", source["retrieved_at"])
        print(LICENCE, "|", len(matches), "of", meta["total"], "licences")
        print(warning)
        if skipped:
            print("Partial register. Skipped", len(skipped), *skipped)
        for row in matches:
            if row["matched_field"] == "notes":
                print("Matched in notes")
            print(row["number"], row["name"], row["registration"], row["licence_status"], sep=" | ")
            print("Granted", row["granted"] or "unknown", "surrendered or cancelled",
                  row["surrendered_or_cancelled"] or "not listed")
            for key, link in row["links"].items():
                print(key, link)
            if row["notes"]:
                print(row["notes"])
            for warning in row["warnings"]:
                print(warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
