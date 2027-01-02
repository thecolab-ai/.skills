#!/usr/bin/env python3
"""What Work and Income's policy manual says about Disability Allowance costs and the proof needed."""
from __future__ import annotations

import sys

import mapguide
from kit import Changed, InputError, Parser, failure, run
from mapguide import nzfetch, plain

INDEX = "https://map.workandincome.govt.nz/map/income-support/extra-help/disability-allowance/index.html"
FOLDER = INDEX.rsplit("/", 1)[0] + "/"
COST_GROUPS = ("Evidence required on application for Disability Allowance", "Costs paid for", "Types of costs",
               "Costs not included")
MAX_TOPICS = 5


def contents():
    """Every page in the Disability Allowance chapter, in order, with the headings above it."""
    page = mapguide.page(INDEX)
    if plain(page["title"]) != "disability allowance contents":
        raise Changed("the address no longer holds the Disability Allowance contents page")
    found, seen = [], set()

    def visit(node, path):
        for child in node.children:
            if isinstance(child, str):
                continue
            if child.tag != "li":
                visit(child, path)
                continue
            link = next((n for n in child.children if not isinstance(n, str) and n.tag == "a"), None)
            name = mapguide.text_of(link) if link else ""
            here = path
            if name:
                url = mapguide.urljoin(INDEX, link.attrs.get("href") or "")
                here = path + [name]
                if url.startswith(FOLDER) and url not in seen:
                    seen.add(url)
                    found.append({"topic": name, "slug": url[len(FOLDER):].removesuffix(".html"),
                                  "group": next((n for n in here if n in COST_GROUPS), here[0]),
                                  "under": " > ".join(path) or None, "url": url})
            visit(child, here)

    visit(page["content"], [])
    missing = [g for g in COST_GROUPS if not any(t["group"] == g for t in found)]
    if len(missing) == len(COST_GROUPS):
        raise Changed("the contents page lists none of the cost chapters")
    return found, missing, page["page_modified"]


def topics(args):
    found, missing, modified = contents()
    shown = found if args.all else [t for t in found if t["group"] in COST_GROUPS]
    if args.match and not plain(args.match):
        raise InputError("give text to match")
    if args.match:
        shown = [t for t in shown if plain(args.match) in plain(t["topic"])]
    meta = {"total_in_chapter": len(found), "returned": len(shown), "partial": bool(missing), "warnings": []}
    if modified:
        meta["latest_data"] = modified
        meta["latest_data_meaning"] = "the day the contents page was last changed"
    if missing:
        meta["warnings"].append("The contents page no longer has these chapters, so this list is incomplete: " + "; ".join(missing))
    if args.match and not shown:
        meta["warnings"].append("No topic title contains that text. The manual may still cover it under another title: "
                                "run topics without --match.")
    return shown, meta


def choose(wanted, found):
    """The one topic a name stands for: its slug or full title, else the only title that contains it."""
    key = plain(wanted)
    tail = plain(wanted.strip().removeprefix(FOLDER).removesuffix(".html"))
    if not key:
        raise InputError("give a topic name")
    exact = [t for t in found if key == plain(t["topic"]) or tail == plain(t["slug"])
             or tail == plain(t["slug"].removesuffix("-01"))]
    hits = exact or [t for t in found if t["group"] in COST_GROUPS and key in plain(t["topic"])]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise InputError(f"{wanted!r} matches {len(hits)} topics, use one slug: " + ", ".join(t["slug"] for t in hits))
    raise InputError(f"no topic called {wanted!r}. Run the topics command to see the names.")


def matching(sections, wanted):
    """Sections whose heading contains the text, with the smaller sections that sit under them."""
    kept, level = [], None
    for section in sections:
        if level is not None and section["level"] > level:
            kept.append(section)
        elif plain(wanted) in plain(section["heading"]):
            kept.append(section)
            level = section["level"]
        else:
            level = None
    return kept


