#!/usr/bin/env python3
"""Canonical Python CLI for nz-bank-branch-register."""
from __future__ import annotations

import argparse
import json
import re
import csv
from datetime import datetime
import io
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.paymentsnz.co.nz/resources/industry-registers/bank-branch-register/"
PUBLISHER = "Payments NZ"
LICENCE = "Copyright Payments NZ. Personal use only without written permission."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError("Supply only a bank or clearing code, optional --page and --json. See --help.")


CSV_URL = SOURCE_URL + "download/csv/"
OPTIONS = dict(timeout=18, max_bytes=2_000_000, allowed_hosts={"www.paymentsnz.co.nz"})
PAGE_SIZE = 20
COLUMNS = ("Bank_Number Branch_Number National_Clearing_Code BIC Bank_Name Branch_Information City "
           "Physical_Address1 Physical_Address2 Physical_Address3 Physical_Address4 Post_Code Location "
           "Country_Name POB_Number POB_Location1 POB_Location2 POB_Location3 POB_Post_Code POB_Country "
           "STD Phone Fax Retail BIC_Plus_Indicator Latest_Status").split()
NOTE = ("Register entries only. Status and retail codes are as published. Walk-in access, "
        "opening hours, account validity and payment details are unknown.")


def edition(page, today):
    dates = re.findall(r"<h1>Bank Branch Register</h1>\s*<p>\s*([^<]+)</p>", page)
    csv_dates = re.findall(r'<h4>Bank Branch Register</h4>\s*<p>([^<]+)</p>\s*'
                           r'<a\s+class="tile__link"\s+href="download/csv/"', page)
    if "</html>" not in page or len(dates) != 1 or len(csv_dates) != 1:
        raise ValueError("Missing or ambiguous register edition or CSV link")
    published = datetime.strptime(dates[0].strip(), "%d %B %Y").date()
    if (datetime.strptime(csv_dates[0], "%d %b %Y").date() != published
            or not 0 <= (today - published).days <= 62):
        raise ValueError(f"Stale, future or inconsistent monthly register date {published}")
    return published.isoformat()


def parse(body):
    if not body.endswith("\n") or "\ufffd" in body:
        raise ValueError("Incomplete or corrupt bank register")
    reader = csv.reader(io.StringIO(body.removeprefix("\ufeff"), newline=""), strict=True)
    if next(reader, None) != COLUMNS:
        raise ValueError("Changed bank register columns")
    records = {}
    for fields in reader:
        if len(fields) != len(COLUMNS):
            raise ValueError("Incomplete bank register row")
        bank, branch, code = fields[:3]
        if (not re.fullmatch("[0-9]{2}", bank) or not re.fullmatch("[0-9]{4}", branch)
                or code != bank + branch or code in records):
            raise ValueError("Invalid or duplicate national clearing code")
        item = {key.lower(): " ".join(val.split()) or None for key, val in zip(COLUMNS, fields)}
        if not all(item[k] for k in ("bank_name", "branch_information", "latest_status")):
            raise ValueError("Missing bank, branch or source status")
        address = [item[f"physical_address{n}"] for n in range(1, 5)]
        records[code] = dict(bank_number=bank, branch_number=branch, national_clearing_code=code,
                             bank_name=item["bank_name"], branch_information=item["branch_information"],
                             city=item["city"], physical_address=[v for v in address if v] or None,
                             post_code=item["post_code"], location=item["location"], country=item["country_name"],
                             retail=item["retail"], latest_status=item["latest_status"])
    if not records:
        raise ValueError("Empty bank register")
    return records


def lookup(argv):
    parser = ArgumentParser(description="Personal lookup in the Payments NZ Bank Branch Register", allow_abbrev=False)
    parser.add_argument("code", help="two-digit bank number or NN-NNNN clearing code only")
    parser.add_argument("--page", type=int, default=1, help="page of 20 matches")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{2}(?:-?[0-9]{4})?", args.code) or args.page < 1:
            raise InputError("Use NN, NN-NNNN or NNNNNN and a positive page. Never supply account details.")
        code = args.code.replace("-", "")
        published = edition(nzfetch.fetch_text(SOURCE_URL, **OPTIONS), datetime.now(NZ).date())
        records = parse(nzfetch.fetch_text(CSV_URL, **OPTIONS))
        rows = [r for key, r in records.items() if key.startswith(code)]
        start = (args.page - 1) * PAGE_SIZE
        if not rows:
            raise InputError("No matching code in the register. Account and branch details unknown.")
        if start >= len(rows):
            raise InputError("Page outside matching register rows")
        selected = rows[start:start + PAGE_SIZE]
        complete = start + len(selected) == len(rows)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(latest_data=published, timezone="Pacific/Auckland", csv_url=CSV_URL, register_total=len(records),
                    total=len(rows), page=args.page, page_size=PAGE_SIZE, returned=len(selected),
                    next_page=None if complete else args.page + 1, paging_complete=complete, note=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{LICENCE} | Edition {meta['latest_data']} NZ | {SOURCE_URL} retrieved {meta['retrieved_at']}")
        print(f"Page {meta['page']} | {meta['returned']} of {meta['total']} matches | {meta['register_total']} codes")
        print(NOTE)
        for r in data["results"]:
            addr = ", ".join(r["physical_address"] or []) or "address unknown"
            print(f"{r['bank_number']}-{r['branch_number']} | {r['bank_name']} | {r['branch_information']} | "
                  f"{addr} | {r['city'] or 'city unknown'} | {r['post_code'] or 'postcode unknown'} | "
                  f"retail {r['retail'] or 'unknown'} | status {r['latest_status']}")
        print(f"Next page: {meta['next_page']}" if meta["next_page"] else "Last page")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
