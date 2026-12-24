#!/usr/bin/env python3
"""Read Australian Taxation Office tables 3a and 3b for a June year end."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.ato.gov.au"
BASE = (f"https://{HOST}/about-ato/research-and-statistics/in-detail/super-statistics/"
        "super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/")
URL = BASE + "ato-held-super-usm-and-sha"
OVERVIEW = BASE + "total-lost-fund-held-and-ato-held-super"
OWNER = "Australian Taxation Office"
LICENCE = "© Australian Taxation Office for the Commonwealth of Australia. No implied endorsement."
NOTE = ("ATO-held accounts, including matched and unmatched. Counts rounded to thousands, "
        "values to AUD millions. Totals are as printed and may differ from sums.")
AGE = "USM: member eligible age – 65 years and over"
CATEGORIES = ("USM: general, small and insoluble", AGE, "USM: deceased", "USM: inactive low balance accounts",
              "USM: former temporary resident", "USM: trustee voluntary payments", "USM: eligible rollover funds",
              "SHA: active", "SHA: inactive – consolidated revenue", "Total")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


def read(table, amounts):
    if re.search(r"rowspan|colspan|line-through|<(?:s|strike|del)\b", table, re.I):
        raise ValueError("ambiguous table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) != len(CATEGORIES) + 1 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("changed or incomplete categories")
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    unit = "($m)" if amounts else "(000)"
    if not headers or headers[0] != "Category" or len(headers) < 2 or "<td" in rows[0]:
        raise ValueError("missing years")
    years = []
    for value in headers[1:]:
        if not re.fullmatch(r"20\d\d " + re.escape(unit), value):
            raise ValueError("changed year or unit")
        years.append(int(value[:4]))
    if years != list(range(years[0], years[-1] + 1)):
        raise ValueError("discontinuous years")
    result = {}
    for row in rows[1:]:
        label, = re.findall(r"<th\b[^>]*>(.*?)</th>", row, re.S)
        label = clean(label)
        key = AGE if amounts and label == "USM: member eligible age - age 65 and over" else label
        if key not in CATEGORIES or key in result:
            raise ValueError("unknown or repeated category")
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(years) or row.count("<td") != len(years) or row.count("</td>") != len(years):
            raise ValueError("incomplete super row")
        pattern = (r"\$" if amounts else "") + r"(?:0|[1-9]\d{0,2}(?:,\d{3})*)"
        if not all(re.fullmatch(pattern, x) for x in cells):
            raise ValueError("missing or changed super figure")
        result[key] = (label, {y: int(v.lstrip("$").replace(",", "")) for y, v in zip(years, cells)})
    return years, result


def parse(page, today):
    if "</html>" not in page or re.search(r"""rel=["']next""", page, re.I):
        raise ValueError("incomplete or paginated page")
    stamp, = re.findall(r"<strong>Last updated </strong>(\d{1,2} \w+ 20\d\d)", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    selected = {}
    for table in re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S):
        captions = re.findall(r"<caption>(.*?)</caption>", table, re.S)
        if len(captions) != 1:
            continue
        name = clean(captions[0])
        if name in selected:
            raise ValueError("duplicate table")
        selected[name] = table
    years, counts = read(selected["Table 3a: Total USM: account numbers"], False)
    other, values = read(selected["Table 3b: Total USM: account values"], True)
    if years != other or years[-1] != updated.year or updated.month < 7 or updated > today:
        raise ValueError("inconsistent page date or financial years")
    if len(years) != 4:
        raise ValueError("stale or incomplete annual series")
    return updated.isoformat(), years, counts, values


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="four-digit financial year ending 30 June")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        year = parser.parse_args(argv).year
        if not re.fullmatch(r"20\d\d", year):
            raise Invalid("Use the four-digit financial year end, e.g. 2026")
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
        today = datetime.now(zone).date()
        stamp, years, counts, values = parse(page, today)
        y = int(year)
        if y not in years:
            raise Invalid(f"Available June years are {years[0]} to {years[-1]}")
        rows = [dict(category=counts[k][0], value_category=values[k][0], accounts_thousands=counts[k][1][y],
                     value_aud_millions=values[k][1][y]) for k in CATEGORIES]
        info = meta()
        info.update(latest_data=stamp, financial_year_end=f"{year}-06-30", tables=["3a", "3b"], note=NOTE,
                    total=len(rows), returned=len(rows), paging_complete=True)
        if y == 2024:
            info["warning"] = ("The 2024 account total in table 3a differed from overview table 1a at verification. "
                               "Use the table reference and report the discrepancy. " + OVERVIEW)
        if (today - datetime.strptime(stamp, "%Y-%m-%d").date()).days > 455:
            info["warning"] = "Stale annual series. " + info.get("warning", "")
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data. Install tzdata.", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}. Try an Australian connection.", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify ATO tables: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("Tables 3a and 3b | {financial_year_end} | {total} rows including total (complete)".format(**info))
        print(NOTE)
        if info.get("warning"):
            print(info["warning"])
        for row in data["results"]:
            print("{category} | {accounts_thousands:,} thousand accounts | AUD {value_aud_millions:,} million".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
