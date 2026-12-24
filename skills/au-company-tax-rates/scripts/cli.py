#!/usr/bin/env python3
"""Read ATO general and not-for-profit company schedules for an income year."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.ato.gov.au/tax-rates-and-codes/company-tax-rates"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
TITLES = ["Companies", "Not-for-profit companies", "Not-for-profit companies that are base rate entities"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(" ".join(cell.itertext()).split())


def header(page, expected, today):
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    (label, stamp), = re.findall(r'data-testid="date"><strong>(Published|Last updated) </strong>([^<]+)</p>', page)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if (day > today or title != expected or not page.rstrip().endswith("</html>")
            or re.search(r"""rel=["']next""", page, re.I)):
        raise ValueError("Incomplete or unexpected ATO page")
    return label, day.isoformat()


def schedule_url(index, year, today):
    header(index, "Company tax rates", today)
    links = re.findall(r'<a href="(/tax-rates-and-codes/company-tax-rates/tax-rates-(20\d\d)-?(\d\d))"', index)
    years = {}
    for path, start, end in links:
        key = start + "–" + end
        if key in years or end != str(int(start) + 1)[-2:]:
            raise ValueError("Invalid or repeated income year")
        years[key] = "https://www.ato.gov.au" + path
    if not years or "2021–22" not in years:
        raise ValueError("Missing annual schedule links")
    if year not in years:
        raise InputError(f"No separate ATO company schedule for {year}. Latest listed year {max(years)}.")
    return years[year]


def check_bands(title, year, labels, note):
    low, middle, high = labels
    first = re.fullmatch(r"Taxable income: \$0–\$(\d+)", low)
    second = re.fullmatch(r"Taxable income: \$(\d+)–\$(\d+)", middle)
    third = re.fullmatch(r"Taxable income: \$(\d+) and above", high)
    if (not first or not second or not third or int(first[1]) + 1 != int(second[1])
            or int(second[2]) < int(second[1]) or int(second[2]) + 1 != int(third[1])):
        raise ValueError("Changed taxable income bands")
    expected = title
    if title == TITLES[2]:
        expected = f"For the {year} income year, {title.lower()}"
    expected += (f" with a taxable income of between ${second[1]} and ${second[2]} are taxed on"
                 f" their taxable income above ${first[1]}.")
    if title == TITLES[1]:
        expected += (f" Not-for-profit companies with a taxable income above ${second[2]}"
                     " are taxed on all their taxable income.")
    if note != expected:
        raise ValueError("Income note missing or inconsistent with the bands")


def parse_page(page, year, today):
    label, stamp = header(page, "Tax rates " + year, today)
    output = []
    for title in TITLES:
        pattern = (r"<table>\s*<caption>" + re.escape(year + " tax rates – " + title)
                   + r" \(see note (\d+)\)</caption>.*?</table>")
        text = page.replace("&ndash;", "–").replace("&nbsp;", " ")
        match, = re.finditer(pattern, text, re.S)
        table = ET.fromstring(match[0])
        if [el.tag for el in table] != ["caption", "tbody"] or not len(table[1]):
            raise ValueError("Missing rate table")
        heading, *body = table[1]
        if [clean(c) for c in heading] != ["Income category", "Rate (%)"]:
            raise ValueError("Unexpected columns or units")
        bands = []
        for row in body:
            if row.tag != "tr" or [cell.tag for cell in row] != ["td", "td"]:
                raise ValueError("Missing category or rate")
            category, rate = map(clean, row)
            if not re.fullmatch(r"\d{1,2}(?:\.\d+)?|Nil", rate):
                raise ValueError("Invalid rate")
            bands.append(dict(income_category=category, rate_percent=rate))
        number = "Note " + match[1] + ":"
        tail = text[match.end():].lstrip().replace("<strong>" + number + "</strong>", number, 1)
        note = re.match(r"<p>" + number + r"\s*([^<]+)</p>", tail)
        if not note:
            raise ValueError("Missing matching rate note")
        wording = " ".join(html.unescape(note[1]).split())
        labels = [r["income_category"] for r in bands]
        if title == TITLES[0]:
            if (labels != ["Base rate entities", "Otherwise"] or wording !=
                    "This includes corporate limited partnerships, strata title bodies corporate, trustees of "
                    "corporate unit trusts and public trading trusts."):
                raise ValueError("Changed company scope")
        else:
            check_bands(title, year, labels, wording)
        output.append(dict(schedule=title, income_year=year, bands=bands, note=wording))
    return output, dict(latest_data=stamp, date_label=label, income_year=year, total=len(output),
                        returned=len(output), complete_page=True, index_url=URL,
                        scope="General and not-for-profit schedules only. AUD taxable income. Rates in percent.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="YYYY-YY, from 2021-22")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        year = parser.parse_args(argv).year.replace("-", "–")
        if (not re.fullmatch(r"20\d\d–\d\d", year) or year < "2021–22"
                or str(int(year[:4]) + 1)[-2:] != year[-2:]):
            raise InputError("Supply a consecutive income year YYYY-YY from 2021-22")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        opts = dict(allowed_hosts={"www.ato.gov.au"}, timeout=12, max_bytes=2_000_000)
        url = schedule_url(nzfetch.fetch_text(url, **opts), year, today)
        rows, notes = parse_page(nzfetch.fetch_text(url, **opts), year, today)
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO company tax rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO {income_year} | {scope} | {returned} schedules".format(**info))
        for row in data["results"]:
            print(row["schedule"])
            for band in row["bands"]:
                print(" ", band["income_category"], "|", band["rate_percent"])
            print(row["note"])
        print("{source_url} | {date_label} {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
