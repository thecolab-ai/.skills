#!/usr/bin/env python3
"""Read records in the weekly ASIC banned and disqualified extracts."""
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
SOURCE = "https://data.gov.au/data/api/3/action/package_show?id=asic-banned-disqualified-"
HOSTS = {"data.gov.au"}
MAX_SIZE = 3_000_000
DATA = {
    "org": ("Organisations", "a5fde808-ba32-4cee-bfcb-fbb3afa56a28", "ced03961-e6f7-4263-895a-0fd1d7996043",
            "ACN NAME TYPE URL START_DT END_DT COMMENT"),
    "per": ("Persons", "e08a07dc-e1e7-4ab9-95c0-a7930d2f6a39", "741da9e3-7e0c-458e-830c-c518698e1788",
            "NAME TYPE DOC_NUM START_DT END_DT ADD_LOCAL ADD_STATE ADD_PCODE ADD_COUNTRY COMMENTS"),
}
WARNING = ("Historical register entries only. Names and document numbers may repeat. "
           "Matches do not establish identity or current status. A blank end is unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def normal(value):
    return " ".join(value.casefold().split())


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--acn", help="nine-digit ACN")
    group.add_argument("--organisation", help="exact organisation name")
    group.add_argument("--person", help="exact published name in SURNAME, GIVEN NAMES order")
    group.add_argument("--document", help="persons register document number, nine digits with optional #")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.acn is not None:
        acn = args.acn.replace(" ", "")
        if not re.fullmatch("[0-9]{9}", acn):
            raise InvalidInput("Use nine ACN digits")
        return "org", "ACN", acn
    if args.document is not None:
        if not re.fullmatch("#?[0-9]{9}", args.document):
            raise InvalidInput("Use nine document digits, retaining leading zeros")
        return "per", "DOC_NUM", "#" + args.document.lstrip("#")
    person = args.person is not None
    name = normal(args.person if person else args.organisation)
    if not any(c.isalpha() for c in name) or (person and "," not in name):
        raise InvalidInput("Provide the full published name, including the comma for persons")
    return "per" if person else "org", "NAME", name


def snapshot(kind, today):
    label, package_id, resource_id, _ = DATA[kind]
    source = SOURCE + kind
    data = nzfetch.fetch_json(source, allowed_hosts=HOSTS, timeout=12, max_bytes=500_000)
    if data["success"] is not True or data["result"]["id"] != package_id:
        raise ValueError("unrecognised ASIC dataset")
    package = data["result"]
    entry, = (r for r in package["resources"] if r["id"] == resource_id)
    url, size = entry["url"], entry["size"]
    prefix = f"https://data.gov.au/data/dataset/{package_id}/resource/{resource_id}/download/"
    if (entry["format"] != "CSV" or not url.startswith(prefix)
            or not re.fullmatch(r"bd_" + kind + r"_[0-9]{6}\.csv", url[len(prefix):])
            or type(size) is not int or not 0 < size <= MAX_SIZE):
        raise ValueError("unexpected CSV resource or size")
    register = "Banned and Disqualified " + label
    stamp = datetime.strptime(entry["description"], register + " extract as at %d/%m/%Y %H:%M")
    if not -1 <= (today - stamp.date()).days <= 10:
        raise ValueError("weekly extract is stale or future-dated")
    if not package["license_title"] or not package["license_url"]:
        raise ValueError("missing data licence")
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=20, max_bytes=MAX_SIZE)
    if final != url or len(body) != size:
        raise ValueError("download disagrees with resource metadata")
    meta = provenance(url, OWNER, licence=package["license_title"], latest_data=stamp.isoformat(timespec="minutes"))
    meta.update(licence_url=package["license_url"], metadata_url=source, register=register, warning=WARNING)
    return body.decode("utf-8-sig"), meta


def entry(row):
    start = datetime.strptime(row["START_DT"], "%d/%m/%Y").date().isoformat()
    end = row["END_DT"] or None
    if end and end != "Permanent banning":
        end = datetime.strptime(end, "%d/%m/%Y").date().isoformat()
    issue = "Source end date precedes start date" if end and end != "Permanent banning" and end < start else None
    return dict(published_name=row["NAME"], acn=row.get("ACN"), document=row.get("DOC_NUM"),
                record_type=row["TYPE"], start_date=start, end_as_listed=end, date_warning=issue,
                comment=row.get("COMMENT") or row.get("COMMENTS") or None)


def lookup(kind, key, value):
    body, meta = snapshot(kind, datetime.now(timezone.utc).date())
    fields = DATA[kind][3].split()
    reader = csv.reader(io.StringIO(body, newline=""), delimiter="\t" if kind == "org" else ",", strict=True)
    if next(reader, None) != ["REGISTER_NAME"] + ["BD_" + kind.upper() + "_" + f for f in fields]:
        raise ValueError("register columns changed")
    rows = []
    count = 0
    for parts in reader:
        if len(parts) != len(fields) + 1 or parts[0] != meta["register"]:
            raise ValueError("damaged row or wrong register")
        row = dict(zip(fields, (v.strip() for v in parts[1:])))
        if (not row["NAME"] or not row["TYPE"] or not row["START_DT"]
                or (kind == "org" and not re.fullmatch("[0-9]{9}", row["ACN"]))
                or (kind == "per" and not re.fullmatch("#[0-9]{9}", row["DOC_NUM"]))):
            raise ValueError("missing or malformed register fields")
        count += 1
        if normal(row[key]) == value:
            rows.append(entry(row))
    if not count:
        raise ValueError("empty register")
    if not rows:
        raise InvalidInput(f"No exact match at {meta['latest_data']}. Check spelling and register. Status unknown.")
    meta.update(source_count=count, total=len(rows), returned=len(rows), paging_finished=True, partial=False)
    return result_envelope(rows, meta)


def run(argv):
    kind = "per" if any(a.split("=")[0] in ("--person", "--document") for a in argv) else "org"

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(SOURCE + kind, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        return lookup(*query(argv))
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge) as exc:
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        return fail(6, f"Cannot verify ASIC register: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"ASIC {meta['register']} · {meta['latest_data']} (zone unspecified) · {meta['total']} matches")
        print(WARNING)
        for row in result["results"]:
            print(f"{row['published_name']} · {row['acn'] or row['document']} · {row['record_type']}")
            print(f"Start {row['start_date']} · end {row['end_as_listed'] or 'unknown'}")
            if row["date_warning"]:
                print(row["date_warning"])
            print(row["comment"] or "Comment unknown")
        print(f"{OWNER} · {meta['licence']} · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
