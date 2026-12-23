#!/usr/bin/env python3
"""Read the recent results window for one Lotterywest game."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Lotterywest"
HOST = "www.lotterywest.wa.gov.au"
URL = f"https://{HOST}/api/games"
ZONE = "Australia/Perth"
AWST = timezone(timedelta(hours=8), "AWST")
# Game ID, title, main and extra ball counts, divisions, maximum usual gap in days.
GAMES = {
    "super66": (2115, "Super66", 6, 0, 5, 7),
    "cash-3": (2116, "Cash 3", 3, 0, 3, 1),
    "saturday-lotto": (5127, "Saturday Lotto", 6, 2, 6, 7),
    "oz-lotto": (5130, "OZ Lotto", 7, 3, 7, 7),
    "powerball": (5132, "Powerball", 7, 1, 9, 7),
    "set-for-life": (5237, "Set for Life", 7, 2, 8, 1),
    "millionaire-medley": (5303, "Millionaire Medley", 6, 2, 6, 3),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def numbers(row, key, size):
    balls = row[key]
    if not isinstance(balls, dict) or len(balls) != size:
        raise ValueError
    ordered = [balls[str(i + 1)] for i in range(size)]
    if (any(not re.fullmatch(r"[0-9]{1,2}", ball) for ball in ordered)
            or ", ".join(ordered) != row[key + "_display"]):
        raise ValueError
    return ordered


def checked_row(row, game, today):
    game_id, _, main, extras, divisions, _ = GAMES[game]
    num = row["draw_num"]
    if (type(num) is not int or num <= 0 or row["game"] != game_id
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["draw_date"])
            or date.fromisoformat(row["draw_date"]) > today):
        raise ValueError
    winning = numbers(row, "winning_numbers", main)
    extra = numbers(row, "supplementary_numbers", extras)
    if not extras:
        if any(len(digit) != 1 for digit in winning):
            raise ValueError
    else:
        balls, additional = set(map(int, winning)), set(map(int, extra))
        if 0 in balls | additional or len(balls) != main or len(additional) != extras:
            raise ValueError
        if game != "powerball" and balls.intersection(additional):
            raise ValueError
    prizes = row["divisions"]
    if not isinstance(prizes, dict) or len(prizes) != divisions:
        raise ValueError
    amounts = {}
    for i in range(1, divisions + 1):
        p = prizes[str(i)]
        for field in ("each", "pool", "wa", "winners"):
            pattern = r"[0-9]+(?:\.[0-9]{1,2})?" if field in ("each", "pool") else r"[0-9]+"
            if not re.fullmatch(pattern, str(p[field])):
                raise ValueError
        if int(p["wa"]) > int(p["winners"]):
            raise ValueError
        amounts[str(i)] = dict(each=p["each"], pool=p["pool"], wa=p["wa"], winners=p["winners"])
    return dict(draw_number=num, draw_date=row["draw_date"], winning_numbers=winning,
                supplementary_numbers=[] if game == "powerball" else extra,
                powerball=extra[0] if game == "powerball" else None, divisions=amounts)


def parse(payload, game, draw, today):
    game_id, title, _, _, _, gap = GAMES[game]
    try:
        group = payload["data"][str(game_id)]
        records = group["results"]
        if (group["title"] != title or not isinstance(records, list) or not records
                or any(obj.get(k) for obj in (payload, payload["data"], group)
                       for k in ("next", "next_page", "has_more"))):
            raise ValueError
    except (TypeError, KeyError, ValueError, AttributeError):
        raise ValueError("Missing or changed game or results window")
    counts = Counter(str(r.get("draw_num")) for r in records if isinstance(r, dict))
    rows, skipped = [], []
    for pos, entry in enumerate(records, 1):
        label = f"row {pos}"
        try:
            if isinstance(entry, dict) and type(entry.get("draw_num")) is int:
                label += f" draw {entry['draw_num']}"
                if counts[str(entry["draw_num"])] != 1:
                    raise ValueError
            rows.append(checked_row(entry, game, today))
        except (ValueError, KeyError, TypeError):
            skipped.append(label)
    if not rows:
        raise ValueError("No verifiable draws. Skipped " + ", ".join(skipped))
    rows.sort(key=lambda r: r["draw_date"], reverse=True)
    newest = date.fromisoformat(rows[0]["draw_date"])
    selected = [r for r in rows if draw is None or draw == r["draw_number"]]
    if not selected:
        if skipped:
            raise ValueError("Draw unavailable in partial window. Skipped " + ", ".join(skipped))
        raise Invalid("No matching draw in the published window for this game")
    warnings = ["Recent window only. Results may lag. No ticket validation."]
    stale = (today - newest).days > gap
    if stale:
        warnings.append("Possibly stale. The newest readable draw exceeds the usual draw interval.")
    if game == "set-for-life":
        warnings.append("Divisions 1 and 2 involve instalments. Feed amounts are not immediate payouts. "
                        "See https://www.lotterywest.wa.gov.au/games/set-for-life")
    meta = provenance(URL, OWNER, latest_data=newest.isoformat())
    meta.update(game=title, results_url=f"https://{HOST}/results/{game}", timezone=ZONE, currency="AUD",
                total=len(records), returned=len(selected), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped) or stale, possibly_stale=stale, paging_complete=True, warnings=warnings)
    return result_envelope(selected, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--game", choices=GAMES, required=True)
    parser.add_argument("--draw", type=int, help="Draw number within the recent window")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.draw is not None and args.draw <= 0:
            raise Invalid("Supply a positive draw number")
        payload = nzfetch.fetch_json(URL, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
        return parse(payload, args.game, args.draw, datetime.now(AWST).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["game"], m["results_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "draws.", m["timezone"], *m["warnings"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["draw_date"], "Draw", row["draw_number"], "Winning numbers", *row["winning_numbers"])
            if row["powerball"]:
                print("Powerball", row["powerball"])
            if row["supplementary_numbers"]:
                print("Supplementary", *row["supplementary_numbers"])
            for i, p in row["divisions"].items():
                print(f"  Div {i}  AUD {p['each']} each, pool {p['pool']}, winners {p['winners']} (WA {p['wa']})")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
