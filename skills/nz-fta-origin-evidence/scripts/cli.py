#!/usr/bin/env python3
"""Proof-of-origin guidance and product-specific origin rules published by New Zealand Customs."""
from __future__ import annotations

import re
from datetime import date, timedelta

import customs_page
import pdf_text
import rules_table
from runner import InputError, Parser, SourceError, execute, fetch, plain, text_of

HOST = "www.customs.govt.nz"
DIRECTORY = ("https://www.customs.govt.nz/information-releases-and-legislation/legislation/"
             "international-agreements/free-trade-agreements")
PUBLISHER = "New Zealand Customs Service"
LICENCE = "CC BY 4.0, Crown copyright, except third-party material. https://www.customs.govt.nz/about-us/about-this-website/copyright"
GENERIC = set(plain("new zealand nz free trade area agreement fta cepa closer economic relations partnership comprehensive "
                    "and the of on co operation regional system generalised countries").split())
NICKNAMES = {"eu": "european union", "uk": "united kingdom", "uae": "united arab emirates", "cer": "anzcerta", "asean": "aanzfta",
             "south korea": "korea", "gsp": "ldc", "p4": "trans-pacific-strategic-economic-partnership", "taiwan": "further",
             "chinese taipei": "further", "anztec": "further", "pacer": "pacer plus", "tpp": "cptpp", "hong kong": "hong kong china"}
ORIGIN = re.compile(r"(?i)\borigin|preferen|declar|certif|cumulation|product.specific")
CONTACTS = re.compile(r"(?i)certif\w+ bodies")
# Link text on the agreement's own page, and the chapters each annex covers (None for every chapter).
ANNEXES = {
    "european union": [(re.compile(r"Annex 3-B \(Product-specific rules"), None)],
    "cptpp": [(re.compile(r"Annex 3-D: Rules of Origin \(\d{4}\)"), None),
              (re.compile(r"Annex 4-A: Textiles and Apparel Rules of Origin \(\d{4}\)"), {42, *range(50, 64), 66, 70, 94, 96})],
}


def agreements(where):
    where["url"] = DIRECTORY
    page = customs_page.page(text_of(fetch(DIRECTORY, HOST)), DIRECTORY)
    rows = [{"title": t["title"], "name": t["url"].rstrip("/").rsplit("/", 1)[1], "summary": t["text"] or None, "url": t["url"]}
            for t in page["tiles"] if t["url"].startswith(DIRECTORY + "/")]
    if len(rows) < 5:
        raise SourceError("the agreement directory no longer lists the agreements")
    return page, rows


def choose(name, rows):
    asked = plain(name)
    asked = plain(NICKNAMES.get(asked, asked))
    exact = [r for r in rows if asked in (plain(r["name"]), plain(r["title"]))]
    if exact:
        return exact[0]
    words = set(asked.split()) - GENERIC or set(asked.split())
    keys = [(set(re.findall(r"\w+", plain(r["title"] + " " + r["name"]))) - GENERIC, r) for r in rows]
    found = [r for key, r in keys if words <= key]
    if len(found) > 1:
        titles = [(set(re.findall(r"\w+", plain(re.sub(r"\(.*?\)", "", r["title"])))) - GENERIC, r) for r in found]
        found = [r for key, r in titles if key == words] or found
    if len(found) == 1:
        return found[0]
    options = ", ".join(r["name"] for r in found or rows)
    raise InputError(f"{'more than one agreement matches' if found else 'no agreement on the Customs page matches'} {name!r}. Use one of: {options}")


def agreement_page(name, where):
    _, rows = agreements(where)
    row = choose(name, rows)
    where["url"] = row["url"]
    return row, customs_page.page(text_of(fetch(row["url"], HOST)), row["url"])


def age_note(updated):
    if updated and date.fromisoformat(updated[:10]) < date.today() - timedelta(days=730):
        return f"Customs last updated this page on {updated[:10]}. Its wording about status or future dates may be out of date."
    return None


def list_agreements(args, where):
    page, rows = agreements(where)
    return rows, {"total": len(rows), "latest_data": page["updated"], "licence": LICENCE,
                  "note": "Agreements on the Customs page. Being listed, or a summary's wording, does not prove current status."}


def evidence(args, where):
    row, page = agreement_page(args.agreement, where)
    if not page["sections"] or re.search(r"(?i)unavailable|access denied|error|not found|captcha", page["title"]):
        raise SourceError("the agreement page has no readable guidance")
    about = plain(args.about) if args.about else ""
    records, left_out, bodies = [], [], []
    for section in page["sections"]:
        if CONTACTS.search(section["heading"]) or CONTACTS.search(section["under"] or ""):
            named = [line[3:] for line in section["lines"] if line.startswith("## ")] or [section["heading"]]
            bodies += named
            continue
        text = "\n".join(section["lines"])
        if about and about not in plain(section["heading"] + " " + text) or not (
                about or args.all or ORIGIN.search(section["heading"] + " " + text)):
            left_out.append(section["heading"])
            continue
        records.append({"agreement": page["title"], "heading": section["heading"], "under": section["under"],
                        "text": text, "links": section["links"]})
    if not about and bodies:
        records.append({"agreement": page["title"], "heading": "Certifying bodies named on the page", "under": None,
                        "text": "\n".join(bodies), "links": [{"text": "Contact details", "url": row["url"]}]})
    if not records and not about:
        raise SourceError("no origin guidance was found on the agreement's page")
    return records, {"latest_data": page["updated"], "licence": LICENCE, "matched": len(records), "headings_left_out": left_out,
                     "note": " ".join(filter(None, ["Customs' own wording. It does not decide whether goods qualify.",
                                                     age_note(page["updated"])]))}


