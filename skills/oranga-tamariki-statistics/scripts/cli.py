#!/usr/bin/env python3
"""Oranga Tamariki's published totals on reports of concern, children in care and family group conferences."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any

import keytables as source
from support import ArgumentParser, SkillError, fold, limit_rows, match_name, positive_int, run

BASE_META = {
    "source_url": source.PAGE_URL,
    "publisher": "Oranga Tamariki — Ministry for Children",
    "licence": "CC BY 3.0 NZ (https://www.orangatamariki.govt.nz/about-this-site/copyright/)",
    "note": (
        "Group totals only. Never try to work out a hidden figure or identify a child. "
        "Worried about a child? Call Oranga Tamariki on 0508 326 459, or 111 if they are in danger."
    ),
}
REGION_ALIASES = {"northland": "Te Tai Tokerau"}
SPLITS = ("region", "ethnicity", "age", "pathway")


def current_date() -> date:
    return date.today()


def cmd_measures(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "measure": name,
            "population": spec["population"],
            "unit": spec["unit"],
            "period": "on 30 June each year" if name == "in-care" else source.FLOW,
            "splits": ["region", "ethnicity"] if spec["layout"] == "regions" else list(SPLITS),
        }
        for name, spec in source.MEASURES.items()
    ]


def check_totals(cells: list[source.Cell], meta: dict[str, Any]) -> None:
    """The entries sheets print the same yearly total up to four times; say so if they differ."""
    totals: dict[str, dict[str, Any]] = {}
    for cell in cells:
        if cell["region"] == source.ALL_REGIONS and all(name == source.TOTAL for name in cell["split"].values()):
            totals.setdefault(cell["year"], {})[cell["block"]] = cell["value"]
    for year, found in sorted(totals.items()):
        if len(set(found.values())) > 1:
            shown = ", ".join(f"{value} by {block}" for block, value in found.items())
            meta.setdefault("warnings", []).append(f"The source's own totals for {year} disagree: {shown}.")


def cmd_get(args: argparse.Namespace, meta: dict[str, Any]) -> list[dict[str, Any]]:
    layout = source.MEASURES[args.measure]["layout"]
    if layout == "regions" and args.by in ("age", "pathway"):
        raise SkillError(2, f"{args.measure} is not published by {args.by}; use --by region or --by ethnicity")
    if layout == "years" and args.region and (args.ethnicity or args.by not in (None, "region")):
        raise SkillError(2, f"{args.measure} is not published by region together with another split")
    if layout == "years" and args.ethnicity and args.by not in (None, "ethnicity"):
        raise SkillError(2, f"{args.measure} is not published by ethnicity together with another split")
    if (args.by == "region" and args.region) or (args.by == "ethnicity" and args.ethnicity):
        raise SkillError(2, f"--by {args.by} and --{args.by} cannot be used together")
    cells = all_cells = source.load(args.measure, current_date(), meta)
    years = sorted({cell["year"] for cell in cells})
    newest_regions = {cell["region"] for cell in cells if cell["year"] == years[-1]}
    if layout == "years":
        block = args.by or ("region" if args.region else "ethnicity")
        cells = [cell for cell in cells if cell["block"] == block]
        if not cells:
            raise SkillError(6, f"Oranga Tamariki workbook changed: it has no figures for {args.measure} by {block}")
        # Each split has its own rows, so one can stop before the others.
        block_years = sorted({cell["year"] for cell in cells})
        absent = [year for year in years if year not in block_years]
        if absent:
            meta.setdefault("warnings", []).append(
                (f"STALE: the figures by {block} stop at {block_years[-1]}. " if block_years[-1] < years[-1] else "")
                + f"The source has no figures by {block} for {', '.join(absent)}, but has other figures for {args.measure} then."
            )
        years = block_years
        newest_regions = {cell["region"] for cell in cells if cell["year"] == years[-1]}
        meta["latest_data"] = f"{int(years[-1][:4]) + 1}-06-30"
    if args.region:
        region = match_name(args.region, [cell["region"] for cell in cells], "region", REGION_ALIASES)
        cells = [cell for cell in cells if cell["region"] == region]
    elif args.by != "region":
        cells = [cell for cell in cells if cell["region"] == source.ALL_REGIONS]
    group = source.TOTAL
    if args.ethnicity:
        group = match_name(args.ethnicity, [*source.ETHNIC_GROUPS, source.TOTAL], "ethnic group")
    if args.by not in ("ethnicity", "age", "pathway"):
        cells = [cell for cell in cells if all(name == group for name in cell["split"].values())]
    held = sorted({cell["year"] for cell in cells})
    if held[-1] < years[-1]:
        word = fold(args.region or "").split()[0]
        newer = sorted(region for region in newest_regions if word in fold(region).split())
        meta.setdefault("warnings", []).append(
            f"STALE: {cells[0]['region']} figures stop at {held[-1]}; the source uses different regions after that"
            + (f". For later years try: {'; '.join(newer)} (a different area, so not comparable)." if newer else ".")
        )
    elif args.region and held[0] > years[0]:
        meta.setdefault("warnings", []).append(f"{cells[0]['region']} figures start at {held[0]}; the source used different regions before that.")
    wanted = args.year or ("latest" if args.by else "all")
    if wanted == "latest":
        cells = [cell for cell in cells if cell["year"] == held[-1]]
    elif wanted != "all":
        if wanted not in held:
            raise SkillError(2, f"no {wanted} figures here; years are {', '.join(held)}")
        cells = [cell for cell in cells if cell["year"] == wanted]
    if args.measure == "in-care":
        meta["warrants"] = "excluded; the source prints a second national total that includes them"
    if any(cell["split"].get("ethnicity") not in (None, source.TOTAL) for cell in cells):
        meta["ethnicity_basis"] = "Māori-Pacific children are a separate group: all tamariki Māori is Māori plus Māori-Pacific, and all Pacific children is Pacific plus Māori-Pacific"
    shown_years = {cell["year"] for cell in cells}
    if layout == "years":
        check_totals([cell for cell in all_cells if cell["year"] in shown_years], meta)
    if any(cell["region"] != source.ALL_REGIONS for cell in cells) and min(shown_years) < "2023/24" <= max(shown_years):
        meta.setdefault("warnings", []).append("Oranga Tamariki updated its region boundaries after 2023, so region figures before and after 2023/24 may not compare.")
    cells.sort(key=lambda cell: cell["year"])
    records = []
    for cell in cells:
        period = f"on 30 June 20{cell['year'][-2:]}" if args.measure == "in-care" else f"year to 30 June 20{cell['year'][-2:]}"
        records.append({"measure": args.measure, "period": period, "region": cell["region"], **cell["split"], "value": cell["value"], "status": cell["status"]})
    return limit_rows(records, args.limit, meta)


def year(value: str) -> str:
    if not re.fullmatch(r"20\d\d/\d\d|all|latest", value):
        raise argparse.ArgumentTypeError("must be a year to June such as 2024/25, or all, or latest")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Oranga Tamariki published statistics")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func: Any, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(func=func)
        return command

    add("measures", cmd_measures, "list the measures and what each one counts")
    get = add("get", cmd_get, "figures for one measure")
    get.add_argument("measure", choices=tuple(source.MEASURES), help="measure name from the measures command")
    get.add_argument("--region", help="one Oranga Tamariki region, for example Northland")
    get.add_argument("--ethnicity", help="one ethnic group as the source names it")
    get.add_argument("--by", choices=SPLITS, help="split the newest year, or the year asked for")
    get.add_argument("--year", type=year, help="2024/25, all or latest")
    get.add_argument("--limit", type=positive_int, default=100, help="most rows to return (default 100)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(argv, build_parser, BASE_META)


if __name__ == "__main__":
    raise SystemExit(main())