def read(args):
    if len(args.topic) > MAX_TOPICS:
        raise InputError(f"ask for at most {MAX_TOPICS} topics at a time")
    if args.section and not plain(args.section):
        raise InputError("give a section heading")
    found, missing, _ = contents()
    chosen = []
    for name in args.topic:
        try:
            topic = choose(name, found)
        except InputError as exc:
            if missing:
                raise Changed("incomplete topic list, missing: " + "; ".join(missing)) from exc
            raise
        if topic not in chosen:
            chosen.append(topic)
    results, failed, errors, headings, without = [], [], [], [], []
    for topic in chosen:
        try:
            page = mapguide.page(topic["url"])
        except (nzfetch.FetchError, ValueError) as exc:
            errors.append(exc)
            failed.append({"topic": topic["topic"], "url": topic["url"], "reason": failure(exc)[1]})
            continue
        sections = page["sections"]
        if args.section:
            sections = matching(sections, args.section)
            headings += [s["heading"] for s in page["sections"]]
            if not sections:
                without.append(topic["topic"])
                continue
        results.append({**topic, "title": page["title"], "page_modified": page["page_modified"],
                        "all_sections": not args.section, "sections": sections})
    if not results and errors:
        raise errors[0]
    if not results:
        raise InputError(f"no section heading contains {args.section!r}. Headings: " + "; ".join(headings))
    meta = {"source_url": results[0]["url"] if len(chosen) == 1 else INDEX, "partial": bool(failed), "failed": failed,
            "warnings": ["This is staff policy as published, not a decision about what one person can get."]}
    dates = [r["page_modified"] for r in results if r["page_modified"]]
    if dates:
        meta["latest_data"] = max(dates)
        meta["latest_data_meaning"] = "the newest day one of these pages was changed; each result has its own page_modified"
    if without:
        meta["warnings"].append(f"No section heading contains {args.section!r} in: " + "; ".join(without))
    if failed:
        meta["warnings"].append("PARTIAL: could not read " + "; ".join(f"{f['topic']} ({f['reason']})" for f in failed))
    cells = {plain(c) for r in results for s in r["sections"] for t in s["tables"] for row in t for c in row}
    if {"up to 1000", "1000 1350"} <= cells:
        meta["warnings"].append("The printed engine size bands overlap at exactly 1000 cc. The source does not say which rate applies.")
    return results, meta


def show(payload):
    for row in payload["results"]:
        if "sections" not in row:
            depth = (row["under"] or "").removeprefix("Qualifications").count(" > ")
            print("  " * depth + f"{row['topic']}  [{row['slug']}]")
            continue
        print(f"\n{row['title']}\n{row['url']}\nPage last changed: {row['page_modified'] or 'not stated'}")
        for section in row["sections"]:
            print(f"\n{'#' * section['level']} {section['heading']}")
            for line in section["lines"]:
                mark = line.strip()
                if mark.startswith("[table ") and mark.endswith("]"):
                    for cells in section["tables"][int(mark[7:-1]) - 1]:
                        print("  | " + " | ".join(cells) + " |")
                else:
                    print(line)
    if not payload["results"]:
        print("No topic titles match.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("topics", help="list the cost and evidence topics")
    listing.add_argument("--match", help="only titles that contain this text")
    listing.add_argument("--all", action="store_true", help="every page in the chapter, also income test, reviews and debt")
    listing.set_defaults(answer=topics)
    reading = commands.add_parser("read", help="the full published text and tables of a topic")
    reading.add_argument("topic", nargs="+", help=f"topic title or slug, up to {MAX_TOPICS}")
    reading.add_argument("--section", help="only sections whose heading contains this text")
    reading.set_defaults(answer=read)
    for command in (listing, reading):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(argv, parser, lambda args: args.answer(args), show, source_url=INDEX,
               publisher=mapguide.PUBLISHER, licence=mapguide.LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
