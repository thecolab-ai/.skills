#!/usr/bin/env python3
"""Read the Dunedin Railway Station summary of standard scenic train fares."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

URL = "https://dunedinrailwaystation.co.nz/plan-your-visit/fares-and-tickets/"
OWNER = "Dunedin Railways Limited"
LICENCE = "Dunedin Railway Station copyright. All rights reserved."
TRAINS = {"taieri": "The Taieri Gorge", "seasider": "The Seasider"}
RETURN = ("Adult: 16+ years", "Child: 3-15 years", "Infant: 0-2 years", "Family of Four", "Family of Five")
ONE_WAY = ("One-Way Adult", "One-Way Child")
LOCAL = ("Local Adult", "Local Gold Card", "Local Child")
LOCAL_ONE_WAY = ("Local One-Way Adult", "Local One-Way Child")
WARNING = ("List prices only. Effective date, availability and final charges unknown. Booking fees may apply. "
           "Local fares require proof. Check eligibility with the operator.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def column(section, train, heading, labels):
    headings = [clean(s) for s in re.findall(r"<p\b[^>]*>(.*?)</p>", section, re.S)]
    if heading and (not headings or headings[0] != heading):
        raise ValueError("Missing or changed fare heading")
    pairs = re.findall(r"<span>([^<>]+)</span>\s*<span[^>]*>([^<>]+)</span>", section)
    if (tuple(clean(name) for name, price in pairs) != labels or section.count("<span") != 2 * len(labels)
            or section.count("$") != sum(clean(price) != "FREE" for _, price in pairs)):
        raise ValueError("Incomplete or changed fare column")
    for label, amount in pairs:
        label, amount = clean(label), clean(amount)
        if not re.fullmatch(r"FREE|\$[1-9]\d*(?:\.\d{2})?", amount):
            raise ValueError("Unrecognised price")
        yield dict(train=TRAINS[train], group="local" if label.startswith("Local ") else "standard",
                   journey="one-way" if "One-Way" in label else "return", ticket=label,
                   price_label=amount, price_nzd=None if amount == "FREE" else amount[1:])


def parse(page):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete fare page")
    empty_page.no_next_page(page)
    _, body = page.split("Find the right fare for your journey</h2>")
    body, _ = body.split("Booking your tickets</h2>")
    sections = re.split(r"<h2\b[^>]*>([^<]+)</h2>", body)
    intro, first, gorge, second, sea, third, local, = sections
    if ([clean(first), clean(second), clean(third)] != [*TRAINS.values(), "Dunedin Local fares"]
            or "Merton and return" not in clean(sea) or "between Dunedin and Pukerangi" not in clean(gorge)
            or "Family fares are also available on return journeys" not in clean(intro)):
        raise ValueError("Changed journeys or conditions")
    condition, = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", local, re.S)
                  if "Dunedin City Council" in clean(p)]
    if "Proof of address or eligibility is required" not in condition:
        raise ValueError("Changed local fare conditions")
    _, returns, singles = gorge.split('<div class="pricing-column ')
    _, standard = sea.split('<div class="pricing-column ')
    _, first_local, second_local = local.split('<div class="pricing-column ')
    rows = [
        *column(returns, "taieri", "Return fares", RETURN),
        *column(singles, "taieri", "One-way fares", ONE_WAY),
        *column(standard, "seasider", None, RETURN),
        *column(first_local, "taieri", "The Taieri Gorge local fares", LOCAL + LOCAL_ONE_WAY),
        *column(second_local, "seasider", "The Seasider local fares", LOCAL),
    ]
    if "pagination" in body.lower() or body.count("pricing-grid") != 3 or body.count("$") != sum(r["price_nzd"] is not None for r in rows):
        raise ValueError("Unexpected additional prices")
    return rows, condition


def lookup(train=None, group=None):
    text = nzfetch.fetch_text(URL, allowed_hosts={"dunedinrailwaystation.co.nz"}, timeout=12, max_bytes=500_000, same_page=True)
    rows, condition = parse(text)
    matches = [r for r in rows if (not train or r["train"] == TRAINS[train]) and (not group or r["group"] == group)]
    if not matches:
        raise Invalid("No matching fares listed")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, effective_date=None, currency="NZD",
                local_condition=condition, warning=WARNING)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--train", choices=TRAINS)
    parser.add_argument("--group", choices=("standard", "local"))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.train, args.group)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Fares unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Fares unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']}/{meta['total']} fares | NZD")
        print(WARNING, meta["local_condition"])
        for row in data["results"]:
            print(row["train"], row["group"], row["journey"], row["ticket"], row["price_label"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
