#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-flows."""
from __future__ import annotations

import html, re, unicodedata
import argparse
import csv
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBPipelineConnectionFlowLast31.CSV"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
HEADER = ("GasDate,FacilityName,FacilityId,ConnectionPointName,ConnectionPointId,ActualQuantity,"
          "FlowDirection,State,LocationName,LocationId,Quality,LastUpdated").split(",")
MIN_POINTS = 550
MIN_DAYS = 28
WARNING = ("Coverage compares point and direction pairs observed in this download. "
           "Only OK values are shown in TJ. Missing or flagged quantities are unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def now():
    return datetime.now(AEST)


def parse(text, clock):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected pipeline flow header or encoding")
    points, days = {}, {}
    conflicts = set()
    skipped, sources = [], {}
    count = 0
    for fields in reader:
        count += 1
        raw, name, fid, point, pid = fields[:5] + ["?"] * max(0, 5 - len(fields))
        source = f"line {reader.line_num} {name} ({fid}) point {point} ({pid}) day {raw}"
        if len(fields) != len(HEADER) or any("\ufffd" in field for field in fields):
            skipped.append(source + " (invalid CSV fields)")
            continue
        quantity, direction, state, location, lid, quality, last = fields[5:]
        try:
            if len(raw) != 10 or len(last) != 19:
                raise ValueError("Incomplete date or update time")
            day = datetime.strptime(raw, "%Y/%m/%d").date()
            update = datetime.strptime(last, "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
        except ValueError:
            skipped.append(source + " (invalid date)")
            continue
        key = fid, pid, direction
        identity = dict(pipeline=name, facility_id=fid, point=point, point_id=pid,
                        direction=direction, state=state, location=location, location_id=lid)
        if (not all(v.strip() for v in identity.values()) or not all(i.isdigit() for i in (pid, fid, lid))
                or direction not in ("DELIVERY", "RECEIPT") or quality not in ("OK", "NIL", "OOR", "Not Available")
                or update > clock + timedelta(minutes=5) or update.date() < day):
            skipped.append(source + " (invalid point, quality or update)")
            continue
        if points.setdefault(key, identity) != identity:
            conflicts.add(key)
        records = days.setdefault(day, {})
        if key in records:
            if records[key] is not None:
                skipped.append(sources.pop((day, key)) + " (duplicate)")
            skipped.append(source + " (duplicate)")
            records[key] = None  # Neither duplicate is authoritative.
            continue
        sources[day, key] = source
        usable = quality == "OK" and re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,3})?", quantity)
        records[key] = dict(**identity, gas_day=day.isoformat(), quality=quality,
                            tj=quantity if usable else None, last_updated=update.isoformat())
    for (day, key), source in sources.items():
        if key in conflicts:
            skipped.append(source + " (inconsistent point identity)")
    for day, records in days.items():
        days[day] = {k: v for k, v in records.items() if v and k not in conflicts}
    valid = {key for records in days.values() for key in records}
    points = {k: v for k, v in points.items() if k in valid}
    if not count and text.endswith("\n"):
        return points, days, 0, []
    if not days or not all(days.values()):
        raise ValueError("No verifiable readings for a gas day")
    if (len(points) < MIN_POINTS or not MIN_DAYS <= len(days) <= 31
            or (max(days) - min(days)).days + 1 != len(days)):
        raise ValueError("Short or discontinuous pipeline flow report")
    if max(days) >= clock.date():
        raise ValueError("Future pipeline flow report")
    return points, days, count, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="AEMO pipeline receipts and deliveries", allow_abbrev=False)
    parser.add_argument("--pipeline", help="exact facility name or ID, default all")
    parser.add_argument("--point", help="exact connection point name or ID, default all")
    parser.add_argument("--direction", type=str.upper, choices=("RECEIPT", "DELIVERY"))
    parser.add_argument("--day", help="gas day YYYY-MM-DD, default latest reported")
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-flows: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = plain(args.pipeline) if args.pipeline is not None else None
        point = plain(args.point) if args.point is not None else None
        if point == "":
            raise InputError("Supply the connection point name or ID")
        if term == "":
            raise InputError("Supply the pipeline name or facility ID")
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=16, max_bytes=5_000_000,
                                             allowed_hosts={"nemweb.com.au"})
        if final != SOURCE_URL:
            raise ValueError("Unexpected report redirect")
        text = body.decode("utf-8-sig", "replace")
        points, days, count, skipped = parse(text, now())
        if not count:
            if args.day is not None:
                try:
                    if datetime.strptime(args.day, "%Y-%m-%d").date().isoformat() != args.day:
                        raise ValueError
                except ValueError:
                    raise InputError("Expected --day YYYY-MM-DD") from None
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            meta.update(total=0, returned=0, complete=False,
                        warning="No pipeline flows listed. Coverage and quantities unknown. " + WARNING)
            if args.json:
                print(json.dumps(result_envelope([], meta)))
            else:
                print(meta["warning"], SOURCE_URL, "retrieved", meta["retrieved_at"])
            return 0
        keys = [k for k, r in points.items()
                if (term is None or term in (k[0], plain(r["pipeline"])))
                and (point is None or point in (k[1], plain(r["point"])))
                and (args.direction is None or args.direction == k[2])]
        if not keys and skipped:
            raise ValueError("No verified match in incomplete flow report. " + " | ".join(skipped))
        if not keys:
            raise InputError("Unknown pipeline, point or direction combination. Omit filters to list points.")
        latest = max(d for d in days if any(k in days[d] for k in keys))
        day = next((d for d in days if d.isoformat() == args.day), None) if args.day is not None else latest
        if day is None:
            raise InputError(f"Choose a gas day from {min(days)} to {max(days)}")
        rows = [days[day][k] for k in keys if k in days[day]]
        missing = [points[k] for k in keys if k not in days[day]]
        if not rows:
            raise ValueError(f"No records for selection on {day}. Flow unknown.")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    flagged = sum(r["tj"] is None for r in rows)
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest.isoformat())
    omitted = len(skipped)
    invalid = sum(row["quality"] == "OK" and row["tj"] is None for records in days.values() for row in records.values())
    meta.update(file_latest_day=max(days).isoformat(), first_day=min(days).isoformat(), gas_day=day.isoformat(), total=len(days[day]),
                returned=len(rows), file_rows=count, missing=missing, omitted=omitted,
                skipped=skipped, flagged=flagged, complete=not (missing or flagged or omitted), warning=WARNING)
    if omitted:
        meta["warning"] += f" {omitted} unreadable or conflicting rows omitted across the download."
        meta["warning"] += " " + " | ".join(skipped)
    if invalid:
        meta["warning"] += f" {invalid} blank or invalid OK quantities across the download are unknown."
    if (now().date() - max(days)).days > 2:
        meta["warning"] += " Stale file. Recent flows may be missing."
    if latest < max(days):
        meta["warning"] += (f" The newer gas day {max(days)} is partial. No records for this selection "
                            f"after {latest}. Later flows unknown.")
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        coverage = "partial" if not meta["complete"] else "complete"
        print(f"AEMO gas day {day} | {len(rows)} of {meta['total']} rows | {coverage} selection "
              f"({len(missing)} missing, {flagged} flagged) | latest file day {max(days)}")
        print(meta["warning"])
        print("Pipeline | Point | Location | Direction | TJ | Quality | Last updated AEST")
        for r in rows:
            print(f"{r['pipeline']} ({r['facility_id']}) | {r['point']} ({r['point_id']}) | "
                  f"{r['location']} {r['state']} | {r['direction']} | {r['tj'] or 'unknown'} | "
                  f"{r['quality']} | {r['last_updated']}")
        for r in missing:
            print(f"Missing on {day}: {r['pipeline']} {r['point']} ({r['point_id']}) {r['direction']}")
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
