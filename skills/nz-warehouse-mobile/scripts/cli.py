#!/usr/bin/env python3
"""Canonical Python CLI for nz-warehouse-mobile."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def offers(table, combo, skipped):
    headers = ["Combos", "Price", "Allocation"] if combo else ["Pack", "Price (incl. GST)", "Allocation"]
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(rows) != table.count("<tr") or len(rows) < 2
            or table.count("<td") != sum(row.count("<td") for row in rows)):
        raise ValueError("Unexpected number of Warehouse Mobile offers")
    groups = {}
    for pos, row in enumerate(rows):
        cells = [text(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        valid_cells = len(cells) == 3 and row.count("<td") == 3 and not row.count("<th")
        if pos == 0:
            if not valid_cells or headers != cells:
                raise ValueError("Changed Warehouse Mobile headers")
            continue
        label = f"{headers[0]} row {pos} ({cells[0] if cells and cells[0] else 'unnamed'})"
        if not valid_cells:
            skipped.append(label)
            continue
        name, price, allocation = cells
        name = re.sub(r"^NZ\$", "$", name)
        price = re.sub(r"^NZ\$", "$", price)
        product = name[len(price) + 1:]
        if (not re.fullmatch(r"\$(?:0|[1-9]\d*)(?:\.\d{2})?", price) or not name.startswith(price + " ")
                or product not in ALLOCATIONS or combo != (product == "Combo")
                or not re.fullmatch(ALLOCATIONS[product], allocation)):
            skipped.append(label)
            continue
        offer = dict(name=name, price_nzd=float(price[1:]) if "." in price else int(price[1:]),
                     allocation=allocation, kind="combo" if combo else "pack",
                     validity="one month" if combo else "28 days", auto_renew=combo)
        groups.setdefault(name, []).append((label, offer))
    for group in groups.values():
        if all(offer == group[0][1] for _, offer in group):
            yield group[0][1]
            group = group[1:]
        skipped.extend(label for label, _ in group)


def calling_terms(section):
    # The lists contain commas inside territorial exceptions. Keep them intact.
    matches = re.findall(
        r"Any standard landline or mobile in New Zealand; Selected international standard landlines "
        r"in \d+ eligible destinations; [Ss]elected international standard mobiles in \d+ eligible "
        r"destinations\. The eligible destinations are: (?:\(a\) )?International standard landlines: "
        r"(.+?\.) (?:\(b\) )?International standard mobiles: (.+?\.) "
        r"The following calls are excluded: (.+?calls made while roaming overseas\.)", section)
    if len(matches) != 1 or any(section.count(label) != 1 for label in (
            "International standard landlines:", "International standard mobiles:", "The following calls are excluded:")):
        raise ValueError("Missing or changed calling destinations or exclusions")
    landlines, mobiles, excluded = matches[0]
    return dict(international_landlines=landlines, international_mobiles=mobiles, excluded=excluded)


def parse(page, today):
    if re.search(r"""\srel\s*=\s*(?:next\b|["']\s*(?:[^"'\s]+\s+)*next(?=["'\s]))""", page, re.I):
        raise ValueError("Unexpected second page of offers")
    page = re.sub(r"<!--.*?-->|<(script|style|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or page.count("<table") != 3:
        raise ValueError("Expected complete Pack, Combo and retired Combo tables")
    pack, combo, retired = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if not page.index(combo) < page.index("Retired Combos:") < page.index(retired):
        raise ValueError("Check retired offers")
    body = text(page)
    stamp, = re.findall(r"Last Updated: (\d{1,2} [A-Za-z]+ \d{4})\b", body)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today:
        raise ValueError(f"Future terms date {updated}")
    if (body.count("All rates include GST") != 2 or body.count("**Selected destinations only.") != 2
            or body.count("*Fair Use Policy applies.") != 2 or "up to 365 days from" not in body
            or 'Packs have a validity of 28 days from the date of purchase ("Validity Period"), and do not auto-renew.' not in body
            or 'Combos have a validity of one month from the date of purchase ("Validity Period"), and auto-renew.' not in body):
        raise ValueError("Missing or changed GST, validity, renewal or use conditions")
    skipped = []
    rows = [*offers(pack, False, skipped), *offers(combo, True, skipped)]
    notice = NOTICE
    calling = {}
    if re.search(r"eligible destinations|international standard|following calls are excluded", body, re.I):
        pack_terms, combo_terms = body.split("Combos have a validity")
        calling = {"pack": calling_terms(pack_terms), "combo": calling_terms(combo_terms)}
    else:
        notice += " Calling lists unavailable. Destination eligibility and exclusions unverified."
    if skipped:
        notice += f" Partial list. Skipped {len(skipped)} unreadable or duplicate offers: {', '.join(skipped)}."
    if (today - updated).days > 180:
        notice += f" Terms last updated {updated}. Offers may be outdated."
    return updated.isoformat(), rows, notice, skipped, calling


def lookup(argv):
    parser = ArgumentParser(description="Warehouse Mobile base Pack and Combo terms", allow_abbrev=False)
    parser.add_argument("--kind", type=plain, choices=("combo", "pack"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=500_000,
                                             allowed_hosts={"www.warehousemobile.co.nz"}, expect_json=False)
        if final.partition("#")[0].removesuffix("/") != SOURCE_URL.removesuffix("/"):
            raise ValueError("Unexpected redirect to a different page")
        page = body.decode("utf-8", "replace")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        updated, rows, notice, skipped, calling = parse(page, datetime.now(NZ).date())
        selected = [r for r in rows if not args.kind or args.kind == r["kind"]]
        if not selected:
            raise ValueError(f"No readable offers in selection. {notice}")
        meta.update(latest_data=updated, timezone="Pacific/Auckland", catalogue_total=len(rows) + len(skipped),
                    skipped_count=len(skipped), skipped=skipped,
                    calling={k: v for k, v in calling.items() if not args.kind or args.kind == k},
                    gst_included=True, total=len(selected), returned=len(selected), paging_complete=True,
                    conditions=notice, partial=bool(skipped) or not calling)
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
        print(meta["conditions"])
        calling = meta["calling"]
        if calling and calling.get("pack") == calling.get("combo"):
            calling = {"Talk Pack and Combo": calling["pack"]}
        for kind, terms in calling.items():
            kind = {"pack": "Talk Pack", "combo": "Combo"}.get(kind, kind)
            print(f"{kind} minutes | standard NZ landlines and mobiles")
            if terms["international_landlines"] == terms["international_mobiles"]:
                print("International standard landlines and mobiles", terms["international_landlines"])
            else:
                print("International standard landlines", terms["international_landlines"])
                print("International standard mobiles", terms["international_mobiles"])
            print("Excluded", terms["excluded"])
        for row in data["results"]:
            renewal = "auto-renew" if row["auto_renew"] else "no auto-renew"
            print(f"{row['name']} | {row['validity']}, {renewal} | {row['allocation']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
