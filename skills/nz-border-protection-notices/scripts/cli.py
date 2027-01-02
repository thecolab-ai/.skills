#!/usr/bin/env python3
"""New Zealand Customs border protection notices for trade marks, copyright and geographical indications."""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlsplit

import customs
from pdf_text import PdfError, read_pdf

LIST = customs.SITE + "/business/import/import-prohibited-and-restricted-imports/intellectual-property-rights-and-border-protection-notices"
TITLE = "Intellectual property rights and border protection notices"
KINDS = {"™": "trade mark", "©": "copyright"}
DATE = r"(\d{1,2} [A-Z][a-z]+\.? ?\d{4}|\d{1,2}/\d{1,2}/\d{4})"
LABEL = re.compile(r"(?i)(trade ?mark holders?|copyright holders?|registrant\(?s?\)?|trade ?mark (?:no|number)s?|geographical indication registration no|"
                   r"geographical indication name|geographical indication relates to|date accepted|date expires|trade ?mark type|trade ?mark|classes|"
                   r"title of works?|works?(?: \d+)?)(?: ?[:.] ?| ?[:.]?$)(.*)")
CLASS = re.compile(r"Class(?:es)? \d+\b")
CONTACTS = re.compile(r"(?i)contacts? ?:?")
# If the contacts heading ever goes missing, these still end the notice before anyone's details.
PERSONAL = re.compile(r"(?i)(the (company|person|contact)s? for (all|any) (e|i)nquiries|attention ?:|attn|e-?mail ?:|"
                      r"((tele)?phone|fax|facsimile|mobile)( no| number)?\.? ?:|(business|postal|residential)[a-z /]* address ?:?$)|.*\S@\S")
# A new mark after contact details means the notice goes on.
ONWARD = re.compile(r"(?i)(trade ?mark (no|number)s?|date (accepted|expires)|geographical indication registration no) ?[:.]")
STAMP = re.compile(r"(?i)((unclassified|in[- ]confidence)\s*)*")
NO_MATCH = "No notice here matches. That does not mean the goods are genuine, unprotected or allowed in."


def kind_of(title: str, summary: str | None) -> str:
    """From the mark Customs puts in the title, or else the words of its summary."""
    for sign, kind in KINDS.items():
        if sign in title:
            return kind
    found = [kind for kind in (*KINDS.values(), "geographical indication") if kind in (summary or "").casefold()]
    return found[0] if len(found) == 1 else "not stated"


def search(args):
    notes: list[str] = []
    items, facts = customs.listing(LIST, TITLE, notes)
    if not items:
        raise customs.Changed("the list of notices came back empty")
    rows = [{"kind": kind_of(row["title"], row["summary"]), **row} for row in customs.between(items, args.since, args.until)]
    if args.kind:
        unknown = [row["title"] for row in rows if row["kind"] == "not stated"]
        if unknown:
            notes.append(f"{len(unknown)} notice(s) do not say their kind and were left out: {'; '.join(unknown[:5])}.")
        rows = [row for row in rows if row["kind"] == args.kind.replace("-", " ")]
    if args.words:
        rows = [row for row in rows if customs.has_words(" ".join(args.words), f"{row['title']} {row['summary'] or ''}")]
        notes.append("The holder's name and Customs' short summary were searched, not the notices themselves. A summary may not name every mark.")
    if not rows:
        notes.append(NO_MATCH)
    notes.append("published is when Customs last put the document on its site. Use read for the expiry dates.")
    return customs.capped(rows, args.limit, facts), facts


