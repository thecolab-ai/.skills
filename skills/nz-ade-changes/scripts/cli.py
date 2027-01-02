#!/usr/bin/env python3
"""Stats NZ's dated notices of revised, corrected, new and ended tables in Aotearoa Data Explorer."""
from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from datetime import date, datetime
from typing import Any

from statsnz import ORIGIN, ArgumentParser, Page, SourceError, clean, cut, fold, load_page, meta_for, positive, result_envelope, run

PAGE_URL = ORIGIN + "/large-datasets/aotearoa-data-explorer-changes-by-date/"
CODE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
NOTES = ["Stats NZ does not say this page lists every change, so a table with no notice may still have changed."]


def iso_day(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use a real date as YYYY-MM-DD") from exc


def item(content: str) -> dict[str, Any]:
    name = clean(content)
    out: dict[str, Any] = {"name": name}
    codes = CODE.findall(name)
    if codes:
        out["codes"] = codes
    link = re.search(r'href="(https?://[^"]+)"', content)
    if link:
        out["url"] = clean(link.group(1))
    return out


def notices(page: Page, skipped: list[str]) -> list[dict[str, Any]]:
    """Every dated notice, newest first. A list stays with the paragraph above it."""
    out: list[dict[str, Any]] = []
    anchor, current = "", None
    for tag, attributes, inner in re.findall(r"<(h2|h3|p|ul|ol)\b([^>]*)>(.*?)</\1>", page.text(), re.S | re.I):
        text = clean(inner)
        if tag == "h2":
            found = re.search(r'\bid="([^"]+)"', attributes + inner)
            anchor, current = f"#{found.group(1)}" if found else "", None
        elif tag == "h3":
            if not text:
                continue
            found = re.match(r"(\d{1,2} [A-Z][a-z]+ 20\d\d)\s*:\s*(\S.*)", text)
            try:
                day = datetime.strptime(found.group(1), "%d %B %Y").date() if found else None
            except ValueError:
                day = None
            if not day:
                skipped.append(text)
                current = None
                continue
            current = {"date": day.isoformat(), "title": found.group(2), "parts": [], "url": PAGE_URL + anchor}
            out.append(current)
        elif current is None:
            continue
        elif tag == "p":
            said = clean(re.sub(r"<br\s*/?>", " / ", re.sub(r"(<br\s*/?>\s*)+$", "", inner)))
            said = re.sub(r"\s+([.,;])", r"\1", said)
            if said:
                part: dict[str, Any] = {"text": said}
                links = [clean(u) for u in re.findall(r'href="([^"]+)"', inner) if not u.startswith("mailto:")]
                if links:
                    part["links"] = [urllib.parse.urljoin(ORIGIN, u) for u in links]
                current["parts"].append(part)
        else:
            items = [item(i) for i in re.findall(r"<li\b[^>]*>(.*?)</li>", inner, re.S) if clean(i)]
            if not current["parts"] or "items" in current["parts"][-1]:
                current["parts"].append({"text": None})
            current["parts"][-1]["items"] = items
    if not any(r["parts"] for r in out):
        raise SourceError(6, "the Stats NZ change page has no dated notices; its layout has changed", page.url)
    empty = [r for r in out if not r["parts"]]
    skipped += [f"{r['date']}: {r['title']} (no text)" for r in empty]
    return sorted((r for r in out if r["parts"]), key=lambda r: r["date"], reverse=True)


def words_of(row: dict[str, Any]) -> str:
    parts = [row["title"]]
    for part in row["parts"]:
        parts += [part["text"] or "", *(i["name"] for i in part.get("items", []))]
    return " ".join(parts)


def changes(args: argparse.Namespace) -> dict[str, Any]:
    if args.since and args.until and args.since > args.until:
        raise SourceError(2, "--since must be on or before --until", PAGE_URL)
    words = fold(args.match or "").split()
    if args.match is not None and not words:
        raise SourceError(2, "supply at least one word to match", PAGE_URL)
    if args.table and not CODE.fullmatch(args.table.upper()):
        raise SourceError(2, "a table code looks like CEN23_MAO_071. Use --match for words from a table's name", PAGE_URL)
    page = load_page(PAGE_URL)
    skipped: list[str] = []
    rows = notices(page, skipped)
    first, last = rows[-1]["date"], rows[0]["date"]
    codes = {c for r in rows for c in CODE.findall(words_of(r))}
    warnings = []
    early = (args.since and args.since.isoformat() < first) or (args.until and args.until.isoformat() < first)
    if early:
        warnings.append(f"The page starts at {first}. Changes before that date are not covered.")
    if args.since:
        rows = [r for r in rows if r["date"] >= args.since.isoformat()]
    if args.until:
        rows = [r for r in rows if r["date"] <= args.until.isoformat()]
    if words:
        rows = [r for r in rows if all(re.search(rf"(?:^| ){re.escape(w)}", fold(words_of(r))) for w in words)]
    if args.table:
        wanted = args.table.upper()
        rows = [r for r in rows if wanted in CODE.findall(words_of(r))]
        if not rows:
            warnings.append(f"No notice names the code {wanted}. Only {len(codes)} codes appear on the page, because many notices give table names alone. "
                            "Try --match with words from the table's name.")
    shown, counts = cut(rows, args.limit)
    if args.brief:
        shown = [{**r, "parts": [{**{k: v for k, v in p.items() if k != "items"}, **({"items_left_out": len(p["items"])} if "items" in p else {})}
                                 for p in r["parts"]]} for r in shown]
    counts["complete"] = counts["complete"] and not early
    return result_envelope(shown, meta_for(PAGE_URL, page.retrieved_at, last, page=page, skipped=skipped, **counts,
                                           notices_from=first, notices_to=last, warnings=warnings, notes=NOTES))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        yield f"{r['date']}: {r['title']}"
        for part in r["parts"]:
            if part["text"]:
                yield f"  {part['text']}"
            for one in part.get("items", []):
                yield f"  - {one['name']}"
            if part.get("items_left_out"):
                yield f"  (listed items left out: {part['items_left_out']})"
        yield f"  {r['url']}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("changes", help="dated change notices, newest first")
    command.add_argument("--since", type=iso_day, metavar="YYYY-MM-DD")
    command.add_argument("--until", type=iso_day, metavar="YYYY-MM-DD")
    command.add_argument("--match", help="words in the title, text or table names")
    command.add_argument("--table", help="a table code, such as CEN23_MAO_071")
    command.add_argument("--limit", type=positive)
    command.add_argument("--brief", action="store_true", help="leave out lists of tables")
    command.add_argument("--json", action="store_true", help="machine-readable output")
    command.set_defaults(run=changes)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, PAGE_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
