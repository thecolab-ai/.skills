#!/usr/bin/env python3
"""Look up a NSW CDC number or page through CDC lodgements over inclusive dates."""
import argparse
import html
import json
import math
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineCDC"
OWNER = "NSW Department of Planning, Housing and Infrastructure"
WARNING = ("Portal records may lag or be incomplete, especially before July 2021. "
           "Acceptance alone does not establish approval. Current validity unknown.")


class FilterMismatch(ValueError):
    """A conflicting record calls the whole page's filters into question."""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def unique_fields(pairs):
    # A later duplicate could silently replace real records with an empty list.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect, cannot verify requested data")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def calendar_day(text):
    day = date.fromisoformat(text)
    if day.isoformat() != text:
        raise ValueError("expected YYYY-MM-DD")
    return day


def arguments(argv, today):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--cdc", help="exact portal CDC number instead of dates")
    p.add_argument("--from", type=calendar_day, dest="start", metavar="YYYY-MM-DD")
    p.add_argument("--to", type=calendar_day, dest="end", metavar="YYYY-MM-DD")
    p.add_argument("--council", help="full portal name, e.g. Penrith City Council (default statewide)")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=20, help="1–100 per page")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.cdc is not None:
        number = re.fullmatch("cdc ([0-9]{1,12})", plain(args.cdc))
        if not number:
            p.error("expected a CDC number, e.g. CDC-293591")
        if args.start or args.end or args.council is not None or args.page != 1 or args.size != 20:
            p.error("use --cdc alone or with --json")
        return {"PlanningPortalApplicationNumber": ["CDC-" + number[1]]}, 1, 1
    if not args.start or not args.end:
        p.error("use --cdc or both --from and --to")
    if not date(2019, 1, 1) <= args.start <= args.end <= today or (args.end - args.start).days >= 31:
        p.error("use 1–31 days between 2019-01-01 and today in Sydney")
    if not (1 <= args.size <= 100 and 1 <= args.page <= 100000):
        p.error("size must be 1–100 and page 1–100000")
    filters = {"LodgementDateFrom": args.start.isoformat(), "LodgementDateTo": args.end.isoformat()}
    if args.council is not None:
        if len(args.council) > 150 or not plain(args.council):
            p.error("expected a full portal council name")
        # CouncilName is a list of exact portal spellings. Keep hyphenated
        # names and also try the spaced equivalent in the same request.
        name = " ".join(args.council.split())
        parts = re.split("[-\u2010-\u2015\u2212]", name)
        variants = [name] if name.isascii() and name.isprintable() else []
        if len(parts) > 1:
            variants.append("-".join(plain(part) for part in parts))
        if not variants or plain(name) != variants[0].casefold():
            variants.append(plain(name))
        # A spaced query also has to find names such as Canterbury-Bankstown.
        # Keep the council suffix intact and bound the size of the header.
        stem = re.sub(r" (?:(?:city|shire) )?council$", "", plain(name))
        suffix = plain(name)[len(stem):]
        if 1 <= stem.count(" ") <= 6:
            for gap in re.finditer(" ", stem):
                variants.append(stem[:gap.start()] + "-" + stem[gap.end():] + suffix)
            variants.append(stem.replace(" ", "-") + suffix)
        filters["CouncilName"] = list(dict.fromkeys(variants))
    return filters, args.page, args.size


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("invalid application text")
    return value.strip()


def labels(row, field):
    values = row.get(field)
    if values is None:
        return None
    if not isinstance(values, list):
        raise ValueError(f"invalid {field}")
    return [text(item[field]) for item in values] or None


def count(row, key):
    value = row.get(key)
    if value is not None and type(value) is not int:
        raise ValueError(f"invalid {key}")
    return value


def record(row, filters, today):
    cdc = text(row["PlanningPortalApplicationNumber"])
    if not re.fullmatch("CDC-[0-9]+", cdc):
        raise ValueError("invalid CDC identifier")
    if filters.get("PlanningPortalApplicationNumber", [cdc]) != [cdc]:
        raise FilterMismatch("unexpected CDC identifier")
    council = text(row["Council"]["CouncilName"])
    if "CouncilName" in filters and plain(council) != plain(filters["CouncilName"][0]):
        raise FilterMismatch("portal returned another council")
    lodged = text(row["LodgementDate"])
    day = datetime.fromisoformat(lodged).date()
    if "LodgementDateFrom" in filters and not filters["LodgementDateFrom"] <= day.isoformat() <= filters["LodgementDateTo"]:
        raise FilterMismatch("lodgement outside requested dates")
    if "T" not in lodged or day > today:
        raise ValueError("invalid lodgement time")
    updated = text(row["DateLastUpdated"])
    if "T" not in updated or not day <= datetime.fromisoformat(updated).date() <= today + timedelta(days=1):
        raise ValueError("invalid DateLastUpdated")
    determination = row.get("DeterminationDate")
    if determination is not None:
        calendar_day(determination)
    cost = row.get("CostOfDevelopment")
    if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost)):
        raise ValueError("invalid CostOfDevelopment")
    if not isinstance(row["Location"], list):
        raise ValueError("expected locations")
    suburbs = [text(loc["Suburb"]) for loc in row["Location"] if loc.get("Suburb") is not None]
    return dict(cdc=cdc, council=council, suburbs=list(dict.fromkeys(suburbs)), lodged=lodged,
                application_type=text(row["ApplicationType"]), application_status=text(row["ApplicationStatus"]),
                determination_date=determination, building_classes=labels(row, "BuildingCodeClass"),
                development_types=labels(row, "DevelopmentType"), cost_aud=cost,
                storeys=count(row, "NumberOfStoreys"), new_dwellings=count(row, "NumberOfNewDwellings"),
                existing_dwellings=count(row, "NumberOfPreExistDwellings"),
                demolition_dwellings=count(row, "NumberOfDemolitionDwellings"), last_updated=updated)


