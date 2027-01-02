#!/usr/bin/env python3
"""Final local election results and candidate return links for two councils."""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import pdf_text
import results
from common import InputError, Parser, SourceChanged, fetch, finish, fold, guarded, nzfetch, number, words
from provenance import provenance

HOSTS = {"www.gw.govt.nz", "www.pncc.govt.nz"}
GW, PN = "Greater Wellington Regional Council", "Palmerston North City Council"
TERMS = {GW: "https://www.gw.govt.nz/your-council/legal/", PN: "https://www.pncc.govt.nz/SiteInfo/TermsConditions"}
LICENCE = "Creative Commons Attribution 4.0 (CC BY 4.0) unless indicated otherwise; third-party material excluded; "
GW_PAGES, PN_PAGES = "https://www.gw.govt.nz/your-council/elections/", "https://www.pncc.govt.nz/Council/Elections/"
GW_FILES, PN_FILES = "https://www.gw.govt.nz/assets/Documents/", "https://www.pncc.govt.nz/files/assets/public/v/"
PAST = GW_PAGES + "past-election-results-and-candidate-returns/"
ELECTIONS = {
    "gw-2026-wairarapa": (GW, "Wairarapa General Constituency by-election, 2026", GW_PAGES + "2026-wairarapa-by-election-results-and-returns/", None),
    "gw-2025": (GW, "Regional council election, 11 October 2025", GW_PAGES + "2025-election-results-and-returns/",
                [GW_FILES + "Documents/2025/10/Wellington-Regional-Council-2025-Local-Government-Elections-Declaration-of-Result.pdf"]),
    "gw-2022": (GW, "Regional council election, 8 October 2022", PAST,
                [GW_FILES + "2022/10/Greater-Wellington-Regional-Council-2022-Triennial-Elections-Final-Result-Declaration.pdf"]),
    "pncc-2025": (PN, "Mayor, councillors and Māori wards poll, 11 October 2025", PN_PAGES + "2025-local-elections-results",
                  [PN_FILES + "2/documents/council/elections/2025-elections/results/pncc_lge2025-final.pdf"]),
    "pncc-2022": (PN, "Mayor and councillors, 8 October 2022", PN_PAGES + "Previous-election-results",
                  [PN_FILES + "1/documents/council/elections/2022-elections/final-pncc-lge-results-2022.pdf"]),
    "pncc-2021": (PN, "City-wide council by-election, 17 February 2021", PN_PAGES + "Previous-election-results",
                  [PN_FILES + "1/documents/council/elections/2021-by-elections-results/declaration-of-result-2021.pdf",
                   PN_FILES + "1/documents/council/elections/2021-by-elections-results/final-stv-result-report-2021.pdf"]),
}
REPORTS = PN_FILES + "1/documents/council/elections/2025-elections/results/palmerston-north-city-council-"
FIRST_COUNTS = {"Mayor": REPORTS + "mayor-palmerston-north-city-council.pdf", "Te Hirawanui": REPORTS + "te-hirawanui-general-ward.pdf",
                "Te Pūao": REPORTS + "te-puao-maori-ward.pdf"}
RETURNS = {"gw-2026-wairarapa": ELECTIONS["gw-2026-wairarapa"][2], "gw-2025": ELECTIONS["gw-2025"][2], "gw-2022": PAST,
           **{f"pncc-{year}": PN_PAGES + "Election-donations-and-expenses" for year in ("2025", "2022", "2021", "2019")}}
STV = ("Votes are counted by single transferable vote (STV). first_count_votes are first preferences. votes_when_decided are what a "
       "candidate held at the count where they were elected or excluded, after transfers, so do not rank or compare people by them.")


