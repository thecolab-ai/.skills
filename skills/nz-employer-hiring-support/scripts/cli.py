#!/usr/bin/env python3
"""Government help for New Zealand employers to hire, train or keep staff, from Work and Income."""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

import msd
from runtime import InputError, Parser, SourceChanged, given, nzfetch, plain, run

PATH = "/employers/subsidies-training-and-other-help"
URL = msd.SITE + PATH
PUBLISHER = "Work and Income, Ministry of Social Development"
PAYS = re.compile(r"what you can get|payment rates|how much|programmes? offers?\b", re.I)
FIGURE = re.compile(r"\$\s?\d|\d%")
DECIDES = "Work and Income decides each case. This is its published text, not advice."


def programmes(page: msd.Page) -> list[dict[str, str]]:
    """Every page linked from the directory at an address below its own, once each."""
    found: dict[str, dict[str, str]] = {}
    for link in msd.web_links(page.main, URL):
        parts = urllib.parse.urlsplit(link["url"])
        slug = re.fullmatch(re.escape(PATH) + r"/([a-z0-9-]+)/?", parts.path)
        if slug and parts.hostname in msd.HOSTS and slug[1] not in found:
            found[slug[1]] = {"programme": slug[1], "title": link["text"], "source_url": msd.SITE + PATH + "/" + slug[1]}
    if len(found) < 2:
        raise SourceChanged("the directory no longer links its programme pages")
    return list(found.values())


def pick(items: list[dict[str, str]], wanted: str) -> dict[str, str]:
    want = plain(wanted)
    exact = [i for i in items if want in (plain(i["programme"]), plain(i["title"]))]
    found = exact or [i for i in items if want in plain(i["title"]) or want in plain(i["programme"])]
    if len(found) == 1:
        return found[0]
    raise InputError(f"{'More than one programme matches' if found else 'No programme called'} {wanted!r}. Programmes: "
                     + "; ".join(f"{i['programme']} ({i['title']})" for i in found or items))


def grouped(page: msd.Page) -> list[tuple[str | None, dict[str, Any]]]:
    """Each section with the main heading it sits under."""
    out, main = [], None
    for section in page.sections():
        if section["level"] == 2:
            main = section["heading"]
        out.append((main if section["level"] > 1 else None, section))
    return out


def written(main: str | None, section: dict[str, Any]) -> dict[str, Any]:
    heading = section["heading"]
    if heading and main and heading != main:
        heading = f"{main}: {heading}"
    links = [link for _tag, _text, node in section["blocks"] for link in msd.web_links(node, URL)]
    return {"section": heading or "Overview", "text": msd.lines(section["blocks"]), "links": links}


def amounts(page: msd.Page, item: dict[str, str]) -> dict[str, Any]:
    parts = [(main, section) for main, section in grouped(page) if section["blocks"]]
    kept = [pair for pair in parts if pair[0] and PAYS.search(pair[0])]
    if not kept:
        kept = [pair for pair in parts if FIGURE.search(" ".join(msd.lines(pair[1]["blocks"])))]
    overview = next((msd.lines(section["blocks"]) for _main, section in parts if section["heading"] is None), [])
    row: dict[str, Any] = {**item, "title": page.title, "page_updated": page.updated, "overview": overview,
                           "sections": [written(*pair) for pair in kept]}
    if not kept:
        row["note"] = "This page does not state an amount."
    return row


def answer(args) -> tuple[list[dict], dict]:
    directory = msd.get(PATH)
    items = programmes(directory)
    if args.command == "programmes":
        return items, {"latest_data": directory.updated, "notes": [DECIDES]}
    if args.command == "programme" or args.programme:
        item = pick(items, args.programme)
        page = msd.get(item["source_url"])
        rows = [amounts(page, item)] if args.command == "amounts" else [
            {**item, "title": page.title, "page_updated": page.updated,
             "sections": [written(*pair) for pair in grouped(page) if pair[1]["blocks"]]}]
        return rows, {"latest_data": page.updated, "source_url": item["source_url"], "notes": [DECIDES]}
    rows, skipped = [], []
    for item in items:
        try:
            rows.append(amounts(msd.get(item["source_url"]), item))
        except (nzfetch.FetchError, ValueError) as exc:
            if not rows and len(skipped) >= 2:  # three failures and nothing read: an outage, not an odd page
                raise
            skipped.append({"record": item["title"], "reason": str(exc)[:200], "source_url": item["source_url"]})
    if not rows:
        raise SourceChanged("no programme page could be read")
    dates = sorted(row["page_updated"] for row in rows)
    return rows, {"latest_data": dates[-1], "oldest_page": dates[0], "total": len(items), "skipped": skipped, "notes": [DECIDES]}


def show(args, results: list[dict], meta: dict) -> None:
    for row in results:
        if args.command == "programmes":
            print(f"{row['programme']}: {row['title']}\n  {row['source_url']}")
            continue
        print(f"\n== {row['title']} (page updated {row['page_updated']})\n   {row['source_url']}")
        for line in row.get("overview", []):
            print("  " + line)
        for section in row["sections"]:
            print(f"\n  {section['section']}\n" + "\n".join("    " + line for line in section["text"]))
        if row.get("note"):
            print("  " + row["note"])


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    listed = commands.add_parser("programmes", help="list the programmes", allow_abbrev=False)
    paid = commands.add_parser("amounts", help="what each programme pays, word for word", allow_abbrev=False)
    paid.add_argument("--programme", type=given, help="only one programme, by any part of its name")
    one = commands.add_parser("programme", help="one programme's whole page by section", allow_abbrev=False)
    one.add_argument("programme", type=given, help='any part of its name, e.g. "flexi-wage"')
    for command in (listed, paid, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-employer-hiring-support", source_url=URL, publisher=PUBLISHER,
               licence=msd.LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