def code_range(text):
    match = re.fullmatch(r"(\d{4}(?:\d\d){0,3})[A-Za-z]?", re.sub(r"[\s.]", "", text))
    if not match:
        raise InputError("give an HS code of 4, 6 or more digits, such as 0810, 0810.50 or 2204.21.90")
    code = match[1][:6]
    return code, int(code.ljust(6, "0")), int(code.ljust(6, "9"))


def rules(args, where):
    code, low, high = code_range(args.hs_code)
    _, rows = agreements(where)
    row = choose(args.agreement, rows)
    key = next((k for k in ANNEXES if k in plain(row["title"])), None)
    if not key:
        raise InputError(f"rule lookup covers the EU and CPTPP annexes only. Run: evidence {row['name']} (its links include the published annex)")
    row, page = agreement_page(row["name"], where)
    links = [link for s in page["sections"] for link in s["links"] if link["url"].startswith(f"https://{HOST}/media/")]
    records, documents, skipped = [], [], []
    for pattern, chapters in ANNEXES[key]:
        if chapters and int(code[:2]) not in chapters:
            continue
        link = next((link for link in links if pattern.search(link["text"])), None)
        if not link:
            raise SourceError(f"the agreement's page no longer links the annex matching {pattern.pattern!r}")
        where["url"] = link["url"]
        body = fetch(link["url"], HOST, accept="application/pdf,*/*", max_bytes=12_000_000, timeout=40)
        try:
            table = rules_table.read(body)
        except pdf_text.PdfError as exc:
            raise SourceError(f"the annex PDF cannot be read: {exc}") from None
        documents.append({"title": link["text"], "url": link["url"], "certified": table["edition"], "rules_read": len(table["rules"])})
        for rule in table["rules"]:
            if rule["low"] <= high and rule["high"] >= low:
                if rule in table["broken"]:
                    skipped.append(f"{rule['hs']} on PDF page {rule['page']}")
                    continue
                records.append({"agreement": page["title"], "hs": rule["hs"], "rules": rule["parts"], "chapter": rule["chapter"],
                                "section": rule["section"], "notes": rule["notes"], "footnotes": rule["footnotes"],
                                "document": link["text"], "pdf_page": rule["page"], "url": f"{link['url']}#page={rule['page']}"})
    if skipped and not records:
        raise SourceError(f"the matching rules could not be read: {'; '.join(skipped)}")
    note = f"Published rule text (HS 2022), certified {documents[0]['certified']}. Read it with the section, chapter and footnotes given. It does not decide whether goods qualify."
    if key == "european union":
        note += " Annex 3-A on the agreement's page defines CC, CTH, CTSH, MaxNOM and EXW."
    else:
        note += " 'No change in tariff classification required' is part of an alternative rule, not a statement that nothing is required."
    if not records:
        note += f" No row in the annex covers {code}, which is not evidence that no rule applies."
    return records, {"source_url": documents[0]["url"], "latest_data": documents[0]["certified"], "licence": LICENCE,
                     "hs_code_used": code, "documents": documents, "agreement_page": row["url"], "matched": len(records),
                     "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped, "note": note}


def build():
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("agreements", help="agreements listed on the Customs page")
    one = commands.add_parser("evidence", help="published proof-of-origin and preference guidance for one agreement")
    one.add_argument("agreement", help="for example india, eu, uk, china, cptpp, rcep, aanzfta")
    one.add_argument("--about", help="only sections that contain these words, such as 'self-declaration'")
    one.add_argument("--all", action="store_true", help="every section on the page, not only those about origin")
    two = commands.add_parser("rules", help="product-specific origin rule for an HS code (EU and CPTPP)")
    two.add_argument("agreement", help="eu or cptpp")
    two.add_argument("hs_code", help="4 or 6 digits, such as 0810 or 0810.50. Longer codes are cut to 6")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def show(args, records, meta):
    if args.command == "agreements":
        for r in records:
            print(f"{r['title']}\n  {r['name']}\n  {r['summary'] or 'no summary published'}")
    elif args.command == "evidence":
        for r in records:
            print(f"## {r['under'] + ' > ' if r['under'] else ''}{r['heading']}\n{r['text']}")
            for link in r["links"]:
                print(f"  [{link['text']}] {link['url']}")
            print()
        if not records:
            print("No section on this page contains those words.")
        if meta["headings_left_out"]:
            print("Other headings on the page: " + "; ".join(meta["headings_left_out"]))
    else:
        for r in records:
            print(f"HS {r['hs']} | {r['chapter']} | {r['document']} | PDF page {r['pdf_page']}")
            for part in r["rules"]:
                print("  " + ((part["goods"] + "\n") if part["goods"] else "").replace("\n", "\n  ") + part["rule"].replace("\n", "\n  "))
            for note in r["notes"] + r["footnotes"]:
                print("  NOTE " + " ".join(note.split()))
            print()
    print(meta["note"])


def main(argv=None):
    return execute(argv, build, {"agreements": list_agreements, "evidence": evidence, "rules": rules}, show, PUBLISHER, DIRECTORY)


if __name__ == "__main__":
    raise SystemExit(main())
