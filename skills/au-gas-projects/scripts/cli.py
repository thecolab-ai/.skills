#!/usr/bin/env python3
"""Canonical Python CLI for au-gas-projects."""
from __future__ import annotations

import argparse
import csv
import io
from decimal import Decimal
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://nemweb.com.au/Reports/Current/GBB/GasBBFacilityDevelopments.csv"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AEST = timezone(timedelta(hours=10))
HEADER = ("DevFacilityId,ProposedName,EffectiveDate,FacilityType,MinNameplate,MaxNameplate,Location,"
          "PlannedCommissionFrom,PlannedCommissionTo,DevelopmentStage,RelatedFacilityId,"
          "RelatedFacilityName,Comments,ReportingEntity").split(",")
STAGES = ("COMMITTED", "PROPOSED", "CANCELLED", "ENDED")
KINDS = {"PIPE", "BBGPG", "STOR", "PROD", "COMPRESSOR", "LNGIMPORT", "LNGEXPORT"}
WARNING = ("Latest effective submission per ID. Future-only submissions are marked separately. "
           "Planned dates may have passed. Project progress, freshness and missing submissions unknown. "
           "Do not infer operation, supply or completion from the stage.")


def month(raw):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{1,2}", raw):
        raise ValueError("Invalid planned month")
    return datetime.strptime(raw, "%Y-%m").strftime("%Y-%m")


def parse(text, current):
    reader = csv.reader(io.StringIO(text), strict=True)
    if next(reader, None) != HEADER or "\ufffd" in text or not text.endswith("\n"):
        raise ValueError("Unexpected or truncated project report")
    versions = {}
    for fid, name, raw, kind, low, high, place, start, end, stage, related, other, note, entity in reader:
        effective = datetime.strptime(raw, "%d %b %Y %H:%M:%S").replace(tzinfo=AEST)
        history = versions.setdefault(fid, {})
        if (not fid.isdigit() or stage not in STAGES or kind not in KINDS or effective in history
                or not place.strip() or not entity.strip() or month(start) > month(end)
                or not all(re.fullmatch(r"[0-9]+\.[0-9]{3}", q) for q in (low, high))
                or Decimal(low) > Decimal(high)):
            raise ValueError("Duplicate or invalid project submission")
        history[effective] = dict(project_id=fid, name=name.strip() or None, facility_type=kind,
                                  effective=effective.isoformat(), stage=stage, location=place.strip(),
                                  minimum_nameplate=low, maximum_nameplate=high,
                                  unit="TJ" if kind == "STOR" else "TJ/day",
                                  planned_from=month(start), planned_to=month(end), related_ids=related.strip() or None,
                                  related_names=other.strip() or None, comments=note.strip() or None,
                                  reporting_entity=entity.strip())
    if not versions:
        raise ValueError("No project submissions")
    rows = []
    for fid, history in sorted(versions.items()):
        active = [date for date in history if date <= current]
        chosen = max(active) if active else min(history)
        row = history[chosen]
        earlier = sorted({r["name"] for date, r in history.items()
                          if date < chosen and r["name"] and r["name"] != row["name"]})
        later = sorted(date for date in history if date > chosen)
        row.update(earlier_names=earlier, future_only=not active, versions=len(history),
                   next_effective=later[0].isoformat() if later else None,
                   planned_window_past=row["planned_to"] < current.strftime("%Y-%m"))
        rows.append(row)
    if not any(not r["future_only"] for r in rows):
        raise ValueError("No effective submission in file")
    return rows


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gas Bulletin Board facility developments", allow_abbrev=False)
    parser.add_argument("--name", help="substring of current or earlier name, or exact project ID")
    parser.add_argument("--stage", type=str.upper, choices=STAGES)
    parser.add_argument("--json", action="store_true")

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-gas-projects: {message} ({SOURCE_URL})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = args.name.strip().casefold() if args.name is not None else None
        if term == "":
            raise InputError("Supply a project name or ID")
        current = now()
        text = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=1_000_000,
                                  allowed_hosts={"nemweb.com.au"}, encoding="utf-8-sig")
        records = parse(text, current)
        selected = [r for r in records if (not args.stage or args.stage == r["stage"])
                    and (not term or term == r["project_id"]
                         or any(term in n.casefold() for n in [r["name"], *r["earlier_names"]] if n))]
        if not selected:
            raise InputError("No matching development in this file. Some projects have no published name.")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    latest = max(r["effective"] for r in records if not r["future_only"])
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=latest)
    meta.update(total=len(records), returned=len(selected), file_rows=sum(r["versions"] for r in records),
                as_of=current.isoformat(), paging_complete=True, warning=WARNING)
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"AEMO gas developments at {current.isoformat()} | {len(selected)} of {len(records)} IDs "
              f"from {meta['file_rows']} submissions | latest effective date {latest}")
        print(WARNING)
        for r in selected:
            future = "FUTURE ONLY " if r["future_only"] else ""
            past = " (window passed)" if r["planned_window_past"] else ""
            print(f"{r['project_id']} | {r['name'] or 'name unknown'} | {r['facility_type']} | {r['location']} | "
                  f"{future}{r['stage']} effective {r['effective']} | {r['reporting_entity']}")
            print(f"  Nameplate {r['minimum_nameplate']} to {r['maximum_nameplate']} {r['unit']} | "
                  f"planned {r['planned_from']} to {r['planned_to']}{past} | {r['comments'] or '-'}")
            if r["related_ids"] or r["related_names"]:
                print("  Related:", r["related_ids"], r["related_names"])
            if r["earlier_names"]:
                print("  Earlier names:", " / ".join(r["earlier_names"]))
            if r["next_effective"]:
                print("  Next submission effective", r["next_effective"])
        print(f"Retrieved {meta['retrieved_at']} from {SOURCE_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
