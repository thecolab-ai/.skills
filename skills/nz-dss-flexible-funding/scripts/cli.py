#!/usr/bin/env python3
"""Read the rules for disability flexible funding from Disability Support Services."""
from __future__ import annotations

import re

import dss
from provenance import provenance, result_envelope
import runner
from runner import InputError, SourceChanged
import sections
import web

BASE = "/disabled-people/flexible-funding"
FUNDING = {"funding": (BASE, "flexible funding")}
TIERS = {"tiers": (f"{BASE}/tiers-guidance", "hosted flexible funding")}
QUESTIONS = {"questions": (f"{BASE}/flexible-funding-2", "flexible funding questions and answers")}
CHOICE = {"choice-in-community-living": (
    "/disabled-people/support-and-services/housing-and-transport/living-at-home-and-in-a-community-residence/choice-in-community-living"
    "/understanding-the-purchase-guidelines", "purchasing guidelines")}
POLICIES = {"policies": ("/providers/disability-support-services-operational-policy", "operational policy")}
DOCUMENT = r"/assets/.+\.(pdf|docx?)$"
TIER_COLUMNS = {"Tier": "tier", "Level of host guidance": "level", "Disabled person": "disabled_person", "Host": "host"}


def source():
    return provenance(dss.ROOT + BASE, dss.OWNER, licence=dss.LICENCE)


def keep(page, wanted):
    return [dss.row(page, part) for part in page["parts"] if wanted(part)]


def approval():
    """Everything both pages say about prior approval, and which rules apply to older purchases."""
    pages, skipped = dss.several(FUNDING | QUESTIONS)
    rows, silent = [], []
    missing_transition = False
    for page in pages:
        found = keep(page, lambda part: any(web.fold(name).startswith("prior approval") for name in [part["heading"], *part["under"]]))
        if not found:
            silent.append(page["page"])
        if page["page"] == "questions":
            transition = keep(page, lambda part: "before 1 April 2026" in part["heading"])
            missing_transition = not transition
            found += transition
        rows += found
    if not rows:
        raise SourceChanged("The pages no longer have a part about prior approval.")
    meta = dss.meta(pages, skipped, rows)
    if missing_transition:
        meta["warnings"].append("Partial answer: the question about purchases before 1 April 2026 was not found.")
    if silent:
        meta["warnings"].append(f"Partial answer: no part about prior approval was found on: {', '.join(silent)}.")
    return result_envelope(rows, meta)


def tiers(wanted):
    page = dss.load("tiers", *TIERS["tiers"])
    tables = [part["table"] for part in page["parts"] if part.get("table") and set(part["table"][0]) == set(TIER_COLUMNS)]
    if len(tables) != 1:
        raise SourceChanged("The table of tiers is not where it used to be.")
    if (sorted(line["Tier"] for line in tables[0]) != ["1", "2", "3", "4"]
            or any(not all(line.values()) for line in tables[0])):
        raise SourceChanged("Expected one complete row for each of tiers 1 to 4.")
    rows, gaps = [], []
    for line in tables[0]:
        row = {TIER_COLUMNS[key]: value for key, value in line.items()}
        detail = [part for part in page["parts"] if re.match(rf"Tier {re.escape(str(row['tier']))}\b", part["heading"])]
        if wanted:
            row["responsibilities"] = [text for part in detail for text in part["text"]]
        if len(detail) != 1:
            gaps.append(str(row["tier"]))
        rows.append(row | {"page_updated": page["page_updated"], "url": page["url"]})
    if wanted:
        named = [row["tier"] for row in rows]
        rows = [row for row in rows if row["tier"] == wanted]
        gaps = [tier for tier in gaps if tier == wanted]
        if not rows:
            raise InputError(f"There is no tier {wanted!r} on the page. It lists: {', '.join(map(str, named))}.")
    meta = dss.meta([page], [], rows)
    if gaps:
        meta["warnings"].append(f"Partial answer: the page has no single list of responsibilities for tier {', '.join(gaps)}.")
    return result_envelope(rows, meta)


def choose(pages, words, files=None):
    """The parts of some pages that mention the words, or all of them."""
    if any(len(web.fold(item)) < 2 for item in words):
        raise InputError("Give at least two letters to look for.")
    if files:
        read, skipped = [dss.load(name, *where, files=files) for name, where in pages.items()], []
    else:
        read, skipped = dss.several(pages)
    rows = [row for page in read for row in keep(page, lambda part: not words or sections.mentions(part, words))]
    meta = dss.meta(read, skipped, rows)
    if not rows:
        meta["warnings"].append("No part of these pages uses those words. That does not mean something is allowed or refused.")
    return result_envelope(rows, meta)


def build_parser():
    parser = runner.Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("approval", help="what needs prior approval, who gives it and how it is decided")
    tier = commands.add_parser("tier", help="host support tiers")
    tier.add_argument("number", nargs="?", help="one tier, with its list of responsibilities")
    find = commands.add_parser("find", help="parts of the funding, tier and question pages that mention some words")
    find.add_argument("words", nargs="+", help="any of these, such as 'overseas travel'")
    choice = commands.add_parser("choice", help="the separate rules for Choice in Community Living")
    policies = commands.add_parser("policies", help="policy summaries with links to the documents")
    for command in (choice, policies):
        command.add_argument("words", nargs="*", help="only parts that mention any of these")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def lookup(argv):
    args = runner.cli_args.parse(build_parser(), argv)
    if args.command == "approval":
        return approval()
    if args.command == "tier":
        return tiers(args.number)
    if args.command == "find":
        return choose(FUNDING | TIERS | QUESTIONS, args.words)
    if args.command == "choice":
        return choose(CHOICE, args.words)
    return choose(POLICIES, args.words, DOCUMENT)


def main(argv=None):
    return runner.main(argv, lookup, source)


if __name__ == "__main__":
    raise SystemExit(main())
