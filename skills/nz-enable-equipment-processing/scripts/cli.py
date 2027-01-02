#!/usr/bin/env python3
"""The dates Enable New Zealand is up to with disability equipment requests."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import dom
from runtime import NZ, Parser, SourceChanged, fetch, run

URL = "https://www.enable.co.nz/access-support/equipment/get-equipment/disability-support-services-processing-times"
HOSTS = ("www.enable.co.nz",)
PUBLISHER = "Enable New Zealand"
LICENCE = ("Enable New Zealand copyright: may be shared unchanged, not sold, with its disclaimers "
           "(https://www.enable.co.nz/about-us/about-this-site/copyright)")
QUEUES = {"priority-1-review": re.compile(r"reviewing .*priority 1 equipment requests", re.I),
          "successful-trials": re.compile(r"processing .*successful trials", re.I)}
BAND_1 = re.compile(r"^Band 1 equipment\b", re.I)
DATE = re.compile(r"\bas at\s+(\d{1,2} [A-Z][a-z]+ 20\d\d)\b")
OLD = timedelta(days=10)


def today() -> date:
    return datetime.now(NZ).date()


def up_to(text: str) -> date:
    found = DATE.findall(text)
    if len(found) != 1:
        raise ValueError(f"{len(found)} dates where one was expected")
    when = datetime.strptime(found[0], "%d %B %Y").date()
    if when > today():
        raise ValueError(f"the date {when.isoformat()} is in the future")
    return when


def answer(args) -> tuple[list[dict], dict]:
    root = dom.parse(fetch(URL, HOSTS))
    articles = [node for node in root.all("article") if node.attrs.get("id") == "main-content"]
    if len(articles) != 1 or not re.search(r"processing times", " ".join(h.text() for h in articles[0].all("h1")), re.I):
        raise SourceChanged("the page on processing times was not found")
    rows, skipped, statements = [], [], []
    for tag, text, _node in dom.blocks(articles[0]):
        if tag not in ("p", "li"):
            continue
        queue = next((name for name, words in QUEUES.items() if words.search(text)), None)
        if BAND_1.search(text):
            rows.append({"queue": "band-1", "up_to_date": None, "text": text})
        elif queue or re.search(r"\bas at\b", text):
            try:
                rows.append({"queue": queue or "other", "up_to_date": up_to(text).isoformat(), "text": text})
            except ValueError as exc:
                skipped.append({"record": text[:200], "reason": str(exc)})
        else:
            statements.append(text)
    dates = [row["up_to_date"] for row in rows if row["up_to_date"]]
    if not dates:
        raise SourceChanged("no processing date could be read" + (f": {skipped[0]['record']}" if skipped else ""))
    for name in [*QUEUES, "band-1"]:
        found = sum(row["queue"] == name for row in rows)
        if found > 1:
            raise SourceChanged(f"the page has {found} lines for {name}")
        if not found and not any(name in QUEUES and QUEUES[name].search(bad["record"]) for bad in skipped):
            skipped.append({"record": name, "reason": "the page no longer mentions this queue"})
    newest = date.fromisoformat(max(dates))
    notes = ["The page does not show when it was last updated. These dates say where each queue is, not how long a request will take."]
    if today() - newest > OLD:
        notes.append(f"The newest date on the page is {newest.isoformat()}, {(today() - newest).days} days ago, although it says it is "
                     "updated twice a week. It may be out of date.")
    coverage = [p.text() for p in root.all("p") if re.search(r"Bombay Hills", p.text())]
    return rows, {"latest_data": newest.isoformat(), "page_statements": statements, "coverage": coverage[0] if coverage else None,
                  "skipped": skipped, "notes": notes}


def show(args, results: list[dict], meta: dict) -> None:
    for row in results:
        print(f"{row['queue']}: {row['up_to_date'] or 'no date'}\n  {row['text']}")
    print("\nAlso on the page:")
    for text in meta["page_statements"]:
        print(f"  {text}")
    if meta["coverage"]:
        print(f"  {meta['coverage']}")


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    times = commands.add_parser("times", help="the date each queue is up to", allow_abbrev=False)
    times.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-enable-equipment-processing", source_url=URL, publisher=PUBLISHER, licence=LICENCE,
               argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
