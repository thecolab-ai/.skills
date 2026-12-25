#!/usr/bin/env python3
"""Read CYCA's final Sydney Hobart standings for a completed edition."""
import unicodedata
import re
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "feeds.cycaracing.com"
URL = "https://" + HOST + "/v2/races/"
OWNER = "Cruising Yacht Club of Australia"
LICENCE = "CYCA. No open licence identified."
RACES = {2024: 178, 2025: 185}
CATEGORIES = {"irc": ("IRC", "Handicap", "corrected"), "line": ("Line Honours", "Line Honours", "elapsed")}
# Category ID, entries, finishers in each published final table, including ties.
TABLES = {(2024, "irc"): (1001, 78, 56), (2024, "line"): (1000, 104, 74),
          (2025, "irc"): (1052, 103, 76), (2025, "line"): (1051, 128, 93)}
NOTE = ("Final category results only. Durations use DD:HH:MM:SS. IRC times include handicapping. "
        "Check jury notes for adjustments. Race end is the feed timestamp, not a publication date.")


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


def require(ok):
    if not ok:
        raise ValueError("Missing or inconsistent final standings")


def check_race(year, category, race, summary):
    require(race["raceId"] == summary["raceId"] == RACES[year] and race["year"] == year)
    require(race["status"] == "Race completed" and race["isRunning"] is False
            and summary["isEmbargoed"] is False and race["timeZone"] == "Australia/Sydney")
    require(race["endDateUtc"] == summary["currentRaceTimeUtc"]
            and race["endDateTime"] == summary["currentRaceTime"])
    start = datetime(year, 12, 26, 13)
    end = datetime.fromisoformat(race["endDateTime"])
    require(start.isoformat() == race["startDateTime"] and start < end < start + timedelta(days=14))
    for local, key in [(start, "startDateUtc"), (end, "endDateUtc")]:
        require((local - timedelta(hours=11)).isoformat() == race[key])
    require((end - timedelta(hours=11)) <= datetime.now(timezone.utc).replace(tzinfo=None))
    name, kind, _ = CATEGORIES[category]
    table, = [c for c in race["categories"] if c["name"] == name]
    require(table["id"] == TABLES[year, category][0] and table["type"] == kind)
    require(isinstance(table["divisions"], list) and (category == "irc" or table["divisions"] == [""]))
    return start, table["divisions"]


def parse(year, category, start, divisions, entries):
    _, total, finishers = TABLES[year, category]
    require(isinstance(entries, list) and len(entries) == total)
    seen, rows = set(), []
    previous = None
    for i, r in enumerate(entries, 1):
        key = r["raceEntryId"]
        require(type(key) is int and key > 0 and key not in seen)
        seen.add(key)
        for label in ("cmsUrl", "nameRace", "sailNumber"):
            require(isinstance(r[label], str) and r[label].strip() and "\ufffd" not in r[label])
        require(r["cmsUrl"].startswith(f"/the-yachts/{year}/") and r["isRacing"] is False)
        require(r["divisionName"] in divisions and bool(r["divisionName"]) == (category == "irc"))
        require(all(type(r[k]) is bool for k in ("isPenalty", "isRedress", "protestPending")))
        require(r["footnote"] is None or isinstance(r["footnote"], str))
        finished = i <= finishers
        require(r["isFinished"] is finished)
        rank, division_rank = r["catPlace"], r["divPlace"]
        require(type(rank) is int and type(division_rank) is int)
        duration = None
        if finished:
            require(r["status"] == "Finished" and 1 <= division_rank <= finishers)
            delta = datetime.fromisoformat(r["correctedTime"]) - start
            require(timedelta(0) < delta < timedelta(days=14) and not delta.microseconds)
            require(previous is None or previous <= delta)
            require(rank == (rows[-1]["place"] if previous == delta else i))
            previous = delta
            hours, seconds = divmod(delta.seconds, 3600)
            minutes, seconds = divmod(seconds, 60)
            duration = f"{delta.days:02}:{hours:02}:{minutes:02}:{seconds:02}"
        else:
            require(r["status"] in ("Retired - at Port", "Retired - at Sea") and rank == division_rank == 999)
            rank = division_rank = None
        rows.append(dict(entry_id=key, yacht=r["nameRace"], sail=r["sailNumber"], result=r["status"],
                         division=r["divisionName"] or None, place=rank, duration=duration,
                         division_place=division_rank if category == "irc" else None,
                         penalty=r["isPenalty"], redress=r["isRedress"], protest_pending=r["protestPending"],
                         note=r["footnote"]))
    return rows


def get(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1000000, same_page=True))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, choices=RACES, metavar="YEAR", help="2024 or 2025")
    parser.add_argument("category", choices=CATEGORIES, type=str.lower, metavar="CATEGORY", help="irc or line")
    parser.add_argument("--yacht", help="part of a published yacht name")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL + "185", OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        year, category = args.year, args.category
        term = plain(args.yacht) if args.yacht is not None else None
        if term == "":
            raise Invalid("Supply a nonblank yacht name")
        base = URL + str(RACES[year])
        cid, total, finished = TABLES[year, category]
        url = f"{base}/categories/{cid}/results/at/final"
        meta = provenance(url, OWNER, licence=LICENCE)
        race = get(base)
        summary = get(base + "/at/final/summary")
        start, divisions = check_race(year, category, race, summary)
        rows = parse(year, category, start, divisions, get(url))
        matches = [r for r in rows if not term or term in plain(r["yacht"])]
        name, _, measure = CATEGORIES[category]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=race["endDateUtc"] + "Z")
        meta.update(year=year, category=name, time_type=measure, time_unit="DD:HH:MM:SS",
                    race_url=base, start_sydney=start.isoformat() + "+11:00",
                    total=total, finishers=finished, returned=len(matches), paging_finished=True, note=NOTE)
        if not matches:
            raise Invalid("No matching yacht in this final category")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        code, message = 6, f"Could not verify final results ({exc})"
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"])
        print(m["year"], m["category"], m["time_type"], f"{m['returned']}/{m['total']} entries,",
              m["finishers"], "finished, race end", m["latest_data"], "retrieved", m["retrieved_at"])
        print(NOTE)
        for row in data["results"]:
            print(row["yacht"], row["sail"], row["result"], "place", row["place"] or "—", row["duration"] or "—",
                  f"division {row['division']} place {row['division_place'] or '—'}" if row["division"] else "",
                  *(k for k in ("penalty", "redress", "protest_pending") if row[k]), row["note"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
