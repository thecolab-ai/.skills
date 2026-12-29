#!/usr/bin/env python3
"""Read one season of Australian Super Netball from Fixture Download."""
import html, re, unicodedata
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

# Reject later pages as well as truncated first pages.
PAGING = re.compile(
    r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)(?:next|prev)(?=[\s"'/>])"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d+\b""", re.I)

INDEX = "https://fixturedownload.com/sport/netball"
VIEW = "https://fixturedownload.com/view/json/super-netball-{}"
LICENCE = "Personal non-commercial use only. See https://fixturedownload.com/terms"
CITIES = ("Sydney", "Melbourne", "Adelaide", "Brisbane", "Perth", "Hobart", "Darwin")
# The 2018 and 2019 views use the long labels. Later seasons use short ones.
TEAM_NAMES = {
    "adelaide thunderbirds": "thunderbirds", "giants netball": "giants",
    "magpies netball": "magpies", "melbourne vixens": "vixens",
    "nsw swifts": "swifts", "queensland firebirds": "firebirds",
    "sunshine coast lightning": "lightning", "west coast fever": "fever",
}
NOTICE = ("Only listed fixtures. Season coverage may be incomplete. Scores are goals, "
          "not live. Update time unknown. Times are for the selected city.")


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


def team_key(name):
    label = plain(name)
    return TEAM_NAMES.get(label, label)


def parse_row(row, season, zone):
    if not isinstance(row, dict):
        raise ValueError("invalid match")
    for field in ("HomeTeam", "AwayTeam", "Location"):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"missing or invalid {field}")
    home, away = row["HomeTeam"].strip(), row["AwayTeam"].strip()
    if team_key(home) == team_key(away):
        raise ValueError("same team twice")
    number = row.get("RoundNumber")
    if type(number) is not int or number < 1:
        raise ValueError("invalid round")
    try:
        start = datetime.strptime(row.get("DateUtc"), "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        raise ValueError("invalid UTC start") from None
    if start.year != season:
        raise ValueError("start outside season")
    scores = (row["HomeTeamScore"], row["AwayTeamScore"])
    if scores != (None, None) and any(type(v) is not int or v < 0 for v in scores):
        raise ValueError("incomplete or invalid scores")
    winner = row.get("Winner")
    if winner not in (None, ""):
        if scores[0] is None or not isinstance(winner, str):
            raise ValueError("invalid listed winner")
        expected = home if scores[0] > scores[1] else away if scores[1] > scores[0] else "Draw"
        if team_key(winner) != team_key(expected):
            raise ValueError("listed winner conflicts with score")
    return dict(round=number, home=home, away=away, venue=row["Location"].strip(),
                start_utc=start.isoformat().replace("+00:00", "Z"),
                start_local=start.astimezone(zone).isoformat(),
                home_goals=scores[0], away_goals=scores[1], listed_winner=winner or None)


def unique_fields(pairs):
    fields = dict(pairs)
    # A malformed object must stay distinct from JSON null even inside a nullable field.
    return fields if len(fields) == len(pairs) else object()


def parse(page, season, zone):
    page = visible_html(page)
    if re.search(r"<title>\s*(Just a moment|Access Denied|Attention Required)", page, re.I):
        raise nzfetch.Blocked("Access denied")
    title = f"<title>View JSON for the full Super Netball {season} fixture | Fixture Download</title>"
    boxes = re.findall(r"<textarea\b[^>]*>(.*?)</textarea>", page, re.S)
    if (title not in page or len(boxes) != 1 or "</html>" not in page
            or PAGING.search(page)):
        raise ValueError("Expected one full season page. Check year, format and pagination.")
    rows = json.loads(html.unescape(boxes[0]), object_pairs_hook=unique_fields)
    if not isinstance(rows, list) or not rows:
        raise ValueError("No fixture list published or format changed")
    candidates, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            match = parse_row(row, season, zone)
        except (KeyError, ValueError) as exc:
            number = row.get("MatchNumber") if isinstance(row, dict) else None
            label = f" (match {number})" if type(number) is int else ""
            skipped.append(f"row {pos}{label}: {exc}")
            continue
        # The publisher reuses MatchNumber in 2020 and 2021.
        key = (match["round"], frozenset((team_key(match["home"]), team_key(match["away"]))))
        candidates.append((pos, key, match))
    counts = Counter(key for _, key, _ in candidates)
    games = []
    for pos, key, match in candidates:
        if counts[key] > 1:
            skipped.append(f"row {pos}: repeated pairing {match['home']} v {match['away']} in round {key[0]}")
        else:
            games.append(match)
    if not games:
        raise ValueError("No usable fixtures. " + skipped[0])
    return games, skipped


def select(games, args):
    team = team_key(args.team) if args.team else None
    teams = sorted({g[k] for g in games for k in ("home", "away")})
    rounds = sorted({g["round"] for g in games})
    if team and team not in {team_key(t) for t in teams}:
        raise InputError("Team not found. Listed teams: " + ", ".join(teams))
    if args.round and args.round not in rounds:
        raise InputError(f"Round not found. Listed rounds: {rounds}")
    matches = [g for g in games if (not args.round or g["round"] == args.round)
               and (not team or team in (team_key(g["home"]), team_key(g["away"])))]
    if not matches:
        raise InputError("No matching fixtures")
    return matches


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("season", type=int, help="published year from 2018")
    parser.add_argument("--team", help="published short or full name, either side, case insensitive")
    parser.add_argument("--round", type=int, help="published round number including finals")
    parser.add_argument("--city", type=lambda s: plain(s).title(), choices=CITIES, default="Sydney",
                        help="display timezone (default Sydney)")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    meta = {}

    def fail(code, message, retry=None):
        info = meta or provenance(url, "Fixture Download", licence=LICENCE)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, info, retry_after=retry)))
        else:
            print(f"{message} | {url} | retrieved {info['retrieved_at']}", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if not 2018 <= args.season <= datetime.now(timezone.utc).year + 1:
            raise InputError("Choose a published season from 2018 through next year")
        if args.team is not None and not plain(args.team):
            raise InputError("Specify a team")
        if args.round is not None and args.round < 1:
            raise InputError("Specify a positive round")
        zone = ZoneInfo("Australia/" + args.city)
        url = VIEW.format(args.season)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"fixturedownload.com"}, timeout=15, max_bytes=1000000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8", "replace")
        games, skipped = parse(page, args.season, zone)
        meta = provenance(url, "Fixture Download", licence=LICENCE, latest_data=str(args.season))
        meta.update(timezone=zone.key, total=len(games)+len(skipped), partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped), pages=1, paginated=False, note=NOTICE)
        matches = select(games, args)
    except ZoneInfoNotFoundError:
        return fail(3, "Australian time zone data unavailable")
    except InputError as exc:
        if meta.get("partial"):
            return fail(6, f"Cannot verify the requested fixture. Skipped {len(skipped)}: " + " | ".join(skipped))
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, "Fixture Download blocked or rate limited this request", exc.retry_after)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            return fail(2, "Season not found on Fixture Download")
        return fail(5, "Fixture Download unavailable", exc.retry_after)
    except (ValueError, RecursionError) as exc:
        return fail(6, f"Could not read season: {exc}")
    meta["returned"] = len(matches)
    if args.json:
        print(json.dumps(result_envelope(matches, meta), indent=2))
    else:
        print(f"Fixture Download | {url} | retrieved {meta['retrieved_at']}")
        print(f"{args.season} | {zone.key} | {len(matches)}/{meta['total']} rows | single page")
        print(meta["note"])
        if skipped:
            print(f"PARTIAL: skipped {len(skipped)} | " + " | ".join(skipped))
        for g in matches:
            score = ("score unknown" if g["home_goals"] is None
                     else f"{g['home_goals']}–{g['away_goals']}")
            print(f"R{g['round']} {g['start_local']} | {g['home']} v {g['away']} | {score} | {g['venue']}"
                  f" | Listed winner: {g['listed_winner'] or 'unknown'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
