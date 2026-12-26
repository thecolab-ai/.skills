#!/usr/bin/env python3
"""Read published ATO interest charges for a calendar date or Australian income year."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/tax-rates-and-codes/"
PAGING = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))|[?&]page=""", re.I)
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {"gic": "general", "sic": "shortfall"}
QUARTERS = {"January – March": 1, "April – June": 4, "July – September": 7, "October – December": 10}


class InputError(ValueError):
    pass


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def normalise_date(value):
    return re.sub(r"[‐-―−]", "-", value.strip().strip("‘’“”'\""))


def fetch(url):
    body, media, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ato.gov.au"}, timeout=12, max_bytes=2_000_000, expect_json=False)
    if final != url or media.partition(";")[0].strip().lower() != "text/html":
        raise ValueError("Unexpected redirect or content type")
    return body.decode("utf-8")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(" ".join(cell.itertext()).split())


def income_year(start):
    return "1999–2000" if start == 1999 else f"{start}–{str(start + 1)[-2:]}"


def quarter(row, caption, charge):
    label = clean(row[0])
    span, year = plain(label).rsplit(" ", 1)
    month, = [month for key, month in QUARTERS.items() if plain(key) == span]
    if not re.fullmatch(r"\d{4}", year):
        raise ValueError("Invalid calendar quarter")
    start = date(int(year), month, 1)
    end = (start + timedelta(days=95)).replace(day=1) - timedelta(days=1)
    income = income_year(start.year if month >= 7 else start.year - 1)
    if plain(caption) != plain(f"{charge} rates for {income} income year"):
        raise ValueError("Unexpected income year")
    return dict(charge=charge, income_year=income, quarter=label, start=start.isoformat(), end=end.isoformat())


def percentages(row):
    if row.tag != "tr" or [cell.tag for cell in row] != ["td"] * 3:
        raise ValueError("Changed quarterly row")
    _, annual, daily = map(clean, row)
    if (not re.fullmatch(r"\d{1,2}\.\d{1,2} ?%", annual)
            or not re.fullmatch(r"0\.\d{2,8} ?%", daily)):
        raise ValueError("Unexpected percentage")
    return dict(annual_percent=annual[:-1].strip(), daily_percent=daily[:-1].strip())


