#!/usr/bin/env python3
"""Read published counts of active registered NDIS providers."""
import argparse
import csv
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "dataresearch.ndis.gov.au"
ROOT = "https://" + HOST
SOURCE = ROOT + "/datasets/provider-datasets"
OWNER = "National Disability Insurance Agency"
LICENCE = "© National Disability Insurance Scheme Agency 2013. CC BY 4.0 with exceptions."
FIELDS = ("state", "district", "disability", "age", "support")
HEADER = "RprtDt,StateCd,SrvcDstrctNm,DsbltyGrpNm,AgeBnd,SuppClass,PrvdrCnt".split(",")
NOTE = ("Registered providers paid in the quarter for agency-managed participants only. "
        "Location is participant residence. Counts overlap. Do not add them. "
        "No indication of availability today.")
STATE_NAMES = {
    "australian capital territory": "ACT", "new south wales": "NSW", "northern territory": "NT",
    "queensland": "QLD", "south australia": "SA", "tasmania": "TAS", "victoria": "VIC",
    "western australia": "WA",
}


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def state_code(text):
    key = plain(text)
    return STATE_NAMES.get(key, key.upper())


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


def read(url, limit):
    body, _, final = nzfetch.fetch_bytes(url, timeout=25, max_bytes=limit, allowed_hosts={HOST})
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    return body


