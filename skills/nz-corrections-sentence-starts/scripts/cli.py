#!/usr/bin/env python3
"""Prison sentences, remands, community sentences and post-prison orders started in New Zealand each June year."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skillbase as base  # noqa: E402
import starts  # noqa: E402

HOSTS = {"figure.nz"}
TABLE_PAGE = "https://figure.nz/table/a92lzpRKmyZ4b4lR"
SEARCH = "https://figure.nz/search/?query=Corrections&types=t"
PUBLISHER = "Department of Corrections and Stats NZ, republished by Figure.NZ"
LICENCE = "CC BY 4.0"
GAP = 5.0  # robots.txt asks for 5 seconds between requests
BUSY_WAIT = 10.0
SERIES = {
    "prison": ("Annual sentenced prisoner throughput", "prison sentences started"),
    "remand": ("Annual remand prisoner throughput", "custodial remand periods started"),
    "community": ("Annual community sentence offender population", "community sentences started"),
    "post-prison": ("Annual post-prison offender population", "post-prison orders started"),
}
NOTE = ("Counts sentences, remands or orders that started in the year to 30 June, not people: one person can be counted more than once. "
        "Figures are rounded to multiples of 3, so parts may not add up to totals.")
LENGTHS = {"prison": "Length is what the court imposed, not time served.", "remand": "Length is time actually spent on remand."}


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    for name in ("prison", "remand"):
        command = commands.add_parser(name, help=f"{SERIES[name][1]}, by any mix of offence, length, age, sex and ethnicity")
        command.add_argument("--by", choices=["year", *starts.DIMENSIONS], default="year", help="what to split the answer by (default year)")
        for dimension in starts.DIMENSIONS:
            command.add_argument(f"--{dimension}", help=f"only this {dimension}, by name or part of it (default all)")
        command.add_argument("--year", help="June year, such as 2024 (default latest, or every year with --by year)")
    command = commands.add_parser("community", help="community sentences started: home detention, community work, supervision and others")
    command.add_argument("--type", help="yearly figures for one type, such as 'home detention'")
    command.add_argument("--by", choices=["type", "offence", "sex", "age"], help="how to split all community sentences (default type)")
    command = commands.add_parser("post-prison", help="parole, release on conditions and other orders started after prison")
    command.add_argument("--type", help="one type of order by offence, such as parole")
    command.add_argument("--by", choices=["type", "sex"], help="how to split all orders (default type)")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def get(url: str) -> bytes:
    """Figure.NZ often answers 503 for a moment. Wait and ask again, twice at most."""
    for left in (2, 1, 0):
        try:
            return base.get_bytes(url, HOSTS, gap=GAP, timeout=90)
        except base.nzfetch.FetchError as exc:
            if exc.status != 503 or not left:
                raise
            base.pace(url, BUSY_WAIT)


def dataset(series: str) -> tuple[dict, dict]:
    """(Figure.NZ's entry for the newest table of a series, provenance). Table addresses change with each release."""
    measure, unit = SERIES[series]
    pattern = re.compile(rf"Corrections - {re.escape(measure)} for Year ended June \d{{4}}\W(20\d\d)")
    found = [(int(m[1]), item) for item in starts.results(get(SEARCH).decode("utf-8")) if (m := pattern.fullmatch(str(item.get("title", "")).strip()))]
    if not found:
        raise base.SourceChanged(f"Figure.NZ's search no longer lists '{measure}'")
    year, item = max(found, key=lambda pair: pair[0])
    try:
        meta = {**base.provenance(urljoin(SEARCH, item["url"]), PUBLISHER, licence=LICENCE, latest_data=f"{year}-06-30"),
                "release": f"{item['dataset']['name']}, released {item['dataset']['date_released']}", "unit": unit, "note": NOTE,
                "newer_figures": f"This copy stops at June {year}. Stats NZ publishes later figures in Aotearoa Data Explorer, under Crime and justice, Corrections."}
        return {"csv": urljoin(SEARCH, item["csv_url"]), "page": urljoin(SEARCH, item["url"])}, meta
    except (KeyError, TypeError):
        raise base.SourceChanged("Figure.NZ's search result has a new layout") from None


def whole(args):
    """Prison and remand: read the whole file and pick the published rows."""
    entry, meta = dataset(args.command)
    data, values, skipped = starts.cube(get(entry["csv"]))
    years = sorted(values["year"])
    if args.year and args.year not in years:
        raise base.InputError(f"no figures for {args.year}; the file covers June years {years[0]} to {years[-1]}")
    chosen = {}
    for name in starts.DIMENSIONS:
        given = getattr(args, name)
        if given and args.by == name:
            raise base.InputError(f"use --{name} or --by {name}, not both")
        try:
            chosen[name] = [starts.choose(given, values[name], name)] if given else values[name] if args.by == name else [starts.TOTALS[name]]
        except starts.NoMatch as exc:
            raise base.InputError(str(exc)) from None
    span = [args.year] if args.year else years if args.by == "year" else years[-1:]
    keys = [(year,) for year in span]
    for name in starts.DIMENSIONS:
        keys = [(*key, value) for key in keys for value in chosen[name]]
    rows = [{"june_year": int(key[0]), **{n: starts.shown(v) for n, v in zip(starts.DIMENSIONS, key[1:])}, "starts": data[key]} for key in keys if key in data]
    if args.by != "year":
        rows.sort(key=lambda row: row[args.by] == "All")  # the total goes last
    bad = [{k: v for k, v in s.items() if k != "_key"} for s in skipped if s["_key"] in set(keys)]
    absent = len(keys) - len(rows) - len(bad)
    if absent:
        meta["not_listed"] = (f"The source has no row for {absent} of the {len(keys)} combinations asked for. "
                              "It leaves out combinations with no starts, or too few to show after rounding.")
    meta["note"] += " " + LENGTHS[args.command]
    meta["file_url"] = entry["csv"]
    return rows, base.mark_partial(meta, bad)


def published(args):
    """Community sentences and post-prison orders: these files are too large to fetch, so use the tables behind the charts."""
    if args.type and args.by:
        raise base.InputError("use --type or --by, not both")
    entry, meta = dataset(args.command)
    charts = [c for c in starts.results(get(entry["page"]).decode("utf-8")) if c.get("type") == "chart_instance"]
    if args.type:
        pattern = re.compile(r"(.+?) (?:sentences given|orders issued) .*")
        types = {m[1]: c for c in charts if (m := pattern.fullmatch(c["title"])) and m[1] != "Community"}
        try:
            chart = types[starts.choose(args.type, list(types), "type")]
        except starts.NoMatch as exc:
            raise base.InputError(str(exc)) from None
    else:
        wanted = {"type": "By type,", "offence": "By main offence,", "sex": "By sex,", "age": "By age and sex"}[args.by or "type"]
        chart = next((c for c in charts if c["title"].startswith("Community ") and "work" not in c["title"] and c["subtitle"].startswith(wanted)
                      and not c["title"].startswith("Community detention")), None)
        if chart is None:
            raise base.SourceChanged(f"Figure.NZ no longer publishes this series {wanted.lower().rstrip(',')}")
    url = urljoin(SEARCH, chart["url"])
    _, found, skipped = starts.chart(get(url).decode("utf-8"), SERIES[args.command][0])
    rows = []
    for row in found:
        record = {"june_year": int(row["Year ended June"])}
        kind = row.get("Sentence") or row.get("Order")
        record["type"] = "All" if kind in {None, "Total", "Community sentences"} else kind
        for column, name in (("Main offence", "offence"), ("Age group", "age"), ("Sex", "sex")):
            if column in row:
                record[name] = starts.shown(row[column])
        rows.append({**record, "starts": row["starts"]})
    if not rows:
        raise base.SourceChanged("the chart's table has no figures that can be read")
    meta = {**meta, "source_url": url, "table": f"{chart['title']}. {chart['subtitle']}", "latest_data": f"{max(r['june_year'] for r in rows)}-06-30"}
    return rows, base.mark_partial(meta, skipped)


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"prison": whole, "remand": whole, "community": published, "post-prison": published},
                    source_url=TABLE_PAGE, publisher=PUBLISHER, licence=LICENCE, title="june_year")


if __name__ == "__main__":
    raise SystemExit(main())