def parse_page(page, kind, requested, today):
    charge = kind.upper()
    stamp, = re.findall(r'data-testid="date"[^>]*><strong>Last updated </strong>([^<]+)</p>', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    fragments = re.findall(r"<table\b.*?</table>", page, re.S)
    if (title != f"{PAGES[kind].capitalize()} interest charge ({charge}) rates" or updated > today
            or not page.rstrip().endswith("</html>") or PAGING.search(page)
            or not fragments or page.count("<table") != len(fragments)):
        raise ValueError("Changed page, date or table count")
    rows = []
    skipped = []
    positions = []
    total = 0
    expected_year = None
    for fragment in fragments:
        # Parse each bounded row independently so a broken cell cannot
        # invalidate the XML for unrelated quarters.
        raw_rows = re.findall(r"<tr\b[^>]*>.*?</tr>", fragment, re.S)
        if len(raw_rows) != fragment.count("<tr") or len(raw_rows) != fragment.count("</tr>"):
            raise ValueError("Unrecognised quarter boundaries")
        skeleton = re.sub(r"<tr\b[^>]*>.*?</tr>", "<tr/>", fragment, flags=re.S)
        table = ET.fromstring(html.unescape(skeleton))
        if [el.tag for el in table] != ["caption", "tbody"] or len(table[1]) < 2:
            raise ValueError("Missing caption or quarter")
        caption = clean(table[0])
        if len(table[1]) != len(raw_rows) or any(row.tag != "tr" for row in table[1]):
            raise ValueError("Unexpected quarterly table structure")
        header = ET.fromstring(html.unescape(raw_rows[0]))
        if [clean(c) for c in header] != ["Quarter", charge + " annual rate", charge + " daily rate"]:
            raise ValueError("Changed rate headings")
        match = re.fullmatch(charge.lower() + r" rates for (\d{4}) (?:\d{2}|2000) income year", plain(caption))
        if not match:
            raise ValueError("Changed income year caption")
        year = int(match[1])
        if (expected_year is not None and year != expected_year) or plain(caption) != plain(
                f"{charge} rates for {income_year(year)} income year"):
            raise ValueError("Missing, repeated or inconsistent income year")
        expected_year = year - 1
        for index, raw in enumerate(raw_rows[1:], 1):
            total += 1
            label = ""
            try:
                row = ET.fromstring(html.unescape(raw))
                label = clean(row[0]) if len(row) else ""
                if not label:
                    raise ValueError("Missing quarter")
                record = quarter(row, caption, charge)
                positions.append((total, record))
                record.update(percentages(row))
            except (ValueError, OverflowError, ET.ParseError) as exc:
                skipped.append(f"{caption}, row {index} ({label or 'unnamed'}): {exc}")
                continue
            rows.append(record)
    if not rows:
        raise ValueError("No verifiable quarters")
    for (i, newer), (j, older) in zip(positions, positions[1:]):
        a, b = date.fromisoformat(newer["start"]), date.fromisoformat(older["start"])
        if (a.year - b.year) * 12 + a.month - b.month != (j - i) * 3:
            raise ValueError("Missing or repeated quarter")
    latest = positions[0][1]["end"]
    first = positions[-1][1]["start"]
    if date.fromisoformat(positions[0][1]["start"]) > updated + timedelta(days=92):
        raise ValueError("Quarter too far beyond update")
    annual = "–" in requested
    if annual:
        hits = [r for r in rows if r["income_year"] == requested]
    else:
        hits = [r for r in rows if r["start"] <= requested <= r["end"]]
    if not hits:
        if skipped:
            raise ValueError(f"Cannot verify {requested}. Skipped: " + " / ".join(skipped))
        raise InputError(f"No {charge} rate for {requested} on this page. Listed {first} to {latest}.")
    meta = dict(latest_data=updated.isoformat(), first_quarter_start=first, last_quarter_end=latest,
                future_quarter=hits[0]["start"] > today.isoformat(), total=total, returned=len(hits),
                skipped=skipped, skipped_count=len(skipped), complete_page=not skipped,
                possible_staleness=latest < today.isoformat() or (today - updated).days > 120)
    if annual:
        meta.update(requested_income_year=requested, complete_income_year=len(hits) == 4)
    else:
        meta.update(requested_date=requested)
    for row in hits:
        row["future_quarter"] = row["start"] > today.isoformat()
    return hits, meta


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("charge", type=plain, choices=PAGES)
    parser.add_argument("date", type=normalise_date, help="YYYY-MM-DD or income year YYYY-YY")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = BASE + PAGES[args.charge] + "-interest-charge-rates"
        value = args.date
        if re.fullmatch(r"\d{4}-(?:\d{2}|\d{4})", value):
            start = int(value[:4])
            if not start or value.split("-")[1] not in (str(start + 1), f"{(start + 1) % 100:02d}"):
                raise InputError("Supply consecutive income years")
            value = income_year(start)
        else:
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError:
                raise InputError("Supply a valid calendar date YYYY-MM-DD or income year YYYY-YY") from None
        page = fetch(url)
        rows, notes = parse_page(page, args.charge, value, datetime.now(ZoneInfo("Australia/Sydney")).date())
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
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"Cannot verify ATO interest rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        for row in data["results"]:
            print("ATO {charge} | {start} through {end} | annual {annual_percent}% | daily {daily_percent}%".format(**row))
            if row["future_quarter"]:
                print("Published for a future quarter.")
        print("{returned} of {total} quarters | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        if info.get("complete_income_year") is False:
            print("Partial income year. Only verified published quarters shown.")
        if info["skipped"]:
            print("Skipped", info["skipped_count"], *info["skipped"], sep="\n")
        if info["possible_staleness"]:
            print("Schedule may be stale. Check the source.")
        print(info["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
