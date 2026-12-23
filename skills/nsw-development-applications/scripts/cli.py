#!/usr/bin/env python3
"""Read one page of NSW Planning Portal lodgements (inclusive calendar dates)."""
import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineDA"
OWNER = "NSW Department of Planning, Housing and Infrastructure"
WARNING = ("Portal records may lag or be incomplete, especially before July 2021. "
           "Reported application status does not establish approval.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def calendar_day(text):
    day = date.fromisoformat(text)
    if day.isoformat() != text:
        raise ValueError("expected YYYY-MM-DD")
    return day


def arguments(argv, today):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--from", type=calendar_day, required=True, dest="start", metavar="YYYY-MM-DD")
    p.add_argument("--to", type=calendar_day, required=True, dest="end", metavar="YYYY-MM-DD")
    p.add_argument("--council", help="full portal name, e.g. Penrith City Council (default statewide)")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=20, help="1–100 per page")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not date(2019, 1, 1) <= args.start <= args.end <= today or (args.end - args.start).days >= 31:
        p.error("use 1–31 days between 2019-01-01 and today in Sydney")
    if not (1 <= args.size <= 100 and 1 <= args.page <= 100000):
        p.error("size must be 1–100 and page 1–100000")
    filters = {"LodgementDateFrom": args.start.isoformat(), "LodgementDateTo": args.end.isoformat()}
    if args.council is not None:
        if not args.council.strip() or len(args.council) > 150 or not args.council.isprintable():
            p.error("expected a full portal council name")
        filters["CouncilName"] = [args.council.strip()]
    return filters, args.page, args.size


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("invalid application text")
    return value.strip()


def record(row, filters, today):
    council = text(row["Council"]["CouncilName"])
    if "CouncilName" in filters and council.casefold() != filters["CouncilName"][0].casefold():
        raise ValueError("portal returned another council")
    day = calendar_day(row["LodgementDate"])
    if not filters["LodgementDateFrom"] <= day.isoformat() <= filters["LodgementDateTo"]:
        raise ValueError("lodgement outside requested dates")
    updated = text(row["DateLastUpdated"])
    if "T" not in updated or datetime.fromisoformat(updated).date() > today + timedelta(days=1):
        raise ValueError("invalid DateLastUpdated")
    determination = row.get("DeterminationDate")
    if determination is not None:
        calendar_day(determination)
    cost, dwellings = row.get("CostOfDevelopment"), row.get("NumberOfNewDwellings")
    if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost)):
        raise ValueError("invalid CostOfDevelopment")
    if dwellings is not None and type(dwellings) is not int:
        raise ValueError("invalid NumberOfNewDwellings")
    locations, kinds = row["Location"], row["DevelopmentType"]
    if not isinstance(locations, list) or not isinstance(kinds, list):
        raise ValueError("expected lists of locations and development types")
    suburbs = [text(loc["Suburb"]) for loc in locations if loc.get("Suburb") is not None]
    return dict(pan=text(row["PlanningPortalApplicationNumber"]), council=council,
                council_reference=text(row["CouncilApplicationNumber"]),
                lodged=day.isoformat(), application_type=text(row["ApplicationType"]),
                application_status=text(row["ApplicationStatus"]), determination_date=determination,
                suburbs=list(dict.fromkeys(suburbs)), cost_aud=cost, new_dwellings=dwellings,
                development_types=[text(k["DevelopmentType"]) for k in kinds], last_updated=updated)


def parse(data, filters, page, size, today):
    for key in ("PageNumber", "PageSize", "TotalCount", "TotalPages"):
        if type(data[key]) is not int or data[key] < 0:
            raise ValueError(f"invalid {key}")
    total, pages = data["TotalCount"], data["TotalPages"]
    if data["PageNumber"] != page or data["PageSize"] != size or pages != (total + size - 1) // size:
        raise ValueError("inconsistent page metadata")
    if total == 0:
        raise InvalidInput("no matching records reported, check council spelling and dates or reporting delay")
    if page > pages:
        raise InvalidInput(f"requested page exceeds {pages} pages")
    rows = data["Application"]
    if not isinstance(rows, list) or len(rows) != min(size, total - (page - 1) * size):
        raise ValueError("incomplete application page")
    records = [record(row, filters, today) for row in rows]
    if len({r["pan"] for r in records}) != len(records):
        raise ValueError("repeated portal number on page")
    return records, dict(total_count=total, total_pages=pages, page=page, page_size=size,
                         returned=len(records), partial=pages > 1, paging_finished=page == pages,
                         next_page=page + 1 if page < pages else None, filters=filters,
                         latest_data=max((r["last_updated"] for r in records), key=datetime.fromisoformat),
                         warning=WARNING)


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | {WARNING}")
    print(f"Page {meta['page']} of {meta['total_pages']} | {len(rows)} of {meta['total_count']} records")
    for row in rows:
        cost = 'unknown' if row['cost_aud'] is None else f"AUD {row['cost_aud']:,}"
        homes = row['new_dwellings'] if row['new_dwellings'] is not None else 'unknown'
        print(f"{row['pan']} | {row['council']} {row['council_reference']} | "
              f"{', '.join(row['suburbs']) or 'suburb unknown'}\n"
              f"  {row['application_type']} lodged {row['lodged']} | {row['application_status']} | "
              f"determination date {row['determination_date'] or 'unknown'}\n"
              f"  {', '.join(row['development_types']) or 'type unknown'} | cost {cost} | "
              f"new dwellings {homes} | updated {row['last_updated']} (zone unspecified)")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        try:
            today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        except ZoneInfoNotFoundError:
            today = datetime.now(timezone.utc).date()
        filters, page, size = arguments(argv, today)
        headers = {"PageNumber": str(page), "PageSize": str(size),
                   "filters": json.dumps({"filters": filters})}
        data = nzfetch.fetch_json(URL, headers=headers, allowed_hosts=["api.apps1.nsw.gov.au"],
                                  timeout=20, max_bytes=2000000)
        rows, paging = parse(data, filters, page, size, today)
    except (InvalidInput, nzfetch.FetchError, KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid portal data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence="Creative Commons Attribution")
    meta.update(paging)
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
