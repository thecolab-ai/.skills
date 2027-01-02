#!/usr/bin/env python3
"""Wholesale list prices of New Zealand's regulated fibre networks, from Commerce Commission disclosures."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import support
from disclosures import given, stream
from support import ArgumentParser, SkillError, changed, fold, month, number, one_of, positive, run, tidy

PAGE = ("https://www.comcom.govt.nz/regulated-industries/fibre/regulated-fibre-provider-performance-and-data/"
        "information-disclosed-by-fibre-providers/")
NAME = "nz-fibre-wholesale-prices"
COLUMNS = ("COMPANY", "DISC_YR", "SECTION", "CATEGORY1", "CATEGORY2", "CATEGORY3", "DESCRIPTION", "VALUE", "UNITS", "TEXT_INPUT", "OBS_MONTH", "SCH_REF")
CHARGES = {"List prices|List Monthly charge": "monthly_charge", "List prices|List Connection charge": "connection_charge"}
WORDS = {"Service description": "service", "Active incentive (Yes/No)": "active_incentive"}
NOTE = ("List prices in New Zealand dollars that the network charges an internet provider, before discounts and incentives. The source does not say whether they include GST. "
        "They are not what a household pays.")


def area_name(company: str, raw: str) -> str:
    """Chorus files its main area apart from the towns where another company built the local fibre network."""
    raw = raw.strip("[] ")
    if company == "Chorus":
        return "Chorus main area" if raw == "PQ" else f"Chorus in {raw.removesuffix(' First Fibre')} area"
    return {"ID Only Area": "Whangārei", "ID-Only Area": "Whangārei"}.get(raw, raw) if company.startswith("Northpower") else raw


def load(skipped: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """One record for each line of a company's price schedule in each month."""
    page_html = support.fetch_page(PAGE, "Fibre_ID_Pricing_")
    urls = support.links(page_html, PAGE, r"/Fibre_ID_Pricing_[^/]*csv\.gz$")
    if len(urls) != 1:
        raise changed(f"expected one fibre pricing file on the Commission's page, found {len(urls)}")
    body, retrieved = support.fetch_file(urls[0], NAME)
    today = support.today()
    table: dict[tuple, dict[str, Any]] = {}
    for raw in stream(body, "the pricing file", COLUMNS, skipped, only="(i): Pricing"):
        what = raw["DESCRIPTION"].strip()
        if what not in CHARGES and what not in WORDS:
            continue
        label = f"{raw['COMPANY']} {raw['OBS_MONTH'][:7]} {raw['CATEGORY3']}: {what.split('|')[-1]}"
        try:
            when = date.fromisoformat(raw["OBS_MONTH"])
        except ValueError:
            skipped.append(label)
            continue
        area, _, layer = raw["CATEGORY1"].partition("|")
        if when > today or not layer:
            skipped.append(label)
            continue
        row = table.setdefault((raw["COMPANY"], raw["DISC_YR"], raw["SECTION"], raw["CATEGORY1"], raw["CATEGORY2"], raw["CATEGORY3"], raw["SCH_REF"], raw["OBS_MONTH"]), {
            "network": raw["COMPANY"], "area": area_name(raw["COMPANY"], area), "month": when.isoformat()[:7], "product": given(raw["CATEGORY3"]), "service": None, "type": given(raw["CATEGORY2"]),
            "layer": layer.removesuffix(" FFLAS"), "monthly_charge": None, "connection_charge": None, "price_note": {}, "active_incentive": None, "line": raw["SCH_REF"]})
        text = given(raw["TEXT_INPUT"])
        text = None if text and text.startswith("#") else text  # spreadsheet errors
        if what in WORDS:
            field, value = WORDS[what], text
        else:
            field, amount = CHARGES[what], given(raw["VALUE"])
            if amount is not None and raw["UNITS"] != "$":
                skipped.append(label)
                continue
            if amount is None and text and re.fullmatch(r"\$ ?(?:\d+|\d{1,3}(?:,\d{3})+)(\.\d+)?", text):  # Enable writes its newer prices as text
                amount, text = text.lstrip("$ ").replace(",", ""), None
            value = number(amount) if amount is not None else None
            if amount is not None and (value is None or value < 0):
                skipped.append(label)
                continue
            value = None if value is None else tidy(round(value, 3))
            if value is None and text:
                row["price_note"][field] = " ".join(text.split())
        if row[field] is not None and value is not None and row[field] != value:
            raise changed(f"the source has two different figures for {label}")
        row[field] = value if value is not None else row[field]
    rows = [r for r in table.values() if r["monthly_charge"] is not None or r["connection_charge"] is not None or r["price_note"]]
    for row in rows:
        notes = row["price_note"]
        row["price_note"] = "; ".join(f"{name.split('_')[0]}: {notes[name]}" for name in CHARGES.values() if name in notes) or None
        row["product"] = row["product"] or row["service"] or "not named"  # the newer Northpower files name products in the description only
    if missing := [name for name in CHARGES.values() if all(r[name] is None for r in rows)]:
        raise changed(f"the source no longer has: {', '.join(missing) or 'prices'}")
    release = re.search(r"_(20\d\d\.\d+\.v?\d+)", urls[0])
    return rows, {"source_url": urls[0], "source_page": PAGE, "retrieved_at": retrieved, "file_release": release.group(1) if release else None}


