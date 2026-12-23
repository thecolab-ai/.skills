#!/usr/bin/env python3
"""Find New Zealand vehicle safety recall notices, without identifying a vehicle."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://admin.fuelsaver.govt.nz/GetRecalls.aspx?mode=nzta"
PAGE = "https://www.vehiclerecallsafety.nzta.govt.nz/"
ACTIVE = ("Live", "85 Percent Complete")
ALL = (*ACTIVE, "Recall Complete")
MIN_ROWS = 2539  # Full history observed on 23 December 2026, no server count.


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def term(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("empty search term")
    return value.strip().casefold()


def parse(raw, today):
    if not isinstance(raw, list) or len(raw) < MIN_ROWS:
        raise ValueError("Missing or short NZTA recall history")
    rows = []
    for row in raw:
        if not isinstance(row, dict) or row.get("RecallType") != "Safety Recall" or row.get("Status") not in ALL:
            raise ValueError("Unknown recall type or status")
        item = {}
        for field in ("Make", "Models", "Years", "Statement", "CampaignNumber", "CreatedDate", "Status"):
            if field not in row:
                raise ValueError(f"Missing recall field {field}")
            value = row[field]
            if isinstance(value, str):
                value = value.strip() or None
            if value is not None and not isinstance(value, str):
                raise ValueError(f"Changed recall field {field}")
            if value is None and field not in ("Models", "Years", "Statement"):
                raise ValueError(f"Empty recall field {field}")
            item[field] = value
        stamp = item.pop("CreatedDate")
        recalled = datetime.strptime(stamp, "%Y-%m-%dT00:00:00").date()
        if recalled > today:
            raise ValueError("Future recall date in NZTA history")
        item["recalled"] = recalled.isoformat()
        rows.append(item)
    if {r["Status"] for r in rows} != set(ALL):
        raise ValueError("Incomplete NZTA status coverage")
    return sorted(rows, key=lambda row: row["recalled"], reverse=True)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--make", type=term, help="exact published make")
    parser.add_argument("--model", type=term, help="substring of the model list for this make")
    parser.add_argument("--campaign", type=term, help="exact campaign number")
    parser.add_argument("--include-complete", action="store_true", help="also show Recall Complete notices")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE, "NZ Transport Agency Waka Kotahi", licence="All rights reserved")
    meta["database"] = PAGE
    try:
        args = parser.parse_args(argv)
        if not args.make and not args.campaign:
            raise InputError("Supply --make or --campaign")
        if args.model and not args.make:
            raise InputError("--model needs --make")
        raw = nzfetch.fetch_json(SOURCE, timeout=15, max_bytes=8_000_000,
                                 allowed_hosts={"admin.fuelsaver.govt.nz"})
        today = datetime.now(ZoneInfo("Pacific/Auckland")).date()
        rows = parse(raw, today)
        latest = rows[0]["recalled"]
        meta.update(latest_data=latest, feed_rows=len(rows), paging_complete=True)
        if (today - date.fromisoformat(latest)).days > 90:
            raise ValueError("Possible stale NZTA feed, latest recall over 90 days old")
        selected = rows
        warnings = ["Campaign status alone cannot establish whether a vehicle is affected or repaired."]
        for field, query in (("Make", args.make), ("Models", args.model), ("CampaignNumber", args.campaign)):
            if query is None:
                continue
            if field == "Models":
                missing = sum(not r[field] for r in selected)
                if missing:
                    warnings.append(f"{missing} notices for this make lack model names and cannot match.")
                selected = [r for r in selected if query in (r[field] or "").casefold()]
            else:
                selected = [r for r in selected if r[field].casefold() == query]
            if not selected:
                raise InputError(f"No published {field} match for this search. Individual recall status unknown.")
        statuses = ALL if args.include_complete else ACTIVE
        matches = [r for r in selected if r["Status"] in statuses]
        if not matches:
            warnings.append("All matches are marked Recall Complete. Use --include-complete to view them.")
        meta.update(included_statuses=list(statuses), returned=len(matches),
                    completed_excluded=len(selected) - len(matches), warnings=warnings)
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    result = read(argv)
    m = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"{m['returned']} matching notices ({m['completed_excluded']} completed excluded), "
              f"{m['feed_rows']} feed rows, one response. Latest recall {m['latest_data']}.")
        for warning in m["warnings"]:
            print(warning)
        for row in result["results"]:
            print(f"{row['recalled']} | {row['Status']} | {row['CampaignNumber']} | "
                  f"{row['Make']} {row['Models'] or 'models unknown'} | {row['Years'] or 'years unknown'}")
            print(row["Statement"] or "Statement unknown")
        print(f"NZTA {PAGE} via {SOURCE} retrieved {m['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
