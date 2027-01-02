#!/usr/bin/env python3
"""Providers that help disabled students and job seekers in New Zealand into work, by region."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import dom
import msd
from runtime import NZ, InputError, Parser, SourceChanged, collect, given, nzfetch, plain, run

JOBS = msd.SITE + "/work/find-jobs/how-to-choose-the-right-job"
STUDENTS = JOBS + "/employment-service-in-schools"
SCHOOLS = msd.SITE + "/providers/programmes-and-projects/employment-service-in-schools"
PROVIDERS = JOBS + "/employment-services-provider-list"
PUBLISHER = "Work and Income, Ministry of Social Development"
EVERYWHERE = "Nationwide"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# The part of an email before the @ that is a role or an area, not a person.
ROLES = frozenset("admin contact duty employment enquiries hello help info information intake jobs northern northwest office "
                  "reception referrals remoteservice service services southern support supportservices talktous team "
                  "vocation work".split())


def role_email(address: str, place: str) -> bool:
    joined = plain(place).replace(" ", "")
    return all(word in ROLES or (len(word) > 3 and word in joined)
               for word in re.split(r"[._+-]+", address.split("@")[0].lower()))


def in_schools(page: msd.Page) -> tuple[list[dict], list[dict]]:
    """The provider table under each region. Staff names and their contacts are left out."""
    found = []
    region = None
    for tag, text, node in page.blocks:
        if tag in ("h2", "h3"):
            region = text
        elif tag == "table":
            head, *body = dom.rows(node)
            if [plain(cell) for cell in head] == ["provider name", "contact details"] and region:
                found += [(region, cells) for cells in body]

    def read(record: tuple[str, list[str]]) -> dict[str, Any]:
        where, (name, contact) = record
        if not plain(name) or "@" in name:
            raise ValueError("no provider name")
        return {"provider": name, "region": where, "areas_noted": re.findall(r"\(([^()@\d]+)\)", contact),
                "page_updated": page.updated, "source_url": page.url}

    return collect(found, read, lambda record: f"{record[0]}: {record[1][0]}")


def employment(page: msd.Page) -> tuple[list[dict], list[dict]]:
    """The wider provider list: a heading for each region, one for each provider, then labelled lines."""
    found: list[dict[str, Any]] = []
    region, odd = None, []
    for tag, text, node in page.blocks:
        if tag == "h2":
            region = text
        elif tag == "h3" and region:
            found.append({"provider": text, "region": region, "lines": []})
        elif region and found and found[-1]["region"] == region:
            found[-1]["lines"] += node.lines()

    def read(entry: dict[str, Any]) -> dict[str, Any]:
        said: dict[str, str] = {}
        for line in entry["lines"]:
            label = re.match(r"(website|phone|email)s?\s*:\s*(.*)", line, re.I)
            if label:
                said[label[1].lower()] = " ".join(filter(None, [said.get(label[1].lower()), label[2]]))
            else:
                odd.append({"record": f"{entry['provider']} ({entry['region']})", "reason": "a line without a known label"})
        if not said:
            raise ValueError("no website, phone or email")
        emails = list(dict.fromkeys(EMAIL.findall(said.get("email", ""))))
        kept = [email for email in emails if role_email(email, f"{entry['provider']} {entry['region']}")]
        website = re.search(r"https?://\S+", said.get("website", ""))
        return {"provider": entry["provider"], "region": entry["region"], "website": website[0] if website else None,
                "phone": said.get("phone") or None, "emails": kept, "personal_emails_left_out": len(emails) - len(kept),
                "page_updated": page.updated, "source_url": page.url}

    good, skipped = collect(found, read, lambda entry: f"{entry['provider']} ({entry['region']})")
    return good, skipped + odd


def pilot(page: msd.Page, name: str) -> list[dict[str, str]]:
    """Each sentence that says when the pilot ends."""
    found = []
    for line in msd.lines([block for block in page.blocks if block[0] != "table"]):
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if re.search(r"\bpilot\b", sentence) and re.search(r"\b20\d\d\b", sentence) and re.search(r"until|end", sentence):
                found.append({"page": name, "ends": msd.nz_date(sentence).isoformat(), "text": sentence,
                              "page_updated": page.updated, "source_url": page.url})
    return list({row["ends"]: row for row in reversed(found)}.values())


def about(page: msd.Page) -> dict[str, Any]:
    """What every answer on the school service must carry: its dates, its reach and who to ask."""
    skipped: list[dict] = []
    dates = pilot(page, "for students")
    try:
        dates += pilot(msd.get(SCHOOLS), "for schools and providers")
    except (nzfetch.FetchError, ValueError) as exc:
        skipped.append({"record": "the page for schools, which also gives a pilot end date", "reason": str(exc)[:200],
                        "source_url": SCHOOLS})
    notes = []
    today = datetime.now(NZ).date().isoformat()
    ends = sorted({row["ends"] for row in dates})
    if len(ends) > 1:
        notes.append("Work and Income's pages give different end dates for this pilot: "
                     + " and ".join(f"{row['ends']} (page {row['page']}, updated {row['page_updated']})" for row in dates)
                     + ". Ask the school or Work and Income whether it is still running.")
    elif not ends:
        notes.append("The pages no longer say when this pilot ends. Ask the school or Work and Income whether it is running.")
    elif ends[0] < today:
        notes.append(f"Work and Income said this pilot would end on {ends[0]}, which has passed.")
    text = [line for line in msd.lines(page.blocks) if re.search(r"contracted providers in", line)]
    address = [e for e in EMAIL.findall(" ".join(msd.lines(page.blocks))) if e.lower().endswith("@msd.govt.nz")]
    forms = [link["url"] for link in msd.web_links(page.main, page.url) if re.search(r"referral-form\S*\.pdf$", link["url"])]
    return {"pilot_dates": dates, "referral_form": forms[0] if forms else None, "coverage": text[0] if text else None, "programme_email": address[0] if address else None,
            "source_url": page.url, "latest_data": page.updated, "skipped": skipped, "notes": notes}


def in_region(rows: list[dict], wanted: str, what: str) -> list[dict]:
    regions = list(dict.fromkeys(row["region"] for row in rows))
    hits = [region for region in regions if plain(wanted) in plain(region)]
    if not hits:
        raise InputError(f"{what} has no region matching {wanted!r}. It lists: {'; '.join(regions)}")
    return [row for row in rows if row["region"] in hits or row["region"] == EVERYWHERE]


def answer(args) -> tuple[list[dict], dict]:
    if args.command == "employment-service":
        page = msd.get(PROVIDERS)
        rows, skipped = employment(page)
        extra: dict[str, Any] = {"source_url": page.url, "latest_data": page.updated, "listed": len(rows), "skipped": skipped,
                                 "notes": []}
        if args.region:
            rows = in_region(rows, args.region, "The Employment Service list")
        if args.search:
            rows = [row for row in rows if plain(args.search) in plain(f"{row['provider']} {row['region']}")]
        if any(row["personal_emails_left_out"] for row in rows):
            extra["notes"].append("Emails that name a person are left out. The source page has them.")
        return rows, extra
    page = msd.get(STUDENTS)
    if args.command == "in-school":
        rows, skipped = in_schools(page)
        if args.region:
            rows = in_region(rows, args.region, "Employment Service in Schools")
        extra = about(page)
        extra["skipped"] += skipped
        extra["notes"].append("Students apply through their school. The source page names a staff contact for each provider.")
        return rows, extra
    rows = []
    top = None
    for section in page.sections():
        top = section["heading"] if section["level"] <= 2 else top
        if section["blocks"] and not any(tag == "table" for tag, _text, _node in section["blocks"]):
            heading = section["heading"] or page.title
            links = [link for _tag, _text, node in section["blocks"] for link in msd.web_links(node, page.url)]
            rows.append({"section": heading if section["level"] <= 2 else f"{top}: {heading}",
                         "text": msd.lines(section["blocks"]), "links": links})
    if not any(plain(row["section"]) == "who can take part" for row in rows):
        raise SourceChanged("the section on who can take part was not found")
    return rows, about(page)


def show(args, results: list[dict], meta: dict) -> None:
    if args.command == "rules":
        print(f"Referral form: {meta['referral_form'] or 'no link found'}")
        for row in results:
            print(f"\n{row['section']}")
            for line in row["text"]:
                print(f"  {line}")
            for link in row["links"]:
                print(f"  Link: {link['text']} {link['url']}")
        print()
        return
    print(f"{len(results)} provider listing(s)")
    region = None
    for row in results:
        if row["region"] != region:
            region = row["region"]
            print(f"\n{region}")
        print(f"  {row['provider']}" + (f" ({', '.join(row['areas_noted'])})" if row.get("areas_noted") else ""))
        for label, value in (("Website", row.get("website")), ("Phone", row.get("phone")), ("Email", ", ".join(row.get("emails", [])))):
            if value:
                print(f"    {label}: {value}")


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    school = commands.add_parser("in-school", help="providers for students still at secondary school", allow_abbrev=False)
    after = commands.add_parser("employment-service", help="providers for after school, all of New Zealand", allow_abbrev=False)
    rules = commands.add_parser("rules", help="who can use the school service and how to apply", allow_abbrev=False)
    for command in (school, after):
        command.add_argument("--region", type=given, help="any part of a region name in that list")
    after.add_argument("--search", type=given, help="text in a provider or region name")
    for command in (school, after, rules):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-school-employment-support", source_url=STUDENTS, publisher=PUBLISHER,
               licence=msd.LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
