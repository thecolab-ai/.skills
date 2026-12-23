#!/usr/bin/env python3
"""Read surveyed domestic return fares from BITRE."""
import argparse
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Bureau of Infrastructure and Transport Research Economics"
ROOT = "https://www.bitre.gov.au"
URL = ROOT + "/resource/aviation/domestic-airfares"
METHOD = ROOT + "/airfares-collection-methodology"
FIELDS = "Year Month YearMonth Port1 Port2 Route $Value $Real".split()
NOTE = ("Historical survey of cheapest return fares in nominal AUD including taxes and carrier charges, "
        "excluding baggage surcharges. Selected routes only. Coverage varies and completeness is unknown. "
        "Holidays may affect observations. Actual purchase prices and current availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def release(page, today):
    if ("</html>" not in page or re.search(r"""rel=['"]next""", page, re.I)
            or "Cheapest available return fares from January 2010" not in page):
        raise ValueError("Incomplete or changed survey page")
    stamp, = re.findall(r"<span>Release date</span>\s*<strong>([^<]+)</strong>", page)
    released = datetime.strptime(stamp, "%d %B %Y").date()
    (path, label), = re.findall(
        r'href="(/sites/default/files/documents/Fares%20for%20BI%20[A-Za-z]+%20[0-9]{4}\.csv)" '
        r'type="text/csv">Fares for BI ([A-Za-z]+ [0-9]{4})\.csv</a>', page)
    period = datetime.strptime(label, "%B %Y").date()
    if (not unquote(path).endswith("/Fares for BI " + label + ".csv")
            or released > today or period > released or period.year < 2010):
        raise ValueError("Conflicting release date or CSV name")
    return ROOT + path, released.isoformat(), period.isoformat()[:7]


def parse(text, end, month):
    if not text.endswith("\n") or "\ufffd" in text:
        raise ValueError("Possibly truncated fares CSV")
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if reader.fieldnames != FIELDS:
        raise ValueError("Changed fare columns")
    seen = set()
    last = ""
    months = set()
    selected = []
    for r in reader:
        if None in r or None in r.values():
            raise ValueError("Incomplete fare row")
        key = datetime(int(r["Year"]), int(r["Month"]), 1).isoformat()[:7]
        if r["YearMonth"] != key.replace("-", "") or key < last or key < "2010-01" or key > end:
            raise ValueError("Inconsistent survey month")
        a, b = r["Port1"], r["Port2"]
        pair = frozenset([a.casefold(), b.casefold()])
        if (len(pair) != 2 or not all(re.fullmatch(r"[A-Za-z]+(?:[ '-][A-Za-z]+)*", p) for p in (a, b))
                or r["Route"] != f"{a} - {b}" or (key, pair) in seen):
            raise ValueError("Unknown format or duplicate route")
        if (not re.fullmatch(r"[1-9][0-9]*(?:\.[0-9]{1,2})?", r["$Value"])
                or not re.fullmatch(r"[1-9][0-9]*(?:\.[0-9]+)?", r["$Real"])):
            raise ValueError("Missing or invalid fare")
        seen.add((key, pair))
        months.add(key)
        last = key
        if key == month:
            selected.append(dict(survey_month=key, port1=a, port2=b, route=r["Route"], return_fare_aud=r["$Value"]))
    if last != end or len(months) != 12*(int(end[:4])-2010)+int(end[-2:]):
        raise ValueError("Missing survey month or stale download")
    return selected


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", required=True, help="YYYY-MM")
    parser.add_argument("--city", required=True, type=str.strip, help="exact port name in either position")
    parser.add_argument("--other-city", type=str.strip)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if (not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month) or not args.city or args.other_city == ""
            or args.city.casefold() == (args.other_city or "").casefold()):
        raise Invalid("Use YYYY-MM and one or two distinct city names")
    opts = dict(allowed_hosts={"www.bitre.gov.au"}, timeout=16)
    page = nzfetch.fetch_text(URL, max_bytes=500_000, **opts)
    link, released, end = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
    if not "2010-01" <= args.month <= end:
        raise Invalid(f"Available survey period: 2010-01 to {end}")
    text = nzfetch.fetch_text(link, max_bytes=2_000_000, encoding="utf-8-sig", **opts)
    monthly = parse(text, end, args.month)
    wanted = {v.casefold() for v in (args.city, args.other_city) if v}
    rows = [r for r in monthly if wanted <= {r["port1"].casefold(), r["port2"].casefold()}]
    if not rows:
        raise Invalid("No matching route in this survey month. Fare unknown.")
    meta = provenance(link, OWNER, latest_data=end)
    meta.update(publication_url=URL, methodology=METHOD, release_date=released,
                attribution="© Commonwealth of Australia", survey_month=args.month,
                total=len(rows), returned=len(rows), month_routes=len(monthly),
                paging_complete=True, warning=NOTE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = run(argv)
    except (ValueError, OverflowError, csv.Error, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify BITRE fare data: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australian time zone data"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"BITRE | {meta['attribution']} | {meta['source_url']}")
        print(f"Released {meta['release_date']} through {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"Survey {meta['survey_month']} | all {meta['total']} matches across {meta['month_routes']} routes")
        print(NOTE)
        for r in data["results"]:
            print(f"{r['route']} | AUD {r['return_fare_aud']} return")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
