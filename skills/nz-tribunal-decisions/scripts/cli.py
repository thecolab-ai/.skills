#!/usr/bin/env python3
"""Find published decisions of New Zealand tribunals and specialist courts.

Reads the Ministry of Justice decision finder (server-rendered HTML). Returns
titles, dates, the source's own summary and PDF links. PDFs are never fetched:
the site's robots.txt disallows /assets/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmllib
import json
import pathlib
import re
import sys
import unicodedata
import urllib.parse
from typing import Any, NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SOURCE_URL = "https://www.justice.govt.nz/courts/decisions/"
HOST = "www.justice.govt.nz"
PUBLISHER = "Ministry of Justice"
LICENCE = "Creative Commons Attribution 4.0 International; excludes photography, the Coat of Arms and third-party material"
PAGE_SIZE = 25
MAX_PAGES = 4
FIRST_YEAR = 1983


class Body(NamedTuple):
    site_id: str
    name: str
    marker: str | None  # citation marker that ties a decision to this body
    note: str = ""
    individuals: bool = False  # decisions are about named individuals' records or deaths


BODIES: dict[str, Body] = {
    "acc-appeal-authority": Body("23", "Accident Compensation Appeal Authority", r"\bNZACA\b"),
    "acc-district-court": Body("795", "Accident Compensation Appeals District Court Registry", r"\bNZACC\b"),
    "canterbury-earthquakes": Body("768", "Canterbury Earthquakes Insurance Tribunal", r"\bCEIT\b"),
    "copyright": Body("25", "Copyright Tribunal", r"\bNZCOP\b", "Newest decision seen was from February 2015."),
    "coroners": Body("18", "Coroners", None, "Only a small selection of findings is published here.", True),
    "customs": Body("792", "Customs Appeal Authority", r"\bNZCAA\b"),
    "disputes": Body("26", "Disputes Tribunal", r"\bNZDT\b", "A selection of decisions, published without names."),
    "employment-court": Body("17", "Employment Court", r"\bNZEmpC\b", "Not the Employment Relations Authority, which is on another site."),
    "environment-court": Body("19", "Environment Court", r"\bNZEnvC\b", "Only a small selection is published here."),
    "human-rights": Body("27", "Human Rights Review Tribunal", r"\bNZHRRT\b", "Includes privacy cases."),
    "immigration-advisers": Body("28", "Immigration Advisers Complaints & Disciplinary Tribunal", r"\bNZIACDT\b"),
    "land-valuation": Body("636", "Land Valuation Tribunal", r"\bNZLVT\b"),
    "lawyers": Body("279", "Lawyers & Conveyancers Disciplinary Tribunal", r"\bNZLCDT\b"),
    "legal-aid-review": Body("277", "Review Authority", r"\bNZRA\b", "Legal aid provider approvals."),
    "legal-complaints": Body("29", "Legal Complaints Review Officer", r"\bLCRO\b"),
    "maori-appellate-court": Body("468", "Māori Appellate Court", r"Appellate Court MB\b"),
    "maori-land-court": Body("24", "Māori Land Court", r"(?<!Court )\bMB \d"),
    "private-security": Body("745", "Private Security Personnel Licensing Authority", None, "", True),
    "real-estate-agents": Body("32", "Real Estate Agents Disciplinary Tribunal", r"\bNZREADT\b"),
    "secondhand-dealers": Body("777", "Secondhand Dealers and Pawnbrokers", None, "", True),
    "secondhand-licensing": Body("30", "Licensing Authority of Secondhand Dealers & Pawnbrokers", None, "", True),
    "social-security": Body("275", "Social Security Appeal Authority", r"\bNZSSAA\b"),
    "student-allowance": Body("33", "Student Allowance Appeal Authority", r"\bNZSAAA\b"),
    "taxation": Body("902", "Taxation and Charities Review Authority", r"\bNZTCRA\b|\bNZTRA\b", "Listed, but held no decisions on 22 December 2026."),
    "victims-claims": Body("412", "Victims' Special Claims Tribunal", None, "Listed, but held no decisions on 22 December 2026."),
    "waitangi": Body("22", "Waitangi Tribunal", r"\bWaitangi Tribunal\b", "Two items only. Reports are at waitangitribunal.govt.nz."),
    "weathertight-homes": Body("35", "Weathertight Homes Tribunal", r"\bNZWHT\b|\bTRI-\d{4}-"),
}
NAMES_WITHHELD_NOTE = (
    "Decisions here are about named individuals, so the title and summary are withheld and text search is off. "
    "The link opens the published decision; its file name may contain a name."
)
PERMANENT_NOTES = [
    "Coverage differs by body, and not every decision is published here. Finding nothing does not mean nothing was decided.",
    "Suppression and non-publication orders still apply to anything republished.",
]


class CliError(RuntimeError):
    def __init__(self, code: int, message: str, *, url: str = SOURCE_URL, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.url, self.retry_after = code, url, retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliError(2, message)


# --------------------------------------------------------------------------- source

def fetch(url: str) -> str:
    try:
        return nzfetch.fetch_text(url, timeout=30, allowed_hosts={HOST})
    except nzfetch.RateLimited as exc:
        raise CliError(4, f"network error: rate limited by the source: {exc}", url=url, retry_after=exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise CliError(4, f"network error: {exc}", url=url) from exc
    except nzfetch.FetchError as exc:
        if re.search(r"HTTP 40[35]\b", str(exc)):
            raise CliError(4, f"network error: the site refused this network; it often blocks addresses outside NZ. {exc}", url=url) from exc
        raise CliError(5, f"network error: {exc}", url=url) from exc


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", value))).replace("​", "").strip()


def listing_url(body: Body | None, query: str, year: int | None, start: int = 0) -> str:
    # Leave empty filters out. With "Filter_Jurisdiction=" and a year, the site
    # answers "no results" even when there are matches.
    given = {"Filter_Jurisdiction": body.site_id if body else "", "Keywords": query, "Year": str(year or "")}
    params = {key: value for key, value in given.items() if value}
    if start:
        params["start"] = str(start)
    return SOURCE_URL + "?" + urllib.parse.urlencode(params)


def parse_listing(document: str, url: str) -> tuple[int, list[dict[str, str]]]:
    """Return (site total, raw rows). An unrecognised page is an error, never zero."""
    visible = re.sub(r"<!--.*?-->", "", document, flags=re.S)  # every hit is repeated inside a comment
    if re.search(r"Sorry, there are no results to display", visible):
        return 0, []
    total = re.search(r"<span>\s*([\d,]+)\s*</span>\s*items? matching your search terms", visible)
    if not total:
        raise CliError(6, "source schema changed: the page states neither a result total nor 'no results'", url=url)
    rows = []
    for article in re.findall(r'<article\b[^>]*class="(?:odd|even)"[^>]*>(.*?)</article>', visible, re.S):
        link = re.search(r'<a\b[^>]*href="([^"]+)"', article)
        header = re.search(r"<header>(.*?)</header>", article, re.S)
        if not link or not header:
            raise CliError(6, "source schema changed: a decision has no title or link", url=url)
        pdf = urllib.parse.urljoin(SOURCE_URL, htmllib.unescape(link.group(1)))
        if urllib.parse.urlsplit(pdf).hostname != HOST:
            raise CliError(6, "source schema changed: a decision links to another site", url=url)
        title = re.sub(r"\s*\[\s*[A-Z]{3,4}\s*,[^\]]*\]\s*$", "", clean(header.group(1)))
        rows.append({"title": title, "summary": clean(article[header.end():]), "pdf_url": pdf})
    if not rows:
        raise CliError(6, "source schema changed: results are reported but none could be read", url=url)
    return int(total.group(1).replace(",", "")), rows


# --------------------------------------------------------------------------- fields

MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
LONG_DATE = rf"\d{{1,2}} {MONTH} \d{{4}}"


def decision_date(title: str, summary: str) -> str | None:
    """Only dates the source presents as the decision's own; other dates are ignored."""
    for pattern, text in (
        (rf"[(\[]({LONG_DATE})[)\]]", title),
        (r"\[(\d{1,2}-[A-Z][a-z]{2}-\d{4})\]", title),
        (rf"(?:Date of decision|Decision date):?\s*({LONG_DATE})", summary),
        (r"^(\d{2}\.\d{2}\.\d{4}) \|", summary),
        (rf"\([^()]*\b(?:judgment|determination|decision)\b[^()]*,\s*({LONG_DATE})\)", summary),
    ):
        match = re.search(pattern, text, re.I)
        if not match:
            continue
        for fmt in ("%d %B %Y", "%d-%b-%Y", "%d.%m.%Y"):
            try:
                return dt.datetime.strptime(match.group(1), fmt).date().isoformat()
            except ValueError:
                pass
    return None


