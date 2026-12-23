#!/usr/bin/env python3
"""Read recorded New Zealand international or Super Smash outcomes by start year."""
import argparse
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import date
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://cricsheet.org/downloads/"
LICENCE = "Cricsheet, Open Data Commons Attribution License 1.0 (https://cricsheet.org/licensing/)"
SERIES = {"international": "new_zealand", "smash": "ssm"}
WARNING = ("Partial archive, not live. Matches may be missing, withheld or added later. "
           "Dates are local to the match venue.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def index(archive, series, gender):
    files = archive.infolist()
    names = {f.filename for f in files}
    if (len(names) != len(files) or len(files) > 5000 or "README.txt" not in names
            or any(f.file_size > 3_000_000 for f in files)):
        raise ValueError("Missing or unexpected archive members")
    text = archive.read("README.txt").decode()
    expected = re.search(r"archive contains ([\d,]+) (New Zealand|Super Smash) matches", text)
    if not expected or expected[2] != ("New Zealand" if series == "international" else "Super Smash"):
        raise ValueError("Unknown Cricsheet index")
    entries = {}
    for line in text.splitlines():
        if not re.match(r"^\d{4}-", line):
            continue
        start, kind, fmt, sex, mid, pair = line.split(" - ")
        teams = pair.split(" vs ")
        if (len(teams) != 2 or not all(teams) or sex != gender or not mid.isdecimal() or mid in entries
                or date.fromisoformat(start).isoformat() != start):
            raise ValueError("Bad archive index row")
        if series == "international":
            if kind != series or "New Zealand" not in teams or fmt not in ("Test", "T20", "ODI"):
                raise ValueError("Unexpected international match")
        elif kind != "club" or fmt != "SSM":
            raise ValueError("Unexpected Super Smash match")
        entries[mid] = (start, teams, kind, "T20" if fmt == "SSM" else fmt)
    if (not entries or len(entries) != int(expected[1].replace(",", ""))
            or names - {"README.txt", "LICENSE.txt"} != {mid + ".json" for mid in entries}):
        raise ValueError("Empty or incomplete Cricsheet archive")
    return entries


def match(raw, mid, entry, gender):
    start, teams, kind, fmt = entry
    info = json.loads(raw)["info"]
    dates = info["dates"]
    if (not isinstance(dates, list) or not dates or dates[0] != start or dates != sorted(dates)
            or any(date.fromisoformat(day).isoformat() != day for day in dates)
            or info["teams"] != teams or info["gender"] != gender
            or info["team_type"] != kind or info["match_type"] != fmt):
        raise ValueError("Match disagrees with archive index")
    outcome = info["outcome"]
    if "winner" in outcome:
        by = outcome["by"]
        if (outcome["winner"] not in teams or "result" in outcome
                or set(by) not in ({"runs"}, {"wickets"}, {"innings", "runs"})
                or not all(type(v) is int and v > 0 for v in by.values())):
            raise ValueError("Unknown winning side or margin")
    elif outcome["result"] not in ("draw", "tie", "no result"):
        raise ValueError("Unknown match outcome")
    for key in ("eliminator", "bowl_out"):
        if key in outcome and outcome[key] not in teams:
            raise ValueError("Unexpected tie-break result")
    return dict(match_id=mid, teams=teams, dates=dates, match_type=fmt, venue=info.get("venue") or None,
                season=info.get("season"), event=info.get("event"), outcome=outcome)


def results(raw, args):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = index(archive, args.series, args.gender)
        rows = []
        for mid, entry in entries.items():
            start, teams, _, _ = entry
            if start[:4] == args.year and any(args.team in t.casefold() for t in teams):
                rows.append(match(archive.read(mid + ".json"), mid, entry, args.gender))
        if not rows:
            raise Invalid("No matching records. Coverage is incomplete.")
        latest = max(entry[0] for entry in entries.values())
        return sorted(rows, key=lambda row: row["dates"][0], reverse=True), len(entries), latest


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=SERIES, metavar="series", help="international or smash")
    parser.add_argument("gender", choices=("female", "male"), metavar="gender", help="female or male")
    parser.add_argument("year", help="calendar year in which the match started")
    parser.add_argument("--team", help="substring of either team name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{4}", args.year) or (args.team is not None and not args.team.strip()):
            raise Invalid("Use YYYY and a non-empty team filter")
        args.team = (args.team or "").strip().casefold()
        url += f"{SERIES[args.series]}_{args.gender}_json.zip"
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=["cricsheet.org"], timeout=20, max_bytes=15_000_000)
        rows, total, latest = results(raw, args)
        meta = provenance(url, "Cricsheet", licence=LICENCE, latest_data=latest)
        meta.update(series=args.series, gender=args.gender, archive_total=total, matches=len(rows),
                    partial=True, paging_complete=True, warning=WARNING)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError, EOFError,
            zipfile.BadZipFile, zlib.error, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = "Invalid or incomplete Cricsheet data" if code == 6 else str(exc)
        result = error_envelope(code, msg, provenance(url, "Cricsheet", licence=LICENCE),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{LICENCE} | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} of {total} records | latest archive start {latest} | {WARNING}")
        for r in rows:
            print(", ".join(r["dates"]), " vs ".join(r["teams"]), r["match_type"],
                  r["venue"] or "venue unknown", json.dumps(r["outcome"]), sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
