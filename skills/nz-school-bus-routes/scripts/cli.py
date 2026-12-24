#!/usr/bin/env python3
"""Search the Ministry of Education daily school bus route labels."""
import argparse
from datetime import datetime, timezone
from urllib.parse import urlencode
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "services9.arcgis.com"
URL = "https://services9.arcgis.com/ygJ1AFEQ1sNGJz4H/arcgis/rest/services/ST_All_Bus_Routes_Nov21Update_view/FeatureServer/42"
OWNER = "Ministry of Education"
MAP = "https://moenz.maps.arcgis.com/apps/dashboards/9f200f5c371a47feaf68941dc2637b22"
LICENCE = "© Ministry of Education. Filtered and reformatted. See Ministry terms before reuse."
NOTE = ("Daily school route labels only. Layer edit time is not a service date. May be outdated. "
        "Current operation, individual stops, times and eligibility unknown. Check with the school.")
FIELDS = "OBJECTID,Full_Route_Name,Schools_on_Route,Route_Status,Service_Type"
LIMIT = 2000
PAGE = 20


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def request(**params):
    path = "/query" if params else ""
    if params:
        params["where"] = "1=1"
    data = nzfetch.fetch_json(URL + path + "?" + urlencode(dict(f="json", **params)),
                              timeout=15, max_bytes=2000000, allowed_hosts=[HOST])
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("ArcGIS did not return a usable response")
    return data


def record(feature):
    fields = feature["attributes"]
    if fields["Route_Status"] != "Active" or fields["Service_Type"] != "Daily Bus":
        raise ValueError("Unexpected route status or service type")
    code, direction = fields["Full_Route_Name"].split()
    schools = " ".join(fields["Schools_on_Route"].split())
    if (not re.fullmatch(r"D[0-9]{6}", code) or direction not in ("AM", "PM", "AM/PM")
            or not any(c.isalpha() for c in schools) or "<" in schools):
        raise ValueError("Invalid route or school label")
    return dict(route=code, direction=direction, schools=schools)


def directory():
    info = request()
    stamp = datetime.fromtimestamp(info["editingInfo"]["dataLastEditDate"] / 1000, timezone.utc)
    if (stamp > datetime.now(timezone.utc) or stamp.year < 2000 or info["id"] != 42
            or info["name"] != "ST All Bus Routes Nov21Update"):
        raise ValueError("Unexpected school bus layer or update time")
    count = request(returnCountOnly="true")["count"]
    if type(count) is not int or not 1 <= count <= 10000:
        raise ValueError("No verifiable route count or scan limit exceeded")
    limit = min(LIMIT, info["maxRecordCount"])
    if type(limit) is not int or limit < 1:
        raise ValueError("Unexpected transfer limit")
    rows, seen = [], set()
    last_id = -1
    while len(rows) < count:
        batch = request(outFields=FIELDS, returnGeometry="false", orderByFields="OBJECTID ASC",
                        resultOffset=len(rows), resultRecordCount=limit)
        features = batch["features"]
        if not isinstance(features, list) or len(features) != min(limit, count - len(rows)):
            raise ValueError("Incomplete route page")
        more = len(rows) + len(features) < count
        if batch.get("exceededTransferLimit", False) is not more:
            raise ValueError("Transfer flag disagrees with route count")
        for feature in features:
            oid = feature["attributes"]["OBJECTID"]
            row = record(feature)
            key = row["route"], row["direction"]
            if type(oid) is not int or oid <= last_id or key in seen:
                raise ValueError("Repeated or unordered route")
            seen.add(key)
            last_id = oid
            rows.append(row)
    return stamp.isoformat().replace("+00:00", "Z"), rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument("--route", help="exact route code, such as D080215")
    query.add_argument("--school", help="text within the schools on route field")
    parser.add_argument("--page", type=int, default=1, help="result page of 20")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.route.strip()) if args.route else plain(args.school)
        if not term or args.page < 1 or (args.route is not None and not re.fullmatch(r"d[0-9]{6}", term)):
            raise Invalid("Supply school text or a D plus six digits, and a positive page")
        stamp, rows = directory()
        matches = [r for r in rows if (term == fold(r["route"]) if args.route else term in plain(r["schools"]))]
        start = (args.page - 1) * PAGE
        if start >= len(matches):
            raise Invalid("No matching school or route labels on this page. Try a shorter school name or page 1.")
        selected = matches[start:start + PAGE]
        complete = start + len(selected) == len(matches)
        meta = provenance(URL, OWNER, latest_data=stamp, licence=LICENCE)
        meta.update(map_url=MAP, layer_edited=stamp, listed=len(rows), total=len(matches), returned=len(selected),
                    page=args.page, next_page=None if complete else args.page + 1, paging_complete=complete, notice=NOTE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify school bus routes ({exc}). Check the map.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| layer edited", meta["layer_edited"], "| page", meta["page"],
              "|", meta["returned"], "of", meta["total"], "matches | next", meta["next_page"] or "none")
        print(NOTE)
        for row in data["results"]:
            print(row["route"], row["direction"], row["schools"], sep=" | ")
        print(meta["licence"], MAP, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
