#!/usr/bin/env python3
"""Find South Australian Sports Vouchers Plus providers in the public directory."""
import html
import re
import unicodedata
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.sportsvouchers.sa.gov.au"
FINDER = f"https://{HOST}/find-a-club"
API = (f"https://{HOST}/_api/orsv_publicproviderrecords?"
       "$select=orsv_providername,orsv_sport,orsv_locations&$orderby=orsv_providername&$count=true")
OWNER = "Office for Recreation, Sport and Racing, Government of South Australia"
LICENCE = "Voucher directory reuse rights unconfirmed"
ID = "orsv_publicproviderrecordid"
NOTE = ("Sports Vouchers Plus directory. No source update date. Repeated listings may occur. "
        "Locations and activities are provider-level labels. Confirm current participation and availability.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or "\x00" in value:
        raise ValueError("Invalid directory text")
    return " ".join(value.split())


def identifier(row):
    value = row.get(ID) if isinstance(row, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def parse(data):
    if not isinstance(data, dict):
        raise ValueError("Expected the public provider directory")
    if data.get("error") or data.get("errors"):
        raise ValueError("The provider directory reports an error")
    total = data.get("@odata.count")
    records = data.get("value")
    if (type(total) is not int or total < 0 or not isinstance(records, list) or len(records) != total
            or "@odata.nextLink" in data or data.get("@Microsoft.Dynamics.CRM.totalrecordcount") != total
            or data.get("@Microsoft.Dynamics.CRM.totalrecordcountlimitexceeded") is not False):
        raise ValueError("Empty, incomplete or paged provider directory")
    ids = Counter(map(identifier, records))
    rows, skipped = [], []
    for pos, raw in enumerate(records, 1):
        name = None
        try:
            if not isinstance(raw, dict):
                raise ValueError("Missing record")
            name = label(raw.get("orsv_providername"))
            key = identifier(raw)
            if not key or ids[key] != 1:
                raise ValueError("Missing or repeated record ID")
            locations = raw["orsv_locations"]
            if locations is not None and not isinstance(locations, str):
                raise ValueError("Invalid location")
            sport = raw["orsv_sport"]
            rows.append(dict(provider=name, activity=None if sport is None else label(sport),
                             locations=[label(s) for s in (locations or "").splitlines() if s.strip()]))
        except (ValueError, KeyError) as exc:
            skipped.append(dict(position=pos, provider=name, reason=str(exc)))
    if records and not rows:
        raise ValueError("No verifiable provider records")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="provider name fragment")
    parser.add_argument("--location", help="suburb or postcode fragment")
    parser.add_argument("--activity", help="sport, recreation or music activity fragment")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = [args.name, args.location, args.activity]
        if all(v is None for v in filters) or any(v is not None and not plain(v) for v in filters):
            raise Invalid("Supply at least one nonblank --name, --location or --activity")
        name, place, activity = [plain(v) for v in filters]
        data = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts={HOST}, timeout=18, max_bytes=3_000_000, same_page=True))
        rows, skipped = parse(data)
        results = []
        unknown_place = unknown_activity = 0
        for row in rows:
            if name not in plain(row["provider"]):
                continue
            if row["locations"] and not any(place in plain(loc) for loc in row["locations"]):
                continue
            if row["activity"] and activity not in plain(row["activity"]):
                continue
            unknown_place += not row["locations"]
            unknown_activity += row["activity"] is None
            if (place and not row["locations"]) or (activity and not row["activity"]):
                continue
            results.append(row)
        partial = bool(skipped or (activity and unknown_activity) or (place and unknown_place))
        m = provenance(API, OWNER, licence=LICENCE)
        m.update(finder=FINDER, total=data["@odata.count"], returned=len(results), paging_complete=True,
                 partial=partial, skipped=skipped, skipped_count=len(skipped), note=NOTE,
                 unknown_activity=unknown_activity, unknown_location=unknown_place)
        if not data["@odata.count"]:
            m["note"] += " No providers listed. Participation and availability are unknown."
        elif not results:
            message = "No verified match in partial results" if partial else "No matching provider listing"
            return error_envelope(6 if skipped else 2, message, m)
        return result_envelope(results, m)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(FINDER, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(API, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(API, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        stream = sys.stderr if "error" in data else sys.stdout
        if "total" in m:
            print(OWNER, FINDER, "retrieved", m["retrieved_at"], file=stream)
            print(m["returned"], "of", m["total"], "listings on one page.", m["note"], file=stream)
            print("Unknown fields among possible matches. Activity", m["unknown_activity"],
                  "location", m["unknown_location"], file=stream)
            if m["partial"]:
                print("Partial results. Unreadable records:", m["skipped_count"], m["skipped"], file=stream)
        if "error" in data:
            print(data["error"]["message"], file=stream)
        for row in data["results"]:
            print(row["provider"], row["activity"] or "Unknown activity", " / ".join(row["locations"]) or "Unknown location", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
