#!/usr/bin/env python3
"""Read the winners tab for one Australian Mater Lotteries draw."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Mater Foundation"
HOST = "www.materlotteries.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/winners"
GAMES = {"home": ("mater-prize-home", "MPH"), "cars": ("mater-cars-for-cancer", "CFC"),
         "dollar": ("mater-dollar-dream-ticket", "DDT")}
CARD = 'data-id="rafflePrizeCard"'
AEST = timezone(timedelta(hours=10))
WARNING = ("The draw date can be scheduled. A missing main result is unknown. "
           "Results may lag. Counts refer to prize cards unless marked winner count. "
           "Bonus ticket numbers and winner locations omitted. No ticket checking.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def iso(date):
    return datetime.strptime(date.strip(), "%d %B %Y").date().isoformat()


def prize(card, group, major, published):
    # Multi-winner cards hide the individual tickets after the visible count.
    card = card.split("</a>", 1)[0] if "-WinnersToggle" in card else card
    if re.search(r"""<(?:s|strike|del)\b|line-through|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)"""
                 r"""|\shidden\b|aria-hidden\s*=\s*["']?true""", card, re.I):
        raise ValueError
    date = published if group == "main" and "-PrizeDate" not in card else iso(one(r'-PrizeDate\b[^>]*>([^<]+)</div>', card))
    title = unescape(one(r'<h5\b[^>]*-PrizeTitle\b[^>]*>([^<]+)</h5>', card)).strip()
    if not title or "\ufffd" in title or date > datetime.now(AEST).date().isoformat():
        raise ValueError
    single = len(re.findall(r'-WinnerLabelDesktop\b[^>]*>Winner:</div>', card))
    multiple = re.findall(r'-WinnersToggle\b[^>]*>([1-9][0-9,]*) Winners<', card)
    if single == 1 and not multiple:
        count = 1
    elif single == 0 and len(multiple) == 1 and re.fullmatch(r"[1-9][0-9]*(?:,[0-9]{3})*", multiple[0]):
        count = int(multiple[0].replace(",", ""))
    else:
        raise ValueError
    row = dict(kind=group, prize=title, date=date, winner_count=count)
    if group == "main":
        identifier = re.sub(r"^([A-Z]+)\s+(?=[0-9])", r"\1", title)
        if identifier != major or date != published or not single:
            raise ValueError
        ticket = one(r'<span\b[^>]*-TicketNumber\b[^>]*>([0-9]+)</span>', card)
        if not re.search(r'<span\b[^>]*title="' + ticket + r'"[^>]*>' + ticket + r'</span>', card):
            raise ValueError
        row["winning_number"] = ticket
    elif group != "bonus" or "Major Draw" in title:
        raise ValueError
    return row


def parse(page, game, draw, url):
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    path, code = GAMES[game]
    if ("</html>" not in page.lower() or f'href="/{path}/draw/{draw}?tab=winners"' not in page
            or f'href="/{path}/terms-and-conditions/{draw}"' not in page
            or re.search(r'data-id="pagination|rel="next"|>Load more<', page, re.I)):
        raise ValueError("Unexpected draw or incomplete results")
    number = one(r'data-id="prizeDetailsDrawInfo_drawTitle"[^>]*>\s*No\. ([0-9]+)</div>', page)
    date, = {iso(value) for value in re.findall(r'Drawn: <span>([^<]+)</span>', page)}
    total = int(one(r'data-id="winners_count_badge"[^>]*>([0-9]+)</div>', page))
    if number != str(draw) or page.count(CARD) != total or not total:
        raise ValueError("Missing or incomplete prize cards")
    headings = re.split(r'<h2\b[^>]*>(Main Draw Winner|Bonus Draws &amp; Winners)</h2>', page)
    if CARD in headings[0] or len(headings) not in (3, 5) or len(set(headings[1::2])) != len(headings[1::2]):
        raise ValueError("Changed prize headings")
    rows, skipped = [], []
    main = "not listed"
    for heading, block in zip(headings[1::2], headings[2::2]):
        group = "main" if heading == "Main Draw Winner" else "bonus"
        cards = re.split(r'(?=<div\b[^>]*\s' + CARD + ')', block)[1:]
        if not cards or len(cards) != block.count(CARD) or (group == "main" and len(cards) != 1):
            raise ValueError("Changed main or bonus grouping")
        for pos, card in enumerate(cards, 1):
            try:
                rows.append(prize(card, group, f"{code}{draw} Major Draw", date))
                if group == "main":
                    main = "published"
            except ValueError:
                skipped.append(f"{group} prize {pos}")
                if group == "main":
                    main = "unverified"
    if not rows:
        raise ValueError("No readable results. Skipped " + ", ".join(skipped))
    warning = WARNING
    if any(row["date"] > date for row in rows):
        warning += " Mater lists bonus results after the draw date. Dates are as printed."
    meta = provenance(url, OWNER, latest_data=max(r["date"] for r in rows))
    meta.update(game=path, draw=draw, draw_date=date, timezone="Australia/Brisbane", main_result=main,
                currency="AUD", warning=warning, total=total, returned=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--game", choices=GAMES, required=True, help="Mater lottery series")
    parser.add_argument("--draw", type=int, required=True, help="Draw identifier, not ticket number")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.draw <= 999999:
            raise Invalid("Supply a positive draw number of at most six digits")
        url = f"{BASE}/{GAMES[args.game][0]}/draw/{args.draw}?tab=winners"
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=3000000)
        return parse(page, args.game, args.draw, url)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify draw or published winners: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["game"], m["draw"], m["draw_date"], m["timezone"], "AUD. Main result", m["main_result"])
        print(m["returned"], "of", m["total"], "prize cards.", m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print(row["kind"], row["date"], row["prize"], "winner count", row["winner_count"],
                  "winning number " + row["winning_number"] if "winning_number" in row else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
