#!/usr/bin/env python3
"""Find VTNZ branches, advertised services and branch alerts in New Zealand."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = ("https://web-admin.vtnz.co.nz/api/branches?populate=mapbox,region,services,contact_info.address.link,"
          "alert&pagination[page]=1&pagination[pageSize]=100")
SITE = "https://branches.vtnz.co.nz/branches/"
NOTE = ("VTNZ directory entries can include closed branches. Read the branch alerts. "
        "Service lists do not establish availability. Hours, bookings and current operating status unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def norm(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def required(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid branch text")
    return value.strip()


def alert_text(block):
    kind = block["type"]
    if kind == "text" and isinstance(block["text"], str):
        return block["text"]
    if kind not in ("list", "list-item", "paragraph", "link") or not isinstance(block["children"], list):
        raise ValueError("Unknown alert format")
    return ("\n" if kind == "list" else "").join(alert_text(c) for c in block["children"])


def branch(entry, now):
    a = entry["attributes"]
    slug = required(a["slug"])
    if a["location_type"] != "branches" or not re.fullmatch(r"[a-zA-Z0-9-]+", slug):
        raise ValueError("Unrecognised branch link")
    stamp = required(a["updatedAt"])
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not stamp.endswith("Z") or updated > now:
        raise ValueError("Invalid or future branch edit")
    point = a["mapbox"]
    x, y = point["longitude"], point["latitude"]
    if (point["geometry_type"] != "Point" or not 165 <= x <= 180 or not -48 <= y <= -33):
        raise ValueError("Invalid NZ branch coordinates")
    services = a["services"]["data"]
    if not isinstance(services, list) or not isinstance(a["alert"], list):
        raise ValueError("Missing service or alert list")
    alerts = []
    for alert in a["alert"]:
        if not isinstance(alert["desc"], list):
            raise ValueError("Missing alert body")
        body = required("\n".join(alert_text(block) for block in alert["desc"]))
        alerts.append(required(alert["heading"]) + " " + body)
    return dict(name=required(a["name"]), address=required(a["contact_info"]["address"]["link"]["label"]),
                region=required(a["region"]["data"]["attributes"]["name"]), url=SITE + slug,
                longitude=x, latitude=y, updated_at=stamp, older_than_year=now - updated > timedelta(days=365),
                services=[required(s["attributes"]["name"]) for s in services] or None, alerts=alerts)


def parse(data, now):
    page = data["meta"]["pagination"]
    records = data["data"]
    if (not isinstance(records, list) or not records or type(page["total"]) is not int
            or page["total"] != len(records) or page["page"] != 1 or page["pageCount"] != 1
            or page["pageSize"] < len(records)):
        raise ValueError("Empty, partial or multi-page VTNZ directory")
    rows = [branch(entry, now) for entry in records]
    if len({r["url"] for r in rows}) != len(rows) or not any(r["services"] for r in rows):
        raise ValueError("Duplicate branches or missing service data")
    return sorted(rows, key=lambda r: r["name"])


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of the name or address")
    parser.add_argument("--region", help="exact VTNZ region name")
    parser.add_argument("--service", help="exact service name, e.g. Driver Licensing")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(SOURCE, "Vehicle Testing New Zealand Limited", licence="© VTNZ, reuse terms unknown")
    try:
        args = parser.parse_args(argv)
        for value in (args.query, args.region, args.service):
            if value is not None and not norm(value.strip()):
                raise Invalid("Blank filter. Omit unused filters.")
        data = nzfetch.fetch_json(SOURCE, allowed_hosts={"web-admin.vtnz.co.nz"}, timeout=12, max_bytes=2_000_000)
        rows = parse(data, datetime.now(timezone.utc))
        meta.update(source_count=len(rows), paging_complete=True, notice=NOTE,
                    latest_data=max(r["updated_at"] for r in rows),
                    unlisted_services_count=sum(r["services"] is None for r in rows))
        for value, field in ((args.region, "region"), (args.service, "services")):
            if value is None:
                continue
            def values(row):
                return [row[field]] if field == "region" else row[field] or []

            choices = sorted({v for r in rows for v in values(r)})
            rows = [r for r in rows if any(norm(value.strip()) == norm(v) for v in values(r))]
            if not rows:
                raise Invalid(f"No matching {field}. Listed for this selection: " + ", ".join(choices))
        if args.query:
            rows = [r for r in rows if any(norm(args.query.strip()) in norm(r[k]) for k in ("name", "address"))]
            if not rows:
                raise Invalid("No matching VTNZ branch name or address for this selection")
        if args.bbox:
            w, s, e, n = args.bbox
            rows = [r for r in rows if w <= r["longitude"] <= e and s <= r["latitude"] <= n]
            if not rows:
                raise Invalid("No VTNZ branch matches in this box. Coverage unknown.")
        meta["returned"] = len(rows)
        if args.format == "geojson":
            features = []
            for row in rows:
                coords = [row.pop("longitude"), row.pop("latitude")]
                features.append(dict(type="Feature", properties=row, geometry=dict(type="Point", coordinates=coords)))
            return geojson_envelope(features, meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify VTNZ directory: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"VTNZ {m['returned']}/{m['source_count']} branches, one page. {NOTE}")
        print(f"Services unlisted at {m['unlisted_services_count']} branches across the directory.")
        for r in data["results"]:
            print(r["name"], r["region"], r["address"], r["url"], sep=" | ")
            print("Edited", r["updated_at"], "(over a year ago)" if r["older_than_year"] else "")
            for alert in r["alerts"]:
                print(alert)
            print("Listed services:", ", ".join(r["services"] or ["unknown"]))
        print(f"Retrieved {m['retrieved_at']} from {SOURCE}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
