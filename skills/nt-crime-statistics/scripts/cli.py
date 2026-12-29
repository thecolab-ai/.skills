#!/usr/bin/env python3
"""Read one month of recorded offences from the current NT Police statistical series."""
import html
import unicodedata
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.nt.gov.au"
SEARCH = ROOT + "/dataset/?q=title%3A%22Current%20-%20NT%20Crime%20Statistics%22"
PUBLISHER = "Northern Territory Government"
ACST = timezone(timedelta(hours=9, minutes=30))
OPTIONS = dict(allowed_hosts={"data.nt.gov.au"}, timeout=20)
HEADER = ["As At", "Year", "Month number", "Offence category", "Offence type",
          "Alcohol involvement", "DV involvement", "Reporting Region", "Statistical Area 2", "Number of offences"]
REGIONS = ("Alice Springs", "Darwin", "Katherine", "Nhulunbuy", "NT Balance", "Palmerston", "Tennant Creek")
CODES = ("01", "02", "03", "04", "05", "061", "062", "07", "11")
NOTE = ("Recorded offences only. Release freshness and missing combinations are unknown. The latest three months are provisional. "
        "Earlier counts can change. Series break after November 2023 and classification change April 2025. "
        "No comparison with earlier releases or inference of safety.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def catalogue_page(url):
    body, _, final = nzfetch.fetch_bytes(url, max_bytes=300000, **OPTIONS)
    # A canonical redirect may reorder or re-encode parameters. Keep duplicates and blanks.
    expected, actual = urlsplit(url), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Redirect changed the source or query")
    page = body.decode("utf-8")
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated crime catalogue")
    return page


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def month_number(year, month):
    if not 1 <= month <= 12:
        raise ValueError("Invalid calendar month")
    return year * 12 + month - 1


def month_label(number):
    year, month = divmod(number, 12)
    return f"{year:04d}-{month + 1:02d}"


def release():
    listing = catalogue_page(SEARCH)
    if (not re.search(r'\b1 dataset found for "title:"Current - NT Crime Statistics""\s*</h1>', html.unescape(listing))
            or listing.count('class="dataset-heading"') != 1):
        raise ValueError("Cannot identify one current NT crime release")
    (path, title), = re.findall(
        r'<h2 class="dataset-heading">\s*<a href="(/dataset/current-nt-crime-statistics-[a-z]+-\d{4})" '
        r'title="(Current - NT Crime Statistics [A-Za-z]+ \d{4})">', listing)
    latest = datetime.strptime(title, "Current - NT Crime Statistics %B %Y")
    if path != "/dataset/" + latest.strftime("current-nt-crime-statistics-%B-%Y").lower():
        raise ValueError("Mismatched crime release title and address")

    time.sleep(10)
    page = catalogue_page(ROOT + path)
    if (f'<h1 class="heading">{title}</h1>' not in page
            or 'rel="dc:rights">Creative Commons Attribution</a>' not in page):
        raise ValueError("Changed release title or licence")
    owner, = re.findall(r'<a href="/organization/[a-z0-9-]+" title="([^"]+)">', page)
    url, = re.findall(r'href="([^"]+\.csv)"', page, re.I)
    link = re.fullmatch(re.escape(ROOT) + r"/dataset/[0-9a-f-]+/resource/([0-9a-f-]+)/download/[\w-]+\.csv", url)
    if not link or f'href="{path}/resource/{link[1]}"' not in page:
        raise ValueError("Unexpected CSV address or resource identifier")
    return dict(title=title, page=ROOT + path, url=url, organization=html.unescape(owner),
                latest=month_number(latest.year, latest.month))


def consistent_value(counts):
    # A single bad first row must not define the release date or a category label.
    if not counts:
        raise ValueError("No readable offence rows")
    value, frequency = counts.most_common(1)[0]
    outliers = sum(counts.values()) - frequency
    if outliers > 1 or outliers >= frequency:
        raise ValueError("Conflicting extraction dates or category labels")
    return value


def observations(stream):
    # Respect quoted newlines. On a broken quote, recover at the next physical
    # line so a single damaged field cannot consume the rest of the release.
    reader = csv.reader(stream, strict=True)
    if [v.strip() for v in next(reader, [])] != HEADER:
        raise ValueError("Changed NT crime statistics header")
    while True:
        position = stream.tell()
        try:
            yield [s.strip() for s in next(reader)]
        except StopIteration:
            return
        except csv.Error:
            stream.seek(position)
            stream.readline()
            reader = csv.reader(stream, strict=True)
            yield []


def read_series(body, info, today, month, region, category, area_filter=None, skipped=None):
    # nzfetch checks HTTP framing. Also catch a cut within the last count.
    if not body.endswith(b"\n"):
        raise ValueError("Missing CSV line terminator")
    stream = io.StringIO(body.decode("utf-8-sig"), newline="")
    rows = list(observations(stream))
    dates, names = Counter(), defaultdict(Counter)
    for row in rows:
        if len(row) == len(HEADER):
            dates[row[0]] += 1
            names[row[3].partition(" ")[0]][row[3]] += 1
    stamp = consistent_value(dates)
    for other in dates.keys() - {stamp}:
        try:
            datetime.strptime(other, "%d/%m/%Y")
        except ValueError:
            continue  # Isolate a malformed date below, never mix valid vintages.
        raise ValueError("Conflicting extraction dates")
    labels = {code: consistent_value(values) for code, values in names.items() if code in CODES}
    seen, periods = set(), set()
    totals = defaultdict(Counter)
    invalid = [] if skipped is None else skipped
    incomplete = set()
    unidentified = False
    selected_area = None
    for row_number, raw in enumerate(rows, 2):
        # A short record may lack either the count or the SA2 column.
        # Never use the final field of such a row to rule out an area.
        if len(raw) == len(HEADER) - 1:
            raw = [*raw[:-1], "", ""]
        if len(raw) != len(HEADER):
            invalid.append(f"row {row_number} (wrong column count)")
            unidentified = True
            continue
        date, y, m, group, kind, alcohol, dv, area, sa2, count = raw
        try:
            number = month_number(int(y), int(m))
            if not month_number(2023, 12) <= number <= info["latest"] or area not in REGIONS:
                raise ValueError
        except ValueError:
            invalid.append(f"row {row_number} (unverified period or reporting region)")
            unidentified = True
            continue
        periods.add((number, area))
        code = group.partition(" ")[0]
        if code not in labels:
            invalid.append(f"row {row_number} ({month_label(number)}, {area}, unknown category)")
            unidentified = True
            continue
        allowed = {"Yes", "No"} if code == "02" else {"-"}
        key = (number, area, sa2, group, kind, alcohol, dv)
        selected = number == month and (not region or region == area) and (not category or code == category)
        if selected and area_filter and sa2:
            selected = plain(sa2) == area_filter
            if selected:
                if selected_area is not None and selected_area != sa2:
                    raise ValueError("Ambiguous Statistical Area 2 labels in selection")
                selected_area = sa2
        try:
            offences = int(count) if re.fullmatch("[0-9]+", count) else None
        except ValueError:
            offences = None
        if (date != stamp or labels[code] != group or not kind.startswith(code)
                or (area == "NT Balance") != bool(sa2) or key in seen
                or alcohol not in allowed or dv not in allowed or offences is None):
            invalid.append(f"row {row_number} ({month_label(number)}, {area}, {group})")
            if selected:
                incomplete.add((area, labels[code]))
        elif selected:
            totals[area, group][kind, alcohol, dv] += offences
        seen.add(key)
    expected = {(n, r) for n in range(month_number(2023, 12), info["latest"] + 1) for r in REGIONS}
    if not stamp or periods != expected:
        raise ValueError("Missing or unexpected months or reporting regions")
    as_at = datetime.strptime(stamp, "%d/%m/%Y").date()
    if as_at > today or month_number(as_at.year, as_at.month) < info["latest"]:
        raise ValueError("Invalid police extraction date")
    warning = ""
    if invalid:
        warning = (f"Skipped {len(invalid)} invalid or repeated observations ({', '.join(invalid)}). "
                   "Identifiable affected groups are excluded. ")
    for key in incomplete:
        totals.pop(key, None)
    if (incomplete or unidentified) and not totals:
        raise ValueError(warning + "No complete groups in selection.")
    if not totals:
        raise InputError(warning + "No matching rows in this series. Missing counts are unknown.")
    results = []
    for (name, group), cells in sorted(totals.items()):
        details = [dict(offence_type=kind, alcohol_involvement=alcohol, dv_involvement=dv, offences=value)
                   for (kind, alcohol, dv), value in sorted(cells.items())]
        results.append(dict(region=name, category=group, offences=sum(cells.values()), breakdown=details))
        if area_filter:
            results[-1]["statistical_area_2"] = selected_area
    return as_at, len(rows), results, warning, bool(incomplete or unidentified)


def query(args):
    region = None
    if args.region is not None:
        region = next((r for r in REGIONS if plain(r) == plain(args.region)), None)
        if not region:
            raise InputError("Unknown NT reporting region. See --help.")
    area_filter = plain(args.sa2)
    if args.sa2 is not None:
        if not area_filter or region not in (None, "NT Balance"):
            raise InputError("Choose a nonblank Statistical Area 2 within NT Balance")
        region = "NT Balance"
    if args.month is not None and not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", args.month):
        raise InputError("Expected --month YYYY-MM")
    info = release()
    latest = info["latest"]
    month = month_number(*map(int, args.month.split("-"))) if args.month else latest
    if not month_number(2023, 12) <= month <= latest:
        raise InputError(f"Choose a month from 2023-12 through {month_label(latest)}")
    time.sleep(10)  # data.nt.gov.au robots.txt crawl delay
    body, _, final = nzfetch.fetch_bytes(info["url"], max_bytes=8000000, **OPTIONS)
    if final != info["url"]:
        raise ValueError("Unexpected download redirect")
    now = datetime.now(ACST)
    skipped = []
    stamp, nrows, rows, warning, partial = read_series(
        body, info, now.date(), month, region, args.category, area_filter, skipped)
    meta = provenance(info["url"], PUBLISHER, licence="Creative Commons Attribution",
                      latest_data=month_label(latest), retrieved_at=now.isoformat())
    credit = f"{info['organization']}, Northern Territory, {info['title']}, sourced {now.date()} ACST, {info['page']}"
    meta.update(attribution=credit, release_url=info["page"], as_at=stamp.isoformat() if stamp else None, month=month_label(month),
                provisional=latest - month < 3, csv_rows=nrows, returned_groups=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=partial,
                recorded_offences=None if partial or not rows else sum(r["offences"] for r in rows),
                note=warning + NOTE)
    if area_filter:
        meta["statistical_area_2"] = rows[0]["statistical_area_2"]
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="one of " + ", ".join(REGIONS))
    parser.add_argument("--sa2", help="exact Statistical Area 2 name within NT Balance")
    parser.add_argument("--month", help="YYYY-MM, defaults to the latest published month")
    parser.add_argument("--category", choices=CODES, help="published offence category code")
    parser.add_argument("--json", action="store_true")
    try:
        data = query(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, csv.Error, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"NT data portal network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc) if code == 2 else f"Cannot verify NT crime release: {exc}"
        data = error_envelope(code, message, provenance(SEARCH, PUBLISHER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['attribution']} · retrieved {meta['retrieved_at']}")
        total = "unknown" if meta["recorded_offences"] is None else meta["recorded_offences"]
        print(f"{meta['month']} · as at {meta['as_at'] or 'unknown'} · {total} recorded offences in selection")
        print(f"Latest month {meta['latest_data']} · selected month provisional: {meta['provisional']}")
        if "statistical_area_2" in meta:
            print("NT Balance · Statistical Area 2", meta["statistical_area_2"])
        print(meta["note"])
        for row in data["results"]:
            print(f"\n{row['region']} · {row['category']} · {row['offences']}")
            for item in row["breakdown"]:
                flags = ""
                if item["dv_involvement"] != "-":
                    flags = f" · alcohol {item['alcohol_involvement']} · DV {item['dv_involvement']}"
                print(f"  {item['offence_type']}{flags} · {item['offences']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
