#!/usr/bin/env python3
"""Read ACT Emergency Services Agency incident listings from the public CAP distribution."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE = "https://data.esa.act.gov.au/feeds/esa-cap-incidents.xml"
PAGE = "https://data.esa.act.gov.au/?fullmap=true"
PUBLISHER = "ACT Emergency Services Agency"
CREDIT = "ACT Emergency Services Agency, CC BY 4.0. Selected dispatch fields and circle centres."
NOTICE = ("Partial coverage of public dispatches only. Updates can lag. Warning and safety status unknown. "
          "Points may represent suburbs. Do not infer exact locations or absence of incidents.")
EDXL = "{urn:oasis:names:tc:emergency:EDXL:DE:1.0}"
CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
PARAMS = {"ResourceStatus": "resource_status", "ControlStatus": "control_status",
          "IncidentType": "incident_type"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(node, path):
    children = node.findall(path)
    if len(children) != 1:
        raise ValueError(f"Expected one {path} in ESA report")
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
    if field(info, "senderName") != PUBLISHER:
        raise ValueError("Unexpected incident publisher")
    started = timestamp(field(alert, "sent"))
    if started > sent + timedelta(minutes=1) or timestamp(field(info, "expires")) <= now:
        raise ValueError("Future or expired incident message")
    pair, radius = field(area, "circle").split()
    lat, lon = map(float, pair.split(","))
    if not 0 <= float(radius) <= 20000 or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == lon == 0):
        raise ValueError("Expected a valid ESA incident point")
    values = {}
    for parameter in info.findall(CAP + "parameter"):
        key = field(parameter, "valueName")
        if key in PARAMS:
            if key in values:
                raise ValueError(f"Duplicate {key}")
            if key == "ControlStatus" and not one(parameter, CAP + "value").text:
                values[key] = None
            else:
                values[key] = field(parameter, "value")
    if values.keys() != PARAMS.keys():
        raise ValueError("Incomplete ESA incident parameters")
    details = {}
    for line in field(info, "description").splitlines():
        key, sep, value = line.partition(":")
        if sep and key in {"Updated", "Agency", "Suburb", "Time of Call"}:
            if key in details or not value.strip():
                raise ValueError("Duplicate or blank ESA dispatch field")
            details[key] = value.strip()
    if len(details) != 4:
        raise ValueError("Missing ESA dispatch field")
    for key in ("Updated", "Time of Call"):
        local = details[key]
        datetime.strptime(local, "%d %b %Y %H:%M:%S" + (".%f" if "." in local else ""))
    return dict(incident_id=field(alert, "identifier"), agency=details["Agency"],
                suburb=details["Suburb"], updated_local=details["Updated"],
                call_local=details["Time of Call"], longitude=lon, latitude=lat,
                **{PARAMS[k]: v for k, v in values.items()})


def parse_feed(xml, now):
    report = ET.fromstring(xml)
    if (report.tag != EDXL + "EDXLDistribution"
            or not field(report, "distributionID", EDXL)
            or field(report, "distributionStatus", EDXL) != "Actual"
            or field(report, "distributionType", EDXL) != "Report" or "\ufffd" in xml
            or any(n.get("rel") == "next" for n in report.iter())):
        raise ValueError("Unexpected or paged ESA report")
    sent = timestamp(field(report, "dateTimeSent", EDXL))
    if not timedelta(minutes=-2) <= now - sent <= timedelta(minutes=5):
        raise ValueError(f"Stale or future ESA report ({sent.isoformat()}). Incident state unknown")
    rows = [parse_incident(obj, sent, now) for obj in report.findall(EDXL + "contentObject")]
    if (not rows or len({r["incident_id"] for r in rows}) != len(rows)
            or len(report.findall(".//{*}alert")) != len(rows)):
        raise ValueError("Empty, duplicate or incomplete ESA report")
    return sent.isoformat(), rows


def lookup(args):
    xml = nzfetch.fetch_text(SOURCE, timeout=10, allowed_hosts={"data.esa.act.gov.au"}, max_bytes=12000000)
    sent, rows = parse_feed(xml, datetime.now(timezone.utc))
    selected = rows
    if args.suburb is not None:
        needle = args.suburb.strip().casefold()
        if not needle:
            raise InputError("Supply a suburb")
        selected = [r for r in rows if needle == r["suburb"].casefold()]
        if not selected:
            raise InputError("Suburb absent from this snapshot. Incident state unknown.")
    if args.bbox:
        west, south, east, north = args.bbox
        selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
    meta = provenance(SOURCE, PUBLISHER, licence="CC BY 4.0", latest_data=sent)
    meta.update(feed_total=len(rows), returned=len(selected), paging_complete=True, partial=True,
                warning=NOTICE, attribution=CREDIT, incident_map=PAGE,
                time_zone="Australia/Sydney (ACT local AEST or AEDT)")
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="case-insensitive exact suburb from report")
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
        payload = error_envelope(code, message, provenance(SOURCE, PUBLISHER, licence="CC BY 4.0"),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"ESA report {meta['latest_data']} | retrieved {meta['retrieved_at']} | {SOURCE}")
        print(f"{meta['returned']} of {meta['feed_total']} CAP listings (single report, ACT local time, AEST or AEDT)")
        print(NOTICE, CREDIT, PAGE, sep="\n")
        for r in payload["results"]:
            print(f"\n{r['incident_type']} | {r['suburb']} | {r['agency']} | {r['incident_id']}")
            print(f"Resources: {r['resource_status']} | Control: {r['control_status'] or 'unknown'}")
            print(f"Call: {r['call_local']} | Updated: {r['updated_local']}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
