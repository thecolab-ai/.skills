#!/usr/bin/env python3
"""Read Avalon Airport's public parking prices by option and duration."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

URL = "https://avalonairport.com.au/parking/"
OWNER = "Avalon Airport Pty Ltd"
NOTE = ("Published table in AUD (assumed). Effective date unknown. "
        "Check boundary times and current rates with the airport.")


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


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def parse(page, query, meta):
    page = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page
            or not re.search(r"<h[23]\b[^>]*>\s*Parking Rates\s*</h[23]>", page)
            or re.search("pagination|load more", page, re.I)):
        raise ValueError("Unexpected, incomplete or paged document")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Invalid modification time")
    warnings = [NOTE]
    if now - modified > timedelta(days=366):
        warnings.append("Page last modified over a year ago. Prices may be stale.")
    meta.update(latest_data=stamp, latest_data_kind="page modification", warnings=warnings,
                currency="AUD", effective_date=None)
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if re.search(r"rowspan|colspan|<tfoot", table, re.I):
        raise ValueError("Changed rate table structure")
    head, body = table.split("<tbody>")
    if re.search(r"line-through|<(?:s|del|strike)\b", head, re.I):
        raise ValueError("Struck price headings")
    fields = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    if (not fields or fields[0] != "Length of Stay" or len(fields) < 2 or
            len(set(x.casefold() for x in fields)) != len(fields) or not all(fields)):
        raise ValueError("Unrecognised pricing columns")
    rates = {name: [] for name in fields[1:]}
    # The last row has no closing tr. The tbody boundary terminates it.
    if "</tbody>" not in body or page.count("<table") != 1:
        raise ValueError("Incomplete price table")
    rows = re.findall(r'(<tr\b[^>]*?\sdata-entry="([0-9]+)"[^>]*>)(.*?)(?:</tr>|(?=</tbody>))',
                      body, re.S)
    if len(rows) < 3 or len(rows) != body.count("<tr"):
        raise ValueError("Changed rate rows")
    skipped, bands, walks = [], [], {}
    numbers = Counter(int(i) for _, i, _ in rows)
    previous = 0
    for i in sorted(numbers):
        if i != previous + 1:
            skipped.append(f"Missing table rows {previous + 1} to {i - 1}")
        previous = i
    for opening, number, row in rows:
        if "line-through" in opening.lower():
            skipped.append(f"Row {number}: struck duration and rates")
            continue
        cells = re.findall(r'(<td\b[^>]*\sdata-title="([^"]+)"[^>]*>.*?</td>)', row, re.S)
        if ([unescape(k) for _, k in cells] != fields or row.count("<td") != len(fields)
                or row.count("</td>") != len(fields) or numbers[int(number)] > 1):
            skipped.append(f"Row {number}: ambiguous row or column labels")
            continue
        band, *values = [clean(x) if not re.search(r"<(?:s|strike|del)\b|line-through", x, re.I)
                         else "" for x, _ in cells]
        if number == "1" and not band:
            for name, value in zip(rates, values):
                if re.fullmatch(r"[0-9]+ minute walk", value):
                    walks[name] = value
                else:
                    skipped.append(f"{name}: unknown walk time")
            continue
        if not re.fullmatch(r"[0-9]+(?:[-–][0-9]+)? (?:mins?|hours?|days?)|Additional Days", band, re.I):
            skipped.append(f"Row {number}: unknown duration")
            continue
        key = re.sub(r"\b0+(?=[0-9])", "", band.casefold().replace("–", "-")).removesuffix("s")
        bands.append((key, band, values))
    counts = Counter(k for k, _, _ in bands)
    for key, band, values in bands:
        if counts[key] != 1:
            skipped.append(f"Repeated duration {band}")
            continue
        for name, value in zip(rates, values):
            if re.fullmatch(r"Free|N/A|\$[0-9]+(?:\.[0-9]{2})?", value):
                rates[name].append(dict(duration=band, price=value))
            else:
                skipped.append(f"{name} {band}: unreadable rate")
    if not skipped and ("0-60 min" not in counts or "additional day" not in counts):
        skipped.append("Could not verify shortest period or additional days")
    if not any(rates.values()):
        raise ValueError("No verifiable prices")
    results = [dict(option=k, walk=walks.get(k), rates=v) for k, v in rates.items()
               if query in plain(k) and v]
    if not results:
        if any(query in plain(k) for k in rates):
            raise ValueError("No readable prices for requested option")
        raise Invalid("No matching option. Published names: " + ", ".join(rates))
    if (any(p["option"] == "Online Saver" for p in results)
            and re.search(r"over 6 days|more than six days", clean(page), re.I)
            and any(r["duration"].lower() == "6 days" and r["price"] != "N/A" for r in rates["Online Saver"])):
        warnings.append("The table lists a six-day Online Saver price but the page mentions stays over "
                        "six days. Six-day availability is unknown.")
    meta.update(total_options=len(rates), returned=len(results), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return result_envelope(results, meta)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--option", help="Part of the published name, e.g. Drive Up")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        query = plain((args.option or ""))
        if args.option is not None and not query:
            raise Invalid("Provide a parking option or omit --option")
        page = nzfetch.fetch_text(URL, allowed_hosts={"avalonairport.com.au"}, timeout=15, max_bytes=500000, same_page=True)
        meta = provenance(URL, OWNER)
        data = parse(page, query, meta)
    except Invalid as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        data = error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        data = error_envelope(6, f"Cannot verify parking prices: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "modified", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total_options"], "options")
        print(*meta["warnings"], sep="\n")
        for issue in meta["skipped"]:
            print("Partial table:", issue)
        for park in data["results"]:
            print(park["option"], park["walk"] or "Walk time unknown")
            for rate in park["rates"]:
                print(rate["duration"], rate["price"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
