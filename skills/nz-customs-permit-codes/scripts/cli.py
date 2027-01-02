#!/usr/bin/env python3
"""Look up the permit codes and entry fields that New Zealand Customs publishes for restricted goods."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta

from customs_page import page
from runner import NZ, InputError, Parser, SourceError, execute, fetch, nzfetch, plain, text_of
import empty_page

HOST = "www.customs.govt.nz"
PAGES = {"import": "https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/permits-to-import-alerts",
         "export": "https://www.customs.govt.nz/business/export/clear-your-exports/clear-prohibited-and-restricted-goods-for-export"}
PUBLISHER = "New Zealand Customs Service"
LICENCE = "CC BY 4.0, New Zealand Customs Service. https://www.customs.govt.nz/about-us/about-this-website/copyright"
# Cultural material is left to the page itself and its own process.
OMITTED = {"pounamu greenstone": "Pounamu (greenstone)", "protected new zealand objects": "Protected New Zealand objects"}
GENERAL = {"electronic compliance checks", "compliance checks", "permit numbers", "permit declarations"}
FEWEST = {"import": 20, "export": 12}
FIELD = re.compile(r"[“\"]([^”\"]*?(?:field|Permit number|Prohibited(?: goods)?|Other information|Goods description))[”\"]")
CODE = re.compile(r"\b[A-Z]{3}\b")
OLD = timedelta(days=730)


def key(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain(text)).split())


def codes(lines):
    """Three-letter codes that a line tells the reader to enter, with the entry field if the page names one."""
    found, field, asked = [], None, False
    for line in lines:
        words = line.lstrip("- #")
        if line.startswith("## "):
            field, asked = None, False
            continue
        named = FIELD.search(line)
        bullet = line.lstrip().startswith("- ")
        if not bullet:
            field, asked = None, False
        if named:
            field = named[1]
        enters = re.search(r"\benter\b", line, re.I)
        if enters and line.rstrip().endswith(":"):
            asked = True
        told = re.findall(r"\benter (?:the code )?[“\"]?([A-Z]{3})\b", line, re.I)
        told = [c for c in told if c.isupper()]
        lead = CODE.match(words)
        if bullet and lead and asked and lead[0] not in told:
            told.append(lead[0])
        example = re.search(r"\beg ([A-Z]{3}) \d+", line)
        if example and example[1] not in told:
            told.append(example[1])
        found += [{"code": c, "field": field, "text": words} for c in told]
    return found


def split_page(sections):
    """Topics once each. The import page prints most of them twice: in one long section and on their own."""
    own = {key(s["heading"]) for s in sections if s["accordion"]}
    topics, copies = {}, {}
    for section in sections:
        pieces = [[section["heading"], []]]
        for line in section["lines"]:
            if line.startswith("## ") and key(line[3:]) in own:
                pieces.append([line[3:], []])
            else:
                pieces[-1][1].append(line)
        text = pieces[0][1]
        nested = pieces[1:]
        covers = [heading for heading, _ in nested] if len(nested) > 1 else []
        if text:
            topics[key(section["heading"])] = {"topic": section["heading"], "text": text, "links": section["links"] if not nested else [],
                                              **({"covers": covers} if covers else {})}
        for heading, lines in nested:
            copies.setdefault(key(heading), []).append((lines, section["heading"], text if len(nested) > 1 else []))
    for name, versions in copies.items():
        topic = topics.get(name)
        if not topic:  # its own section held only nested topics
            continue
        for lines, group, intro in versions:
            if intro:
                topic["group"], topic["group_text"] = group, intro
            if [key(x) for x in lines] != [key(x) for x in topic["text"]] and lines:
                topic.setdefault("other_wording", []).append(lines)
    return topics


def read(direction, where):
    where["url"] = PAGES[direction]
    markup = text_of(fetch(PAGES[direction], HOST))
    try:
        empty_page.whole_list(markup)
        body = page(markup, PAGES[direction])
    except ValueError as exc:
        raise SourceError(str(exc)) from exc
    if not body["updated"]:
        raise SourceError(f"the {direction} page no longer shows when it was updated")
    records, omitted = [], []
    topics = split_page(body["sections"])
    for name, topic in topics.items():
        if name in OMITTED:
            omitted.append({"direction": direction, "topic": OMITTED[name], "source_url": PAGES[direction], "text": topic["text"]})
            continue
        general = name in GENERAL or topic["topic"] == body["title"]
        records.append({"direction": direction, "topic": topic["topic"], "kind": "general" if general else "goods",
                        "codes": [] if general else codes(topic["text"]), **{k: v for k, v in topic.items() if k != "topic"},
                        "page_updated": body["updated"], "source_url": PAGES[direction]})
    if sum(r["kind"] == "goods" for r in records) < FEWEST[direction]:
        raise SourceError(f"the {direction} page lists far fewer goods than expected")
    headings = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", h)).split()) for h in re.findall(r"<summary\b.*?</summary>", markup, re.S)]
    seen = {key(s["heading"]) for s in body["sections"]}
    empty = [f"{direction}: {h} (no text under it)" for h in headings if key(h) not in seen]
    return records, omitted, empty, body["updated"]


def gather(args, where):
    wanted = [args.direction] if args.direction else list(PAGES)
    records, omitted, skipped, dates, failure = [], [], [], {}, None
    for direction in wanted:
        try:
            rows, left, empty, dates[direction] = read(direction, where)
        except (nzfetch.FetchError, nzfetch.WrongPage, SourceError) as exc:
            failure = exc
            skipped.append(f"the whole {direction} page: {exc}")
            continue
        records += rows
        omitted += left
        skipped += empty
    if not dates:
        raise failure
    where["url"] = PAGES[next(iter(dates))]
    old = [d for d, when in dates.items() if datetime.now(NZ) - datetime.fromisoformat(when) > OLD]
    warning = "; ".join(f"the {d} page was last updated on {dates[d][:10]}, more than two years ago" for d in old) or None
    facts = {"licence": LICENCE, "latest_data": max(dates.values()), "pages": [
        {"direction": d, "updated": when, "url": PAGES[d]} for d, when in dates.items()], "omitted": omitted, "warning": warning,
        "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
    return records, facts


def hits(words, text):
    return all(re.search(rf"(?<![a-z0-9]){re.escape(w)}", text) for w in words)


def singular(word):
    return word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word


def search(args, where):
    words = [singular(w) for w in key(args.words).split()]
    if not words or max(map(len, words)) < 3:
        raise InputError("give at least one word of 3 letters or more, such as timber")
    records, facts = gather(args, where)
    first = [r for r in records if r["kind"] == "goods" and hits(words, key(r["topic"]))]
    rest = [r for r in records if r["kind"] == "goods" and r not in first
            and hits(words, key(" ".join([r["topic"], *r["text"], *sum(r.get("other_wording", []), [])])))]
    left = [o for o in facts["omitted"] if hits(words, key(" ".join([o["topic"], *o["text"]])))]
    note = (f"Topics that match by name: {len(first)}. Topics that match in their text: {len(rest)}." if first or rest else
            "No topic on the pages that were read contains these words. That does not mean that the goods need no permit.")
    return finish(first + rest, facts, where, left, note)


def by_code(args, where):
    code = args.permit_code.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise InputError("a published code is three letters, such as MUD")
    records, facts = gather(args, where)
    left = [o for o in facts["omitted"] if any(c["code"] == code for c in codes(o["text"]))]
    found = [{**r, "codes": [c for c in r["codes"] if c["code"] == code]} for r in records if any(c["code"] == code for c in r["codes"])]
    note = ("Read the whole text of each topic: it holds the conditions." if found else
            f"No topic that was read gives {code} as a code to enter.")
    return finish(found, facts, where, left, note)


def topics(args, where):
    records, facts = gather(args, where)
    return finish(records, facts, where, facts["omitted"], "General topics explain how to enter permit numbers.")


def finish(records, facts, where, left, note):
    """The dates and address of the answer are those of the pages its records come from."""
    if records:
        facts["latest_data"] = max(r["page_updated"] for r in records)
        where["url"] = records[0]["source_url"]
    elif left:
        where["url"] = left[0]["source_url"]
    if left and note != "General topics explain how to enter permit numbers.":
        note = (note + " " if records else "") + "Customs has a matching topic that this skill leaves out. Read it on the page itself: " + left[0]["source_url"]
    return records, {**facts, "note": note, "omitted": [{k: v for k, v in o.items() if k != "text"} for o in left]}


def build():
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("search", help="topics about a type of goods, with codes, fields and conditions")
    one.add_argument("words", help="goods, such as kiwifruit")
    two = commands.add_parser("code", help="what a published three-letter code is for")
    two.add_argument("permit_code", help="three letters, such as MUD")
    commands.add_parser("topics", help="every topic, with its codes")
    for command in commands.choices.values():
        command.add_argument("--direction", choices=list(PAGES), help="only import or only export (default both)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def show(args, records, meta):
    for r in records:
        named = ", ".join(dict.fromkeys(f"{c['code']} ({c['field'] or 'field not named'})" for c in r["codes"]))
        print(f"{r['direction'].upper()} | {r['topic']}" + (f" | {named}" if named else ""))
        if args.command == "topics":
            continue
        for line in r.get("group_text", []) + r["text"]:
            print(f"  {line}")
        if r.get("covers"):
            print("  Separate topics:", "; ".join(r["covers"]))
        for other in r.get("other_wording", []):
            print("  The page also gives this topic with other wording:", *other, sep="\n    ")
        for link in r["links"]:
            print(f"  {link['text']}: {link['url']}")
        print()
    print(meta["note"])
    for left in meta["omitted"]:
        print(f"Left out: {left['topic']} ({left['direction']}), see {left['source_url']}")
    for one in meta["pages"]:
        print(f"{one['direction'].capitalize()} page updated {one['updated']}: {one['url']}")
    if meta["warning"]:
        print(f"Warning: {meta['warning']}.")


def main(argv=None):
    return execute(argv, build, {"search": search, "code": by_code, "topics": topics}, show, PUBLISHER, PAGES["import"])


if __name__ == "__main__":
    raise SystemExit(main())
