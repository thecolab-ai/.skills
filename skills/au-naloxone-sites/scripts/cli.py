#!/usr/bin/env python3
"""Find listings in the Australian Take Home Naloxone participating site locator."""
import unicodedata
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "services5.arcgis.com"
LAYER = (f"https://{HOST}/OvOcYIrJnM97ABBA/arcgis/rest/services/"
         "Take_Home_Naloxone_Program/FeatureServer/0")
ITEM = "c50545cc094c44e8b8b08ce985631260"
OWNER = "Australian Government Department of Health, Disability and Ageing"
LICENCE = "Adapted from Department of Health, Disability and Ageing, CC BY 4.0"
WARNING = ("Program registrations only. Stock and opening hours unknown. The Department notes that "
           "stock may be limited. Listings can repeat. Counts are records, not distinct providers.")
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "NT": "Northern Territory",
          "SA": "South Australia", "WA": "Western Australia", "TAS": "Tasmania",
          "ACT": "Australian Capital Territory"}
FIELDS = ["OBJECTID", "Org_Name", "Address_Line_1", "Address_Line_2", "Locality", "State", "Postcode"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def read(path="", **params):
    url = LAYER + path + "?" + urlencode(dict(params, f="json"))
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=2000000, allowed_hosts=[HOST], same_page=True)
    if final != url:
        raise ValueError("Unexpected directory redirect")
    data = empty_page.no_error(json.loads(body), ignore=("exceededTransferLimit",))
    if "error" in data:
        if data["error"]["code"] in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Directory access denied or rate limited")
        raise nzfetch.FetchError("ArcGIS directory unavailable")
    return data


def listing(a):
    if (not all(isinstance(a[k], str) and a[k].strip() for k in FIELDS[1:] if k != "Address_Line_2")
            or a["State"] not in STATES.values() or not re.fullmatch("[0-9]{4}", a["Postcode"])):
        raise ValueError("Invalid address")
    line2 = a["Address_Line_2"]
    if line2 is not None and not isinstance(line2, str):
        raise ValueError("Invalid second address line")
    address = ", ".join(v.strip() for v in [a["Address_Line_1"], line2] if v and v.strip())
    return dict(record_id=a["OBJECTID"], name=a["Org_Name"].strip(), address=address,
                locality=a["Locality"].strip(), state=a["State"], postcode=a["Postcode"])


def directory(now):
    layer = read()
    if (layer["serviceItemId"] != ITEM or layer["objectIdField"] != "OBJECTID"
            or not set(FIELDS).issubset({f["name"] for f in layer["fields"]})):
        raise ValueError("Unexpected locator layer or columns")
    stamp = datetime.fromtimestamp(layer["editingInfo"]["dataLastEditDate"] / 1000, timezone.utc)
    if stamp > now:
        raise ValueError("Future locator data edit date")
    count = read("/query", where="1=1", returnCountOnly="true")["count"]
    size = min(layer["maxRecordCount"], 2000)
    if type(count) is not int or type(size) is not int or not 0 <= count <= size * 10 or size <= 0:
        raise ValueError("Empty or unexpectedly large directory")
    rows, skipped = [], []
    last = -1
    for start in range(0, max(count, 1), size):  # A zero count is confirmed by reading the rows too.
        page = read("/query", where="1=1", outFields=",".join(FIELDS), returnGeometry="false",
                    orderByFields="OBJECTID", resultRecordCount=size, resultOffset=start)
        features = page["features"]
        if (len(features) != min(size, count-start)
                or page.get("exceededTransferLimit", False) is not (start+size < count)):
            raise ValueError("Incomplete or changed directory page")
        for feature in features:
            a = feature["attributes"]
            oid = a["OBJECTID"]
            if type(oid) is not int or oid <= last:
                raise ValueError("Unordered or repeated record ID")
            last = oid
            try:
                rows.append(listing(a))
            except (KeyError, ValueError):
                skipped.append(f'#{oid} {a.get("Org_Name") or "unnamed"}')
    if count and not rows:
        raise ValueError("No readable directory entries")
    return stamp, rows, skipped


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    area = parser.add_mutually_exclusive_group(required=True)
    area.add_argument("--postcode", help="Four digits, including any leading zero")
    area.add_argument("--locality", help="Exact suburb or town, ignoring case")
    parser.add_argument("--state", choices=STATES, type=str.upper, help="Optional state or territory abbreviation")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Enter four digits for the postcode")
        if args.locality is not None and not plain(args.locality):
            raise Invalid("Enter a nonblank locality")
        now = now or datetime.now(timezone.utc)
        stamp, rows, skipped = directory(now)
        selected = [r for r in rows if (not args.state or STATES[args.state] == r["state"])
                    and (not args.postcode or args.postcode == r["postcode"])
                    and (not args.locality or plain(args.locality) == plain(r["locality"]))]
        warning = WARNING
        if now - stamp > timedelta(days=60):
            warning += " Directory data edit over 60 days old. Registrations may be stale."
        meta = provenance(LAYER, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
        meta.update(listed=len(rows)+len(skipped), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, total=len(selected), returned=len(selected),
                    warning=warning)
        if not rows:
            meta["warning"] += " No sites listed. Naloxone availability is unknown."
        elif not selected:
            if skipped:
                return error_envelope(6, "No readable matches. Some registrations could not be checked.", meta)
            return error_envelope(2, "No matching locality or postcode. Availability unknown.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(LAYER, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        code, message = 6, f"Could not verify the site directory. {exc}"
    return error_envelope(code, message, provenance(LAYER, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), LAYER, file=sys.stderr)
    else:
        print("{returned} of {listed} directory records | data edit {latest_data} | retrieved {retrieved_at}".format(**m))
        print(m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print("#{record_id} {name} | {address}, {locality}, {state} {postcode}".format(**r))
        print(LICENCE, LAYER)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
