#!/usr/bin/env python3
"""Read one month of recorded offences from the current NT Police statistical series."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://data.nt.gov.au"
SEARCH = ROOT + "/api/3/action/package_search?fq=title%3A%22Current%20-%20NT%20Crime%20Statistics%22&rows=2"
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


def month_number(year, month):
    if not 1 <= month <= 12:
        raise ValueError("Invalid calendar month")
    return year * 12 + month - 1


def month_label(number):
    year, month = divmod(number, 12)
    return f"{year:04d}-{month + 1:02d}"


def release(payload):
    result = payload["result"]
    if payload["success"] is not True or result["count"] != 1 or len(result["results"]) != 1:
        raise ValueError("Cannot identify one current NT crime release")
    item = result["results"][0]
    title = item["title"]
    if (item["license_id"] != "cc-by" or not re.fullmatch(r"Current - NT Crime Statistics [A-Za-z]+ \d{4}", title)
            or not re.fullmatch(r"current-nt-crime-statistics-[a-z]+-\d{4}", item["name"])):
        raise ValueError("Changed release title or licence")
    latest = datetime.strptime(title, "Current - NT Crime Statistics %B %Y")
    files = [r for r in item["resources"] if r["format"] == "CSV"]
    if len(files) != 1:
        raise ValueError("Expected one monthly series CSV")
    url, size = files[0]["url"], files[0]["size"]
    if (not re.fullmatch(re.escape(ROOT) + r"/dataset/[0-9a-f-]+/resource/[0-9a-f-]+/download/[\w-]+\.csv", url)
            or type(size) is not int or not 0 < size <= 8000000):
        raise ValueError("Unexpected CSV address or size")
    return dict(title=title, page=ROOT + "/dataset/" + item["name"], url=url, size=size,
                organization=item["organization"]["title"], latest=month_number(latest.year, latest.month))


def read_series(body, info, today, month, region, category):
    if len(body) != info["size"]:
        raise ValueError("CSV byte count differs from the catalogue")
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    if [v.strip() for v in next(reader, [])] != HEADER:
        raise ValueError("Changed NT crime statistics header")
    seen, periods, labels = set(), set(), {}
    totals = defaultdict(Counter)
    stamp = None
    for raw in reader:
        if len(raw) != len(HEADER):
            raise ValueError("Incomplete offence row")
        date, y, m, group, kind, alcohol, dv, area, sa2, count = [s.strip() for s in raw]
        number = month_number(int(y), int(m))
        code = group.partition(" ")[0]
        if (stamp is not None and date != stamp or area not in REGIONS or code not in CODES
                or not kind.startswith(code) or labels.setdefault(code, group) != group
                or (area == "NT Balance") != bool(sa2) or not re.fullmatch("[0-9]+", count)):
            raise ValueError("Unexpected date, region, offence classification or count")
        allowed = {"Yes", "No"} if code == "02" else {"-"}
        if alcohol not in allowed or dv not in allowed:
            raise ValueError("Unexpected assault involvement values")
        key = (number, area, sa2, group, kind, alcohol, dv)
        if key in seen:
            raise ValueError("Duplicate offence cell")
        seen.add(key)
        periods.add((number, area))
        stamp = date
        if number == month and (not region or region == area) and (not category or code == category):
            totals[area, group][kind, alcohol, dv] += int(count)
    expected = {(n, r) for n in range(month_number(2023, 12), info["latest"] + 1) for r in REGIONS}
    if not stamp or periods != expected:
        raise ValueError("Missing or unexpected months or reporting regions")
    as_at = datetime.strptime(stamp, "%d/%m/%Y").date()
    if as_at > today or month_number(as_at.year, as_at.month) < info["latest"]:
        raise ValueError("Invalid police extraction date")
    if not totals:
        raise InputError("No matching rows in this series. Missing counts are unknown.")
    results = []
    for (name, group), cells in sorted(totals.items()):
        details = [dict(offence_type=kind, alcohol_involvement=alcohol, dv_involvement=dv, offences=value)
                   for (kind, alcohol, dv), value in sorted(cells.items())]
        results.append(dict(region=name, category=group, offences=sum(cells.values()), breakdown=details))
    return as_at, len(seen), results


def query(args):
    region = None
    if args.region is not None:
        region = next((r for r in REGIONS if r.casefold() == args.region.strip().casefold()), None)
        if not region:
            raise InputError("Unknown NT reporting region. See --help.")
    if args.month is not None and not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", args.month):
        raise InputError("Expected --month YYYY-MM")
    info = release(nzfetch.fetch_json(SEARCH, max_bytes=300000, **OPTIONS))
    latest = info["latest"]
    month = month_number(*map(int, args.month.split("-"))) if args.month else latest
    if not month_number(2023, 12) <= month <= latest:
        raise InputError(f"Choose a month from 2023-12 through {month_label(latest)}")
    body, _, final = nzfetch.fetch_bytes(info["url"], max_bytes=8000000, **OPTIONS)
    if final != info["url"]:
        raise ValueError("Unexpected download redirect")
    now = datetime.now(ACST)
    stamp, nrows, rows = read_series(body, info, now.date(), month, region, args.category)
    meta = provenance(info["url"], PUBLISHER, licence="Creative Commons Attribution",
                      latest_data=month_label(latest), retrieved_at=now.isoformat())
    credit = f"{info['organization']}, Northern Territory, {info['title']}, sourced {now.date()} ACST, {info['page']}"
    meta.update(attribution=credit, release_url=info["page"], as_at=stamp.isoformat(), month=month_label(month),
                provisional=latest - month < 3, csv_rows=nrows, returned_groups=len(rows), paging_complete=True,
                recorded_offences=sum(r["offences"] for r in rows), note=NOTE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="one of " + ", ".join(REGIONS))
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
        print(f"{meta['month']} · as at {meta['as_at']} · {meta['recorded_offences']} recorded offences in selection")
        print(f"Latest month {meta['latest_data']} · selected month provisional: {meta['provisional']}")
        print(NOTE)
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
