#!/usr/bin/env python3
"""Read NSW RFS incident points from the public CAP distribution."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://www.rfs.nsw.gov.au/feeds/majorIncidentsCAP.xml"
PAGE = "https://www.rfs.nsw.gov.au/fire-information/fires-near-me"
PUBLISHER = "NSW Rural Fire Service"
CREDIT = "© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au."
NOTICE = ("Partial coverage. Incident points can be approximate or council centres. "
          "Points and incident details may update separately. This snapshot omits fire perimeters "
          "and warning areas. Missing listings cannot establish safety.")
EDXL = "{urn:oasis:names:tc:emergency:EDXL:DE:1.0}"
CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
PARAMS = {"CouncilArea": "council", "Status": "incident_status", "Fireground": "size",
          "AlertLevel": "alert_level", "IncidentType": "incident_type",
          "ControlAuthority": "agency", "IsFire": "is_fire"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(node, path):
    children = node.findall(path)
    if len(children) != 1:
        raise ValueError(f"Expected one {path} in RFS report")
    return children[0]


def field(node, key, ns=CAP):
    child = one(node, ns + key)
    if len(child) or not (child.text or "").strip():
        raise ValueError(f"Missing or malformed {key}")
    return child.text.strip()


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return stamp


def parse_incident(obj, sent, now):
    alert = one(obj, f"{EDXL}xmlContent/{EDXL}embeddedXMLContent/{CAP}alert")
    if (field(alert, "status") != "Actual" or field(alert, "scope") != "Public"
            or field(alert, "msgType") not in {"Alert", "Update"}):
        raise ValueError("Unexpected CAP message type or scope")
    info = one(alert, CAP + "info")
    area = one(info, CAP + "area")
    updated = timestamp(field(alert, "sent"))
    expires = timestamp(field(info, "expires"))
    if updated > sent or expires <= max(sent, now):
        raise ValueError("Future or expired incident message")
    pair, radius = field(area, "circle").split()
    lat, lon = map(float, pair.split(","))
    if float(radius) != 0 or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == lon == 0):
        raise ValueError("Expected a valid RFS incident point")
    values = {}
    for parameter in info.findall(CAP + "parameter"):
        key = field(parameter, "valueName")
        if key in PARAMS:
            if key in values:
                raise ValueError(f"Duplicate {key}")
            values[key] = field(parameter, "value")
    if values.keys() != PARAMS.keys() or values["IsFire"] not in {"Yes", "No"}:
        raise ValueError("Incomplete RFS incident parameters")
    return dict(incident_id=field(alert, "incidents"), name=field(info, "headline"),
                location=field(area, "areaDesc"), updated_at=updated.isoformat(),
                message_expires=expires.isoformat(), longitude=lon, latitude=lat,
                link=field(info, "web"), **{PARAMS[k]: v for k, v in values.items()})


def parse_feed(xml, now):
    report = ET.fromstring(xml)
    if (report.tag != EDXL + "EDXLDistribution" or field(report, "distributionStatus", EDXL) != "Actual"
            or field(report, "distributionType", EDXL) != "Report" or "\ufffd" in xml
            or any(n.get("rel") == "next" for n in report.iter())):
        raise ValueError("Unexpected or paged RFS report")
    sent = timestamp(field(report, "dateTimeSent", EDXL))
    if not timedelta(minutes=-2) <= now - sent <= timedelta(minutes=60):
        raise ValueError(f"Stale or future RFS report ({sent.isoformat()}). Incident state unknown")
    rows = [parse_incident(obj, sent, now) for obj in report.findall(EDXL + "contentObject")]
    if (not rows or len({r["incident_id"] for r in rows}) != len(rows)
            or len(report.findall(".//{*}alert")) != len(rows)):
        raise ValueError("Empty, duplicate or incomplete RFS report")
    return sent.isoformat(), rows


def lookup(args):
    xml = nzfetch.fetch_text(SOURCE, timeout=10, allowed_hosts={"www.rfs.nsw.gov.au"}, max_bytes=12000000)
    sent, rows = parse_feed(xml, datetime.now(timezone.utc))
    selected = rows
    if args.council is not None:
        selected = [r for r in rows if r["council"].casefold() == args.council.strip().casefold()]
        if not selected:
            raise InputError("Council label absent from this snapshot. Incident state unknown.")
    if args.bbox:
        west, south, east, north = args.bbox
        selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    meta = provenance(SOURCE, PUBLISHER, licence="CC BY 3.0 Australia", latest_data=sent)
    meta.update(feed_total=len(rows), returned=len(selected), paging_complete=True, partial=True,
                warning=NOTICE, attribution=CREDIT, fires_near_me=PAGE)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--council", help="exact council area label in the current report")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format=json" in argv or "--format=geojson" in argv or any(
        pair in (("--format", "geojson"), ("--format", "json")) for pair in zip(argv, argv[1:]))
    try:
        payload = lookup(parser.parse_args(argv))
    except (nzfetch.FetchError, ValueError, ET.ParseError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence="CC BY 3.0 Australia"),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"RFS report {meta['latest_data']} | retrieved {meta['retrieved_at']} | {SOURCE}")
        print(f"{meta['returned']} of {meta['feed_total']} incident points (single report)")
        print(NOTICE, CREDIT, PAGE, sep="\n")
        for r in payload["results"]:
            print(f"\n{r['name']} | {r['alert_level']} | {r['incident_type']} | {r['incident_status']} | {r['size']}")
            print(f"{r['council']} | {r['location']} | {r['agency']} | updated {r['updated_at']}")
            print(r["link"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
