#!/usr/bin/env python3
"""Read one season's completed match listings from AFLW Stats."""
import unicodedata
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "aflwstats.com.au"
ROOT = "https://" + HOST
PAGE = ROOT + "/matches"
YEARS = {1: 2017, 2: 2018, 3: 2019, 4: 2020, 5: 2021, 6: 2022,
         7: 2022, 8: 2023, 9: 2024, 10: 2025, 11: 2026}
BADGES = {"Adelaide Crows": "Crows", "Brisbane Lions": "Lions", "Carlton": "Blues",
          "Collingwood": "Magpies", "Essendon": "Bombers", "Fremantle": "Freo",
          "GWS GIANTS": "GIANTS", "Geelong Cats": "Cats", "Gold Coast SUNS": "SUNS",
          "Hawthorn": "Hawks", "Melbourne": "Demons", "North Melbourne": "Kangaroos",
          "Port Adelaide": "Power", "Richmond": "Richmond", "St Kilda": "St Kilda",
          "Sydney Swans": "Swans", "West Coast Eagles": "Eagles", "Western Bulldogs": "Bulldogs"}
ROUND = '<div class="row align-items-center">'
CARD = '<div class="match-information">'
LINK = r'<a class="btn btn-primary" href="/matches/([0-9]+)">Match details</a>'
NOTICE = ("Season listings only. No match date or update timestamp on this page. "
          "Rounds as published. Calendar coverage and corrections unverified.")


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


def clean(value):
    return " ".join(html.unescape(value).split())


def pair(raw, field):
    left, right = re.findall(r'<span class="' + field + r'">([^<]+)</span>', raw)
    return clean(left), clean(right)


def score(club, points, split):
    if (club not in BADGES or not re.fullmatch(r"[0-9]{1,3}", points)
            or not re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}", split)):
        raise ValueError("unrecognised club or score")
    goals, behinds = map(int, split.split("."))
    if int(points) != 6 * goals + behinds:
        raise ValueError("points disagree with goals and behinds")
    return dict(club=club, goals=goals, behinds=behinds, points=int(points))


class CardVisibility(HTMLParser):
    """Track withdrawals on the card, its ancestors and its contents."""
    void = set("area base br col embed hr img input link meta param source track wbr".split())
    hidden = re.compile(r"<(?:s|strike|del)\b|\shidden\b|display\s*:\s*none|line-through|"
                        r"visibility\s*:\s*(?:hidden|collapse)", re.I)

    def __init__(self):
        super().__init__()
        self.stack = []
        self.withdrawn = []

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        parent_hidden, card = self.stack[-1][1:] if self.stack else (False, None)
        hidden = parent_hidden or bool(self.hidden.search(html.unescape(raw)))
        if raw == CARD:
            card = len(self.withdrawn)
            self.withdrawn.append(hidden)
        elif hidden and card is not None:
            self.withdrawn[card] = True
        if tag not in self.void:
            self.stack.append((tag, hidden, card))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def match(raw, label, key, withdrawn):
    if withdrawn or "\ufffd" in html.unescape(raw):
        raise ValueError("withdrawn or unreadable listing")
    roles = re.findall(r'\b(home_team|home_team_score|away_team_score|away_team)"', raw)
    if roles != ["home_team", "home_team_score", "away_team_score", "away_team"]:
        raise ValueError("changed home or away fields")
    home, away = [score(*v) for v in zip(pair(raw, "club_name"), pair(raw, "total_team_score"),
                                         pair(raw, "goal_behinds"))]
    if home["club"] == away["club"]:
        raise ValueError("same club twice")
    mobile, desktop = pair(raw, "badge bg-primary")
    delta = home["points"] - away["points"]
    if delta == 0:
        # Drawn matches can have an away-club 'by 0' mobile badge.
        if desktop != "Match drawn" or mobile not in ("Match drawn", BADGES[away["club"]] + " by 0"):
            raise ValueError("unconfirmed draw")
    else:
        winner = home if delta > 0 else away
        if mobile != desktop or desktop != f"{BADGES[winner['club']]} by {abs(delta)}":
            raise ValueError("winner or margin disagrees with scores")
    return dict(round=label, home=home, away=away, result=desktop, url=f"{PAGE}/{key}")


