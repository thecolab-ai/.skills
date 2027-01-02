#!/usr/bin/env python3
"""List Otago Regional Council's notified resource consent applications and read one case."""
import re
import sys
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from answer import Invalid, Parser, fold, main as run, need, nzfetch, page, positive, skips
from dom import blocks, inside, read, text

HOST = "www.orc.govt.nz"
INDEX = "https://www.orc.govt.nz/consents-and-compliance/current-notified-applications"
SOURCE = {
    "source_url": INDEX,
    "publisher": "Otago Regional Council",
    "licence": "© Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement: "
               "https://www.orc.govt.nz/privacy-and-tscs",
}
STAGES = {
    "open": "notified applications open for submission",
    "submissions-closed": "notified applications - submissions closed",
    "awaiting-hearing": "awaiting hearing",
    "being-heard": "currently being heard",
    "decisions": "decisions pending or released",
    "archived": "archived applications",
}
NUMBER = re.compile(r"\bRM\s?(\d{2})\.?(\d{3})\b", re.I)
SOUTHLAND = ("Otago Regional Council only. Environment Southland has its own page, which this skill does not read. "
             "City and district councils run their own notified consents.")


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=30, same_page=True)


def body_of(markup, title=None):
    found = read(markup, title=title)
    body = [node for node in found.find("div") if "umb-block-grid" in node.classes()]
    need(len(body) == 1, "the page has no single body")
    stamps = {text(node) for node in found.find("strong") if node.parent is not None and fold(text(node.parent)).startswith("page last updated")}
    updated = datetime.strptime(stamps.pop(), "%d %B %Y").date().isoformat() if len(stamps) == 1 else None
    return found, body[0], updated


def council_link(href):
    """The full address of a page on the council's site, or None when the published link is broken or leads elsewhere."""
    address = urljoin(INDEX, href or "")
    return address if urlsplit(address).netloc == HOST and "{" not in address and "%7b" not in address.casefold() and href not in (None, "", "#") else None


def numbers(title):
    return [f"RM{year}.{rest}" for year, rest in NUMBER.findall(title)]


def listing():
    """Every section of the list page: (stage, heading, cases). A section must hold cases or say it has none."""
    _, body, updated = body_of(fetch(INDEX), "notified applications")
    sections, skipped = [], []
    for item in inside(body, tag="div", cls="accordion-item"):
        heading = next((text(node) for node in item.walk() if node.tag == "button"), "")
        stage = next((key for key, name in STAGES.items() if fold(heading).replace("–", "-") == name), None)
        links = {text(node): council_link(node.get("href")) for node in inside(item, tag="a") if text(node)}
        content = [node for node in inside(item, tag="div") if "accordion-body" in node.classes()]
        need(len(content) == 1 and heading, "a section of the list has no heading or body")
        lines, cases, none = blocks(content[0]), [], None
        for said in lines:
            if not numbers(said) and re.match(r"(?:there are (?:currently |now )?)?(?:no|none|nil)\b", fold(said)):
                none = said
                continue
            url = links.get(said) or next((address for name, address in links.items() if name in said), None)
            if not numbers(said) and url is None:
                skipped.append({"record": f"{heading}: {said[:120]}", "reason": "this text has no application number and no link, so it is not read as a case"})
                continue
            cases.append({"stage": stage, "heading": heading, "title": said, "application_numbers": numbers(said), "page_url": url})
        if not lines:
            skipped.append({"record": heading, "reason": "the section is empty and does not say that there are none"})
        sections.append({"stage": stage, "heading": heading, "cases": cases, "none_currently": none if not cases else None})
    need(any(one["stage"] == "open" for one in sections), "the list has no section for applications open for submission")
    return sections, skipped, updated


def matches(case, words):
    return fold(words) in fold(case["title"]) or bool(set(numbers(words)) & set(case["application_numbers"]))


def documents(body):
    """Files linked from a case page by section. Those naming submitters are counted, not listed."""
    rows, held, section, seen = [], 0, None, set()
    for node in body.walk():
        if node.tag == "h2" and text(node):
            section = None if fold(text(node)).startswith("jump to") else text(node)
        elif node.tag == "a" and "/media/" in (node.get("href") or ""):
            url = council_link(node.get("href"))
            if url is None or url in seen:
                continue
            seen.add(url)
            titles, dates = (inside(node, tag=None, cls=f"publication-item--{part}") for part in ("heading", "date"))
            title = text(titles[0]) if titles else text(node)
            if re.search(r"submi(?:ssion|tter)", f"{section} {title}", re.I) and not re.search(r"submission form", title, re.I):
                held += 1
                continue
            rows.append({"section": section, "title": title or None, "published": text(dates[0]) if dates else None, "url": url})
    return rows, held


def after(lines, label):
    """The text after a label such as "Purpose:", or the lines below it when the label stands alone."""
    for spot, said in enumerate(lines):
        if fold(said).startswith(label + ":"):
            below = []
            for one in lines[spot + 1:]:
                if re.match(r"(?:purpose|location|legal description|reasons? for|enquiries|submissions?|application|any )", fold(one)):
                    break
                below.append(one)
            return said.split(":", 1)[1].strip() or "; ".join(below) or None
    return None


