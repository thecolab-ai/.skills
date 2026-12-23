#!/usr/bin/env python3
"""Read ARPANSA's current station observations."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://uvdata.arpansa.gov.au/xml/uvvalues.xml"
NOTICE = ("UV observations courtesy of ARPANSA. © Commonwealth of Australia as represented by "
          "the Australian Radiation Protection and Nuclear Safety Agency (ARPANSA). "
          "Accuracy and availability are not guaranteed. Personal non-commercial use only.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(node, key):
    values = node.findall(key)
    if len(values) != 1 or len(values[0]) or not (values[0].text or "").strip():
        raise ValueError(f"Expected one non-empty {key} per location")
    return values[0].text.strip()


def observation(node, now):
    city = node.get("id", "").strip()
    code = field(node, "name")
    status = field(node, "status").lower()
    if not city or not re.fullmatch("[a-zA-Z]{3}", code) or status not in {"ok", "na"}:
        raise ValueError("Invalid station name, code or detector status")
    row = dict(station=city, code=code, detector_status=status, observed_at=None,
               uv_index=None, unavailable_reason=None)
    if status == "na":
        row["unavailable_reason"] = "detector unavailable"
        return row

    stamp = datetime.strptime(field(node, "utcdatetime"), "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
    value = field(node, "index")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or float(value) == float("inf"):
        raise ValueError(f"Invalid UV Index for {city}")
    if stamp > now:
        raise ValueError(f"Future measurement for {city}")
    row["observed_at"] = stamp.strftime("%Y-%m-%dT%H:%MZ")
    if now - stamp > timedelta(minutes=10):
        row["unavailable_reason"] = "stale measurement (over 10 minutes old)"
    else:
        row["uv_index"] = float(value)
    return row


def parse_feed(xml, station, now):
    root = ET.fromstring(xml)
    if root.tag != "stations" or root.attrib or not len(root) or any(n.tag != "location" for n in root):
        raise ValueError("Expected one complete ARPANSA stations file")
    rows = [observation(node, now) for node in root]
    names = {}
    for row in rows:
        for key in {row["station"].casefold(), row["code"].casefold()}:
            if key in names:
                raise ValueError("Duplicate or ambiguous station identifier")
            names[key] = row
    if station is not None:
        match = names.get(station.strip().casefold())
        if match is None:
            raise InputError("Unknown station. Choose from " + ", ".join(r["station"] for r in rows))
        return [match], len(rows)
    return rows, len(rows)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    latest = sub.add_parser("latest", help="latest unitless UV Index by station", allow_abbrev=False)
    latest.add_argument("--station", help="exact station name or code (default all)")
    latest.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(SOURCE_URL, "ARPANSA", licence="CC BY-NC-ND 4.0")
    meta["notice"] = NOTICE
    try:
        args = parser.parse_args(argv)
        xml = nzfetch.fetch_text(SOURCE_URL, timeout=10, allowed_hosts={"uvdata.arpansa.gov.au"},
                                 max_bytes=128000, encoding="utf-8-sig")
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        rows, total = parse_feed(xml, args.station, now)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Invalid ARPANSA feed: {exc}", meta)
    times = [r["observed_at"] for r in rows if r["observed_at"]]
    if times:
        meta["latest_data"] = max(times)
    meta.update(feed_stations=total, returned=len(rows), paging_complete=True,
                unavailable=sum(r["uv_index"] is None for r in rows))
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    payload = lookup(argv)
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{NOTICE}\n{SOURCE_URL} retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['feed_stations']} stations (single file), UV Index (unitless)")
        for row in payload["results"]:
            value = row["uv_index"] if row["uv_index"] is not None else row["unavailable_reason"]
            print(f"{row['station']} ({row['code']})  {value}  {row['observed_at'] or 'time unknown'}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
