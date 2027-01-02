#!/usr/bin/env python3
"""What New Zealand public servants said about work in the Public Service Census, by agency."""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import quote, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

import census  # noqa: E402
import psc  # noqa: E402
import skillbase as base  # noqa: E402

HOSTS = {"www.publicservice.govt.nz"}
SITE = census.ROOT.rstrip("/")
PUBLISHER = "Public Service Commission Te Kawa Mataaho"
LICENCE = "CC BY 4.0"
NOTE = "Shares of staff who answered a voluntary survey. They are what people said, not measured performance."


def build_parser():
    root = base.Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=base.Parser)
    commands.add_parser("topics", help="the result files and what each covers")
    command = commands.add_parser("results", help="answers on one topic for an agency or the whole Public Service")
    command.add_argument("topic", help="topic name or part of it, such as workload")
    command.add_argument("--agency", help="agency name or part of it; 'all' lists every agency (default the whole Public Service)")
    command.add_argument("--year", type=int, help="survey year, 2021 or 2025 (default every year in the file)")
    command.add_argument("--find", help="only questions or answers with these words")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return root


def pick(query, names, what):
    try:
        return psc.choose(query, names, what)
    except psc.NoMatch as error:
        raise base.InputError(str(error)) from None


def pick_topic(query):
    """A topic by its name or, failing that, by the words that describe it."""
    try:
        return psc.choose(query, list(census.TOPICS), "topic")
    except psc.NoMatch as error:
        described = {f"{name} ({spec['about']})": name for name, spec in census.TOPICS.items()}
        try:
            return described[psc.choose(query, list(described), "topic")]
        except psc.NoMatch as wider:
            raise base.InputError(str(error if "not in the source" in str(wider) else wider)) from None


def topics(_args):
    pages, rows, gone = {}, [], []
    for name, spec in census.TOPICS.items():
        address = census.ROOT + spec["page"]
        if address not in pages:
            pages[address] = census.files(base.get_text(address, HOSTS, gap=0.7))
        path = pages[address].get(name)
        if not path:
            gone.append({"topic": name, "reason": "its page no longer links to it"})
            continue
        rows.append({"topic": name, "covers": spec["about"], "page": address, "file": urljoin(SITE, quote(path, safe="/:%"))})
    if not rows:
        raise base.SourceChanged("no survey files found on the census pages")
    return rows, base.mark_partial({**base.provenance(SITE, PUBLISHER, licence=LICENCE), "latest_data": "2025 survey, closed 24 March 2025", "note": NOTE}, gone)


def results(args):
    topic = pick_topic(args.topic)
    spec = census.TOPICS[topic]
    address = census.ROOT + spec["page"]
    path = census.files(base.get_text(address, HOSTS, gap=0.7)).get(topic)
    if not path:
        raise base.SourceChanged(f"{address} no longer links to the {topic} file")
    source = urljoin(SITE, quote(path, safe="/:%"))
    try:
        rows, skipped = census.results(base.get_bytes(source, HOSTS), topic)
    except psc.Changed as error:
        raise base.SourceChanged(str(error)) from None
    years = sorted({row["year"] for row in rows})
    meta = {**base.provenance(source, PUBLISHER, licence=LICENCE), "page": address, "topic": topic, "latest_data": f"{years[-1]} survey", "years_in_file": years}
    if spec.get("base"):
        meta["asked_of"] = f"Only {spec['base']}, not all staff."
    if args.year is not None:
        if args.year not in years:
            raise base.InputError(f"the {topic} file has no results for {args.year}; it has {', '.join(map(str, years))}")
        rows = [row for row in rows if row["year"] == args.year]
    if spec.get("group"):
        if args.agency:
            raise base.InputError(f"{topic} is for the whole Public Service only; leave out --agency")
    elif (args.agency or "").strip().casefold() != "all":
        names = sorted({row["agency"] for row in rows})
        agency = pick(args.agency, names, "agency") if args.agency is not None else census.SYSTEM
        rows = [row for row in rows if row["agency"] == agency]
        if not rows:
            raise base.SourceChanged(f"the {topic} file has no {agency} row")
        meta["agency"] = agency
        if args.year is None and len(years) > 1 and len({row["year"] for row in rows}) == 1:
            meta["one_year_only"] = f"The file has {rows[0]['year']} results only for this agency."
    if args.find is not None:
        wanted = psc.fold(args.find)
        if not wanted:
            raise base.InputError("--find needs a word")
        choices = list(dict.fromkeys(row["question"] for row in rows))
        rows = [row for row in rows if any(wanted in psc.fold(str(row[key])) for key in ("question", "response"))]
        if not rows:
            meta["no_match"] = f"No question or answer has those words. The questions are: {'; '.join(choices)}"
    hidden = sum(row["proportion"] is None for row in rows)
    if hidden:
        meta["missing_results"] = f"{hidden} of {len(rows)} results are blank or show zeros that may represent withheld figures. Do not assume zero."
    rows.sort(key=lambda row: (-row["year"], row["question"], row["response"] if row.get("agency") else "", row.get("among", ""), row["proportion"] is None, -(row["proportion"] or 0)))
    meta["note"] = NOTE
    return rows, base.mark_partial(meta, skipped)


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build_parser(), {"topics": topics, "results": results}, source_url=SITE, publisher=PUBLISHER, licence=LICENCE,
                    title={"topics": "topic", "results": "response"})


if __name__ == "__main__":
    raise SystemExit(main())