def parse(data, filters, page, size, today):
    if set(data) - {"PageNumber", "PageSize", "TotalCount", "TotalPages", "Application"}:
        raise ValueError("Unexpected portal page fields")
    for key in ("PageNumber", "PageSize", "TotalCount", "TotalPages"):
        if type(data[key]) is not int or data[key] < 0:
            raise ValueError(f"invalid {key}")
    total, pages = data["TotalCount"], data["TotalPages"]
    if data["PageNumber"] != page or data["PageSize"] != size or pages != (total + size - 1) // size:
        raise ValueError("inconsistent page metadata")
    if "PlanningPortalApplicationNumber" in filters and total > 1:
        raise ValueError("ambiguous CDC reference")
    if total == 0:
        # The portal may omit Application. Also support the explicit empty list.
        if page != 1 or data.get("Application", []) != []:
            raise ValueError("Unrecognised zero-count application page")
        return [], dict(total_count=0, total_pages=0, page=page, page_size=size, returned=0,
                        partial=False, paging_finished=True, next_page=None, filters=filters, latest_data=None,
                        warning="No applications listed. Approval status unknown. " + WARNING)
    if page > pages:
        raise InvalidInput(f"requested page exceeds {pages} pages")
    rows = data["Application"]
    if not isinstance(rows, list) or len(rows) != min(size, total - (page - 1) * size):
        raise ValueError("incomplete application page")
    records, skipped, unreadable = [], [], []
    seen = set()
    for index, row in enumerate(rows, 1):
        ref = row.get("PlanningPortalApplicationNumber") if isinstance(row, dict) else None
        if isinstance(ref, str) and re.fullmatch("CDC-[0-9]+", ref.strip()):
            ref = ref.strip()
            if ref in seen:
                raise ValueError("repeated portal number on page")
            seen.add(ref)
        else:
            ref = f"row {index}"
        try:
            result = record(row, filters, today)
        except FilterMismatch:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            skipped.append(ref)
            continue
        # Supplemental fields must not hide a readable application status.
        for field, key in (("SubmissionDate", "submission_date"), ("CDCAcceptedDisplay", "acceptance_label")):
            value = row.get(field)
            if value is not None:
                try:
                    value = calendar_day(value).isoformat() if field == "SubmissionDate" else text(value)
                except (TypeError, ValueError):
                    unreadable.append(f"{ref} {field}")
                    value = None
            result[key] = value
        records.append(result)
    if not records:
        raise ValueError("No readable applications on page: " + ", ".join(skipped))
    warning = WARNING
    if skipped:
        warning += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
    if unreadable:
        warning += " Unreadable fields: " + ", ".join(unreadable) + "."
    return records, dict(total_count=total, total_pages=pages, page=page, page_size=size,
                         returned=len(records), partial=pages > 1 or bool(skipped or unreadable), paging_finished=page == pages,
                         skipped_count=len(skipped), skipped=skipped,
                         unreadable_fields=unreadable,
                         next_page=page + 1 if page < pages else None, filters=filters,
                         latest_data=max((r["last_updated"] for r in records), key=datetime.fromisoformat),
                         warning=warning)


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"Page {meta['page']} of {meta['total_pages']} | {len(rows)} of {meta['total_count']} records")
    for row in rows:
        cost = 'unknown' if row['cost_aud'] is None else f"AUD {row['cost_aud']:,}"
        print(f"{row['cdc']} | {row['council']} | {', '.join(row['suburbs']) or 'suburb unknown'}\n"
              f"  {row['application_type']} | {row['application_status']} | "
              f"determination date {row['determination_date'] or 'unknown'}\n"
              f"  Submitted {row['submission_date'] or 'unknown'} | acceptance label {row['acceptance_label'] or 'unknown'}\n"
              f"  Lodged {row['lodged']} | updated {row['last_updated']} (zones unspecified)\n"
              f"  {', '.join(row['development_types'] or []) or 'type unknown'} | cost {cost}\n"
              f"  Building classes {', '.join(row['building_classes'] or []) or 'unknown'}")
        print("  " + " | ".join(f"{key.replace('_', ' ')} {row[key] if row[key] is not None else 'unknown'}"
                               for key in ("storeys", "existing_dwellings", "new_dwellings", "demolition_dwellings")))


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
        data = fetch_json(URL, headers=headers, allowed_hosts=["api.apps1.nsw.gov.au"],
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
