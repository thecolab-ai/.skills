#!/usr/bin/env python3
"""Read Australian international cricket results from a Cricsheet team archive."""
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
import nzfetch

BASE = "https://cricsheet.org/downloads/"
CREDIT = "Cricsheet, Open Data Commons Attribution License 1.0. Filtered match summaries."
NOTICE = ("Historical archive only. Coverage may be incomplete or delayed. Dates as recorded, "
          "year by first listed day. Team order does not identify home or away.")
TEAMS = {"men": "male", "women": "female"}
FORMATS = {"test": "Test", "odi": "ODI", "t20i": "T20"}
ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, NotImplementedError, EOFError, RuntimeError)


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


def require(condition):
    if not condition:
        raise ValueError("Invalid match data")


def outcome(value, teams):
    require(isinstance(value, dict))
    if "winner" in value:
        require(value["winner"] in teams and set(value) <= {"winner", "method", "by"})
        by = value["by"]
        require(isinstance(by, dict) and set(by) in ({"wickets"}, {"runs"}, {"innings", "runs"}))
        require(all(type(v) is int and v > 0 for v in by.values()))
        require(by.get("wickets", 1) <= 10 and by.get("innings", 1) == 1)
        require("method" not in value or value["method"] in ("D/L", "DLS", "VJD"))
    else:
        require(value["result"] in ("no result", "tie", "draw") and set(value) <= {"result", "eliminator"})
        if "eliminator" in value:
            require(value["result"] == "tie" and value["eliminator"] in teams)
    return value


def awards(info):
    players = info.get("player_of_match")
    if isinstance(players, list) and players and all(isinstance(p, str) and p.strip() for p in players):
        return players
    return None


def match_record(item, key, gender, index, today):
    require(item["meta"]["data_version"] == "1.3.0")
    info = item["info"]
    dates, teams, kind = info["dates"], info["teams"], info["match_type"]
    require(isinstance(dates, list) and dates and dates == sorted(set(dates)))
    require(all(date.fromisoformat(d).isoformat() == d and d <= today for d in dates))
    require(isinstance(teams, list) and len(teams) == 2 and teams.count("Australia") == 1)
    require(all(isinstance(t, str) and t.strip() and "\ufffd" not in t for t in teams))
    require(info["team_type"] == "international" and info["gender"] == gender and kind in FORMATS.values())
    require(f"{dates[0]} - international - {kind} - {gender} - {key} - {' vs '.join(teams)}" in index)
    venue = info.get("venue")
    if not isinstance(venue, str) or not venue.strip() or "\ufffd" in venue:
        venue = None
    event = info.get("event")
    # A malformed search field cannot establish that the event did not match.
    if not isinstance(event, dict) or any(
            not isinstance(event.get(k), str) or not plain(event[k]) or "\ufffd" in event[k]
            for k in ("name", "stage", "sub_name") if k == "name" or k in event):
        event = None
    else:
        event = {k: v for k, v in event.items()
                 if k in ("name", "sub_name", "stage", "group", "match_number") and type(v) in (str, int)}
    return dict(match_id=key, dates=dates, match_type=kind, teams=teams, venue=venue,
                outcome=outcome(info["outcome"], teams), event=event, player_of_match=awards(info))


