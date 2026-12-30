#!/usr/bin/env python3
"""Read territorial authority delay statistics from NZTA Evidence Pack 2026, measure 5.1.3."""
import html
import re
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EP513TAwithDetails/FeatureServer/73"
OWNER = "NZ Transport Agency Waka Kotahi"
REQUIRED = ("TA_code", "TA_name", "REGION", "dataset_year", "total_delay_hours", "delay_per_km_sec")
COLUMNS = ",".join((*REQUIRED, "rank_del_km"))
URL = ROOT + "/query?" + urlencode(dict(f="json", where="1=1", outFields=COLUMNS, returnGeometry="false"))
# Complete authority codes in this edition, including the two unreported districts.
CODES = {f"{i:03d}" for i in range(1, 77) if i not in {*range(4, 11), 14, 61}}
NOTE = ("2026 Evidence Pack 5.1.3. Observation dates unknown. Additional travel time relative to the hour "
        "with the lowest average travel time, across state highways and local roads. Historical statistics. "
        "Null means unreported. Regions group authorities without aggregating them. "
        "NZTA’s published per-km ranks can tie or have gaps.")


class Invalid(Exception):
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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fold(s):
    return plain(s)


def request_key(url):
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.rstrip("/"), sorted(query)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"services.arcgis.com"}, timeout=12,
                                         max_bytes=1_000_000, accept="application/json,*/*", expect_json=True)
    require(request_key(final) == request_key(url), "Redirect changed the layer or query")
    obj = json.loads(body.decode("utf-8-sig"))
    if isinstance(obj, dict) and isinstance(obj.get("error"), dict):
        status = obj["error"].get("code")
        if status in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({status})")
    require(isinstance(obj, dict) and "error" not in obj and not obj.get("next")
            and obj.get("exceededTransferLimit", False) is False,
            "Incomplete response or ArcGIS error")
    return obj


def parse(obj, skipped=None):
    if skipped is None:
        skipped = []
    features = obj["features"]
    require(isinstance(features, list) and len(features) == len(CODES), "Incomplete authority table")
    rows = []
    codes, names = set(), set()
    for pos, feature in enumerate(features, 1):
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attrs, dict):
            attrs = {}
        code, name = attrs.get("TA_code"), attrs.get("TA_name")
        if isinstance(code, str) and code in CODES:
            require(code not in codes, "Repeated authority code")
            codes.add(code)
        if isinstance(name, str) and name.strip():
            require(name not in names, "Repeated authority")
            names.add(name)
        try:
            row = {k: attrs[k] for k in REQUIRED}
            row["rank_del_km"] = attrs.get("rank_del_km")
            require(row["dataset_year"] == 2026, "Expected the 2026 edition")
            require(code in CODES, "Invalid authority code")
            for key in ("TA_name", "REGION"):
                require(isinstance(row[key], str) and row[key].strip() and "�" not in row[key], f"Missing {key}")
            for key in ("total_delay_hours", "delay_per_km_sec"):
                value = row[key]
                require(value is None or (type(value) in (float, int) and math.isfinite(value) and value >= 0),
                        f"Invalid {key}")
            rank = row["rank_del_km"]
            require(rank is None or (type(rank) is int and rank > 0), "Invalid rank")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            skipped.append(f"row {pos}: {code or '?'} {name or 'unknown authority'} ({exc})")
            continue
        rows.append(row)
    require(any(r["total_delay_hours"] is not None and r["delay_per_km_sec"] is not None for r in rows),
            "No published delay values")
    return sorted(rows, key=lambda row: row["TA_code"])


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--authority", help="city or district name fragment, or exact three-digit code")
    where.add_argument("--region", help="region name fragment")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, latest_data="2026")

    try:
        args = parser.parse_args(argv)
        if any(s is not None and not fold(s) for s in (args.authority, args.region)):
            raise Invalid("Supply a nonblank search term")
        layer = fetch(ROOT + "?f=json")
        ms = layer["editingInfo"]["dataLastEditDate"]
        require(type(ms) is int, "Missing layer edit timestamp")
        edit = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
        require(edit.year >= 2026 and edit <= datetime.now(timezone.utc) + timedelta(minutes=5),
                "Layer edit outside expected dates")
        skipped = []
        table = fetch(URL)
        rows = parse(table, skipped)
        notice = NOTE
        if any(isinstance(f, dict) and isinstance(f.get("attributes"), dict)
               and "rank_del_km" not in f["attributes"] for f in table["features"]):
            notice += " NZTA rank field missing on one or more records. Affected ranks are unknown."
        value = fold(args.authority or args.region or "")
        if args.region:
            selected = [r for r in rows if value in fold(r["REGION"]) or value == fold(r["REGION"]) + " region"]
        else:
            selected = [r for r in rows if value in fold(r["TA_name"]) or value == r["TA_code"]]
        info = meta()
        info.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if not selected and skipped:
            return error_envelope(6, "No verified match in incomplete delay data", info)
        if not selected:
            raise Invalid("No matching authority or region in the 2026 table")
        info.update(notice=notice, total_authorities=len(CODES), returned=len(selected), paging_complete=True,
                    layer_url=ROOT, layer_edit_utc=edit.isoformat().replace("+00:00", "Z"),
                    observation_period=None, units={"total_delay_hours": "daily network hours",
                                                   "delay_per_km_sec": "daily average seconds per kilometre"})
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify delay data: {exc}", meta())


def show(value):
    return value if value is not None else "unknown"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"NZTA | {m['returned']}/{m['total_authorities']} authorities | retrieved {m['retrieved_at']}")
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(f"{r['TA_code']} {r['TA_name']} ({r['REGION']}) | daily network delay "
                  f"{show(r['total_delay_hours'])} hours | daily average {show(r['delay_per_km_sec'])} s/km | "
                  f"NZTA per-km rank {show(r['rank_del_km'])}")
        print(URL)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
