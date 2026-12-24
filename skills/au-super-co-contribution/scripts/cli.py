#!/usr/bin/env python3
"""Read Australia's government super co-contribution table for one financial year."""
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
URL = f"https://{HOST}/tax-rates-and-codes/key-superannuation-rates-and-thresholds/government-contributions"
OWNER = "Australian Taxation Office"
LICENCE = "© Australian Taxation Office for the Commonwealth of Australia. No implied endorsement."
CAPTION = "Table 25: Co-contribution income thresholds"
COLUMNS = ["Year", "Maximum entitlement", "Lower income threshold", "Higher income threshold"]
NOTE = "Published maximum only. Other eligibility criteria apply. Individual entitlement is unknown."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def dollars(text):
    if not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*", text):
        raise ValueError("missing or malformed AUD amount")
    return int(text[1:].replace(",", ""))


def period(start):
    return f"{start}-{(start+1) % 100:02d}"


def parse(page, today):
    if "</html>" not in page or re.search(r"""rel=["']next""", page, re.I):
        raise ValueError("incomplete or paginated page")
    stamp, = re.findall(r"<strong>Last updated </strong>(\d{1,2} \w+ 20\d\d)", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    if clean(caption) != CAPTION or re.search(r"rowspan|colspan|line-through|<(?:s|strike|del)\b", table, re.I):
        raise ValueError("unexpected or ambiguous table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or table.count("<tr") != len(rows) or table.count("</tr>") != len(rows):
        raise ValueError("incomplete rows")
    if [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != COLUMNS:
        raise ValueError("changed income threshold columns")
    results = {}
    for year, row in enumerate(reversed(rows[1:]), 2003):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 4 or row.count("<td") != 4 or row.count("</td>") != 4 or "<th" in row:
            raise ValueError("missing or changed threshold cell")
        if cells[0].replace("–", "-") != period(year):
            raise ValueError("unexpected, repeated or missing financial year")
        maximum, low, high = map(dollars, cells[1:])
        if not maximum < low < high:
            raise ValueError("inconsistent maximum and income thresholds")
        results[period(year)] = dict(financial_year=period(year), maximum_entitlement_aud=maximum,
                                     lower_income_threshold_aud=low, higher_income_threshold_aud=high)
    newest = int(max(results)[:4])
    if updated > today or updated.year < newest or newest < today.year - (today.month < 7):
        raise ValueError("stale schedule or inconsistent update date")
    return results, updated.isoformat()


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="financial year YYYY-YY, e.g. 2026-27")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        year = parser.parse_args(argv).year.replace("–", "-")
        if not re.fullmatch(r"20\d\d-\d\d", year) or year != period(int(year[:4])):
            raise Invalid("Supply the financial year as YYYY-YY, e.g. 2026-27")
        zone = ZoneInfo("Australia/Sydney")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
        rates, stamp = parse(page, datetime.now(zone).date())
        if year not in rates:
            raise Invalid(f"Year unavailable. Table covers {min(rates)} through {max(rates)}")
        info = meta()
        info.update(latest_data=stamp, table=CAPTION, currency="AUD", note=NOTE, source_years=len(rates),
                    first_year=min(rates), last_year=max(rates), total=1, returned=1, paging_complete=True)
        return result_envelope([rates[year]], info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data. Install tzdata.", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}. Try an Australian connection.", meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ATO co-contribution rates: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("{table} | one match in {source_years} years ({first_year} to {last_year}, complete)".format(**info))
        print("{financial_year} | maximum AUD {maximum_entitlement_aud:,} | lower income threshold AUD "
              "{lower_income_threshold_aud:,} | higher income threshold AUD {higher_income_threshold_aud:,}".format(**data["results"][0]))
        print(NOTE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
