#!/usr/bin/env python3
"""Read Lotterywest instant game listings or published odds for one listing."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Lotterywest"
HOST = "www.lotterywest.wa.gov.au"
URL = f"https://{HOST}/games/scratch-n-win"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
COUNT = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
ODDS = r"(?:1 ?in ?)?" + COUNT + r"(?:\.[0-9]+)?"
WITHDRAWN = re.compile(r"</?(?:del|s|strike)\b|<[^>]*\bline-through\b", re.I)
NOTE = ("Published odds are approximate and relate to the whole game across WA. "
        "No information on odds for remaining tickets or availability. "
        "Claim counts may lag. No claim update time supplied.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(source):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", source)).split())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=2000000)
    if "</html>" not in page.lower() or re.search(r"""rel=['"]next['"]""", page):
        raise ValueError("Incomplete or paginated listing")
    return re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)


def unpack(pair, tag):
    if (not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int
            or pair[0] != tag):
        raise ValueError("Invalid catalogue field")
    return pair[1]


def catalogue(page):
    encoded, = [v for v in re.findall(r' props="([^"]+)"', page) if "initialTiles" in v]
    data = json.loads(unescape(encoded))
    items = unpack(data["initialTiles"], 1)
    if not isinstance(items, list) or not items or set(data) != {"initialTiles"}:
        raise ValueError("Unrecognised game list")
    games, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            tile = unpack(item, 0)
            slug, title, stamp = (unpack(tile[k], 0) for k in ("slug", "title", "_updatedAt"))
            if (unpack(tile["_type"], 0) != "scratchNWin" or not re.fullmatch(SLUG, slug)
                    or not isinstance(title, str) or not title.strip()):
                raise ValueError
            datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
            games.append(dict(game=slug, title=title.strip(), listing_updated=stamp, url=URL + "/" + slug))
        except (ValueError, KeyError, TypeError, IndexError):
            skipped.append(f"listing {pos}")
    counts = Counter(g["game"] for g in games)
    skipped.extend(f"duplicate {g['game']}" for g in games if counts[g["game"]] > 1)
    unique = [g for g in games if counts[g["game"]] == 1]
    if not unique:
        raise ValueError("No verifiable listings")
    return unique, skipped, len(items)


def detail(page, game):
    heading, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if (canonical not in (game["url"], game["url"].replace("www.", ""))
            or not text(heading).endswith(" " + game["title"])):
        raise ValueError("Game heading changed")
    intro, remainder = page.split("Prize Information")
    # Keep every visible notice after the first divider, including non-paragraph blocks.
    _, block = re.split(r"<hr\b[^>]*>", intro.split("</h1>")[-1], maxsplit=1, flags=re.I)
    notices, skipped = [], []
    for part in re.split(r"</(?:p|div)>|<hr\b[^>]*>", block, flags=re.I):
        if WITHDRAWN.search(part):
            skipped.append(f"{game['game']} withdrawn claim or end notice")
        elif text(part):
            notices.append(text(part))
    if not any("claimed" in p.casefold() or "not available" in p.casefold() for p in notices):
        skipped.append(f"{game['game']} claim count unknown")
    grid, info = remainder.split("Game Information")
    header, prizes = re.split("Odds of Winning", grid, flags=re.I)
    if text(header) != "Prize levels Number of prizes Total prize pool":
        raise ValueError("Prize columns changed")
    number, = re.findall(r"Game number:\s*([0-9]+) Ticket cost:", text(info))
    # Read the entire final line as plain text. Stripping tags could revive deleted odds.
    field = re.search(r"<br\s*/?>\s*\*?Overall odds:([^<]*)</p>", info)
    if not field or info.count("Overall odds:") != 1:
        raise ValueError("Missing or ambiguous overall odds")
    overall = text(field.group(1))
    if not re.fullmatch(ODDS, overall):
        raise ValueError("Invalid overall odds")
    groups = re.split(r'<div\b[^>]*class="[^"]*\bgrid-cols-4\b[^"]*"[^>]*>', prizes)
    if text(groups[0]):
        raise ValueError("Changed prize rows")
    levels = []
    prize_rows = len(groups) - 1
    for pos, row in enumerate(groups[1:], 1):
        try:
            if WITHDRAWN.search(row):
                raise ValueError
            cells = [text(v) for v in re.findall(r"<span\b[^>]*>(.*?)</span>", row, re.S)]
            if pos == prize_rows and cells == [""] * 4 and not text(row):
                prize_rows -= 1
                continue
            level, count, pool, odds = cells
            if (text(row) != " ".join(cells) or not re.fullmatch(r"\$" + COUNT, level)
                    or not re.fullmatch(COUNT, count) or not re.fullmatch(r"\$" + COUNT, pool)
                    or not re.fullmatch(ODDS, odds)):
                raise ValueError
            levels.append(dict(prize_level=level, prize_count=count, total_pool=pool, odds=odds,
                               odds_format_unclear=not odds.startswith("1 in ")))
        except ValueError:
            skipped.append(f"{game['game']} prize row {pos}")
    if not levels:
        raise ValueError("No readable prize levels")
    game.update(game_number=number, claims_and_end_notices=notices, overall_odds=overall,
                overall_odds_format_unclear=not overall.startswith("1 in "),
                prize_rows=prize_rows, levels=levels)
    return skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--game", help="Exact game slug from the listing")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.game is not None and not re.fullmatch(SLUG, args.game):
            raise Invalid("Supply the exact game slug from the list")
        games, skipped, total = catalogue(fetch(URL))
        if args.game:
            games = [g for g in games if g["game"] == args.game]
            if not games:
                if skipped:
                    raise ValueError("No verified match in partial catalogue")
                raise Invalid("No matching game in the published catalogue")
            url = games[0]["url"]
            skipped.extend(detail(fetch(url), games[0]))
        meta = provenance(url, OWNER)
        meta.update(catalogue=URL, total=total, returned=len(games), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True, warning=NOTE, timezone="Australia/Perth",
                    currency="AUD")
        return result_envelope(games, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify Scratch'n'Win data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "listings. AUD.", m["timezone"], NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for g in data["results"]:
            print(g["game"], g["title"], "listing updated", g["listing_updated"], g["url"])
            if "levels" in g:
                print("Game", g["game_number"], "Overall odds", g["overall_odds"],
                      "(format unclear)" if g["overall_odds_format_unclear"] else "")
                print(*g["claims_and_end_notices"], sep="\n")
                for level in g["levels"]:
                    print("{prize_level} | prizes {prize_count} | pool {total_pool} | odds {odds}".format(**level),
                          "(format unclear)" if level["odds_format_unclear"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
