#!/usr/bin/env python3
"""Read one NZ Ministry of Health hospital certification export."""
import argparse
import csv
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.health.govt.nz"
BASE = f"https://{HOST}/regulation-legislation/certification-of-health-care-services/certified-providers"
SECTORS = {"public": "Public", "private": "NGO"}
COLUMNS = [
    "Premises Name", "Certification Service Type", "Service Types", "Total Beds",
    "Premises Website", "Premises Address Other", "Premises Address", "Premises Address Suburb/Road",
    "Premises Address Town/City", "Premises Address Post Code", "DHB Name", "Certificate Name",
    "Certification Period (Months)", "Certificate/License End Date", "Current Auditor", "Legal Name",
]
NOTE = ("The file gives no release date or control total. Currency and coverage unknown. "
        "Total beds are listed for the whole premises. Availability and current certification unknown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def key(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if c.isalnum())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sector", choices=SECTORS)
    parser.add_argument("--name", help="part of the premises name")
    parser.add_argument("--city", help="exact premises town or city")
    parser.add_argument("--service", help="exact service label, e.g. Surgical or Mental health")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    filters = [x for x in (args.name, args.city, args.service) if x is not None]
    if not filters or not all(key(x) for x in filters):
        parser.error("Supply a non-empty --name, --city or --service")
    return args


def parse(data, sector, today):
    if not data.endswith(b"\n") or b"\0" in data:
        raise ValueError("Incomplete hospital export")
    source = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = [s.strip() for s in next(source, [])]
    if header[:16] != COLUMNS or len(header) != 27 or header[-1]:
        raise ValueError("Unexpected hospital columns")
    rows = []
    seen = set()
    for line in source:
        r = [cell.strip() for cell in line]
        if (len(r) != len(header) or r[-1] or r[1] != SECTORS[sector] + " Hospital"
                or not all(r[i] for i in (0, 2, 6, 8, 10, 11, 12, 13, 14, 15))
                or not re.fullmatch(r"[0-9]{4}", r[9]) or not re.fullmatch(r"[0-9]+", r[3])):
            raise ValueError(f"Invalid or incomplete hospital record at line {source.line_num}")
        services = [s.strip() for s in r[2].split(",")]
        if not all(services) or r[0] in seen:
            raise ValueError("Empty service or repeated premises")
        seen.add(r[0])
        end = datetime.strptime(r[13], "%d-%m-%Y").date()
        rows.append(dict(name=r[0], facility_type=r[1], services=services, total_beds=int(r[3]),
                         address=", ".join(part for part in r[5:8] if part), city=r[8], postcode=r[9],
                         dhb_name=r[10], certificate_name=r[11], period_label=r[12],
                         certificate_end=end.isoformat(), end_date_passed=end < today,
                         auditor=r[14], legal_name=r[15]))
    if not rows:
        raise ValueError("Empty hospital export")
    return rows


def matches(rows, args):
    results = [r for r in rows if (not args.name or key(args.name) in key(r["name"]))
               and (not args.city or key(args.city) == key(r["city"]))
               and (not args.service or key(args.service) in {key(s) for s in r["services"]})]
    if not results:
        raise InvalidInput("No matching records in this sector's export. Check the name, town and service label.")
    return results


def run(argv):
    meta = provenance(BASE, "Ministry of Health", licence="CC BY 4.0 unless otherwise stated")
    try:
        args = arguments(argv)
        url = f"https://{HOST}/system/files/LegalEntitySummary{SECTORS[args.sector]}Hospital.csv"
        meta.update(source_url=url, sector=args.sector, directory_url=f"{BASE}/{args.sector}-hospitals")
        data, content, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=500_000,
                                                   allowed_hosts={HOST}, accept="text/csv", expect_json=False)
        if final != url or content.split(";")[0] != "text/csv":
            raise ValueError("Expected the hospital CSV at its published URL")
        today = datetime.now(NZ).date()
        rows = parse(data, args.sector, today)
        results = matches(rows, args)
        meta.update(total_in_file=len(rows), returned=len(results), paging_complete=True,
                    checked_on_nz=today.isoformat(), note=NOTE)
        return result_envelope(results, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"{m['returned']} matching records of {m['total_in_file']} in one file. {NOTE}")
        for r in result["results"]:
            print(f"\n{r['name']} • {r['facility_type']} • {r['total_beds']} beds")
            print(f"{r['address']}, {r['city']} {r['postcode']} • {r['dhb_name']}")
            print(", ".join(r["services"]))
            print(f"Provider: {r['legal_name']} • Auditor: {r['auditor']}")
            period = r["period_label"] + (" months" if r["period_label"].isdigit() else "")
            flag = " (date has passed)" if r["end_date_passed"] else ""
            print(f"Certificate: {r['certificate_name']} • {period} • end {r['certificate_end']}{flag}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
