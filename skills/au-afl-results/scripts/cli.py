#!/usr/bin/env python3
"""Read Australian Football League match results from one AFL Tables season."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

ROOT = "https://afltables.com/afl/"
OWNER = "AFL Tables"
NOTE = ("Published results only. Season coverage may be partial. Dates are venue local. "
        "AFL Tables uses its own round numbers, including Round 1 for Opening Round from 2024.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", text)).split())


def score(row):
    team, scores, points, info = [clean(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
    parts = scores.split()
    if (not team or len(parts) < 4
            or not all(re.fullmatch(r"\d+\.\d+", v) for v in parts[:4])
            or not all(re.fullmatch(r"\(\d+\.\d+\)|\d+\.\d+", v) for v in parts[4:])):
        raise ValueError("Invalid team or goals.behinds")
    goals, behinds = map(int, parts[-1].strip("()").split("."))
    if goals * 6 + behinds != int(points):
        raise ValueError("Inconsistent points")
    return dict(team=team, goals=goals, behinds=behinds, points=int(points),
                quarter_scores=parts[:4], extra_time_scores=[v.strip("()") for v in parts[4:]]), info


def match(table, stage, year):
    first, second = re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)
    a, details = score(first)
    b, outcome = score(second)
    if (a["team"] == b["team"] or "\ufffd" in clean(table) or table.count("<tt>") != 2
            or table.count("<b>Venue:") != 1 or table.count("Match stats") != 1):
        raise ValueError("Unrecognised match rows")
    details_match = re.fullmatch(
        r"[A-Za-z]{3} (\d{2}-[A-Za-z]{3}-\d{4}) [^:]*:\d{2} [AP]M (?:\(\d+:\d{2} [AP]M\) )?(?:Att: ([\d,]+) )?Venue: (.+)", details)
    if not details_match:
        raise ValueError("Unrecognised match details")
    stamp, crowd, venue = details_match.groups()
    played = datetime.strptime(stamp, "%d-%b-%Y").date()
    path, = re.findall(r'href="\.\./(stats/games/\d{4}/\d+\.html)">Match stats</a>', second)
    if (played.year != year or played > datetime.now(timezone.utc).date()
            or not path.startswith(f"stats/games/{year}/") or not path.endswith(played.strftime("%Y%m%d.html"))):
        raise ValueError("Unexpected match date or link")
    if crowd and not re.fullmatch(r"\d{1,3}(?:,\d{3})*", crowd):
        raise ValueError("Invalid attendance")
    return dict(date=played.isoformat(), tables_stage=stage, teams=[a, b], venue=venue,
                result_label=outcome.partition("[")[0].strip(),
                attendance=int(crowd.replace(",", "")) if crowd else None, match_url=ROOT + path)


def parse(page, year):
    page = visible_html(page)
    if (f"{year} Season Scores and Results</h1>" not in page or "</html>" not in page
            or re.search(r"""\srel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Wrong season or incomplete page")
    stage = None
    games = {}
    rounds = []
    skipped = {}
    seen = {}
    markers = ("Match stats", "<b>Venue:", "<tt>")
    remaining = {key: page.count(key) for key in markers}
    position = 0
    for table in re.findall(r"<table\b[^>]*>(?:(?!<table\b).)*?</table>", page, re.S):
        is_game = any(key in table for key in markers)
        if not is_game and "\ufffd" in clean(table):
            # A damaged finals heading could leave the preceding round active.
            raise ValueError("Unreadable season table")
        header = re.search(r"<b>(Round \d+|[A-Za-z ]+ Final)<", table)
        if header:
            stage = header[1]
            if stage.startswith("Round "):
                rounds.append(int(stage.split()[1]))
        if is_game:
            position += 1
            if not stage:
                raise ValueError("Missing game heading")
            for key in markers:
                remaining[key] -= table.count(key)
            try:
                row = match(table, stage, year)
            except ValueError:
                skipped[position] = stage
            else:
                first = seen.setdefault(row["match_url"], position)
                if first == position:
                    games[position] = row
                else:
                    skipped[position] = stage
                    if first in games and games[first] != row:
                        skipped[first] = games.pop(first)["tables_stage"]
            if stage.endswith(" Final"):
                stage = None
    if (not games or any(remaining.values())
            or rounds != list(range(1, len(rounds) + 1))
            or set(rounds) != {int(i) for i in re.findall(r'href="#(\d+)"', page)}):
        raise ValueError("Missing or repeated games or rounds")
    return list(games.values()), [f"{skipped[i]}, game {i} on page" for i in sorted(skipped)]


