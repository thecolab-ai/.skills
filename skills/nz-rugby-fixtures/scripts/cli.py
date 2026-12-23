#!/usr/bin/env python3
"""Read one team or round from a Fixture Download rugby season."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://fixturedownload.com/"
OWNER = "Fixture Download"
TERMS = "Personal non-commercial use only. " + ROOT + "terms"
SLUGS = {"super": "super-rugby-pacific", "npc": "nz-provincial-championship", "nrl": "nrl"}
# Minimum verified feed lengths. NRL may append finals after the regular season.
SEASONS = {("super", 2026): 83, ("super", 2027): 85, ("npc", 2026): 77,
           ("nrl", 2026): 213, ("nrl", 2027): 216}
WARNING = ("Third-party schedule, usually updated daily. Update time and season completeness unknown. "
           "Scores may lag. Null scores are unreported. Provisional dates may change.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse_feed(data, year, minimum):
    if not isinstance(data, list) or len(data) < minimum:
        raise ValueError("Missing or short season feed")
    numbers = set()
    rows = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Expected fixture records")
        number, week = item["MatchNumber"], item["RoundNumber"]
        if any(type(n) is not int or n < 1 for n in (week, number)):
            raise ValueError("Unexpected match or round number")
        numbers.add(number)
        home, away, venue = item["HomeTeam"], item["AwayTeam"], item["Location"]
        if any(not isinstance(s, str) or not s.strip() for s in (home, away, venue)):
            raise ValueError("Missing team or venue")
        scores = item["HomeTeamScore"], item["AwayTeamScore"]
        if scores != (None, None) and any(type(s) is not int or s < 0 for s in scores):
            raise ValueError("Incomplete or invalid score")
        stamp = datetime.strptime(item["DateUtc"], "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=timezone.utc)
        if stamp.year != year:
            raise ValueError("Wrong season returned")
        provisional = ("To be announced" in (home, away) or venue in ("TBC", "TBA")
                       or stamp.strftime("%H:%M:%S") == "00:00:00")
        rows.append(dict(match_number=number, round=week, home=home, away=away, venue=venue,
                         home_score=scores[0], away_score=scores[1], provisional=provisional,
                         source_date_utc=stamp.date().isoformat(),
                         kickoff_utc=None if provisional else item["DateUtc"],
                         kickoff_nz=None if provisional else stamp.astimezone(NZ).isoformat()))
    if numbers != set(range(1, len(data) + 1)):
        raise ValueError("Duplicate or missing match number")
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = ROOT

    def fail(code, message, retry=None):
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        else:
            print(f"Fixture Download error {code} - {message}", file=sys.stderr)
        return code

    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("competition", choices=SLUGS, metavar="competition", help="super, npc or nrl")
    parser.add_argument("year", type=int, help="2026, or 2027 for super and nrl")
    parser.add_argument("--team", help="exact feed name, case insensitive")
    parser.add_argument("--round", type=int, help="positive feed round number")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        minimum = SEASONS.get((args.competition, args.year))
        if not minimum:
            raise Invalid("Choose 2026 or 2027 for super and nrl, or 2026 for npc")
        if args.team is None and args.round is None:
            raise Invalid("Select a team or round")
        if args.round is not None and args.round < 1:
            raise Invalid("Round must be positive")
        if args.team is not None and not args.team.strip():
            raise Invalid("Enter a team name")
        slug = f"{SLUGS[args.competition]}-{args.year}"
        url = ROOT + "feed/json/" + slug
        data = nzfetch.fetch_json(url, allowed_hosts={"fixturedownload.com"}, timeout=10, max_bytes=500_000)
        rows = parse_feed(data, args.year, minimum)
        teams = {name for row in rows for name in (row["home"], row["away"])} - {"To be announced"}
        team = (args.team or "").strip().casefold()
        if team and team not in {s.casefold() for s in teams}:
            raise Invalid("Choose a team from " + ", ".join(sorted(teams)))
        matches = [r for r in rows if (not args.round or r["round"] == args.round)
                   and (not team or team in (r["home"].casefold(), r["away"].casefold()))]
        if not matches:
            raise Invalid("No matching fixture in this feed. Check the round and team.")
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return fail(6, f"Cannot verify season feed: {exc}")

    meta = provenance(url, OWNER, licence=TERMS)
    meta.update(competition=args.competition, season=args.year, feed_count=len(rows), matches=len(matches),
                paging_complete=True, partial=True, update_date=None, warning=WARNING,
                preview_url=ROOT + "results/" + slug, timezone="Pacific/Auckland")
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(matches)} matches from {len(rows)} listed (single feed, Pacific/Auckland)")
        print(WARNING)
        for row in matches:
            when = row["kickoff_nz"] or f"{row['source_date_utc']} UTC date, provisional, time unknown"
            score = ("score unknown" if row["home_score"] is None
                     else f"{row['home_score']}–{row['away_score']}")
            print(f"R{row['round']}  {when}  {row['home']} v {row['away']}  {score}  {row['venue']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
