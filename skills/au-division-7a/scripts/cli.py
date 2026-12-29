#!/usr/bin/env python3
"""Read ATO Division 7A benchmark rates for private companies with a 30 June year-end."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.ato.gov.au"
URL = "https://www.ato.gov.au/tax-rates-and-codes/division-7a---benchmark-interest-rate"
OWNER = "Australian Taxation Office"
LICENCE = "© Australian Taxation Office for the Commonwealth of Australia. No implied endorsement."
SCOPE = ("Private companies with a 30 June year-end only. Substituted accounting periods are excluded. "
         "Publication dates refer to the RBA rate cited by the ATO.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


WITHDRAWN = re.compile(r"line-through|</?(?:s|strike|del)\b", re.I)
HIDDEN = re.compile(r"<[^>]*\s(?:hidden(?=[\s=>/])|style\s*=\s*[^>]*"
                    r"(?:display\s*:\s*none|visibility\s*:\s*hidden))", re.I)


def parse(page, today, requested):
    page = visible_html(page, prices=True)
    page = re.sub(r"<!--.*?-->|<(script|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or page.count("<table") != 1
            or re.search(
                    r"""\bhref\s*=\s*["']?[^"'<>#\s]*(?:\?|&(?:amp;)?)page=\d+|"""
                    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])|rowspan|colspan""", page, re.I)
            or "These rates apply to private companies with an income year ending 30 June." not in clean(page)):
        raise ValueError("incomplete or changed page")
    stamp, = re.findall(r"<strong>Last updated </strong>(\d{1,2} \w+ 20\d\d)", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    table, = re.findall(r"<table>(.*?)</table>", page, re.S)
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    span = re.fullmatch(r"benchmark interest rates (20\d\d) to (20\d\d) income years", plain(clean(caption)))
    if not span:
        raise ValueError("changed year range")
    start, end = map(int, span.groups())
    current = today.year + (today.month >= 7)
    if (start > end or updated > today or end > current
            or updated.year < end - 1):
        raise ValueError("future or inconsistent rate table")
    header, *body = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (WITHDRAWN.search(header) or WITHDRAWN.search(re.sub(r"<tr>.*?</tr>", "", page, flags=re.S))
            or HIDDEN.search(header) or HIDDEN.search(re.sub(r"<tr>.*?</tr>", "", table, flags=re.S))):
        raise ValueError("withdrawn or hidden table or headings")
    columns = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
    if (columns != ["Income year ended 30 June", "Rate", "ATO reference"] or "<td" in header
            or len(body) != end - start + 1 or table.count("<tr") != len(body) + 1
            or table.count("</tr>") != len(body) + 1):
        raise ValueError("changed columns or incomplete coverage")
    if requested and not start <= requested <= end:
        raise Invalid(f"Use an ending year listed by the ATO ({start} to {end}).")
    rows, skipped = [], []
    for year, row in zip(range(end, start-1, -1), body):
        labels = [clean(c) for c in re.findall(r"<th>(.*?)</th>", row, re.S)]
        if any(label.isdigit() and label != str(year) for label in labels):
            raise ValueError("unexpected year sequence")
        if labels != [str(year)] or row.count("<th") != 1:
            skipped.append(year)
            continue
        cells = [clean(c) for c in re.findall(r"<td>(.*?)</td>", row, re.S)]
        try:
            rate, reference = cells
            if (WITHDRAWN.search(row) or HIDDEN.search(row) or not re.fullmatch(r"\d{1,2}\.\d{2}%", rate)
                    or row.count("<td") != 2 or row.count("</td>") != 2):
                raise ValueError
            # Normalise typography in the series name without repairing malformed dates.
            (series, published), = re.findall(r"^(.+) ([0-9]{1,2} June 20[0-9]{2})\.$", reference, re.I)
            if plain(series) != ("this is the indicator lending rates bank variable housing loans interest rate "
                                 "published by the reserve bank of australia on"):
                raise ValueError
            date = datetime.strptime(published, "%d %B %Y").date()
            if date.year != year - 1 or date > updated:
                raise ValueError
        except ValueError:
            skipped.append(year)
            continue
        if not requested or year == requested:
            rows.append(dict(year_end=f"{year}-06-30", benchmark_rate=rate,
                             rba_publication_date=date.isoformat(), ato_reference=reference))
    if not rows:
        raise ValueError("no verifiable rate for the requested period")
    scope = SCOPE + (" Table ends before the current income year." if end < current else "")
    return rows, dict(latest_data=updated.isoformat(), scope=scope, total=len(body), returned=len(rows),
                      paging_complete=True, partial=bool(skipped), skipped=len(skipped), skipped_years=skipped)


def ending_year(value):
    if value is None:
        return None
    if re.fullmatch(r"20[0-9]{2}", value):
        return int(value)
    span = re.fullmatch(r"(?:FY\s*)?(20[0-9]{2})\s*[-/\u2010-\u2015\u2212]\s*((?:20)?[0-9]{2})",
                        value.strip(), re.I)
    if span:
        end = int(span[1]) + 1
        if span[2] in (str(end), str(end)[-2:]):
            return end
    raise Invalid("Use the four-digit ending year or one income year such as 2026–27.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", nargs="?", help="30 June ending year or income year, e.g. 2027 or 2026–27 (default all)")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        requested = ending_year(args.year)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = fetch_text(URL)
        rows, fields = parse(page, today, requested)
        return result_envelope(rows, {**meta(), **fields})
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
        return error_envelope(6, f"Cannot verify Division 7A rates: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("{returned}/{total} years | paging complete | {scope}".format(**info))
        if info["partial"]:
            print("Partial. Skipped {skipped} years {skipped_years}".format(**info))
        for row in data["results"]:
            print("{year_end} | {benchmark_rate} | {ato_reference}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