def club(query, names):
    key = plain(query)
    if key == "gws":
        return "greater western sydney"
    if key == "brisbane":
        options = [plain(n) for n in names if plain(n) in ("brisbane bears", "brisbane lions")]
        if len(options) == 1:
            return options[0]
    return key


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("season", type=int)
    parser.add_argument("--team", help="club name as listed, GWS or Brisbane")
    parser.add_argument("--date", help="local match date YYYY-MM-DD")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--finals", action="store_true")
    stage.add_argument("--tables-round", type=int, help="AFL Tables round number, not official AFL numbering")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "seas/season_idx.html"
    try:
        args = parser.parse_args(argv)
        if not 1990 <= args.season <= datetime.now(timezone.utc).year:
            raise Invalid("Choose an AFL season from 1990 through the current year")
        if args.date is not None:
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date) or date.fromisoformat(args.date).year != args.season:
                    raise ValueError()
            except ValueError:
                raise Invalid("Provide a date in the requested season as YYYY-MM-DD") from None
        if args.team is not None and not plain(args.team):
            raise Invalid("Provide a club name")
        url = ROOT + f"seas/{args.season}.html"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"afltables.com"}, timeout=12, max_bytes=1000000, expect_json=False)
        if final.removesuffix("/") != url.removesuffix("/"):
            raise ValueError(f"Unexpected redirect from {url}")
        page = raw.decode("utf-8", "replace")
        rows, skipped = parse(page, args.season)
        names = {t["team"] for row in rows for t in row["teams"]}
        team = club(args.team, names) if args.team else None
        if team and not skipped and team not in {plain(n) for n in names}:
            raise Invalid("Unknown team. Choose from " + ", ".join(sorted(names)))
        found = [r for r in rows if (not args.finals or r["tables_stage"].endswith(" Final"))
                 and (args.tables_round is None or r["tables_stage"] == f"Round {args.tables_round}")
                 and (not args.date or r["date"] == args.date)
                 and (not team or any(plain(t["team"]) == team for t in r["teams"]))]
        if not found and skipped:
            raise ValueError(f"Unverified match. Skipped {len(skipped)}: " + ", ".join(skipped))
        if not found:
            raise Invalid("No matching published scores. Coverage unknown.")
        meta = provenance(url, OWNER, latest_data=max(r["date"] for r in rows))
        meta.update(season=args.season, listed=len(rows) + len(skipped), total_matches=len(found), returned=len(found),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    paging_complete=True, partial_coverage=True, notice=NOTE)
        data = result_envelope(found, meta)
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. Try a home connection. {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Invalid AFL Tables page. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(f"{meta['returned']} of {meta['listed']} games. Latest verified {meta['latest_data']}.", NOTE)
        if skipped:
            print("Skipped", len(skipped), *skipped)
        for row in data["results"]:
            scores = " v ".join(f"{t['team']} {t['goals']}.{t['behinds']} ({t['points']})" for t in row["teams"])
            print(row["date"], row["tables_stage"], scores, row["venue"], "crowd", row["attendance"] if row["attendance"] is not None else "unknown", row["match_url"])
            print(row["result_label"], "| Cumulative quarters", " v ".join(" ".join(t["quarter_scores"]) for t in row["teams"]))
            if any(t["extra_time_scores"] for t in row["teams"]):
                print("Extra time", " v ".join(" ".join(t["extra_time_scores"]) for t in row["teams"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
