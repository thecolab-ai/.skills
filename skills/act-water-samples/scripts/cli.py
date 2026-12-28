#!/usr/bin/env python3
"""Read the 2026–27 ACT lake and river microbial results by reporting date."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/h2te-g7yz.json"
TOTALS = BASE + "?$select=count(*),count(micro_result),max(:updated_at)"
URL = BASE + "?$select=row_id,date,site,name,location_1,micro_result,micro_compliance,:updated_at&$limit=2001&$order=row_id"
TZ = "Australia/Sydney"
SITES = 17
NOTE = ("Dated Micro fields only. Units and NS meaning unspecified. No live water quality, final "
        "compliance, opening or safety information.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def site_text(value):
    term = re.sub(r"\s*&\s*", " & ", plain(value)).strip()
    return re.sub(r"\band\b", "&", term)


def coordinates(point):
    if point is None:
        return None, None
    if not isinstance(point, dict) or point.get("type") != "Point":
        raise ValueError("Unexpected site geometry")
    lon, lat = point["coordinates"]
    if (type(lon) not in (int, float) or type(lat) not in (int, float)
            or not -180 <= lon <= 180 or not -90 <= lat <= 90):
        raise ValueError("Invalid site coordinates")
    return lon, lat


def parse(total, data, now, skipped=None, coordinate_issues=None):
    if skipped is None:
        skipped = []
    if coordinate_issues is None:
        coordinate_issues = []
    if data == [] and total == {"count": "0", "count_micro_result": "0"}:
        return {}
    if (not isinstance(data, list) or not 1 <= len(data) <= 2000
            or set(total) != {"count", "count_micro_result", "max_updated_at"}
            or total["count"] != str(len(data))):
        raise ValueError("Incomplete or oversized season table")
    stamp = total["max_updated_at"]
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now + timedelta(minutes=5):
        raise ValueError("Invalid source update time")
    ids = Counter(r["row_id"] for r in data if isinstance(r, dict) and isinstance(r.get("row_id"), str))
    records, sites = {}, {}
    populated = uncertain = 0
    latest_revision = None
    for index, row in enumerate(data, 1):
        info = row if isinstance(row, dict) else {}
        value, compliance = info.get("micro_result"), info.get("micro_compliance")
        populated += value is not None
        try:
            revision = datetime.fromisoformat(info[":updated_at"].replace("Z", "+00:00"))
            if revision.tzinfo is None:
                raise ValueError("Inconsistent row update time")
            if latest_revision is None or revision > latest_revision:
                latest_revision = revision
            day = datetime.strptime(info["date"], "%Y-%m-%dT00:00:00.000").date()
            code, name = info["site"], info["name"]
            if (not code.strip() or not name.strip() or info["row_id"] != day.strftime("%Y%m%d") + code
                    or ids[info["row_id"]] != 1 or sites.get(code, name) != name):
                raise ValueError("Inconsistent or duplicate site record")
            # A scheduled entry omits both Micro keys, including on future dates.
            if "micro_result" not in info and "micro_compliance" not in info:
                if set(info) - {"row_id", "date", "site", "name", ":updated_at", "location_1"}:
                    raise ValueError("Unrecognised scheduled sample")
                sites[code] = name
                continue
            if (not isinstance(value, str) or not re.fullmatch(r"NS|<?[0-9]+", value)
                    or compliance not in ("Yes", "No")):
                raise ValueError("Incomplete or changed Micro fields")
            if day > now.date() or day > updated.astimezone(now.tzinfo).date():
                raise ValueError("Future result")
            try:
                lon, lat = coordinates(info.get("location_1"))
            except (ValueError, KeyError, TypeError):
                lon = lat = None
                coordinate_issues.append(f"{day} {code} {name}: invalid site coordinates")
            sites[code] = name
            records.setdefault(day, []).append(dict(date=day.isoformat(), site=code, name=name,
                                                    micro_result=value, micro_compliance=compliance,
                                                    longitude=lon, latitude=lat))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            uncertain += value is None
            skipped.append(f"row {index} {info.get('row_id', '?')} {info.get('name', '?')}: {exc}")
    # Check all readable timestamps, even when a row's other fields were bad.
    if latest_revision != updated:
        raise ValueError("Inconsistent snapshot update")
    # Missing values can explain a count difference only on explicitly rejected rows.
    count = total["count_micro_result"]
    if (not isinstance(count, str) or not re.fullmatch(r"[0-9]+", count)
            or not populated <= int(count) <= populated + uncertain or len(sites) > SITES):
        raise ValueError("Inconsistent season snapshot")
    if not records and (skipped or len(sites) != SITES or len({r["date"] for r in data}) * SITES != len(data)):
        raise ValueError("Unrecognised or incomplete scheduled samples")
    return records


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1000000,
        accept="application/json,*/*", expect_json=True)
    requested, received = urlsplit(url), urlsplit(final)
    if (received._replace(query="", fragment="") != requested._replace(query="")
            or parse_qs(received.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("ACT dataset or query changed on redirect")
    return json.loads(raw.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="exact site code or part of a name")
    dates = parser.add_mutually_exclusive_group()
    dates.add_argument("--history", action="store_true", help="all populated dates, newest first")
    add_spatial_arguments(parser)
    dates.add_argument("--date", type=date.fromisoformat, help="published date YYYY-MM-DD (default latest)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "ACT Government", licence="ACT Government. No dataset-specific licence stated.")
    try:
        args = parser.parse_args(argv)
        fragment = plain(args.site)
        term = site_text(args.site)
        if args.site is not None and not term:
            raise InputError("Supply a site name fragment or exact code")
        total, = fetch(TOTALS)
        time.sleep(1)
        data = fetch(URL)
        now = datetime.now(ZoneInfo(TZ))
        skipped, coordinate_issues = [], []
        records = parse(total, data, now, skipped, coordinate_issues)
        incomplete = sorted(d.isoformat() for d, group in records.items() if len(group) != SITES)
        meta.update(partial=bool(skipped or incomplete or coordinate_issues), coordinate_issues=coordinate_issues,
                    skipped=skipped, skipped_count=len(skipped),
                    incomplete_dates=incomplete, history=args.history)
        if not records:
            meta.update(latest_data=None, portal_update=total.get("max_updated_at"), timezone=TZ,
                        season_rows=len(data), published_rows=0, paging_complete=True, reported_dates=0,
                        sites_per_date=SITES, unit=None, report_date=None, returned=0,
                        limitation="No sample results listed. Water quality unknown. " + NOTE)
            return output([], meta, args.format)
        last = max(records)
        stale = (now.date() - last).days > 10
        day = args.date or last
        meta.update(retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    latest_data=last.isoformat(), portal_update=total["max_updated_at"], timezone=TZ,
                    season_rows=len(data), published_rows=int(total["count_micro_result"]), paging_complete=True,
                    reported_dates=len(records), sites_per_date=SITES, unit=None, limitation=("Latest report over ten days old. " if stale else "") + NOTE)
        if day not in records:
            if skipped:
                raise ValueError("Cannot verify requested date in partial season")
            raise InputError("No published Micro fields for that date in this season")
        found = []
        for d in sorted(records, reverse=True) if args.history else [day]:
            for r in records[d]:
                if (term != plain(r["site"]) and term not in site_text(r["name"])
                        and fragment not in plain(r["name"])):
                    continue
                if args.bbox or args.format == "geojson":
                    west, south, east, north = args.bbox or (-180, -90, 180, 90)
                    if r["longitude"] is None:
                        skipped.append(f"{r['date']} {r['site']} {r['name']}: missing coordinates")
                        continue
                    if not (west <= r["longitude"] <= east and south <= r["latitude"] <= north):
                        continue
                found.append(r)
        meta.update(report_date=None if args.history else day.isoformat(), returned=len(found),
                    partial=bool(skipped or incomplete or coordinate_issues), skipped_count=len(skipped))
        if not found:
            if skipped or incomplete:
                raise ValueError("Cannot verify a match in the partial season")
            raise InputError("No matching site. Omit --site and --bbox to list all reporting sites.")
        return output(found, meta, args.format)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Check ACT season data ({exc})", meta)


def output(rows, meta, fmt):
    if fmt == "geojson":
        return geojson_envelope([
            dict(type="Feature", properties=r,
                 geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
            for r in rows], meta)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        scope = "History" if m["history"] else m["report_date"] or "Undated"
        print(f"{scope} {TZ} | {m['returned']} records | {m['limitation']}")
        if m["partial"]:
            print("Partial season. Skipped", m["skipped_count"], *m["skipped"])
            print("Incomplete dates", *m["incomplete_dates"])
            for issue in m["coordinate_issues"]:
                print("Map warning:", issue)
        for row in data["results"]:
            print(row["date"], row["site"], row["name"], "| Micro Result", row["micro_result"],
                  "| Micro Compliance", row["micro_compliance"])
            if row["longitude"] is not None:
                print("Longitude", row["longitude"], "latitude", row["latitude"])
        print(f"{m['licence']} | {URL} | updated {m['portal_update'] or 'unknown'} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
