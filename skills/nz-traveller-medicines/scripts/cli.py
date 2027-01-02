#!/usr/bin/env python3
"""What New Zealand Customs says about travelling with medicines."""
from __future__ import annotations

import re

import customs

URL = customs.SITE + "/travel-to-and-from-new-zealand/prohibited-and-restricted-items"
TITLE = "What you can and can't bring"
TOPICS = {"prescription": ("prescription",), "controlled": ("controlled drugs",),
          "pseudoephedrine": ("pseudoephedrine", "controlled drugs")}
TRADITIONAL = re.compile(r"\btraditional\b(?:/\w+)?\s+medicines?\b", re.I)


def rules(args):
    page = customs.page(URL, TITLE)
    panels = [(label, customs.sections(customs.lines_of(body, URL), label)) for label, body in page.accordions()]
    medicines = [parts for label, parts in panels if label.casefold() == "medicines"]
    if len(medicines) != 1:
        raise customs.Changed("the page no longer has one Medicines section")
    parts, notes = medicines[0], []
    # Every topic is checked on every run, so a lost part is never passed over in silence.
    chosen = {topic: [p for p in parts if any(word in p["heading"].casefold() for word in heads)] for topic, heads in TOPICS.items()}
    missing = [topic for topic, heads in TOPICS.items() if not any(heads[0] in p["heading"].casefold() for p in parts)]
    if missing and (args.topic is None or args.topic in missing):
        raise customs.Changed(f"the Medicines section has no part headed {', '.join(missing)}")
    if args.topic is None:
        rows = parts
    elif args.topic == "traditional":
        rows = [p for label, found in panels if label.casefold() != "medicines" for p in found if TRADITIONAL.search(p["text"])]
        if not rows:
            raise customs.Changed("the page no longer mentions traditional medicines")
    else:
        rows = chosen[args.topic]
        if args.topic == "pseudoephedrine":
            notes.append("The pseudoephedrine part says to follow the controlled drugs instructions, so both are given.")
    notes.append("Apart from medicines containing pseudoephedrine, the page does not say which named medicines are controlled drugs.")
    facts = {"source_url": URL, "topic": args.topic or "all medicines", "total": len(rows), "partial": False, "notes": notes}
    facts.update(customs.dates(page, notes))
    return rows, facts


def show(row: dict) -> str:
    links = "".join(f"\n  {link['text']}: {link['url']}" for link in row["links"])
    return " > ".join([*row["under"], row["heading"]]).upper() + "\n" + row["text"] + links


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("rules", help="the published rules, all of them or one topic")
    ask.add_argument("topic", nargs="?", choices=(*TOPICS, "traditional"), help="one part of the rules")
    ask.add_argument("--json", action="store_true")
    ask.set_defaults(handler=rules)
    return customs.run(argv, parser, URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
