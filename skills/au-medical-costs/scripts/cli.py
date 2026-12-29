#!/usr/bin/env python3
"""Read historical national and state figures for one Medical Costs Finder service ID."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "medicalcostsfinder.health.gov.au"
BASE = "https://" + HOST
OWNER = "Australian Government Department of Health, Disability and Ageing"
CREDIT = "© Commonwealth of Australia. Non-commercial personal or internal use only. Retain all notices."
STATES = ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT")
NOTE = ("Historical, rounded AUD medians for cases with out-of-pocket costs. The percentage covers "
        "the wider group. Data may be incomplete. Guide only, no quote or diagnosis.")
IH = ("In hospital. Privately insured private hospital patients. Professional fees only, "
      "excluding hospital payments such as excess and co-payments.")
OH = "Out of hospital. Medicare claims for services without admission, all reporting providers."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def amount(value, limit=None):
    if type(value) is int and value >= 0 and (limit is None or value <= limit):
        return value
    return None


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field in service response")
    return fields


def national_percentiles(row):
    """Patient payments for the national aggregate only, when published."""
    if "oop10Percentile" not in row and "oop90Percentile" not in row:
        return {}
    low = amount(row.get("oop10Percentile"))
    high = amount(row.get("oop90Percentile"))
    median = amount(row.get("oop50Percentile"))
    if low is not None and high is not None and low > high:
        return dict(p10=None, p90=None)
    if median is not None:
        if low is not None and low > median:
            low = None
        if high is not None and high < median:
            high = None
    return dict(p10=low, p90=high)


def parse(payload, code):
    service = payload["data"]["Service"]
    if not isinstance(service, dict) or service.get("id") != code or payload.get("errors"):
        raise ValueError("Unverified service response")
    name = service.get("name")
    if (name == "N/A" and set(payload) == {"data"} and set(payload["data"]) == {"Service"}
            and service.get("__typename") == "Service" and service.get("serviceId") == ""
            and service.get("description") == "" and service["anaesthesiaFee"] is None
            and service.get("aggregateItems") == {"__typename": "RelatedMbsItems", "inHospital": [], "outHospital": {}}
            and service.get("hasSpecialistFees") is False and service.get("hasSpecialistServices") is False
            and service.get("hasInHospitalAggregateFees") is False
            and service.get("hasOutHospitalAggregateFees") is False
            and service["aggregateInHospitalFee"] is None and service["aggregateOutHospitalFee"] is None
            and service.get("specialistServices") == [] and service.get("specialities") == []):
        return [], dict(service_id=code, financial_year=None, returned=0, source_rows=0,
                        paging_complete=True, partial=False, note="No service listed for this ID. Costs unknown.")
    if not isinstance(name, str) or name.strip() in ("", "N/A") or "\ufffd" in name:
        raise ValueError("Missing or unreadable service name")
    inpatient = code.startswith("H")
    setting = "InHospital" if inpatient else "OutHospital"
    kind = "Aggregate" + setting + "Fee"
    share = "noGapPercent" if inpatient else "bulkBilledPercent"
    share_key = "no_gap_percent" if inpatient else "bulk_billed_percent"
    if service.get("has" + setting + "AggregateFees") is not True:
        raise ValueError("No verified aggregate fees for this setting")
    national = service["aggregate" + setting + "Fee"]
    if (not isinstance(national, dict) or national.get("__typename") != kind
            or national.get("granularity") != "National" or national.get("granularityLocation") != "National"
            or national.get("showAlert") != "false"):
        raise ValueError("Unverified national figures or active source alert")
    period = national["financialYear"]
    if (not isinstance(period, str) or not re.fullmatch("20[0-9]{2}-[0-9]{2}", period)
            or (int(period[:4]) + 1) % 100 != int(period[-2:])
            or int(period[:4]) >= datetime.now(timezone.utc).year):
        raise ValueError("Invalid financial year")
    states = national["costByState"]
    if not isinstance(states, list):
        raise ValueError("Changed state table")
    areas = {"Australia": national}
    skipped, positions = [], {}
    for pos, entry in enumerate(states, 1):
        region = entry.get("state") if isinstance(entry, dict) else None
        state = region.get("abbr") if isinstance(region, dict) else None
        if state not in STATES:
            label = str(state)[:40] if isinstance(state, str) and state.strip() else "unidentified"
            skipped.append(f"State row {pos}: {label}")
            continue
        if entry.get("__typename") != kind or entry.get("financialYear") != period:
            skipped.append(f"{state} row {pos}: inconsistent period or setting")
        elif state in areas:
            if areas[state] is not None:
                skipped.append(f"{state} row {positions[state]}: conflicting rows")
            skipped.append(f"{state} row {pos}: conflicting rows")
            areas[state] = None
        else:
            positions[state] = pos
            areas[state] = entry

    spread = national_percentiles(national)
    rows, unknown = [], []
    for area in ("Australia", *STATES):
        row = areas.get(area) or {}
        fields = dict(median_fee_aud=amount(row.get("fee50Percentile")),
                      median_out_of_pocket_aud=amount(row.get("oop50Percentile")))
        fields[share_key] = amount(row.get(share), 100)
        missing = [k for k, v in fields.items() if v is None]
        if area == "Australia":
            missing.extend(f"national_out_of_pocket_aud.{k}" for k, v in spread.items() if v is None)
        if missing:
            unknown.append(dict(area=area, fields=missing))
        rows.append(dict(area=area, **fields))
    if all(r["median_fee_aud"] is None and r["median_out_of_pocket_aud"] is None for r in rows):
        raise ValueError("No verifiable costs")
    return rows, dict(national_out_of_pocket_aud=spread, service_id=code, service=name,
                      setting=IH if inpatient else OH, financial_year=period,
                      percentage=share_key, currency="AUD", note=NOTE, unknown=unknown, skipped=skipped,
                      skipped_count=len(skipped), partial=bool(unknown or skipped), paging_complete=True,
                      returned=len(rows), total_areas=len(STATES) + 1, source_rows=len(states) + 1)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service_id", help="H or Q service ID from the Finder URL")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/"
    try:
        args = parser.parse_args(argv)
        code = args.service_id.upper()
        if not re.fullmatch("[HQ][1-9][0-9]{0,5}", code):
            raise InputError("Supply the H or Q service ID from the Medical Costs Finder")
        mode = "IH" if code.startswith("H") else "OH"
        url = f"{BASE}/service/?id={code}&mode={mode}"
        api = f"{BASE}/api/search-service/?id={code}"
        body, _, final = nzfetch.fetch_bytes(api, timeout=15, max_bytes=1_000_000, allowed_hosts=[HOST],
                                             accept="application/json,*/*", expect_json=True)
        target = urlsplit(final)
        if (target.scheme != "https" or target.netloc != HOST or target.path.removesuffix("/") != "/api/search-service"
                or parse_qsl(target.query, keep_blank_values=True) != [("id", code)]):
            raise ValueError("Unexpected service redirect")
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
        rows, detail = parse(payload, code)
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=detail["financial_year"])
        meta.update(detail, data_url=api, disclaimer=BASE + "/disclaimer/",
                    department_disclaimer="https://www.health.gov.au/using-our-websites/disclaimer")
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=CREDIT))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=CREDIT),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify Medical Costs Finder data: {exc}", provenance(url, OWNER, licence=CREDIT))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    elif not data["results"]:
        print(m["service_id"], m["note"], m["source_url"], "retrieved", m["retrieved_at"])
        print(CREDIT, m["disclaimer"], m["department_disclaimer"])
    else:
        print(m["service"], m["service_id"], m["financial_year"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["setting"], NOTE)
        print(m["returned"], "of", m["total_areas"], "areas including unknowns. One response.")
        if m["partial"]:
            if m["unknown"]:
                print("Partial. Unknown fields in", ", ".join(r["area"] for r in m["unknown"]))
            if m["skipped"]:
                print("Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        spread = m["national_out_of_pocket_aud"]
        if spread:
            low, high = (v if v is not None else "unknown" for v in spread.values())
            print(f"Australia out-of-pocket AUD | 10th percentile {low} | 90th percentile {high}")
        print("Area | median fee AUD | median out-of-pocket AUD |", m["percentage"].replace("_", " "))
        for row in data["results"]:
            print(*(v if v is not None else "unknown" for v in row.values()), sep=" | ")
        print(CREDIT, m["disclaimer"], m["department_disclaimer"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