def plain(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", fold(value)) if not unicodedata.combining(c))


def lines(url: str) -> list[str]:
    try:
        pages = pdf_text.read_pdf(fetch(url, HOSTS, 9_000_000))
    except pdf_text.PdfError as exc:
        raise SourceChanged(f"a results file could not be read: {exc}") from None
    rows = [row for page in pages for row in page["rows"]]
    if any(row["hidden"] for row in rows) or any(page["unreadable"] and not page["rows"] for page in pages):
        raise SourceChanged("part of a results file could not be read")
    return [" ".join(row["text"].split()) for row in rows]


def publication(block: str) -> str | None:
    match = re.search(r"Published <span[^>]*>\s*(\d{1,2} \w{3} \d{4})", block)
    try:
        return datetime.strptime(match[1], "%d %b %Y").date().isoformat() if match else None
    except ValueError:
        return None


def unopposed_ward(page: str) -> dict:
    """The 2022 PDF covers only contested seats. Check the council's tally against the named returns."""
    text = fetch(page, HOSTS, 4_000_000).decode("utf-8")
    section = re.search(r"<h2[^>]*>Local government elections 2022</h2>(.*?)(?=<h2|\Z)", text, re.S)
    ward = "Te Pūao Māori Ward"
    if not section or f"2 {ward} Councillors elected from 2 candidates" not in results.clean(section[1]):
        raise SourceChanged("the council no longer confirms two unopposed Te Pūao seats")
    rows, meta = list_returns(argparse.Namespace(election="pncc-2022", candidate=None, limit=500))
    names = []
    for row in rows:
        if "/pncc_te-puao-maori-ward-" in row["file_url"]:
            name, marker, _ = row["title"].partition(" Donations and Expenses form 2022")
            if not name or not marker:
                raise SourceChanged("unreadable Te Pūao candidate name")
            names.append(name)
    if not meta["complete"] or len(set(names)) != 2 or len(names) != 2:
        raise SourceChanged("the Te Pūao candidate returns disagree with the council's tally")
    return results.contest(ward, vacancies=2, unopposed=True, candidates=[results.candidate(n, None, "elected") for n in names])


def load(name: str) -> tuple[list[dict], list[dict], str | None, list[str], list[str]]:
    council, _, page, files = ELECTIONS[name]
    if files is None:
        text = fetch(page, HOSTS, 3_000_000).decode("utf-8")
        declaration = next((b for b in text.split('<div class="document-link">')[1:]
                            if "Declaration of Result" in b.split("</h3>")[0]), "")
        return (results.by_election_page(text), [], publication(declaration), [page],
                ["The council's page gives no vote counts, and on 30 December 2026 its link to the declaration returned not found."])
    rows = [line for url in files for line in lines(url)]
    if council == GW or name == "pncc-2021":
        contests, polls, dated = results.declaration(rows)
        if name == "gw-2022":
            contests.append(results.unopposed(fetch(page, HOSTS, 4_000_000).decode("utf-8")))
            files = [*files, page]
        return contests, polls, dated, files, []
    contests, polls, made = results.city_summary(rows)
    if name == "pncc-2022":
        contests.append(unopposed_ward(page))
        files = [*files, page, RETURNS[name]]
    notes = [] if name == "pncc-2025" else ["The 2022 file gives no first-count votes."]
    return contests, polls, made, files, notes


def add_first_counts(contests: list[dict], notes: list[str]) -> list[str]:
    """The 2025 city reports hold first preferences. Losing one should not lose the result."""
    used = []
    for found in contests:
        url = next((u for word, u in FIRST_COUNTS.items() if word in found["contest"]), None)
        try:
            votes = results.first_counts(lines(url)) if url else {}
            if not votes or set(votes) != {person["id"] for person in found["candidates"]}:
                raise SourceChanged("first-count candidates do not match the final result")
            for person in found["candidates"]:
                person["first_count_votes"] = votes.get(person["id"])
            used += [url] if url else []
        except (nzfetch.FetchError, ValueError, IndexError, KeyError) as exc:
            notes.append(f"First-count votes for {found['contest']} could not be read: {exc}")
    return used


def list_results(args) -> tuple[list[dict], dict]:
    contest_words = plain(" ".join(words(args.contest))).split() if args.contest is not None else []
    person_words = plain(" ".join(words(args.candidate))).split() if args.candidate is not None else []
    try:
        contests, polls, dated, files, notes = load(args.election)
    except (ValueError, KeyError, IndexError) as exc:
        raise SourceChanged(f"unreadable result paper: {exc}") from exc
    names = [c["contest"] for c in contests + polls]
    chosen = [c for c in contests + polls if all(w in plain(c["contest"]) for w in contest_words)]
    if contest_words and not chosen:
        raise InputError("no such contest; choose from " + "; ".join(names))
    if person_words:
        chosen = [c for c in chosen if any(all(w in plain(p["name"]) for w in person_words) for p in c.get("candidates", []))]
    before = len(notes)
    if args.election == "pncc-2025":
        files = files + add_first_counts([c for c in chosen if "candidates" in c], notes)
    if dated is None:
        notes.append("The declaration date could not be read.")
    partial = len(notes) > before
    for found in chosen:
        if "candidates" in found:
            results.checked(found)
            for person in found["candidates"]:
                person.pop("id", None)
            if person_words:
                found["candidates_in_contest"] = len(found["candidates"])
                found["candidates"] = [p for p in found["candidates"] if all(w in plain(p["name"]) for w in person_words)]
    council, title, page, _ = ELECTIONS[args.election]
    meta = provenance(files[0], council, licence=LICENCE + TERMS[council], latest_data=dated)
    meta |= {"election": args.election, "title": title, "result_stage": "final", "results_page": page, "source_files": files,
             "contests_in_election": len(names), "returned": len(chosen), "complete": not partial, "how_to_read": STV}
    if person_words and not chosen:
        notes.append("Nobody of that name stood in the contests searched. Try the surname alone.")
    if notes:
        meta["note"] = " ".join(notes)
    return chosen, meta


def list_elections(args) -> tuple[list[dict], dict]:
    text = fetch(GW_PAGES, HOSTS, 3_000_000).decode("utf-8")
    pages = {urljoin(GW_PAGES, u) for u in re.findall(r'href="([^"]*/elections/\d{4}[^"]*)"', text)}
    if not pages:
        raise SourceChanged("the council index no longer links to any election pages")
    known = {ELECTIONS[n][2] for n in ELECTIONS}
    rows = [{"election": n, "council": c, "title": t, "results_page": p, "returns": n in RETURNS} for n, (c, t, p, _) in ELECTIONS.items()]
    meta = provenance(GW_PAGES, f"{GW}; {PN}", licence=LICENCE + " ".join(TERMS.values()))
    meta |= {"returned": len(rows), "complete": not pages - known,
             "coverage": "These two councils only. Palmerston North candidate returns also cover 2019."}
    if pages - known:
        meta["note"] = "Greater Wellington has newer election pages that this skill cannot read yet: " + ", ".join(sorted(pages - known))
    return rows, meta


def list_returns(args) -> tuple[list[dict], dict]:
    person = plain(" ".join(words(args.candidate))).split() if args.candidate is not None else []
    url, year = RETURNS[args.election], args.election.split("-")[1]
    council = GW if args.election.startswith("gw") else PN
    text = fetch(url, HOSTS, 4_000_000).decode("utf-8")
    rows, unread = [], 0
    if council == GW:
        for block in text.split('<div class="document-link">')[1:]:
            title = re.search(r'document-link__heading">(.*?)</h3>', block, re.S)
            if not title or not re.search(r"\bReturn\b", results.clean(title[1])):
                continue
            file = re.search(r'<a href="([^"]+)"[^>]*btn-download"', block)
            out = publication(block)
            if not file or not out:
                unread += 1
                continue
            rows.append({"title": results.clean(title[1]), "group": None, "published": out,
                         "file_url": urljoin(url, html.unescape(file[1]))})
    else:
        part = re.search(rf"<h2[^>]*>\s*Election donations and expenses {year}\s*</h2>(.*?)(?=<h2|\Z)", text, re.S)
        if not part:
            raise SourceChanged(f"the returns page has no {year} heading")
        group = None
        text = part[1]
        previous_end = 0
        for mark in re.finditer(r'<h4[^>]*>(.*?)</h4>|<a\b[^>]*href="([^"]*/files/[^"]+)"[^>]*>(.*?)</a>', part[1], re.S):
            same_item = not re.search(r"</?li\b|<h4", text[previous_end:mark.start()], re.I)
            previous_end = mark.end()
            if mark[1] is not None:
                previous_end = mark.start()
                group = results.clean(mark[1]).removesuffix(" candidates")
                continue
            title, file = re.sub(r"\s*\((?:PDF|JPG)[^)]*\)$", "", results.clean(mark[3])), urljoin(url, html.unescape(mark[2]))
            if title:
                rows.append({"title": title, "group": group, "published": None, "file_url": file})
            elif re.match(r'\s*<a\b[^>]*href="' + re.escape(mark[2]) + '"', text[mark.end():]):
                continue  # The 2019 page repeats one link before its labelled copy.
            elif rows and same_item:
                rows[-1].setdefault("more_files", []).append(file)
            else:
                unread += 1
    empty = re.search(r"\bno returns (?:have been received|filed|available)\b", results.clean(text), re.I)
    links = [u for row in rows for u in [row["file_url"], *row.get("more_files", [])]]
    if (not rows and (unread or not empty)) or any(not u.startswith(("https://www.gw.govt.nz/", "https://www.pncc.govt.nz/")) for u in links):
        raise SourceChanged("the returns page has no returns that could be read")
    total = len(rows)
    rows = [r for r in rows if all(w in plain(r["title"]) for w in person)]
    meta = provenance(url, council, licence=LICENCE + TERMS[council], latest_data=max((r["published"] for r in rows if r["published"]), default=None))
    meta |= {"election": args.election, "returns_listed": total, "matches": len(rows), "returned": min(len(rows), args.limit), "skipped_count": unread,
             "complete": not unread and len(rows) <= args.limit,
             "caution": "Only titles and links are read. The files are filled in by candidates and can hold donors' details and signatures."}
    notes = []
    if unread:
        notes.append(f"{unread} return entries were unreadable.")
    if not rows and not unread:
        notes.append("No return in this list has that name. That does not show that none was filed; check the spelling and the page.")
    if len(rows) > args.limit:
        notes.append("More returns match; raise --limit.")
    if council == PN:
        notes.append("The council gives no publication dates for these files.")
    if notes:
        meta["note"] = " ".join(notes)
    return rows[:args.limit], meta


def build(argv: list[str]) -> tuple[list[dict], dict]:
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    which = sub.add_parser("elections", help="the elections this skill can read")
    won = sub.add_parser("results", help="who stood, who was elected and the votes")
    won.add_argument("--election", choices=list(ELECTIONS), required=True)
    won.add_argument("--contest", help="words from the ward or constituency, for example Porirua or Mayor")
    won.add_argument("--candidate", help="part of a candidate's name")
    paid = sub.add_parser("returns", help="links to candidates' donation and expense returns")
    paid.add_argument("--election", choices=list(RETURNS), required=True)
    paid.add_argument("--candidate", help="part of a candidate's name")
    paid.add_argument("--limit", type=number(1, 100), default=50)
    for command in (which, won, paid):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    return {"elections": list_elections, "results": list_results, "returns": list_returns}[args.command](args)


def run(argv: list[str]) -> dict:
    return guarded(argv, build, GW_PAGES, f"{GW}; {PN}", LICENCE + " ".join(TERMS.values()))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return finish(run(argv), "--json" in argv)


if __name__ == "__main__":
    raise SystemExit(main())
