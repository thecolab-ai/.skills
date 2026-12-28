#!/usr/bin/env python3
"""Read Australian deceased organ donation totals from ANZOD's latest monthly report."""
import argparse
import calendar
from datetime import datetime
import html as html_text
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

INDEX = "https://anzorrg.org.au/reports?registry=anzod&type=monthly+report"
PREFIX = "https://anzorrg.org.au/reports/anzod-monthly-report-on-deceased-organ-donation-australia-"
ASSETS = "https://assets.anzorrg.org.au/assets/publications/"
OWNER = "Australia and New Zealand Organ Donation Registry (ANZOD)"
CREDIT = ("© ANZORRG. Data supplied by ANZOD. Reporting and interpretation are the user's "
          "responsibility and do not represent ANZORRG or ANZOD policy or interpretation.")
NOTE = ("Counts by state of donation, including Albury NSW in Victoria. Subject to revision. "
        "Actual donors include retrieval procedures begun even if no organ was used. "
        "A recipient counts once in a month, even with multiple organs. Solid organs only. "
        "Paired organs count separately and a split liver counts once. YTD starts in January.")
STATES = "NSW VIC QLD SA WA TAS NT ACT AUSTRALIA".split()
STATE_NAMES = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD", "south australia": "SA",
    "western australia": "WA", "tasmania": "TAS", "northern territory": "NT",
    "australian capital territory": "ACT", "australia": "AUSTRALIA", "aus": "AUSTRALIA",
}
# Printed pages. Later tables repeat these names for circulatory death only.
ORGAN_PAGES = {
    "13": ("Kidney", "Liver"),
    "14": ("Heart", "Lung", "Pancreas"),
    "15": ("StomachIntestine",),
}
TABLES = {
    "actual_donors": "TotalActualDeceasedOrganDonors",
    "recipients": "TotalTransplantRecipientsfromDeceasedOrganDonors",
    "organs_transplanted": "TotalOrgansTransplanted",
}
HEADER = "JanFebMarAprMayJunJulAugSepOctNovDecTotal"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html_text.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(value):
    name = plain(value)
    return STATE_NAMES.get(name, name.upper())


def month_code(value):
    name = plain(value)
    if name == "year to date":
        return "ytd"
    return name.replace(" ", "-")