def as_date(text: str) -> str | None:
    text = re.sub(r"(?<=[a-z])\.?\s*(\d{4})$", r" \1", text)
    for form in ("%d %B %Y", "%d %b %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text.replace("Sept ", "Sep "), form).date().isoformat()
        except ValueError:
            continue
    return None


def rows_of(data: bytes) -> tuple[list[str], list[str], int]:
    """The notice's lines without its contacts, the pages that could not be read, and how many expiry dates are printed."""
    lines, gaps, contacts, expiries = [], [], False, 0
    for page in read_pdf(data):
        texts = [text for text in (customs.squash(row["text"]) for row in page["rows"] if not row["hidden"]) if not STAMP.fullmatch(text)]
        while texts and texts[-1] == str(page["page"]):
            texts.pop()
        expiries += sum(bool(re.match(r"(?i)date expires", text)) for text in texts)
        if not contacts and (page["unreadable"] and not texts or any(row["hidden"] for row in page["rows"])):
            gaps.append(str(page["page"]))
        for text in texts:
            if CONTACTS.fullmatch(text) or PERSONAL.match(text):
                contacts = True
            elif contacts and ONWARD.match(text):
                contacts = False
            if not contacts:
                lines.append(text)
    return lines, gaps, expiries


def parse(lines: list[str]) -> tuple[dict, list[dict]]:
    """The holder, and one entry for each dated right in the notice."""
    head = {"act": None, "holder": None, "accepted_printed": None}
    entries: list[dict] = []
    field = None

    def new() -> dict:
        entries.append({"number": None, "type": None, "name": None, "works": [], "accepted_printed": None, "expires_printed": None, "classes": [], "text": None})
        return entries[-1]

    for line in lines:
        found = LABEL.fullmatch(line)
        label, value = (found[1].casefold().replace("trademark", "trade mark"), found[2].strip()) if found else ("", "")
        entry = entries[-1] if entries else None
        if re.match(r"(?i)under section", line):
            head["act"], field = line, "act"
        elif re.search("holder|registrant", label):
            head["holder"], field = value, "holder"
        elif re.search(r" no$| nos$|number", label):
            if entry and entry["number"] is None and not entry["expires_printed"]:
                head["accepted_printed"] = entries.pop()["accepted_printed"]
            new().update(number=value)
            field = "number"
        elif label == "date accepted":
            if not entry or entry["accepted_printed"]:
                entry = new()
            entry["accepted_printed"], field = value, "accepted_printed"
        elif label.startswith(("work", "title of work")):
            # Some copyright notices give each work its own expiry date and no accepted date.
            if not entry or (entry["expires_printed"] and not entry["accepted_printed"]):
                entry = new()
            entry["works"].append(value)
            field = "works"
        elif not entry:
            if field in ("act", "holder"):
                head[field] = f"{head[field]} {line}".strip()
        elif label == "date expires":
            entry["expires_printed"], field = value, "expires_printed"
        elif label in ("trade mark type", "geographical indication relates to"):
            entry["type"], field = value, "name" if label.startswith("trade") else "type"
        elif label in ("trade mark", "geographical indication name"):
            entry["name"], field = value or None, "name"
        elif label == "classes":
            field = "classes"
            if value:
                entry["classes"].append(value)
        elif field == "classes" or (CLASS.match(line) and field == "name"):
            field = "classes"
            if CLASS.match(line) or not entry["classes"]:
                entry["classes"].append(line)
            else:
                entry["classes"][-1] += " " + line
        elif field == "works":
            entry["works"][-1] = f"{entry['works'][-1]} {line}".strip()
        elif field:
            if field.endswith("_printed") and re.search(r"\d{4}\)?$", entry[field]) and entry[field].count("(") == entry[field].count(")"):
                field = "text"
            entry[field] = f"{entry[field] or ''} {line}".strip()
    return head, entries


def finish(entry: dict, today: str) -> dict:
    accepted = re.findall(DATE, entry["accepted_printed"] or "")
    expires = re.fullmatch(DATE, entry["expires_printed"] or "")
    dates = [as_date(text) for text in accepted]
    entry = {**entry, "accepted": dates[0] if dates else None, "last_reaccepted": dates[-1] if len(dates) > 1 else None,
             "expires": as_date(expires[1]) if expires else None}
    entry["expiry_date_passed"] = entry["expires"] < today if entry["expires"] else None
    return entry


def read(args):
    parts = urlsplit(args.address if "://" in args.address else customs.SITE + "/" + args.address.lstrip("/"))
    if parts.scheme != "https" or parts.netloc.lower() not in customs.HOSTS or not re.fullmatch(r"/media/[a-z0-9]+/[A-Za-z0-9._-]+\.pdf", parts.path):
        raise customs.InputError("give the address of one notice's PDF, as search prints it")
    url, now, notes = customs.SITE + parts.path, customs.nz_now(), []
    items, facts = customs.listing(LIST, TITLE, notes)
    listed = next((item for item in items if item["url"] == url), None)
    if not listed:
        raise customs.InputError("that document is not in Customs' current list of border protection notices. Use search again")
    data = customs.fetch(url)
    try:
        lines, gaps, expiries = rows_of(data)
        head, entries = parse(lines)
        if not entries or not head["holder"]:
            raise customs.Changed("the notice has no holder and dates that can be read as text")
    except (PdfError, customs.Changed) as exc:
        error = customs.Changed(f"{exc}. Open the document itself")
        error.url = url
        raise error from exc
    entries = [finish(entry, now.date().isoformat()) for entry in entries]
    unsure = [e["number"] or "; ".join(e["works"]) or "unnamed" for e in entries if not e["expires"] or not e["accepted"]]
    if unsure:
        notes.append(f"{len(unsure)} entry(ies) print no accepted or expiry date that can be read, so it is null: {'; '.join(unsure[:5])}.")
    ahead = [e["number"] or "; ".join(e["works"])[:60] for e in entries if any(e[k] and e[k] > now.date().isoformat() for k in ("accepted", "last_reaccepted"))]
    if ahead:
        notes.append(f"{len(ahead)} entry(ies) print an acceptance date still to come, which looks like a misprint: {', '.join(ahead[:10])}.")
    past = [e["number"] or "; ".join(e["works"])[:60] for e in entries if e["expiry_date_passed"]]
    if past:
        notes.append(f"{len(past)} entry(ies) print an expiry date before today, though Customs still lists the notice: {', '.join(past[:10])}. "
                     "Ask Customs whether it still applies.")
    lost = expiries - sum(bool(e["expires_printed"]) for e in entries)
    if lost > 0:
        notes.append(f"The document prints {expiries} expiry dates and {lost} of them could not be placed, so a right may be missing here.")
    if any(not e["name"] and not e["works"] for e in entries):
        notes.append("Marks shown only as a picture have no name here. See the document.")
    if gaps:
        notes.append(f"Page(s) {', '.join(gaps)} are pictures, usually of the protected work, or hold text that cannot be read. Any words there are missing here.")
    notes.append("The notice's contact details are left out. They are in the document.")
    row = {"title": listed["title"], "kind": kind_of(listed["title"], listed["summary"]), "summary": listed["summary"],
           "published": listed["published"], "url": url, "act": head["act"], "holder": head["holder"], "entries": entries}
    if head["accepted_printed"]:
        row["notice_accepted_printed"] = head["accepted_printed"]
    return [row], {"source_url": url, "listed_on": LIST, "total": 1, "entries": len(entries), "latest_data": listed["published"],
                   "partial": bool(unsure or gaps or lost > 0), "skipped": 0, "notes": notes}


def show(row: dict) -> str:
    if "entries" not in row:
        return f"{row['published'] or 'no date'}  {row['title']} ({row['kind']})\n  {row['summary'] or '(no summary)'}\n  {row['url']}"
    out = [f"{row['title']} ({row['kind']})", f"Holder: {row['holder']}", f"On the Customs site since {row['published']}"]
    for entry in row["entries"]:
        name = entry["name"] or "; ".join(entry["works"]) or "(picture, see the document)"
        out.append(f"\n{'No. ' + entry['number'] + '  ' if entry['number'] else ''}{name}" + (f"  [{entry['type']}]" if entry["type"] else ""))
        out.append(f"  Accepted {entry['accepted_printed'] or 'not stated'}\n  Expires {entry['expires_printed'] or 'not stated'}"
                   + ("  (this date has passed)" if entry["expiry_date_passed"] else ""))
        out += ["  " + text for text in [*entry["classes"], entry["text"]] if text]
    return "\n".join(out)


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("search", help="find notices by holder, brand or product")
    find.add_argument("words", nargs="*", type=customs.words, help="words in the holder's name or the summary")
    find.add_argument("--kind", choices=("trade-mark", "copyright", "geographical-indication"))
    find.add_argument("--since", type=customs.day, help="put on the site on or after YYYY-MM-DD")
    find.add_argument("--until", type=customs.day, help="put on the site on or before YYYY-MM-DD")
    find.add_argument("--limit", type=customs.positive, default=25)
    find.set_defaults(handler=search)
    one = sub.add_parser("read", help="the rights, expiry dates and goods classes in one notice")
    one.add_argument("address", help="the PDF's address, as printed by search")
    one.set_defaults(handler=read)
    for command in (find, one):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, LIST, show)


if __name__ == "__main__":
    raise SystemExit(main())
