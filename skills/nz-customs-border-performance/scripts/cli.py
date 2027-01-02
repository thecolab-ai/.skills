#!/usr/bin/env python3
"""Look up border performance and interception figures in the newest New Zealand Customs annual report."""
from __future__ import annotations

import html
import re
from datetime import date, datetime
from urllib.parse import urljoin

from report import Report
from runner import NZ, InputError, Parser, SourceError, execute, fetch, plain, text_of
import empty_page

HOST = "www.customs.govt.nz"
PAGE = "https://www.customs.govt.nz/about-us/corporate-publications"
PUBLISHER = "New Zealand Customs Service"
LICENCE = "CC BY 4.0, New Zealand Customs Service. https://www.customs.govt.nz/about-us/about-this-website/copyright"
TOPICS = ("measures", "interceptions", "trade", "travellers")
MEASURES_AT_LEAST = 15


def now():
    return datetime.now(NZ).date()


def reports(where):
    """Annual reports on the publications page, newest first, each year once."""
    where["url"] = PAGE
    page = text_of(fetch(PAGE, HOST))
    empty_page.whole_list(page)
    found = {}
    for match in re.finditer(r'<a\b[^>]*href="(/media/[^"]+\.pdf)"[^>]*>(.*?)</a>((?:(?!<a\b).){0,300})', page, re.S):
        name = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", match[2])).split())
        year = re.fullmatch(r"(?:Customs )?Annual Report (20\d\d)", name)
        if not year:
            continue
        after = html.unescape(re.sub(r"<[^>]+>", " ", match[3])).lower()
        kind = "interactive" if "interactive" in after or "accessible" in match[1] else "printable"
        found.setdefault(int(year[1]), {}).setdefault(kind, urljoin(PAGE, match[1]))
    if not found:
        raise SourceError("no annual report was found on the Customs publications page")
    # A renamed or moved link must not silently promote an older report.
    for anchor in re.findall(r"<a\b[^>]*>(.*?)</a>", page, re.I | re.S):
        label = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", anchor)).split())
        listed = re.search(r"(?i)\bannual report (20\d\d)\b", label)
        if listed and int(listed[1]) not in found:
            raise SourceError(f"unrecognised annual report link for {listed[1]}")
    return [{"year": y, "year_ended": f"{y}-06-30", "url": links.get("interactive") or links["printable"]}
            for y, links in sorted(found.items(), reverse=True)]


def read(where):
    newest = reports(where)[0]
    today = now()
    if not today.year - 3 <= newest["year"] <= today.year:
        raise SourceError(f"the newest annual report on the page is for {newest['year']}")
    where["url"] = newest["url"]
    data = fetch(newest["url"], HOST, accept="application/pdf", max_bytes=30_000_000, timeout=60)
    if not data.startswith(b"%PDF"):
        raise SourceError("the annual report link did not return a PDF")
    report = Report(data, newest["year"])
    records = report.measures()
    if len(records) < MEASURES_AT_LEAST:
        raise SourceError(f"only {len(records)} performance measures could be read. The layout has probably changed")
    records += report.figures() + report.travellers()
    for record in records:
        record.setdefault("status", None)
        record.setdefault("quote", None)
        record["source_url"] = f"{newest['url']}#page={record['pdf_page']}"
    late = (today - date.fromisoformat(newest["year_ended"])).days > 550
    return records, {"licence": LICENCE, "latest_data": newest["year_ended"], "report": f"Annual Report {newest['year']}",
                     "reporting_year": f"1 July {newest['year'] - 1} to 30 June {newest['year']}",
                     "warning": "a newer annual report is due but is not on the Customs page" if late else None,
                     "partial": bool(report.missing), "skipped_count": len(report.missing), "skipped": report.missing}


def key(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain(text)).split())


def find(args, where):
    words = [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in key(args.words).split()]
    if not words or max(map(len, words)) < 3:
        raise InputError("give at least one word of 3 letters or more, such as firearms")
    records, facts = read(where)
    def match(record, *fields):
        text = key(" ".join(str(record[f] or "") for f in fields))
        return all(re.search(rf"(?<![a-z0-9]){re.escape(w)}", text) for w in words)
    first = [r for r in records if match(r, "id", "measure")]
    rest = [r for r in records if r not in first and match(r, "id", "measure", "note", "topic")]
    note = (f"Figures that match: {len(first + rest)}." if first or rest else
            "No figure that this skill reads matches these words. The report itself covers more. The list command shows what is read.")
    return first + rest, {**facts, "note": note}


def show_list(args, where):
    records, facts = read(where)
    if args.topic:
        records = [r for r in records if r["topic"] == args.topic]
        if not records:
            raise SourceError(f"no {args.topic} figures could be read: " + "; ".join(facts["skipped"]))
    return records, {**facts, "note": f"Figures: {len(records)}."}


def list_reports(args, where):
    rows = reports(where)
    return rows, {"licence": LICENCE, "latest_data": rows[0]["year_ended"], "note": "Only the newest report is read. Open the others from their links."}


def build():
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("find", help="figures that match some words")
    one.add_argument("words", help="such as firearms, or OC1.03")
    two = commands.add_parser("list", help="every figure this skill reads")
    two.add_argument("--topic", choices=TOPICS, help="only one group")
    commands.add_parser("reports", help="annual reports on the Customs page")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def show(args, records, meta):
    if args.command == "reports":
        for r in records:
            print(f"{r['year']} | year ended {r['year_ended']} | {r['url']}")
        print(meta["note"])
        return
    for r in records:
        print((f"{r['id']} " if r["id"] else "") + r["measure"] + (f" [{r['status']}]" if r["status"] else ""))
        print("  " + ", ".join(f"{v['period']}: {v['value']}" for v in r["values"])
              + (f" | standard: {r['standard']}" if r["standard"] else "") + f" | PDF page {r['pdf_page']}")
        if r["note"] and args.command == "find":
            print(f"  Note: {r['note']}")
    print(meta["note"])
    print(f"{meta['report']}, {meta['reporting_year']}. Figures are for years to 30 June.")
    if meta["warning"]:
        print(f"Warning: {meta['warning']}.")


def main(argv=None):
    return execute(argv, build, {"find": find, "list": show_list, "reports": list_reports}, show, PUBLISHER, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
