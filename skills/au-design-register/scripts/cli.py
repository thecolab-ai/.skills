#!/usr/bin/env python3
"""Read one public Australian design application by number."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://search.ipaustralia.gov.au/designs/search"
OWNER = "IP Australia"
WARNING = ("Recorded Australian design status only. Current legal effect unknown. "
           "Registration and certification are separate. No parties or drawings included.")
DATES = {
    "filing": "AUFiledDate", "priority": "AUPriorityDate", "renewal_due": "AURenewalDueDate",
    "registration": "AURegistrationDate", "certification": "AUCertifiedDate",
    "cessation": "AUCeasedDate", "lapse": "AULapsingDate", "expiry": "AUExpiredDate",
    "revocation": "AURevokedDate", "withdrawal": "AUWithdrawalDate",
    "refusal": "AURefusedDate", "cancellation": "AUCancelledDate",
}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("number", help="nine-digit Australian design application number")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    number = args.number.strip().strip("'‘’“”\"").strip()
    match = re.fullmatch(r"(?:AU[\s\u2010-\u2015-]?)?([1-9][0-9]{3})[\s\u2010-\u2015-]?([0-9]{5})", number, re.I)
    if not match:
        raise InvalidInput("Use a nine-digit Australian application number, e.g. 202310166")
    return match[1] + match[2]


def date(value, fmt="%Y%m%d"):
    if value is None:
        return None
    if fmt == "%Y%m%d" and not re.fullmatch("[0-9]{8}", value):
        raise ValueError("unexpected source date")
    return datetime.strptime(value, fmt).date().isoformat()


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("unexpected text value")
    return value.strip()


def labels(values, name, skipped, allow_empty=False):
    if allow_empty and values is None:
        return []
    if not isinstance(values, list) or (not allow_empty and not values):
        raise ValueError("empty or changed product or class list")
    good = []
    for pos, item in enumerate(values, 1):
        try:
            good.append(text(item))
        except ValueError:
            skipped.append(f"{name} {pos}: invalid text")
    if values and not good:
        raise ValueError(f"no readable {name} entries")
    return good


def class_descriptions(entries, codes, skipped):
    descriptions = {}
    if entries is None:
        return descriptions
    if not isinstance(entries, list):
        skipped.append("LocarnoClassificationBag: expected a list")
        return descriptions
    for pos, item in enumerate(entries, 1):
        try:
            code = text(item["code"])
            if code not in codes or code in descriptions:
                raise ValueError("unmatched or repeated class")
            descriptions[code] = text(item["text"])
        except (ValueError, KeyError, TypeError):
            skipped.append(f"class description {pos}: invalid or unmatched")
    return descriptions


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return fields


def record(page, number, today, skipped):
    if (type(page["totalResults"]) is not int or page["totalResults"] != 1
            or type(page["currentOrdinal"]) is not int or page["currentOrdinal"] != 1
            or page["nextId"] is not None or page["prevId"] is not None):
        raise ValueError("expected one complete design result")
    summary, details = page["result"], page["details"]
    if (summary["registrationOfficeCode"] != "AU" or summary["id"] != number
            or details["ApplicationNumberText"] != number
            or type(summary["opi"]) is not bool or summary["opi"] is not details["AUOPIIndicator"]):
        raise ValueError("missing or mismatched public Australian record")
    if (summary["registrationNumber"] != details["RegistrationNumber"]
            or summary["status"] != details["DisplayStatusCode"]
            or summary["inGracePeriod"] is not details["AUInGracePeriodInd"]
            or type(summary["inGracePeriod"]) is not bool):
        raise ValueError("conflicting registration or status fields")
    dates = {key: date(details[field]) for key, field in DATES.items()}
    for key, field in [("filing", "filedDate"), ("priority", "priorityDate"), ("renewal_due", "renewalDueDate")]:
        if dates[key] != date(summary[field], "%d %b %Y"):
            raise ValueError(f"conflicting {key} dates")
    status_date = date(details["AUIPRightStatusDate"])
    latest = (today + timedelta(days=1)).isoformat()
    if not dates["filing"] or not status_date or dates["filing"] > latest or status_date > latest:
        raise ValueError("missing or future filing or status date")
    if dates["certification"] and dates["registration"] and dates["certification"] < dates["registration"]:
        raise ValueError("certification predates registration")
    registration = summary["registrationNumber"]
    processing = summary["processingStatus"]
    indicators = details.get("StatusIndicators")
    try:
        indicators = text(indicators) if indicators not in (None, "") else None
    except ValueError:
        skipped.append("StatusIndicators: invalid text")
        indicators = None
    products = labels(summary["product"], "product", skipped)
    codes = labels(summary["classifications"], "classification", skipped, allow_empty=True)
    return dict(application_number=number, registration_number=text(registration) if registration is not None else None,
                products=products, classifications=codes,
                class_descriptions=class_descriptions(details.get("LocarnoClassificationBag"), codes, skipped),
                status_indicators=indicators,
                recorded_status=text(summary["status"]), status_code=text(details["AUIPRightStatusCode"]),
                processing_status=text(processing) if processing is not None else None,
                open_to_public_inspection=summary["opi"],
                status_date=status_date, in_grace_period=summary["inGracePeriod"], dates=dates)


def run(argv):
    url = SOURCE

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        number = parse(argv)
        url += "/internal/view/" + number
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"search.ipaustralia.gov.au"}, timeout=20,
                                            max_bytes=2_000_000, accept="application/json,*/*", expect_json=True)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested design number")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
        skipped = []
        row = record(data, number, datetime.now(timezone.utc).date(), skipped)
        meta = provenance(url, OWNER, latest_data=row["status_date"])
        meta.update(detail_url=SOURCE + "/details/" + number, date_basis="recorded status date",
                    total=1, returned=1, paging_finished=True, warning=WARNING,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope([row], meta)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404 and not exc.limited:
            return fail(2, "Design page not found. Status unknown.")
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: status unknown. {exc}", exc)
    except (ValueError, KeyError, TypeError) as exc:
        return fail(6, f"Cannot verify Australian design record: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta, row = payload["meta"], payload["results"][0]
        print(f"{OWNER} · application {row['application_number']} · registration {row['registration_number'] or 'unknown'}")
        print(f"Products {', '.join(row['products'])} · classes {', '.join(row['classifications']) or 'none listed'}")
        for code, description in row["class_descriptions"].items():
            print(code, description)
        print(f"{row['recorded_status']} ({row['status_code']}) dated {row['status_date']} · "
              f"processing {row['processing_status'] or 'unknown'} · grace period {row['in_grace_period']}")
        print("Open to public inspection", "yes" if row["open_to_public_inspection"] else "no")
        if row["status_indicators"]:
            print("Status indicators", row["status_indicators"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        print(" · ".join(f"{key.replace('_', ' ')} {value or 'unknown'}" for key, value in row["dates"].items()))
        print(f"{WARNING}\nRetrieved {meta['retrieved_at']}\n{meta['detail_url']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
