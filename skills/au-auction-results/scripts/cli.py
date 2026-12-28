#!/usr/bin/env python3
"""Read weekly My Housing Market auction tables on Property Update."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://propertyupdate.com.au/this-weekends-auction-results-what-happened-in-sydney-melbourne-brisbane-adelaide-canberra/"
OWNER = "Property Update"
CREDIT = "My Housing Market via Property Update. Copyright retained. Reuse licence unknown."
CITIES = {"Sydney", "Melbourne", "Brisbane", "Adelaide", "Canberra"}
DATE = r"([A-Z][a-z]+) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})"
NOTE = ("Auction counts and reported results are separate measures. NA means unknown. "
        "Rates are published percentages. Medians are AUD.")


def plain(text):
    """Compare names without accents, quotes, dash styles or extra spaces."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def week(label):
    month, day, year = re.fullmatch(DATE, label).groups()
    return datetime.strptime(f"{day} {month} {year}", "%d %B %Y").date()


def table(page, heading, headers, width):
    block, = re.findall(heading + r'\s*<table\b[^>]*>(.*?)</table>\s*<p[^>]*>\s*'
                        r'<strong>Source:</strong> My Housing Market</p>', page, re.S)
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", block, re.S)
    if ("<table" in block or len(blocks) != block.count("<tr") or len(blocks) != block.count("</tr>")
            or len(blocks) <= len(headers)):
        raise ValueError("Incomplete auction table")
    rows = []
    malformed = 0
    for i, line in enumerate(blocks):
        tag = "th" if i < len(headers) else "td"
        cells = [text(x) for x in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", line, re.S)]
        intact = (len(cells) == len(re.findall(r"<t[dh]\b", line))
                  and " ".join(cells) == text(line) and all(cells))
        if i < len(headers):
            if not intact or cells != headers[i]:
                raise ValueError("Changed auction headings")
            for j, attrs in enumerate(re.findall(r"<th\b([^>]*)>", line)):
                for axis, span in re.findall(r"""\b(row|col)span\s*=\s*['"]?(\d+)""", attrs, re.I):
                    grouped = width == 7 and i == 0 and axis.lower() == ("row" if j == 0 else "col")
                    if int(span) != (2 if grouped else 1):
                        raise ValueError("Changed auction heading span")
        elif re.search(r"rowspan", line, re.I):
            raise ValueError("Changed auction columns")
        elif not intact or len(cells) != width or re.search(r"colspan", line, re.I):
            # Keep its position for the city and summary row checks, never shift values.
            malformed += 1
            name = cells[0] if cells and cells[0] else f"row {len(rows) + 1}"
            rows.append([name] + [""] * (width - 1))
        else:
            rows.append(cells)
    if malformed > len(rows) / 2:
        raise ValueError("Unrecognised auction table layout")
    if len({plain(r[0]) for r in rows}) != len(rows):
        raise ValueError("Duplicate auction row")
    return rows


def number(value, currency=False):
    if value == "NA":
        return None
    if not re.fullmatch((r"\$" if currency else "") + r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        raise ValueError("Invalid count or price")
    return int(value.removeprefix("$").replace(",", ""))


def rate(value):
    if value == "NA":
        return None
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?%", value) or Decimal(value[:-1]) > 100:
        raise ValueError("Invalid clearance percentage")
    return value


def comparison_rate(value):
    """Keep an aligned rate for comparison even if another field is unusable."""
    try:
        published = rate(value)
        return Decimal(published[:-1]) if published else None
    except ValueError:
        return None


def national_clearance(page):
    # Only use the report introduction. Last year's final week can be a different period.
    intro = page.split("</h1>", 1)[1].split("<h2", 1)[0]
    rates = set()
    for paragraph in re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S):
        for match in re.finditer(r"(?:^|[.!?] )The national weekend auction market reported an average clearance rate "
                                 r"of (\S+) over the past week(?=$|[.,]| which\b)", text(paragraph)):
            try:
                rates.add(rate(match[1]))
            except ValueError:
                return None
    return rates.pop() if len(rates) == 1 else None


def cities(page, today):
    label, = re.findall(r"<strong>Weekly Auction Results to Saturday, ([^<]+)</strong>", page)
    date = week(label)
    title, = re.findall(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    if (date.weekday() != 5 or date > today
            or label not in text(title) or "Weekly Auction Report" not in text(title)):
        raise ValueError("Future or inconsistent report week")
    headers = [["Capital City", "This Week", "Last Week", "Same Week Last Year"], ["Auctions", "Rate"] * 3]
    rows = table(page, r"<strong>Weekly Auction Results to Saturday, [^<]+</strong></p>", headers, 7)
    if {r[0] for r in rows} != CITIES:
        raise ValueError("Unexpected capital city coverage")
    result, skipped = [], []
    for city, *values in rows:
        row = dict(city=city)
        try:
            for i, period in enumerate(("this_week", "last_week", "same_week_last_year")):
                row[period] = dict(auctions=number(values[2*i]), clearance=rate(values[2*i+1]))
        except ValueError:
            skipped.append(city)
            continue
        result.append(row)
    if not any(r["this_week"]["auctions"] is not None for r in result):
        raise ValueError("Missing weekly auction counts")
    return result, date, label, skipped, {r[0]: comparison_rate(r[2]) for r in rows}


def regions(page, city, label, city_rate, skipped_city):
    heading = rf"<h3>{city} regions['’]? weekly auction results [-–—] {re.escape(label)}</h3>"
    rows = table(page, heading, [["Region", "Results", "Clearance Rate", "Median"]], 4)
    if len(rows) < 4 or [r[0] for r in rows[-3:]] != ["Houses", "Units", "Total"]:
        raise ValueError("Incomplete regional breakdown")
    result, skipped = [], []
    for i, (name, count, percent, median) in enumerate(rows):
        kind = "region" if i < len(rows) - 3 else "total" if name == "Total" else "dwelling"
        try:
            result.append(dict(city=city, kind=kind, label=name, reported_results=number(count),
                               clearance=rate(percent), median_aud=number(median, currency=True)))
        except ValueError:
            skipped.append(name)
    counts = [r["reported_results"] for r in result if r["kind"] == "region"]
    if not counts:
        raise ValueError("No verifiable regional rows")
    summed = sum(counts) if len(counts) == len(rows) - 3 and None not in counts else None
    total = None
    warning = NOTE + " Regions and dwelling groups are separate breakdowns."
    if result[-1]["kind"] == "total":
        total = result[-1]["reported_results"]
    total_rate = comparison_rate(rows[-1][2])
    if skipped_city:
        warning += f" Skipped 1 malformed city summary ({city})."
    if city_rate is None or total_rate is None:
        warning += " Could not cross-check the city's clearance rate."
    elif city_rate != total_rate:
        raise ValueError("Inconsistent clearance rate")
    elif skipped_city or result[-1]["kind"] != "total":
        warning += " The clearance cross-check used the intact rate in a skipped row."
    if summed is None or total is None:
        warning += " Cannot reconcile incomplete regional counts. Coverage is unknown."
    elif summed != total:
        warning += " Regional counts do not reconcile with the published total. Coverage is unknown."
    return result, dict(regional_sum=summed, published_total=total, warning=warning), skipped


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    summary = commands.add_parser("cities", help="weekly counts and clearance rates")
    regional = commands.add_parser("regions", help="regional results and median prices")
    regional.add_argument("city", type=lambda s: plain(s).title(), metavar="CITY", help="Sydney or Melbourne")
    for command in (summary, regional):
        command.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.command == "regions" and args.city not in ("Sydney", "Melbourne"):
            raise InputError("Regional tables cover Sydney and Melbourne only")
        body, _, final = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=1500000, allowed_hosts={"propertyupdate.com.au"})
        page = body.decode("utf-8")
        page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
        if (final != URL or "</html>" not in page or "\ufffd" in page
                or re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'][^"']*\b)?(?:next|prev)\b""", page, re.I)):
            raise ValueError("Incomplete or paged report")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, date, label, skipped, rates = cities(page, today)
        if args.command == "regions":
            rows, details, skipped = regions(page, args.city, label, rates[args.city], args.city in skipped)
        else:
            details = dict(warning=NOTE, national_average_clearance=national_clearance(page))
        if skipped:
            noun = "row" if len(skipped) == 1 else "rows"
            details["warning"] += f" Skipped {len(skipped)} malformed {noun} ({', '.join(skipped)})."
        if (today - date).days > 10:
            details["warning"] += " Report over 10 days old. Current results unknown."
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=date.isoformat())
        meta.update(**details, total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify weekly report: {exc}", provenance(URL, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Week ending", meta["latest_data"], "|", meta["returned"], "of", meta["total"], "rows |", CREDIT)
        print(meta["warning"])
        if "published_total" in meta:
            print("Regional sum", meta["regional_sum"] if meta["regional_sum"] is not None else "NA",
                  "| published total", meta["published_total"] if meta["published_total"] is not None else "NA")
            print("Area or group | Results | Clearance | Median AUD")
        else:
            if meta["national_average_clearance"]:
                print("Published national average clearance for report week", meta["national_average_clearance"])
            print("City | Auctions and clearance for report week | Previous week | Same week last year")
        for r in data["results"]:
            if "label" in r:
                print(r["city"], r["label"], "|", " | ".join(
                    "NA" if r[k] is None else str(r[k]) for k in ("reported_results", "clearance", "median_aud")))
            else:
                print(r["city"], *[f"{pair['auctions'] if pair['auctions'] is not None else 'NA'} "
                                   f"{pair['clearance'] or 'NA'}" for pair in list(r.values())[1:]], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
