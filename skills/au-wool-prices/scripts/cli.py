#!/usr/bin/env python3
"""Read Jemalong Wool's latest published micron price guide."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://www.jemalongwool.com.au/"
OWNER = "Jemalong Wool"
LICENCE = "Copyright Jemalong Wool Pty Ltd. All rights reserved. AWEX data."
UNITS = "Australian cents per clean kilogram (AWEX convention)"
NOTE = ("One sale report. No quote means AWEX published none for that cell. "
        "Missing change unknown. Exact last-year and average periods unknown. "
        "Indicators do not establish prices for individual lots.")
# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def indicator_key(value):
    # Only a separator before a unit can be a dash. Never discard a sign.
    token = html.unescape(value).strip().strip("\"'‘’“”").strip()
    token = unicodedata.normalize("NFD", token.casefold())
    token = "".join(c for c in token if not unicodedata.combining(c))
    match = re.fullmatch(r"([0-9]{2}(?:\.[0-9]+)?)(?:\s*[-‐‑‒–—―−]?\s*(?:microns?|μm|um))?", token)
    if match:
        grade = match[1]
        return grade.rstrip("0").rstrip(".") if "." in grade else grade
    return token


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def integer(token):
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", token):
        raise ValueError("Invalid figure")
    return int(token.replace(",", ""))


def price(token):
    return None if token == "—" else integer(token)


def row(line):
    line = visible_html(line)
    code, current, change, previous, year, average = [clean(x) for x in re.findall(
        r"<td\b[^>]*>(.*?)</td>", line, re.S)]
    if not re.fullmatch(r"NRI|MCI|[0-9]{2}(?:\.[0-9]+)?", code) or line.count("<td") != 6:
        raise ValueError("Unrecognised indicator")
    if change and not re.fullmatch(r"[+-]?[0-9]+", change):
        raise ValueError("Invalid change")
    item = dict(indicator=code, price=price(current), change=int(change) if change else None,
                last_sale=price(previous), last_year=price(year), one_year_average=price(average))
    if item["change"] is not None and (item["price"] is None or item["last_sale"] is None
                                       or item["price"] - item["last_sale"] != item["change"]):
        raise ValueError("Inconsistent change")
    return item


def report(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if re.search(r"maintenance|unable to load|unavailable|temporarily offline", clean(page), re.I):
        raise ValueError("Unverified sale report")
    if "</html>" not in page or NEXT_LINK.search(page):
        raise ValueError("Incomplete report")
    (summary, table), = re.findall(
        r"<section class='summary'>\s*<h3>Latest Sale</h3>(.*?)</section>\s*<table>(.*?)</table>", page, re.S)
    match = re.fullmatch(r"Sale No: ([A-Z][0-9]+/[0-9]+) Sale date: ([0-9/]+) Compared to date: ([0-9/]+) "
                         r"Total bales offered: ([0-9,]+) Passed in rate: ([0-9]+(?:\.[0-9]+)?)%", clean(summary))
    if not match:
        raise ValueError("Changed sale summary")
    sale, stamp, prior, offered, rate = match.groups()
    day, previous = (datetime.strptime(t, "%d/%m/%Y").date() for t in (stamp, prior))
    if not previous < day <= today or not 0 <= float(rate) <= 100:
        raise ValueError("Invalid sale date or percentage")
    header, rest = table.split("<tbody>")
    body, foot = rest.split("</tbody>")
    if (clean(header) != "Micron Price Guide MIC Price Change Last sale Last year 1Yr Avg"
            or clean(foot) != "(—) = no quote published by AWEX" or "colspan" in body or "rowspan" in body):
        raise ValueError("Changed guide headings or key")
    row_markup = re.compile(r"<tr>(.*?)</tr>", re.S)
    if row_markup.sub("", body).strip():
        raise ValueError("Unexpected content between indicators")
    lines = row_markup.findall(body)
    rows, skipped, codes = [], [], []
    for i, line in enumerate(lines, 1):
        first = re.search(r"<td\b[^>]*>(.*?)</td>", line, re.S)
        code = clean(first[1]) if first else ""
        codes.append(code)
        try:
            rows.append(row(line))
        except ValueError:
            skipped.append(code or f"Row {i}")
    if lines and (len(lines) < 3 or len(lines) != body.count("<tr") or codes[0] != "NRI"
                  or codes[-1] != "MCI" or len(set(map(indicator_key, codes))) != len(codes) or not rows):
        raise ValueError("Missing or repeated indicators")
    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)} unverifiable indicators. " + ", ".join(skipped)
    if not rows:
        note = "No indicators listed. Prices unknown. " + note
    if (today - day).days > 21:
        note += " Sale over three weeks old. Historical data only."
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=day.isoformat())
    meta.update(sale=sale, compared_to=previous.isoformat(), bales_offered=integer(offered),
                passed_in_percent=rate, units=UNITS, total=len(lines), paging_complete=True, note=note)
    if skipped:
        meta.update(skipped=len(skipped), skipped_names=skipped)
    return rows, meta


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.jemalongwool.com.au"},
                                         timeout=14, max_bytes=300_000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--indicator", help="MIC label or grade such as 19, 19 micron, NRI or MCI")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = fetch_text(URL)
        rows, meta = report(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        if args.indicator is not None:
            if re.match(r"[-‐‑‒–—―−]", args.indicator.strip()):
                raise Invalid("Expected an unsigned micron grade or MIC label.")
            query = indicator_key(args.indicator)
            rows = [r for r in rows if indicator_key(r["indicator"]) == query]
            if not rows and meta.get("skipped"):
                return error_envelope(6, "Cannot verify requested indicator. " + meta["note"], meta)
        if meta["total"] and not rows:
            raise Invalid("Indicator absent. Omit --indicator to list published codes.")
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError):
        return error_envelope(6, "Cannot verify complete Jemalong sale and price guide", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["sale"], m["latest_data"], "compared with", m["compared_to"],
              "| bales offered", m["bales_offered"], "| passed in", m["passed_in_percent"] + "%")
        print(m["returned"], "of", m["total"], "indicators.", UNITS, m["note"])
        print("MIC | price | change | last sale | last year | 1yr avg")
        for r in data["results"]:
            print(*(v if v is not None else "unknown" if key == "change" else "no quote"
                    for key, v in r.items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