CITATION_RE = re.compile(
    r"\[?\b\d{4}\]? ?NZ(?:[A-Z]{2,7}|EmpC|EnvC)\b(?: [A-Za-z]+)? ?\d+"
    r"|\bLCRO \d+/\d{4}|\bCEIT-\d{4}-\d+|\bTRI-\d{4}-\d+-\d+|\bCSU[- ]\d{4}[- ][A-Z]{3}[- ]\d+|\b\d{4} LASDP \d+"
    r"|\(\d{4}\) \d+ [^()]{2,30} MB \d+|\[\d{4}\] Māori Appellate Court MB \d+"
)


def citation(title: str) -> str | None:
    match = CITATION_RE.search(title)
    return match.group(0) if match else None


def body_of(row: dict[str, str]) -> str | None:
    """Tie an all-bodies hit to one body by its citation, or return None."""
    found = [slug for slug, body in BODIES.items() if body.marker and re.search(body.marker, row["title"])]
    return found[0] if len(found) == 1 else None


def make_record(row: dict[str, str], slug: str) -> dict[str, Any]:
    body = BODIES[slug]
    return {
        "body": slug,
        "body_name": body.name,
        "title": None if body.individuals else row["title"],
        "citation": citation(row["title"]),
        "decision_date": decision_date(row["title"], row["summary"]),
        "summary": None if body.individuals else row["summary"] or None,
        "names_withheld": body.individuals,
        "pdf_url": row["pdf_url"],
    }


