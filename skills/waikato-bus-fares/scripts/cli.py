#!/usr/bin/env python3
"""Canonical Python CLI for waikato-bus-fares."""
from __future__ import annotations

import argparse
import json
import re
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE_URL = "https://www.busit.co.nz/fares/"
PUBLISHER = "Waikato Regional Council"
LICENCE = "© Waikato Regional Council. All rights reserved."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ZONES = ["Central city zone", *map(str, range(1, 10))]
HEADERS = [
    ["Zones travelled", "Single fares", "Weekly cap Unlimited travel Monday to Sunday"],
    ["Bee Card", "Cash Exact change preferred", "Bee Card"],
    ["Under 5 years old* SuperGold Concession", "Community Connect Concession**",
     "Bee Card fare", "Youth 5-18 year olds**", "Community Connect Concession**", "Adult"],
]
FIELDS = ["under_5_or_supergold_concession", "community_connect", "bee_card", "cash",
          "weekly_cap_youth_5_18", "weekly_cap_community_connect", "weekly_cap_adult"]


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete fare {tag}")
    return parts


def conditions(html):
    before, _, after = html.partition("</table>")
    if "The Thames Connector service is not on Bee Card" not in text(before):
        raise ValueError("Thames Connector exception changed")
    footnotes, _, _ = after.partition("</section>")
    if text(footnotes) != "* No Bee Card required ** With a registered Bee Card":
        raise ValueError("fare table footnotes changed")
    rules = []
    for heading in ("Fare capping", "Transfers"):
        marker = f">{heading}</h3>"
        body, end, _ = after.partition(marker)[2].partition("</section>")
        if after.count(marker) != 1 or not end:
            raise ValueError("missing fare condition section")
        if heading == "Transfers" and len(elements("li", body)) != 3:
            raise ValueError("transfer rule list changed")
        rules.append(text(body))
    if "registered Bee Card" not in rules[0] or "Cash fares" not in rules[1] or "transfer" not in rules[1]:
        raise ValueError("incomplete cap or transfer rules")
    return rules


def parse(html, zone):
    if "</html>" not in html or re.search(r'pagination|rel="next"', html):
        raise ValueError("truncated or paginated fare page")
    table, = elements("table", html)
    rows = elements("tr", table)
    cells = [[text(td) for td in elements("td", row)] for row in rows]
    if (cells[:3] != HEADERS or re.findall(r'(?:row|col)span="\d+"', "".join(rows[:3])) !=
            ['rowspan="3"', 'colspan="4"', 'colspan="3"', 'colspan="3"', 'rowspan="2"', 'colspan="3"']
            or "<th" in table or [row[0] for row in cells[3:]] != ZONES):
        raise ValueError("changed fare columns or missing zone counts")
    results = []
    for label, *prices in cells[3:]:
        if (len(prices) != len(FIELDS)
                or any(not re.fullmatch(r"FREE|\$\d+\.\d{2}", v) for v in prices)):
            raise ValueError("missing or unexpected fare amount")
        if zone is None or label == zone:
            results.append({"zones_travelled": label, **dict(zip(FIELDS, prices))})
    cap, transfer = conditions(html)
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    meta.update(currency="NZD", time_zone="Pacific/Auckland", total=len(ZONES), returned=len(results),
                paging_complete=True, effective_date=None, cap_rule=cap, transfer_rule=transfer,
                concessions_url=SOURCE_URL + "concessions/",
                note="Effective date and current validity unknown. Excludes Thames Connector. "
                     "Under 5s need no Bee Card. SuperGold means the loaded concession. "
                     "Community Connect, youth caps and all weekly caps require a registered Bee Card.")
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    print(f"BUSIT | {PUBLISHER} | NZD | Pacific/Auckland | {meta['returned']} of {meta['total']} rows")
    print(meta["note"], meta["concessions_url"])
    print("Zones | Under 5 or SuperGold concession | Community Connect | Bee Card | Cash | "
          "Weekly Bee Card caps (youth 5–18 | Community Connect | adult)")
    for row in data["results"]:
        print(" | ".join(row.values()))
    print(meta["cap_rule"], meta["transfer_rule"], sep="\n")
    print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Waikato BUSIT zone fares", allow_abbrev=False)
    parser.add_argument("--zones", choices=["central", *ZONES[1:]], help="central city or count of zones travelled")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        html = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"www.busit.co.nz"}, timeout=12)
        data = parse(html, ZONES[0] if args.zones == "central" else args.zones)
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
