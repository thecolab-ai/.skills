#!/usr/bin/env python3
"""Find published ACT Government notifiable invoice payments."""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "ACT Government"
HOST = "www.data.act.gov.au"
BASE = "https://" + HOST
ID = "kzmf-7uhp"
SOURCE = BASE + "/Government-and-Transparency/Notifiable-Invoices-Register/" + ID
API = BASE + "/resource/" + ID + ".json"
VIEW = BASE + "/api/views/" + ID
FIELDS = {"supplier_name": "text", "supplier_abn": "text", "reporting_entity": "text",
          "publish_description": "text", "date_invoice_received": "calendar_date",
          "payment_date": "calendar_date", "payment_amount": "number", "contract_number": "text"}
WARNING = ("Notifiable invoice payments only. Missing fields are unknown. Supplier labels can repeat "
           "descriptions. Published coverage may lag the rows. Verify names and dates against the register.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def options(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--supplier", help="literal part of published supplier name")
    group.add_argument("--abn", help="11 digits, optional spaces")
    group.add_argument("--contract", help="exact published contract number")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        raise InvalidInput("Use --limit 1 to 100 and a nonnegative --offset")
    if args.abn is not None:
        term = args.abn.replace(" ", "")
        if not re.fullmatch("[0-9]{11}", term):
            raise InvalidInput("Supply 11 ABN digits with optional spaces")
        return args, f"replace(supplier_abn,' ','')='{term}'", lambda r: (r["supplier_abn"] or "").replace(" ", "") == term
    supplier = args.supplier is not None
    term = (args.supplier if supplier else args.contract).strip().upper()
    if not 1 <= len(term) <= 150 or not any(c.isalnum() for c in term) or not re.fullmatch(
            r"[A-Z0-9 .&'()/,+#:-]+", term):
        raise InvalidInput("Use a name or reference with letters or digits and no wildcard characters")
    escaped = term.replace("'", "''")
    if supplier:
        return args, f"upper(supplier_name) like '%{escaped}%'", lambda r: term in (r["supplier_name"] or "").upper()
    return args, f"upper(contract_number)='{escaped}'", lambda r: (r["contract_number"] or "").upper() == term


def calendar(value):
    return datetime.strptime(value, "%Y-%m-%dT00:00:00.000").date()


def metadata(view, today):
    columns = {c["fieldName"]: c for c in view["columns"]}
    if (view["id"] != ID or view["name"] != "Notifiable Invoices Register" or view["licenseId"] != "CC_40_BY"
            or len(columns) != len(view["columns"]) or {k: c["dataTypeName"] for k, c in columns.items()} != FIELDS
            or columns["payment_amount"]["format"]["currencyStyle"] != "AUD"):
        raise ValueError("unexpected register, columns, licence or currency")
    coverage = view["metadata"]["custom_fields"]["Data Set Coverage"]
    if coverage["Update Frequency"] != "Monthly":
        raise ValueError("reporting frequency changed")
    dates = columns["payment_date"]["cachedContents"]
    empty = not dates.get("largest") and int(dates["non_null"]) == int(dates["null"]) == 0
    latest = None if empty else calendar(dates["largest"])
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    # Publication is due within 21 days after each month ends.
    month = today.replace(day=1)
    if today.day <= 21:
        month = (month - timedelta(days=1)).replace(day=1)
    expected = (month - timedelta(days=1)).replace(day=1)
    if (latest and latest > today) or updated.date() > today:
        raise ValueError("future payment register")
    return dict(warning=("Register behind monthly schedule. " if min(latest or updated.date(), updated.date()) < expected else "") + WARNING,
                latest_data=latest.isoformat() if latest else None, date_basis="latest payment date in register metadata",
                rows_updated_at=updated.isoformat(), catalogue_coverage=coverage["Temporal Coverage"])


def payment(raw, latest, matches):
    if not isinstance(raw, dict) or set(raw) - (set(FIELDS) | {"row_id"}):
        raise ValueError("unexpected payment fields")
    row = {key: raw.get(key) for key in FIELDS}
    if not isinstance(raw["row_id"], str) or not raw["row_id"]:
        raise ValueError("missing row identifier")
    for key, value in row.items():
        if value is None:
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError("invalid " + key)
        if FIELDS[key] == "calendar_date":
            row[key] = calendar(value).isoformat()
        if key == "payment_amount" and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,2})?", value):
            raise ValueError("invalid AUD amount")
    if (row["payment_date"] or "") > latest or not matches(row):
        raise ValueError("payment outside metadata or filter")
    row["row_id"] = raw["row_id"]
    row["supplier_repeats_description"] = bool(row["supplier_name"] and row["supplier_name"] == row["publish_description"])
    return row


def get(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=2000000, same_page=True))


def run(argv):
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0")
    try:
        args, where, matches = options(argv)
        dates = metadata(get(VIEW), datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta.update(dates)
        time.sleep(1)
        count, = get(API + "?" + urlencode({"$select": "count(*) as total", "$where": where}))
        if not re.fullmatch("[0-9]+", count["total"]):
            raise ValueError("invalid match count")
        total = int(count["total"])
        if total and not dates["latest_data"]:
            raise ValueError("register metadata lists no payments")
        if args.offset and args.offset >= total:
            raise InvalidInput(f"Offset outside {total} matching payments")
        url = API + "?" + urlencode({"$select": "*, :id as row_id", "$where": where,
                                    "$order": "payment_date DESC,:id", "$limit": args.limit, "$offset": args.offset})
        time.sleep(1)
        raw = get(url)
        if not isinstance(raw, list) or len(raw) != min(args.limit, total - args.offset):
            raise ValueError("incomplete page or register changed during query")
        rows = [payment(row, dates["latest_data"], matches) for row in raw]
        if len({r["row_id"] for r in rows}) != len(rows):
            raise ValueError("duplicate row identifiers")
        end = args.offset + len(rows)
        meta = provenance(url, OWNER, licence="CC BY 4.0")
        meta.update(dates, register=SOURCE, currency="AUD", total=total, returned=len(rows), offset=args.offset,
                    next_offset=end if end < total else None, paging_finished=end == total)
        if not rows:
            meta["warning"] += " No matching payments listed. Spending unknown."
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError) as exc:
        return error_envelope(6, f"Cannot verify invoice register: {exc}", meta)


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} · CC BY 4.0 · {meta['returned']} of {meta['total']} · offset {meta['offset']} · "
              f"next {meta['next_offset'] if not meta['paging_finished'] else 'finished'}")
        print(f"Catalogue {meta['catalogue_coverage']} · register latest payment {meta['latest_data'] or 'unknown'}")
        print(meta["warning"])
        for row in payload["results"]:
            r = {key: value if value is not None else "unknown" for key, value in row.items()}
            flag = " (same as description)" if r["supplier_repeats_description"] else ""
            print(f"{r['supplier_name']}{flag} · ABN {r['supplier_abn']} · reporting entity {r['reporting_entity']}")
            print(f"Received {r['date_invoice_received']} · paid {r['payment_date']} · AUD {r['payment_amount']}")
            print(f"Contract {r['contract_number']} · {r['publish_description']}")
        print(f"{SOURCE} retrieved {meta['retrieved_at']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
