#!/usr/bin/env python3
"""Canonical Python CLI for nz-voyager-broadband."""
from __future__ import annotations

import argparse
import json
import sys
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://voyager.nz/home"
PUBLISHER = "Voyager Internet Ltd"
LICENCE = "© Voyager Internet Ltd, no open licence identified"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HYPER = SOURCE_URL + "/hyperfibre"
HOME_PLANS = ["Fibre Starter 100", "Unlimited Fibre", "Unlimited Hyperfibre", "Unlimited ADSL/VDSL"]
DETAILS = ["Home Hyperfibre 2000", "Home Hyperfibre 4000"]
NOTICE = ("Undated advertised prices. Unlimited data subject to fair use. Default plans exclude a router. "
          "Early termination charges can apply to fixed terms. Speeds and availability depend on address.")


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def cards(page, names):
    if "</html>" not in page:
        raise ValueError("Incomplete page")
    empty_page.no_next_page(page)
    parts = page.split('<div class="main-pricing-content">')[1:]
    if len(parts) != len(names):
        raise ValueError("Changed plan count")
    for part, expected in zip(parts, names):
        card, end, _ = part.partition("</div>")
        name, = re.findall(r"<h5\b[^>]*>(.*?)</h5>", card, re.S)
        price, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", card, re.S)
        monthly, = re.findall(r'data-monthly="(\d+)/mo"', price)
        shown = re.fullmatch(r"(From )?\$ (\d+) /mo(\*)?", text(price))
        if not end or name != expected or not shown or shown[2] != monthly or int(monthly) <= 0:
            raise ValueError(f"Check name or monthly price for {expected}")
        row = dict(name=name, monthly_nzd=int(monthly), starting_price=bool(shown[1]),
                   price_notice=None, source_url=HYPER if name in DETAILS else SOURCE_URL)
        if shown[3]:
            notice = re.search(r"\*Pricing starting from \$(\d+)/mo - (\d+)(?:st|nd|rd|th) (\w+ \d{4})$", text(card))
            if not notice:
                raise ValueError("Unknown starred price condition")
            effective = datetime.strptime(notice[2] + " " + notice[3], "%d %b %Y").date()
            row["price_notice"] = {"effective_nz": effective.isoformat(), "from_monthly_nzd": int(notice[1])}
        elif "*" in text(card) or "Pricing starting" in text(card):
            raise ValueError("Unmatched pricing condition")
        features = [text(li) for li in re.findall(r"<li\b[^>]*>(.*?)</li>", card, re.S)]
        if name in DETAILS:
            down, up, data, install = features
            speed = name.split()[-1]
            if (down != speed + "Mbps Download" or up != speed + "Mbps Upload"
                    or not re.fullmatch(r"Free Install \(Save \$\d+\)", install)):
                raise ValueError("Changed Hyperfibre speeds or installation offer")
            row.update(speed=down + ", " + up, setup=install)
        else:
            speeds, data, install, term, _ = features
            count = 2 if name in ("Unlimited Fibre", "Unlimited ADSL/VDSL") else 1
            if (speeds.count("Up to ") != count or speeds.count("Mbps") != count or install != "Free Setup"
                    or term not in ("12 Month Contract", "12 Month / No Contract", "No Contract")):
                raise ValueError("Missing speed, setup or contract terms")
            row.update(speed=speeds, setup=install, contract=term)
        if data != "Unlimited Data":
            raise ValueError("Check data allowance")
        yield row


def parse(home, hyper):
    if any(s not in text(home) for s in ("default plans do not include a router", "Fair Use",
                                         "an early termination charge will apply")):
        raise ValueError("Check default plan terms")
    starter, fibre, group, dsl = cards(home, HOME_PLANS)
    details = list(cards(hyper, DETAILS))
    if (not group["starting_price"] or group["monthly_nzd"] != min(r["monthly_nzd"] for r in details)
            or group["price_notice"] or not fibre["starting_price"] or group["speed"] != "Up to 4000 Mbps"):
        raise ValueError("Check starting prices and Hyperfibre group")
    for row in details:
        row["contract"] = group["contract"]
    return [dict(row, service=service) for row, service in zip(
        [starter, fibre, *details, dsl], ["fibre", "fibre", "hyperfibre", "hyperfibre", "dsl"])]


def lookup(argv):
    parser = ArgumentParser(description="Voyager advertised home plans", allow_abbrev=False)
    parser.add_argument("--service", choices=("fibre", "hyperfibre", "dsl"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    meta["hyper_url"] = HYPER
    try:
        args = parser.parse_args(argv)
        pages = [nzfetch.fetch_text(url, timeout=15, max_bytes=300_000, allowed_hosts={"voyager.nz"}, same_page=True)
                 for url in (SOURCE_URL, HYPER)]
        rows = parse(*pages)
        today = datetime.now(NZ).date().isoformat()
        selected = [r for r in rows if not args.service or args.service == r["service"]]
        meta.update(latest_data=None, freshness_unknown=True, timezone="Pacific/Auckland",
                    total=len(selected), returned=len(selected), catalogue_total=len(rows),
                    paging_complete=True, conditions=NOTICE)
        for row in selected:
            change = row["price_notice"]
            if change and change["effective_nz"] <= today:
                meta["conditions"] += f" {row['name']} price change date reached. Current price unknown."
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check Voyager plans: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['total']} of {meta['catalogue_total']} listings | NZD/month")
        print(meta["conditions"])
        for row in data["results"]:
            prefix = "from " if row["starting_price"] else ""
            print(f"{row['name']} | {prefix}${row['monthly_nzd']} | {row['speed']} | "
                  f"{row['setup']} | {row['contract']}")
            if change := row["price_notice"]:
                print(f"  Pricing from NZD {change['from_monthly_nzd']}/month on {change['effective_nz']} NZ")
        print(f"{SOURCE_URL} and {HYPER} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
