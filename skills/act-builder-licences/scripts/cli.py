#!/usr/bin/env python3
"""Look up all ACT builder rows for one COLA licence number."""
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
OWNER = "ACT Government"
RESOURCE = "de4w-gbt3"
URL = ROOT + "/d/" + RESOURCE
FIELDS = ("cola_licence_number", "occupation", "description", "class_condition", "expiry_date",
          "class", "endorsement", "licence_status")
NOTE = ("Status and dates are register entries. Identity, current authority for a job and disciplinary "
        "history unknown. Keep all classes, conditions and endorsements. Null means unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def request(path):
    return empty_page.no_error(nzfetch.fetch_json(ROOT + path, allowed_hosts={HOST}, timeout=15, max_bytes=600_000, same_page=True))


def records(number, fields):
    time.sleep(1)
    query = urlencode({"$where": f"occupation='Builder' and cola_licence_number='{number}'",
                       "$select": fields, "$limit": 100})
    rows = request(f"/resource/{RESOURCE}.json?{query}")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("unexpected rows")
    return rows


def check_view(view, now):
    if (view["id"] != RESOURCE or view["name"] != "List of Professionals" or view["licenseId"] != "CC_40_BY"
            or view["attribution"] != OWNER or type(view["rowsUpdatedAt"]) is not int):
        raise ValueError("changed register metadata")
    if not set(FIELDS) <= {c["fieldName"] for c in view["columns"] if c["dataTypeName"] == "text"}:
        raise ValueError("changed register columns")
    stamp = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    if stamp > now:
        raise ValueError(f"register update in future ({stamp.date()})")
    return stamp.isoformat()


def field(value):
    if value is not None and (not isinstance(value, str) or "\ufffd" in value):
        raise ValueError("unexpected field value")
    return (value or "").strip() or None


def parse(rows, number, total):
    if len(rows) != total or not 0 <= total < 100:
        raise ValueError("incomplete or changing record count")
    result = []
    for row in rows:
        if row["cola_licence_number"] != number or row["occupation"] != "Builder":
            raise ValueError("unexpected number or occupation")
        entry = {k: field(row.get(k)) for k in FIELDS}
        if not all(entry[k] for k in ("description", "class", "licence_status")):
            raise ValueError("missing class or status")
        if entry["expiry_date"]:
            entry["expiry_date"] = datetime.strptime(entry["expiry_date"], "%d/%m/%Y").date().isoformat()
        result.append(entry)
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("number", help="numeric ACT COLA licence number")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch("[0-9]{1,16}", args.number):
            raise InvalidInput("supply the numeric ACT licence number")
        view = request(f"/api/views/{RESOURCE}.json")
        now = datetime.now(timezone.utc)
        updated = check_view(view, now)
        count, = records(args.number, "count(*) as total")
        if not isinstance(count["total"], str) or not count["total"].isdecimal():
            raise ValueError("unexpected count")
        total = int(count["total"])
        rows = records(args.number, ",".join(FIELDS))
        result = parse(rows, args.number, total)
        meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=updated)
        meta.update(register=view["name"], total=total, returned=len(result), paging_complete=True,
                    time_zone="Australia/Sydney", warning=NOTE)
        if (now - datetime.fromisoformat(updated)).total_seconds() > 7 * 86400:
            meta["warning"] = "Register over seven days old. " + NOTE
        if not result:
            occupation, = (c["cachedContents"] for c in view["columns"] if c["fieldName"] == "occupation")
            # The portal has served this register with no rows at all while it was refreshed.
            if "Builder" not in [t["item"] for t in (occupation or {}).get("top") or []]:
                raise ValueError("register no longer lists the Builder occupation")
            meta["warning"] += " No Builder rows listed for this number. Licence status unknown."
        return result_envelope(result, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "ACT register unavailable", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify register: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
