#!/usr/bin/env python3
"""Read one A-League season and check it against the Fixture Download UTC preview."""
import html, re, unicodedata
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

# Reject later pages as well as truncated first pages.
PAGING = re.compile(
    r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)(?:next|prev)(?=[\s"'/>])"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d+\b"""
    r"""|load more""", re.I)

ROOT = "https://fixturedownload.com"
HOST = "fixturedownload.com"
OWNER = "Fixture Download"
CREDIT = "© Fixture Download. Personal non-commercial use only."
NOTE = ("Published fixture times only. No update stamp, live status or confirmation of changes. "
        "Missing scores are unknown. Sydney and Auckland times may differ from venue time.")
FINAL = re.compile(r"(?:Elimination Finals|Semi Finals? W?[12]|Semi Finals|Preliminary Final|Grand Final)")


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


def preview(page, league, year):
    title = f"A-League {league.title()} {year}/{(int(year)+1)%100:02d} fixture and results"
    if (f"<h1> {title}</h1>" not in page or "time zone is not set and will use UTC by default." not in page
            or "</html>" not in page or PAGING.search(page)):
        raise ValueError("Unrecognised season, timezone or paging")
    head, = re.findall(r"<thead>(.*?)</thead>", page, re.S)
    if re.findall(r"<th[^>]*>(.*?)</th>", head) != ["Round Number", "Date", "Location", "Home Team", "Away Team", "Result"]:
        raise ValueError("Changed preview columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", page, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if (not rows and body.strip()) or len(rows) != body.count("<tr"):
        raise ValueError("Incomplete preview table")
    labels = defaultdict(list)
    for row in rows:
        cells = re.findall(r"<td>([^<>]*)</td>", row)
        if len(cells) == 6 and row.count("<td") == 6:
            stage, *key = [html.unescape(c).strip() for c in cells]
            labels[tuple(key)].append(stage)
    return labels, len(rows)


def positive(value):
    return type(value) is int and value > 0


def record(item, year, labels, now, sydney, auckland):
    number, rnd = item["MatchNumber"], item["RoundNumber"]
    home, away, ground = item["HomeTeam"], item["AwayTeam"], item["Location"]
    if (not positive(number) or not positive(rnd) or home == away or
            any(not isinstance(x, str) or not x.strip() or "\ufffd" in x for x in (home, away))):
        raise ValueError("Invalid teams or fixture identifiers")
    stamp = datetime.strptime(item["DateUtc"], "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=timezone.utc)
    if stamp.year not in (int(year), int(year)+1) or stamp.second:
        raise ValueError("Unverified fixture date")
    h, a, winner = item["HomeTeamScore"], item["AwayTeamScore"], item["Winner"]
    if h is None and a is None and winner == "":
        score = "-"
    elif all(type(n) is int and n >= 0 for n in (h, a)) and winner in (home, away, "Draw"):
        score = f"{h} - {a}"
    else:
        raise ValueError("Incomplete score or winner")
    key = (stamp.strftime("%d/%m/%Y %H:%M"), ground or "", home, away, score)
    stage, = labels.get(key, [])
    final = FINAL.fullmatch(stage)
    if not final and not re.fullmatch(r"[1-9][0-9]*", stage):
        raise ValueError("Unverified round")
    issues = []
    if h is not None:
        expected = home if h > a else away if a > h else "Draw"
        if stamp > now:
            raise ValueError("Score contradicts date")
        if winner != expected and not (final and h == a):
            issues.append("Listed winner conflicts with published score. Outcome uncertain.")
    if not final and stage != str(rnd):
        issues.append("Round differs between JSON feed and preview")
    if not ground or ground.upper() in ("TBA", "TBC", "TBD") or "\ufffd" in ground:
        issues.append("Ground unknown")
        ground = None
    placeholder = stamp.hour == stamp.minute == 0
    if placeholder:
        issues.append("Possible placeholder time")
    if stamp < now and h is None:
        issues.append("Past listing without a score")
    return dict(match_number=number, round=rnd, round_label=stage, date_utc=item["DateUtc"],
                sydney=None if placeholder else stamp.astimezone(sydney).isoformat(),
                auckland=None if placeholder else stamp.astimezone(auckland).isoformat(),
                home=home, away=away, ground=ground, home_goals=h, away_goals=a, listed_winner=winner or None,
                issues=issues)


def unique_fields(pairs):
    fields = dict(pairs)
    # A malformed object must stay distinct from JSON null even inside a nullable field.
    return fields if len(fields) == len(pairs) else object()


def fixtures(items, page, league, year, now):
    labels, size = preview(page, league, year)
    if not isinstance(items, list) or not items or not size:
        raise ValueError("No season feed")
    counts = Counter(i["MatchNumber"] for i in items if isinstance(i, dict) and positive(i.get("MatchNumber")))
    sydney, auckland = ZoneInfo("Australia/Sydney"), NZ
    pairs = Counter((i["DateUtc"], i["HomeTeam"], i["AwayTeam"]) for i in items
                    if isinstance(i, dict) and all(isinstance(i.get(k), str) for k in ("DateUtc", "HomeTeam", "AwayTeam")))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            row = record(item, year, labels, now, sydney, auckland)
            if counts[row["match_number"]] != 1 or pairs[row["date_utc"], row["home"], row["away"]] != 1:
                raise ValueError("Duplicate fixture number")
            rows.append(row)
        except (KeyError, TypeError, ValueError, AttributeError):
            number = item.get("MatchNumber") if isinstance(item, dict) else None
            label = f" (match {number})" if positive(number) else ""
            skipped.append(f"Feed row {pos}{label}: unmatched, repeated or unreadable fixture")
    if not rows:
        raise ValueError("Cannot verify any fixtures against the UTC preview")
    rows.sort(key=lambda r: (r["date_utc"], r["match_number"]))
    return rows, skipped, size


def club_matches(term, name):
    club = plain(name)
    # An explicit FC suffix distinguishes Sydney FC from Western Sydney Wanderers.
    if term.endswith(" fc"):
        return term.removesuffix(" fc") == club.removesuffix(" fc")
    return term in club


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("league", choices=("men", "women"))
    parser.add_argument("year", help="Season start year YYYY")
    parser.add_argument("--team", help="Case-insensitive club name fragment")
    rounds = parser.add_mutually_exclusive_group()
    rounds.add_argument("--round", type=int, help="numeric JSON feed round")
    rounds.add_argument("--round-label", help="exact preview round or stage, e.g. Grand Final")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "/sport/football"
    try:
        args = parser.parse_args(argv)
        term = plain(args.team or "")
        if not re.fullmatch(r"20[0-9]{2}", args.year) or (args.round is not None and args.round < 1):
            raise Invalid("Use season start year 20YY and a positive round")
        if args.team is not None and not term:
            raise Invalid("Supply a club name")
        stage = plain(args.round_label)
        if args.round_label is not None and not stage:
            raise Invalid("Supply a preview round label")
        key = f"aleague-{args.league}-{args.year}"
        url = ROOT + "/results/" + key
        feed = ROOT + "/feed/json/" + key
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=700000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested season URL")
        page = raw.decode("utf-8", "replace")
        raw, _, final = nzfetch.fetch_bytes(feed, allowed_hosts={HOST}, timeout=15, max_bytes=300000,
                                            accept="application/json,*/*", expect_json=True)
        if final.partition("#")[0].removesuffix("/") != feed.removesuffix("/"):
            raise ValueError("Redirect changed the requested season URL")
        items = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
        rows, skipped, size = fixtures(items, page, args.league, args.year, datetime.now(timezone.utc))
        results = [r for r in rows if (not args.round or r["round"] == args.round)
                   and (not stage or plain(r["round_label"]) == stage)
                   and (club_matches(term, r["home"]) or club_matches(term, r["away"]))]
        incomplete = bool(skipped or len(items) != size)
        latest = max((r["date_utc"] for r in rows if r["home_goals"] is not None), default=None)
        meta = provenance(url, OWNER, licence=CREDIT, latest_data=latest)
        meta.update(league=args.league, season_start=args.year, feed_url=feed, total=len(items), preview_total=size,
                    returned=len(results), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    partial=bool(incomplete or any(r["issues"] for r in results)), coverage_uncertain=incomplete,
                    warning=NOTE)
        if not results:
            if incomplete:
                return error_envelope(6, "No verified match in incomplete season", meta)
            return error_envelope(2, "No matching club or round in season", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney or Auckland timezone data", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            return error_envelope(2, "Season unavailable", provenance(url, OWNER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify A-League data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], m["feed_url"], "retrieved", m["retrieved_at"])
        print(m["warning"], "Latest scored kickoff", m.get("latest_data", "unknown"))
        print("{returned} matches | {total} feed rows | {preview_total} preview rows | single season".format(**m))
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for r in data["results"]:
            score = "unknown" if r["home_goals"] is None else f'{r["home_goals"]} - {r["away_goals"]}'
            print(r["match_number"], "feed round", r["round"], "preview", r["round_label"], r["home"], "vs", r["away"],
                  r["ground"] or "Ground unknown", "goals", score, "listed winner", r["listed_winner"] or "unknown")
            print("Listed", r["date_utc"], "Sydney", r["sydney"] or "unknown", "Auckland", r["auckland"] or "unknown",
                  *r["issues"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
