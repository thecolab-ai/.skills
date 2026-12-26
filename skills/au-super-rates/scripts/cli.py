#!/usr/bin/env python3
"""Read ATO super guarantee rates or general contributions caps for an income year."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/"
PAGING = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))|[?&]page=""", re.I)
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"guarantee": "super-guarantee", "caps": "contributions-caps"}
DOLLARS = r"\$[1-9]\d{0,2}(?:,\d{3})*"


class InputError(ValueError):
    pass


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    body, media, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ato.gov.au"}, timeout=12, max_bytes=2_000_000, expect_json=False)
    if final != url or media.partition(";")[0].strip().lower() != "text/html":
        raise ValueError("Unexpected redirect or content type")
    return body.decode("utf-8")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def select(tables, caption, header, period, patterns, skipped, *, optional=False, caps=False, supplement=False):
    table, = [t for t in tables if f"<caption>{caption}</caption>" in html.unescape(t).replace("\xa0", " ")]
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr"):
        raise ValueError(f"Incomplete table: {caption}")
    if [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != header:
        raise ValueError(f"Changed headers: {caption}")
    matches = []
    bad = []
    for index, row in enumerate(rows[1:], 1):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        label = cells[0] if cells else ""
        if caps and re.fullmatch(r"20\d\d–\d\d", label) and label[:4] < "2017":
            continue  # Older caps may have multiple age-specific rows and different notes.
        if (len(cells) != len(header) or row.count("<t") != len(header) or
                not all(re.fullmatch(pattern, val) for pattern, val in zip(patterns, cells))):
            bad.append(f"{caption}, row {index} ({label or 'unnamed'})")
            if plain(label) == plain(period) and not supplement:
                raise ValueError("Invalid row in " + bad[-1])
            continue
        if plain(label) == plain(period):
            matches.append(cells[1:])
    skipped.extend(bad)
    if not matches:
        if supplement:
            if not bad:
                skipped.append(f"{caption} ({period} missing)")
            return None
        if optional:
            return None
        if bad:
            raise ValueError("Cannot verify requested year in " + ", ".join(bad))
        raise InputError(f"No exact row for {period} in {caption}")
    result, = matches
    return result


YEAR = r"20\d{2}[-‐-―−]\d{2}"
PERCENT = r"[0-9]{1,2}(?:\.[0-9]+)?"


def guarantee(tables, year, page, skipped):
    start = int(year[:4])
    annual = start >= 2026
    if ("From 1 July 2026 the minimum super guarantee is calculated as a percentage of each eligible "
            "employee's qualifying earnings" not in page.replace("’", "'")
            or "For quarters ending on or before 30 June 2026" not in page or "ordinary time earnings" not in page):
        raise ValueError("Changed earnings basis")
    period = f"1 July {start} – 30 June {start + 1}"
    if 2002 <= start <= 2012:
        period = "1 July 2002 – 30 June 2013"
    elif annual and f"1 July {start} onwards" in page:
        period = f"1 July {start} onwards"
    general, island = select(tables, "Table 21: Super guarantee percentage",
                             ["Period", "General super guarantee (%)",
                              "Super guarantee (%) for Norfolk Island (transitional rate) (from 1 July 2016)"],
                             period, [r"1 July 20\d\d (?:[-‐-―−] 30 June 20\d\d|onwards)", PERCENT, PERCENT], skipped)
    result = dict(income_year=year, percentage_period=period, general_percent=general, norfolk_island_percent=island,
                  earnings_basis="qualifying earnings" if annual else "ordinary time earnings",
                  maximum_contribution_base_aud=None, base_period=None)
    if start < 2016:
        result["norfolk_island_note"] = "The ATO labels this transitional column from 1 July 2016."
    if annual:
        amounts = select(tables, "Table 23: Maximum contribution base from 1 July 2026",
                         ["Income year", "Maximum contribution base (annual)"], year, [YEAR, DOLLARS], skipped,
                         optional=start > 2026)
    else:
        amounts = select(tables, "Table 24: Maximum contribution base up to 30 June 2026",
                         ["Income year", "Maximum contribution base (maximum income per quarter for super guarantee purposes)",
                          "Maximum super guarantee payment amount per quarter"], year,
                         [YEAR, DOLLARS, DOLLARS + r"\.\d{2}"], skipped, optional=start < 2021)
    if amounts is None:
        result["base_note"] = "Percentage only. No maximum contribution base listed for this year on this page."
    else:
        result.update(maximum_contribution_base_aud=amounts[0], base_period="year" if annual else "quarter")
        if not annual:
            result["maximum_sg_payment_aud_per_quarter"] = amounts[1]
    return result


def caps(tables, year, page, skipped):
    _, _, concessional = select(tables, "Table 1.1: Concessional contributions caps",
                                ["Income year", "Date", "Your age at this date", "Your concessional contribution cap"],
                                year, [YEAR, "n/a", "All ages", DOLLARS], skipped, caps=True)
    other, = select(tables, "Table 4: Non-concessional contributions cap", ["Income year", "Amount of cap"],
                    year, [YEAR, DOLLARS + r",? see Note 1"], skipped, caps=True)
    caption = "Table 6: CGT cap amount"
    try:
        cgt = select(tables, caption, ["Income year", "Amount of cap"],
                     year, [YEAR, DOLLARS], skipped, caps=True, supplement=True)
    except ValueError:
        # Table 6 is independent of the two verified annual caps.
        skipped.append(f"{caption} ({year} missing, ambiguous or changed)")
        cgt = None
    if cgt and "Under the CGT cap, you can during your lifetime, exclude non-concessional super contributions" not in page:
        raise ValueError("Cannot verify CGT lifetime scope")
    note = ("From 1 July 2017, your non-concessional cap is nil for a financial year if, at the end of the "
            "previous financial year, you have a total superannuation balance greater than or equal to "
            "the general transfer balance cap.")
    if note not in page:
        raise ValueError("Cannot verify nil cap condition")
    return dict(income_year=year, general_concessional_cap_aud=concessional,
                general_non_concessional_cap_aud=other.split()[0].rstrip(","), balance_condition=note,
                lifetime_cgt_cap_aud=cgt[0] if cgt else None,
                scope=("CGT cap is a separate lifetime limit. " if cgt else "General annual caps only. ")
                      + "Personal limits can differ with carry-forward or bring-forward rules.")


def parse_page(page, command, year, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (clean(heading) != PAGES[command].replace("-", " ").capitalize()
            or not page.rstrip().endswith("</html>") or updated > today or not tables
            or len(tables) != page.count("<table") or PAGING.search(page)):
        raise ValueError("Future page date or incomplete tables")
    reader = guarantee if command == "guarantee" else caps
    skipped = []
    row = reader(tables, year, clean(page), skipped)
    return [row], dict(latest_data=updated.isoformat(), total=1, complete=not skipped and "base_note" not in row,
                       skipped=skipped, skipped_count=len(skipped))


def lookup(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("command", type=plain, choices=PAGES)
    parser.add_argument("year", help="YYYY-YY income year")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = BASE + PAGES["guarantee"]
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.command]
        match = re.fullmatch(r"(20\d\d)\s*[-‐-―−/]\s*(\d{2}|\d{4})", args.year.strip().strip("‘’“”'\""))
        if not match or match[2] not in (str(int(match[1]) + 1), f"{(int(match[1]) + 1) % 100:02d}"):
            raise InputError("Supply the income year as YYYY-YY or YYYY-YYYY")
        year = match[1] + "–" + match[2][-2:]
        first = 2002 if args.command == "guarantee" else 2017
        if int(year[:4]) < first:
            raise InputError(f"{args.command} requires an income year starting in {first} or later")
        page = fetch(url)
        rows, notes = parse_page(page, args.command, year, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO super table: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO super | {total} result | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        for key, value in data["results"][0].items():
            if value is not None:
                print(key.replace("_", " ").replace("aud", "AUD"), value)
        if info["skipped"]:
            print("Skipped", info["skipped_count"], *info["skipped"], sep="\n")
        print(info["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
