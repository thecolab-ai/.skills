#!/usr/bin/env python3
"""Find member markets in the Farmers' Markets New Zealand directory."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.farmersmarkets.org.nz/find-a-market/"
OWNER = "Farmers' Markets New Zealand"
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
TIME = r"(?:[1-9]|1[0-2])(?:[.:][0-5]\d)?(?:am|pm)"
SCHEDULE = re.compile(rf"({'|'.join(DAYS)})s, ({TIME})\s*-\s*({TIME}) ((?:at|on|in) .+)", re.I)
WARNING = "Undated FMNZ member directory only. Seasonal changes, cancellations and holiday hours unconfirmed."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c) and c not in "'’")


def field(pattern, card):
    values = re.findall(pattern, card)
    if len(values) != 1 or not values[0].strip():
        raise ValueError("Missing or repeated market field")
    return " ".join(html.unescape(values[0]).split())


def directory(data):
    data = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)
    if ("</html>" not in data or "\ufffd" in data
            or re.search(r'rel="next"|>Load more<|>Next page<', data, re.I)):
        raise ValueError("Incomplete directory or unexpected pagination")
    parts = re.split(r"<h2\b[^>]*>(North|South) Island Farmers' Markets</h2>", data)
    if len(parts) != 5 or parts[1::2] != ["North", "South"] or "Back to the FMNZ Map!" not in parts[-1]:
        raise ValueError("Missing directory section or footer")
    rows = []
    names = set()
    for island, section in ((parts[1], parts[2]), (parts[3], parts[4])):
        cards = section.split('class="grid-gallery__item-container')[1:]
        if not cards:
            raise ValueError(f"No {island} Island listings found")
        for card in cards:
            name = field(r'<span class="grid-gallery__item-title"[^>]*>([^<]+)</span>', card)
            url = field(r'<a href="(https://[^"\s]+)"[^>]*class="grid-gallery__item-link"', card)
            blurb = field(r'<span class="[^"]*grid-gallery__item-blurb"[^>]*>([^<]+)</span>', card)
            match = SCHEDULE.fullmatch(blurb)
            if not match or name in names:
                raise ValueError("Unexpected market schedule or duplicate name")
            names.add(name)
            day, start, end, location = match.groups()
            rows.append(dict(name=name, island=island, weekday=day, opens=start, closes=end,
                             location=location, schedule=blurb, market_url=url))
    if any(data.count("grid-gallery__item-" + key) != len(rows) for key in ("title", "link", "container")):
        raise ValueError("Unparsed market listings")
    return rows


def fetch():
    return directory(nzfetch.fetch_text(SOURCE, allowed_hosts={"www.farmersmarkets.org.nz"},
                                        timeout=12, max_bytes=2_000_000))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="market name or venue substring")
    parser.add_argument("--day", type=str.lower, choices=DAYS)
    parser.add_argument("--island", type=str.lower, choices=["north", "south"])
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, licence="Copyright Farmers Markets New Zealand")

    try:
        args = parser.parse_args(argv)
        term = fold(args.place.strip()) if args.place is not None else ""
        if args.place is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply a market name or place")
        markets = fetch()
        rows = [r for r in markets
                if (not args.day or args.day == r["weekday"].lower())
                and (not args.island or args.island == r["island"].lower())
                and (term in fold(r["name"]) or term in fold(r["location"]))]
        if not rows:
            raise InputError("No matching FMNZ member listing. Try a broader search.")
        result = result_envelope(rows, dict(meta(), total=len(rows), directory_count=len(markets),
                                            time_zone="Pacific/Auckland", paging_complete=True,
                                            update_date=None, warning=WARNING))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"{len(rows)} of {len(markets)} member listings (complete page, Pacific/Auckland)")
        for row in rows:
            print(f"{row['name']} ({row['island']} Island) — {row['schedule']} — {row['market_url']}")
        print(WARNING)
        print(SOURCE, "retrieved", result["meta"]["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
