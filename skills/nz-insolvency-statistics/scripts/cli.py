#!/usr/bin/env python3
"""Read one July to June year from NZ insolvency procedure statistics."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Insolvency and Trustee Service"
URL = "https://www.insolvency.govt.nz/about/statistics/insolvency-procedure-statistics"
SOURCES = {
    "bankruptcy": ("monthly-bankruptcy-figures", "Monthly bankruptcy figures"),
    "nap": ("no-asset-procedure-statistics", "No Asset Procedure statistics"),
    "dro": ("debt-repayment-order-statistics", "Debt Repayment Order statistics"),
}
MONTHS = "July August September October November December January February March April May June".split()
BANKRUPTCY = ["Debtor applications", "Sub-total", "Deceased estate", "Partnership", "Total"]
NOTICE = "Crown copyright. Counts as published. Blanks are unknown. Page update date may lag."
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)
PAGE_LINK = re.compile(r"""<(?:a|link)\b[^>]*\shref\s*=\s*["']?[^\s"'<>]*(?:\?|&(?:amp;)?)page=\d+""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def start_year(value):
    match = re.fullmatch(r"([0-9]{4})(?:\s*[-/\u2010-\u2015\u2212]\s*([0-9]{2}|[0-9]{4}))?", value.strip())
    if not match:
        raise InputError("Use a July start year or a range such as 2025/26")
    year, end = match.groups()
    if end and end not in (str(int(year) + 1), f"{(int(year)+1) % 100:02d}"):
        raise InputError("The closing year must follow the July start year")
    return int(year)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


def number(value):
    if not value:
        return None
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("Unexpected count in insolvency table")
    return int(value)


def cells(table):
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        values = [clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(values) != len(re.findall(r"<t[dh]\b", row)):
            # Keep the row label for diagnostics, never shift counts left.
            values = values[:1]
        rows.append(values)
    if not rows or len(rows) != len(re.findall(r"<tr\b", table)):
        raise ValueError("Incomplete table rows")
    return rows


def bankruptcy(rows, year, court, skipped):
    header = rows[0]
    if len(header) != 14 or header[1] not in (f"Jul {year}", f"Jul {year % 100:02d}"):
        return None
    expected = ["High Court", *[m[:3] for m in MONTHS], "Total"]
    expected[1] = header[1]
    expected[7] = f"Jan {year+1}" if len(header[1]) == 8 else f"Jan {(year+1) % 100:02d}"
    if header[3] == "Sept":
        expected[3] = "Sept"
    if header != expected:
        raise ValueError("Changed bankruptcy month headers")
    national = [row for row in rows[1:] if row and row[0] in BANKRUPTCY]
    if [row[0] for row in national] != BANKRUPTCY:
        raise ValueError("Missing, repeated or reordered bankruptcy rows")
    if court:
        # Only the rows between Debtor applications and Sub-total are
        # High Court labels. They are not totals by place of residence.
        locations = rows[rows.index(national[0]) + 1:rows.index(national[1])]
        selected = [r for r in locations if r and plain(r[0]) == court]
        if len(selected) != 1 or len(selected[0]) != 14:
            raise ValueError("Cannot verify a unique High Court row for that year")
        row = selected[0]
        figures = list(map(number, row[1:]))
        if not any(v is not None for v in figures[:-1]):
            # A court can have an entirely blank row in a populated table.
            if len(national[-1]) != 14 or not any(v.isdigit() for v in national[-1][1:-1]):
                raise ValueError("No verifiable figures for the selected year")
        return {row[0]: figures}
    series = {}
    for row in national:
        try:
            if len(row) != 14:
                raise ValueError("Incomplete bankruptcy row")
            series[row[0]] = list(map(number, row[1:]))
        except ValueError:
            skipped.append(row[0])
            series[row[0]] = [None] * 13
    return series


def applications(rows, year, table, skipped):
    label = f"{year} to {year+1}"
    if label not in rows[0]:
        return None
    # The oldest NAP block has a spare blank column on the right.
    if len(rows) >= 2 and all(r and not r[-1] for r in rows[:2]):
        width = len(rows[1])
        rows = [rows[0][:-1], rows[1][:-1],
                *(r[:-1] if len(r) == width and not r[-1] else r[:1] for r in rows[2:])]
    years = rows[0][1:]
    labels = ["Accepted", "Rejected"]
    if (len(rows) != 15 or len(years) != len(set(years)) or rows[0][0]
            or len(re.findall(r'<th\b[^>]*colspan="2"', table)) != len(years)
            or rows[1] != ["", *(labels * len(years))]
            or [row[0] if row else None for row in rows[2:]] != [*MONTHS, "Total"]):
        raise ValueError("Changed application year, outcome or month headers")
    col = 1 + years.index(label) * 2
    series = {key: [] for key in labels}
    for row in rows[2:]:
        try:
            if len(row) != len(rows[1]):
                raise ValueError("Incomplete application row")
            pair = [number(row[col]), number(row[col+1])]
        except ValueError:
            skipped.append(row[0])
            pair = [None, None]
        for key, value in zip(labels, pair):
            series[key].append(value)
    return series


def parse(body, kind, year, today, info, court=None):
    visible = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", body, flags=re.S | re.I)
    if re.search(r"\b(?:under maintenance|service unavailable|temporarily (?:offline|unavailable)|unable to load)\b",
                 clean(visible), re.I):
        raise ValueError("Insolvency statistics unavailable")
    if NEXT_LINK.search(body) or PAGE_LINK.search(body):
        raise ValueError("Unexpected pagination")
    title = SOURCES[kind][1]
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", body, re.S)
    dates = re.findall(r"<small>Last updated ([^<]+)</small>", body)
    if ("</html>" not in body or len(dates) != 1
            or len(headings) != 1 or clean(headings[0]) != title):
        raise ValueError("Missing or incomplete insolvency statistics page")
    updated = datetime.strptime(dates[0], "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future page update")
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    if not tables or len(tables) != len(re.findall(r"<table\b", body)):
        raise ValueError("Missing or incomplete statistics tables")
    matches, skipped = [], []
    for table in tables:
        rows = cells(table)
        series = (bankruptcy(rows, year, court, skipped) if kind == "bankruptcy"
                  else applications(rows, year, table, skipped))
        if series:
            matches.append(series)
    if len(matches) != 1:
        raise ValueError("Cannot verify a unique table for that year")
    series = matches[0]
    results = []
    latest = None
    reported = 0
    for i in range(12):
        if kind != "bankruptcy" and MONTHS[i] in skipped:
            continue
        month = f"{year + (i >= 6)}-{(i+6) % 12 + 1:02d}"
        counts = {key: values[i] for key, values in series.items()}
        if any(value is not None for value in counts.values()):
            if month > updated.isoformat()[:7]:
                raise ValueError("Counts after the page update month")
            latest = month
            reported += 1
        results.append(dict(month=month, counts=counts))
    if court:
        info["court"] = next(iter(series))
    if latest is not None:
        info["latest_data"] = latest
    elif not court:
        raise ValueError("No verifiable figures for the selected year")
    totals = {key: values[-1] for key, values in series.items()}
    # A parser omission cannot establish a discrepancy in the printed table.
    incomplete = kind != "bankruptcy" and any(month in skipped for month in MONTHS)
    differences = [key for key, values in series.items() if not incomplete and totals[key] is not None
                   and sum(v for v in values[:-1] if v is not None) != totals[key]]
    info.update(table=title, year_start=year, page_updated=updated.isoformat(),
                page_age_days=(today - updated).days, notice=NOTICE, published_totals=totals,
                totals_differ_from_visible_months=differences, totals_comparison_incomplete=incomplete,
                months_with_data=reported,
                returned=len(results), total=12, paging_complete=True,
                skipped_count=len(skipped), skipped=skipped,
                partial=any(None in values for values in series.values()))
    return result_envelope(results, info)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.insolvency.govt.nz"},
                                         timeout=15, max_bytes=800_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def run(argv):
    info = provenance(URL, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("procedure", type=plain, choices=SOURCES, metavar="PROCEDURE", help="bankruptcy, nap or dro")
    parser.add_argument("year", help="July start year from 2013, or range such as 2025/26")
    parser.add_argument("--court", help="Exact High Court row in the bankruptcy table")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        today = nztime.now().date()
        court = plain(args.court)
        if args.court is not None and (not court or args.procedure != "bankruptcy"):
            raise InputError("Use --court with a High Court name and bankruptcy")
        year = start_year(args.year)
        if not 2013 <= year <= today.year - (today.month < 7):
            raise InputError("Supply the July start year from 2013 through the current NZ financial year")
        url = URL + "/" + SOURCES[args.procedure][0]
        info["source_url"] = url
        body = fetch_text(url)
        return parse(body, args.procedure, year, today, provenance(url, OWNER), court)
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def display(counts):
    return " | ".join(f"{key} {value if value is not None else 'unknown'}" for key, value in counts.items())


def main(argv):
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, meta["table"], meta["source_url"], sep=" | ")
        print(f"Updated {meta['page_updated']} | retrieved {meta['retrieved_at']} | {meta['months_with_data']}/12 months with figures")
        print(NOTICE)
        if meta.get("court"):
            print("High Court table row:", meta["court"])
        if meta["skipped_count"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in out["results"]:
            print(row["month"], display(row["counts"]), sep=" | ")
        print("Published totals |", display(meta["published_totals"]))
        if meta["totals_comparison_incomplete"]:
            print("Cannot compare totals with all months because a month was skipped.")
        for key in meta["totals_differ_from_visible_months"]:
            print("Published total differs from visible months for", key)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
