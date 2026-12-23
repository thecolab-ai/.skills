#!/usr/bin/env python3
"""Read Seqwater's public dam levels table."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.seqwater.com.au/dam-levels"
AEST = timezone(timedelta(hours=10))
HEADINGS = ["Dam", "Full supply volume (ML)", "Current volume (ML)",
            "% Full", "Latest observation", "Comment"]
MIN_DAMS = 25


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def volume(value):
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:, ?[0-9]{3})+) ML", value):
        raise ValueError(f"Expected whole megalitres, got {value!r}")
    return int(value[:-3].replace(",", "").replace(" ", ""))


def parse_row(row, now):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
    if len(cells) != 6 or row.count("<td") != 6:
        raise ValueError("Incomplete dam row")
    first = re.search(r'<a href="/dams/[^"]+"[^>]*>(.*?)</a>', cells[0], re.S)
    if not first or not clean(first[1]):
        raise ValueError("Missing dam name")
    name = clean(first[1])
    notes = clean(cells[0][first.end():]).removesuffix("Historical levels").strip()
    full, current, percent, observation, comment = map(clean, cells[1:])
    if not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?%", percent) or not volume(full):
        raise ValueError(f"Invalid capacity for {name}")
    observed = datetime.strptime(observation, "%I:%M%p %d/%m/%Y").replace(tzinfo=AEST)
    if observed > now + timedelta(minutes=5):
        raise ValueError(f"Future observation for {name}")
    return {
        "dam": name, "full_supply_ml": volume(full), "current_ml": volume(current),
        "percent_full": float(percent[:-1]), "observed_at": observed.isoformat(),
        "stale": now - observed > timedelta(hours=6),
        "comment": comment or None, "notes": notes or None,
    }


def parse(page, now):
    stamp = re.search(r'Dam Levels\s*<span class="dams-date">\s*as at ([^<]+)</span>', page)
    tables = re.findall(r'<table class="dam-levels-table table--sortable">(.*?)</table>', page, re.S)
    if not stamp or len(tables) != 1 or 'rel="next"' in page:
        raise ValueError("Expected a single dated dam levels table")
    as_at = datetime.strptime(stamp[1].strip(), "%I:%M%p, %d %B %Y").replace(tzinfo=AEST)
    if not -timedelta(minutes=5) <= now - as_at <= timedelta(hours=6):
        raise ValueError(f"Stale or future dam levels page ({as_at.isoformat()})")
    table = tables[0]
    headings = re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)
    if list(map(clean, headings)) != HEADINGS or "</tbody>" not in table:
        raise ValueError("Dam table columns changed or table incomplete")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    dams = [parse_row(row, now) for row in rows[1:]]
    cards = re.findall(r'<div class="dam-levels-list__name">\s*<a [^>]+>(.*?)</a>', page, re.S)
    names = {dam["dam"] for dam in dams}
    if (len(names) < MIN_DAMS or len(names) != len(dams) or len(cards) != len(names)
            or names != set(map(clean, cards)) or table.count("<tr") != len(rows)):
        raise ValueError("Incomplete or duplicate dam list, or table and cards disagree")
    return as_at.isoformat(), dams


def matches(name, query):
    primary, _, alias = name.casefold().partition(" (")
    return query in (name.casefold(), primary, alias.rstrip(")"))


def lookup(dam):
    query = None
    if dam is not None:
        query = dam.strip().casefold().removesuffix(" dam").strip()
        if not query:
            raise InputError("Supply a dam name")
    page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.seqwater.com.au"},
                              timeout=10, max_bytes=1_000_000)
    latest, rows = parse(page, datetime.now(AEST))
    results = rows if query is None else [r for r in rows if matches(r["dam"], query)]
    if query is not None and len(results) != 1:
        raise InputError("Unknown or ambiguous dam. Run levels without --dam for names.")
    meta = provenance(SOURCE_URL, "Seqwater", latest_data=latest)
    meta.update(total_dams=len(rows), returned=len(results), paging_complete=True,
                warning="Automated, unverified readings. Stale readings are over six hours old.")
    return result_envelope(results, meta)


def display(payload):
    meta = payload["meta"]
    print(f"Seqwater | {meta['latest_data']} AEST | {meta['returned']}/{meta['total_dams']} dams | complete table")
    print(f"{SOURCE_URL} | retrieved {meta['retrieved_at']}")
    print(meta["warning"])
    for row in payload["results"]:
        flag = "STALE " if row["stale"] else ""
        print(f"{flag}{row['dam']} | {row['percent_full']}% | {row['current_ml']:,} ML "
              f"of {row['full_supply_ml']:,} ML | {row['observed_at']}")
        for key in ("comment", "notes"):
            if row[key]:
                print("  " + row[key])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    levels = parser.add_subparsers(required=True).add_parser("levels", help="latest observations")
    levels.add_argument("--dam", help="one dam or lake name, case insensitive")
    levels.add_argument("--json", action="store_true", help="emit JSON")
    try:
        args = parser.parse_args(argv)
        payload = lookup(args.dam)
    except (nzfetch.FetchError, ValueError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(SOURCE_URL, "Seqwater"),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Seqwater: {message}", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        display(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
