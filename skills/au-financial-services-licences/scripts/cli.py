#!/usr/bin/env python3
"""Read the weekly ASIC Australian financial services licensee file."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Securities and Investments Commission"
SOURCE = "https://data.gov.au/data/api/3/action/package_show?id=asic-afs-licensee"
PACKAGE = "ab7eddce-84df-4098-bc8f-500d0d9776d1"
RESOURCE = "d98a113d-6b50-40e6-b65f-2612efc877f4"
PREFIX = f"https://data.gov.au/data/dataset/{PACKAGE}/resource/{RESOURCE}/download/"
HOSTS = {"data.gov.au"}
MAX_SIZE = 16_000_000
WARNING = "Weekly snapshot only. Current authorisations and changes since extraction are unknown."
COLUMNS = ["REGISTER_NAME", "AFS_LIC_NUM", "AFS_LIC_NAME", "AFS_LIC_ABN_ACN", "AFS_LIC_START_DT",
           "AFS_LIC_PRE_FSR", "AFS_LIC_ADD_LOCAL", "AFS_LIC_ADD_STATE", "AFS_LIC_ADD_PCODE",
           "AFS_LIC_ADD_COUNTRY", "AFS_LIC_CONDITION"]


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--afsl", help="exact AFS licence number")
    group.add_argument("--identifier", help="published ABN, ACN or ARBN")
    group.add_argument("--name", help="licensee name substring")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--limit", type=int, default=5, help="1–20 rows")
    parser.add_argument("--offset", type=int, default=0, help="rows to skip")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 20 or args.offset < 0:
        raise InvalidInput("Require limit 1–20 and non-negative offset")
    if args.afsl is not None and not re.fullmatch("[0-9]{1,9}", args.afsl):
        raise InvalidInput("Licence number must be 1–9 digits")
    if args.identifier is not None:
        args.identifier = args.identifier.replace(" ", "")
        if not re.fullmatch("[0-9]{9}([0-9]{2})?", args.identifier):
            raise InvalidInput("Published identifier must have 9 or 11 digits")
    if args.name is not None:
        args.name = args.name.strip().casefold()
        if not args.name:
            raise InvalidInput("Enter a licensee name")
    return args


def snapshot(today):
    data = nzfetch.fetch_json(SOURCE, allowed_hosts=HOSTS, timeout=10, max_bytes=500_000)
    if data["success"] is not True or data["result"]["id"] != PACKAGE:
        raise ValueError("unrecognised ASIC dataset")
    package = data["result"]
    entry, = (r for r in package["resources"] if r["id"] == RESOURCE)
    url, size = entry["url"], entry["size"]
    if (entry["format"] != "CSV" or not isinstance(url, str) or not url.startswith(PREFIX)
            or not re.fullmatch(r"afs_lic_[0-9]{6}\.csv", url[len(PREFIX):])
            or type(size) is not int or not 0 < size <= MAX_SIZE):
        raise ValueError("unexpected CSV resource or size")
    stamp = datetime.strptime(entry["description"], "AFS Licensee Dataset extract as at %d/%m/%Y %H:%M")
    if not -1 <= (today - stamp.date()).days <= 10:
        raise ValueError("weekly extract is stale or future-dated")
    if not package["license_title"] or not package["license_url"]:
        raise ValueError("missing data licence")
    body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=20, max_bytes=MAX_SIZE)
    if len(body) != size:
        raise ValueError("download size disagrees with CSV metadata")
    meta = provenance(url, OWNER, licence=package["license_title"], latest_data=stamp.isoformat(timespec="minutes"))
    meta.update(licence_url=package["license_url"], metadata_url=SOURCE, warning=WARNING)
    return body.decode("utf-8-sig"), meta


def parse(text, args, meta):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != COLUMNS:
        raise ValueError("AFS licensee columns changed")
    matches, seen = [], set()
    for fields in reader:
        if len(fields) != len(COLUMNS) or fields[0] != "AFS Licence":
            raise ValueError("unexpected AFS licensee row")
        number, name, identifier, start = fields[1:5]
        if not re.fullmatch("[0-9]{1,9}", number) or number in seen or not name.strip():
            raise ValueError("missing or duplicate licensee details")
        seen.add(number)
        if identifier in ("", "0"):
            identifier = None
        elif not re.fullmatch("[0-9]{9}([0-9]{2})?", identifier):
            raise ValueError("unexpected published organisation identifier")
        issued = datetime.strptime(start, "%d/%m/%Y").date()
        if ((args.afsl and args.afsl != number) or (args.identifier and args.identifier != identifier)
                or (args.name and args.name not in name.casefold())):
            continue
        matches.append(dict(afsl=number, licensee=name, published_identifier=identifier,
                            issued=issued.isoformat(), conditions=fields[-1].strip() or None))
    if not seen:
        raise ValueError("empty AFS licensee file")
    if not matches:
        raise InvalidInput(f"No match in extract {meta['latest_data']}. Licence status unknown.")
    if args.offset >= len(matches):
        raise InvalidInput(f"Offset outside {len(matches)} matches")
    matches.sort(key=lambda r: r["afsl"])
    page = matches[args.offset:args.offset + args.limit]
    end = args.offset + len(page)
    meta.update(source_count=len(seen), total=len(matches), returned=len(page), offset=args.offset,
                partial=len(page) < len(matches), paging_finished=end == len(matches),
                next_offset=end if end < len(matches) else None)
    return result_envelope(page, meta)


def run(argv):
    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        args = query(argv)
        data, meta = snapshot(datetime.now(timezone.utc).date())
        return parse(data, args, meta)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge) as exc:
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, TypeError, csv.Error) as exc:
        return fail(6, f"Cannot verify AFS licensee file: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"ASIC extract {meta['latest_data']} (zone unspecified) · {WARNING}")
        print(f"{meta['returned']} of {meta['total']} matches · offset {meta['offset']} · "
              f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'none'}")
        for r in result["results"]:
            print(f"AFSL {r['afsl']} · {r['licensee']} · issued {r['issued']}")
            print(f"ABN/ACN/ARBN: {r['published_identifier'] or 'unknown'}")
            print(f"Conditions: {r['conditions'] or 'unknown'}")
        print(f"{OWNER} · {meta['licence']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
