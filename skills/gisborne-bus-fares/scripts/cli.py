#!/usr/bin/env python3
"""Canonical Python CLI for gisborne-bus-fares."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.gdc.govt.nz/services/bus-services/fares-and-travel-information"
PUBLISHER = "Gisborne District Council"
LICENCE = "© Gisborne District Council. Attribute source and copyright. No sale or commercial exploitation."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


COLUMNS = ["Concession Fares", "Cash", "Bee Card", "Daily Cap", "Weekly Cap"]
FIELDS = ["cash", "bee_card", "bee_card_daily_cap", "bee_card_weekly_cap"]
GROUPS = {"Youth", "Adult", "SuperGold - Peak", "SuperGold - Off Peak", "Community Connect"}


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete fare {tag}")
    return parts


def amount(value):
    if value == "-":
        return None
    if value == "Free" or re.fullmatch(r"\$[0-9]+(?:\.[0-9]{2})?", value):
        return value
    raise ValueError("unrecognised fare or cap")


def parse(html, now):
    dates = re.findall(r'<meta name="dcterms.modified"\s+content="([^"]+)"', html)
    if len(dates) != 1 or "</html>" not in html:
        raise ValueError("missing page modification time or truncated page")
    modified = datetime.fromisoformat(dates[0])
    if not modified.tzinfo or modified > now:
        raise ValueError("invalid or future page modification time")
    start = "Fares - GizzyBus and Waka Kura</h2>"
    body, end, _ = html.partition(start)[2].partition("Travel information</h2>")
    if html.count(start) != 1 or not end or re.search(r'pagination|rel="next"', body):
        raise ValueError("missing, ambiguous or paginated fare section")
    table, = elements("table", body)
    head, = elements("thead", table)
    cap_heading, headings = elements("tr", head)
    if text(cap_heading) != "Bee Card Fare" or [text(c) for c in elements("th", headings)] != COLUMNS:
        raise ValueError("fare table columns changed")
    rows = []
    groups = set()
    tbody, = elements("tbody", table)
    for row in elements("tr", tbody):
        label, = elements("th", row)
        name = text(label)
        group = next((g for g in GROUPS if name == g or name.startswith(g + " ")), None)
        values = [amount(text(c)) for c in elements("td", row)]
        if not group or group in groups or len(values) != len(FIELDS) or values[1] is None:
            raise ValueError("unexpected fare row or missing Bee Card fare")
        groups.add(group)
        rows.append({"passenger": name, **dict(zip(FIELDS, values))})
    if groups != GROUPS:
        raise ValueError("incomplete concession table")
    before, _, after = body.partition("</table>")
    rules = [text(li) for li in elements("li", before)]
    children, = elements("h6", before)
    cap, community = elements("h6", after)
    cap_rule, community_rule = elements("p", after)
    if (len(rules) < 4 or not all(rules) or "transfer" not in " ".join(rules).casefold()
            or not text(children).startswith("Under ") or text(cap) != "Daily and weekly fare caps"
            or text(community) != "Community Connect" or not text(cap_rule) or not text(community_rule)):
        raise ValueError("missing or changed fare conditions")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=dates[0])
    meta.update(currency="NZD", time_zone="Pacific/Auckland", total=len(rows), paging_complete=True,
                fare_conditions=rules, child_rule=text(children), cap_rule=text(cap_rule),
                community_connect_rule=text(community_rule),
                note="Page modification time only. Fare effective dates and current validity unknown. "
                     "A null value is a dash in the table, not a free fare.")
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{LICENCE}\nGizzyBus and Waka Kura | NZD | Pacific/Auckland | {meta['total']} rows")
    print(f"Page modified {meta['latest_data']}. {meta['note']}")
    print(*meta["fare_conditions"], meta["child_rule"], sep="\n")
    print(" | ".join(COLUMNS))
    for row in data["results"]:
        print(" | ".join([row["passenger"]] + [row[f] or "-" for f in FIELDS]))
    print(meta["cap_rule"], meta["community_connect_rule"], sep="\n")
    print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Gisborne GizzyBus and Waka Kura fares", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        html = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.gdc.govt.nz"}, timeout=12)
        data = parse(html, datetime.now(timezone.utc))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
