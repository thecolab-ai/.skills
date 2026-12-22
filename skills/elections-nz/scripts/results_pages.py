"""Parse the Electoral Commission's 2026 results pages.

The 2026 site publishes HTML tables, not the CSV exports of earlier elections.
Every table is checked against the totals printed on the same page, so a
truncated or changed page fails instead of returning part of a result.
"""
from __future__ import annotations

import re
from html import unescape

BASE_2026 = "https://www.electionresults.govt.nz/electionresults_2026/"
OVERALL_URL = BASE_2026
CANDIDATES_URL = BASE_2026 + "successful-candidates.html"
STATUS_URL = BASE_2026 + "electorate-status.html"


class ChallengePage(Exception):
    """The site answered with an access challenge instead of the results page."""


def text(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def number(value: str) -> int:
    raw = value.replace(",", "").strip()
    if raw == "-":
        return 0
    if not raw.isdigit():
        raise ValueError(f"2026 results page has {value!r} where a number was expected")
    return int(raw)


def table(html: str, table_id: str) -> str:
    match = re.search(rf'<table id="{table_id}".*?</table>', html, re.S)
    if match:
        return match.group(0)
    # Normal pages also carry the site's challenge script, so judge by the missing table first.
    if re.search(r"<title>\s*Just a moment|cf-chl-|Attention Required", html, re.I):
        raise ChallengePage()
    raise ValueError(f"2026 results page is missing its {table_id!r} table")


def rows(html: str, tag: str = "td") -> list[list[str]]:
    found = [re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", row, re.S) for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.S)]
    return [row for row in found if row]


def headings(html: str, expected: list[str]) -> None:
    actual = [text(cell) for cell in (rows(html, "th") or [[]])[0]]
    if actual != expected:
        raise ValueError(f"2026 results table columns changed: {actual}")


def page_status(html: str) -> dict[str, object]:
    """Whether the page is the official result, and the site's own update note."""
    title = next((text(value) for value in re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S) if re.search(r" - \w+ (?:Result|Count)", text(value), re.I)), None)
    if title is None:
        raise ValueError("2026 results page does not say whether its result is official")
    kind = re.search(r" - (\w+) (?:Result|Count)", title, re.I).group(1).casefold()
    if kind not in {"official", "preliminary"}:
        raise ValueError(f"2026 results page has an unknown result status: {title!r}")
    note = re.search(r"These numbers were updated on [^.<]+\.", html)
    return {"result_status": "official" if kind == "official" else "preliminary", "update_note": text(note.group(0)) if note else None}


def parse_overall(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    body = table(html, "overall-results-table")
    headings(body, ["", "Party Votes", "% of Votes", "Electorate Seats", "List Seats", "Total seats"])
    status = page_status(html)["result_status"]
    records, total = [], None
    for cells in rows(body):
        values = [text(cell) for cell in cells]
        if len(values) != 6 or not values[0]:
            raise ValueError(f"2026 overall results row changed: {values}")
        votes, electorate, party_list, seats = (number(values[index]) for index in (1, 3, 4, 5))
        if values[0] == "Total":
            total = (votes, electorate, party_list, seats)
            continue
        if electorate + party_list != seats:
            raise ValueError(f"2026 seats for {values[0]} do not add up")
        records.append({
            "party": values[0], "category": None, "list_seats": party_list, "party_votes": votes, "party_vote_percentage": float(values[2]),
            "electorate_seats": electorate, "total_seats": seats, "source_url": source_url, "retrieved_at": retrieved_at, "result_status": status,
        })
    sums = tuple(sum(int(row[key]) for row in records) for key in ("party_votes", "electorate_seats", "list_seats", "total_seats"))
    if total is None or sums != total or not records:
        raise ValueError(f"2026 overall results are incomplete: parties add to {sums}, the page total is {total}")
    return records


def parse_successful_candidates(html: str, source_url: str, retrieved_at: str) -> list[dict[str, object]]:
    body = table(html, "successful_candidates_table")
    headings(body, ["Candidate", "Seat"])
    status = page_status(html)["result_status"]
    records, party = [], None
    for cells in rows(body):
        if len(cells) != 2:
            raise ValueError("2026 successful-candidates row changed")
        name, seat = text(cells[0]), text(cells[1])
        if "<h3" in cells[0]:
            party = name
            continue
        electorate = re.fullmatch(r"(.+) Electorate", seat)
        if not party or "," not in name or not (electorate or seat == "List Seat"):
            raise ValueError(f"2026 successful-candidates row changed: {name!r}, {seat!r}")
        records.append({
            "candidate": name, "party": party, "seat": seat, "seat_type": "electorate" if electorate else "list",
            "electorate": electorate.group(1) if electorate else None,
            "source_url": source_url, "retrieved_at": retrieved_at, "result_status": status,
        })
    electorates = [row["electorate"] for row in records if row["electorate"]]
    if len(electorates) != 71 or len(set(electorates)) != 71 or len(records) < 120:
        raise ValueError(f"2026 successful-candidates page is incomplete: {len(records)} members, {len(set(electorates))} of 71 electorates")
    return records


def parse_electorate_links(html: str) -> dict[str, str]:
    body = table(html, "electorate-status-table")
    links = {text(name): BASE_2026 + page for page, name in re.findall(r'<a href="\./(electorate-details-\d{2}\.html)" class="electorate-link">(.*?)</a>', body, re.S)}
    if len(links) != 71:
        raise ValueError(f"2026 electorate list is incomplete: {len(links)} of 71 electorates")
    return links


def parse_electorate(html: str, name: str, source_url: str, retrieved_at: str) -> dict[str, object]:
    status = page_status(html)
    if not re.search(rf"<h2>\s*{re.escape(name)} - ", unescape(html)):
        raise ValueError(f"2026 electorate page is not for {name}")
    summary = {text(row[0]).rstrip(":").strip().casefold(): [text(cell) for cell in row[1:]] for row in rows(table(html, "electorate_details_table"))}
    body = table(html, "partyCandidatesResultsTable")
    headings(body, ["Candidates", "Party"])
    sides: tuple[list, list] = ([], [])
    informal, totals = [0, 0], [None, None]
    for cells in rows(body):
        if len(cells) != 2:
            raise ValueError("2026 electorate results row changed")
        for side, cell in enumerate(cells):
            label = text("".join(re.findall(r"<label[^>]*>(.*?)</label>", cell, re.S)))
            spans = [text(value) for value in re.findall(r"<span[^>]*>(.*?)</span>", cell, re.S)]
            if "Informals" in label:
                informal[side] = number(spans[-1])
            elif label.startswith("TOTAL"):
                totals[side] = number(spans[-1])
            elif len(spans) == 2 and spans[0]:
                sides[side].append((spans[0], number(spans[1])))
            elif any(spans):
                raise ValueError("2026 electorate results cell changed")
    for side, label in enumerate(("candidate", "party")):
        if not sides[side] or sum(votes for _, votes in sides[side]) + informal[side] != totals[side]:
            raise ValueError(f"2026 {label} votes for {name} do not add up to the page total")
    ranked = sorted(sides[0], key=lambda item: -item[1])
    leader, majority = summary.get("leading candidate"), summary.get("majority")
    if not leader or not majority or (leader[0], number(leader[1])) != ranked[0]:
        raise ValueError(f"2026 leading candidate for {name} does not match the vote table")
    return {
        "electorate": name, "turnout": None, "turnout_note": "not on the 2026 results pages",
        "winning_candidate": {"candidate": ranked[0][0], "valid_votes": ranked[0][1], "majority": number(majority[1])},
        "candidates": [{"candidate": candidate, "votes": votes} for candidate, votes in ranked],
        "party_votes": [{"party": party, "votes": votes} for party, votes in sorted(sides[1], key=lambda item: -item[1])],
        "informal_candidate_votes": informal[0], "informal_party_votes": informal[1],
        "total_candidate_votes": totals[0], "total_party_votes": totals[1],
        "source_url": source_url, "retrieved_at": retrieved_at, "result_status": status["result_status"],
    }