def archive(raw, gender):
    # Even a match starting east of the date line cannot be later than UTC+14.
    today = datetime.now(timezone(timedelta(hours=14))).date().isoformat()
    rows, skipped = [], []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = Counter(z.namelist())
        if (names["README.txt"] != 1 or names["LICENSE.txt"] != 1 or len(names) > 4000
                or sum(f.file_size for f in z.infolist()) > 450_000_000
                or any(f.file_size > 2_000_000 or f.flag_bits & 1 for f in z.infolist())):
            raise ValueError("Unexpected Cricsheet archive layout or size")
        readme = z.read("README.txt").decode()
        total, = re.findall(r"archive contains (\d+) Australia matches of all types\.", readme)
        withheld = re.findall(r"A further (\d+) matches have\s+been withheld", readme)
        if "withheld" in readme and len(withheld) != 1:
            raise ValueError("Changed withholding notice")
        index = set(readme.splitlines())
        ids = re.findall(r"^.+? - international - \w+ - \w+ - (\d+) - ", readme, re.M)
        if len(ids) != int(total) or len(set(ids)) != len(ids):
            raise ValueError("Incomplete or changed match index")
        expected = {key + ".json" for key in ids}
        if set(names) - expected - {"README.txt", "LICENSE.txt"}:
            raise ValueError("Unexpected files outside match index")
        for key in ids:
            name = key + ".json"
            if names[name] != 1:
                skipped.append(dict(match_id=key, reason="Missing or repeated file"))
                continue
            try:
                item = json.loads(z.read(name))
                rows.append(match_record(item, key, gender, index, today))
            except (ValueError, KeyError, TypeError, RecursionError, OverflowError, *ZIP_ERRORS):
                skipped.append(dict(match_id=key, reason="Unreadable or inconsistent match"))
    if not rows:
        raise ValueError("No verifiable matches")
    rows.sort(key=lambda r: (r["dates"][0], r["match_id"]), reverse=True)
    return rows, skipped, int(withheld[0]) if withheld else None


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("team", choices=TEAMS)
    parser.add_argument("--year", help="First match day YYYY")
    parser.add_argument("--opponent", help="Full country or team name, or NZ")
    parser.add_argument("--event", help="Part of an event name or sub-name, or an exact stage")
    parser.add_argument("--type", choices=(*FORMATS, "t20"), type=str.lower)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.year is not None and not re.fullmatch(r"[1-9][0-9]{3}", args.year):
            raise Invalid("Year must be YYYY")
        opponent = plain(args.opponent or "")
        if opponent == "nz":
            opponent = "new zealand"
        if args.type == "t20":
            args.type = "t20i"
        event = plain(args.event)
        if args.event is not None and not event:
            raise Invalid("Supply an event name or stage")
        if args.opponent is not None and (not opponent or opponent == "australia"):
            raise Invalid("Supply the opposing team name")
        if not 1 <= args.limit <= 100 or args.offset < 0:
            raise Invalid("Use limit 1–100 and a nonnegative offset")
        gender = TEAMS[args.team]
        url += f"australia_{gender}_json.zip"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"cricsheet.org"}, timeout=30, max_bytes=16000000)
        if final != url:
            raise ValueError("Unexpected archive redirect")
        rows, skipped, withheld = archive(raw, gender)
        matches = [r for r in rows if (not args.year or r["dates"][0][:4] == args.year)
                   and (not args.type or r["match_type"] == FORMATS[args.type])
                   and (not opponent or opponent in (plain(t) for t in r["teams"]))]
        missing_event = []
        if event:
            missing_event = [r["match_id"] for r in matches if r["event"] is None]
            matches = [r for r in matches if r["event"] and (
                event == plain(r["event"].get("stage"))
                or event in plain(r["event"]["name"])
                or event in plain(r["event"].get("sub_name")))]
        page = matches[args.offset:args.offset+args.limit]
        cursor = args.offset + len(page)
        meta = provenance(url, "Cricsheet", licence=CREDIT, latest_data=max((r["dates"][-1] for r in rows), default=None))
        meta.update(team=args.team, indexed=len(rows)+len(skipped), withheld_in_archive=withheld,
                    skipped_count=len(skipped), skipped=skipped, total=len(matches), returned=len(page),
                    offset=args.offset, next_offset=cursor if cursor < len(matches) else None,
                    partial=bool(skipped or withheld or any(not r["venue"] for r in page)),
                    paging_complete=cursor >= len(matches), warning=NOTICE)
        if missing_event:
            meta["partial"] = True
            meta["warning"] += f" Missing event details for {len(missing_event)} matches: {', '.join(missing_event)}."
            meta["missing_event_ids"] = missing_event
            if not matches:
                return error_envelope(6, "Cannot verify event filter against incomplete event details", meta)
        if not matches and skipped:
            return error_envelope(6, "No verified match in damaged archive", meta)
        if not page:
            message = "Offset past matches" if matches else "No match in archive. Coverage incomplete."
            return error_envelope(2, message, meta)
        return result_envelope(page, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "Cricsheet"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, "Cricsheet"), retry_after=exc.retry_after)
    except (ValueError, *ZIP_ERRORS):
        return error_envelope(6, "Cannot verify Cricsheet archive or match index", provenance(url, "Cricsheet"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"], "retrieved", m["retrieved_at"])
        print("Australia", m["team"], "latest archive match day", m.get("latest_data") or "unknown", m["warning"])
        print("{returned} of {total} matches | offset {offset} | next {next_offset}".format(**m))
        if m["partial"]:
            print("Partial. Withheld in archive", m["withheld_in_archive"] or "not specified",
                  "skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            print(r["match_id"], ", ".join(r["dates"]), r["match_type"], " vs ".join(r["teams"]),
                  r["venue"] or "Ground unknown", json.dumps(r["outcome"], ensure_ascii=False),
                  json.dumps(r["event"], ensure_ascii=False) if r["event"] else "Event unknown",
                  "Player of match: " + ", ".join(r["player_of_match"] or ["unknown"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