def parse(page, season):
    page = re.sub(r"<!--.*?-->|<(script|style|template|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count(f"<h1>{YEARS[season]} (Season {season}) Matches</h1>") != 1
            or "</html>" not in page or "<!--" in page or "<footer>" not in page
            or re.search(r"""rel\s*=\s*['"]?next|pagination|load more|[?&]page=""", page, re.I)):
        raise ValueError("wrong, incomplete or paginated season")
    empty_page.no_next_page(page)
    content = page
    prefix, *groups = content.split(ROUND)
    if (not groups or CARD in prefix or len(groups) != content.count('class="round_number"')
            or content.count(CARD) != content.count('class="row match-details"')):
        raise ValueError("unverified round or match boundaries")
    rounds, rows, skipped = [], [], []
    visibility = CardVisibility()
    visibility.feed(content)
    visibility.close()
    if len(visibility.withdrawn) != content.count(CARD):
        raise ValueError("unverified card visibility")
    flags = iter(visibility.withdrawn)
    counts = Counter(re.findall(LINK, content))
    for group in groups:
        header, *cards = group.split(CARD)
        label, = re.findall(r'<div class="round_number">([^<]+)</div>', header)
        label = clean(label)
        if not cards or label in rounds or not re.fullmatch(r"[A-Za-z0-9 &]+", label):
            raise ValueError("missing or duplicate round")
        rounds.append(label)
        for pos, raw in enumerate(cards, 1):
            withdrawn = next(flags)
            ids = re.findall(LINK, raw)
            try:
                if len(ids) != 2 or ids[0] != ids[1] or counts[ids[0]] != 2:
                    raise ValueError("missing, conflicting or duplicate match link")
                rows.append(match(raw, label, ids[0], withdrawn))
            except ValueError as exc:
                skipped.append(dict(round=label, position=pos, match_ids=ids[:2], reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable scores in this season")
    return rounds, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("season", type=int, choices=YEARS, help="AFLW season number, 1 to 11")
    parser.add_argument("--club", help="exact club name or result badge nickname")
    parser.add_argument("--round", help="exact round or week label")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        club = plain(args.club)
        rnd = plain(args.round)
        aliases = {plain(v): name for name, badge in BADGES.items() for v in (name, badge)}
        if args.club is not None and club not in aliases:
            raise Invalid("Use the full club name or result badge nickname")
        if args.round is not None and not rnd:
            raise Invalid("Enter a round label")
        url += f"?select_season={args.season}"
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000, same_page=True)
        rounds, rows, skipped = parse(page, args.season)
        results = [r for r in rows if (not rnd or plain(r["round"]) == rnd)
                   and (not club or aliases[club] in (r["home"]["club"], r["away"]["club"]))]
        final = any(r["round"] == "Grand Final" for r in rows)
        year = YEARS[args.season]
        note = NOTICE if final else NOTICE + " No verified Grand Final listed. Do not infer a champion."
        m = provenance(url, "AFLW Stats", latest_data=f"{year} (Season {args.season})",
                       licence="No open reuse licence identified")
        m.update(season=args.season, year=year, rounds=rounds, grand_final_listed=final,
                 total=len(rows) + len(skipped), returned=len(results), note=note, paging_complete=True,
                 partial=bool(skipped or not final), skipped_count=len(skipped), skipped=skipped)
        if not results:
            if skipped:
                return error_envelope(6, "No verified match in partial results", m)
            return error_envelope(2, "No matching listing. " + note + " Labels: " + ", ".join(rounds), m)
        return result_envelope(results, m)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "AFLW Stats"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, "AFLW Stats"), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify AFLW season ({exc})", provenance(url, "AFLW Stats"))


def line(side):
    return f"{side['club']} {side['goals']}.{side['behinds']} ({side['points']})"


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], m.get("skipped", ""), file=sys.stderr)
    else:
        print("AFLW Stats", m["latest_data"], m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "matches.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["round"], line(r["home"]), "v", line(r["away"]), r["result"], r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
