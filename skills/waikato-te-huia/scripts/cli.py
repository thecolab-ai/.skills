#!/usr/bin/env python3
"""Canonical Python CLI for waikato-te-huia."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

BASE = "https://www.tehuiatrain.co.nz/"
SOURCES = {"closures": BASE + "timetables/", "fares": BASE + "fares/"}
PAIRS = {
    "NORTHBOUND from Hamilton to": ["Huntly", "Pukekohe", "Puhinui", "Strand"],
    "NORTHBOUND from Huntly to": ["Pukekohe", "Puhinui", "Strand"],
    "NORTHBOUND from Pukekohe to": ["Puhinui", "Strand"],
    "SOUTHBOUND from Strand to": ["Pukekohe", "Huntly", "Hamilton"],
    "SOUTHBOUND from Puhinui to": ["Pukekohe", "Huntly", "Hamilton"],
    "SOUTHBOUND from Pukekohe to": ["Huntly", "Hamilton"],
}
STATIONS = sorted({s for dests in PAIRS.values() for s in dests})
HEADER = ["", "Under 5 years old", "SuperGold Concession* Free off peak***",
          "Community Connect Concession* Child (5-15)**", "Bee Card fare",
          "Cash fare - paid onboard (EFTPOS, Credit, or Cash)"]
PUBLISHER = "Waikato Regional Council"
LICENCE = "© Waikato Regional Council. All rights reserved."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete {tag}")
    return parts


def day(label, year):
    parsed = datetime.strptime(f"{label} {year}", "%A %d %B %Y")
    if label.split()[0] != parsed.strftime("%A"):
        raise ValueError("weekday and closure date disagree")
    return parsed.date().isoformat()


def closures(page, meta):
    title = '<h3 class="c-element__header">Service closures</h3>'
    block, stop, _ = page.partition(title)[2].partition("</section>")
    if page.count(title) != 1 or not stop or "NOT be in service" not in text(block):
        raise ValueError("missing planned closure section")
    items = re.findall(r"<(h6|p)>(.*?)</\1>", block, re.S)
    if " ".join(text(v) for _, v in items) != text(block) or not items or items[0][0] != "p":
        raise ValueError("unexpected planned closure layout")
    rows = []
    year = name = None
    for tag, raw in items[1:]:
        value = text(raw)
        if tag == "h6" and not name and re.fullmatch(r"20\d\d", value):
            year = value
        elif year and tag == "p" and not name and value.endswith("CLOSURE"):
            name = value
        elif tag == "p" and name and value.endswith(" " + year):
            first, last = value[:-5].split(" to ")
            start = day(first, year)
            end = None if re.fullmatch(r"[A-Za-z]+ \d{1,2}", last) else day(last, year)
            if end and end < start:
                raise ValueError("reversed closure dates")
            rows.append(dict(closure=name, dates_as_printed=value, start=start, end=end))
            name = None
        else:
            raise ValueError("unrecognised closure or dates")
    if not rows or name or len({r["start"] for r in rows}) != len(rows):
        raise ValueError("empty, duplicate or incomplete closure list")
    if max(r["end"] or r["start"] for r in rows) < datetime.now(NZ).date().isoformat():
        raise ValueError("only past or unresolved closure dates")
    meta.update(total=len(rows), incomplete_dates=sum(r["end"] is None for r in rows),
                note="Published planned closures only. A null end means the printed date lacks a month. "
                     "Unlisted dates, replacement transport and actual running unknown.")
    return rows


def fares(page, meta, origin, destination):
    table, = elements("table", page)
    rows = [[text(td) for td in elements("td", row)] for row in elements("tr", table)]
    if len(rows) != 1 + sum(1 + len(d) for d in PAIRS.values()) or rows[0] != HEADER:
        raise ValueError("changed fare columns or row count")
    results = []
    pos = 1
    for group, dests in PAIRS.items():
        direction, _, station, _ = group.split()
        if rows[pos] != [group]:
            raise ValueError("changed origin heading")
        pos += 1
        for expected in dests:
            dest, young, gold, community, bee, cash = rows[pos]
            pos += 1
            if (dest != expected or young != "Free" or gold != "Free off peak"
                    or any(not re.fullmatch(r"\$\d+\.\d{2}", v) for v in (community, bee, cash))):
                raise ValueError("missing or unexpected fare or station pair")
            if (not origin or origin == station) and (not destination or destination == dest):
                results.append(dict(direction=direction, origin=station, destination=dest, under_5=young,
                                    supergold=gold, community_connect_or_child_5_15=community,
                                    bee_card=bee, paid_onboard=cash))
    if not results:
        raise InputError("Station pair absent from published table. Fare unknown.")
    local = re.findall(r"<div>(<strong>Travelling only between Rotokauri and Frankton\?.*?)</div>", page, re.S)
    after = page.partition("</table>")[2].partition("</section>")[0]
    conditions = [text(p) for p in elements("p", after) if text(p)]
    if (len(local) != 1 or len(re.findall(r"\$\d+\.\d{2}", text(local[0]))) != 2
            or len(conditions) != 3 or conditions[:2] != ["*Application required", "**With registered Bee Card"]
            or "Peak travel times" not in conditions[2] or "SuperGold" not in conditions[2]):
        raise ValueError("missing local fares or concession conditions")
    meta.update(total=sum(map(len, PAIRS.values())), currency="NZD", local_rule=text(local[0]),
                conditions=conditions, note="Fare effective date and validity unknown. Application required for "
                "SuperGold and Community Connect. Child price requires a registered Bee Card. "
                "Paid onboard covers EFTPOS, credit or cash.")
    return results


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Te Huia planned closures and fares", allow_abbrev=False)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in SOURCES:
        sub = subs.add_parser(name, allow_abbrev=False)
        sub.add_argument("--json", action="store_true")
        if name == "fares":
            sub.add_argument("--origin", type=str.title, choices=STATIONS)
            sub.add_argument("--destination", type=str.title, choices=STATIONS)
    url = SOURCES["closures"]
    try:
        args = parser.parse_args(argv)
        url = SOURCES[args.command]
        page = nzfetch.fetch_text(url, allowed_hosts={"www.tehuiatrain.co.nz"}, timeout=12)
        if "</html>" not in page or re.search(r'pagination|rel="next"', page):
            raise ValueError("incomplete or paginated service page")
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        alerts = [text(a) for a in re.findall(r'<div class="alert-text">(.*?)</div>', page, re.S)]
        if len(alerts) != page.count('class="alert-text"') or not all(alerts):
            raise ValueError("incomplete site alerts")
        rows = (closures(page, meta) if args.command == "closures"
                else fares(page, meta, args.origin, args.destination))
        meta.update(site_alerts=alerts, page_updated=None, time_zone="Pacific/Auckland",
                    returned=len(rows), paging_complete=True)
        data = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(f"{LICENCE} | {len(rows)} of {meta['total']} | NZ local | page update unknown")
        print(*alerts, meta["note"], sep="\n")
        if args.command == "fares":
            print(meta["local_rule"], *meta["conditions"], sep="\n")
            print("NZD | Direction | From | To | Under 5 | SuperGold | Community Connect or child 5-15 | Bee Card | Onboard")
            for row in rows:
                print("NZD | " + " | ".join(row.values()))
        else:
            for row in rows:
                print(row["closure"], row["dates_as_printed"], "(end unknown)" if not row["end"] else "")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
