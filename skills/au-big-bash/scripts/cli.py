#!/usr/bin/env python3
"""Read recorded Big Bash cricket results from Cricsheet's competition archives."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://cricsheet.org/downloads/"
LEAGUES = {"bbl": ("BBL", "male", "Big Bash League"),
           "wbbl": ("WBB", "female", "Women's Big Bash League")}
LICENCE = "Cricsheet, Open Data Commons Attribution License 1.0, https://cricsheet.org/licensing/"
NOTICE = ("Recorded matches only. Season coverage and update time unknown. "
          "Match dates as published, without times or zones. Latest date covers verified matches across the archive.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_outcome(outcome, teams):
    keys = set(outcome)
    if "winner" in keys:
        require(keys in ({"winner", "by"}, {"winner", "by", "method"})
                and outcome["winner"] in teams, "Unverified winner")
        (unit, margin), = outcome["by"].items()
        require(unit in ("runs", "wickets") and type(margin) is int and margin > 0
                and (unit != "wickets" or margin <= 10), "Unknown margin")
        if "method" in outcome:
            require(outcome["method"] in ("D/L", "DLS"), "Unknown result method")
    elif outcome["result"] == "tie":
        require(keys == {"result"} or (keys == {"result", "eliminator"} and outcome["eliminator"] in teams),
                "Unknown tie-break")
    else:
        require(keys == {"result"} and outcome["result"] == "no result", "Unknown result")


def awards(info):
    players = info.get("player_of_match")
    if isinstance(players, list) and players and all(isinstance(p, str) and p.strip() for p in players):
        return players
    return None


def parse(raw, league, skipped):
    code, gender, name = LEAGUES[league]
    rows = []
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = Counter(archive.namelist())
        require(files["README.txt"] == files["LICENSE.txt"] == 1 and len(archive.infolist()) <= 2000 and
                sum(f.file_size for f in archive.infolist()) <= 150_000_000, "Duplicate or oversized archive")
        index = archive.read("README.txt").decode("utf-8")
        count, = re.findall(r"archive contains (\d+) " + re.escape(name) + r" matches\.", index)
        lines = re.findall(r"^(\d{4}-\d\d-\d\d) - club - " + code + " - " + gender +
                           r" - (\d+) - (.+?) vs (.+)$", index, re.M)
        ids = {key + ".json" for _, key, _, _ in lines}
        require(lines, "Missing match index")
        require(int(count) == len(lines) == len(ids) and set(files) <= ids | {"README.txt", "LICENSE.txt"},
                "Archive contents disagree with match list")
        today = datetime.now(timezone(timedelta(hours=14))).date()
        for day, key, first, second in lines:
            try:
                require(files[key + ".json"] == 1, "Missing or duplicate match file")
                played = date.fromisoformat(day)
                require(played <= today, "Future match result")
                info = json.loads(archive.read(key + ".json"))["info"]
                event, teams, venue = info["event"], info["teams"], info["venue"]
                require(info["dates"] == [day] and first != second and teams == [first, second]
                        and info["gender"] == gender and info["match_type"] == "T20"
                        and event["name"] == name, f"Match {key} disagrees with index")
                require(isinstance(venue, str) and venue.strip() and re.fullmatch(r"20\d\d/\d\d", info["season"]),
                        f"Missing venue or season for {key}")
                start = int(info["season"][:4])
                require(played.year in (start, start + 1) and int(info["season"][-2:]) == (start + 1) % 100,
                        f"Inconsistent season for {key}")
                check_outcome(info["outcome"], teams)
                rows.append(dict(match_id=key, date=day, teams=teams, venue=venue, season=info["season"],
                                 stage=event.get("stage"), match_number=event.get("match_number"), outcome=info["outcome"],
                                 player_of_match=awards(info)))
            except (ValueError, KeyError, TypeError, AttributeError, RuntimeError,
                    zipfile.BadZipFile, EOFError, zlib.error):
                skipped.append(key)
    require(rows, "No verifiable matches")
    return sorted(rows, key=lambda row: row["date"], reverse=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("league", choices=LEAGUES)
    parser.add_argument("--season", help="season, e.g. 2025/26 or 2025–26")
    parser.add_argument("--team", help="case-insensitive team name fragment")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        term = plain(args.team or "")
        if args.team is not None and not term:
            raise Invalid("Enter a nonblank team name")
        if args.season is not None:
            season = re.fullmatch(r"(20[0-9]{2})\s*[-/\u2010-\u2015\u2212]\s*([0-9]{2})", args.season.strip())
            if not season:
                raise Invalid("Use season YYYY/YY or YYYY–YY")
            args.season = "/".join(season.groups())
        code, _, name = LEAGUES[args.league]
        url += code.lower() + "_json.zip"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"cricsheet.org"}, max_bytes=8_000_000, timeout=18)
        require(final == url, "Unexpected archive redirect")
        skipped = []
        rows = parse(raw, args.league, skipped)
        selected = [r for r in rows if (not args.season or r["season"] == args.season)
                    and any(term in plain(team) for team in r["teams"])]
        meta = provenance(url, "Cricsheet", licence=LICENCE, latest_data=rows[0]["date"])
        meta.update(league=name, total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, warning=NOTICE)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unverifiable matches: {', '.join(skipped)}."
        if not selected:
            if skipped:
                return error_envelope(6, "No verified match in damaged archive", meta)
            raise Invalid("No matching archive records. Check team and season. Match coverage unknown.")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "Cricsheet"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Archive unavailable. {exc}", provenance(url, "Cricsheet"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error):
        return error_envelope(6, "Cannot verify Cricsheet match archive or outcomes", provenance(url, "Cricsheet"))


def result_text(outcome):
    if "winner" in outcome:
        (unit, margin), = outcome["by"].items()
        if margin == 1:
            unit = unit.removesuffix("s")
        return f"{outcome['winner']} by {margin} {unit}" + (" " + outcome["method"] if "method" in outcome else "")
    return outcome["result"] + (" | Eliminator " + outcome["eliminator"] if "eliminator" in outcome else "")


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["league"], LICENCE, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "matches. Latest", m.get("latest_data") or "unknown", m["warning"])
        for r in data["results"]:
            print(r["date"], r["season"], r["match_id"], r["stage"] or r["match_number"] or "—",
                  " vs ".join(r["teams"]), r["venue"], result_text(r["outcome"]),
                  "Player of match: " + ", ".join(r["player_of_match"] or ["unknown"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
