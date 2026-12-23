#!/usr/bin/env python3
"""Read historical monthly Australian international airline traffic from BITRE's CSV."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

RESOURCE = "ebcafd83-9514-4f72-a995-fe7ee90cb9da"
INFO = "https://data.gov.au/data/api/3/action/resource_show?id=" + RESOURCE
CSV = ("https://data.gov.au/data/dataset/d9fbffaa-836f-4f52-80e8-324249ff269f/"
       f"resource/{RESOURCE}/download/city_pairs.csv")
PUBLISHER = "Bureau of Infrastructure and Transport Research Economics (BITRE)"
LICENCE = "Creative Commons Attribution 3.0 Australia"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download():
    response = nzfetch.fetch_json(INFO, allowed_hosts={"data.gov.au"}, timeout=10)
    if not isinstance(response, dict) or response.get("success") is not True:
        raise ValueError("Missing CKAN resource metadata")
    info = response.get("result")
    if not isinstance(info, dict) or info.get("url") != CSV or info.get("format") != "CSV":
        raise ValueError("BITRE resource changed")
    body, _, final = nzfetch.fetch_bytes(CSV, allowed_hosts={"data.gov.au"}, timeout=15, max_bytes=20_000_000)
    if final != CSV or len(body) != info.get("size"):
        raise ValueError("CSV URL or byte count differs from catalogue, possibly incomplete")
    return body.decode("utf-8-sig")


HEADER = ("Month,AustralianPort,ForeignPort,Country,Passengers_In,Freight_In_(tonnes),Mail_In_(tonnes),"
          "Passengers_Out,Freight_Out_(tonnes),Mail_Out_(tonnes),Passengers_Total,Freight_Total_(tonnes),"
          "Mail_Total_(tonnes),Year,Month_num").split(",")
FIELDS = [s.lower().replace("_(tonnes)", "_tonnes") for s in HEADER[4:13]]


def period_of(row):
    if (len(row) != len(HEADER) or not all(v.strip() for v in row[1:4])
            or not re.fullmatch(r"[0-9]{4}", row[13]) or not re.fullmatch(r"[0-9]{1,2}", row[14])):
        raise ValueError("Malformed city-pair row")
    first = date(int(row[13]), int(row[14]), 1)
    # Some releases switch from Jan-85 labels to Excel serial dates mid-file.
    labels = (f"{MONTHS[first.month - 1]}-{row[13][-2:]}", str((first - date(1899, 12, 30)).days))
    if row[0] not in labels:
        raise ValueError("Inconsistent month in time series")
    return first.isoformat()[:7]


def parse(text, requested, today):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected international traffic CSV columns")
    latest = ""
    seen = set()
    rows = []
    for row in reader:
        period = period_of(row)
        latest = max(latest, period)
        if period != requested:
            continue
        key = tuple(v.casefold() for v in row[1:4])
        if key in seen:
            raise ValueError("Duplicate city pair in selected month")
        seen.add(key)
        measures = {}
        for field, raw in zip(FIELDS, row[4:13]):
            passengers = field.startswith("passengers")
            if not re.fullmatch(r"[0-9]{1,12}" if passengers else r"[0-9]{1,12}(?:\.[0-9]+)?", raw):
                raise ValueError(f"Unknown or malformed {field}")
            measures[field] = int(raw) if passengers else float(raw)
        for group in ("passengers_{}", "freight_{}_tonnes", "mail_{}_tonnes"):
            inbound, outbound, total = [measures[group.format(d)] for d in ("in", "out", "total")]
            if abs(inbound + outbound - total) > 0.00001:
                raise ValueError("Published inbound and outbound counts disagree with totals")
        rows.append(dict(month=period, australian_port=row[1], foreign_port=row[2], country=row[3], **measures))
    if not latest or latest >= today.strftime("%Y-%m"):
        raise ValueError("Missing or unfinished reporting period")
    if not rows:
        raise InputError(f"No data for {requested}. File ends in {latest}")
    return latest, rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", required=True, metavar="YYYY-MM", help="historical reporting month")
    parser.add_argument("--australian-port", help="published Australian port name")
    parser.add_argument("--foreign-port", help="published overseas port name")
    parser.add_argument("--country", help="country of the overseas port")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"(19|20)[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise InputError("Expected --month YYYY-MM")
    text = download()
    meta = provenance(CSV, PUBLISHER, licence=LICENCE)
    latest, rows = parse(text, args.month, datetime.now(timezone.utc))
    for field in ("australian_port", "foreign_port", "country"):
        value = getattr(args, field)
        if value is not None:
            rows = [r for r in rows if r[field].casefold() == value.strip().casefold()]
    if not rows:
        raise InputError("No matching port pair reported for this month. Traffic unknown.")
    warnings = ["Historical scheduled traffic only. Ports may be connected via intermediate stops."]
    if args.month < "2003-01":
        warnings.append("Before 2003 Qantas used its international network for reporting port pairs.")
    if args.month < "1989-01":
        warnings.append("Mail coverage is partial for 1985–1988.")
    if "2000-07" <= args.month <= "2014-03":
        warnings.append("Carrier reporting gaps or estimates may apply. See BITRE series notes.")
    meta.update(latest_data=latest, total=len(rows), paging_complete=True, warnings=warnings,
                direction="In to Australia, out from Australia", units="passengers and metric tonnes",
                attribution=f"{PUBLISHER}, Australia, International Airlines - Traffic by city pairs, "
                            f"sourced on {meta['retrieved_at'][:10]}, {CSV}")
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (nzfetch.FetchError, ValueError, csv.Error) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        payload = error_envelope(code, message, provenance(CSV, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['attribution']} | retrieved {meta['retrieved_at']} | file ends {meta['latest_data']}")
        print(f"{meta['total']} matches in full CSV. {meta['direction']}.", *meta["warnings"], sep="\n")
        for r in payload["results"]:
            print(f"{r['month']} | {r['australian_port']} / {r['foreign_port']}, {r['country']}")
            for d in ("in", "out", "total"):
                print(f"  {d}: {r[f'passengers_{d}']} passengers, {r[f'freight_{d}_tonnes']} t freight, "
                      f"{r[f'mail_{d}_tonnes']} t mail")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
