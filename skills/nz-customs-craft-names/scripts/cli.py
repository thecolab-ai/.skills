#!/usr/bin/env python3
"""Find how New Zealand Customs writes a craft name or flight number."""
from __future__ import annotations

import re
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from email.utils import parsedate_to_datetime

import customs

URL = customs.SITE + "/business/import/lodge-your-import-entry/craft-names-and-flight-numbers"
KINDS = ("exact", "same letters", "zeros differ", "starts", "contains")
FEWEST = 1000
OLD_DAYS = 7


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


def written_at(url: str) -> str | None:
    """The file's Last-Modified header, which the shared fetcher does not pass on."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.build_opener(_Stay).open(request, timeout=10) as reply:
            return reply.headers.get("Last-Modified")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def parse(blob: bytes) -> Counter:
    """Every published name, unchanged, with how often it is listed."""
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:  # one accented name in the other common encoding
        text = blob.decode("cp1252", "replace")
    if re.search(r"[\x00-\x08\x0e-\x1f]", text):
        raise customs.Changed("the craft names file is no longer plain text")
    names = Counter(line for line in re.split(r"\r?\n", text) if line.strip())
    if "<html" in text.lower() or len(names) < FEWEST or not text.endswith("\n"):
        raise customs.Changed(f"the craft names file is incomplete ({len(names)} names)")
    return names


def bare(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def unpadded(text: str) -> tuple[str, str] | None:
    """A flight number as (carrier, number without leading zeros)."""
    found = re.fullmatch(r"([A-Z0-9]{2}|[A-Z]{3})0*([1-9]\d{0,3}[A-Z]?)", bare(text))
    return (found[1], found[2]) if found else None


def kind(asked: str, name: str) -> str | None:
    if name == asked:
        return "exact"
    if bare(name) == bare(asked):
        return "same letters"
    if unpadded(asked) and unpadded(asked) == unpadded(name):
        return "zeros differ"
    ours, theirs = " ".join(asked.upper().split()), " ".join(name.upper().split())
    # "P & O NEDLLOYD" has to find "P&O NEDLLOYD AUCKLAND", as spacing and punctuation vary in the list.
    if theirs.startswith(ours) or (bare(asked) and bare(name).startswith(bare(asked))):
        return "starts"
    return "contains" if ours in theirs else None


def find(args):
    asked = args.text.strip()
    if len(bare(asked)) < 3 and args.match != "exact":
        raise customs.InputError("give at least three letters or digits, or use --match exact")
    page = customs.page(URL, "Craft names and flight numbers")
    files = {link["url"] for link in customs.links_of(page.main, URL) if link["url"].lower().endswith(".txt")}
    if len(files) != 1:
        raise customs.Changed(f"expected one craft names file on the page, found {len(files)}")
    url, = files
    try:
        names = parse(customs.fetch(url))
    except customs.Changed as exc:
        exc.url = url
        raise
    facts = {"source_url": url, "landing_page": URL, "published": sum(names.values()), "distinct": len(names), "notes": []}
    try:
        when = parsedate_to_datetime(written_at(url) or "").astimezone(customs.NZ)
    except (TypeError, ValueError):
        facts["notes"].append("The server gave no date for the file, so its age is unknown.")
    else:
        facts["latest_data"] = when.isoformat(timespec="seconds")
        if (customs.nz_now() - when).days > OLD_DAYS:
            facts["notes"].append(f"Customs says the list is updated daily, but this file is {(customs.nz_now() - when).days} days old.")
    wanted = {"exact": KINDS[:1], "starts": KINDS[:4], "any": KINDS}[args.match]
    rows = [{"name": name, "match": found, "times_listed": count}
            for name, count in names.items() if (found := kind(asked, name)) in wanted]
    rows.sort(key=lambda row: (KINDS.index(row["match"]), row["name"]))
    facts["asked"] = asked
    facts["exact_match"] = asked in names
    if not facts["exact_match"]:
        facts["notes"].append(f"{asked!r} is not in the file in exactly that form.")
    return customs.capped(rows, args.limit, facts), facts


def show(row: dict) -> str:
    return f"{row['name']}  [{row['match']}]" + (f"  listed {row['times_listed']} times" if row["times_listed"] > 1 else "")


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("find", help="find a craft name or flight number in the published list")
    ask.add_argument("text", help="a craft name, flight number or part of one")
    ask.add_argument("--match", choices=("any", "exact", "starts"), default="any")
    ask.add_argument("--limit", type=customs.positive, default=50)
    ask.add_argument("--json", action="store_true")
    ask.set_defaults(handler=find)
    return customs.run(argv, parser, URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
