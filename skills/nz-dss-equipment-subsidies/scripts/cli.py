#!/usr/bin/env python3
"""Read what Disability Support Services pays toward hearing aids, children's glasses and home modifications."""
from __future__ import annotations

from datetime import date
import re

import dss
from provenance import provenance, result_envelope
import runner
from runner import InputError, SourceChanged
import sections
import web

AIDS = "/disabled-people/support-and-services/equipment-and-aids"
HOMES = "/disabled-people/support-and-services/housing-and-transport/modifying-your-home/what-home-modifications-we-can-fund"
PAGES = {
    "hearing-aids": (f"{AIDS}/deaf-or-hearing-loss-equipment-for-adults/guide-to-hearing-aids-subsidy", "hearing aid subsidy scheme"),
    "childrens-glasses": (f"{AIDS}/childrens-spectacle-subsidy", "childrens spectacle subsidy"),
    "home-modifications": (HOMES, "home modifications we can fund"),
    "cost-contributions": (f"{HOMES}/cost-contributions", "cost contributions"),
    "income-test": (f"{HOMES}/income-and-cash-asset-test", "income and cash asset test"),
}
SUM = re.compile(r"\$\s?\d+(?:,\d{3})*(?:\.\d+)?")
GST = re.compile(r"^\s*\(?(including|excluding) GST\b", re.I)


def source():
    return provenance(dss.ROOT + PAGES["childrens-glasses"][0], dss.OWNER, licence=dss.LICENCE)


def sums(part):
    """Each sum in a part, with its sentence or table row, and whether the words straight after it say GST is in or out."""
    found = []
    for item in sections.amounts([part]):
        wording = item.get("wording") or "; ".join(f"{key}: {value}" for key, value in item["table_row"].items())
        for match in SUM.finditer(wording):
            said = GST.match(wording[match.end():])
            found.append({"amount": match.group(), "gst": said.group(1).lower() if said else "not stated beside this figure", "wording": wording})
    return found


def describe(pages, skipped, rows):
    meta = dss.meta(pages, skipped, rows)
    old = [f"{page['page']} ({page['page_updated']})" for page in pages
           if page["page_updated"] and (date.today() - date.fromisoformat(page["page_updated"])).days > 365]
    if old:
        meta["warnings"].append(f"Not updated for more than a year: {', '.join(old)}. The amounts are the ones published now, but nothing confirms them since.")
    return meta


def amounts(topics):
    """Each part that states a sum, in full, so that no figure is given without its conditions."""
    pages, skipped = dss.several({name: PAGES[name] for name in topics})
    rows, silent = [], []
    for page in pages:
        found = [{**dss.row(page, part), "amounts": sums(part)} for part in page["parts"] if sums(part)]
        if not found:
            silent.append(page["page"])
        rows += found
    if not rows:
        raise SourceChanged("The page shows no dollar amount where it used to.")
    meta = describe(pages, skipped, rows)
    hearing = [row for row in rows if row["page"] == "hearing-aids"]
    if hearing and not any("subsidy" in web.fold(row["heading"]) for row in hearing):
        meta["warnings"].append("Partial answer: no amount found under the hearing aid subsidy heading. Shop prices are not the subsidy.")
    if silent:
        meta["warnings"].append(f"Partial answer: no dollar amount was found on: {', '.join(silent)}.")
    return result_envelope(rows, meta)


def read(topic, words):
    if any(len(web.fold(item)) < 2 for item in words):
        raise InputError("Give at least two letters to look for.")
    page = dss.load(topic, *PAGES[topic])
    rows = [dss.row(page, part) for part in page["parts"] if not words or sections.mentions(part, words)]
    meta = describe([page], [], rows)
    if not rows:
        meta["warnings"].append("No part of this page uses those words. That does not mean something is or is not funded.")
    return result_envelope(rows, meta)


def build_parser():
    parser = runner.Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    money = commands.add_parser("amounts", help="every part that states a dollar amount, with its conditions")
    money.add_argument("topics", nargs="*", metavar="topic", help=f"any of: {', '.join(PAGES)} (default: all)")
    whole = commands.add_parser("read", help="one page in full, or its parts that mention some words")
    whole.add_argument("topic", choices=PAGES)
    whole.add_argument("words", nargs="*", help="only parts that mention any of these, such as repairs")
    for command in (money, whole):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def lookup(argv):
    args = runner.cli_args.parse(build_parser(), argv)
    if args.command == "read":
        return read(args.topic, args.words)
    unknown = [name for name in args.topics if name not in PAGES]
    if unknown:
        raise InputError(f"Unknown topic {unknown[0]!r}. Choose from: {', '.join(PAGES)}.")
    return amounts(list(dict.fromkeys(args.topics)) or list(PAGES))


def main(argv=None):
    return runner.main(argv, lookup, source)


if __name__ == "__main__":
    raise SystemExit(main())
