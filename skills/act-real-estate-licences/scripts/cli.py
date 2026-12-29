#!/usr/bin/env python3
"""Read recorded terms for an ACT agent licence or assistant registration number."""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
ROOT = f"https://{HOST}"
OWNER = "Access Canberra"
REGISTERS = {
    "agent": ("rggi-3jr9", "Real Estate Licences - Issued after 1 July 2022"),
    "assistant": ("dmhu-fwjg", "Salesperson Registrations - Issues after 1 July 2022"),
}
FIELDS = ["licence_number", "licencetype", "date_of_issue", "date_of_expiry"]
NOTE = ("Current authority and identity unknown. These registers cover the scheme after July 2022 "
        "and can contain earlier dates and repeated rows. Counts are records, not distinct licences. "
        "Null dates are missing, malformed or contradictory.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def request(path):
    return empty_page.no_error(nzfetch.fetch_json(ROOT + path, allowed_hosts={HOST}, timeout=15, max_bytes=600_000, same_page=True))


def records(resource, number, fields):
    time.sleep(1)
    query = urlencode({"$where": f"licence_number='{number}'", "$select": fields, "$limit": 100})
    rows = request(f"/resource/{resource}.json?{query}")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("unexpected rows")
    return rows


def check_view(view, register, columns, now):
    resource, title = REGISTERS[register]
    if (view["id"] != resource or view["name"] != title or view["licenseId"] != "CC_40_BY"
            or view["attribution"] != OWNER or type(view["rowsUpdatedAt"]) is not int):
        raise ValueError("changed register metadata")
    if not set(columns) <= {c["fieldName"] for c in view["columns"] if c["dataTypeName"] == "text"}:
        raise ValueError("changed register columns")
    stamp = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if stamp > now:
        raise ValueError(f"register update in future ({stamp.date()})")
    return stamp.isoformat()


def field(value):
    if value is not None and not isinstance(value, str):
        raise ValueError("unexpected field type")
    return (value or "").strip() or None


def date_field(raw):
    value = field(raw)
    if value and re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
        try:
            return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
        except ValueError:
            pass
    return None


def parse(rows, number, register, total):
    if len(rows) != total or total >= 100:
        raise ValueError("incomplete or changing record count")
    result = []
    for row in rows:
        kind = field(row["licencetype"])
        if row["licence_number"] != number or not kind:
            raise ValueError("unexpected number or missing licence type")
        issue = date_field(row["date_of_issue"])
        expiry = date_field(row["date_of_expiry"])
        if issue and expiry and issue > expiry:
            issue = expiry = None
        record = dict(licence_number=number, licence_type=kind, issue_date=issue, expiry_date=expiry)
        if register == "agent":
            record.update(organisation_type=field(row["organisation_type"]),
                          licence_class=field(row.get("licence_class")))
        result.append(record)
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("number", help="eight-digit number")
    parser.add_argument("--register", choices=REGISTERS, default="agent")
    parser.add_argument("--json", action="store_true")
    meta = provenance(ROOT, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        register = args.register
        resource, title = REGISTERS[register]
        url = f"{ROOT}/d/{resource}"
        meta = provenance(url, OWNER, licence="CC BY 4.0")
        if not re.fullmatch("[0-9]{8}", args.number):
            raise InvalidInput("supply an eight-digit ACT number")
        columns = FIELDS + (["organisation_type", "licence_class"] if register == "agent" else [])
        view = request(f"/api/views/{resource}.json")
        now = datetime.now(timezone.utc)
        updated = check_view(view, register, columns, now)
        count, = records(resource, args.number, "count(*) as total")
        if not isinstance(count["total"], str) or not count["total"].isdecimal():
            raise ValueError("unexpected count")
        total = int(count["total"])
        rows = records(resource, args.number, ",".join(columns))
        result = parse(rows, args.number, register, total)
        meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=updated)
        meta.update(register=title, total=total, returned=len(result), paging_complete=True,
                    time_zone="Australia/Sydney", warning=NOTE)
        if (now - datetime.fromisoformat(updated)).total_seconds() > 7 * 86400:
            meta["warning"] = "Register over seven days old. " + NOTE
        if not result:
            meta["warning"] += " No rows listed for this number in this register. Registration unknown."
        return result_envelope(result, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "Access Canberra register unavailable", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
