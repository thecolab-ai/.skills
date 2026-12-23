#!/usr/bin/env python3
"""Look up a supplier in Victoria's Fair Jobs Code certificates or applications."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "fjc-vic-gov.my.salesforce-sites.com"
ROOT = "https://fjc-vic-gov.my.salesforce-sites.com/"
ZONE = "Australia/Melbourne"
URLS = {"certificates": ROOT + "downloadCertExport", "applications": ROOT + "downloadApplicationExport"}
COLUMNS = {
    "certificates": ["CertificateNumber", "EntityName", "TradeName", "ABN", "Status", "IssueDate", "ExpiryDate"],
    "applications": ["BusinessName", "TradeName", "ABN", "ApplicationType", "DateReceived", "DateReceivedSort"],
}
CERT = re.compile(r"FJC-[0-9]+-[0-9]+")
ABN = re.compile("[0-9]{11}")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("register", choices=URLS)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="part of business or trading name")
    group.add_argument("--abn", help="11 digits")
    group.add_argument("--certificate", type=str.upper, help="FJC identifier for the certificates register")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.certificate is not None and (args.register != "certificates" or not CERT.fullmatch(args.certificate)):
        raise InputError("Use the full FJC number with certificates")
    if args.name is not None and not args.name.strip():
        raise InputError("Supply a non-blank supplier name")
    if args.abn is not None:
        args.abn = args.abn.replace(" ", "")
        if not ABN.fullmatch(args.abn):
            raise InputError("Supply an 11-digit ABN")
    if not 1 <= args.limit <= 100:
        raise InputError("Limit must be 1 to 100")
    return args


def parse(blob, register, today):
    reader = csv.DictReader(io.StringIO(blob.decode("utf-8-sig"), newline=""), skipinitialspace=True, strict=True)
    if reader.fieldnames != COLUMNS[register]:
        raise ValueError("Unexpected register columns")
    seen = set()
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Incomplete register row")
        row = {k: v.strip() for k, v in row.items()}
        if any(not v for k, v in row.items() if k not in ("TradeName", "ABN")):
            raise ValueError("Missing register detail")
        if register == "certificates":
            number = row["CertificateNumber"]
            if not CERT.fullmatch(number) or number in seen:
                raise ValueError("Missing or repeated certificate number")
            seen.add(number)
            event = datetime.strptime(row["IssueDate"], "%d/%m/%Y").date()
            expiry = datetime.strptime(row["ExpiryDate"], "%d/%m/%Y").date()
            if expiry < event:
                raise ValueError("Expiry precedes issue")
            row.update(IssueDate=event.isoformat(), ExpiryDate=expiry.isoformat())
        else:
            event = datetime.strptime(row["DateReceived"], "%d/%m/%Y").date()
            if row.pop("DateReceivedSort") != event.strftime("%Y/%m/%d"):
                raise ValueError("Inconsistent receipt dates")
            row["DateReceived"] = event.isoformat()
        if event > today:
            raise ValueError("Future issue or receipt date")
        yield event, row


def matches(row, args):
    if args.abn:
        return row["ABN"] == args.abn
    if args.certificate:
        return row["CertificateNumber"] == args.certificate
    term = args.name.strip().casefold()
    return any(term in row.get(k, "").casefold() for k in ("EntityName", "BusinessName", "TradeName"))


def read(argv, today=None):
    meta = provenance(ROOT, "Victorian Department of Jobs, Skills, Industry and Regions", licence="CC BY 4.0")
    try:
        args = arguments(argv)
        register = args.register
        today = today or datetime.now(ZoneInfo(ZONE)).date()
        meta.update(source_url=URLS[register], register=register, time_zone=ZONE)
        blob, _, _ = nzfetch.fetch_bytes(URLS[register], allowed_hosts={HOST}, timeout=25, max_bytes=8_000_000)
        rows = list(parse(blob, register, today))
        if not rows:
            raise ValueError("Register is empty")
        latest = max(day for day, _ in rows)
        found = [row for _, row in rows if matches(row, args)]
        short = sum(not ABN.fullmatch(row["ABN"]) for _, row in rows)
        warnings = ["An application does not establish that a certificate was issued." if register == "applications"
                    else "Check status and expiry together. This listing does not establish eligibility."]
        if short:
            warnings.append(f"{short} register entries lack an 11-digit ABN. An ABN search can miss them.")
        if (today - latest).days > 30:
            warnings.append("Newest register event is over 30 days old. Currency unknown.")
        meta.update(latest_data=latest.isoformat(), date_field="DateReceived" if register == "applications" else "IssueDate",
                    register_rows=len(rows), matched=len(found), returned=min(args.limit, len(found)),
                    paging_complete=True, truncated=len(found) > args.limit, warnings=warnings,
                    coverage="Single CSV export. No independent total or update time supplied.")
        if not found:
            raise InputError("No matching entry in this export. Check the name and register. " + " ".join(warnings))
        return result_envelope(found[:args.limit], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, csv.Error) as exc:
        return error_envelope(6, f"Invalid register export: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['publisher']} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"Latest {meta['date_field']} {meta['latest_data']} | {ZONE} | {meta['coverage']}")
        print(f"{meta['returned']} of {meta['matched']} matches in {meta['register_rows']} {meta['register']}")
        for note in meta["warnings"]:
            print(note)
        for row in data["results"]:
            print(" | ".join(f"{k} {v or 'unknown'}" for k, v in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