def last_months(rows: list[dict[str, Any]]) -> dict[str, str]:
    """The newest month with a price in dollars, by network."""
    out: dict[str, str] = {}
    for row in rows:
        if row["monthly_charge"] is not None or row["connection_charge"] is not None:
            out[row["network"]] = max(out.get(row["network"], ""), row["month"])
    return out


def select(args: Any, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if args.network:
        query = re.sub(r"(?i)^(uff|ultrafast fibre)$", "Tuatahi First Fibre", args.network.strip())
        network = one_of(query, {r["network"] for r in rows}, "fibre network")
        rows = [r for r in rows if r["network"] == network]
    if args.layer:
        rows = [r for r in rows if r["layer"] == f"Layer {args.layer}"]
    if args.product:
        words = fold(args.product).split()
        if not words:
            raise SkillError(2, "the product must not be empty")
        found = [r for r in rows if set(words) <= set(fold(f"{r['product']} {r['service'] or ''} {r['type'] or ''}").split())]
        if not found:
            names = sorted({r["product"] for r in rows if any(word in fold(r["product"]).split() for word in words)}, key=fold)
            hint = f" Names with one of these words: {support.choices(names, 25)}." if names else ""
            raise SkillError(2, f"no product name has all the words of {args.product!r} for this choice.{hint} Networks use their own names: 'prices --network Chorus' lists them")
        rows = found
    return rows


def finish(rows, extra, warnings, skipped, limit, columns, latest, past=None):
    shown, counts = support.page(rows, limit)
    if latest:
        extra["newest_month_by_network"] = dict(sorted(latest.items()))
        extra["latest_data"] = past or max(latest.values())
        if old := [] if past else [f"{name} ({when})" for name, when in sorted(latest.items()) if (support.today() - date(int(when[:4]), int(when[5:]), 1)).days > 550]:
            warnings.append(f"STALE: no dollar prices are published after the month shown for {', '.join(old)}. Today's prices may differ.")
    counts["complete"] = counts["complete"] and extra.get("complete", True)
    extra.update(**counts, units="NZ dollars; monthly_charge is per month, connection_charge is once", note=NOTE)
    return shown, support.finish(extra, warnings, skipped), columns


def merge_areas(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chorus files the same price for up to four areas. Give it once, with the areas."""
    out: dict[tuple, dict[str, Any]] = {}
    for row in rows:
        same = {name: value for name, value in row.items() if name not in ("area", "line")}
        entry = out.setdefault((*same.values(), row["line"] if row["network"] != "Chorus" else ""), {"network": row["network"], "areas": [], **same})
        if row["area"] not in entry["areas"]:
            entry["areas"].append(row["area"])
    return list(out.values())


def cmd_prices(args):
    skipped, warnings = [], []
    everything, extra = load(skipped)
    rows = select(args, everything)
    names = {r["network"] for r in rows}
    latest = {name: when for name, when in last_months(everything).items() if name in names}
    if args.month:
        rows = [r for r in rows if r["month"] == args.month]
        if not rows:
            months = sorted({r["month"] for r in select(args, everything)})
            raise SkillError(2, f"no prices for {args.month}; this choice has {months[0]} to {months[-1]}")
        if absent := sorted(names - {r["network"] for r in rows}):
            warnings.append(f"PARTIAL: no price for {args.month} from {', '.join(absent)}.")
            extra["complete"] = False
    else:
        gone = [r for r in rows if r["month"] == latest.get(r["network"])]
        if ended := sorted({(r["network"]) for r in rows} - {r["network"] for r in gone}):
            last = {name: max(r["month"] for r in rows if r["network"] == name) for name in ended}
            warnings.append("The newest price list has no such product for " + ", ".join(f"{name} (last listed {when})" for name, when in last.items()) + ". Use 'history'.")
        rows = gone
    rows = merge_areas(rows)
    seen: dict[tuple, list[str]] = {}
    for row in rows:
        for area in row["areas"]:
            seen.setdefault((row["network"], area, row["layer"], fold(row["product"])), []).append(f"{row['network']} {row['product']}")
    if twice := sorted({names[0] for names in seen.values() if len(names) > 1}):
        warnings.append(f"The source lists more than one price for {'; '.join(twice[:5])}{' ...' if len(twice) > 5 else ''} and does not say how they differ. Every one is given.")
    rows.sort(key=lambda r: (r["network"], r["layer"], r["type"] or "", fold(r["product"])))
    return finish(rows, extra, warnings, skipped, args.limit, ("network", "month", "product", "monthly_charge", "connection_charge", "price_note", "areas"), latest, args.month)


def following(when: str) -> str:
    year, number_ = map(int, when.split("-"))
    return f"{year + number_ // 12}-{number_ % 12 + 1:02d}"


def cmd_history(args):
    skipped, warnings = [], []
    if not args.product:
        raise SkillError(2, "history needs --product")
    everything, extra = load(skipped)
    rows = select(args, everything)
    latest = {name: when for name, when in last_months(everything).items() if name in {r["network"] for r in rows}}
    months: dict[tuple, dict[str, list[dict[str, Any]]]] = {}
    for row in rows:
        months.setdefault((row["network"], row["area"], row["layer"], fold(row["product"])), {}).setdefault(row["month"], []).append(row)
    periods: list[dict[str, Any]] = []
    for (network, area, layer, _), listed in months.items():
        open_: list[dict[str, Any]] = []
        for when in sorted(listed):
            now = []
            for row in sorted(listed[when], key=lambda r: (r["monthly_charge"] is None, r["monthly_charge"], r["connection_charge"] is None, r["connection_charge"], r["price_note"] or "")):
                price = (row["monthly_charge"], row["connection_charge"], row["price_note"])
                if any(p["price"] == price for p in now):
                    continue
                period = next((p for p in open_ if p["price"] == price and following(p["to_month"]) == when), None)
                if period is None:
                    period = {"network": network, "area": area, "product": row["product"], "layer": layer, "from_month": when, "to_month": when, "monthly_charge": price[0],
                              "connection_charge": price[1], "price_note": price[2], "price": price}
                    periods.append(period)
                period["to_month"] = when
                now.append(period)
            if len(now) > 1 and not any("more than one price" in w for w in warnings):
                warnings.append("The source lists more than one price for the same product name and month; each is given as its own row, for example "
                                f"{network} {row['product']} in {when}.")
            open_ = now
    merged: dict[tuple, dict[str, Any]] = {}
    for period in periods:
        period.pop("price")
        same = {name: value for name, value in period.items() if name != "area"}
        entry = merged.setdefault(tuple(same.values()), {"network": period["network"], "areas": [], **same})
        if period["area"] not in entry["areas"]:
            entry["areas"].append(period["area"])
    out = sorted(merged.values(), key=lambda r: (r["network"], fold(r["product"]), r["areas"], r["from_month"]))
    if out:
        extra["reading"] = "from_month 2022-01 is where the data starts, not a price change. A product that ends may have been renamed."
    return finish(out, extra, warnings, skipped, args.limit, ("network", "product", "from_month", "to_month", "monthly_charge", "connection_charge", "price_note", "areas"), latest)


def build() -> ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func, summary in (("prices", cmd_prices, "list prices in one month (default: each network's newest)"), ("history", cmd_history, "the months from and to which each price applied")):
        command = commands.add_parser(name, help=summary)
        command.set_defaults(func=func)
        command.add_argument("--product", help="words in the product name, such as 'Home Fibre 500', DFAS or Hyperfibre")
        command.add_argument("--network", help="Chorus, Enable, Northpower or Tuatahi")
        command.add_argument("--layer", choices=("1", "2"), help="1: the fibre line itself, 2: the service on it")
        if name == "prices":
            command.add_argument("--month", type=month, help="YYYY-MM, from 2022-01")
        command.add_argument("--limit", type=positive, help="most rows to return (default: all)")
        command.add_argument("--json", action="store_true", help="machine-readable output, with every field")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(NAME, build(), argv, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