def releases(page):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"]*\s)?next(?=[\s'"])|next\b)""", page, re.I):
        raise ValueError("Incomplete or paged provider index")
    section, = re.findall(r"<h3>Active providers' data</h3>(.*?)<h3>", page, re.S)
    section = " ".join(html.unescape(section).split())
    current, = re.findall(r"Data current as at: ([^<]+)<", section)
    files = {}
    for link, label in re.findall(r'<a href="([^"]+)"[^>]*>([^<]*)</a>', section):
        if not label.startswith("Active providers data as at "):
            continue
        match = re.fullmatch(r"Active providers data as at (.+) \(CSV ([0-9.]+) ?MB\)", label)
        if not match or not re.fullmatch(r"/media/[0-9]+/download\?attachment", link):
            raise ValueError("Unexpected provider download")
        date = datetime.strptime(match[1], "%d %B %Y").date()
        if date in files or (date.month, date.day) not in {(3, 31), (6, 30), (9, 30), (12, 31)}:
            raise ValueError("Repeated or invalid quarter")
        files[date] = (ROOT + link, float(match[2]) * 1048576)
    if not files or len(files) != section.count("(CSV ") or max(files) != datetime.strptime(current, "%d %B %Y").date():
        raise ValueError("Unverified current release or missing CSV links")
    return files


def counts(data, date, skipped=None):
    if skipped is None:
        skipped = []
    lines = io.StringIO(data.decode("utf-8-sig"))
    if not data.endswith(b"\n") or next(csv.reader(lines, strict=True), None) != HEADER:
        raise ValueError("Incomplete file or changed columns")
    stamp = date.strftime("%d%b%Y").upper()
    rows = {}
    damaged = set()
    conflicts = set()
    unkeyed = 0
    # Each record occupies one physical line. A broken quote must not consume later rows.
    for number, line in enumerate(lines, 2):
        try:
            row = next(csv.reader([line], strict=True))
        except csv.Error:
            row = []
        key = tuple(row[1:6])
        label = f"row {number} ({' / '.join(key)})"
        if len(key) != 5 or any(not v or v.strip() != v or not v.isprintable() for v in key):
            skipped.append(label)
            # Empty lines cannot account for missing detail at a row-boundary cut.
            if line.strip():
                unkeyed += 1
            continue
        if len(row) != 7 or row[0] != stamp or not re.fullmatch("[1-9][0-9]{0,9}", row[-1]):
            skipped.append(label)
            damaged.add(key)
            continue
        value = int(row[-1])
        if key in rows:
            skipped.append(label + " duplicate")
            if rows[key] != value:
                conflicts.add(key)
            continue
        rows[key] = value
    for key in sorted(conflicts):
        skipped.append("conflicting " + " / ".join(key))
        del rows[key]
    damaged.update(conflicts)
    damaged.difference_update(rows)
    national = ("ALL",) * 5
    if national not in rows:
        raise ValueError("Missing national total")
    # Only relax coverage where a rejected row could explain the gap.
    # A row-boundary cut has no rejected row and must still fail.
    for i in range(len(FIELDS)):
        coverage = {}
        missing = set()
        for key, n in rows.items():
            if key[i] != "ALL":
                parent = key[:i] + ("ALL",) + key[i+1:]
                if parent not in rows:
                    if parent not in damaged:
                        missing.add(parent)
                elif rows[parent] < n:
                    raise ValueError("Inconsistent published total")
                coverage[parent] = coverage.get(parent, 0) + n
        affected = {k[:i] + ("ALL",) + k[i+1:] for k in damaged if k[i] != "ALL"}
        gaps = {k for k, n in rows.items() if k[i] == "ALL" and coverage.get(k, 0) < n}
        if len(missing) + len(gaps - affected) > unkeyed:
            raise ValueError("Incomplete detail for a published total")
    return rows


def normal(field, value):
    if field == "state":
        return state_code(value)
    if field == "age":
        value = re.sub(r"^([0-9]+)\s*[-\u2010-\u2015\u2212]\s*([0-9]+)$", r"\1 to \2", value.strip())
    return plain(value)


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    parser.add_argument("--quarter", help="Quarter ending YYYY-MM, default latest release")
    parser.add_argument("--breakdown", choices=FIELDS, help="Show separate published groups for one dimension")
    for field in FIELDS:
        parser.add_argument("--" + field, default="ALL", help="Exact published label, default ALL")
    url = SOURCE
    try:
        args = parser.parse_args(argv)
        if args.quarter is not None and not re.fullmatch(r"[0-9]{4}-(03|06|09|12)", args.quarter):
            raise Invalid("Expected quarter end YYYY-MM")
        if args.breakdown and plain(getattr(args, args.breakdown)) != "all":
            raise Invalid("Cannot filter and break down the same dimension")
        if any(not plain(getattr(args, key)) for key in FIELDS):
            raise Invalid("Supply nonblank filters")
        files = releases(read(SOURCE, 600000).decode("utf-8"))
        today = today or datetime.now(ZoneInfo("Australia/Sydney")).date()
        latest = max(files)
        if latest > today:
            raise ValueError("Future reporting quarter")
        options = {day.isoformat()[:7]: day for day in files}
        if args.quarter and args.quarter not in options:
            raise Invalid("Published quarters include " + ", ".join(sorted(options)))
        day = options.get(args.quarter, latest)
        url, size = files[day]
        raw = read(url, 8000000)
        if not size * 0.90 <= len(raw) <= size * 1.10:
            raise ValueError("CSV size inconsistent with listed size")
        skipped = []
        rows = counts(raw, day, skipped)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(index_url=SOURCE, latest_available=latest.isoformat(), source_rows=len(rows),
                    paging_complete=True, unit="distinct registered providers", warning=NOTE)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_records=skipped)
            meta["warning"] += f" Partial data. Skipped {len(skipped)} records: " + ", ".join(skipped)
        key = []
        for i, field in enumerate(FIELDS):
            choices = {k[i] for k in rows}
            if field == args.breakdown:
                key.append(choices - {"ALL"})
                continue
            term = normal(field, getattr(args, field))
            matches = {v for v in choices if normal(field, v) == term}
            if not matches:
                if skipped:
                    return error_envelope(6, meta["warning"], meta)
                raise Invalid(f"Choose --{field} from " + ", ".join(sorted(choices)))
            key.append(matches)
        results = [dict(zip(FIELDS, labels), quarter_end=day.isoformat(), active_providers=value)
                   for labels, value in rows.items() if all(v in group for v, group in zip(labels, key))]
        if (today - latest).days > 183:
            meta["warning"] += " Latest quarter is over 183 days old. A newer release may exist."
        if not results:
            if skipped:
                return error_envelope(6, meta["warning"], meta)
            return error_envelope(2, "No published row for that combination. Count unknown.", meta)
        return result_envelope(results, dict(meta, total=len(results), returned=len(results)))
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        code, message = 6, f"Could not verify provider data. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        for row in result["results"]:
            print("{active_providers} active providers | quarter ending {quarter_end}".format(**row))
            print(" | ".join(f"{key}={row[key]}" for key in FIELDS))
        print(result["meta"]["warning"])
        print(OWNER, LICENCE, result["meta"]["source_url"], "retrieved", result["meta"]["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
