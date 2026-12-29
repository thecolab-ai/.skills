#!/usr/bin/env python3
"""Read the NRL or NRLW ladder for one regular season round."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

URL = "https://www.nrl.com/ladder/"
OWNER = "National Rugby League"
CODES = {"nrl": 111, "nrlw": 161}
STATS = ("played", "wins", "drawn", "lost", "byes", "points for", "points against", "points difference", "points")
NOTE = ("Published ladder order. No update time or independent confirmation that the round is final. "
        "Published form and streak can extend beyond games played this season.")


# The women's tables omit clubProfileUrl. Match full names against the
# nickname in the selected ladder only, never against a partial city name.
CLUB_NAMES = {
    "broncos": "brisbane broncos", "bulldogs": "canterbury bankstown bulldogs",
    "cowboys": "north queensland cowboys", "dragons": "st george illawarra dragons",
    "eels": "parramatta eels", "knights": "newcastle knights",
    "panthers": "penrith panthers", "rabbitohs": "south sydney rabbitohs",
    "raiders": "canberra raiders", "roosters": "sydney roosters",
    "sea eagles": "manly warringah sea eagles", "sharks": "cronulla sutherland sharks",
    "storm": "melbourne storm", "titans": "gold coast titans", "warriors": "new zealand warriors",
}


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


def check_url(requested, final):
    # Compare decoded parameters, including blank filters and repeated values.
    def identity(url):
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict").removesuffix("/")
        return (parts.scheme, parts.netloc.lower(), path,
                parse_qs(parts.query, keep_blank_values=True, errors="strict"))

    if identity(requested) != identity(final):
        raise ValueError("Source changed the requested page or search")


def club(item, position):
    name = item["teamNickname"]
    stats = {key.replace(" ", "_"): item["stats"][key] for key in STATS}
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Missing club nickname")
    if any(type(n) is not int or (n < 0 and k not in ("points_difference", "points")) for k, n in stats.items()):
        raise ValueError("Unexpected ladder statistic")
    if (stats["played"] != stats["wins"] + stats["drawn"] + stats["lost"]
            or stats["points_for"] - stats["points_against"] != stats["points_difference"]):
        raise ValueError("Inconsistent club statistics")
    for key in ("home record", "away record", "form", "streak"):
        value = item["stats"].get(key)
        stats[key.replace(" ", "_")] = value if isinstance(value, str) and value.strip() else None
    return dict(position=position, team=name, **stats)


def parse(page, args, url):
    page = visible_html(page)
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete ladder page")
    raw, = re.findall(r'id="vue-ladder"\s+q-data="([^"]+)"', page)
    data = json.loads(html.unescape(raw))
    requested = CODES[args.competition], args.season, args.round
    selected = data["selectedCompetitionId"], data["selectedSeasonId"], data["selectedRoundId"]
    if selected != requested:
        raise Invalid("League returned a different competition, year or round. Requested ladder unavailable.")
    items = data["positions"]
    if not isinstance(items, list) or len(items) < 4 or data.get("next"):
        raise ValueError("Incomplete standings")
    rows, skipped, seen = [], [], set()
    for i, item in enumerate(items, 1):
        name = item.get("teamNickname") if isinstance(item, dict) else None
        if isinstance(name, str) and name.strip():
            key = plain(name)
            if key in seen:
                raise ValueError("Duplicate teams")
            seen.add(key)
        try:
            rows.append(club(item, i))
        except (KeyError, TypeError, ValueError):
            skipped.append(name if isinstance(name, str) and name.strip() else f"position {i}")
    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)} invalid entries ({', '.join(skipped)}). League totals unverified."
    if not any(r["played"] for r in rows):
        if skipped:
            raise ValueError(note)
        raise Invalid("No games played on this ladder. Positions unknown.")
    if not skipped and (sum(r["wins"] - r["lost"] for r in rows) or sum(r["drawn"] for r in rows) % 2):
        raise ValueError("Inconsistent ladder totals")
    if not skipped and sum(r["points_difference"] for r in rows):
        note += " League points differential does not sum to zero (for example after published penalty adjustments)."
    if any(r["played"] + r["byes"] != args.round for r in rows):
        note += " Games and byes differ from the selected round for some clubs. Standings may be partial."
    query = plain(args.team)
    if query == "nz warriors":
        query = "new zealand warriors"
    matches = [r for r in rows if not query or query in (plain(r["team"]), CLUB_NAMES.get(plain(r["team"])))]
    if not matches:
        if skipped:
            raise ValueError("Cannot verify requested club. " + note)
        raise Invalid("Unknown nickname for this ladder. Choose from " + ", ".join(r["team"] for r in rows))
    meta = provenance(url, OWNER, licence="Personal non-commercial use only",
                      latest_data=f"{args.season} {args.competition.upper()} Round {args.round}")
    meta.update(competition=args.competition.upper(), season=args.season, round=args.round,
                clubs_listed=len(items), total_matches=len(matches), returned=len(matches),
                skipped=len(skipped), skipped_rows=skipped,
                paging_complete=True, updated_at=None, notice=note)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("competition", choices=CODES, type=str.lower)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--team", help="exact nickname or club name e.g. New Zealand Warriors")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not 1000 <= args.season <= 9999 or args.round < 1:
            raise Invalid("Use a four-digit year and a positive round")
        if args.team is not None and not plain(args.team):
            raise Invalid("Supply a club nickname")
        url += "?" + urlencode(dict(competition=CODES[args.competition], season=args.season, round=args.round))
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.nrl.com"}, timeout=12,
                                            max_bytes=2000000, expect_json=False)
        check_url(url, final)
        data = parse(raw.decode("utf-8"), args, url)
    except Invalid as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"Source unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Invalid ladder. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(meta["latest_data"], f"({meta['returned']} of {meta['clubs_listed']} clubs)", meta["notice"])
        print("Rank  Club             Played  Wins Draws Losses Byes   For Against  Diff   Pts  Home     Away     Form     Streak")
        for r in data["results"]:
            print(f"{r['position']:>4}  {r['team']:<16} {r['played']:>6} {r['wins']:>5} {r['drawn']:>5}"
                  f" {r['lost']:>6} {r['byes']:>4} {r['points_for']:>5} {r['points_against']:>7}"
                  f" {r['points_difference']:>5} {r['points']:>5}  {r['home_record'] or '-':<8} "
                  f"{r['away_record'] or '-':<8} {r['form'] or '-':<8} {r['streak'] or '-'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