def request_key(url):
    """Allow a canonical slash and equivalent query encoding or ordering."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"),
            parts.path.removesuffix("/"), sorted(query))


def age_warning(days):
    return " This report is over 75 days old. Check for updates." if days > 75 else ""


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def html(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"anzorrg.org.au"}, timeout=15, max_bytes=750_000)
    if request_key(final) != request_key(url):
        raise ValueError("Unexpected redirect, cannot verify requested data")
    page = raw.decode("utf-8")
    require("</html>" in page, "Incomplete report page")
    return re.sub(r"<!--.*?-->", "", page, flags=re.S)


def latest(index, today):
    title = "ANZOD Monthly Report on Deceased Organ Donation Australia - "
    articles = re.findall(r"<article\b([^>]*)>(.*?)</article>", index, re.S)
    # A renamed or malformed newest card must never expose an older release as latest.
    require(articles and len(articles) == index.count("</article>") == index.count(title)
            == index.count(PREFIX.removeprefix("https://anzorrg.org.au")),
            "Unaccounted monthly report links or titles")
    months = []
    for attrs, article in articles:
        heading = attrs + article.split(title, 1)[0]
        require(not re.search(r"\shidden\b|aria-hidden\s*=\s*['\"]?true|display\s*:\s*none|line-through",
                              heading, re.I),
                "Hidden report listing")
        slug, = re.findall('href="' + re.escape(PREFIX) + '([a-z]+-[0-9]{4})"', article)
        month = datetime.strptime(slug, "%B-%Y").date()
        require(title + month.strftime("%B %Y") in article, "Unexpected report title")
        months.append(month)
    require(months == sorted(set(months), reverse=True), "Unverified report ordering")
    end = months[0].replace(day=calendar.monthrange(months[0].year, months[0].month)[1])
    require(end <= today, "Outdated or future report")
    return PREFIX + end.strftime("%B-%Y").lower(), end


def document(page, link, end, today):
    require(f'href="{link}" rel="canonical"' in page, "Wrong report page")
    posted, = re.findall(r"Posted</strong>(\d{1,2} [A-Za-z]+ \d{4})</li>", page)
    # ANZORRG uses full names in some months and "Sept" for September.
    posted = posted.replace(" Sept ", " Sep ")
    pattern = "%d %b %Y" if len(posted.split()[1]) == 3 else "%d %B %Y"
    published = datetime.strptime(posted, pattern).date()
    require(end <= published <= today, "Invalid posting date")
    url, = re.findall(r'href="([^"]+\.pdf)"', page)
    require(url == ASSETS + published.strftime("%Y%m%d") + "_ANZODMonthlyReport_" +
            end.strftime("%Y%B") + ".pdf", "Unverified report PDF")
    return url, published


def pages(pdf):
    """Read only simple pdfTeX text streams with a direct length, bounded before inflation."""
    require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "Incomplete PDF")
    for match in re.finditer(rb"/Length ([0-9]{1,6})\s+/Filter /FlateDecode\s*>>\s*stream\r?\n", pdf):
        start = match.end()
        size = int(match[1])
        if size > 20000:
            continue
        decoder = zlib.decompressobj()
        block = decoder.decompress(pdf[start:start + size], 100_000)
        if not block.startswith((b"BT\n", b"1 0 0 1 ")) or b"]TJ" not in block:
            continue
        require(decoder.eof and not decoder.unused_data, "Incomplete page stream")
        # Each line starts with a text offset. Font changes within the line
        # put the bold cumulative figure in a separate array.
        lines = []
        for line in re.split(r" Td |\nET", block.decode("latin1")):
            arrays = re.findall(r"\[([^\]]*)\]TJ", line)
            if arrays:
                # Small adjustments can split a single digit pair. A gap of
                # hundreds of font units separates the actual table cells.
                parts = re.split(r"-\d{3,}", "".join(arrays))
                lines.append(["".join(re.findall(r"\(([^()]*)\)", part)) for part in parts])
        if lines:
            yield lines


def check_totals(parts, expected, totals, message):
    # Counts are nonnegative, so even a partial sum cannot exceed the total.
    for column, total in zip(zip(*parts), totals):
        subtotal = sum(column)
        require(subtotal == total if len(parts) == expected else subtotal <= total, message)


def table(lines, n, key, skipped, header=None):
    if header is None:
        header = ["".join(line) for line in lines].index(HEADER)
        require(header in (2, 3), "Unexpected table position")
    require(lines[header] == list(calendar.month_abbr)[1:] + ["Total"], "Unexpected monthly columns")
    stop = header + 1 + len(STATES)
    body = lines[header + 1:stop]
    require(stop >= len(lines) or lines[stop][0] not in STATES, "Extra state row")
    # A missing line is recoverable only when every other label is in order.
    labelled = [line for line in body if line and line[0] in STATES]
    cells = {line[0]: line[1:] for line in labelled}
    require(len(cells) >= len(STATES) - 1 and len(cells) == len(labelled)
            and list(cells) == [s for s in STATES if s in cells], "Unverified state order")
    rows = {}
    for state in STATES:
        values = cells.get(state, [])
        if len(values) == n + 1 and all(re.fullmatch(r"[0-9]{1,6}", v) for v in values):
            counts = list(map(int, values))
            if sum(counts[:-1]) == counts[-1]:
                rows[state] = counts
                continue
        skipped.append(f"{key} {state}")
    require(rows, "No readable state rows")
    if "AUSTRALIA" in rows:
        parts = [rows[state] for state in STATES[:-1] if state in rows]
        check_totals(parts, len(STATES) - 1, rows["AUSTRALIA"], f"Inconsistent national totals for {key}")
    return rows


def organ_tables(lines, n, found, skipped):
    page = lines[-1][-1]
    if page not in ORGAN_PAGES:
        return
    headings = ["".join(line) for line in lines]
    if page == "13":
        require(headings[1] == "OrgansTransplantedbyOrganType", "Wrong organ section")
    columns = [i for i, heading in enumerate(headings) if heading == HEADER]
    require([headings[i - 1] for i in columns] == list(ORGAN_PAGES[page]),
            "Unverified organ headings")
    for i in columns:
        key = "stomach_intestine" if headings[i - 1] == "StomachIntestine" else headings[i - 1].lower()
        require(key not in found, "Repeated organ table")
        found[key] = table(lines, n, key, skipped, header=i)


def extract(pdf, end, published, by_organ=False):
    found, skipped = {}, []
    received = None
    for lines in pages(pdf):
        if "".join(lines[0]) == "MonthlyReportonDeceasedOrgan":
            require(received is None and len(lines) == 5 and "".join(lines[1]) == "DonationinAustralia"
                    and "".join(lines[2]) == end.strftime("%B%Y")
                    and lines[3][:4] == ["Produced", str(published.day), published.strftime("%B"), str(published.year)]
                    and lines[4][:-3] == ["Data", "Received", "by", "ANZOD", "up", "to"], "Mismatched PDF cover")
            received = datetime.strptime(" ".join(lines[4][-3:]), "%d %B %Y").date()
            require(end <= received <= published, "Inconsistent data receipt date")
        if "".join(lines[0]) != "AustraliaandNewZealandOrganDonationRegistry" or len(lines) < 2:
            continue
        if by_organ:
            organ_tables(lines, end.month, found, skipped)
        for key, title in TABLES.items():
            if "".join(lines[1]) == title:
                require(key not in found, "Repeated totals table")
                found[key] = table(lines, end.month, key, skipped)
    require(received and TABLES.keys() <= found.keys(), "Missing report cover or totals table")
    if by_organ:
        organs = [rows for key, rows in found.items() if key not in TABLES]
        require(len(organs) == sum(map(len, ORGAN_PAGES.values())), "Missing organ table")
        for state, totals in found["organs_transplanted"].items():
            parts = [rows[state] for rows in organs if state in rows]
            check_totals(parts, len(organs), totals, f"Inconsistent organ totals for {state}")
    return received, found, skipped


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=state_code, choices=STATES, metavar="STATE", help="state name, code or Australia")
    parser.add_argument("--month", type=month_code, help="YYYY-MM, latest or ytd. Omit for all published months and YTD.")
    parser.add_argument("--by-organ", action="store_true", help="include transplanted counts by organ type")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"latest|ytd|20\d\d-(?:0[1-9]|1[0-2])", args.month):
            raise Invalid("Supply YYYY-MM, latest or ytd")
        today = today or datetime.now(ZoneInfo("Australia/Adelaide")).date()
        url, end = latest(html(INDEX), today)
        months = [f"{end.year}-{m:02d}" for m in range(1, end.month + 1)]
        selected = months[-1] if args.month == "latest" else args.month
        if selected and selected not in months + ["ytd"]:
            raise Invalid(f"Available months {months[0]} through {months[-1]}")
        detail = url
        url, published = document(html(detail), detail, end, today)
        pdf, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"assets.anzorrg.org.au"},
                                           timeout=25, max_bytes=8_000_000)
        require(request_key(final) == request_key(url), "Unexpected report redirect")
        received, tables, skipped = extract(pdf, end, published, args.by_organ)
        records = []
        periods = months + ["ytd"]
        for state in STATES:
            if args.state and args.state != state:
                continue
            for i, period in enumerate(periods):
                if selected and selected != period:
                    continue
                values = {k: tables[k][state][i] if state in tables[k] else None for k in TABLES}
                if args.by_organ:
                    values["organs_by_type"] = {k: rows[state][i] if state in rows else None
                                                for k, rows in tables.items() if k not in TABLES}
                records.append(dict(state_of_donation=state, period=period, **values))
        require(any(row[k] is not None for row in records for k in TABLES), "Selected counts unavailable")
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=end.isoformat())
        meta.update(index_url=INDEX, report_url=detail, produced=published.isoformat(),
                    data_received_through=received.isoformat(), note=NOTE + age_warning((today - end).days),
                    total=len(STATES) * len(periods), returned=len(records), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_state_series=skipped)
        return result_envelope(records, meta)
    except (Invalid, ZoneInfoNotFoundError, ValueError, zlib.error, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify ANZOD report: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Australia/Adelaide time zone data required"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        return error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print("Through", m["latest_data"], "| produced", m["produced"], "| data received through",
              m["data_received_through"], "|", m["returned"], "of", m["total"], "state-period rows")
        print(CREDIT)
        print(m["note"])
        if m["partial"]:
            print("Partial. Unknown state series", m["skipped_count"], *m["skipped_state_series"])
        print("State of donation | Period | Actual donors | Recipients | Organs transplanted")
        for r in data["results"]:
            print(r["state_of_donation"], r["period"], *(r[k] if r[k] is not None else "unknown" for k in TABLES),
                  sep=" | ")
            if "organs_by_type" in r:
                print("  ", " | ".join(f"{key.replace('_', ' ')} {value if value is not None else 'unknown'}"
                                       for key, value in r["organs_by_type"].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