# --------------------------------------------------------------------------- matching

def fold(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))


def tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+", re.sub(r"['’]s\b", "", fold(text)))


def same_word(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return a == b or a + "s" == b or b + "s" == a


def is_subject_match(row: dict[str, str], query: str) -> bool:
    """True when every query word is part of what the decision is about.

    This skill does not offer search by a person's name. A query word counts only
    if it is in the summary, the bracketed note or the citation, and is not simply
    a party's or judge's name.
    """
    title, summary = row["title"], row["summary"]
    cite = citation(title) or ""
    bracketed = " ".join(re.findall(r"\(([^()]*)\)", title))
    names = tokens(re.sub(r"\([^()]*\)", " ", title.replace(cite, " ")))
    for judge in re.findall(r"\b(?:Judge|Justice|Coroner|Member|Chair(?:person)?)\s+((?:[A-Z][\w'’-]*[ ,]*){1,4})", fold(summary)):
        names += tokens(judge)
    subject = tokens(f"{summary} {bracketed} {cite}")
    for word in tokens(query):
        hits = [item for item in subject if same_word(word, item)]
        is_name = any(same_word(word, name) for name in names)
        if not hits or (is_name and not any(item.islower() or item.isdigit() for item in hits)):
            return False
    return True


# --------------------------------------------------------------------------- commands

def read_rows(body: Body | None, query: str, year: int | None, wanted: int) -> tuple[int, list[dict[str, str]], str]:
    """Read pages until `wanted` rows, the end, or MAX_PAGES."""
    first_url = listing_url(body, query, year)
    total, rows = parse_listing(fetch(first_url), first_url)
    for page in range(1, MAX_PAGES):
        if len(rows) >= min(total, wanted):
            break
        url = listing_url(body, query, year, page * PAGE_SIZE)
        _, more = parse_listing(fetch(url), url)
        if not more:
            break
        rows.extend(more)
    unique = list({row["pdf_url"]: row for row in rows}.values())
    return total, unique, first_url


def meta_for(url: str, records: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    dates = [record["decision_date"] for record in records if record["decision_date"]]
    meta: dict[str, Any] = provenance(url, PUBLISHER, licence=LICENCE, latest_data=max(dates) if dates else None)
    meta.update(extra)
    return meta


def cmd_bodies(_: argparse.Namespace) -> dict[str, Any]:
    results = [
        {
            "body": slug,
            "name": body.name,
            "text_search": not body.individuals,
            "note": " ".join(part for part in (body.note, NAMES_WITHHELD_NOTE if body.individuals else "") if part) or None,
        }
        for slug, body in BODIES.items()
    ]
    meta: dict[str, Any] = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    meta["notes"] = ["List checked against the source on 22 December 2026.", "The Tenancy Tribunal is left out on purpose."]
    return result_envelope(results, meta)


def cmd_search(args: argparse.Namespace) -> dict[str, Any]:
    if not tokens(args.query):
        raise CliError(2, "QUERY must contain a letter or number")
    body = BODIES[args.body] if args.body else None
    if body and body.individuals:
        raise CliError(7, f"text search is not offered for {body.name}: its decisions are about named individuals. Use: latest {args.body} --year YYYY")
    total, rows, url = read_rows(body, args.query, args.year, MAX_PAGES * PAGE_SIZE)
    records, left_out = [], {"no_subject_match": 0, "other_body": 0}
    for row in rows:
        tied = body_of(row)
        slug = args.body or tied
        if slug is None or (tied and tied != slug):
            left_out["other_body"] += 1
        elif is_subject_match(row, args.query):
            records.append(make_record(row, slug))
        else:
            left_out["no_subject_match"] += 1
    if not records and rows:
        # Deliberately one answer, with no counts, whether or not the words are
        # someone's name: a count alone would confirm that a person appears here.
        raise CliError(7, "no decision read from a body this skill searches shows those words as its subject, statute or citation. This skill does not search by name; try a subject such as 'strike out', or an Act", url=url)
    notes = []
    if left_out["no_subject_match"]:
        notes.append(f"{left_out['no_subject_match']} hit(s) do not show all your words as a subject in the listing and were left out.")
    if left_out["other_body"]:
        notes.append(
            f"{left_out['other_body']} hit(s) could not be tied to "
            + (f"{body.name}" if body else "a body this skill searches")
            + " by their citation (for example Tenancy Tribunal orders or older decisions without one) and were left out."
            + ("" if body else " Use --body to search one body.")
        )
    return finish(records, total, len(rows), url, args.limit, notes, left_out=left_out)


def cmd_latest(args: argparse.Namespace) -> dict[str, Any]:
    body = BODIES[args.body]
    total, rows, url = read_rows(body, "", args.year, args.limit)
    if len(rows) < total <= MAX_PAGES * PAGE_SIZE:
        # Small lists are not always newest first, so read them whole and sort.
        total, rows, url = read_rows(body, "", args.year, total)
    # The source misfiles a few decisions; their citation says which body they belong to.
    own = [row for row in rows if body_of(row) in {None, args.body}]
    records = [make_record(row, args.body) for row in own]
    notes = []
    if len(own) < len(rows):
        notes.append(f"{len(rows) - len(own)} decision(s) filed here carry another body's citation and were left out.")
    dates = [record["decision_date"] for record in records if record["decision_date"]]
    if len(rows) < total and out_of_order(dates):
        notes.append("The site does not list this body newest first and not every page was read, so newer decisions may be missing. Try --year.")
    undated = len(records) - len(dates)
    if undated:
        notes.append(f"{undated} decision(s) have no date in the listing. They are shown last and could be newer.")
    if body.individuals:
        notes.append(NAMES_WITHHELD_NOTE)
    records.sort(key=lambda record: record["decision_date"] or "", reverse=True)
    return finish(records, total, len(rows), url, args.limit, notes)


def out_of_order(dates: list[str]) -> bool:
    """True when a later row is more than 45 days newer than an earlier one."""
    days = [dt.date.fromisoformat(value) for value in dates]
    oldest = None
    for day in days:
        if oldest and (day - oldest).days > 45:
            return True
        oldest = min(oldest, day) if oldest else day
    return False


def finish(records: list[dict[str, Any]], total: int, read: int, url: str, limit: int, notes: list[str], **extra: Any) -> dict[str, Any]:
    if read < total:
        notes.insert(0, f"The site reports {total} matches; {read} were read. Narrow the search with --body or --year.")
    shown = records[:limit]
    if len(records) > limit:
        notes.append(f"{len(records) - limit} more matching decision(s) were read but not shown; raise --limit.")
    meta = meta_for(
        url, shown, site_total=total, site_results_read=read, matched=len(records), returned=len(shown),
        complete=read >= total and len(shown) == len(records) and not extra.get("left_out", {}).get("other_body"), notes=[*notes, *PERMANENT_NOTES], **extra,
    )
    return result_envelope(shown, meta)


# --------------------------------------------------------------------------- output

def print_human(command: str, payload: dict[str, Any]) -> None:
    meta = payload["meta"]
    if command == "bodies":
        for row in payload["results"]:
            print(f"{row['body']:24} {row['name']}" + (f" - {row['note']}" if row["note"] else ""))
    else:
        print(f"{meta['returned']} decision(s) shown; the site reports {meta['site_total']}")
        for row in payload["results"]:
            print(f"\n{row['title'] or row['citation'] or 'Decision (name withheld)'}")
            print(f"  {row['body_name']} | decided: {row['decision_date'] or 'date not stated'}")
            if row["summary"]:
                print(f"  {row['summary']}")
            print(f"  {row['pdf_url']}")
        print()
    for note in meta["notes"]:
        print(f"note: {note}")
    print(f"Source: {meta['source_url']} ({meta['publisher']}, retrieved {meta['retrieved_at']})")


def year_arg(value: str) -> int:
    this_year = dt.datetime.now(dt.timezone(dt.timedelta(hours=13))).year
    if not value.isdigit() or not FIRST_YEAR <= int(value) <= this_year:
        raise argparse.ArgumentTypeError(f"must be a year from {FIRST_YEAR} to {this_year}")
    return int(value)


def limit_arg(value: str) -> int:
    if not value.isdigit() or not 1 <= int(value) <= MAX_PAGES * PAGE_SIZE:
        raise argparse.ArgumentTypeError(f"must be from 1 to {MAX_PAGES * PAGE_SIZE}")
    return int(value)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(description="Find published New Zealand tribunal and specialist court decisions")
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search", help="search decisions by subject, statute or citation (not by a person's name)")
    search.add_argument("query", metavar="QUERY", help="for example 'Privacy Act' or 'strike out'")
    search.add_argument("--body", choices=sorted(BODIES), metavar="BODY", help="one body from the bodies command (default: all)")
    latest = sub.add_parser("latest", help="newest decisions of one body")
    latest.add_argument("body", choices=sorted(BODIES), metavar="BODY", help="a body from the bodies command")
    for child in (search, latest):
        child.add_argument("--year", type=year_arg, help="only decisions the site files under this release year")
        child.add_argument("--limit", type=limit_arg, default=25, help="most decisions to show (default 25, at most 100)")
    bodies = sub.add_parser("bodies", help="list the bodies covered")
    for child in (search, latest, bodies):
        child.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    search.set_defaults(func=cmd_search)
    latest.set_defaults(func=cmd_latest)
    bodies.set_defaults(func=cmd_bodies)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build_parser().parse_args(argv)
        payload = args.func(args)
    except CliError as exc:
        if "--json" in argv:
            meta = provenance(exc.url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"nz-tribunal-decisions: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print_human(args.command, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
