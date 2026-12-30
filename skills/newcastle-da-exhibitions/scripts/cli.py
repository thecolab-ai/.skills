#!/usr/bin/env python3
"""Read published Newcastle NSW exhibition periods, including outdated entries."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/Development_Applications_On_Notification_view/FeatureServer/0"
OWNER = "City of Newcastle"
FIELDS = ("OBJECTID", "application_file_id", "application_type", "application_desc",
          "primary_prop_address", "on_notification_calc", "notification_start_date",
          "notification_finish_date", "sync_date", "affected_land")
NOTE = ("Council's view can include expired periods and stale records. Dates are inclusive "
        "for filtering only. Whether submissions are open is unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


# ArcGIS omits fields and spatial metadata on these empty feature sets.
def verify_empty(data):
    if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                 "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            or data["uniqueIdField"]["isSystemMaintained"] is not True):
        raise ValueError("Unrecognised empty feature set")


def request(**params):
    url = SOURCE + "/query?" + urlencode(dict(f="json", where="1=1", **params))
    data = fetch_json(url, timeout=12, max_bytes=3000000,
                      allowed_hosts={"services-ap1.arcgis.com"})
    if not isinstance(data, dict):
        raise ValueError("Invalid response")
    if "error" in data:
        code = data["error"]["code"]
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and code >= 500:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS error ({code})")
    if data.get("exceededTransferLimit", False) is not False:
        raise ValueError("Incomplete response from exhibition view")
    return data


def timestamp(value):
    if type(value) is not int:
        raise ValueError("Invalid council timestamp")
    return datetime.fromtimestamp(value / 1000, timezone.utc)


def calendar_day(value):
    stamp = timestamp(value)
    if stamp.time() != datetime.min.time():
        raise ValueError("Unexpected notification time")
    return stamp.date().isoformat()


def parse(attrs, today, now):
    if type(attrs["OBJECTID"]) is not int or attrs["on_notification_calc"] != "Yes":
        raise ValueError("Unexpected ID or notification flag")
    for field in FIELDS[1:5]:
        if not isinstance(attrs[field], str) or not attrs[field].strip():
            raise ValueError(f"Missing {field}")
    start = calendar_day(attrs["notification_start_date"])
    finish = calendar_day(attrs["notification_finish_date"])
    # The layer encodes Sydney wall-clock fields as if they were UTC.
    local = timestamp(attrs["sync_date"]).replace(tzinfo=ZoneInfo("Australia/Sydney"))
    sync = local.astimezone(timezone.utc)
    if finish < start or sync > now + timedelta(minutes=5):
        raise ValueError("Inconsistent notification or sync dates")
    land = attrs.get("affected_land")
    return dict(affected_land=land.strip() if isinstance(land, str) and land.strip() else None,
                number=attrs["application_file_id"], application_type=attrs["application_type"],
                proposal=attrs["application_desc"], address=attrs["primary_prop_address"],
                start=start, finish=finish, ended_before_today=finish < today,
                synced_at=sync.isoformat(), stale=now - sync > timedelta(days=3))


def address_text(value):
    return plain(value.replace(",", " ").replace(".", ""))


def file_number(value):
    # Allow a gap after DA/MA, keeping the complete year and serial number.
    text = unicodedata.normalize("NFKD", html.unescape(value)).strip().strip("‘’“”\"'").strip()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"^(da|ma)[\s‐-―−-]+(?=[0-9])", r"\1", text.casefold())


def search(args, today, now):
    on = today if args.on == "today" else args.on
    if on is not None:
        try:
            if date.fromisoformat(on).isoformat() != on:
                raise ValueError
        except ValueError:
            raise InputError("Use --on today or YYYY-MM-DD") from None
    for value, normalise in ((args.number, file_number), (args.address, address_text),
                             (args.proposal, plain)):
        if value is not None and not normalise(value).strip():
            raise InputError("Provide a non-empty number, address or proposal")
    counts = request(returnCountOnly="true")
    count = counts["count"]
    if type(count) is not int or not 0 <= count <= 2000:
        raise ValueError("Unverified exhibition feed size")
    page = request(outFields=",".join(FIELDS), returnGeometry="false", orderByFields="OBJECTID")
    if not count:
        if set(counts) != {"count"}:
            raise ValueError("Unrecognised zero exhibition count")
        verify_empty(page)
    features = page["features"]
    if not isinstance(features, list) or len(features) != count:
        raise ValueError("Incomplete or changing exhibition feed")
    rows, skipped, seen = [], [], set()
    for index, feature in enumerate(features, 1):
        record = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(record, dict) or type(record.get("OBJECTID")) is not int:
            skipped.append(f"row {index}")
            continue
        oid = record["OBJECTID"]
        if oid in seen:
            raise ValueError("Duplicate exhibition feature")
        seen.add(oid)
        try:
            rows.append(parse(record, today, now))
        except (KeyError, ValueError, TypeError, OverflowError, OSError):
            skipped.append(f"OBJECTID {oid}")
    if count and not rows:
        raise ValueError("No readable exhibition records")
    latest = max((r["synced_at"] for r in rows), default=None)
    warning = NOTE
    if not rows:
        warning += " No exhibitions listed. Application status unknown."
    elif all(r["stale"] for r in rows):
        warning += " Exhibition feed has no sync within three days."
    if skipped:
        warning += f" Partial feed. Skipped {len(skipped)} unreadable records ({', '.join(skipped)})."
    if args.number:
        rows = [r for r in rows if file_number(r["number"]) == file_number(args.number)]
    if args.address:
        part = address_text(args.address)
        # A street type can end the query or be followed by the suburb.
        types = {"st": "street", "rd": "road", "dr": "drive", "ave": "avenue", "hwy": "highway"}
        expanded = re.sub(r"(?<= )(st|rd|dr|ave|hwy)(?= |$)", lambda m: types[m[0]], part)
        rows = [r for r in rows if any(s in address_text(r["address"]) for s in (part, expanded))]
    if args.proposal:
        part = plain(args.proposal)
        rows = [r for r in rows if part in plain(r["proposal"])]
    if on:
        rows = [r for r in rows if r["start"] <= on <= r["finish"]]
    if count and not rows:
        if skipped:
            raise ValueError("Unreadable records may match. " + warning)
        raise InputError("No match among readable exhibition records. " + warning)
    meta = provenance(SOURCE, OWNER, latest_data=latest)
    meta.update(total=count, returned=len(rows), paging_complete=True, warning=warning,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                today_sydney=today, on=on, stale_returned=sum(r["stale"] for r in rows))
    return result_envelope(sorted(rows, key=lambda r: (r["finish"], r["number"])), meta)


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", help="today (Sydney) or YYYY-MM-DD within reported dates")
    parser.add_argument("--number", help="exact DA or modification number")
    parser.add_argument("--address", help="part of primary property address")
    parser.add_argument("--proposal", help="text in the proposed work description")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        now = datetime.now(timezone.utc)
        return search(args, now.astimezone(ZoneInfo("Australia/Sydney")).date().isoformat(), now)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError, OSError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify Newcastle exhibition data: {exc}",
                              provenance(SOURCE, OWNER))


def main(argv):
    data = query(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Newcastle NSW | {returned} of {total} | Sydney date {today_sydney}".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print("{number} | {application_type} | {start} to {finish} | {address}".format(**row))
            if row["affected_land"]:
                print("Affected land", row["affected_land"])
            print(row["proposal"], "| sync", row["synced_at"],
                  "STALE" if row["stale"] else "", "ENDED" if row["ended_before_today"] else "")
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
