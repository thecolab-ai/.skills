#!/usr/bin/env python3
"""Read the default round on the WAFL fixtures page."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

OWNER = "West Australian Football League"
URL = "https://wafl.com.au/fixtures-and-results"
PERTH = timezone(timedelta(hours=8))
NOTE = ("Page-selected rounds only. May include past games. Update time unknown. "
        "Check the fixture page for changes. Null details unknown or inapplicable.")
ERRORS = (ValueError, KeyError, TypeError, IndexError, OverflowError)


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


def text(value):
    require(isinstance(value, str) and value.strip(), "missing name")
    return " ".join(value.split())


def game(raw, get, season, grade, heading):
    def name(key):
        item = get(raw[key])
        return None if item is None else text(get(item["name"]))

    home, away = name("home"), name("away")
    bye, completed, live = (get(raw[k]) for k in ("bye", "completed", "live"))
    require(all(type(flag) is bool for flag in (bye, completed, live))
            and not (live and completed), "unexpected flags")
    require(name("round") == heading, "wrong round")
    row = dict(competition=grade, round=heading, home=home, away=away, bye=bye,
               venue=name("venue"), start_utc=get(raw["start_datetime"]), start_awst=None,
               completed=completed, live=live, home_q4_points=None, away_q4_points=None)
    if bye:
        require(bool(home) != bool(away) and not live, "ambiguous bye")
        return row
    require(home and away and home != away, "missing or repeated club")
    stamp = row["start_utc"]
    if stamp is not None:
        require(isinstance(stamp, str) and stamp.endswith("Z"), "expected UTC start")
        local = datetime.fromisoformat(stamp[:-1] + "+00:00").astimezone(PERTH)
        require(str(local.year) == season, "wrong season")
        row["start_awst"] = local.isoformat()
    if completed:
        for side in ("home", "away"):
            points = get(raw[side + "_4_total"])
            require(type(points) is int and points >= 0, "missing fourth quarter total")
            row[side + "_q4_points"] = points
    return row


def parse(page, year):
    require(page.rstrip().endswith("</html>") and 'rel="next"' not in page and "\ufffd" not in page,
            "incomplete or paged fixtures")
    visible, script = page.split('id="__NUXT_DATA__"')
    data = json.loads(script.split(">", 1)[1].split("</script>", 1)[0])
    require(isinstance(data, list), "changed page data")

    def get(ref):
        require(type(ref) is int and 0 <= ref < len(data), "invalid reference")
        return data[ref]

    root, = [v for v in data if isinstance(v, dict) and {"season", "competitions"} <= v.keys()]
    season = text(get(get(root["season"])["name"]))
    require(re.fullmatch(r"[1-9][0-9]{3}", season) and int(season) <= year + 1, "unexpected season")
    groups = get(root["competitions"])
    tables = re.findall(r"<table\b.*?</table>", visible, re.S)
    require(isinstance(groups, list) and len(groups) == len(tables), "competition count mismatch")
    rows, skipped, totals = [], [], {}
    for ref, table in zip(groups, tables):
        group = get(ref)
        grade = text(get(group["slug"]))
        matches = get(group["matches"])
        require(grade not in totals and isinstance(matches, list)
                and len(matches) == len(re.findall(r"<tr\b[^>]*>\s*<td\b", table)),
                "changed competition or fixture count")
        totals[grade] = len(matches)
        if not matches:
            continue
        heading = text(get(get(group["round"])["name"]))
        seen = set()
        for index, key in enumerate(matches, 1):
            try:
                raw = get(key)
                row = game(raw, get, season, grade, heading)
                identity = (row["home"], row["away"])
                require(identity not in seen, "duplicate match")
                seen.add(identity)
                rows.append(row)
            except ERRORS:
                skipped.append(f"{grade} {heading} row {index}")
    require(rows, "no readable fixtures or byes")
    return season, rows, skipped, totals


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--competition", type=str.casefold, help="exact slug, e.g. league or waflw")
    parser.add_argument("--club", type=str.strip, help="exact club name, either side")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if (args.club is not None and not plain(args.club)) or args.competition == "":
            raise Invalid("Supply nonblank filters")
        page = nzfetch.fetch_text(URL, allowed_hosts={"wafl.com.au"}, timeout=18)
        year = datetime.now(PERTH).year
        season, rows, skipped, totals = parse(page, year)
        matches = [r for r in rows if (not args.competition or args.competition == r["competition"])
                   and (not args.club or plain(args.club) in
                        [plain(r[k]) for k in ("home", "away")])]
        if not matches:
            if skipped:
                raise ValueError(f"No verified match. Skipped {skipped}")
            raise Invalid("No matching fixture or bye in the listed rounds")
        meta = provenance(URL, OWNER)
        notice = NOTE
        if int(season) < year:
            notice += " Stale fixtures. Only a past season is listed."
        if season == "2027" and any(r["round"] == "Round 1" for r in matches):
            notice += " Some 2027 Round 1 dates and times differ from launch articles."
        meta.update(season=season, time_zone="Australia/Perth", total=sum(totals.values()),
                    listed_by_competition=totals, returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, notice=notice)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ERRORS as exc:
        code, message = 6, f"Could not verify fixture page: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print("{season} | {returned} of {total} entries | AWST (UTC+8)".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial, skipped", *m["skipped"])
        for row in data["results"]:
            print(row["competition"], row["round"], end=" | ")
            if row["bye"]:
                print("BYE", row["home"] or row["away"])
                continue
            print(row["home"], "v", row["away"], row["start_awst"] or "time unknown",
                  row["venue"] or "venue unknown", end=" | ")
            if row["completed"]:
                print("completed, Q4 points", row["home_q4_points"], row["away_q4_points"])
            else:
                print("live" if row["live"] else "not marked complete")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
