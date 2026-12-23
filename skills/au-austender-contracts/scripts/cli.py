#!/usr/bin/env python3
"""Look up an Australian Government contract notice and its amendment releases."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Government Department of Finance"
HOST = "api.tenders.gov.au"
SOURCE = "https://" + HOST + "/ocds/findById/"
CREDIT = "AusTender, Australian Government Department of Finance (CC BY 3.0 AU with exceptions)"
NOTE = "Values are AUD contract snapshots. Do not add them or treat them as payments."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def notice_number(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("cn", help="Base notice number, e.g. CN4128968")
    parser.add_argument("--json", action="store_true")
    cn = parser.parse_args(argv).cn.upper()
    if not re.fullmatch("CN[0-9]{1,10}", cn):
        raise InvalidInput("Use the base CN number without an amendment suffix")
    return cn


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("missing or invalid text")
    return value.strip()


def stamp(value):
    return datetime.strptime(text(value), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def supplier_info(party, supplier):
    if text(party["name"]) != text(supplier["name"]) or party["id"] != supplier["id"]:
        raise ValueError("award supplier mismatch")
    abns = [i["id"] for i in party.get("additionalIdentifiers", []) if i["scheme"] == "AU-ABN"]
    abn = abns[0] if abns else None
    if len(abns) > 1 or (abn and not re.fullmatch("[0-9]{11}", abn)):
        raise ValueError("unrecognised ABN field")
    return text(party["name"]), abn or None


def release(record, cn, base_id):
    contract, = record["contracts"]
    award, = record["awards"]
    if contract["id"] != cn or text(award["id"]) != contract["awardID"]:
        raise ValueError("wrong contract or award reference")
    agency, = [text(p["name"]) for p in record["parties"] if "procuringEntity" in p["roles"]]
    party, = [p for p in record["parties"] if "supplier" in p["roles"]]
    supplier, = award["suppliers"]
    name, abn = supplier_info(party, supplier)
    sequence = 0
    version = cn
    if record["tag"] == ["contractAmendment"]:
        amendment, = contract["amendments"]
        version = text(amendment["id"])
        if (not re.fullmatch(cn + r"-A[1-9][0-9]*", version)
                or amendment["amendsReleaseID"] != base_id or amendment["releaseID"] != record["id"]):
            raise ValueError("broken amendment reference")
        sequence = int(version.split("-A")[1])
    elif record["tag"] != ["contract"] or contract.get("amendments"):
        raise ValueError("unrecognised release")
    value = contract["value"]
    amount = text(value["amount"])
    if value["currency"] != "AUD" or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount):
        raise ValueError("invalid AUD contract amount")
    period = contract["period"]
    start, end = stamp(period["startDate"]), stamp(period["endDate"])
    if end < start:
        raise ValueError("reversed contract period")
    zone = ZoneInfo("Australia/Sydney")
    return dict(cn=cn, version=version, amendment_number=sequence, released_at=record["date"],
                agency=agency, supplier=name, supplier_abn=abn, description=text(contract["description"]),
                start_act=start.astimezone(zone).date().isoformat(),
                end_act=end.astimezone(zone).date().isoformat(),
                amount=amount, currency="AUD")


def lookup(cn):
    url = SOURCE + cn
    package = nzfetch.fetch_json(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=15)
    if (package["uri"] != url or package["publisher"]["name"] != "Department of Finance"
            or package["version"] != "1.1" or package.get("links", {}).get("next")):
        raise ValueError("wrong package or unexpected pagination")
    records = package["releases"]
    base, = [r for r in records if r["tag"] == ["contract"]]
    if (len({text(r["id"]) for r in records}) != len(records)
            or len({text(r["ocid"]) for r in records}) != 1):
        raise ValueError("duplicate or unrelated releases")
    rows = [release(r, cn, base["id"]) for r in records]
    rows.sort(key=lambda r: r["amendment_number"])
    if [r["amendment_number"] for r in rows] != list(range(len(records))):
        raise ValueError("missing or duplicate amendment")
    # Earlier releases also mark the contract active. Only the final award carries this marker.
    marked = [r for r in records if r["awards"][0].get("status") == "active"]
    if len(marked) != 1 or release(marked[0], cn, base["id"]) != rows[-1]:
        raise ValueError("cannot identify the final award release")
    dates = [stamp(r["released_at"]) for r in rows]
    if (stamp(package["publishedDate"]) != dates[0] or dates != sorted(dates)
            or dates[-1] > datetime.now(timezone.utc)):
        raise ValueError("inconsistent release dates")
    meta = provenance(url, OWNER, licence="CC BY 3.0 AU with exceptions", latest_data=rows[-1]["released_at"])
    meta.update(total=len(rows), returned=len(rows), paging_finished=True, partial=False,
                published_at=package["publishedDate"], period_zone="Australia/Sydney (ACT local time)",
                attribution=CREDIT, warning=NOTE)
    return result_envelope(rows, meta)


def run(argv):
    url = SOURCE

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        cn = notice_number(argv)
        url += cn
        return lookup(cn)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.FetchError as exc:
        if exc.status in (400, 404) and not exc.limited:
            return fail(2, f"AusTender rejected the CN lookup (HTTP {exc.status}). Check the base CN and coverage.")
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return fail(6, f"Cannot verify AusTender notice: {exc}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{CREDIT} · {meta['total']} release(s)\n{NOTE}")
        for row in result["results"]:
            print(f"\n{row['version']} · released {row['released_at']} · AUD {row['amount']}")
            print(f"{row['agency']} · {row['supplier']} · ABN {row['supplier_abn'] or 'unknown'}")
            print(f"{row['description']} · {row['start_act']} to {row['end_act']} (ACT)")
        print(f"Retrieved {meta['retrieved_at']} · {meta['source_url']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
