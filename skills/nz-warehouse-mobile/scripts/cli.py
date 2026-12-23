#!/usr/bin/env python3
"""Canonical Python CLI for nz-warehouse-mobile."""
from __future__ import annotations

import argparse
import json
import sys
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.warehousemobile.co.nz/terms/packs-and-combos-terms-and-conditions"
PUBLISHER = "Warehouse Mobile"
LICENCE = "Warehouse Mobile terms apply, no open licence identified"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("Base allocations for use in New Zealand. * Fair use applies. ** Selected destinations "
          "only, exclusions apply. ^ Rollover for up to 365 days from first allocation with active "
          "product. Combo renewal requires sufficient credit. No promotions or retired offers.")
SIZE = r"[1-9]\d*(?:\.\d+)? ?(?:MB|GB) of rollover\^ NZ [Dd]ata\."
ALLOCATIONS = {
    "Text Pack": r"Unlimited\* NZ and AU Text",
    "Talk Pack": r"[1-9]\d* NZ/AU and More\*\* Minutes\.",
    "Data Pack": SIZE,
    "Combo": (r"(?:[1-9]\d*|Unlimited\*?) NZ/AU & More\*\* Mins, Unlimited\* NZ & AU Texts"
              r"(?:\.| ?, (?:" + SIZE + r"|Unlimited\* NZ data\.))"),
}


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def offers(table, combo):
    headers = ["Combos", "Price", "Allocation"] if combo else ["Pack", "Price (incl. GST)", "Allocation"]
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != table.count("<tr") or len(rows) != (9 if combo else 8):
        raise ValueError("Unexpected number of Warehouse Mobile offers")
    for pos, row in enumerate(rows):
        cells = [text(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 3 or row.count("<td") != 3 or row.count("<th"):
            raise ValueError("Missing or extra offer cells")
        if pos == 0:
            if headers != cells:
                raise ValueError("Changed Warehouse Mobile headers")
            continue
        name, price, allocation = cells
        if not re.fullmatch(r"\$[1-9]\d*", price) or not name.startswith(price + " "):
            raise ValueError("Missing or inconsistent NZD price")
        product = name[len(price) + 1:]
        if (product not in ALLOCATIONS or combo != (product == "Combo")
                or not re.fullmatch(ALLOCATIONS[product], allocation)):
            raise ValueError("Unexpected product or incomplete allocation")
        yield dict(name=name, price_nzd=int(price[1:]), allocation=allocation,
                   kind="combo" if combo else "pack", validity="one month" if combo else "28 days",
                   auto_renew=combo)


def parse(page, today):
    if "</html>" not in page or 'rel="next"' in page or page.count("<table") != 3:
        raise ValueError("Expected complete Pack, Combo and retired Combo tables")
    pack, combo, retired = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if not page.index(combo) < page.index("Retired Combos:") < page.index(retired):
        raise ValueError("Check retired offers")
    body = text(page)
    stamp, = re.findall(r"Last Updated: (\d{1,2} [A-Za-z]+ \d{4})\b", body)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if not 0 <= (today - updated).days <= 180:
        raise ValueError(f"Stale or future terms date {updated}")
    if (body.count("All rates include GST") != 2 or body.count("**Selected destinations only.") != 2
            or body.count("*Fair Use Policy applies.") != 2 or "up to 365 days from" not in body
            or 'Packs have a validity of 28 days from the date of purchase ("Validity Period"), and do not auto-renew.' not in body
            or 'Combos have a validity of one month from the date of purchase ("Validity Period"), and auto-renew.' not in body):
        raise ValueError("Missing or changed GST, validity, renewal or use conditions")
    rows = [*offers(pack, False), *offers(combo, True)]
    if (len({r["name"] for r in rows}) != len(rows)
            or sum(r["name"].endswith("Data Pack") for r in rows) != 5
            or sum(r["name"].endswith("Talk Pack") for r in rows) != 1
            or sum(r["allocation"].endswith("Texts.") for r in rows) != 1):
        raise ValueError("Duplicate or changed offer mix")
    return updated.isoformat(), rows


def lookup(argv):
    parser = ArgumentParser(description="Warehouse Mobile base Pack and Combo terms", allow_abbrev=False)
    parser.add_argument("--kind", choices=("combo", "pack"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(SOURCE_URL, timeout=15, max_bytes=500_000,
                                  allowed_hosts={"www.warehousemobile.co.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows = parse(page, datetime.now(NZ).date())
        selected = [r for r in rows if not args.kind or args.kind == r["kind"]]
        meta.update(latest_data=updated, timezone="Pacific/Auckland", catalogue_total=len(rows),
                    gst_included=True, total=len(selected), returned=len(selected), paging_complete=True,
                    conditions=NOTICE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check Warehouse Mobile terms: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | terms updated {meta['latest_data']} NZ | {meta['total']} matches "
              f"from {meta['catalogue_total']} offers | NZD incl. GST")
        print(NOTICE)
        for row in data["results"]:
            renewal = "auto-renew" if row["auto_renew"] else "no auto-renew"
            print(f"{row['name']} | {row['validity']}, {renewal} | {row['allocation']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
