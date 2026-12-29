#!/usr/bin/env python3
"""Read advertised public admission prices at Paradice Auckland."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import unstruck_prices, visible_html

BASE = "https://www.paradice.co.nz/"
OWNER = "Paradice Limited"
LICENCE = "© Paradice Limited. No open licence identified."
WARN = "Advertised prices only. Effective dates, session times, availability and checkout totals unknown."
TITLES = {"skating": "ICE SKATING", "laser": "LASER TAG", "golf": "MINI GOLF", "escape": "BREAKOUT"}
SLUGS = {"skating": "ice-skating-{}", "laser": "laser-tag-{}", "golf": "mini-golf", "escape": "escape-rooms"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def activity_name(value):
    aliases = {"ice skating": "skating", "laser tag": "laser", "mini golf": "golf",
               "escape room": "escape", "escape rooms": "escape", "breakout": "escape"}
    key = plain(value)
    return aliases.get(key, key)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.paradice.co.nz"}, max_bytes=800_000, timeout=15)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\u200b", "").split())


def prices(block, activity):
    rows, skipped = [], []
    remaining = list(block)

    def take(pattern, *, skippable=False):
        if not remaining or not re.fullmatch(pattern, remaining[0]):
            raise ValueError(f"Missing or changed price section for {activity}")
        line = remaining.pop(0)
        if "�" in line:
            if skippable:
                return None
            raise ValueError(f"Damaged price section for {activity}")
        return line

    def card(label, unit, boundary=None, *, start=False):
        name = take(label)
        # Keep each card between verified headings. A missing field must
        # never shift an amount or qualifier onto the following offer.
        stop = next((i for i, line in enumerate(remaining) if boundary and re.fullmatch(boundary, line)),
                    len(remaining))
        fields = remaining[:stop]
        del remaining[:stop]
        expected = 3 if start else 2
        if len(fields) > expected or sum(line.count("$") for line in fields) > 1:
            raise ValueError("Unexpected additional price details")
        if (len(fields) != expected or (start and fields[0] != "From")
                or not re.fullmatch(r"\$\d+\.\d\d", fields[-2])
                or not re.fullmatch(unit, fields[-1]) or "�" in fields[-1]):
            skipped.append(f"{name} ({unit})" if activity == "skating" else name)
            return
        row = dict(option=name, price=" ".join(fields[:-1]), basis=fields[-1], conditions=[])
        rows.append(row)
        return row

    notes = []
    if activity == "skating":
        card("ICE SKATING SESSION", "Includes Skate Hire/Helmet", "ICE SKATING SESSION")
        card("ICE SKATING SESSION", "With own skates", "FAMILY PASS")
        card("FAMILY PASS", "Per Family", "See other special priced add-ons[^$]+", start=True)
        notes = [take("See other special priced add-ons[^$]+"), take("Helmets [^$]+")]
    elif activity == "laser":
        card("1 GAME", "Per session", "2 GAMES")
        card("2 GAMES", "Per session", "3 GAMES")
        card("3 GAMES", "Per session", "Unlimited [^$]+")
        nights = take("Unlimited [^$]+", skippable=True)
        unlimited = card("UNLIMITED", "Per session", "UNLIMITED PLAY [^$]+")
        hours = take("UNLIMITED PLAY [^$]+", skippable=True) if remaining else None
        if unlimited and nights and hours:
            unlimited["conditions"] = [nights, hours]
        elif unlimited:
            rows.pop()
            skipped.append("UNLIMITED (missing hours)" if nights else "UNLIMITED (unreadable nights)")
    elif activity == "golf":
        card("1 ROUND", r"\d+ Hole Round", "GOLF & SKATE")
        card("GOLF & SKATE", r"1 Mini Golf \+ Skating", "FAMILY PASS")
        threshold = r"Group Discounts \(\d+ or more players\)"
        card("FAMILY PASS", r"\d+ Adults?, [^$]+", threshold)
        group = take(threshold)
        discount = card(r"GROUP \d+\+", "Per Round")
        if discount:
            if re.search(r"\d+", discount["option"])[0] == re.search(r"\d+", group)[0]:
                discount["conditions"] = [group]
            else:
                rows.pop()
                skipped.append(discount["option"] + " (conflicting thresholds)")
    else:
        card("1-2 PEOPLE", "Per Person", "3-4 PEOPLE")
        card("3-4 PEOPLE", "Per Person", "5-6 PEOPLE")
        card("5-6 PEOPLE", "Per Person", "Group discount price .*")
        line = take(r"Group discount price [^$]*\$?[^$]*", skippable=True)
        if line and re.fullmatch(r"Group discount price \d+ or more \$\d+(?:\.\d{2})? each", line):
            label, amount, unit = line.rsplit(" ", 2)
            rows.append(dict(option=label, price=amount, basis=unit, conditions=[]))
        else:
            skipped.append("Group discount price")
    if remaining or not rows:
        raise ValueError("Unexpected additional details or no verified rates")
    return rows, notes, skipped


def parse(page, venue, activity, now):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    if ("</html>" not in page or re.search(r"""rel=['"]next|[?&]page=\d""", page)):
        raise ValueError("Incomplete or paginated source")
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Missing timezone or future page update")
    warning = WARN
    if now - modified > timedelta(days=180):
        warning += " Page last modified over 180 days ago. Rates may be stale."
    page = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if clean(title) != TITLES[activity] + " " + venue.upper():
        raise ValueError("Wrong venue or activity")
    lines = [clean(body) for _, body in re.findall(r"<(h[1-6]|p)\b[^>]*>(.*?)</\1>", page, re.S)]
    end = "Public Skating Session Times:" if activity == "skating" else "Opening Hours - " + venue.title()
    first = {"skating": "ICE SKATING SESSION", "laser": "1 GAME", "golf": "1 ROUND", "escape": "1-2 PEOPLE"}
    if lines.count(end) != 1:
        raise ValueError("Missing price section boundary")
    start = lines.index(first[activity])
    stop = lines.index(end)
    block = lines[start:stop]
    rows, notes, skipped = prices(block, activity)
    if clean(page).split(end)[0].count("$") != sum(line.count("$") for line in block):
        raise ValueError("Price outside expected cards")

    def sentence(pattern):
        match, = re.findall(pattern, " ".join(lines))
        if "�" in match:
            raise ValueError("Damaged conditions")
        return match

    if activity == "laser":
        notes.append(sentence(r"players aged \d+ and older"))
        notes.append(sentence(r"Each game can accommodate [^.]+\."))
    if activity == "escape":
        notes.append(sentence(r"In teams of \d+-\d+ people, you have \d+ minutes"))
        notes.append(sentence(r"There is no charge for one supervising adult per Escape Room"))
        warning += " Team size wording differs from the first price band. Solo entry unknown."
    if skipped:
        warning += f" Partial prices. Skipped {len(skipped)} unreadable rates: {', '.join(skipped)}."
    return rows, notes, warning, stamp, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("venue", metavar="VENUE", type=plain, help="avondale or botany", choices=("avondale", "botany"))
    parser.add_argument("activity", metavar="ACTIVITY", type=activity_name, help="skating, laser, golf or escape", choices=TITLES)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.venue == "avondale" and args.activity in ("golf", "escape"):
            raise Invalid("Only Botany lists mini golf and escape room prices here")
        url += SLUGS[args.activity].format(args.venue) + "/"
        page = fetch_text(url)
        rows, notes, warning, stamp, skipped = parse(page, args.venue, args.activity, datetime.now(timezone.utc))
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True, venue=args.venue, activity=args.activity,
                    currency="NZD", timezone="Pacific/Auckland", notes=notes, warning=warning)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check public price section: {exc}", provenance(url, OWNER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["venue"], m["activity"], m["returned"], "of", m["total"], "prices on one page | NZD | Pacific/Auckland")
        print("Page modified", m["latest_data"], m["warning"])
        for r in data["results"]:
            print(r["option"], r["price"], r["basis"], *r["conditions"], sep=" | ")
        for note in m["notes"]:
            print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