def work(args):
    sections, skipped, updated = listing()
    every = [case for one in sections for case in one["cases"]]
    notes = [SOUTHLAND]
    odd = [one["heading"] for one in sections if one["stage"] is None]
    if odd:
        notes.append(f"The list has headings this skill does not know: {'; '.join(odd)}. Their cases have stage null.")
    if args.command == "cases":
        rows = [case for case in every if args.stage in (None, case["stage"]) and (args.stage or case["stage"] != "archived")]
        if args.search:
            rows = [case for case in rows if matches(case, args.search)]
        if not args.stage:
            count = sum(case["stage"] == "archived" for case in every)
            notes.append(f"{count} archived applications are left out. Use --stage archived to list them.")
            if args.search:
                old = [case for case in every if case["stage"] == "archived" and matches(case, args.search)]
                notes.append(f"{len(old)} of them match this search{': ' + '; '.join(case['title'] for case in old[:5]) if old else ''}.")
        asked = [one for one in sections if args.stage in (None, one["stage"])]
        need(not args.stage or any(one["cases"] or one["none_currently"] for one in asked),
             f"the section {STAGES.get(args.stage)!r} holds no readable case and does not say that there are none")
        for said in dict.fromkeys(one["none_currently"] for one in asked if one["none_currently"]):
            notes.append(f"The council says \"{said}\" under: {'; '.join(one['heading'] for one in asked if one['none_currently'] == said)}.")
        if any(case["stage"] == "decisions" for case in rows):
            notes.append("The heading \"Decisions pending or released\" does not say which. Read the case page.")
        shown, counts = page(rows, args.limit)
        return shown, {"latest_data": updated, **counts, **skips(skipped), "notes": notes}
    asked = numbers(args.number) or numbers("RM" + args.number)
    if len(asked) != 1:
        raise Invalid(f"{args.number!r} is not an application number such as RM23.185")
    hits = [case for case in every if asked[0] in case["application_numbers"]]
    if not hits:
        raise Invalid(f"{asked[0]} is not on the council's list of notified applications, which holds {len(every)} cases. Search them with the cases command.")
    if hits[0]["page_url"] is None:
        skipped.append({"record": hits[0]["title"], "reason": "the council's list has no working link to this case"})
        blank = dict.fromkeys(("page_title", "page_updated", "purpose", "location"))
        return [{**hits[0], **blank, "submission_deadline_text": [], "documents": [], "related_pages": []}], {
            "latest_data": updated, "matched": 1, "returned": 1, "truncated": False, **skips(skipped), "notes": notes}
    found, body, changed = body_of(fetch(hits[0]["page_url"]))
    lines = blocks(body)
    files, held = documents(body)
    if args.section:
        files = [row for row in files if fold(args.section) in fold(f"{row['section']} {row['title']}")]
    shown, counts = page(files, args.limit)
    if counts["truncated"]:
        notes.append(f"Showing {counts['returned']} of {counts['matched']} documents. Raise --limit or use --section.")
    if held:
        notes.append(f"{held} files that hold or name submissions and submitters are not listed here. They are on the case page.")
    notice = [said for said in lines if re.search(r"no later than|on or before", said, re.I) and "submission" in fold(said)]
    row = {**hits[0], "page_title": text(found.find("h1")[-1]), "page_updated": changed, "purpose": after(lines, "purpose"), "location": after(lines, "location"),
           "submission_deadline_text": notice, "documents": shown,
           "related_pages": [{"title": text(node), "url": council_link(up.get("href"))} for node in inside(body, tag="h3", cls="card--heading")
                             for up in node.up() if up.tag == "a" and council_link(up.get("href"))]}
    if not row["purpose"] and not notice:
        notes.append("This page has no public notice wording. Read it for background and follow related_pages.")
    return [row], {"source_url": hits[0]["page_url"], "latest_data": changed, "list_updated": updated, "matched": 1, "returned": 1, "truncated": False,
                   "documents_truncated": counts["truncated"], "documents_matched": counts["matched"], "documents_returned": counts["returned"], **skips(skipped), "notes": notes}


def line(row):
    if "documents" not in row:
        return f"[{row['heading']}] {row['title']}  {row['page_url'] or 'no working link'}"
    shown = [f"{row['page_title'] or row['title']}  [{row['heading']}]"]
    shown += [f"  {name}: {row[key]}" for name, key in (("Purpose", "purpose"), ("Location", "location")) if row[key]]
    shown += [f"  {said}" for said in row["submission_deadline_text"]]
    shown += [f"  {one['section'] or 'Top of page'}: {one['title']}{' (' + one['published'] + ')' if one['published'] else ''}  {one['url']}" for one in row["documents"]]
    shown += [f"  See also: {one['title']}  {one['url']}" for one in row["related_pages"]]
    return "\n".join(shown)


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    cases = sub.add_parser("cases", help="notified applications by stage")
    cases.add_argument("--stage", choices=list(STAGES), help="one stage only (default all but archived)")
    cases.add_argument("--search", help="part of an applicant name, or an application number")
    cases.add_argument("--limit", type=positive, default=100, help="most cases to show (default 100)")
    one = sub.add_parser("case", help="purpose, location, submission deadline and documents for one application")
    one.add_argument("number", help="application number, such as RM23.185")
    one.add_argument("--section", help="only documents whose section or title has this text, such as decision")
    one.add_argument("--limit", type=positive, default=40, help="most documents to show (default 40)")
    for command in (cases, one):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
