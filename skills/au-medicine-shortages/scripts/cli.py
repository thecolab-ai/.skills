#!/usr/bin/env python3
"""Find active-export TGA medicine shortage reports."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "apps.tga.gov.au"
INDEX = "https://" + HOST + "/PROD/MSI/Search/Index?shortagetype=All"
EXPORT = "https://" + HOST + "/Prod/msi/Search?shortagetype=All&exportType=Excel"
OWNER = "Therapeutic Goods Administration"
LICENCE = "© Commonwealth of Australia. Restricted reuse under TGA copyright terms."
SCOPE = ("TGA active export only. Reports can include resolved shortages and discontinuations. "
         "Supply dates may change. Local stock and actual resupply are unknown.")
HEADERS = ["ARTG ID", "ARTG name", "Active ingredients", "Dosage form", "Quantity of active ingredients",
           "Sponsor", "Phone", "Shortage status", "Supply impact start date", "Supply impact end date",
           "Deletion from market", "Shortage impact rating", "Availability", "Reason",
           "Management action", "Last updated"]
STATUSES = ("Current", "Anticipated", "Discontinued", "Resolved")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def day(value):
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat() if value else None


def parse(data, page, now):
    if not data.endswith(b"\n") or "</html>" not in page.lower():
        raise ValueError("Incomplete TGA response")
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    first = next(reader, [])
    if len(first) != 1:
        raise ValueError("Missing export timestamp")
    generated = datetime.strptime(first[0], "Report generated %d %B %Y %I:%M:%S %p")
    # No offset in the report. Allow for mainland Australian time zones.
    local_delta = generated - now.astimezone(timezone.utc).replace(tzinfo=None)
    if not timedelta(hours=7) <= local_delta <= timedelta(hours=11, minutes=5):
        raise ValueError("Stale or future TGA export: " + first[0])
    if next((r for r in reader if r and r[0] == "ARTG ID"), None) != HEADERS:
        raise ValueError("Changed TGA export columns")
    results = []
    for r in reader:
        if len(r) != len(HEADERS) or not re.fullmatch("[0-9]+", r[0]) or r[7] not in STATUSES:
            raise ValueError("Invalid TGA shortage record")
        if not all(r[i].strip() for i in (1, 2, 3, 5, 11, 12, 15)):
            raise ValueError("Missing required medicine or shortage details")
        updated = day(r[15])
        if updated > generated.date().isoformat():
            raise ValueError("Future TGA update date")
        results.append(dict(artg_id=r[0], medicine=r[1], active_ingredients=r[2], dosage_form=r[3],
                            sponsor=r[5], shortage_status=r[7], impact_start=day(r[8]),
                            impact_end=day(r[9]), deletion_from_market=day(r[10]),
                            impact_rating=r[11], availability=r[12], reason=r[13] or None,
                            last_updated=updated))
    ids = re.findall(r"AUST R: ([0-9]+)</p>", page)
    if not ids or len(ids) != len(set(ids)) or sorted(ids) != sorted(r["artg_id"] for r in results):
        raise ValueError("TGA list and export disagree or are incomplete. Retry later.")
    return generated.isoformat(), results


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=6_000_000)
    if final != url:
        raise ValueError("Unexpected TGA redirect")
    return data


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="Name or ingredient substring, or exact ARTG ID")
    parser.add_argument("--status", choices=STATUSES, type=str.title)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.query.strip().casefold()
        if not term:
            raise Invalid("Supply a medicine, ingredient or ARTG ID")
        stamp, rows = parse(fetch(EXPORT), fetch(INDEX).decode("utf-8"), datetime.now(timezone.utc))
        matches = []
        for row in rows:
            if args.status and row["shortage_status"] != args.status:
                continue
            if term.isdecimal():
                match = term == row["artg_id"]
            else:
                match = any(term in row[key].casefold() for key in ("medicine", "active_ingredients"))
            if match:
                matches.append(row)
        meta = provenance(EXPORT, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(index_url=INDEX, report_time_zone="unspecified", total_reports=len(rows),
                    returned=len(matches), paging_complete=True, scope=SCOPE)
        if not matches:
            meta["warning"] = "No matching reports in this export. Supply status unknown."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(EXPORT, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(EXPORT, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except (csv.Error, ValueError) as exc:
        return error_envelope(6, str(exc), provenance(EXPORT, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], EXPORT, file=sys.stderr)
    else:
        print(OWNER, EXPORT, "retrieved", meta["retrieved_at"])
        print("Generated", meta["latest_data"], "(zone unspecified)", meta["licence"])
        print(f"{meta['returned']} of {meta['total_reports']} reports.", SCOPE)
        if "warning" in meta:
            print(meta["warning"])
        for r in result["results"]:
            print("\nARTG {artg_id} • {medicine}\n{active_ingredients} • {dosage_form} • {sponsor}\n"
                  "{shortage_status} • {impact_rating} • {availability} • updated {last_updated}".format(**r))
            for key in ("impact_start", "impact_end", "deletion_from_market", "reason"):
                if r[key]:
                    print(key.replace("_", " ").capitalize(), r[key])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
