#!/usr/bin/env python3
"""Read the A-League Men or Women 2026/27 season ladder."""
import argparse
import json
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Australian Professional Leagues Company Pty Ltd"
RIGHTS = "© 2026 Australian Professional Leagues Company Pty Ltd ACN 646 799 199. Personal, non-commercial use only."
PAGE = "https://aleagues.com.au/ladders/"
API = "https://match.api.aleagues.football/v1/competitions/"
# Public competition and season identifiers from the two ladder components.
SEASON = "2026/2027"
LADDERS = {
    "women": ("9p3nnxhdjahfn8qswpzy8oyc3", "di1eymkpweljbeck80fwsuiok", 11),
    "men": ("xwnjb1az11zffwty3m6vn8y6", "1ztoqmkrzy1d4ejf5jokthiqc", 12),
}
STATS = ("position", "played", "won", "drawn", "lost", "goalsFor", "goalsAgainst", "goalDifference", "points")
WARNING = "Season standings only. Update time and inclusion of ongoing matches unknown."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(data, league):
    competition, season, size = LADDERS[league]
    meta = data["meta"]
    if (meta["competitionId"] != competition or meta["seasonId"] != season
            or meta["isCurrentSeason"] is not True):
        raise ValueError("2026/27 ladder is no longer current or identifiers have changed")
    entries = data["data"]
    if not isinstance(entries, list) or len(entries) != size or meta.get("next") or data.get("next"):
        raise ValueError("Incomplete or paginated ladder")
    rows = []
    for item in entries:
        team = item["team"]
        name, code = team["officialName"], team["code"]
        stats = {field: item[field] for field in STATS}
        if (not all(isinstance(t, str) and t.strip() and "\ufffd" not in t for t in (name, code))
                or any(type(v) is not int for v in stats.values())
                or any(v < 0 for k, v in stats.items() if k not in ("goalDifference", "points"))
                or item["won"] + item["drawn"] + item["lost"] != item["played"]
                or item["goalsFor"] - item["goalsAgainst"] != item["goalDifference"]):
            raise ValueError("Incomplete or inconsistent team record")
        rows.append(dict(club=name, code=code, **stats))
    if ({r["position"] for r in rows} != set(range(1, size + 1))
            or len({r["club"] for r in rows}) != size or len({r["code"] for r in rows}) != size):
        raise ValueError("Missing or repeated rank or team")
    return sorted(rows, key=lambda row: row["position"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("league", choices=LADDERS, metavar="league", help="men or women")
    parser.add_argument("--club", help="part of the official club name or exact competition code")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        term = args.club.strip().casefold() if args.club is not None else ""
        if args.club is not None and not term:
            raise Invalid("Enter a non-empty club name or code")
        competition, season, _ = LADDERS[args.league]
        url = f"{API}{competition}/ladder?season={season}"
        data = nzfetch.fetch_json(url, allowed_hosts=["match.api.aleagues.football"],
                                  timeout=12, max_bytes=200_000)
        clubs = parse(data, args.league)
        rows = [r for r in clubs if term in r["club"].casefold() or term == r["code"].casefold()]
        if not rows:
            raise Invalid("No matching club on this season's ladder")
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=SEASON)
        meta.update(ladder_url=PAGE, league=args.league, clubs=len(clubs), matches=len(rows),
                    paging_complete=True, updated_at=None, warning=WARNING)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = "Unexpected ladder format" if isinstance(exc, (KeyError, TypeError, AttributeError)) else str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER, licence=RIGHTS),
                                retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{RIGHTS}\n{url} | retrieved {meta['retrieved_at']} | {WARNING}")
        print(f"A-League {args.league.title()} {SEASON} | {len(rows)} of {len(clubs)} clubs")
        print("Club | Pos P W D L GF GA GD Pts")
        for r in rows:
            print(r["club"], "|", *(r[k] for k in STATS))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
